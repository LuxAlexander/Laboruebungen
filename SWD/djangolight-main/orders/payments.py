import uuid

from core.domain import MAX_CASH_OVERPAYMENT, PaymentFailed, PaymentRequest
from core.enums import PaymentMethod, SalesChannel

# a test card number that the simulated provider always declines
DECLINED_CARD = "4000000000000002"


def _luhn_valid(number: str) -> bool:
    digits = [int(d) for d in number]
    checksum = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        checksum += d
    return checksum % 10 == 0


class SimulatedPaymentService:
    """
    Adapter for core.interfaces.Payments. No real payment provider is connected (non-goal):
    cash is accepted at staffed counters only and must cover the amount (but not exceed it by more than MAX_CASH_OVERPAYMENT), a credit card must be 13-19 digits and pass the Luhn check,
    and DECLINED_CARD is always declined (to demonstrate the rollback of a failed purchase).
    """

    def pay(self, request: PaymentRequest) -> str:
        if request.method == PaymentMethod.CASH:
            if request.channel != SalesChannel.COUNTER:
                raise PaymentFailed("cash is accepted at staffed ticket counters only")
            if request.cash_received is None:
                raise PaymentFailed("please enter the amount of cash received")
            if request.cash_received < request.amount:
                raise PaymentFailed(f"{request.amount - request.cash_received:.2f} € missing")
            maximum = request.amount + MAX_CASH_OVERPAYMENT
            if request.cash_received > maximum:
                raise PaymentFailed(f"at most {maximum:.2f} € cash can be accepted")
            return f"CASH-{uuid.uuid4().hex[:12].upper()}"

        card = request.card_number.replace(" ", "")
        if not (card.isdigit() and 13 <= len(card) <= 19 and _luhn_valid(card)):
            raise PaymentFailed("invalid credit card number")
        if card == DECLINED_CARD:
            raise PaymentFailed("card declined")
        return f"CARD-{uuid.uuid4().hex[:12].upper()}"
