from django.test import TestCase
from django.urls import reverse


class RankingTests(TestCase):
    def test_empty_rankings_and_unknown_filters(self):
        url = reverse("matches:leaderboard")
        for category in ("players", "teams", "unknown"):
            response = self.client.get(url, {"category": category, "period": "unknown", "page": "missing"})
            self.assertEqual(response.status_code, 200)
            self.assertTemplateUsed(response, "matches/leaderboard.html")
