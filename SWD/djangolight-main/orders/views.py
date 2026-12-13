from decimal import Decimal, InvalidOperation

from dependency_injector.wiring import Provide, inject
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.domain import MAX_CASH_OVERPAYMENT, TicketingError
from core.enums import MatchStatus, PaymentMethod, SalesChannel, TicketStatus, TicketType
from core.interfaces import MatchCatalog, Tickets
from stadiums.schedule import ScheduleService

from .basket import MAX_TICKETS_PER_PERSON, Basket
from .logging import logger
from .seating import stadium_seating
from .services import MAX_ANONYMOUS_ONLINE, OrderService

SESSION_ORDERS = "my_order_ids"  # orders placed in this session (lets anonymous buyers see their confirmation)
SESSION_PAYMENT = "failed_payment"  # choice of a rejected purchase, so that the payment form can restore it


def _channel(request: HttpRequest) -> SalesChannel:
    """Staff users act as the staffed ticket counter (anonymous sale, cash allowed); everyone else buys online."""
    return SalesChannel.COUNTER if request.user.is_staff else SalesChannel.ONLINE


def _customer_id(request: HttpRequest) -> int | None:
    if request.user.is_authenticated and not request.user.is_staff:
        return request.user.pk
    return None


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _amount(value) -> Decimal | None:
    """A money amount typed by the user ("50", "50.5" or "50,50"), None if it is not one."""
    try:
        amount = Decimal(str(value).strip().replace(",", "."))
        if not amount.is_finite() or amount < 0:
            return None
        return amount.quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


@inject
def match_list(request: HttpRequest, catalog: MatchCatalog = Provide["match_catalog"],
               schedule: ScheduleService = Provide["schedule_service"]) -> HttpResponse:
    """Step 1: the upcoming matches. Past ones are closed and new ones created first."""
    schedule.update()
    return render(request, "orders/match_list.html", {"matches": catalog.upcoming_matches()})


@inject
def match_detail(request: HttpRequest, match_id: int, catalog: MatchCatalog = Provide["match_catalog"],
                 tickets: Tickets = Provide["ticket_service"]) -> HttpResponse:
    """Steps 2-3: choose a sector, a row and an available seat; prices are shown per sector."""
    match = catalog.get_match(match_id)
    if match is None:
        raise Http404("Match does not exist")

    basket = Basket.load(request.session)
    selected_ids = basket.seat_ids if basket.match_id == match.id else []
    try:
        sectors, map_data = stadium_seating(catalog, tickets, match, set(selected_ids))
    except TicketingError as e:  # no price defined for this competition
        messages.error(request, str(e))
        return redirect("orders:match_list")

    sector_id = _int(request.GET.get("sector"))
    sector = next((s for s in sectors if s["sector"].id == sector_id), None)
    block_number = _int(request.GET.get("block"))
    row_number = _int(request.GET.get("row"))
    block, row = None, None
    if sector:
        for candidate in sector["blocks"]:
            row = next((r for r in candidate["rows"] if r["number"] == row_number), None)
            if row:
                block = candidate
                break
        if not block:
            block = next((b for b in sector["blocks"] if b["first"] == block_number), None)
    context = {
        "match": match,
        "sectors": sectors,
        "sector": sector,
        "row_block": block,
        "row": row,
        "map_data": map_data,
        "selected_ids": selected_ids,
    }
    return render(request, "orders/match_detail.html", context)


