from dependency_injector.wiring import Provide, inject
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm, UserCreationForm
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme

from core.domain import TicketInfo
from core.enums import TicketStatus, TicketType
from core.interfaces import MatchCatalog, Tickets
from customers.forms import DeleteAccountForm, ProfileForm
from customers.models import Customer


class RegistrationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = Customer
        fields = ("username", "email", "first_name", "last_name")


def register(request: HttpRequest) -> HttpResponse:
    """Creates a customer account and logs it in."""
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if request.method == "POST":
        form = RegistrationForm(request.POST)
        if form.is_valid():
            login(request, form.save())
            if url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
                return redirect(next_url)
            return redirect("orders:match_list")
    else:
        form = RegistrationForm()
    return render(request, "customers/register.html", {"form": form, "next": next_url})


@login_required
def account_settings(request: HttpRequest) -> HttpResponse:
    """Lets the logged-in user change their data and password; both forms post to this page."""
    action = request.POST.get("action")
    # a separate instance: an invalid form must not change request.user, which the navigation shows
    customer = Customer.objects.get(pk=request.user.pk)
    profile_form = ProfileForm(request.POST if action == "profile" else None, instance=customer)
    password_form = PasswordChangeForm(customer, request.POST if action == "password" else None)

    if profile_form.is_bound and profile_form.is_valid():
        profile_form.save()
        messages.success(request, "Your data has been saved.")
        return redirect("customers:settings")
    if password_form.is_bound and password_form.is_valid():
        update_session_auth_hash(request, password_form.save())  # stay logged in
        messages.success(request, "Your password has been changed.")
        return redirect("customers:settings")

    return render(request, "customers/settings.html",
                  {"profile_form": profile_form, "password_form": password_form})


@login_required
@inject
def delete_account(request: HttpRequest, catalog: MatchCatalog = Provide["match_catalog"],
                   tickets: Tickets = Provide["ticket_service"]) -> HttpResponse:
    """
    Deactivates the account. The row stays, because orders and tickets refer to it; tickets remain valid at the gate.
    Staff accounts are only managed in the admin site, so nobody locks themselves out of it.
    """
    if request.user.is_staff:
        raise PermissionDenied

    form = DeleteAccountForm(request.user, request.POST if request.method == "POST" else None)
    if form.is_valid():
        # Serialize account closure with reservations and checkout for this customer.
        with transaction.atomic():
            customer = Customer.objects.select_for_update().get(pk=request.user.pk)
            if any(t.type == TicketType.SINGLE and t.status == TicketStatus.RESERVED
                   for t in tickets.tickets_for_customer(customer.pk)):
                form.add_error(None, "Pay for or cancel your unpaid reservations in My tickets before deleting your account.")
            else:
                customer.is_active = False
                customer.save(update_fields=["is_active"])
        if not form.errors:
            logout(request)
            messages.success(request, "Your account has been deleted.")
            return redirect("orders:match_list")

    return render(request, "customers/delete_account.html",
                  {"form": form, "open_tickets": _open_tickets(request.user.pk, catalog, tickets)})


def _open_tickets(customer_id: int, catalog: MatchCatalog, tickets: Tickets) -> list[TicketInfo]:
    """Paid tickets that can still be used at the gate after account closure."""
    upcoming = {match.id for match in catalog.upcoming_matches()}
    return [t for t in tickets.tickets_for_customer(customer_id)
            if t.status == TicketStatus.SOLD and (t.competition_id or t.match_id in upcoming)]
