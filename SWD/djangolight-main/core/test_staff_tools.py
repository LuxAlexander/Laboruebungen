from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from access.models import SecurityAlert
from stadiums.models import Gate, Match, MatchStatistics, Seat
from tickets.models import Ticket


class StaffToolsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_stadium', stdout=StringIO())
        cls.admin = get_user_model().objects.create_superuser(username='demo-staff-admin')
        cls.staff = get_user_model().objects.create_user(username='gate-only', is_staff=True)
        cls.active = Match.objects.get(status='active')
        cls.planned = Match.objects.filter(status='planned').first()
        cls.planned.kickoff = timezone.now() + timedelta(days=1)
        cls.planned.save(update_fields=['kickoff'])
        gate = Gate.objects.first()
        SecurityAlert.objects.create(match=cls.active, gate=gate, attempt_count=1, ticket_number='TCK-STAFF')
        SecurityAlert.objects.create(match=cls.active, gate=gate, attempt_count=2, ticket_number='TCK-CLOSED',
                                     acknowledged=True)
        seat = Seat.objects.filter(sector__stadium=cls.active.stadium).first()
        Ticket.objects.create(match=cls.active, seat=seat, price=45, number='TCK-STAFF-A', type='single')
        Ticket.objects.create(match=cls.planned, seat=seat, price=45, number='TCK-STAFF-B', type='single')

    def test_existing_admin_home_shows_matchday_and_shortcuts(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, 'Matchday overview')
        self.assertContains(response, reverse('admin:stadiums_match_change', args=[self.active.pk]))
        self.assertContains(response, reverse('admin:stadiums_match_change', args=[self.planned.pk]))
        self.assertContains(response, '1 unacknowledged alert')
        self.assertContains(response, reverse('admin:core_auditevent_changelist'))
        self.assertContains(response, reverse('admin:tickets_ticket_changelist'))

    def test_dashboard_does_not_expose_admin_record_shortcuts_without_permission(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('admin:index'))
        self.assertContains(response, reverse('access:alerts'))
        for name in ('admin:stadiums_match_changelist', 'admin:tickets_ticket_changelist', 'admin:core_auditevent_changelist'):
            self.assertNotContains(response, reverse(name))

    def test_ticket_lookup_filters_by_match_and_searches_ticket_number(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('admin:tickets_ticket_changelist'),
                                   {'q': 'TCK-STAFF', 'match__id__exact': self.active.pk})
        self.assertContains(response, 'TCK-STAFF-A')
        self.assertNotContains(response, 'TCK-STAFF-B')
        self.assertContains(response, 'Search by ticket number')

    def test_statistics_separates_sales_usage_and_capacity(self):
        self.client.force_login(self.admin)
        self.active.status = 'conducted'
        self.active.save(update_fields=['status'])
        MatchStatistics.objects.update_or_create(match=self.active, defaults={'tickets_sold': 9, 'tickets_used': 3})
        response = self.client.get(reverse('stadiums:statistics'),
                                   {'period': 'competition', 'competition': self.active.competition_id})
        self.assertContains(response, 'Tickets used')
        self.assertContains(response, 'Capacity')
        summary = next(item for item in response.context['report'].matches if item.match.id == self.active.pk)
        self.assertEqual((summary.tickets_sold, summary.tickets_used), (9, 3))
