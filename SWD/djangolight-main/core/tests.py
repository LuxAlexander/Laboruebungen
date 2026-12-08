from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError, connection
from django.test import TestCase
from django.urls import reverse


class TestSiteRoot(TestCase):
    def test_root_redirects_to_matches(self):
        response = self.client.get("/")
        self.assertRedirects(response, reverse("orders:match_list"), fetch_redirect_response=False)


class TestHealthCheck(TestCase):
    def test_reports_ok_when_the_database_answers(self):
        response = self.client.get(reverse("core:health_check"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_reports_unhealthy_when_the_database_is_unreachable(self):
        # the database is the system boundary: simulate it being down
        with (patch.object(connection, "cursor", side_effect=OperationalError("connection refused")),
              self.assertLogs("core.views", level="ERROR") as logs):
            response = self.client.get(reverse("core:health_check"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unhealthy"})
        # the response stays terse, the operator finds the cause in the log
        self.assertIn("connection refused", logs.output[0])


class TestThemeSwitch(TestCase):
    def test_anonymous_visitors_can_choose_a_theme(self):
        response = self.client.get(reverse("orders:match_list"))

        for theme in ("light", "dark", "auto"):
            self.assertContains(response, f'data-bs-theme-value="{theme}"', count=1)

    def test_logged_in_users_get_the_theme_entries_only_once(self):
        self.client.force_login(get_user_model().objects.create_user(username="fan"))

        response = self.client.get(reverse("orders:match_list"))

        for theme in ("light", "dark", "auto"):
            self.assertContains(response, f'data-bs-theme-value="{theme}"', count=1)


class TestChristmasTheme(TestCase):
    ENTRY = 'data-bs-theme-value="christmas"'

    def get_match_list_on(self, day: date):
        with patch("core.context_processors.timezone.localdate", return_value=day):
            return self.client.get(reverse("orders:match_list"))

    def test_can_be_chosen_in_december(self):
        for day in (date(2026, 12, 1), date(2026, 12, 31)):
            self.assertContains(self.get_match_list_on(day), self.ENTRY, count=1)

    def test_is_not_offered_outside_december(self):
        for day in (date(2026, 11, 30), date(2027, 1, 1)):
            response = self.get_match_list_on(day)

            self.assertNotContains(response, self.ENTRY)
            self.assertNotContains(response, "data-christmas-season")
