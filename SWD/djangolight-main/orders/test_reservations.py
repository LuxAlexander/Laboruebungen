from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from core.models import AuditEvent
from orders.models import Order
from stadiums.models import Match, MatchStatistics, Seat
from tickets.models import Ticket


class ReservationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_stadium', stdout=StringIO())
        call_command('seed_tickets', stdout=StringIO())
        cls.match = Match.objects.get(status='active')
        cls.holder = Ticket.objects.filter(type='season').first().customer
        cls.other = get_user_model().objects.create_user(username='other-reservation-user')
        cls.seats = list(Seat.objects.filter(sector__name='A', row=1).order_by('number')[:5])

    def pick(self, *seats):
        for seat in seats:
            self.client.post(reverse('orders:add_seat'), {'match_id': self.match.pk, 'seat_id': seat.pk})

    def reserve(self):
        return self.client.post(reverse('orders:reserve_seats'), follow=True)

    def hold(self):
        self.client.force_login(self.holder)
        self.pick(self.seats[0])
        self.reserve()
        return Ticket.objects.get(match=self.match, seat=self.seats[0], customer=self.holder)

    def test_season_holder_can_reserve_without_payment_or_admission(self):
        self.client.force_login(self.holder)
        self.pick(self.seats[0])
        self.assertContains(self.client.get(reverse('orders:basket_overview')), 'Reserve without paying')
        baseline = MatchStatistics.objects.get(match=self.match).tickets_sold
        response = self.reserve()
        self.assertContains(response, 'My reservations')
        ticket = Ticket.objects.get(match=self.match, seat=self.seats[0], customer=self.holder)
        self.assertEqual(ticket.status, 'reserved')
        self.assertNotContains(response, ticket.number)
        self.assertFalse(Order.objects.exists())
        self.assertEqual(MatchStatistics.objects.get(match=self.match).tickets_sold, baseline)
        seat_view = self.client.get(reverse('orders:match_detail', args=[self.match.pk]),
                                    {'sector': self.seats[0].sector_id, 'row': 1})
        self.assertContains(seat_view, f'data-seat="{self.seats[0].number}" data-state="reserved"')
        gate = self.client.post(reverse('access:gate'), {'ticket_number': ticket.number, 'action': 'enter'})
        self.assertContains(gate, 'Reservation not paid')

    def test_non_holder_cannot_reserve_even_with_direct_post(self):
        self.client.force_login(self.other)
        self.pick(self.seats[0])
        self.assertNotContains(self.client.get(reverse('orders:basket_overview')), 'Reserve without paying')
        self.assertContains(self.reserve(), 'Only season-ticket holders can reserve seats')
        self.assertFalse(Ticket.objects.filter(match=self.match, status='reserved').exists())

    def test_reservations_count_toward_limit_across_baskets(self):
        self.client.force_login(self.holder)
        self.pick(*self.seats[:4])
        self.reserve()
        self.pick(self.seats[4])
        self.assertContains(self.reserve(), 'At most 4 ticket(s)')
        self.assertEqual(Ticket.objects.filter(match=self.match, customer=self.holder, status='reserved').count(), 4)

    def test_conflict_after_selection_does_not_create_partial_reservation(self):
        self.client.force_login(self.holder)
        self.pick(*self.seats[:2])
        Ticket.objects.create(type='single', match=self.match, seat=self.seats[1], number='TCK-TAKEN', price=45)
        self.assertContains(self.reserve(), 'no longer available')
        self.assertFalse(Ticket.objects.filter(match=self.match, status='reserved').exists())

    def test_owner_can_cancel_but_another_customer_cannot(self):
        ticket = self.hold()
        url = reverse('orders:cancel_reservation', args=[ticket.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 404)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'reserved')
        self.client.force_login(self.holder)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertContains(self.client.post(url, follow=True), 'Reservation cancelled')
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'cancelled')
        self.client.force_login(self.other)
        self.pick(self.seats[0])
        self.assertContains(self.client.get(reverse('orders:basket_overview')), 'Buy 1 ticket')

    def test_authorized_staff_can_cancel_from_ticket_admin(self):
        ticket = self.hold()
        staff = get_user_model().objects.create_user(username='reservation-staff', is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label='tickets', codename='change_ticket'))
        self.client.force_login(staff)
        url = reverse('admin:tickets_ticket_changelist')
        self.assertEqual(self.client.post(url, {'action': 'cancel_reservations', '_selected_action': [ticket.pk]}).status_code, 302)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'cancelled')

    def test_owner_can_pay_for_the_hold_without_counting_it_twice(self):
        self.client.force_login(self.holder)
        self.pick(*self.seats[:4])
        self.reserve()
        ticket = Ticket.objects.get(match=self.match, seat=self.seats[0], customer=self.holder)
        url = reverse('orders:pay_reservation', args=[ticket.pk])
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.holder)
        self.assertContains(self.client.post(url, follow=True), 'Buy 1 ticket')
        checkout = reverse('orders:place_order')
        self.assertContains(self.client.post(checkout, {'card_number': '4000000000000002'}, follow=True), 'declined')
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'reserved')
        self.assertFalse(Order.objects.exists())
        self.assertContains(self.client.post(checkout, {'card_number': '4111111111111111'}, follow=True), ticket.number)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, 'sold')
        self.assertEqual(Ticket.objects.filter(match=self.match, seat=ticket.seat).count(), 1)
        event = AuditEvent.objects.get(target_type='tickets.ticket', target_id=str(ticket.pk), kind='grant')
        self.assertEqual((event.before['status'], event.after['status']), ('reserved', 'sold'))

    def test_staff_cancellation_after_checkout_starts_does_not_turn_into_an_ordinary_purchase(self):
        ticket = self.hold()
        self.client.post(reverse('orders:pay_reservation', args=[ticket.pk]))
        ticket.status = 'cancelled'
        ticket.save(update_fields=['status'])
        response = self.client.post(reverse('orders:place_order'), {'card_number': '4111111111111111'}, follow=True)
        self.assertContains(response, 'no longer available')
        self.assertFalse(Order.objects.exists())
