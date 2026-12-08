from django.contrib import admin
from django.contrib.admin.views.main import ChangeList
from django.urls import reverse
from django.utils.html import format_html, format_html_join

from .models import AuditEvent, EventLog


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


class AuditChangeList(ChangeList):
    def get_filters_params(self, params=None):
        filters = super().get_filters_params(params)
        filters.pop('event', None)
        return filters


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    change_list_template = 'admin/core/auditevent/change_list.html'
    list_display_links = None
    list_filter = ('kind', 'created_at', 'target_type')
    search_fields = ('=id', 'target_label', 'target_id', 'actor', 'source')
    date_hierarchy = 'created_at'
    list_per_page = 50
    show_full_result_count = False
    readonly_fields = ('created_at', 'kind', 'target_label', 'target_type', 'target_id', 'actor',
                       'actor_id_snapshot', 'source', 'change_snapshot', 'related_events')
    fieldsets = (
        (None, {'fields': ('kind', 'target_label', 'created_at', 'actor', 'source')}),
        ('What changed', {'fields': ('change_snapshot', 'related_events')}),
        ('Record identifiers', {'fields': ('target_type', 'target_id', 'actor_id_snapshot'), 'classes': ('collapse',)}),
    )

    def get_changelist(self, request, **kwargs):
        return AuditChangeList

    def get_list_display(self, request):
        @admin.display(description='Record')
        def preview_link(obj):
            query = request.GET.copy()
            query['event'] = obj.pk
            return format_html('<a href="?{}">{}</a>', query.urlencode(), obj.target_label)

        return ('created_at', 'kind', preview_link, 'actor')

    def changelist_view(self, request, extra_context=None):
        response = super().changelist_view(request, extra_context)
        context = getattr(response, 'context_data', None)
        if context and 'cl' in context:
            page = context['cl'].result_list
            selected = request.GET.get('event')
            event = next((row for row in page if str(row.pk) == selected), None) or next(iter(page), None)
            if event:
                context.update(audit_event=event, audit_snapshot=self.change_snapshot(event),
                               audit_related=self.related_events(event))
        return response

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description='Event snapshot')
    def change_snapshot(self, obj):
        def display(value):
            if isinstance(value, bool):
                return 'Yes' if value else 'No'
            if isinstance(value, list):
                return ', '.join(map(str, value)) or 'None'
            return '–' if value is None else value

        keys = obj.before.keys() | obj.after.keys()
        if not keys:
            return 'The record identifier and label were retained.'
        rows = format_html_join('', '<tr><th scope="row">{}</th><td>{}</td><td>{}</td></tr>',
                                ((key.replace('_', ' ').capitalize(), display(obj.before.get(key)),
                                  display(obj.after.get(key))) for key in sorted(keys)))
        return format_html('<table><thead><tr><th>Field</th><th>Before</th><th>After</th></tr></thead>'
                           '<tbody>{}</tbody></table>', rows)

    @admin.display(description='Related audit events')
    def related_events(self, obj):
        if obj.target_type != 'access.securityalert':
            return '–'
        events = AuditEvent.objects.filter(target_type=obj.target_type, target_id=obj.target_id).exclude(pk=obj.pk)
        return format_html_join(', ', '<a href="{}">{} · #{}</a>',
                                ((reverse('admin:core_auditevent_change', args=[event.pk]),
                                  event.get_kind_display(), event.pk) for event in events[:30])) or '–'
