from django.contrib import admin

from core.models import EventLog


@admin.register(EventLog)
class EventLogAdmin(admin.ModelAdmin):
    """A log is only read: no adding, changing or deleting here."""
    list_display = ("created_at", "username", "action", "object_type", "object_id", "object_label")
    list_filter = ("action", "object_type")
    search_fields = ("username", "object_label", "object_id")
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
