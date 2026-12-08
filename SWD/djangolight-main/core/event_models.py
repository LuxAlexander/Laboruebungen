from django.db import models


class EventLog(models.Model):
    """
    One create, update or delete of a business object. User and object are stored as text, not as foreign keys,
    so an entry stays readable after they are gone.
    """

    class Action(models.TextChoices):
        CREATED = "created", "Created"
        UPDATED = "updated", "Updated"
        DELETED = "deleted", "Deleted"

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    username = models.CharField(max_length=150)  # "anonymous", or "system" outside of a request
    action = models.CharField(max_length=10, choices=Action.choices)
    object_type = models.CharField(max_length=50)
    object_id = models.CharField(max_length=40)
    object_label = models.CharField(max_length=200)

    class Meta:
        app_label = "core"
        ordering = ["-created_at", "-pk"]

    def __str__(self) -> str:
        return f"{self.username} {self.action} {self.object_type} #{self.object_id} ({self.object_label})"
