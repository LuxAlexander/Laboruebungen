from django.contrib import admin, messages
from django.db import IntegrityError, transaction
from django.db.models import Count

from core.enums import MatchStatus
from stadiums.models import (Competition, CompetitionStatistics, Gate, Match, MatchStatistics, Sector, Stadium,
                             Team)
from stadiums.statistics import InvalidMatchStatus

"""
Master data is maintained here (no bespoke CRUD UI is required). Seats are not listed: 32,000 rows,
created by the seed command. The match status transitions are admin actions.
"""


class SectorInline(admin.TabularInline):
    model = Sector
    extra = 0


class GateInline(admin.TabularInline):
    model = Gate
    extra = 0


@admin.register(Stadium)
class StadiumAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "capacity")
    search_fields = ("name", "city")
    inlines = [SectorInline, GateInline]


@admin.register(Competition)
class CompetitionAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "season", "match_count")
    list_filter = ("type", "season")
    search_fields = ("name",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(matches_total=Count("matches"))

    @admin.display(description="Matches", ordering="matches_total")
    def match_count(self, competition):
        return competition.matches_total


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ("fixture", "competition", "kickoff", "status", "tickets_sold", "stadium")
    list_filter = ("status", "competition", "stadium")
    list_select_related = ("competition", "stadium", "home_team", "away_team", "statistics")
    search_fields = ("home_team__name", "away_team__name")
    date_hierarchy = "kickoff"
    actions = ["activate", "conduct", "cancel"]

    @admin.display(description="Match")
    def fixture(self, match):
        return f"{match.home_team} vs {match.away_team}"

    @admin.display(description="Tickets sold", ordering="statistics__tickets_sold")
    def tickets_sold(self, match):
        statistics = getattr(match, "statistics", None)
        return statistics.tickets_sold if statistics else 0

    @admin.action(description="Activate (open the gates)")
    def activate(self, request, queryset):
        for match_id in queryset.values_list('pk', flat=True):
            try:
                with transaction.atomic():
                    match = Match.objects.select_for_update().get(pk=match_id)
                    if match.status == MatchStatus.PLANNED:
                        match.status = MatchStatus.ACTIVE
                        match.save(update_fields=['status'])
            except IntegrityError:
                self.message_user(request, f"{match}: another match in this stadium is already active.",
                                  messages.ERROR)

    @admin.action(description="Set conducted (adds statistics to the competition)")
    def conduct(self, request, queryset):
        from swd_django_demo import get_container
        statistics = get_container().statistics_service()
        for match in queryset:
            try:
                statistics.conduct_match(match.pk)
            except InvalidMatchStatus as e:
                self.message_user(request, f"{match}: {e}", messages.ERROR)

    @admin.action(description="Cancel")
    def cancel(self, request, queryset):
        with transaction.atomic():
            eligible = queryset.select_related(None).filter(status__in=[MatchStatus.PLANNED, MatchStatus.ACTIVE])
            for match in eligible.select_for_update().order_by('pk'):
                match.status = MatchStatus.CANCELLED
                match.save(update_fields=['status'])


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "international")
    list_filter = ("international",)
    search_fields = ("name",)
    ordering = ("name",)


@admin.register(MatchStatistics)
class MatchStatisticsAdmin(admin.ModelAdmin):
    list_display = ("match", "tickets_sold", "tickets_used")
    list_filter = ("match__competition", "match__status")
    list_select_related = ("match__home_team", "match__away_team")
    search_fields = ("match__home_team__name", "match__away_team__name")
    ordering = ("-match__kickoff",)


@admin.register(CompetitionStatistics)
class CompetitionStatisticsAdmin(admin.ModelAdmin):
    list_display = ("competition", "matches_conducted", "tickets_sold", "tickets_used", "capacity")
    list_filter = ("competition__type", "competition__season")
    list_select_related = ("competition",)
