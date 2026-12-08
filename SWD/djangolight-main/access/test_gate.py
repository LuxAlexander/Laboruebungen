from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from access.models import AccessLog, SecurityAlert, TicketUsage
from core.enums import DenyReason
from stadiums.models import Gate, Match, MatchStatistics, Seat
from tickets.models import Ticket


class GateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_stadium', stdout=StringIO())
        call_command('seed_tickets', stdout=StringIO())
        cls.match = Match.objects.get(status='active')
        cls.other = Match.objects.filter(stadium=cls.match.stadium, status='planned').first()
        cls.gates = list(Gate.objects.filter(stadium=cls.match.stadium).order_by('pk')[:2])
        seat = Seat.objects.get(sector__stadium=cls.match.stadium, sector__name='A', row=1, number=1)
        cls.ticket = Ticket.objects.create(type='single', match=cls.match, seat=seat, price=45, number='TCK-GATE42')
        cls.wrong = Ticket.objects.create(type='single', match=cls.other, seat=seat, price=45, number='TCK-WRONG')
        cls.season = Ticket.objects.filter(type='season', competition=cls.match.competition).first()

    def scan(self, number, action='enter', gate=0):
        response = self.client.post(reverse('access:gate'), {
            'ticket_number': number, 'gate_id': self.gates[gate].pk, 'action': action,
        })
        self.assertEqual(response.status_code, 200)
        return response.context['result']

    def test_unknown_wrong_match_and_cancelled_tickets_are_denied_and_logged(self):
        self.ticket.status = 'cancelled'
        self.ticket.save(update_fields=['status'])
        for number, reason in [('TCK-UNKNOWN', DenyReason.UNKNOWN_TICKET),
                               (self.wrong.number, DenyReason.NOT_VALID_FOR_MATCH),
                               (self.ticket.number, DenyReason.TICKET_CANCELLED)]:
            with self.subTest(reason=reason):
                result = self.scan(number)
                self.assertFalse(result.granted)
                self.assertEqual(result.reason, reason)
                self.assertTrue(AccessLog.objects.filter(ticket_number=number, reason=reason, granted=False).exists())
        self.assertFalse(TicketUsage.objects.exists())

    def test_valid_ticket_is_denied_when_no_match_is_active(self):
        self.match.status = 'conducted'
        self.match.save(update_fields=['status'])
        result = self.scan(self.ticket.number)
        self.assertEqual(result.reason, DenyReason.NO_ACTIVE_MATCH)
        self.assertFalse(TicketUsage.objects.exists())

    def test_matching_season_ticket_is_admitted(self):
        self.assertTrue(self.scan(self.season.number).granted)
        self.assertTrue(TicketUsage.objects.filter(ticket=self.season, match=self.match, left_at__isnull=True).exists())

    def test_double_entry_at_another_gate_is_denied_and_staff_are_alerted(self):
        self.assertTrue(self.scan(self.ticket.number).granted)
        self.assertEqual(self.scan(self.ticket.number, gate=1).reason, DenyReason.ALREADY_INSIDE)
        self.assertEqual(TicketUsage.objects.filter(ticket=self.ticket, match=self.match).count(), 1)
        alert = SecurityAlert.objects.get(ticket_number=self.ticket.number)
        self.assertEqual(alert.gate, self.gates[1])
        self.assertFalse(alert.acknowledged)

    def test_exit_and_reentry_log_both_scans_but_count_usage_once(self):
        before = MatchStatistics.objects.get(match=self.match).tickets_used
        self.assertTrue(self.scan(self.ticket.number).granted)
        self.assertTrue(self.scan(self.ticket.number, 'leave', gate=1).granted)
        self.assertTrue(self.scan(self.ticket.number, gate=1).granted)
        visits = TicketUsage.objects.filter(ticket=self.ticket, match=self.match)
        self.assertEqual(visits.count(), 2)
        self.assertEqual(visits.filter(left_at__isnull=True).count(), 1)
        self.assertEqual(AccessLog.objects.filter(ticket=self.ticket, granted=True).count(), 3)
        self.assertEqual(MatchStatistics.objects.get(match=self.match).tickets_used, before + 1)
