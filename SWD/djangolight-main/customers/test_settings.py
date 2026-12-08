from django.test import TestCase
from django.urls import reverse

from customers.models import Customer
from stadiums.models import Match
from stadiums.seeding import seed_stadium
from tickets.models import Ticket

PASSWORD = "secret123"


def create_customer(username="fan", **extra) -> Customer:
    return Customer.objects.create_user(username=username, password=PASSWORD, **extra)


class TestAccountSettings(TestCase):
    def setUp(self):
        self.customer = create_customer()
        self.client.force_login(self.customer)
        self.url = reverse("customers:settings")

    def test_requires_login(self):
        self.client.logout()

        response = self.client.get(self.url)

        self.assertRedirects(response, f"{reverse('customers:login')}?next={self.url}")

    def test_changes_the_user_data(self):
        self.client.post(self.url, {"action": "profile", "username": "newname", "first_name": "Ada",
                                    "last_name": "Byron", "email": "ada@example.com"})

        self.customer.refresh_from_db()
        self.assertEqual((self.customer.username, self.customer.first_name, self.customer.last_name,
                          self.customer.email), ("newname", "Ada", "Byron", "ada@example.com"))

    def test_rejects_a_taken_username(self):
        create_customer("taken")

        response = self.client.post(self.url, {"action": "profile", "username": "taken"})

        self.assertContains(response, "already exists")
        self.assertEqual(response.wsgi_request.user.username, "fan")
        self.customer.refresh_from_db()
        self.assertEqual(self.customer.username, "fan")

    def test_changes_the_password_and_stays_logged_in(self):
        self.client.post(self.url, {"action": "password", "old_password": PASSWORD,
                                    "new_password1": "another456", "new_password2": "another456"})

        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password("another456"))
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_a_wrong_old_password_changes_nothing(self):
        self.client.post(self.url, {"action": "password", "old_password": "wrong",
                                    "new_password1": "another456", "new_password2": "another456"})

        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password(PASSWORD))


class TestDeleteAccount(TestCase):
    def setUp(self):
        seed_stadium({
            "stadium": {"name": "Arena", "street": "s", "postal_code": "1", "city": "c"},
            "sectors": [{"name": "A", "capacity": 2, "category": "cat1"}],
            "teams": ["Home", "Away"],
            "competitions": [{"name": "League", "type": "league", "season": "2026/27"}],
            "matches": [{"competition": "League", "home": "Home", "away": "Away", "days_from_today": 5,
                         "time": "17:00"}],
        })
        self.customer = create_customer()
        match = Match.objects.get()
        self.ticket = Ticket.objects.create(number="TCK-AAAAAA", type="single", match=match, price=10,
                                            seat=match.stadium.sectors.get().seats.first(), customer=self.customer)
        self.client.force_login(self.customer)
        self.url = reverse("customers:delete")

    def test_warns_about_open_tickets(self):
        response = self.client.get(self.url)

        self.assertContains(response, "TCK-AAAAAA")

    def test_deactivates_the_account_and_keeps_the_tickets(self):
        response = self.client.post(self.url, {"password": PASSWORD})

        self.assertRedirects(response, reverse("orders:match_list"), fetch_redirect_response=False)
        self.customer.refresh_from_db()
        self.assertFalse(self.customer.is_active)
        self.assertFalse(self.client.login(username="fan", password=PASSWORD))
        self.ticket.refresh_from_db()
        self.assertEqual((self.ticket.customer, self.ticket.status), (self.customer, "sold"))

    def test_a_wrong_password_keeps_the_account(self):
        self.client.post(self.url, {"password": "wrong"})

        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

    def test_account_with_unpaid_reservation_must_release_or_pay_it_first(self):
        match = self.ticket.match
        reservation = Ticket.objects.create(
            number="TCK-UNPAID", type="single", status="reserved", match=match, price=10,
            seat=match.stadium.sectors.get().seats.last(), customer=self.customer,
        )
        response = self.client.post(self.url, {"password": PASSWORD})

        self.assertContains(response, "Pay for or cancel your unpaid reservations")
        self.assertNotContains(response, reservation.number)
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.is_active)

    def test_staff_cannot_delete_their_account_here(self):
        staff = create_customer("boss", is_staff=True)
        self.client.force_login(staff)

        response = self.client.post(self.url, {"password": PASSWORD})

        self.assertEqual(response.status_code, 403)
        staff.refresh_from_db()
        self.assertTrue(staff.is_active)
