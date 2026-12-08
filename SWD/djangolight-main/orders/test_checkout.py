from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from orders.basket import Basket
from orders.models import Order, OrderPosition
from stadiums.models import Match, MatchStatistics, Seat
from tickets.models import Ticket


class CheckoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_stadium', stdout=StringIO())
        call_command('seed_tickets', stdout=StringIO())
        cls.match = Match.objects.get(status='active')
        cls.customer = get_user_model().objects.create_user(username='checkout-customer')
        cls.seats = list(Seat.objects.filter(sector__stadium=cls.match.stadium, sector__name='A', row=1)
                         .order_by('number')[:5])

    def setUp(self):
        self.client.force_login(self.customer)

    def select(self, *seats):
        for seat in seats:
            self.client.post(reverse('orders:add_seat'), {'match_id': self.match.pk, 'seat_id': seat.pk})

    def buy(self, card='4111111111111111'):
        return self.client.post(reverse('orders:place_order'), {'payment_method': 'card', 'card_number': card}, follow=True)

    def test_card_decline_rolls_back_tickets_order_and_statistics_and_keeps_basket(self):
        before = MatchStatistics.objects.get(match=self.match).tickets_sold
        self.select(*self.seats[:2])
        self.assertContains(self.buy('4000000000000002'), 'declined')
        self.assertFalse(Order.objects.exists())
        self.assertFalse(OrderPosition.objects.exists())
        self.assertFalse(Ticket.objects.filter(match=self.match, customer=self.customer).exists())
        self.assertEqual(MatchStatistics.objects.get(match=self.match).tickets_sold, before)
        self.assertEqual(Basket.load(self.client.session).seat_ids, [s.pk for s in self.seats[:2]])
        self.assertNotIn('4000000000000002', repr(dict(self.client.session)))
        self.assertContains(self.buy(), 'Order #')
        self.assertEqual(OrderPosition.objects.count(), 2)

    def test_four_ticket_limit_is_enforced_across_purchases(self):
        self.select(*self.seats[:3])
        self.assertContains(self.buy(), 'Order #')
        self.select(self.seats[3])
        self.assertContains(self.buy(), 'Order #')
        self.select(self.seats[4])
        self.assertContains(self.buy(), 'At most 4 ticket(s)')
        self.assertEqual(Ticket.objects.filter(match=self.match, customer=self.customer, status='sold').count(), 4)
        self.assertEqual(Order.objects.count(), 2)
