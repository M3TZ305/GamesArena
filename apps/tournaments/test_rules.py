from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from apps.games.models import GameMode
from .forms import TournamentForm
from .models import Tournament
from .rules import match_rules, validate_score


class TournamentRuleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_arena")
        cls.modes = {(m.game.slug, m.team_size): m for m in GameMode.objects.select_related("game")}

    def form(self, slug, size, notes=""):
        mode = self.modes[slug, size]
        now = timezone.localtime()
        return TournamentForm(data={
            "title": "Regional Cup", "game": mode.game_id, "game_mode": mode.pk,
            "description": "Regional competition", "max_teams": 4, "prize_pool": 0,
            "rules": notes, "registration_start": now, "registration_end": now + timedelta(days=1),
            "start_date": now + timedelta(days=2),
        })

    def test_all_catalog_modes_have_distinct_defaults(self):
        previews = TournamentForm().rule_options()
        defaults = set()
        for key, mode in self.modes.items():
            with self.subTest(mode=key):
                form = self.form(*key)
                self.assertTrue(form.is_valid(), form.errors)
                event = form.save(commit=False)
                self.assertTrue(event.match_rules)
                self.assertEqual(event.match_rules, previews[str(mode.pk)])
                self.assertEqual(event.rules.splitlines(), list(event.match_rules))
                self.assertFalse(event.organizer_rules)
                defaults.add(event.rules)
        self.assertEqual(len(defaults), len(self.modes))
        self.assertIn("Duo", match_rules("fortnite", 2)[0])
        self.assertIn("Squad", match_rules("fortnite", 4)[0])
        self.assertIn("two tanks", match_rules("overwatch", 6)[0])

    def test_notes_supplement_standard_rules(self):
        form = self.form("valorant", 5, "Use the Bahrain server.")
        self.assertTrue(form.is_valid(), form.errors)
        event = form.save(commit=False)
        self.assertEqual(event.organizer_rules, "Use the Bahrain server.")
        self.assertIn("veto", " ".join(event.match_rules).lower())
        for placeholder in ("test", "gg", "Rules"):
            form = self.form("valorant", 5, placeholder)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(form.cleaned_data["rules"].splitlines(), list(event.match_rules))

    def test_score_units_and_final_exceptions(self):
        for slug, size, regular, final in [
            ("rocket-league", 3, 3, 4), ("counter-strike-2", 5, 1, 2),
            ("fortnite", 4, 2, 2), ("valorant", 5, 2, 2), ("league-of-legends", 5, 2, 2),
            ("tekken-8", 1, 3, 3), ("overwatch", 6, 3, 3),
        ]:
            mode = self.modes[slug, size]
            event = Tournament(game=mode.game, game_mode=mode)
            for stage, target in [(4, regular), (3, regular), (2, final)]:
                with self.subTest(game=slug, stage=stage):
                    validate_score(event, stage, target - 1, target)
                    with self.assertRaises(ValidationError):
                        validate_score(event, stage, target + 1, 0)
                    with self.assertRaises(ValidationError):
                        validate_score(event, stage, target - 1, 0)
        mode = self.modes["ea-sports-fc", 2]
        event = Tournament(game=mode.game, game_mode=mode)
        validate_score(event, 2, 4, 3)
        for scores in [(1, 1), (None, 1), (-1, 0)]:
            with self.assertRaises(ValidationError):
                validate_score(event, 2, *scores)
