import logging
from contextvars import ContextVar

from django.apps import apps
from django.db import transaction
from django.db.models.signals import post_delete, post_save

"""
Writes every create, update and delete of the business models to the EventLog table and the "events" logger
(logs/events.log). Reading is not logged. Counters, gate scans and alerts are left out, they have own tables.
Model signals are not sent by QuerySet.update() and bulk_create(): change logged models with save().
"""

LOGGED_MODELS = [
    "customers.Customer", "auth.Group", "orders.Order", "tickets.Ticket", "tickets.PriceRule", "stadiums.Match",
    "stadiums.Team", "stadiums.Competition", "stadiums.Stadium", "stadiums.Sector", "stadiums.Gate",
]

logger = logging.getLogger("events")
_request = ContextVar("event_log_request", default=None)


class EventLogMiddleware:
    """Remembers the current request, so that the signal handlers know who is acting."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _request.set(request)
        try:
            return self.get_response(request)
        finally:
            _request.reset(token)


def _username() -> str:
    request = _request.get()
    if request is None:
        return "system"
    user = getattr(request, "user", None)
    return user.get_username() if user is not None and user.is_authenticated else "anonymous"


def _record(action: str, instance) -> None:
    from core.event_models import EventLog

    entry = EventLog.objects.create(username=_username(), action=action, object_type=instance._meta.object_name,
                                    object_id=str(instance.pk), object_label=str(instance)[:200])
    # the table entry is rolled back with its transaction, so the file line waits for the commit
    transaction.on_commit(lambda: logger.info("%s", entry))


def _saved(sender, instance, created, raw, update_fields, **kwargs) -> None:
    # every login stores last_login, which is not a change of the account
    if raw or (update_fields and set(update_fields) == {"last_login"}):
        return
    _record("created" if created else "updated", instance)


def _deleted(sender, instance, **kwargs) -> None:
    _record("deleted", instance)


def connect() -> None:
    for label in LOGGED_MODELS:
        model = apps.get_model(label)
        post_save.connect(_saved, sender=model, dispatch_uid=f"event_log_save_{label}")
        post_delete.connect(_deleted, sender=model, dispatch_uid=f"event_log_delete_{label}")
