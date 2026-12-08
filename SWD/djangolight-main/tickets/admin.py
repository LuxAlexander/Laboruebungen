from django.contrib import admin

from tickets.models import PriceRule, Ticket


@admin.register(PriceRule)
class PriceRuleAdmin(admin.ModelAdmin):
    list_display = ("category", "competition_type", "price")
    list_filter = ("competition_type", "category")
    ordering = ("competition_type", "category")


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ("number", "type", "status", "seat", "match", "competition", "customer", "price")
    list_filter = ("type", "status", "seat__sector__name", "match", "competition")
    list_select_related = ("seat__sector__stadium", "match__home_team", "match__away_team", "competition", "customer")
    search_fields = ("number", "customer__username", "customer__last_name", "customer__email")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
    raw_id_fields = ("seat", "match", "competition", "customer")
