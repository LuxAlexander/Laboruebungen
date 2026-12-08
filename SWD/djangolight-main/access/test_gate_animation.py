from unittest.mock import Mock

from django.test import TestCase
from django.urls import reverse

from core.domain import EntryResult
from stadiums.models import Gate, Stadium
from swd_django_demo import get_container


class TestGoalAnimation(TestCase):
    def setUp(self):
        stadium = Stadium.objects.create(name="Arena", street="s", postal_code="1", city="c")
        self.gate = Gate.objects.create(stadium=stadium, name="North")

    def scan(self, action: str, granted: bool):
        result = EntryResult(granted=granted, ticket_number="TCK-AAAAAA", message="m")
        service = Mock(**{"enter.return_value": result, "leave.return_value": result})
        with get_container().access_service.override(service):
            return self.client.post(reverse("access:gate"),
                                    {"gate_id": self.gate.pk, "ticket_number": "TCK-AAAAAA", "action": action})

    def test_plays_on_a_granted_entry(self):
        self.assertContains(self.scan("enter", granted=True), "goal-animation")

    def test_does_not_play_on_a_denied_entry(self):
        self.assertNotContains(self.scan("enter", granted=False), "goal-animation")

    def test_does_not_play_on_leaving(self):
        self.assertNotContains(self.scan("leave", granted=True), "goal-animation")
