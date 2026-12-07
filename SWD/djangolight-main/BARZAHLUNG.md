# Barzahlung: maximal angenommenen Betrag begrenzen

Stand: 03.12.2026. Barzahlung gibt es nur am Ticketschalter (Mitarbeiter-Login).

## Aktuelle Regel

Angenommen wird höchstens **zu zahlender Betrag + 100 €**. Beispiel: Bei 45 € sind höchstens 145 € möglich.

| Wo | Aufgabe |
|---|---|
| `core/domain.py` | `MAX_CASH_OVERPAYMENT = Decimal("100")` |
| `orders/payments.py` | Serverprüfung, lehnt höhere Beträge ab (maßgeblich) |
| `orders/views.py` | berechnet `max_cash` für die Seite |
| `static/js/checkout.js` | zeigt die Warnung und blockiert den Kaufbutton |
| `orders/test_cash_payment.py` | testet 145 € (erlaubt) und 145,01 € (abgelehnt) |

## Möglichkeiten, die Grenze zu ändern

Die Varianten 2 bis 4 sind **noch nicht umgesetzt**.

### 1. Anderen Aufschlag verwenden

Nur den Wert in `core/domain.py` ändern:

```python
MAX_CASH_OVERPAYMENT = Decimal("50")
```

Seite und Serverprüfung übernehmen ihn automatisch. Die Tests mit 145 € müssen angepasst werden.

### 2. Zusätzlich eine feste Obergrenze

Zum Beispiel nie mehr als 200 €, egal wie viele Tickets:

```python
# core/domain.py
MAX_CASH_TOTAL = Decimal("200")

def max_cash_for(amount: Decimal) -> Decimal:
    return max(amount, min(amount + MAX_CASH_OVERPAYMENT, MAX_CASH_TOTAL))
```

`max(amount, ...)` stellt sicher, dass man immer mindestens passend zahlen kann.

### 3. Nur bis zum nächsten sinnvollen Schein

Zum Beispiel aufgerundet auf die nächsten 50 €: Bei 45 € sind 50 € möglich, bei 135 € sind es 150 €.

```python
from decimal import ROUND_CEILING

def max_cash_for(amount: Decimal) -> Decimal:
    step = Decimal("50")
    return (amount / step).to_integral_value(rounding=ROUND_CEILING) * step
```

Das ist streng: Wer 45 € mit einem 100-€-Schein bezahlen will, wird abgelehnt.

### 4. Grenze ohne Codeänderung einstellen

Den Aufschlag in `settings.py` oder über eine Umgebungsvariable festlegen. Dafür muss der Wert über den
Dependency-Injection-Container (`swd_django_demo/containers.py`) an den Zahlungsservice übergeben werden.
Soll das Personal ihn im Admin ändern können, braucht es ein eigenes Modell und eine Migration.

## Bei Variante 2 oder 3 beachten

`max_cash_for(amount)` an **beiden** Stellen verwenden, damit Anzeige und Serverprüfung gleich bleiben:

- `orders/payments.py`: `maximum = max_cash_for(request.amount)`
- `orders/views.py`: `"max_cash": max_cash_for(summary.total_price)`

`checkout.js` muss nicht geändert werden, es liest die Grenze aus der Seite.
