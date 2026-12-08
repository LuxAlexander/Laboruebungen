from django.contrib.auth.models import AbstractUser
from django.db import models

from core.event_models import EventLog  # noqa: F401 - registers the model


class Customer(AbstractUser):
    """
    Abstract base of the user model. customers.Customer is the concrete model (settings.AUTH_USER_MODEL);
    by inheriting from AbstractUser it keeps Django's login, logout and password handling.
    """

    class Meta:
        abstract = True

    def __str__(self) -> str:
        return self.username


class AuditEvent(models.Model):
    class Kind(models.TextChoices):
        ALERT = 'alert', 'Gate alert'
        ACKNOWLEDGE = 'acknowledge', 'Alert acknowledged'
        REOPEN = 'reopen', 'Alert reopened'
        DELETE = 'delete', 'Deleted'
        GRANT = 'grant', 'Access granted'
        REVOKE = 'revoke', 'Access revoked'
        AUTHORIZATION = 'authorization', 'Authorization changed'
        ACTIVATE = 'activate', 'Match activated'
        COMPLETE = 'complete', 'Match completed'
        CANCEL = 'cancel', 'Match cancelled'
        MATCH_STATUS = 'match_status', 'Match status changed'

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    kind = models.CharField(max_length=20, choices=Kind.choices, db_index=True)
    actor = models.CharField(max_length=150)
    actor_id_snapshot = models.CharField(max_length=64, blank=True)
    source = models.CharField(max_length=120)
    target_type = models.CharField(max_length=100)
    target_id = models.CharField(max_length=64)
    target_label = models.CharField(max_length=255)
    before = models.JSONField(default=dict, blank=True)
    after = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-created_at', '-pk']
        indexes = [models.Index(fields=['target_type', 'target_id'])]
        default_permissions = ('view',)

    def __str__(self):
        return f'{self.get_kind_display()}: {self.target_label}'
