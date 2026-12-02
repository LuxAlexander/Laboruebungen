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

Available seats use their sector colour. Sold seats are grey with an **×**, reserved seats are black, and seats in your basket have a blue outline. The picker can display reservations already stored in the database, but there is no reservation or cancellation workflow yet. Adding a seat to your basket is not a reservation.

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

## Run the tests

From `SWD/djangolight-main`:

```bash
uv run python manage.py test orders.test_seat_picker -v 2
uv run python manage.py test -v 2
```

The seat-picker tests cover the row blocks, database-backed seat states and direct selection. The full suite currently includes two stale dependency-injection tests that reference the removed `product_service` and fail independently of the picker.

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
