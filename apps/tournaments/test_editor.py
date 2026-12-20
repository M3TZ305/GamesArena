from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.games.models import Game, GameMode
from apps.teams.models import Team
from apps.tournaments.forms import TournamentForm
from apps.tournaments.models import Tournament


class TournamentReviewChecks(TestCase):
    def setUp(self):
        self.host = get_user_model().objects.create_user("review_host")
        self.game = Game.objects.create(
            name="Review Game", team_size=1, category="sports", platform="pc"
        )
        self.mode = GameMode.objects.create(game=self.game, name="Solo", team_size=1)
        now = timezone.now()
        self.event = Tournament.objects.create(
            organizer=self.host,
            title="Review Cup",
            game=self.game,
            game_mode=self.mode,
            description="Review fixture",
            rules="Original rules",
            max_teams=4,
            prize_pool=100,
            registration_start=now - timedelta(days=1),
            registration_end=now + timedelta(days=1),
            start_date=now + timedelta(days=2),
            status="open",
        )
        self.event.prizes.create(place=1, amount=100)

    def register(self):
        team = Team.objects.create(
            name="Review Team", tag="REV", game=self.game, captain=self.host
        )
        self.event.registrations.create(team=team, status="pending")

    def form(self, **changes):
        data = {
            name: getattr(self.event, name)
            for name in TournamentForm.Meta.fields
            if name not in {"game", "game_mode", "banner"}
        }
        data.update(game=self.game.pk, game_mode=self.mode.pk, first=100)
        data.update(changes)
        return TournamentForm(data=data, instance=self.event)

    def test_unchanged_active_event_can_be_edited(self):
        form = self.form(title="Updated title")
        self.assertTrue(form.is_valid(), form.errors.as_json())

    def test_inactive_game_should_allow_unrelated_edits(self):
        self.register()
        self.game.is_active = False
        self.game.save(update_fields=["is_active"])
        form = self.form(title="Updated title")
        self.assertTrue(form.is_valid(), form.errors.as_json())

    def test_inactive_mode_should_allow_unrelated_edits(self):
        self.register()
        self.mode.is_active = False
        self.mode.save(update_fields=["is_active"])
        form = self.form(title="Updated title")
        self.assertTrue(form.is_valid(), form.errors.as_json())

    def test_expired_deadline_should_allow_unrelated_edits(self):
        self.event.registration_end = timezone.now() - timedelta(hours=1)
        self.event.status = "closed"
        self.event.save(update_fields=["registration_end", "status"])
        form = self.form(title="Updated title")
        self.assertTrue(form.is_valid(), form.errors.as_json())

    def test_rules_and_pool_can_change_after_registration(self):
        self.register()
        form = self.form(rules="Changed rules", prize_pool=0, first=0)
        self.assertTrue(form.is_valid(), form.errors.as_json())
        self.assertFalse(form.fields["rules"].disabled)
        self.assertFalse(form.fields["prize_pool"].disabled)
        self.assertEqual(form.save(commit=False).rules, "Changed rules")

    def test_expired_deadline_preserves_original_seconds_from_browser(self):
        deadline = timezone.now().replace(second=47, microsecond=0) - timedelta(hours=1)
        self.event.registration_end = deadline
        browser_value = timezone.localtime(deadline).strftime("%Y-%m-%dT%H:%M")
        form = self.form(title="Corrected title", registration_end=browser_value)
        self.assertTrue(form.is_valid(), form.errors.as_json())
        self.assertEqual(form.cleaned_data["registration_end"], deadline)

    def test_new_past_deadline_is_rejected(self):
        form = self.form(registration_end=timezone.now() - timedelta(minutes=10))
        self.assertIn("registration_end", form.errors)
