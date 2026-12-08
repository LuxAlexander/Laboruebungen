# Soccer Ticketing

Django prototype for the FH Salzburg Software Design Lab, by Susanne Lastowicka and Alexander Lux. It implements **single-match ticket sales (UC 4.1)** and **stadium access control (UC 4.2)**. Season tickets are seeded for access control; season-ticket sales are outside this team's scope.

- [Lab assignment](doc/lab_instructions/SWD-Projekt-Ticketing.pdf) and [team report](doc/lab_instructions/SWD-Project-Ticketing.docx)
- [Planning artifacts and diagrams](../Soccer_Ticketing/) and [project requirements and task tracker](PROJECT.md)

## Run locally

### First-time setup

Use **Python 3.14** and [uv](https://docs.astral.sh/uv/getting-started/installation/). Run these commands from the repository root. Django uses a local `db.sqlite3` file by default; Docker and `just` are not needed.

```bash
cd SWD/djangolight-main
uv sync --locked
uv run python manage.py migrate
uv run python manage.py seed_stadium
uv run python manage.py seed_tickets
```

The seed creates 32,000 seats across eight sectors, four gates, eight fixtures, price rules and 20 season tickets. It is safe to rerun, but existing fixture dates and statuses are not reset. If you have a database from the old starter shop, back it up and move it aside before running the ticketing migrations on a fresh database.

### Start the app

After setup, run this from `SWD/djangolight-main` whenever you want to start the development server:

```bash
uv run python manage.py runserver 127.0.0.1:8000
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/). Press `Ctrl+C` in the terminal to stop the server.

If the project `.venv` is already set up, you can replace `uv run python` with `.venv/Scripts/python.exe` on Windows (Git Bash), or `.venv/bin/python` on macOS and Linux.

For the staffed counter, alerts, statistics or match administration, create a local staff account with `uv run python manage.py createsuperuser`, then sign in at [/admin/](http://127.0.0.1:8000/admin/).

## Try the two use cases

1. **Buy a ticket.** Open [Matches](http://127.0.0.1:8000/tickets/) and select the fixture marked **gates open** if you also want to test entry. Choose a **sector → row block → row → seat**, or use **Choose directly by sector, row and seat**. The price sidebar shows the price per seat for that fixture. The oval map is schematic, not an official Red Bull Arena seating plan.
2. **Check out.** Open the basket and use the simulated card `4111 1111 1111 1111` for success or `4000 0000 0000 0002` for a decline. Never enter real card data. Anonymous online checkout allows one ticket; sign in to buy more. Staff can simulate a cash sale at the counter. Copy the ticket number from the confirmation page.
3. **Try the gate.** In the [gate simulator](http://127.0.0.1:8000/gate/), enter the ticket number for the active match. A second entry without leaving is denied and creates a [staff alert](http://127.0.0.1:8000/gate/alerts/). Choose **Leave**, then **Enter** again to try re-entry. If no suitable fixture is active, check match status in [Django admin](http://127.0.0.1:8000/admin/).

Available seats use their sector colour. Sold seats are grey with an **×**, reserved seats are black, and seats in your basket have a blue outline. Adding a seat to your basket does not hold it.

**Reserve a seat.** Sign in with an account that holds a non-cancelled, paid season ticket, select seats, and choose **Reserve without paying** in the basket. Reserved and purchased single-match tickets share the four-seat limit per account and match. Reservations stay held until paid or cancelled; there is no automatic expiration. You can pay for them one at a time at the current ticket price or cancel them from **My tickets → My reservations**. Staff with permission to change tickets can use **Cancel selected unpaid reservations** in Admin → Tickets. An unpaid reservation is not valid at the gate.

## Where the code lives

| App | Responsibility |
| --- | --- |
| `stadiums` | Stadiums, sectors, seats, fixtures, gates and utilisation statistics. |
| `tickets` | Pricing, ticket validity and the seat states used by the picker. |
| `orders` | Matchday console, session basket, checkout and simulated payment. The seat picker uses server-rendered HTML with a Canvas overview and direct picker in `static/js/matchday.js`. |
| `access` | Gate simulation, entry and exit audit log, and staff alerts. |
| `customers` | Registration, authentication and the customer model. |
| `core` / `swd_django_demo` | Shared records and protocols, URL configuration, settings and dependency injection. |

The app exposes server-rendered web pages, not a public REST API. Core routes include `/tickets/`, `/tickets/basket/`, `/gate/`, `/gate/alerts/` (staff), `/stadium/statistics/` (staff) and `/health`.

## Staff audit log

Admin → Event log lists general record creation, edits and deletion. Admin → Audit events is the detailed audit for gate alerts, match lifecycle and authorization. A change can appear in both when it falls into both scopes.

Run `uv run python manage.py migrate` on existing checkouts before using Admin → Audit events. Viewing the log requires the **Can view audit event** permission (included for superusers). The log is read-only in Django admin. Search by ticket, record, actor, or event ID; select a record to see before/after values and related alert events.

The audit starts when this version is deployed; it does not reconstruct historical changes. It records new gate alerts, acknowledgements, reopening an alert, match lifecycle changes, domain-model and Django group/permission deletions (including through ORM cascades), and staff or ticket authorization changes. It does not record reads, ordinary data edits, or credential fields. ORM model saves and membership operations are audited; direct SQL, database maintenance, and bulk authorization updates that bypass model saves are not supported audit paths. Use the existing admin actions or explicit model saves instead.

## Run the tests

From `SWD/djangolight-main`:

```bash
uv run python manage.py test orders.test_seat_picker -v 2
uv run python manage.py test orders.test_reservations orders.test_checkout access.test_gate -v 2
uv run python manage.py test -v 2
```

The focused suites cover seat availability, reservation eligibility and cancellation, denied payment rollback, purchase limits, and admission and re-entry rules.

SQLite is the verified local setup. It does not exercise row-level locks. The separate `just test-mariadb` recipe requires Docker and has not been verified for ticketing concurrency. The main Docker Compose stack still contains the starter-shop `containers/initial_data.sql`; use SQLite for the demo until the bootstrap is updated.

## Lab reference: creating a Django project from scratch

These commands are for a **new, empty directory**, not for setting up or starting this checkout. Replace `my_app` with the name of the app you want to create.

```bash
uv init --python 3.14
uv add django
uv run django-admin startproject swd_django_demo .
uv run python manage.py startapp my_app
```

## License

Project code: [MIT](LICENSE). Club crest sources and rights are listed with the [crest assets](static/img/clubs/SOURCES.md).
