import random
from datetime import date, datetime, time, timedelta
from typing import Optional

from django.db import transaction
from django.utils import timezone

from core.enums import CompetitionType, MatchStatus
from core.interfaces import Statistics, Tickets
from stadiums.models import Competition, Match, MatchStatistics, Stadium, Team

"""
Keeps the schedule alive: matches that are over are closed (conducted), and new ones are drawn until every
stadium has UPCOMING_MATCHES again. Called when the match list is opened.
"""

UPCOMING_MATCHES = 5
OVER_AFTER = timedelta(hours=3)  # the same limit as MatchManager.upcoming()
DAYS_BETWEEN_MATCHES = 7
INTERNATIONAL = {CompetitionType.CHAMPIONS_LEAGUE, CompetitionType.EUROPA_LEAGUE}
KICKOFF_TIMES = {CompetitionType.LEAGUE: time(17), CompetitionType.CUP: time(18),
                 CompetitionType.EUROPA_LEAGUE: time(21), CompetitionType.CHAMPIONS_LEAGUE: time(21),
                 CompetitionType.FRIENDLY: time(17)}


def season_of(day: date) -> str:
    """The season a day belongs to, e.g. "2026/27"; a season starts in July."""
    start = day.year if day.month >= 7 else day.year - 1
    return f"{start}/{(start + 1) % 100:02d}"


class ScheduleService:
    def __init__(self, statistics: Statistics, tickets: Tickets, rng: Optional[random.Random] = None):
        self.statistics = statistics
        self.tickets = tickets
        self.rng = rng or random.Random()

    def update(self) -> None:
        if not self._outdated():
            return
        with transaction.atomic():
            # locking the stadiums keeps two simultaneous page views from creating the matches twice
            stadiums = list(Stadium.objects.select_for_update().order_by("pk"))
            self._close_past_matches()
            for stadium in stadiums:
                self._fill_up(stadium)

    def _outdated(self) -> bool:
        """Cheap check without locks, so an up-to-date schedule costs only a few reads."""
        if self._past_matches().exists():
            return True
        return any(Match.objects.upcoming().filter(stadium=stadium).count() < UPCOMING_MATCHES
                   for stadium in Stadium.objects.filter(matches__isnull=False).distinct())

    @staticmethod
    def _past_matches():
        return Match.objects.filter(status__in=[MatchStatus.PLANNED, MatchStatus.ACTIVE],
                                    kickoff__lt=timezone.now() - OVER_AFTER)

    def _close_past_matches(self) -> None:
        for match_id in self._past_matches().order_by("kickoff").values_list("pk", flat=True):
            self.statistics.close_past_match(match_id)

    def _fill_up(self, stadium: Stadium) -> None:
        # home team and the kinds of competitions are taken from the matches the stadium already had
        previous = Match.objects.filter(stadium=stadium).select_related("home_team", "competition")
        latest = previous.order_by("-kickoff").first()
        if latest is None:
            return
        missing = UPCOMING_MATCHES - Match.objects.upcoming().filter(stadium=stadium).count()
        if missing <= 0:
            return

        competitions = sorted(set(previous.values_list("competition__name", "competition__type")))
        last = previous.exclude(status=MatchStatus.CANCELLED).order_by("-kickoff").first()
        day = max(timezone.localdate(last.kickoff) if last else date.min, timezone.localdate())

        for _ in range(missing):
            day += timedelta(days=DAYS_BETWEEN_MATCHES)
            drawn = self._draw(competitions, latest.home_team)
            if drawn is None:
                return
            name, competition_type, opponent = drawn
            self._create_match(stadium, name, competition_type, day, latest.home_team, opponent)

    def _draw(self, competitions: list[tuple[str, str]], home: Team) -> Optional[tuple[str, str, Team]]:
        """A random competition with a random opponent that fits it; None if no competition has one."""
        choices = []
        for name, competition_type in competitions:
            opponents = Team.objects.exclude(pk=home.pk).order_by("pk")
            if competition_type != CompetitionType.FRIENDLY:
                opponents = opponents.filter(international=competition_type in INTERNATIONAL)
            if opponents:
                choices.append((name, competition_type, list(opponents)))
        if not choices:
            return None
        name, competition_type, opponents = self.rng.choice(choices)
        return name, competition_type, self.rng.choice(opponents)

    def _create_match(self, stadium: Stadium, name: str, competition_type: str, day: date, home: Team,
                      away: Team) -> None:
        competition, _ = Competition.objects.get_or_create(name=name, season=season_of(day),
                                                           defaults={"type": competition_type})
        kickoff = timezone.make_aware(datetime.combine(day, KICKOFF_TIMES[CompetitionType(competition_type)]))
        match = Match.objects.create(competition=competition, stadium=stadium, home_team=home, away_team=away,
                                     kickoff=kickoff)
        # season ticket holders are admission-entitled for every match of their competition
        MatchStatistics.objects.create(match=match,
                                       tickets_sold=self.tickets.season_ticket_count(competition.pk))
