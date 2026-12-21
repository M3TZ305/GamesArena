from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase

from apps.games.models import Game
from .models import Team


class TeamTests(TestCase):
    def setUp(self):
        self.captain, self.player, self.other = [
            get_user_model().objects.create_user(n, email=f"{n}@example.org") for n in ("cap", "user", "other")
        ]
        self.game = Game.objects.create(name="Game", team_size=2, category="sports", platform="pc")
        self.client.force_login(self.captain)
        self.client.post("/teams/create/", {"name": "Orbit", "tag": "orb", "game": self.game.pk, "is_recruiting": "on"})
        self.team = Team.objects.get()
        self.url = "/teams/orbit/action/"

    def test_unavailable_friendly_feedback(self):
        for key in ["", "99999"]:
            response = self.client.post("/teams/orbit/friendly/", {"action": "accept", "id": key}, follow=True)
            self.assertContains(response, "This friendly is no longer available")
            self.assertContains(response, "alert-danger")

    def test_invite_permissions_and_capacity(self):
        self.assertEqual(self.team.members.get(), self.captain)
        self.client.post(self.url, {"action": "invite", "username": "user"})
        self.client.post(self.url, {"action": "invite", "username": "user"})
        entry = self.team.requests.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.url, {"action": "accept", "id": entry.pk}).status_code, 403)
        self.assertEqual(self.client.get("/teams/orbit/edit/").status_code, 404)
        self.client.force_login(self.player)
        self.assertContains(self.client.get("/teams/orbit/"), "Accept")
        self.client.post(self.url, {"action": "accept", "id": entry.pk})
        self.assertEqual(self.team.members.count(), 2)
        self.client.force_login(self.other)
        self.client.post(self.url, {"action": "join"})
        self.assertFalse(self.team.requests.filter(status="pending").exists())

    def test_staff_cannot_create_join_or_take_over_an_invitation(self):
        self.client.post(self.url, {"action": "invite", "username": self.player.username})
        invite = self.team.requests.get()
        for role, person in (("Moderator", self.player), ("Organizers", self.other)):
            person.groups.add(Group.objects.get_or_create(name=role)[0])
            self.client.force_login(person)
            self.assertNotContains(self.client.get("/teams/"), 'href="/teams/create/"')
            self.assertEqual(self.client.get("/teams/create/").status_code, 403)
            self.assertEqual(self.client.post("/teams/create/", {
                "name": "New Club", "tag": "CL", "game": self.game.pk,
            }).status_code, 403)
            self.assertEqual(self.client.post(self.url, {"action": "join"}).status_code, 403)
        self.client.force_login(self.player)
        self.assertEqual(self.client.post(self.url, {"action": "accept", "id": invite.pk}).status_code, 403)
        self.assertEqual(self.team.members.count(), 1)
        self.assertEqual(Team.objects.count(), 1)

    def test_duplicate_team_fields_have_friendly_errors(self):
        page = self.client.post("/teams/create/", {"name": "ORBIT", "tag": "orb", "game": self.game.pk})
        self.assertContains(page, "This team name is already taken.")
        self.assertContains(page, "This team tag is already taken.")
        self.assertNotContains(page, "unique_team_name")

    def test_join_and_transfer(self):
        self.client.force_login(self.player)
        self.client.post(self.url, {"action": "join"})
        self.client.force_login(self.captain)
        self.client.post(self.url, {"action": "accept", "id": self.team.requests.get().pk})
        self.client.post(self.url, {"action": "leave"})
        self.assertEqual(self.team.members.count(), 2)
        self.client.post(self.url, {"action": "transfer", "id": self.player.pk})
        self.team.refresh_from_db()
        self.assertEqual(self.team.captain, self.player)
        self.client.post(self.url, {"action": "leave"})
        self.assertEqual(self.team.members.get(), self.player)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_private_request_inbox(self):
        self.client.post(self.url, {"action": "invite", "username": "user"})
        inbox = "/teams/?scope=requests"
        self.assertContains(self.client.get(inbox), "Invitation sent to user")
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(inbox), "Orbit")
        self.client.force_login(self.player)
        self.assertContains(self.client.get(inbox), "You were invited")
        response = self.client.post(self.url, {
            "action": "accept", "source": "inbox", "id": self.team.requests.get().pk,
        })
        self.assertRedirects(response, inbox)
        self.assertNotContains(self.client.get(inbox), "You were invited")
        self.assertContains(self.client.get("/teams/?scope=mine"), "Orbit")

    def test_captain_can_review_inbox_and_search_by_tag(self):
        self.team.tag = "XYZ"
        self.team.save()
        self.client.force_login(self.player)
        self.client.post(self.url, {"action": "join"})
        self.assertContains(self.client.get("/teams/?q=xyz"), "Orbit")
        self.client.force_login(self.captain)
        self.assertContains(self.client.get("/teams/?scope=requests"), "user requested to join")


