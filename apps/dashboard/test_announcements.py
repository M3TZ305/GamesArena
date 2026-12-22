from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.games.models import Game, PlayerGameProfile
from apps.notifications.models import Notification, NotificationPreference
from apps.teams.models import Team
from apps.tournaments.models import Tournament, TournamentRegistration

from .models import Announcement, Report
from .services.announcements import process_due


class AnnouncementTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def member(name, role):
            user = User.objects.create_user(name, email=f"{name}@example.org")
            user.groups.set([Group.objects.get_or_create(name=role)[0]])
            return user

        cls.admin = User.objects.create_superuser("owner", email="owner@example.org")
        cls.player = member("captain", "Player")
        cls.free = member("solo", "Player")
        cls.host = member("host", "Organizers")
        cls.host.user_permissions.add(Permission.objects.get(codename="add_tournament"))
        cls.mod = member("reviewer", "Moderator")
        cls.mod.user_permissions.add(Permission.objects.get(codename="view_report"))
        cls.game, cls.other = [Game.objects.create(name=name, category="sports", platform="pc", team_size=2)
                               for name in ("Rocket League", "VALORANT")]
        cls.team = Team.objects.create(name="Storm", tag="STR", captain=cls.player, game=cls.game)
        cls.team.members.add(cls.player)
        for user, game in [(cls.player, cls.game), (cls.player, cls.other), (cls.free, cls.other)]:
            PlayerGameProfile.objects.create(user=user, game=game, alias=user.username)
        now = timezone.now()
        cls.event = Tournament.objects.create(
            title="Open cup", game=cls.game, organizer=cls.host, registration_start=now,
            registration_end=now + timedelta(days=1), start_date=now + timedelta(days=2), status="open")
        cls.entry = TournamentRegistration.objects.create(tournament=cls.event, team=cls.team, status="accepted")

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse("dashboard:compose")
        self.data = dict(audience="user", users=[self.free.pk], title="Cup", message="Join us",
                         kind="general", timing="now", link="none", delivery="in_app")

    def preview(self, **changes):
        data = {**self.data, **changes}
        response = self.client.post(self.url, dict(data, intent="preview"))
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def send(self, **changes):
        preview = self.preview(**changes)
        data = {**self.data, **changes, "intent": "send", "token": preview["token"]}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 200, response.content)
        return data

    def test_pages_and_old_endpoint(self):
        self.assertContains(self.client.get(reverse("dashboard:announcements")), "New announcement")
        legacy = reverse("dashboard:management_action", args=["notifications", 0, "send"])
        self.assertContains(self.client.get(legacy), "ann-compose")
        self.assertContains(self.client.get(self.url), "games/art/valorant.jpeg")
        self.assertEqual(self.client.post(legacy, self.data).status_code, 422)
        self.assertFalse(Notification.objects.exists())

    def test_solo_and_duplicate_submission(self):
        data = self.send()
        self.client.post(self.url, data)
        self.assertEqual(Notification.objects.get().recipient, self.free)
        self.assertEqual(Announcement.objects.count(), 1)

    def test_game_union_and_free_agents(self):
        self.assertEqual(self.preview(audience="games", games=[self.game.pk, self.other.pk], segment="all")["count"], 2)
        self.assertEqual(self.preview(audience="games", games=[self.other.pk], segment="free")["count"], 2)
        self.assertEqual(self.preview(audience="free")["count"], 1)
        for key in ("teams", "captains", "team"):
            self.assertEqual(self.preview(audience=key, teams=[self.team.pk])["count"], 1)

    def test_all_confirmation_and_changed_content(self):
        data = dict(self.data, audience="all", intent="send", token=self.preview(audience="all")["token"])
        self.assertEqual(self.client.post(self.url, data).status_code, 422)
        data.update(confirm_all="on", title="Changed")
        self.assertEqual(self.client.post(self.url, data).status_code, 422)
        self.assertFalse(Notification.objects.exists())
        self.send(audience="all", confirm_all="on")
        self.assertEqual(Notification.objects.count(), User.objects.filter(is_active=True).count())

    def test_permissions_and_tournament_link(self):
        self.client.force_login(self.free)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_login(self.host)
        self.assertEqual(self.client.post(self.url, dict(self.data, intent="preview")).status_code, 422)
        event = dict(audience="event", entry="players", event=self.event.pk, users=[])
        self.send(**event)
        self.assertEqual(Notification.objects.get().url, self.event.get_absolute_url())
        Tournament.objects.filter(pk=self.event.pk).update(organizer=self.admin)
        self.assertEqual(self.client.post(self.url, {**self.data, **event, "intent":"preview"}).status_code, 422)

    def test_moderator_scope(self):
        self.client.force_login(self.mod)
        self.assertEqual(self.client.post(self.url, dict(self.data, intent="preview")).status_code, 422)
        Report.objects.create(reporter=self.free, subject="Issue", details="Help")
        self.send()
        self.assertEqual(self.client.post(self.url, dict(self.data, audience="all", intent="preview")).status_code, 422)
        self.assertEqual(Notification.objects.get().recipient, self.free)

    def test_schedule_recheck_and_cancel(self):
        params = dict(timing="before", hours=1, event=self.event.pk)
        self.send(**params)
        row = Announcement.objects.get()
        self.client.post(reverse("dashboard:cancel_announcement", args=[row.pk]))
        self.send(**params)
        process_due(timezone.now())
        self.assertFalse(Notification.objects.exists())
        process_due(row.scheduled_at)
        process_due(row.scheduled_at)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertTrue(Announcement.objects.filter(status="cancelled").exists())

    def test_draft_and_revoked_permission(self):
        self.client.force_login(self.host)
        data = dict(audience="event", entry="unchecked", event=self.event.pk, users=[], timing="before", hours=6)
        response = self.client.post(self.url, {**self.data, **data, "intent":"draft"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Announcement.objects.get().status, "draft")
        self.send(**data)
        self.host.user_permissions.clear()
        process_due(self.event.start_date - timedelta(hours=5))
        self.assertTrue(Announcement.objects.filter(status="blocked").exists())
        self.assertFalse(Notification.objects.exists())

    @patch("apps.dashboard.services.announcements.send_event_email", return_value=1)
    def test_preference_counts(self, mail):
        NotificationPreference.objects.update_or_create(user=self.free, defaults={"in_app_enabled":False})
        NotificationPreference.objects.update_or_create(user=self.player, defaults={"email_enabled":False})
        params = dict(users=[self.free.pk, self.player.pk], delivery="both")
        result = self.preview(**params)
        self.assertEqual((result["count"], result["app"], result["mail"]), (2, 1, 1))
        with self.captureOnCommitCallbacks(execute=True):
            self.send(**params)
        self.assertEqual(Notification.objects.get().recipient, self.player)
        mail.assert_called_once_with(self.free, "Cup", "Join us")
        self.assertEqual(Announcement.objects.get().email_count, 1)

    def test_email_only_submission(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.send(users=[self.free.pk], delivery="email")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.free.email])
        self.assertIn("Join us", mail.outbox[0].body)
        self.assertFalse(Notification.objects.exists())
        self.assertContains(self.client.get(reverse("dashboard:announcements")), "Inbox delivery is unconfirmed")

    @patch("apps.dashboard.services.announcements.send_event_email", side_effect=[OSError(), 1])
    def test_mail_failure_does_not_skip_next_user(self, sender):
        with self.assertLogs("apps.dashboard.services.announcements", level="ERROR"):
            with self.captureOnCommitCallbacks(execute=True):
                self.send(users=[self.free.pk, self.player.pk], delivery="email")
        row = Announcement.objects.get()
        self.assertEqual((sender.call_count, row.email_failed, row.email_count), (2, 1, 1))

    def test_topic_preference_and_no_unapproved_recipients(self):
        NotificationPreference.objects.update_or_create(
            user=self.free, defaults={"channels": {"tournament": {"app": False}}})
        self.send(audience="players", timing="later", kind="tournament",
                  when=(timezone.localtime() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"))
        row = Announcement.objects.get()
        self.assertEqual(row.recipients, [self.player.pk])
        NotificationPreference.objects.filter(user=self.free).update(channels={})
        process_due(row.scheduled_at)
        self.assertEqual(Notification.objects.get().recipient, self.player)

    def test_draft_edit_and_preview_expansion(self):
        data = dict(self.data, intent="draft", title="", message="")
        self.assertEqual(self.client.post(self.url, data).status_code, 200)
        row = Announcement.objects.get()
        self.url += f"?source={row.pk}"
        self.send()
        row.refresh_from_db()
        self.assertEqual(row.status, "sent")
        self.assertEqual(Announcement.objects.count(), 1)
        preview = self.preview(audience="players")
        User.objects.filter(pk=self.free.pk).update(is_active=False)
        result = self.client.post(self.url, dict(self.data, audience="players", intent="send", token=preview["token"]))
        self.assertEqual(result.status_code, 422)
        self.assertEqual(Notification.objects.count(), 1)

    def test_empty_segment_and_withdrawn_registration(self):
        self.entry.status = "withdrawn"
        self.entry.save()
        result = self.client.post(self.url, dict(self.data, intent="preview", audience="event",
                                                 entry="registered", event=self.event.pk))
        self.assertEqual(result.status_code, 422)
        self.assertFalse(Announcement.objects.exists())
