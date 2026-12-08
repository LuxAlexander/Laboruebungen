from django.test import TestCase
from django.urls import reverse

from core.models import EventLog
from customers.models import Customer
from stadiums.models import Team


class TestEventLog(TestCase):
    def entries(self):
        return list(EventLog.objects.order_by("pk").values_list("username", "action", "object_type", "object_label"))

    def test_records_create_update_and_delete(self):
        team = Team.objects.create(name="Local")
        team.name = "Renamed"
        team.save()
        team.delete()

        self.assertEqual(self.entries(), [("system", "created", "Team", "Local"),
                                          ("system", "updated", "Team", "Renamed"),
                                          ("system", "deleted", "Team", "Renamed")])

    def test_reading_is_not_recorded(self):
        Team.objects.create(name="Local")

        list(Team.objects.all())

        self.assertEqual(len(self.entries()), 1)

    def test_records_the_acting_user_but_not_the_login(self):
        Customer.objects.create_user(username="fan", password="secret123")
        self.client.post(reverse("customers:login"), {"username": "fan", "password": "secret123"})

        self.client.post(reverse("customers:settings"), {"action": "profile", "username": "fan", "first_name": "Ada"})

        self.assertEqual(self.entries()[1:], [("fan", "updated", "Customer", "fan")])

    def test_records_anonymous_registration(self):
        self.client.post(reverse("customers:register"), {"username": "new", "password1": "secret123",
                                                         "password2": "secret123"})

        self.assertIn(("anonymous", "created", "Customer", "new"), self.entries())

    def test_records_deleting_the_account(self):
        user = Customer.objects.create_user(username="fan", password="secret123")
        self.client.force_login(user)

        self.client.post(reverse("customers:delete"), {"password": "secret123"})

        self.assertEqual(self.entries()[-1], ("fan", "updated", "Customer", "fan"))

    def test_writes_a_log_line_after_the_commit(self):
        with self.assertLogs("events", level="INFO") as logs, self.captureOnCommitCallbacks(execute=True):
            Team.objects.create(name="Local")

        self.assertIn("system created Team", logs.output[0])

    def test_cannot_be_edited_in_the_admin(self):
        self.client.force_login(Customer.objects.create_superuser(username="root", password="x"))

        response = self.client.get(reverse("admin:core_eventlog_add"))

        self.assertEqual(response.status_code, 403)
