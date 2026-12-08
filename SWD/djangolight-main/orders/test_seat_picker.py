from django.test import TestCase
from django.urls import reverse

from stadiums.models import Match, Seat, Sector
from tickets.models import Ticket


class TestSeatPicker(TestCase):
    @classmethod
    def setUpTestData(cls):
        from io import StringIO

        from django.core.management import call_command

        call_command("seed_stadium", stdout=StringIO())
        call_command("seed_tickets", stdout=StringIO())
        cls.match = Match.objects.get(status="active")
        cls.sector = Sector.objects.get(name="A")
        cls.url = reverse("orders:match_detail", args=[cls.match.pk])

    def test_sector_opens_four_row_blocks_before_showing_rows(self):
        response = self.client.get(self.url, {"sector": self.sector.pk})

        self.assertContains(response, "Rows 1–40")
        self.assertContains(response, "Rows 121–160")
        self.assertNotContains(response, 'data-row="1"')

        response = self.client.get(self.url, {"sector": self.sector.pk, "block": 41})
        self.assertContains(response, 'data-row="41"')
        self.assertContains(response, 'data-row="80"')
        self.assertNotContains(response, 'data-row="81"')

    def test_row_direction_is_explained_at_each_picker_level(self):
        for selection in ({}, {"sector": self.sector.pk},
                          {"sector": self.sector.pk, "block": 41},
                          {"sector": self.sector.pk, "row": 42}):
            with self.subTest(selection=selection):
                response = self.client.get(self.url, selection)
                self.assertContains(response, "Within each block, lower row numbers are closer to the pitch.")
                self.assertIn(b'id="stadium-map"', response.content, "Missing the shared stadium map")
                self.assertNotIn(b'class="pitch-edge"', response.content)
                if "sector" in selection:
                    self.assertContains(response, "Stadium map zoomed to sector A")
                if "block" in selection or "row" in selection:
                    self.assertContains(response, 'data-active-block="41"')

    def test_map_receives_the_fixture_crests_in_home_away_order(self):
        response = self.client.get(self.url)
        self.assertIn(b'data-home-crest="/static/img/clubs/salzburg.png"', response.content)
        self.assertIn(b'data-away-crest="/static/img/clubs/rapid.png"', response.content)

    def test_map_highlights_the_opened_row_not_the_whole_block_as_a_row(self):
        block = self.client.get(self.url, {"sector": self.sector.pk, "block": 41})
        self.assertNotContains(block, 'data-active-row="42"')

        row = self.client.get(self.url, {"sector": self.sector.pk, "row": 42})
        self.assertContains(row, 'data-active-row="42"', count=2)  # map and direct picker
        self.assertContains(row, "Row 42 highlighted.")

    def test_map_assets_bypass_cache_for_the_previous_picker(self):
        response = self.client.get(self.url, {"sector": self.sector.pk})
        self.assertRegex(response.content, rb'src="/static/js/matchday\.js\?v=[^\"]+"')
        self.assertRegex(response.content, rb'href="/static/css/matchday\.css\?v=[^\"]+"')

    def test_seat_states_use_matching_tickets_and_basket(self):
        seats = list(Seat.objects.filter(sector=self.sector, row=1).order_by("number")[:3])
        for seat, status in zip(seats, ("sold", "reserved")):
            Ticket.objects.create(number=f"TCK-{status.upper()}", type="single", status=status,
                                  match=self.match, seat=seat, price=45)
        self.client.post(reverse("orders:add_seat"), {"match_id": self.match.pk, "seat_id": seats[2].pk})

        response = self.client.get(self.url, {"sector": self.sector.pk, "row": 1})
        for seat, state in zip(seats, ("sold", "reserved", "selected")):
            self.assertContains(response, f'data-seat="{seat.number}" data-state="{state}"')

    def test_direct_picker_adds_a_seat_and_returns_to_its_row(self):
        response = self.client.post(reverse("orders:add_seat"), {
            "match_id": self.match.pk, "sector": self.sector.pk, "row": 42, "number": 50,
        }, follow=True)

        self.assertContains(response, 'data-seat="50" data-state="selected"')
        self.assertContains(response, "Sector A · Row 42")
