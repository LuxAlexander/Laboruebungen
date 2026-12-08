"""Audit the application ORM paths, retaining labels and actor IDs even after deletion."""
from contextvars import ContextVar
from functools import partial

from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.db.models.signals import m2m_changed, post_save, pre_delete, pre_save

from .enums import MatchStatus, TicketStatus
from .models import AuditEvent

Kind = AuditEvent.Kind
_request = ContextVar('audit_request', default=None)
APP_LABELS = {'access', 'customers', 'orders', 'stadiums', 'tickets'}
AUTH_FLAGS = ('is_active', 'is_staff', 'is_superuser')
WATCHED = {
    'access.securityalert': ('acknowledged',),
    'access.ticketusage': ('ticket_id', 'match_id'),
    'stadiums.gate': ('stadium_id',),
    'stadiums.match': ('status', 'stadium_id', 'competition_id'),
    'tickets.ticket': ('status', 'type', 'number', 'match_id', 'competition_id', 'customer_id', 'seat_id'),
    'auth.permission': ('content_type_id', 'codename'),
}
MATCH_EVENTS = {MatchStatus.ACTIVE: Kind.ACTIVATE, MatchStatus.CONDUCTED: Kind.COMPLETE,
                MatchStatus.CANCELLED: Kind.CANCEL}


class AuditActorMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _request.set(request)
        try:
            return self.get_response(request)
        finally:
            _request.reset(token)


def _label(instance):
    model = instance._meta.label_lower
    if model == 'access.securityalert':
        return f'Alert #{instance.pk} · {instance.ticket_number}'
    if model in {'auth.permission', 'stadiums.match', 'tickets.ticket', 'tickets.pricerule'}:
        return str(instance)
    if model == get_user_model()._meta.label_lower:
        return instance.get_username()
    return getattr(instance, 'name', None) or f'{instance._meta.verbose_name.capitalize()} #{instance.pk}'


def record(kind, target, using, *, before=None, after=None, gate_alert=False):
    request = _request.get()
    user = request.user if request is not None else None
    if gate_alert:
        actor, actor_id, source = f'Gate #{target.gate_id}', '', 'Gate scan'
    else:
        actor = user.get_username() if user is not None and user.is_authenticated else 'System'
        actor_id = str(user.pk) if user is not None and user.is_authenticated else ''
        match = request.resolver_match if request is not None else None
        source = match.view_name if match is not None else 'System / command'
    return AuditEvent.objects.using(using).create(
        kind=kind, actor=actor[:150], actor_id_snapshot=actor_id, source=source[:120],
        target_type=target._meta.label_lower, target_id=str(target.pk), target_label=_label(target)[:255],
        before=before or {}, after=after or {},
    )


def _delete(sender, instance, using, **kwargs):
    record(Kind.DELETE, instance, using)


def _watched_fields(sender):
    return AUTH_FLAGS if sender is get_user_model() else WATCHED[sender._meta.label_lower]


def _before_save(sender, instance, using, raw, update_fields, **kwargs):
    instance._audit_before = None
    if raw or instance.pk is None:
        return
    fields = _watched_fields(sender)
    if update_fields is not None:
        changed = {sender._meta.get_field(name).attname for name in update_fields}
        fields = tuple(field for field in fields if field in changed)
    if fields:
        instance._audit_before = sender._base_manager.using(using).filter(pk=instance.pk).values(*fields).first()


def _after_save(sender, instance, using, created, raw, **kwargs):
    if raw:
        return
    model = sender._meta.label_lower
    if created:
        if model == 'access.securityalert':
            record(Kind.ALERT, instance, using, gate_alert=True,
                   after={'ticket_number': instance.ticket_number, 'match_id': instance.match_id,
                          'gate_id': instance.gate_id, 'attempt_count': instance.attempt_count,
                          'acknowledged': instance.acknowledged})
        return
    saved = getattr(instance, '_audit_before', None)
    if not saved:
        return
    current = sender._base_manager.using(using).values(*saved).get(pk=instance.pk)
    before = {name: value for name, value in saved.items() if current[name] != value}
    after = {name: current[name] for name in before}
    if not before:
        return
    if model == 'access.securityalert':
        kind = Kind.ACKNOWLEDGE if after['acknowledged'] else Kind.REOPEN
    elif model == 'stadiums.match' and 'status' in after:
        kind = MATCH_EVENTS.get(after['status'], Kind.MATCH_STATUS)
    elif sender is get_user_model():
        kind = Kind.GRANT if all(after.values()) else Kind.REVOKE if not any(after.values()) else Kind.AUTHORIZATION
    elif model == 'tickets.ticket' and 'status' in after:
        if after['status'] == TicketStatus.CANCELLED:
            kind = Kind.REVOKE
        elif after['status'] == TicketStatus.SOLD:
            kind = Kind.GRANT
        elif before['status'] == TicketStatus.SOLD:
            kind = Kind.REVOKE
        else:
            kind = Kind.AUTHORIZATION
    else:
        kind = Kind.AUTHORIZATION
    record(kind, instance, using, before=before, after=after)


def _permission_labels(model, ids, using):
    objects = model._base_manager.using(using).filter(pk__in=ids)
    if model is Permission:
        return sorted(f'{permission.content_type.app_label}.{permission.codename}'
                      for permission in objects.select_related('content_type'))
    return list(objects.order_by('name').values_list('name', flat=True))


def _authorization_m2m(field, sender, instance, action, reverse, pk_set, using, **kwargs):
    # Django wraps these pre-signals and the membership write in the same transaction.
    if action not in {'pre_add', 'pre_remove', 'pre_clear'}:
        return
    owner_model, granted_model = field.model, field.remote_field.model
    owner_key, grant_key = field.m2m_field_name() + '_id', field.m2m_reverse_field_name() + '_id'
    through = sender._base_manager.using(using)
    if reverse:
        owner_ids = pk_set if pk_set is not None else through.filter(**{grant_key: instance.pk}).values_list(owner_key, flat=True)
        owners = owner_model._base_manager.using(using).filter(pk__in=owner_ids)
    else:
        owners = [instance]
    for owner in owners:
        before = set(through.filter(**{owner_key: owner.pk}).values_list(grant_key, flat=True))
        affected = {instance.pk} if reverse else (before if pk_set is None else pk_set)
        after = before | affected if action == 'pre_add' else before - affected
        if before != after:
            record(Kind.GRANT if action == 'pre_add' else Kind.REVOKE, owner, using,
                   before={field.name: _permission_labels(granted_model, before, using)},
                   after={field.name: _permission_labels(granted_model, after, using)})


def connect_audit_signals():
    user_model = get_user_model()
    for model in apps.get_models():
        label = model._meta.label_lower
        if model._meta.app_label in APP_LABELS or model in {Group, Permission}:
            pre_delete.connect(_delete, sender=model, dispatch_uid=f'audit-delete:{label}')
        if label in WATCHED or model is user_model:
            pre_save.connect(_before_save, sender=model, dispatch_uid=f'audit-before:{label}')
            post_save.connect(_after_save, sender=model, dispatch_uid=f'audit-after:{label}')
    for model, name in [(user_model, 'groups'), (user_model, 'user_permissions'), (Group, 'permissions')]:
        field = model._meta.get_field(name)
        m2m_changed.connect(partial(_authorization_m2m, field), sender=field.remote_field.through,
                            weak=False, dispatch_uid=f'audit-auth:{model._meta.label_lower}:{name}')
