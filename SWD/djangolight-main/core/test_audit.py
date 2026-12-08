from io import StringIO

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import call_command
from django.db import transaction
from django.test import TestCase
from django.urls import reverse

from access.models import SecurityAlert
from access.services import SecurityAlertService
from stadiums.models import Gate, Match, Seat, Sector, Stadium, Team
from tickets.models import Ticket


class AuditTrailTests(TestCase):
    def events(self):
        model = apps.all_models['core'].get('auditevent')
        self.assertIsNotNone(model, 'Expected a durable audit event model')
        return model.objects

    def test_queryset_delete_preserves_the_deleted_record(self):
        team = Team.objects.create(name='Audit example')
        key = str(team.pk)
        Team.objects.filter(pk=team.pk).delete()
        entry = self.events().get(kind='delete', target_type='stadiums.team', target_id=key)
        self.assertEqual(entry.target_label, 'Audit example')

    def test_rolled_back_delete_is_not_logged(self):
        team = Team.objects.create(name='Kept team')
        key = str(team.pk)
        with transaction.atomic():
            team.delete()
            transaction.set_rollback(True)
        self.assertFalse(self.events().filter(kind='delete', target_type='stadiums.team', target_id=key).exists())

    def test_cascaded_domain_deletions_each_have_an_event(self):
        stadium = Stadium.objects.create(name='Cascade example', street='Demo', postal_code='5020', city='Salzburg')
        sector = Sector.objects.create(stadium=stadium, name='A', capacity=1, category='A')
        seat = Seat.objects.create(sector=sector, row=1, number=1)
        stadium_id = stadium.pk
        stadium.delete()
        for model, key in [('stadium', stadium_id), ('sector', sector.pk), ('seat', seat.pk)]:
            self.assertTrue(self.events().filter(kind='delete', target_type=f'stadiums.{model}', target_id=str(key)).exists())

    def test_group_membership_grant_and_reverse_clear_are_logged(self):
        user = get_user_model().objects.create_user(username='audit-member')
        group = Group.objects.create(name='Ticket counter')
        user.groups.add(group)
        user.groups.add(group)
        group.user_set.clear()
        entries = self.events().filter(target_type='customers.customer', target_id=str(user.pk))
        self.assertEqual(list(entries.order_by('pk').values_list('kind', flat=True)), ['grant', 'revoke'])
        self.assertEqual(entries.get(kind='grant').after, {'groups': ['Ticket counter']})

    def test_group_permission_changes_have_a_distinct_target(self):
        group = Group.objects.create(name='Gate staff')
        permission = Permission.objects.get(content_type__app_label='access', codename='view_securityalert')
        group.permissions.add(permission)
        permission.group_set.remove(group)
        entries = self.events().filter(target_type='auth.group', target_id=str(group.pk))
        self.assertEqual(list(entries.order_by('pk').values_list('kind', flat=True)), ['grant', 'revoke'])

    def test_only_privilege_fields_are_logged_and_admin_actor_is_preserved(self):
        user = get_user_model().objects.create_user(username='operator')
        admin = get_user_model().objects.create_superuser(username='audit-admin')
        self.client.force_login(admin)
        response = self.client.post(reverse('admin:customers_customer_change', args=[user.pk]), {
            'username': 'operator', 'is_active': 'on', 'is_staff': 'on', '_save': 'Save',
            'date_joined_0': user.date_joined.date().isoformat(), 'date_joined_1': '12:00:00',
        })
        self.assertEqual(response.status_code, 302, response.context['adminform'].form.errors if response.context else '')
        entry = self.events().get(kind='grant', target_type='customers.customer', target_id=str(user.pk))
        self.assertEqual(entry.actor, 'audit-admin')
        self.assertEqual(entry.before, {'is_staff': False})
        self.assertEqual(entry.after, {'is_staff': True})
        user.refresh_from_db()
        user.first_name = 'Unrelated'
        user.save(update_fields=['first_name'])
        self.assertEqual(self.events().filter(target_id=str(user.pk), target_type='customers.customer').count(), 1)

    def test_audit_view_is_read_only_and_requires_its_own_permission(self):
        ordinary = get_user_model().objects.create_user(username='ordinary-staff', is_staff=True)
        url = reverse('admin:core_auditevent_changelist')
        self.client.force_login(ordinary)
        self.assertEqual(self.client.get(url).status_code, 403)
        ordinary.user_permissions.add(Permission.objects.get(content_type__app_label='core', codename='view_auditevent'))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:core_auditevent_add')).status_code, 403)


class MatchdayAuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_stadium', stdout=StringIO())
        call_command('seed_tickets', stdout=StringIO())
        cls.admin = get_user_model().objects.create_superuser(username='matchday-audit-admin')

    def setUp(self):
        self.client.force_login(self.admin)

    def test_gate_alert_acknowledgement_is_linked_and_idempotent(self):
        from .models import AuditEvent

        gate = Gate.objects.first()
        SecurityAlertService().notify_double_entry('TCK-AUDIT', Match.objects.get(status='active').pk, gate.pk, 2)
        alert = SecurityAlert.objects.get(ticket_number='TCK-AUDIT')
        url = reverse('access:acknowledge', args=[alert.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(self.client.post(url).status_code, 302)
        events = AuditEvent.objects.filter(target_type='access.securityalert', target_id=str(alert.pk))
        raised = events.get(kind='alert')
        acknowledgement = events.get(kind='acknowledge')
        self.assertEqual(raised.actor, f'Gate #{gate.pk}')
        self.assertEqual(acknowledgement.actor, self.admin.username)
        self.assertEqual(acknowledgement.after, {'acknowledged': True})
        audit_list = self.client.get(reverse('admin:core_auditevent_changelist'),
                                     {'q': 'TCK-AUDIT', 'event': acknowledgement.pk})
        self.assertEqual(audit_list.context['audit_event'], acknowledgement)
        self.assertContains(audit_list, 'Event details')
        self.assertContains(audit_list, reverse('admin:core_auditevent_change', args=[raised.pk]))
        webpage = self.client.get(reverse('admin:core_auditevent_change', args=[acknowledgement.pk]))
        self.assertContains(webpage, reverse('admin:core_auditevent_change', args=[raised.pk]))

    def test_match_admin_actions_record_the_actual_transitions(self):
        from .models import AuditEvent

        active = Match.objects.get(status='active')
        planned, another = list(Match.objects.filter(status='planned', stadium=active.stadium)[:2])
        matches = reverse('admin:stadiums_match_changelist')
        for action, target, kind in [('conduct', active, 'complete'), ('activate', planned, 'activate'),
                                     ('cancel', another, 'cancel')]:
            self.assertEqual(self.client.post(matches, {'action': action, '_selected_action': [target.pk]}).status_code, 302)
            event = AuditEvent.objects.get(kind=kind, target_type='stadiums.match', target_id=str(target.pk))
            self.assertEqual(event.actor, self.admin.username)
            self.assertNotEqual(event.before['status'], event.after['status'])

    def test_ticket_revocation_and_restoration_are_logged(self):
        from .models import AuditEvent

        ticket = Ticket.objects.first()
        for status in ('cancelled', 'sold'):
            ticket.status = status
            ticket.save(update_fields=['status'])
        events = AuditEvent.objects.filter(target_type='tickets.ticket', target_id=str(ticket.pk))
        self.assertEqual(list(events.order_by('pk').values_list('kind', flat=True)), ['revoke', 'grant'])