@require_POST
@inject
def add_seat(request: HttpRequest, catalog: MatchCatalog = Provide["match_catalog"],
             tickets: Tickets = Provide["ticket_service"]) -> HttpResponse:
    match = catalog.get_match(_int(request.POST.get("match_id")))
    if match is None:
        raise Http404("Match does not exist")
    seat_id = _int(request.POST.get("seat_id"))
    seats = catalog.get_seats([seat_id]) if seat_id else []
    if not seat_id:
        sector_id, row, number = (_int(request.POST.get(k)) for k in ("sector", "row", "number"))
        if sector_id and row and number:
            seats = [s for s in catalog.seats(sector_id, row) if s.number == number]
    sector = catalog.get_sector(seats[0].sector_id) if seats else None
    if not sector or sector.stadium_id != match.stadium_id:
        raise Http404("Seat does not exist for this stadium")
    seat = seats[0]

    # the seat buttons send this with fetch and update the page themselves, so the scroll position is kept
    wants_json = "application/json" in request.headers.get("Accept", "")
    basket = Basket.load(request.session)
    if basket.reservation_id is not None:
        message = 'Finish payment for your reservation or clear the current selection first.'
        if wants_json:
            return JsonResponse({"redirect": reverse('orders:basket_overview'), "message": message})
        messages.info(request, message)
        return redirect('orders:basket_overview')
    state, error = "available", None
    if basket.match_id == match.id and seat.id in basket.seat_ids:  # second click deselects the seat
        basket.remove(seat.id)
    elif seat.id in tickets.taken_seat_ids(match, seat.sector_id):
        state, error = "sold", f"Seat {seat.label} is not available any more."
    else:
        try:
            basket.add(match.id, seat.id)
            state = "selected"
        except TicketingError as e:
            error = str(e)
    if wants_json:
        count = len(basket) if basket.match_id == match.id else 0
        return JsonResponse({"seat_id": seat.id, "state": state, "error": error, "count": count})
    if error:
        messages.error(request, error)
    return redirect(reverse("orders:match_detail", args=[match.id], query={"sector": sector.id, "row": seat.row}))


@require_POST
def remove_seat(request: HttpRequest) -> HttpResponse:
    Basket.load(request.session).remove(_int(request.POST.get("seat_id")))
    return redirect("orders:basket_overview")


@require_POST
def clear_basket(request: HttpRequest) -> HttpResponse:
    Basket.load(request.session).clear()
    return redirect("orders:basket_overview")


@inject
def basket_overview(request: HttpRequest, order_service: OrderService = Provide["order_service"],
                    tickets: Tickets = Provide['ticket_service']) -> HttpResponse:
    """Step 4: the selected seats with prices and the payment form."""
    basket = Basket.load(request.session)
    summary = order_service.get_order_summary(basket)
    channel = _channel(request)
    customer_id = _customer_id(request)
    failed_payment = request.session.pop(SESSION_PAYMENT, {})
    context = {
        "order": summary,
        "channel": channel,
        "cash_allowed": channel == SalesChannel.COUNTER,
        "cash_selected": channel == SalesChannel.COUNTER and failed_payment.get("method") == PaymentMethod.CASH,
        "cash_received": failed_payment.get("cash_received", ""),
        "max_cash": summary.total_price + MAX_CASH_OVERPAYMENT,
        "needs_login": (channel == SalesChannel.ONLINE and not request.user.is_authenticated
                        and len(summary.lines) > MAX_ANONYMOUS_ONLINE),
        "max_tickets": MAX_TICKETS_PER_PERSON,
        'paying_reservation': basket.reservation_id is not None,
        'can_reserve': (basket.reservation_id is None and customer_id is not None
                        and summary.match is not None and summary.match.status in (MatchStatus.PLANNED, MatchStatus.ACTIVE)
                        and tickets.has_season_ticket(customer_id)),
    }
    return render(request, "orders/basket_overview.html", context)


@login_required
@require_POST
@inject
def reserve_seats(request: HttpRequest, order_service: OrderService = Provide['order_service']) -> HttpResponse:
    basket = Basket.load(request.session)
    try:
        count = order_service.reserve(basket, _customer_id(request))
    except TicketingError as exc:
        messages.error(request, str(exc))
        return redirect('orders:basket_overview')
    basket.clear()
    messages.success(request, f'{count} seat(s) reserved. Pay or cancel from My tickets.')
    return redirect('orders:order_list')


