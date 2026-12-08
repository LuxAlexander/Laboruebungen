from django.test import TestCase
from django.urls import reverse

from customers.models import Customer
from stadiums.seeding import seed_stadium


class TestStatisticsCharts(TestCase):
    def setUp(self):
        self.client.force_login(Customer.objects.create_user(username="boss", is_staff=True))

    def seed(self, matches: list[dict]):
        seed_stadium({
            "stadium": {"name": "Arena", "street": "s", "postal_code": "1", "city": "c"},
            "sectors": [{"name": "A", "capacity": 200, "category": "cat1"}],
            "teams": ["Home", "Away"],
            "competitions": [{"name": "League", "type": "league", "season": "2026/27"}],
            "matches": matches,
        })

    def test_bar_lengths_follow_the_figures(self):
        self.seed([{"competition": "League", "home": "Home", "away": "Away", "days_from_today": -5,
                    "time": "17:00", "status": "conducted", "tickets_sold": 100, "tickets_used": 50}])

        row = self.client.get(reverse("stadiums:statistics")).context["chart_rows"][0]

        self.assertEqual((row["sold_width"], row["used_width"], row["occupancy_width"]), ("100.00", "50.00", "25.00"))

    def test_a_match_without_sales_gets_empty_bars(self):
        self.seed([{"competition": "League", "home": "Home", "away": "Away", "days_from_today": -5,
                    "time": "17:00", "status": "conducted"}])

        row = self.client.get(reverse("stadiums:statistics")).context["chart_rows"][0]

        self.assertEqual((row["sold_width"], row["used_width"]), ("0.00", "0.00"))

    def test_no_chart_without_conducted_matches(self):
        self.seed([])

        response = self.client.get(reverse("stadiums:statistics"))

        self.assertNotContains(response, "Tickets per match")
        self.assertContains(response, "No conducted matches in this period.")
