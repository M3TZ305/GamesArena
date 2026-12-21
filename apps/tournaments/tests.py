from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.test import TestCase
from django.utils import timezone

from apps.games.models import Game
from apps.teams.models import Team
from .models import Tournament
from .services import participants


class TournamentTests(TestCase):
    def setUp(self):
        self.host = self.player("host")
        self.host.user_permissions.add(Permission.objects.get(codename="add_tournament"))
        self.game = Game.objects.create(name="Game", team_size=1, category="sports", platform="pc")
        self.client.force_login(self.host)
        now = timezone.localtime()
        self.data = {"title": "Open Cup", "game": self.game.pk, "description": "Fixture", "rules": "Fair play",
                     "max_teams": 4, "prize_pool": 100,
                     "registration_start": (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                     "registration_end": (now + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                     "start_date": (now + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")}
        self.client.post("/tournaments/create/", self.data)
        self.event = Tournament.objects.get()
        self.url = self.event.get_absolute_url()

    def player(self, name):
        return get_user_model().objects.create_user(name, email=f"{name}@example.org")

    def act(self, user, action, **data):
        self.client.force_login(user)
        return self.client.post(self.url + "action/", {"action": action, **data})

    def team(self, name, player):
        team = Team.objects.create(name=name, tag=name, game=self.game, captain=player)
        team.members.add(player)
        return team

    def test_disputed_bracket_and_podium(self):
        self.test_lifecycle()
        event = self.event
        self.assertContains(self.client.get(self.url), "Semifinal")
        first, second = event.contests.all()
        left, right = first.left.team.captain, first.right.team.captain
        self.assertEqual(self.act(self.host, "report", contest=first.pk, left=3, right=1).status_code, 403)
        self.act(left, "report", contest=first.pk, left=1, right=1)
        first.refresh_from_db()
        self.assertIsNone(first.reporter_id)
        self.act(left, "report", contest=first.pk, left=1, right=0)
        self.assertEqual(self.act(left, "confirm", contest=first.pk).status_code, 403)
        self.act(right, "dispute", contest=first.pk, reason="Reversed")
        self.assertEqual(self.act(left, "resolve", contest=first.pk, left=2, right=0).status_code, 403)
        self.act(self.host, "resolve", contest=first.pk, left=0, right=2)
        for stage in [4, 2, 3]:
            match = event.contests.get(stage=stage, reviewer=None)
            self.act(match.left.team.captain, "report", contest=match.pk, left=2, right=0)
            self.act(match.right.team.captain, "confirm", contest=match.pk)
        event.refresh_from_db()
        self.assertEqual(event.status, "completed")
        self.assertEqual(event.winner, first.right.team)
        self.assertEqual(set(event.registrations.values_list("placement", flat=True)), {1,2,3,4})
        self.assertContains(self.client.get(self.url), "Final standings")
        from apps.teams.models import PlayerCard
        card, _ = PlayerCard.objects.get_or_create(user=right)
        card.public = True
        card.save()
        self.client.force_login(right)
        self.client.post("/teams/community/customize/", {"pins":[event.pk], "availability":"offers"})
        self.assertTrue(card.pinned.filter(pk=event.pk).exists())
        self.assertContains(self.client.get(card.get_absolute_url()), "Trophy cabinet")
        self.assertNotContains(self.client.get(card.get_absolute_url()+"?preview=1"), "Hide card")

    def test_reserve_can_leave_without_changing_lineup(self):
        self.act(self.host, "open")
        self.game.team_size = 2
        self.game.save()
        captain, starter, reserve = [self.player(n) for n in ("cap", "starter", "reserve")]
        team = self.team("ABC", captain)
        team.reserve_slots = 1
        team.save()
        team.members.add(starter, reserve)
        self.act(captain, "register", team=team.pk, players=[captain.pk, self.host.pk])
        self.assertFalse(self.event.registrations.exists())
        self.act(captain, "register", team=team.pk, players=[captain.pk, starter.pk])
        entry = self.event.registrations.get()
        self.act(self.host, "accept", entry=entry.pk)
        self.client.force_login(reserve)
        self.client.post(team.get_absolute_url()+"action/", {"action":"leave"})
        self.assertFalse(team.members.filter(pk=reserve.pk).exists())
        self.assertEqual(set(entry.lineup.values_list("player_id", flat=True)), {starter.pk, captain.pk})

    def test_overdue_bracket_requires_all_matches_and_approvals(self):
        from apps.dashboard.services.statistics import past_end_date
        from .competition import advance

        self.test_lifecycle()
        event = self.event

        now = timezone.now()
        Tournament.objects.filter(pk=event.pk).update(
            registration_start=now - timedelta(days=4), registration_end=now - timedelta(days=3),
            start_date=now - timedelta(days=2), end_date=now - timedelta(days=1),
        )
        event.refresh_from_db()
        overdue = Tournament.objects.filter(pk=event.pk).filter(past_end_date())
        scores = dict(reporter=self.host, reviewer=self.host, left_score=2, right_score=1)
        event.contests.update(**scores)
        advance(event, 4)
        final = event.contests.get(stage=2)
        event.contests.filter(stage=3).update(**scores)
        for changes in ({"left_score": None, "right_score": None, "reviewer": None},
                        {"reviewer": None}, {"reviewer": None, "dispute": "Pending"},
                        {"right_score": 2}):
            with self.subTest(changes=changes):
                event.contests.filter(pk=final.pk).update(**(scores | changes))
                advance(event, 2)
                event.refresh_from_db()
                self.assertEqual(event.status, "ongoing")
                self.assertTrue(overdue.exists())
                self.assertIsNone(event.winner_id)
                self.assertFalse(event.registrations.filter(placement__isnull=False).exists())

        event.contests.filter(pk=final.pk).update(**scores)
        before = list(event.contests.values())
        advance(event, 2)
        event.refresh_from_db()
        self.assertEqual(event.status, "completed")
        self.assertFalse(overdue.exists())
        self.assertEqual(event.winner_id, final.left.team_id)
        self.assertEqual(list(event.contests.values()), before)

    def test_missing_semifinal_blocks_completed_finals(self):
        from .competition import advance

        self.test_lifecycle()
        event = self.event
        scores = dict(reporter=self.host, reviewer=self.host, left_score=1, right_score=0)
        event.contests.update(**scores)
        advance(event, 4)
        event.contests.filter(stage=4, slot=1).delete()
        event.contests.filter(stage__in=[2, 3]).update(**scores)
        advance(event, 3)
        event.refresh_from_db()
        self.assertEqual(event.status, "ongoing")
        self.assertIsNone(event.winner_id)

    def test_completion_waits_for_every_result(self):
        from .competition import advance
        self.test_lifecycle()
        event = self.event
        event.contests.filter(stage=4).update(reporter=self.host, reviewer=self.host, left_score=2, right_score=0)
        advance(event, 4)
        pending = event.contests.filter(stage=4).first()
        event.contests.filter(pk=pending.pk).update(reviewer=None, dispute="Review")
        event.contests.filter(stage__in=[2, 3]).update(reporter=self.host, reviewer=self.host, left_score=2, right_score=0)
        advance(event, 2)
        event.refresh_from_db()
        self.assertEqual(event.status, "ongoing")
        self.assertIsNone(event.winner_id)
        event.contests.filter(pk=pending.pk).update(reviewer=self.host, left_score=None)
        advance(event, 2)
        event.refresh_from_db()
        self.assertEqual(event.status, "ongoing")
        event.contests.filter(pk=pending.pk).update(left_score=2, reporter=None)
        advance(event, 2)
        event.refresh_from_db()
        self.assertEqual(event.status, "ongoing")
        event.contests.filter(pk=pending.pk).update(reporter=self.host)
        advance(event, 4)
        event.refresh_from_db()
        pending.refresh_from_db()
        self.assertEqual(event.status, "completed")
        self.assertEqual(event.contests.count(), 4)
        self.assertEqual(pending.dispute, "Review")
        self.assertEqual((pending.left_score, pending.right_score), (2, 0))

    def test_host_cannot_enter_or_approve_own_team(self):
        self.act(self.host, "open")
        team = self.team("Host", self.host)
        self.assertEqual(self.act(self.host, "register", team=team.pk).status_code, 403)
        self.assertFalse(self.event.registrations.exists())
        entry = self.event.registrations.create(team=team, status="pending")
        self.assertContains(self.client.get(self.url), "You cannot approve your own entry.")
        self.assertEqual(self.act(self.host, "accept", entry=entry.pk).status_code, 403)
        entry.refresh_from_db()
        self.assertEqual(entry.status, "pending")

    def test_role_change_blocks_pending_registration(self):
        self.act(self.host, "open")
        captain = self.player("competitor")
        team = self.team("Club", captain)
        self.act(captain, "register", team=team.pk)
        entry = self.event.registrations.get()
        captain.groups.add(Group.objects.get_or_create(name="Moderator")[0])
        self.act(self.host, "accept", entry=entry.pk)
        entry.refresh_from_db()
        self.assertEqual(entry.status, "pending")
        self.assertEqual(self.act(captain, "waitlist", team=team.pk).status_code, 403)

    def test_lifecycle(self):
        self.assertContains(self.client.get(self.url), "Publish")
        self.act(self.host, "open")
        for i in range(4):
            user = self.player(f"user{i}")
            team = self.team(f"T{i}", user)
            self.act(user, "register", team=team.pk)
            self.act(user, "register", team=team.pk)
            entry = self.event.registrations.get(team=team)
            self.assertContains(self.client.get(self.url), "Pending")
            self.act(self.host, "accept", entry=entry.pk)
        self.assertEqual(participants(self.event).count(), 4)
        self.act(self.host, "closed")
        self.act(self.host, "ongoing")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "ongoing")
        self.assertEqual(self.act(user, "withdraw", team=team.pk).status_code, 403)

    def test_owner_must_confirm_draft_deletion(self):
        url = self.url + "delete/"
        self.assertContains(self.client.get(url), "Keep draft")
        self.client.post(url, {})
        self.assertTrue(Tournament.objects.filter(pk=self.event.pk).exists())
        self.assertEqual(self.client.post(url, {"confirm": self.event.pk}).status_code, 302)
        self.assertFalse(Tournament.objects.filter(pk=self.event.pk).exists())
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_match_evidence_requires_participation_or_review_rights(self):
        from tempfile import TemporaryDirectory
        from django.core.files.base import ContentFile
        from django.urls import reverse

        self.test_lifecycle()
        match = self.event.contests.first()
        with TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            match.proof.save("result.png", ContentFile(b"sample"))
            url = reverse("tournaments:evidence", args=[match.pk])
            self.client.force_login(self.player("outsider"))
            self.assertEqual(self.client.get(url).status_code, 404)
            self.client.force_login(match.left.team.captain)
            response = self.client.get(url)
            self.assertEqual(b"".join(response.streaming_content), b"sample")
            response.close()

    def test_private_draft_and_owner(self):
        actor = self.player("other")
        self.client.force_login(actor)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get("/tournaments/create/").status_code, 403)
        self.act(self.host, "open")
        self.assertEqual(self.act(actor, "cancelled").status_code, 403)
        self.assertEqual(self.client.post(self.url + "delete/").status_code, 404)
        self.act(self.host, "closed")
        self.act(self.host, "ongoing")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "closed")

    def test_duplicate_player_and_withdrawal(self):
        self.act(self.host, "open")
        user = self.player("player")
        first = self.team("AA", user)
        second = self.team("BB", user)
        self.act(user, "register", team=first.pk)
        self.act(user, "register", team=second.pk)
        self.assertEqual(self.event.registrations.count(), 1)
        self.act(user, "withdraw", team=first.pk)
        self.act(user, "register", team=second.pk)
        self.assertEqual(self.event.registrations.get(status="pending").team, second)

    def test_invalid_form_keeps_input(self):
        response = self.client.post("/tournaments/create/", {**self.data, "prize_pool": -1})
        self.assertContains(response, "Open Cup")
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Tournament.objects.count(), 1)

    def test_registration_checks_and_locked_roster(self):
        self.act(self.host, "open")
        user = self.player("captain")
        team = self.team("AAA", user)
        self.game.team_size = 2
        self.game.save()
        self.act(user, "register", team=team.pk)
        self.assertFalse(self.event.registrations.exists())
        other = self.player("member")
        team.members.add(other)
        self.act(user, "register", team=team.pk)
        self.assertEqual(self.event.registrations.count(), 1)
        self.client.force_login(other)
        self.client.post(team.get_absolute_url() + "action/", {"action": "leave"})
        self.assertEqual(team.members.count(), 2)
        self.assertEqual(self.act(other, "withdraw", team=team.pk).status_code, 403)

    def test_expired_event_and_bad_id(self):
        self.act(self.host, "open")
        user = self.player("captain")
        team = self.team("AAA", user)
        self.event.registration_start = timezone.now() - timedelta(days=2)
        self.event.registration_end = timezone.now() - timedelta(hours=1)
        self.event.save(update_fields=["registration_start", "registration_end"])
        self.act(user, "register", team=team.pk)
        self.assertFalse(self.event.registrations.exists())
        self.assertEqual(self.act(user, "register", team="abc").status_code, 302)
        self.assertNotContains(self.client.get("/tournaments/?scope=open"), self.event.title)

    def test_public_filter_and_review(self):
        self.act(self.host, "open")
        user = self.player("captain")
        team = self.team("Test", user)
        self.assertContains(self.client.get("/tournaments/?scope=open"), self.event.title)
        self.act(user, "register", team=team.pk)
        self.client.force_login(self.host)
        self.assertContains(self.client.get(self.url), "Approve")
        entry = self.event.registrations.get()
        self.act(self.host, "reject", entry=entry.pk, reason="Review team name")
        self.client.force_login(user)
        self.assertContains(self.client.get(self.url), "Review team name")
        self.client.logout()
        self.assertNotContains(self.client.get(self.url), "Review team name")

    def test_entries_are_separate_from_hosting(self):
        self.act(self.host, "open")
        captain = self.player("captain")
        team = self.team("TEAM", captain)
        self.act(captain, "register", team=team.pk)
        mine = "/tournaments/?scope=mine"
        hosting = "/tournaments/?scope=hosting"
        self.assertContains(self.client.get(mine), self.event.title)
        self.assertNotContains(self.client.get(hosting), self.event.title)
        self.client.force_login(self.host)
        self.assertNotContains(self.client.get(mine), self.event.title)
        self.assertContains(self.client.get(hosting), "1 awaiting review")
        self.act(captain, "withdraw", team=team.pk)
        self.assertNotContains(self.client.get(mine), self.event.title)

    def test_revoked_organizer_cannot_change_existing_event(self):
        self.host.user_permissions.clear()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url + "delete/").status_code, 404)
        self.event.status = "open"
        self.event.save()
        self.assertNotContains(self.client.get(self.url), "Organizer controls")
        self.assertEqual(self.act(self.host, "closed").status_code, 403)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "open")

    def test_organizer_menu_destination(self):
        self.assertRedirects(self.client.get("/tournaments/organizer/dashboard/"), "/tournaments/?scope=hosting")
        self.client.force_login(self.player("regular"))
        self.assertEqual(self.client.get("/tournaments/organizer/dashboard/").status_code, 403)

    def test_prizes_and_direct_publish(self):
        url = "/tournaments/create/"
        invalid = self.client.post(url, {**self.data, "first": 60, "second": 50})
        self.assertContains(invalid, "add up")
        self.client.post(url, {**self.data, "title": "League", "first": 60,
                               "second": 30, "third": 10, "publish": 1})
        event = Tournament.objects.get(title="League")
        self.assertEqual(event.status, "open")
        self.assertEqual(list(event.prizes.values_list("amount", flat=True)), [60, 30, 10])

    def test_schedule_overlap(self):
        self.act(self.host, "open")
        self.client.post("/tournaments/create/", {**self.data, "title": "Conflict", "publish": 1})
        captain = self.player("lead")
        team = self.team("AA", captain)
        self.act(captain, "register", team=team.pk)
        other = Tournament.objects.get(title="Conflict")
        self.client.post(other.get_absolute_url() + "action/", {"action": "register", "team": team.pk})
        self.assertFalse(other.registrations.exists())
        self.assertContains(self.client.get(other.get_absolute_url()), "Schedule conflict")
        self.assertNotContains(self.client.get("/tournaments/?eligible=1"), "Conflict")

    def test_expired_offer_passes_to_next_captain(self):
        self.act(self.host, "open")
        teams = [self.team(f"T{i}", self.player(f"lead{i}")) for i in range(6)]
        for team in teams[:4]:
            self.event.registrations.create(team=team, status="accepted")
        for team in teams[4:]:
            self.act(team.captain, "waitlist", team=team.pk)
        self.act(teams[0].captain, "withdraw", team=teams[0].pk)
        first = self.event.registrations.get(team=teams[4])
        self.assertIsNotNone(first.offer_until)
        self.act(teams[5].captain, "claim", team=teams[5].pk)
        self.assertEqual(participants(self.event).count(), 3)
        first.offer_until = timezone.now() - timedelta(seconds=2)
        first.save()
        self.act(teams[5].captain, "claim", team=teams[5].pk)
        self.assertEqual(participants(self.event).count(), 4)
        first.refresh_from_db()
        self.assertEqual(first.status, "withdrawn")

    def test_checkin_and_launch(self):
        now = timezone.now()
        self.event.registration_end = now - timedelta(hours=2)
        self.event.check_in_start = now - timedelta(hours=1)
        self.event.check_in_end = now + timedelta(hours=1)
        self.event.status = "closed"
        self.event.save()
        teams = [self.team(f"S{i}", self.player(f"lead{i}")) for i in range(4)]
        for team in teams:
            self.event.registrations.create(team=team, status="accepted")
        self.act(self.host, "ongoing")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "closed")
        for team in teams:
            self.act(team.captain, "checkin", team=team.pk)
        self.act(self.host, "ongoing")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "ongoing")

    def test_bookmarks_export_and_updates(self):
        self.act(self.host, "open")
        player = self.player("visitor")
        self.act(player, "save")
        self.assertContains(self.client.get("/tournaments/?scope=saved"), self.event.title)
        self.assertEqual(self.client.get(self.url + "participants.csv").status_code, 403)
        self.assertEqual(self.act(player, "announce", body="Hi").status_code, 403)
        self.act(self.host, "announce", body="Doors open", pinned="on")
        self.assertContains(self.client.get(self.url), "Doors open")
        self.assertNotContains(self.client.get("/tournaments/?scope=saved"), self.event.title)
        self.assertContains(self.client.get(self.url + "participants.csv"), "Captain")

    def test_recruit_and_filter(self):
        self.game.team_size = 3
        self.game.save()
        self.act(self.host, "open")
        captain = self.player("recruiter")
        team = self.team("Z9", captain)
        self.act(captain, "recruit", team=team.pk)
        self.client.force_login(self.player("viewer"))
        self.assertContains(self.client.get(self.url), "Request to join")
        self.assertNotContains(self.client.get("/tournaments/?mode=lan"), self.event.title)
        self.assertContains(self.client.get("/tournaments/?region=sa&size=3"), self.event.title)

    def test_editor_opens_unbound(self):
        response = self.client.get("/tournaments/create/")
        self.assertFalse(response.context["form"].is_bound)
        self.assertContains(response, 'name="prize_pool" value="0"')
        self.assertContains(self.client.get(self.url + "edit/"), 'value="Open Cup"')