@login_required
@require_POST
@inject
def pay_reservation(request: HttpRequest, reservation_id: int, tickets: Tickets = Provide['ticket_service']) -> HttpResponse:
    customer_id = _customer_id(request)
    ticket = tickets.reservation_for_customer(reservation_id, customer_id) if customer_id is not None else None
    if ticket is None:
        raise Http404('Reservation not found')
    basket = Basket.load(request.session)
    if basket.seat_ids and basket.reservation_id != ticket.id:
        messages.error(request, 'Clear your current selection before paying for a reservation.')
    else:
        basket.pay_reservation(ticket.id, ticket.match_id, ticket.seat.id)
    return redirect('orders:basket_overview')


@login_required
@require_POST
@inject
def cancel_reservation(request: HttpRequest, reservation_id: int, tickets: Tickets = Provide['ticket_service']) -> HttpResponse:
    if not tickets.cancel_reservation(reservation_id, request.user.pk):
        raise Http404('Reservation not found')
    basket = Basket.load(request.session)
    if basket.reservation_id == reservation_id:
        basket.clear()
    messages.success(request, 'Reservation cancelled. The seat is available again.')
    return redirect('orders:order_list')


@require_POST
@inject
def place_order(request: HttpRequest, order_service: OrderService = Provide["order_service"]) -> HttpResponse:
    """Step 5: pay and buy. Business failures are shown as messages, the basket stays as it is."""
    basket = Basket.load(request.session)
    try:
        method = PaymentMethod(request.POST.get("payment_method", PaymentMethod.CREDIT_CARD))
    except ValueError:
        method = PaymentMethod.CREDIT_CARD
    try:
        summary = order_service.purchase(basket, _customer_id(request), _channel(request), method,
                                         request.POST.get("card_number", ""),
                                         _amount(request.POST.get("cash_received", "")))
    except TicketingError as e:
        logger.info(f"purchase rejected: {e}")
        messages.error(request, str(e))
        # never keep the card number, only the chosen method and the cash amount
        request.session[SESSION_PAYMENT] = {"method": method.value,
                                            "cash_received": request.POST.get("cash_received", "")[:12]}
        return redirect("orders:basket_overview")

    basket.clear()
    request.session[SESSION_ORDERS] = request.session.get(SESSION_ORDERS, []) + [summary.order_number]
    messages.success(request, f"Thank you! Order #{summary.order_number} is complete.")
    if summary.change is not None:
        messages.info(request, f"Cash received: {summary.cash_received:.2f} € · "
                               f"Change to return: {summary.change:.2f} €")
    return redirect("orders:confirmation", order_id=summary.order_number)


@inject
def confirmation(request: HttpRequest, order_id: int,
                 order_service: OrderService = Provide["order_service"]) -> HttpResponse:
    """The ticket numbers of an order: for its customer, staff, or the session that placed it."""
    allowed = (order_id in request.session.get(SESSION_ORDERS, []) or request.user.is_staff
               or order_service.order_belongs_to(order_id, _customer_id(request)))
    order = order_service.get_order(order_id) if allowed else None
    if order is None:
        raise Http404("Order not found")
    return render(request, "orders/confirmation.html", {"order": order})


@login_required
@inject
def order_list(request: HttpRequest, order_service: OrderService = Provide["order_service"],
               tickets: Tickets = Provide["ticket_service"], catalog: MatchCatalog = Provide['match_catalog']) -> HttpResponse:
    """The logged-in customer's orders and season tickets."""
    customer_tickets = tickets.tickets_for_customer(request.user.pk)
    reservations = [t for t in customer_tickets if t.type == TicketType.SINGLE and t.status == TicketStatus.RESERVED]
    matches = {match_id: catalog.get_match(match_id) for match_id in {t.match_id for t in reservations}}
    context = {
        "orders": order_service.get_orders(request.user.pk),
        "season_tickets": [t for t in customer_tickets if t.type == TicketType.SEASON and t.status == TicketStatus.SOLD],
        'reservations': [(t, matches[t.match_id]) for t in reservations],
    }
    return render(request, "orders/order_list.html", context)
