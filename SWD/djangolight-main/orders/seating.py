from collections import defaultdict
from itertools import batched

from core.domain import MatchInfo
from core.interfaces import MatchCatalog, Tickets

ROWS_PER_BLOCK = 40
_STATE_CODES = {"available": "a", "sold": "s", "reserved": "r", "selected": "p"}


def stadium_seating(catalog: MatchCatalog, tickets: Tickets, match: MatchInfo, selected: set[int]):
    """Prepare seat availability once for HTML drill-down and the compact canvas/picker data."""
    occupied = tickets.occupied_seat_states(match)
    layout = defaultdict(dict)
    for sector_id, row, number, seat_id in catalog.seat_coordinates(match.stadium_id):
        seats = layout[sector_id].setdefault(row, {})
        state = occupied.get(seat_id)
        seats[number] = {
            "id": seat_id, "number": number,
            "state": state.value if state else "selected" if seat_id in selected else "available",
        }
    sectors, map_data = [], []
    for sector in catalog.sectors(match.stadium_id):
        rows = []
        for number, seats in layout[sector.id].items():
            marks = ["-"] * max(seats)
            for seat in seats.values():
                marks[seat["number"] - 1] = _STATE_CODES[seat["state"]]
            rows.append({"number": number, "seats": list(seats.values()), "marks": "".join(marks),
                         "free": marks.count("a")})
        blocks = [{"first": group[0]["number"], "last": group[-1]["number"], "rows": group,
                   "free": sum(r["free"] for r in group)} for group in batched(rows, ROWS_PER_BLOCK)]
        sectors.append({"sector": sector, "price": tickets.price(sector, match), "blocks": blocks,
                        "free": sum(b["free"] for b in blocks)})
        map_data.append({"id": sector.id, "name": sector.name,
                         "blocks": [{"first": b["first"],
                                     "rows": [[r["number"], r["marks"]] for r in b["rows"]]} for b in blocks]})
    return sectors, map_data
