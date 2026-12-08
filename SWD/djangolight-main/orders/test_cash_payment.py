from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from orders.models import Order
from stadiums.models import Match, Seat


class TestCashPayment(TestCase):
    """Cash at the ticket counter (staff user): sector A costs 45 euros in the Bundesliga."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_stadium", stdout=StringIO())
        call_command("seed_tickets", stdout=StringIO())
        cls.match = Match.objects.get(status="active")
        cls.seat = Seat.objects.get(sector__name="A", row=1, number=1)
        cls.counter = get_user_model().objects.create_user(username="counter", is_staff=True)

    def setUp(self):
        self.client.force_login(self.counter)
        self.client.post(reverse("orders:add_seat"), {"match_id": self.match.pk, "seat_id": self.seat.pk})

    def buy(self, cash):
        return self.client.post(reverse("orders:place_order"),
                                {"payment_method": "cash", "cash_received": cash}, follow=True)

    def test_change_is_shown_after_the_purchase(self):
        response = self.buy("50")

        self.assertContains(response, "Cash received: 50.00 € · Change to return: 5.00 €")
        self.assertEqual(Order.objects.get().total_price, Decimal("45"))

    def test_exact_amount_with_a_decimal_comma(self):
        self.assertContains(self.buy("45,00"), "Change to return: 0.00 €")

    def test_up_to_100_euros_more_than_due_are_accepted(self):
        self.assertContains(self.buy("145"), "Change to return: 100.00 €")

    def test_more_than_100_euros_above_the_amount_sells_nothing(self):
        response = self.buy("145,01")

        self.assertContains(response, "at most 145.00 € cash can be accepted")
        self.assertFalse(Order.objects.exists())

    def test_too_little_cash_sells_nothing(self):
        response = self.buy("40")

        self.assertContains(response, "5.00 € missing")
        self.assertFalse(Order.objects.exists())

    def test_missing_or_invalid_amount_sells_nothing(self):
        for cash in ("", "abc", "NaN", "-5", "1e999999"):
            with self.subTest(cash):
                self.assertContains(self.buy(cash), "please enter the amount of cash received")
        self.assertFalse(Order.objects.exists())

    def test_rejected_cash_payment_stays_on_cash(self):
        response = self.buy("40")

        self.assertContains(response, 'value="cash" checked')
        self.assertNotContains(response, 'value="card" checked')
        self.assertContains(response, 'value="40"')

        self.assertIn(b'id="card-fields" hidden', response.content)
        self.assertNotIn(b'id="cash-fields" hidden', response.content)
        # the choice is restored once, a fresh visit starts with the card again
        self.assertContains(self.client.get(reverse("orders:basket_overview")), 'value="card" checked')

    def test_new_checkout_hides_cash_fields_when_card_is_selected(self):
        response = self.client.get(reverse("orders:basket_overview"))
        self.assertIn(b'id="cash-fields" hidden', response.content, "Inactive cash panel should be hidden on render")
        self.assertNotIn(b'id="card-fields" hidden', response.content)

    def test_form_offers_the_cash_field_at_the_counter_only(self):
        url = reverse("orders:basket_overview")
        self.assertContains(self.client.get(url), 'name="cash_received"')

        self.client.logout()
        self.client.post(reverse("orders:add_seat"), {"match_id": self.match.pk, "seat_id": self.seat.pk})
        response = self.client.get(url)
        self.assertContains(response, 'name="card_number"')
        self.assertNotContains(response, 'name="cash_received"')
