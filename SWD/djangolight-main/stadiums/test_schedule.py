import random
from datetime import date

from django.test import TestCase
from django.urls import reverse

from core.enums import CompetitionType, MatchStatus
from stadiums.models import CompetitionStatistics, Match
from stadiums.schedule import UPCOMING_MATCHES, ScheduleService, season_of
from stadiums.seeding import seed_stadium
from stadiums.statistics import StatisticsService
from swd_django_demo import get_container

CONFIG = {
    "stadium": {"name": "Arena", "street": "s", "postal_code": "1", "city": "c"},
    "sectors": [{"name": "A", "capacity": 2, "category": "cat1"}],
    "teams": ["Home", "Local", "Foreign"],
    "international_teams": ["Foreign"],
    "competitions": [{"name": "League", "type": "league", "season": "2026/27"},
                     {"name": "CL", "type": "champions_league", "season": "2026/27"}],
    "matches": [
        {"competition": "League", "home": "Home", "away": "Local", "days_from_today": -2, "time": "17:00",
         "status": "active"},
        {"competition": "CL", "home": "Home", "away": "Foreign", "days_from_today": -1, "time": "21:00"},
    ],
}


class TestSchedule(TestCase):
    def setUp(self):
        seed_stadium(CONFIG)
        self.schedule = ScheduleService(StatisticsService(), get_container().ticket_service(), random.Random(1))

    def test_closes_past_matches_and_counts_them(self):
        self.schedule.update()

        past = Match.objects.filter(kickoff__lt=Match.objects.upcoming().first().kickoff)
        self.assertEqual([m.status for m in past], [MatchStatus.CONDUCTED] * 2)
        self.assertEqual(sum(s.matches_conducted for s in CompetitionStatistics.objects.all()), 2)

    def test_fills_up_with_weekly_matches(self):
        self.schedule.update()

        days = [m.kickoff.date() for m in Match.objects.upcoming()]
        self.assertEqual(len(days), UPCOMING_MATCHES)
        self.assertEqual({(later - earlier).days for earlier, later in zip(days, days[1:])}, {7})

    def test_opponents_fit_the_competition(self):
        self.schedule.update()

        for match in Match.objects.upcoming():
            international = match.competition.type == CompetitionType.CHAMPIONS_LEAGUE
            self.assertEqual((match.home_team.name, match.away_team.international), ("Home", international))

    def test_running_twice_creates_nothing_more(self):
        self.schedule.update()
        count = Match.objects.count()

        self.schedule.update()

        self.assertEqual(Match.objects.count(), count)

    def test_seeding_again_works_after_new_matches(self):
        self.schedule.update()

        seed_stadium(CONFIG)

    def test_opening_the_match_list_updates_the_schedule(self):
        response = self.client.get(reverse("orders:match_list"))

        self.assertEqual(len(response.context["matches"]), UPCOMING_MATCHES)

    def test_season_changes_in_july(self):
        self.assertEqual(season_of(date(2027, 6, 30)), "2026/27")
        self.assertEqual(season_of(date(2027, 7, 1)), "2027/28")
