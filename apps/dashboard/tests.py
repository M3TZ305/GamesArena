from datetime import timedelta
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User, PermissionOverride
from apps.games.models import Game
from apps.moderation.services import ban_user
from apps.teams.models import PlayerCard, Team, TournamentRoster
from apps.tournaments.models import Tournament, TournamentRegistration
from .models import AuditLog, Report
from .services.statistics import get_player_statistics
from .views.management import MODULES


class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def member(name, role):
            user = User.objects.create_user(name, email=f"{name}@example.org")
            user.groups.add(Group.objects.get_or_create(name=role)[0])
            return user

        cls.admin = member("operator", "Administrator")
        cls.root = User.objects.create_superuser("owner", email="root@example.org")
        cls.player = member("rookie", "Player")
        cls.mod = member("reviewer", "Moderator")
        cls.host = member("host", "Organizers")
        cls.host.user_permissions.add(Permission.objects.get(codename="add_tournament"))
        cls.admin.user_permissions.add(*Permission.objects.filter(codename__in=[
            "view_user", "change_user", "view_team", "view_tournamentregistration",
            "view_tournament", "view_contest",
        ]))
        cls.game = Game.objects.create(name="Arena", category="sports", platform="pc", team_size=2)
        now = timezone.now()
        cls.event = Tournament.objects.create(
            title="Open cup", game=cls.game, organizer=cls.host, registration_start=now,
            registration_end=now + timedelta(days=1), start_date=now + timedelta(days=2), status="open")
        cls.team = Team.objects.create(name="Falcons", tag="FL", game=cls.game, captain=cls.player)
        cls.team.members.add(cls.player)
        cls.entry = TournamentRegistration.objects.create(
            team=cls.team, tournament=cls.event, status="accepted")

    def page(self, name, *args, **query):
        return self.client.get(reverse("dashboard:" + name, args=args), query)

    def action(self, section, pk, action, **data):
        return self.client.post(reverse("dashboard:management_action", args=[section, pk, action]), data)

    def test_all_admin_sections(self):
        self.client.force_login(self.root)
        for section in MODULES:
            with self.subTest(section=section):
                self.assertEqual(self.page("management_list", section).status_code, 200)
        for name in ["administrator", "game_list", "analytics", "report"]:
            self.assertEqual(self.page(name).status_code, 200)

    def test_direct_requests_protected(self):
        self.assertEqual(self.page("administrator").status_code, 302)
        for user in (self.player, self.host):
            self.client.force_login(user)
            self.assertEqual(self.page("analytics").status_code, 403)
            self.assertEqual(self.page("record", "users", self.admin.pk).status_code, 403)
            self.assertEqual(self.page("management_list", "users", export="csv").status_code, 403)
            self.assertEqual(self.action("users", self.admin.pk, "logout", reason="Test").status_code, 403)

    def test_organizer_sees_only_owned(self):
        Tournament.objects.create(title="Private other cup", game=self.game, organizer=self.root,
                                  registration_start=self.event.registration_start,
                                  registration_end=self.event.registration_end, start_date=self.event.start_date)
        self.client.force_login(self.host)
        response = self.page("organizer")
        self.assertContains(response, "Open cup")
        self.assertNotContains(response, "Private other cup")
        self.assertContains(response, "Incomplete lineup")
        self.assertRedirects(self.client.get(reverse("tournaments:dashboard")), reverse("dashboard:organizer"))

    def test_personal_stats_follow_roster(self):
        self.entry.lineup.all().delete()
        self.assertTrue(self.team.members.filter(pk=self.player.pk).exists())
        self.assertEqual(get_player_statistics(self.player)["upcoming_tournaments"], 0)
        TournamentRoster.objects.create(entry=self.entry, player=self.player, approved_at=timezone.now())
        self.assertEqual(get_player_statistics(self.player)["upcoming_tournaments"], 1)
        self.client.force_login(self.player)
        self.assertContains(self.page("player"), "Open cup")

    def test_reports_and_moderation(self):
        self.client.force_login(self.player)
        self.client.post(reverse("dashboard:report"), {"category": "other", "subject": "Roster issue", "details": "Duplicate registration"})
        report = Report.objects.get()
        self.assertEqual(self.page("management_list", "reports").status_code, 403)
        self.client.force_login(self.mod)
        self.assertContains(self.page("administrator"), "Open reports")
        self.assertEqual(self.page("management_list", "settings").status_code, 403)
        self.assertEqual(self.page("management_list", "users", export="csv").status_code, 403)
        self.assertEqual(self.action("reports", report.pk, "close", reason="Reviewed").status_code, 302)
        report.refresh_from_db()
        self.assertEqual(report.reviewer, self.mod)
        self.assertEqual(report.status, "resolved")
        self.assertTrue(self.player.notifications.filter(title="Report resolved").exists())
        self.assertEqual(self.action("reports", report.pk, "dismiss", reason="Again").status_code, 403)
        self.assertTrue(AuditLog.objects.filter(action="report_resolved").exists())
        self.assertEqual(self.action("users", self.player.pk, "deactivate", reason="Denied").status_code, 403)
        with self.assertRaises(PermissionDenied):
            ban_user(self.mod, self.player, "Not permitted", "permanent")

    def test_explicit_denial_and_self_protection(self):
        self.client.force_login(self.admin)
        PermissionOverride.objects.create(user=self.admin, effect="deny",
                                          permission=Permission.objects.get(codename="end_sessions"))
        self.assertEqual(self.action("users", self.player.pk, "logout", reason="Review").status_code, 403)
        self.assertEqual(self.action("users", self.root.pk, "edit").status_code, 403)
        self.client.force_login(self.root)
        self.assertEqual(self.action("users", self.root.pk, "deactivate").status_code, 403)
        self.assertEqual(self.action("users", self.player.pk, "logout", reason="Review").status_code, 302)
        self.player.refresh_from_db()
        self.assertEqual(self.player.session_version, 1)

    def test_filters_drawer_and_csv(self):
        self.client.force_login(self.admin)
        response = self.page("management_list", "users", status="organizer")
        self.assertContains(response, "host@example.org")
        self.assertNotContains(response, "rookie@example.org")
        response = self.client.get(reverse("dashboard:record", args=["users", self.player.pk]), HTTP_X_DRAWER="1")
        self.assertContains(response, "data-close-drawer")
        response = self.page("management_list", "users", q="rookie", export="csv")
        self.assertContains(response, "rookie@example.org")
        self.assertNotContains(response, "host@example.org")

    def test_period_boundaries(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.page("analytics", days="invalid").context["days"], 7)
        for size in [7, 30, 90]:
            response = self.page("analytics", days=size)
            self.assertEqual(response.context["total"], 1)
            self.assertEqual(sum(b["total"] for b in response.context["bars"]), 1)

    def test_user_queries_do_not_scale_per_row(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        self.client.force_login(self.admin)
        with CaptureQueriesContext(connection) as baseline:
            self.page("management_list", "users")
        User.objects.bulk_create([User(username=f"user{i}", email=f"u{i}@example.org") for i in range(20)])
        with CaptureQueriesContext(connection) as full:
            self.assertEqual(self.page("management_list", "users").status_code, 200)
        self.assertLessEqual(len(full), len(baseline) + 2)

    def test_readiness_and_event_details(self):
        self.client.force_login(self.admin)
        response = self.page("management_list", "tournaments", status="readiness", game=str(self.game.pk))
        self.assertContains(response, "Open cup")
        response = self.page("record", "tournaments", self.event.pk)
        self.assertContains(response, "Readiness checklist")
        self.assertContains(response, "Bracket filled")
        self.assertContains(self.page("record", "teams", self.team.pk), self.player.username)

    def test_action_audit_records_state_and_rejects_invalid_requests(self):
        self.client.force_login(self.root)
        response = self.action("tournaments", self.event.pk, "suspend", reason="")
        self.assertEqual(response.status_code, 200)
        self.event.refresh_from_db()
        self.assertFalse(self.event.is_suspended)
        response = self.action("tournaments", self.event.pk, "suspend", reason="Roster review")
        self.assertEqual(response.status_code, 302)
        self.assertIn("is_suspended: False → True", AuditLog.objects.get(action="tournament_suspend").description)
        self.assertEqual(self.action("tournaments", self.event.pk, "suspend", reason="Again").status_code, 403)

    def test_review_restrictions(self):
        self.client.force_login(self.mod)
        report = Report.objects.create(reporter=self.mod, subject="Test", details="Self report")
        self.assertEqual(self.action("reports", report.pk, "close", reason="Self review").status_code, 403)
        self.assertEqual(self.action("teams", self.team.pk, "disband", reason="Blocked").status_code, 403)
        self.assertEqual(self.action("users", self.admin.pk, "warn", reason="Blocked").status_code, 403)
        response = self.action("users", self.player.pk, "ban", reason="Bad duration", duration="permanent")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(self.player.bans.exists())

    def test_staff_report_navigation_and_moderation_switch(self):
        self.client.force_login(self.root)
        admin = self.page("administrator")
        self.assertContains(admin, "Review reports")
        self.assertNotContains(admin, "My reports")
        self.assertEqual(admin.context["accounts"]["moderators"], 1)
        moderators = self.page("management_list", "users", status="enabled_moderator")
        self.assertContains(moderators, self.mod.username)
        self.assertNotContains(moderators, self.player.username)
        self.assertContains(self.page("moderator"), "Community")
        self.assertEqual(self.page("management_list", "tournaments").status_code, 403)
        self.page("administrator")
        self.assertEqual(self.page("management_list", "tournaments").status_code, 200)
        self.assertContains(self.page("player"), "My reports")

    def test_overdue_alert_and_filter_follow_event_state(self):
        self.client.force_login(self.root)
        Tournament.objects.filter(pk=self.event.pk).update(end_date=timezone.now() - timedelta(hours=1))
        overview = self.page("administrator")
        self.assertEqual(overview.context["portfolio"]["overdue"], 1)
        self.assertContains(overview, "Past scheduled end")
        self.assertContains(self.page("management_list", "tournaments", status="overdue"), "Open cup")
        Tournament.objects.filter(pk=self.event.pk).update(status="ongoing")
        overview = self.page("administrator")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "ongoing")
        self.assertEqual(overview.context["portfolio"]["overdue"], 1)
        self.assertContains(overview, "Past scheduled end")

        Tournament.objects.filter(pk=self.event.pk).update(status="completed")
        self.assertNotContains(self.page("management_list", "tournaments", status="overdue"), "Open cup")
        self.assertEqual(self.page("administrator").context["portfolio"]["overdue"], 0)

    def test_onboarding_opens_gaming_profile(self):
        self.client.force_login(User.objects.create_user("newplayer", email="new@example.org"))
        page = self.page("player")
        url = reverse("accounts:profile", query={"edit": "gaming"})
        self.assertContains(page, url)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_host_history_does_not_grant_management(self):
        self.event.organizer = self.player
        self.event.save()
        self.client.force_login(self.player)
        self.assertContains(self.page("player"), "Hosted tournaments (1)")
        self.assertEqual(self.page("organizer").status_code, 403)
        self.assertEqual(self.page("moderator").status_code, 403)
        self.client.force_login(self.host)
        self.assertEqual(self.page("organizer").context["portfolio"]["total"], 0)

    def test_moderator_menu_has_one_workspace_link(self):
        self.client.force_login(self.mod)
        response = self.client.get(reverse("games:list"))
        self.assertContains(response, f'href="{reverse("dashboard:moderator")}"', count=1)
        self.assertNotContains(response, f'href="{reverse("dashboard:index")}"')

    def test_multi_role_switch_and_revocation(self):
        self.host.groups.add(Group.objects.get(name="Moderator"))
        self.client.force_login(self.host)
        self.assertContains(self.page("moderator"), "Moderation center")
        self.assertContains(self.page("organizer"), "Open cup")
        self.assertRedirects(self.page("index"), reverse("dashboard:organizer"))
        self.assertEqual(self.page("player").status_code, 403)
        self.assertRedirects(self.page("index"), reverse("dashboard:organizer"))
        self.page("organizer")
        self.host.groups.remove(Group.objects.get(name="Organizers"))
        self.assertEqual(self.page("organizer").status_code, 403)
        self.assertRedirects(self.page("index"), reverse("dashboard:moderator"))

    def test_admin_host_can_use_both_spaces(self):
        self.host.groups.add(Group.objects.get(name="Administrator"))
        self.client.force_login(self.host)
        self.assertContains(self.page("administrator"), "Organizer workspace")
        self.assertContains(self.page("organizer", event=self.event.slug), "Registration desk")
        self.assertEqual(self.page("captain").status_code, 403)

    def test_team_scope_and_event_scope(self):
        self.client.force_login(self.player)
        self.assertContains(self.page("captain"), "Falcons")
        other = Team.objects.create(name="Raiders", tag="RD", game=self.game, captain=self.host)
        self.assertEqual(self.page("captain", team=other.slug).status_code, 404)
        self.team.captain = self.host
        self.team.save(update_fields=["captain"])
        self.assertEqual(self.page("captain").status_code, 403)
        outsider = Tournament.objects.create(title="Other event", game=self.game, organizer=self.root,
            registration_start=self.event.registration_start, registration_end=self.event.registration_end,
            start_date=self.event.start_date)
        self.client.force_login(self.host)
        self.assertEqual(self.page("organizer", event=outsider.slug).status_code, 404)
        self.assertContains(self.page("captain", team=other.slug), "Raiders")

    def test_member_and_new_player(self):
        self.host.groups.clear()
        self.client.force_login(self.host)
        self.assertRedirects(self.page("index"), reverse("dashboard:player"))
        self.assertContains(self.page("player"), "Start your first season")
        self.assertEqual(self.page("organizer").status_code, 403)

    def test_moderator_minimizes_personal_data_and_ban_options(self):
        self.client.force_login(self.mod)
        for page in (self.page("management_list", "users"), self.page("record", "users", self.player.pk)):
            self.assertNotContains(page, self.player.email)
            self.assertNotContains(page, "Last login")
            self.assertNotContains(page, "Email verification")
            self.assertNotContains(page, "Unverified")
            self.assertNotContains(page, 'value="verified"')
        self.assertEqual(self.page("management_list", "users", q=self.player.email).context["rows"], [])
        form = self.page("management_action", "users", self.player.pk, "ban").context["form"]
        self.assertEqual([key for key, _ in form.fields["duration"].choices], ["24h", "7d"])
        self.assertNotIn("expires_at", form.fields)
        self.assertEqual(self.action("users", self.player.pk, "ban", reason="Denied", duration="30d").status_code, 200)
        self.assertFalse(self.player.bans.exists())

    def test_reports_require_login_and_valid_input(self):
        url = reverse("dashboard:report", args=["team", self.team.pk])
        payload = {"category": "abuse", "details": "Offensive messages in chat."}
        for path in (url, reverse("dashboard:report")):
            for response in (self.client.get(path), self.client.post(path, payload)):
                self.assertRedirects(response, reverse("accounts:login") + "?next=" + path, fetch_redirect_response=False)
        self.client.force_login(self.player)
        self.assertEqual(self.client.post(url, payload).status_code, 404)
        self.client.force_login(self.host)
        for invalid in ({"category": "unknown"}, {"category": ""}, {"details": "   "}):
            response = self.client.post(url, {**payload, **invalid})
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(Report.objects.exists())

    def test_inline_report_and_live_status(self):
        url = reverse("dashboard:report", args=["tournament", self.event.pk])
        self.client.force_login(self.player)
        form = self.client.get(url, HTTP_X_REPORT="form")
        self.assertContains(form, "data-report-form")
        self.assertNotContains(form, "<body")
        self.assertContains(form, "csrfmiddlewaretoken")
        invalid = self.client.post(url, {"category": "abuse"}, HTTP_X_REPORT="form")
        self.assertContains(invalid, "errorlist")
        self.assertFalse(Report.objects.exists())
        receipt = self.client.post(url, {"category": "abuse", "details": "Offensive team chat."},
                                   HTTP_X_REPORT="form")
        self.assertEqual(receipt.status_code, 201)
        ticket = Report.objects.get()
        self.assertIn(f"#{ticket.pk}", receipt.json()["receipt"])
        self.assertContains(self.page("player"), ticket.subject)
        self.assertTrue(self.player.notifications.filter(title="Report received").exists())
        for actor, action, status, reason in (
            (self.mod, "escalate", "escalated", "Internal note"),
            (self.admin, "close", "resolved", "Action taken"),
        ):
            self.client.force_login(actor)
            self.assertEqual(self.action("reports", ticket.pk, action, reason=reason).status_code, 302)
            self.client.force_login(self.player)
            rows = self.client.get(reverse("dashboard:report"), HTTP_X_REPORT="hub")
            self.assertContains(rows, f"status-{status}")
            self.assertNotContains(rows, "Internal note")
            self.assertTrue(self.player.notifications.filter(title=f"Report {status}").exists())
        self.assertContains(rows, "Action taken")
        self.client.force_login(self.host)
        self.assertNotContains(self.client.get(reverse("dashboard:report"), HTTP_X_REPORT="hub"), ticket.details)

    def test_report_targets_and_visibility(self):
        self.client.force_login(self.player)
        card, _ = PlayerCard.objects.update_or_create(user=self.host, defaults={"public": False})
        player_url = reverse("dashboard:report", args=["player", self.host.pk])
        self.assertEqual(self.client.get(player_url).status_code, 404)
        card.public = True
        card.save(update_fields=["public"])
        for kind, target, category, label in (
            ("player", self.host, "abuse", "@host"),
            ("tournament", self.event, "sabotage", "Open cup"),
        ):
            url = reverse("dashboard:report", args=[kind, target.pk])
            self.assertContains(self.client.get(url), label)
            response = self.client.post(url, {"category": category, "details": "Incident in the second round."})
            self.assertRedirects(response, reverse("dashboard:report"))
            self.assertTrue(Report.objects.filter(reporter=self.player, subject__contains=label).exists())
        self.client.force_login(self.host)
        self.assertEqual(self.client.get(player_url).status_code, 404)
        self.assertEqual(self.page("report", "tournament", self.event.pk).status_code, 404)

    def test_team_report_receipt_and_moderator_inbox(self):
        self.client.force_login(self.host)
        url = reverse("dashboard:report", args=["team", self.team.pk])
        self.assertContains(self.client.get(url), "Falcons")
        response = self.client.post(url, {
            "category": "cheating", "subject": "Forged", "details": "Cheating during round two.",
        })
        self.assertRedirects(response, reverse("dashboard:report"))
        ticket = Report.objects.get(reporter=self.host, status="open")
        self.assertIn("Falcons", ticket.subject)
        self.assertIn("Cheating", ticket.subject)
        self.assertNotIn("Forged", ticket.subject)
        receipt = self.host.notifications.get(title="Report received")
        self.assertContains(self.client.get(receipt.url), ticket.details)
        self.client.force_login(self.player)
        self.assertNotContains(self.client.get(receipt.url), ticket.details)
        self.client.force_login(self.mod)
        alert = self.mod.notifications.get(title="New report for review")
        self.assertContains(self.client.get(alert.url), ticket.details)

    def test_escalation_note_is_not_public(self):
        ticket = Report.objects.create(reporter=self.player, subject="Match", details="Issue")
        self.client.force_login(self.mod)
        self.assertEqual(self.action("reports", ticket.pk, "escalate", reason="Private details").status_code, 302)
        self.assertEqual(self.action("reports", ticket.pk, "close", reason="Blocked").status_code, 403)
        self.client.force_login(self.player)
        self.assertNotContains(self.page("report"), "Private details")
        self.client.force_login(self.admin)
        self.assertContains(self.page("record", "reports", ticket.pk), "Private details")
        self.assertEqual(self.action("reports", ticket.pk, "close", reason="Reviewed").status_code, 302)

    def test_admin_defaults_are_least_privilege(self):
        from django.core.management import call_command
        group = Group.objects.get(name="Administrator")
        self.admin.groups.remove(group)
        call_command("setup_dashboard", verbosity=0)
        first = set(group.permissions.values_list("codename", flat=True))
        call_command("setup_dashboard", verbosity=0)
        self.assertEqual(first, set(group.permissions.values_list("codename", flat=True)))
        self.assertTrue({"view_user", "view_team", "view_tournament", "view_auditlog"} <= first)
        self.assertFalse({"permanent_ban", "disband_team", "export_records", "change_platformsettings"} & first)

    def test_custom_admin_navigation_and_game_counts(self):
        self.client.force_login(self.root)
        response = self.page("administrator")
        self.assertNotContains(response, reverse("admin:index"))
        self.assertContains(response, "1 active games / 1 total")
        self.client.force_login(self.admin)
        self.assertNotContains(self.page("administrator"), "active games /")

    def test_player_suggestions_are_not_registrations(self):
        self.entry.lineup.all().delete()
        self.client.force_login(self.player)
        response = self.page("player")
        self.assertContains(response, "Open for registration")
        self.assertEqual(response.context["stats"]["entries"], 0)
        TournamentRoster.objects.create(entry=self.entry, player=self.player, approved_at=timezone.now())
        self.assertNotContains(self.page("player"), "Open for registration")
        self.event.is_suspended = True
        self.event.save()
        self.assertNotContains(self.page("player"), "Open cup")

    def test_profile_and_hub_share_final_results(self):
        from apps.tournaments.models import TournamentPrize, Contest
        PlayerCard.objects.create(user=self.player, public=True)
        self.event.status = "completed"
        self.event.winner = self.team
        self.event.end_date = self.event.start_date + timedelta(hours=2)
        self.event.season_key = "history:test:0"
        self.event.rules = "Single elimination with a third-place playoff"
        self.event.max_teams = 4
        Team.objects.filter(pk=self.team.pk).update(demo_index=1)
        self.event.save()
        self.entry.placement = 1
        self.entry.save()
        for person in (self.player, self.host):
            TournamentRoster.objects.get_or_create(entry=self.entry, player=person, defaults={'approved_at': timezone.now()})
        TournamentPrize.objects.create(tournament=self.event, place=1, amount=900)
        for place in range(2, 5):
            other = Team.objects.create(name=f"Club {place}", demo_index=place, tag=f"C{place}", game=self.game, captain=self.host)
            rival = TournamentRegistration.objects.create(
                team=other, tournament=self.event, status="accepted", placement=place)
        from django.apps import apps
        from apps.matches.season_archive import import_season
        self.assertEqual(import_season(apps), 4)
        self.client.force_login(self.player)
        response = self.page("player")
        public = self.client.get(reverse("teams:player", args=[self.player.username]))
        self.assertEqual(response.context["record"], public.context["record"])
        personal = self.client.get(reverse("accounts:profile"))
        club = self.client.get(self.team.get_absolute_url())
        for page in (response, public, personal, club):
            self.assertContains(page, "Competitive record")
            stats = page.context["performance"]
            self.assertEqual((stats["wins"], stats["losses"], stats["points"]), (2, 0, 125))
            self.assertEqual(len(stats["history"]), stats["played"])
            self.assertEqual(stats["games"][0]["rank"], 1)
        self.assertEqual(response.context["record"]["total"], 450)
        self.assertEqual([m["result"] for m in response.context["recent_matches"]], ["Win", "Win"])
        game = Contest.objects.create(tournament=self.event, stage=4, slot=1, left=self.entry,
                                      right=rival, left_score=2, right_score=1)
        self.assertEqual(self.page("player").context["recent_matches"], [])
        game.reviewer = self.host
        game.save()
        self.assertEqual(self.page("player").context["recent_matches"], [])
        game.reporter = self.player
        game.save()
        self.assertEqual(self.page("player").context["recent_matches"][0]["result"], "2 – 1")

    def test_moderator_profile_role(self):
        self.client.force_login(self.mod)
        self.assertEqual(self.client.get(reverse("accounts:profile")).context["role"], "Moderator")

    def test_organizer_summary_matches_owned_entries(self):
        self.client.force_login(self.host)
        data = self.page("organizer").context["numbers"]
        self.assertEqual((data["accepted"], data["games"], data["upcoming"]), (1, 1, 1))

    def test_admin_email_summary_tracks_current_address(self):
        from apps.accounts.models import EmailVerification
        self.client.force_login(self.root)
        total = User.objects.count()
        self.assertContains(self.page("administrator"), f"{total} unverified emails")
        EmailVerification.objects.create(user=self.player, email=self.player.email, verified_at=timezone.now())
        self.assertContains(self.page("administrator"), f"{total - 1} unverified emails")
        User.objects.filter(pk=self.player.pk).update(email="changed@example.org")
        self.assertContains(self.page("administrator"), f"{total} unverified emails")
