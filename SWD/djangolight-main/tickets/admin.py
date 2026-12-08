from django.contrib import admin
from django.db import transaction

from core.enums import TicketStatus, TicketType
from tickets.models import PriceRule, Ticket
from tickets.services import release_reservation


@admin.register(PriceRule)
class PriceRuleAdmin(admin.ModelAdmin):
    list_display = ("category", "competition_type", "price")
    list_filter = ("competition_type", "category")
    ordering = ("competition_type", "category")


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("number", "type", "status", "seat", "match", "competition", "customer", "price")
    list_filter = ("type", "status", "seat__sector__name", ("match", admin.RelatedOnlyFieldListFilter), "competition")
    list_select_related = ("seat__sector__stadium", "match__home_team", "match__away_team", "competition", "customer")
    search_fields = ("number", "customer__username", "customer__last_name", "customer__email")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    search_help_text = "Search by ticket number or customer username, last name or email. Filter by match or status."
    raw_id_fields = ("seat", "match", "competition", "customer")
    actions = ['cancel_reservations']

    @admin.action(permissions=['change'], description='Cancel selected unpaid reservations')
    def cancel_reservations(self, request, queryset):
        count = 0
        with transaction.atomic():
            reserved = queryset.select_related(None).filter(status=TicketStatus.RESERVED, type=TicketType.SINGLE)
            for ticket in reserved.select_for_update().order_by('pk'):
                release_reservation(ticket)
                count += 1
        self.message_user(request, f'{count} unpaid reservation(s) cancelled. Other tickets were not changed.')
