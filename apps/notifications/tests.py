from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.utils import timezone

from apps.games.models import Game
from apps.teams.models import Team, PlayerCard
from apps.teams.services import act
from apps.tournaments.models import Tournament
from .management.commands.notify_reminders import deliver
from .models import Notification, NotificationPreference
from .services.events import notify_team
from .services.in_app import create_notification


class InboxTests(TestCase):
    def setUp(self):
        self.user, self.other = [get_user_model().objects.create_user(name, email=name+"@example.org")
                                 for name in ("reader", "captain")]
        self.client.force_login(self.user)
        self.game = Game.objects.create(name="Test", category="sports", team_size=2, platform="pc")
        self.team = Team.objects.create(game=self.game, captain=self.other, name="Orbit", tag="ORB")
        self.team.members.add(self.other)

    def note(self, category="team", recipient=None):
        return create_notification(recipient=recipient or self.user, category=category,
                                   title="Team news", message="Sample")

    def post(self, n, action, **data):
        return self.client.post(f"/notifications/{n.pk}/{action}/", data,
                                HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_action_feedback_matches_affected_rows(self):
        notice = self.note()
        self.assertEqual(self.post(notice, "read").json()["message"], "Notification marked as read.")
        path = "/notifications/actions/delete-selected/"
        options = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        result = self.client.post(path, {"selected": [notice.pk]}, **options)
        self.assertEqual(result.json()["message"], "Deleted 1 notification.")
        repeated = self.client.post(path, {"selected": [notice.pk]}, **options)
        self.assertEqual(repeated.status_code, 409)
        self.assertIn("error", repeated.json())

    def test_ownership_and_csrf(self):
        n = self.note(recipient=self.other)
        for op in ("read", "unread", "open", "delete", "respond"):
            self.assertEqual(self.post(n, op).status_code, 404)
        c = Client(enforce_csrf_checks=True)
        c.force_login(self.user)
        self.assertEqual(c.post("/notifications/actions/read-all/").status_code, 403)

    def test_links(self):
        with self.assertRaises(ValidationError):
            create_notification(recipient=self.user, title="Bad", message="Bad", url="//example.org/")
        n = self.note()
        n.url = self.team.get_absolute_url()
        n.save()
        self.assertEqual(self.post(n, "open").json()["redirect_to"], n.url)

    def test_read_and_filters(self):
        n = self.note()
        self.assertEqual(self.post(n, "read").json()["unread_count"], 0)
        self.assertEqual(self.post(n, "unread").json()["unread_count"], 1)
        response = self.client.post(f"/notifications/{n.pk}/read/?category=team&sort=oldest")
        self.assertEqual(response.url, "/notifications/?category=team&sort=oldest")
        result = self.client.get("/notifications/dropdown/?status=count").json()
        self.assertNotIn("html", result)
        self.assertEqual(result["unread_count"], 0)

    def test_bulk_scope(self):
        self.note()
        b, c = self.note("match"), self.note(recipient=self.other)
        self.client.post("/notifications/actions/read-all/")
        self.client.post("/notifications/actions/delete-read/?category=team", {"expected":"1"})
        self.assertEqual(set(Notification.objects.values_list("pk", flat=True)), {b.pk,c.pk})
        self.client.post("/notifications/actions/delete-selected/", {"selected":[b.pk,c.pk]})
        self.assertEqual(Notification.objects.get().recipient, self.other)

    def test_live_invitation_and_replay(self):
        act(self.team.pk, self.other, "invite", {"username":self.user.username})
        notice = self.user.notifications.get()
        self.assertContains(self.client.get("/notifications/?status=action"), "Accept")
        self.assertEqual(self.post(notice,"respond",decision="accept").status_code,200)
        self.assertTrue(self.team.members.filter(pk=self.user.pk).exists())
        self.assertEqual(self.post(notice,"respond",decision="accept").status_code,409)

    def test_cancelled_invitation(self):
        act(self.team.pk,self.other,"invite",{"username":self.user.username})
        n = self.user.notifications.get()
        self.team.requests.update(status="cancelled")
        self.assertEqual(self.post(n,"respond",decision="accept").status_code,409)
        self.assertContains(self.client.get("/notifications/"), "no longer available")

    def test_channel_preferences(self):
        NotificationPreference.objects.create(user=self.user, channels={"team":{"app":False,"email":False}})
        with self.captureOnCommitCallbacks() as callbacks:
            notify_team(self.user,self.team,"hello","news")
        self.assertEqual(callbacks, [])
        self.assertFalse(self.user.notifications.exists())

    def test_demo_inbox_only(self):
        PlayerCard.objects.update_or_create(user=self.user,defaults={"demo_index":123})
        with self.captureOnCommitCallbacks() as callbacks:
            notify_team(self.user,self.team,"hello","news")
        self.assertEqual(callbacks, [])
        self.assertEqual(self.user.notifications.count(),1)

    def test_reminders_once_and_checkin(self):
        now = timezone.now()
        event = Tournament.objects.create(game=self.game, title="Cup", organizer=self.user,
            status="closed", registration_start=now-timedelta(days=2), registration_end=now-timedelta(hours=2),
            start_date=now+timedelta(minutes=40), check_in_start=now-timedelta(minutes=10),
            check_in_end=now+timedelta(minutes=8))
        entry = event.registrations.create(team=self.team,status="accepted")
        self.assertEqual(deliver(now),2)
        self.assertEqual(deliver(now),0)
        self.client.force_login(self.other)
        notice = self.other.notifications.get(action_kind="checkin")
        self.assertEqual(self.post(notice,"respond",decision="checkin").status_code,200)
        entry.refresh_from_db()
        self.assertIsNotNone(entry.checked_in_at)

    def test_join_request_group_and_approval(self):
        second = get_user_model().objects.create_user("member2", email="member2@example.org")
        act(self.team.pk, self.user, "join", {})
        act(self.team.pk, second, "join", {})
        self.client.force_login(self.other)
        self.assertContains(self.client.get("/notifications/"), "2 join requests")
        n = self.other.notifications.first()
        self.assertEqual(self.post(n, "respond", decision="accept").status_code, 200)
        self.assertEqual(self.client.get("/notifications/?status=action").context["required"],0)

    def test_preferences_roundtrip(self):
        from .forms import NotificationPreferencesForm
        form = NotificationPreferencesForm({"preferences_present":"1","channel_matrix":"1",
            "in_app_enabled":"on","email_enabled":"on","invite_app":"on"})
        self.assertTrue(form.is_valid())
        form.save_notification_preferences(self.user)
        with self.captureOnCommitCallbacks() as callbacks:
            notify_team(self.user,self.team,"invite","test",topic="invite")
            notify_team(self.user,self.team,"join","test",topic="join")
        self.assertEqual(self.user.notifications.get().title,"invite")
        self.assertEqual(callbacks, [])

    def test_early_checkin_local_without_email(self):
        now = timezone.now()
        event = Tournament.objects.create(
            game=self.game, title="Early check-in", organizer=self.user,
            status="closed", registration_start=now-timedelta(days=2),
            registration_end=now-timedelta(hours=2), start_date=now+timedelta(days=3),
            check_in_start=now-timedelta(hours=1), check_in_end=now+timedelta(hours=2),
        )
        event.registrations.create(team=self.team, status="accepted")
        with self.captureOnCommitCallbacks() as callbacks:
            self.assertEqual(deliver(now, email=False), 1)
            self.assertEqual(deliver(now, email=False), 0)
        self.assertEqual(callbacks, [])
        self.assertEqual(self.other.notifications.get().action_kind, "checkin")

    def test_local_reminder_loop(self):
        from unittest.mock import Mock, patch
        from .apps import local_reminders

        stop = Mock()
        stop.is_set.side_effect = [False, False, True]
        with patch("apps.notifications.apps.connections"), patch(
            "apps.notifications.management.commands.notify_reminders.deliver",
            side_effect=[RuntimeError("temporary failure"), 1],
        ) as send, self.assertLogs("apps.notifications.apps", level="ERROR"):
            local_reminders(stop)
        self.assertEqual(send.call_count, 2)
        self.assertTrue(all(call.kwargs == {"email": False} for call in send.call_args_list))
        stop.wait.assert_called_with(60)