class TeamHubTests(TestCase):
    def setUp(self):
        from django.core.management import call_command
        from django.utils import timezone
        from datetime import timedelta
        from apps.tournaments.models import Tournament

        call_command("seed_arena")
        self.cap, self.player, self.outsider = [
            get_user_model().objects.create_user(n, email=f"{n}@test.org") for n in ("leader", "member", "guest")
        ]
        self.game = Game.objects.get(slug="fortnite")
        self.mode = self.game.modes.get(team_size=2)
        self.role = self.game.roles.first()
        self.client.force_login(self.cap)
        self.data = {"name": "Orbit", "tag": "orb", "game": self.game.pk, "game_mode": self.mode.pk,
                     "is_recruiting": "on", "platform": "PC", "days": ["Friday"], "window": "Evenings",
                     "skill": "Advanced", "region": "KSA", "language": "Arabic", "wanted_roles": [self.role.pk]}
        self.client.post("/teams/create/", self.data)
        self.team = Team.objects.get()
        self.path = self.team.get_absolute_url()
        self.url = self.path + "action/"
        now = timezone.now()
        self.event = Tournament.objects.create(
            title="Duo Cup", game=self.game, game_mode=self.mode, organizer=self.outsider,
            registration_start=now - timedelta(days=1), registration_end=now + timedelta(days=1),
            start_date=now + timedelta(days=2), status="open")

    def act(self, action, **kwargs):
        return self.client.post(self.url, {"action": action, **kwargs})

    def test_recruitment_uses_active_game_roles_and_captain_choices(self):
        url = self.path + "?tab=recruit"
        response = self.client.get(url)
        self.assertEqual(response.context["team"].recruitment_roles, [self.role])
        self.assertContains(response, "Requested roles")
        self.team.wanted_roles.clear()
        self.team.roster.update(role=self.role)
        available = self.game.roles.exclude(pk=self.role.pk).first()
        response = self.client.get(url)
        roles = response.context["team"].recruitment_roles
        self.assertIn(available, roles)
        self.assertNotIn(self.role, roles)
        self.assertContains(response, f"?tab=recruit&amp;role={available.pk}")
        self.assertNotContains(response, "Any role")
        self.client.logout()
        response = self.client.get("/teams/", {"game": self.game.slug, "role": available.pk})
        self.assertContains(response, self.path)
        self.assertNotContains(self.client.get(url), "Invite player")
        available.is_active = False
        available.save(update_fields=["is_active"])
        self.assertNotIn(available, self.client.get(url).context["team"].recruitment_roles)

    def test_reserves_cover_current_roles_without_claiming_extra_vacancies(self):
        self.team.members.add(self.player)
        self.team.roster.update(role=self.role)
        self.team.wanted_roles.clear()
        url = self.path + "?tab=recruit"
        self.assertContains(self.client.get(url), "Roster roles")
        self.team.reserve_slots = 1
        self.team.save(update_fields=["reserve_slots"])
        response = self.client.get(url)
        self.assertContains(response, "Reserve coverage")
        self.assertEqual(response.context["team"].vacancies, 1)
        self.assertEqual(response.context["team"].recruitment_roles, [self.role])

    def test_ready_check_reschedule_and_access(self):
        from datetime import timedelta
        self.team.members.add(self.player)
        entry = self.event.registrations.create(team=self.team, status="accepted")
        self.client.force_login(self.player)
        self.assertEqual(self.act("start_check", event=self.event.pk).status_code, 403)
        self.client.force_login(self.cap)
        self.act("start_check", event=self.event.pk)
        self.act("start_check", event=self.event.pk)
        check = entry.ready_checks.get()
        self.assertEqual(check.answers.count(), 2)
        self.assertContains(self.client.get(self.path+"?tab=events"), "Ready check")
        self.client = self.client_class()
        self.client.force_login(self.outsider)
        self.assertNotContains(self.client.get(self.path+"?tab=events"), "Ready check")
        self.assertEqual(self.act("answer", event=self.event.pk, round=check.pk, answer="ready").status_code, 403)
        self.client.force_login(self.player)
        self.assertContains(self.client.get("/teams/"), "Confirm attendance")
        self.act("answer", event=self.event.pk, round=check.pk, answer="ready", player=self.cap.pk)
        self.assertEqual(check.answers.get(player=self.cap).answer, "pending")
        self.assertEqual(check.answers.get(player=self.player).answer, "ready")
        entry.refresh_from_db()
        self.assertIsNone(entry.checked_in_at)
        self.event.start_date += timedelta(days=1)
        self.event.save()
        self.act("answer", event=self.event.pk, round=check.pk, answer="unavailable")
        self.assertEqual(check.answers.get(player=self.player).answer, "ready")
        self.client.force_login(self.cap)
        self.act("start_check", event=self.event.pk)
        self.assertEqual(entry.ready_checks.count(), 2)
        self.assertEqual(entry.ready_checks.get(current=True).answers.filter(answer="pending").count(), 2)
        self.assertContains(self.client.get(self.path+"?tab=events"), "Previous check")

    def test_last_seat_and_history(self):
        for p in (self.player, self.outsider):
            self.act("invite", username=p.username)
        self.client.force_login(self.player)
        self.act("accept", id=self.team.requests.get(user=self.player).pk)
        self.client.force_login(self.outsider)
        self.act("accept", id=self.team.requests.get(user=self.outsider).pk)
        self.assertEqual(self.team.members.count(), 2)
        self.assertEqual(self.team.requests.get(user=self.outsider).status, "cancelled")
        self.assertContains(self.client.get("/teams/?scope=requests&box=history"), "Cancelled")
        self.assertNotContains(self.client.get("/teams/?scope=open"), "Orbit")

    def test_roles_lock_and_permissions(self):
        seat = self.team.roster.get()
        self.act("role", id=seat.pk, role=Game.objects.get(slug="overwatch").roles.first().pk)
        seat.refresh_from_db()
        self.assertIsNone(seat.role)
        self.act("role", id=seat.pk, role=self.role.pk)
        self.client.force_login(self.outsider)
        self.assertEqual(self.act("role", id=seat.pk, role="").status_code, 403)
        self.assertNotContains(self.client.get(self.path+"?tab=manage"), "Captain controls")
        self.client.force_login(self.cap)
        self.team.members.add(self.player)
        self.event.registrations.create(team=self.team, status="accepted")
        self.act("role", id=seat.pk, role="")
        seat.refresh_from_db()
        self.assertEqual(seat.role, self.role)
        self.client.post(self.path+"delete/")
        self.assertTrue(Team.objects.filter(pk=self.team.pk).exists())
        self.client.force_login(self.outsider)
        self.assertNotContains(self.client.get(self.path+"?tab=activity"), "Lineup:")

    def test_matching_filters_and_privacy(self):
        profile = self.game.players.create(user=self.player, alias="Scout42", platform="PC", preferred_mode=self.mode,
            region="KSA", language="Arabic", skill="Advanced", availability="Friday evenings")
        profile.roles.add(self.role)
        self.assertNotContains(self.client.get("/teams/?scope=players"), "Scout42")
        profile.looking = True
        profile.save()
        self.assertContains(self.client.get(self.path+"?tab=recruit"), "Scout42")
        self.client.force_login(self.player)
        self.assertContains(self.client.get("/teams/?scope=fit"), "100%")
        profile.availability = "Sunday mornings"
        profile.save()
        # No shared goal: role, mode and skill match (70 out of 90 comparable points).
        self.assertContains(self.client.get("/teams/?scope=fit"), "78%")
        self.act("save")
        self.assertContains(self.client.get("/teams/?scope=saved"), "Orbit")
        self.client.force_login(self.outsider)
        self.assertNotContains(self.client.get("/teams/?scope=saved"), "Orbit")
        for sort in ("wins", "active", "spots", "fit"):
            self.assertContains(self.client.get("/teams/", {"game": "fortnite", "role": self.role.pk,
                "mode": self.mode.pk, "spots": 1, "sort": sort, "platform": "PC"}), "Orbit")
        self.assertNotContains(self.client.get("/teams/?spots=2"), "Orbit")
        self.client.logout()
        self.assertEqual(self.client.get("/teams/?scope=players").status_code, 302)
        self.assertContains(self.client.get("/teams/"), "Orbit")

    def test_edit_preferences_and_registration(self):
        self.assertContains(self.client.get(self.path+"edit/"), "Practice days")
        self.client.post(self.path+"edit/", {**self.data, "window": "", "name": "Invalid"})
        self.team.refresh_from_db()
        self.assertEqual(self.team.name, "Orbit")
        self.assertEqual(self.team.schedule.get().window, "Evenings")
        self.assertContains(self.client.get(self.path+"?tab=events"), "Find missing players")
        self.team.members.add(self.player)
        self.assertContains(self.client.get(self.path+"?tab=events"), "Register team")
        self.client.post(self.event.get_absolute_url()+"action/", {"action": "register", "team": self.team.pk})
        self.assertEqual(self.team.registrations.get().status, "pending")
        for tab in ("overview", "roster", "events", "trophies", "activity", "manage", "recruit"):
            self.assertEqual(self.client.get(self.path, {"tab": tab}).status_code, 200)

    def test_invite_from_free_agents_and_winner_log(self):
        profile = self.game.players.create(user=self.player, alias="Scout", platform="PC", preferred_mode=self.mode,
            region="KSA", language="Arabic", skill="Advanced", availability="Friday evenings", looking=True)
        self.assertContains(self.client.get("/teams/?scope=players"), "Team inviting Scout")
        response = self.client.post("/games/fortnite/invite/", {"team": self.team.pk, "profile": profile.pk,
                                                               "origin": "agents"})
        self.assertRedirects(response, "/teams/?scope=players&game=fortnite")
        self.assertEqual(self.team.requests.get().user, self.player)
        self.event.winner = self.team
        self.event.status = "completed"
        self.event.save()
        self.event.save()
        self.assertEqual(self.team.activity.filter(message="Won Duo Cup.").count(), 1)
        self.assertContains(self.client.get(self.path+"?tab=trophies"), "Duo Cup")

    def test_empty_directory_and_invalid_filters(self):
        self.team.delete()
        for scope in ("", "mine", "fit", "requests", "players", "saved", "open"):
            self.assertEqual(self.client.get("/teams/", {"scope": scope}).status_code, 200)
        self.assertContains(self.client.get("/teams/"), "Find your")
        self.assertContains(self.client.get("/teams/?game=fortnite&mode=999999"), "Select a valid choice")
        self.client.logout()
        self.assertContains(self.client.get("/teams/"), "Find your")
