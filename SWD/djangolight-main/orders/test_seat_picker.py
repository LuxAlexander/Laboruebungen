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
