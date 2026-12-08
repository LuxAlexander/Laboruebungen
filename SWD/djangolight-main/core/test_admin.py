from django.contrib import admin
from django.test import TestCase
from django.urls import reverse

from customers.models import Customer
from stadiums.seeding import seed_stadium


class TestAdmin(TestCase):
    def setUp(self):
        self.client.force_login(Customer.objects.create_superuser(username="root", password="x"))

    def test_start_page_is_grouped_with_descriptions(self):
        response = self.client.get(reverse("admin:index"))

        groups = [group["name"] for group in response.context["app_list"]]
        self.assertEqual(groups, ["Matches", "Stadium", "Tickets and prices", "Gate and security",
                                  "Statistics counters", "Users and permissions", "Event log"])
        self.assertContains(response, "Set ticket prices per sector category")

    def test_every_list_page_opens_and_searches(self):
        seed_stadium({
            "stadium": {"name": "Arena", "street": "s", "postal_code": "1", "city": "c"},
            "sectors": [{"name": "A", "capacity": 2, "category": "cat1"}],
            "teams": ["Home", "Away"],
            "competitions": [{"name": "League", "type": "league", "season": "2026/27"}],
            "matches": [{"competition": "League", "home": "Home", "away": "Away", "days_from_today": 5,
                         "time": "17:00"}],
        })

        for model in admin.site._registry:
            url = reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_changelist")
            for query in ("", "?q=a"):
                with self.subTest(url=url + query):
                    self.assertIn(self.client.get(url + query).status_code, (200, 302))

    def test_staff_see_only_permitted_groups(self):
        self.client.force_login(Customer.objects.create_user(username="clerk", is_staff=True))

        response = self.client.get(reverse("admin:index"))

        self.assertEqual(response.context["app_list"], [])
