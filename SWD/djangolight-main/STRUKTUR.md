# Projektstruktur: Ticketing (Soccer)

Server-zentrierter Ticketshop auf Basis von Django. Diese Datei beschreibt, was in welchem Ordner liegt.
Stand: 03.12.2026. Anforderungen und Aufgaben stehen in [PROJECT.md](./PROJECT.md).

## Überblick

```
djangolight-main/
├── swd_django_demo/   Projektkonfiguration (Settings, URLs, DI-Container)
├── core/              Gemeinsame Basis: Enums, Datensätze, Interfaces, Layout
├── stadiums/          Stadion, Spiele, Statistik
├── tickets/           Tickets und Preise
├── customers/         Kunden, Login, Registrierung
├── orders/            Ticketverkauf (Use Case 4.1)
├── access/            Zutrittskontrolle (Use Case 4.2)
├── static/            CSS, JavaScript, Bilder
├── containers/        Deployment mit Docker
├── doc/               Unterlagen zur Lehrveranstaltung
└── .vscode/           Editor-Einstellungen
```

## Typischer Aufbau einer App

| Datei / Ordner | Inhalt |
|---|---|
| `models.py` | Datenbankmodelle |
| `managers.py` | Wiederverwendbare Datenbankabfragen |
| `services.py` | Fachlogik; Adapter für die Interfaces aus `core` |
| `views.py`, `urls.py` | HTTP-Anfragen und Adressen |
| `admin.py` | Pflege im Django-Admin |
| `apps.py` | App-Konfiguration |
| `templates/<app>/` | HTML-Vorlagen |
| `migrations/` | Änderungen am Datenbankschema |

Nicht jede App hat alle diese Dateien.

## Die Ordner im Detail

### `swd_django_demo/`: Projektkonfiguration

- `settings.py`: Einstellungen für die Entwicklung (SQLite)
- `settings_prod.py`: Abweichungen für den Betrieb im Container
- `urls.py`: ordnet jeder App ein URL-Präfix zu
- `containers.py`: Dependency-Injection-Container, verbindet die Services
- `apps.py`: erstellt den Container beim Start; `__init__.py` stellt `get_container()` bereit
- `wsgi.py`, `asgi.py`, `run_gunicorn.py`: Einstiegspunkte für den Webserver
- `test_dependency.py`, `test_settings_modules.py`: Tests für Container und Settings

### `core/`: gemeinsame Basis

- `enums.py`: Aufzählungen (Spielstatus, Zahlungsart, Ablehnungsgrund usw.)
- `domain.py`: unveränderliche Datensätze zum Austausch zwischen den Apps, dazu die fachlichen Fehlerklassen
- `interfaces.py`: Protocols `MatchCatalog`, `Tickets`, `Customers`, `Payments`, `Statistics`, `SecurityAlerts`
- `models.py`: abstrakte Basis des Benutzermodells
- `index_view.py`: leitet die Startseite zur Spielliste weiter
- `views.py`: Healthcheck unter `/health`
- `templates/core/base.html`: Grundlayout aller Seiten
- `tests.py`: Tests für Startseite und Healthcheck

### `stadiums/`: Stadion, Spiele, Statistik

- `models.py`: Stadion, Sektor, Sitz, Eingang, Team, Wettbewerb, Spiel, Statistiken
- `services.py`: `MatchCatalogService` (Stammdaten für die anderen Apps)
- `statistics.py`: `StatisticsService` (Verkäufe, Eintritte, Auslastung)
- `seeding.py`, `data/stadium.json`: Ausgangsdaten
- `management/commands/seed_stadium.py`: Befehl `manage.py seed_stadium`
- `views.py`: Statistikseite für Mitarbeitende

### `tickets/`: Tickets und Preise

- `models.py`: Preisregeln und Tickets (Einzel- und Dauerkarten)
- `services.py`: `TicketService`, erzeugt auch die Ticketnummern
- `seeding.py`, `data/tickets.json`: Preise und Demo-Dauerkarten
- `management/commands/seed_tickets.py`: Befehl `manage.py seed_tickets` (nach `seed_stadium` ausführen)

### `customers/`: Kunden

- `models.py`: `Customer`, zugleich das Django-Benutzermodell
- `services.py`: `CustomerService`
- `views.py`, `templates/`: Registrierung und Login

### `orders/`: Ticketverkauf

- `basket.py`: Warenkorb in der Session (Sitze eines Spiels)
- `services.py`: `OrderService`, führt den Kauf durch
- `payments.py`: simulierte Bezahlung
- `seating.py`: bereitet die Sitzverfügbarkeit für die Platzwahl auf
- `models.py`: Bestellung und Bestellpositionen
- `views.py`, `templates/`: Spielliste, Platzwahl, Warenkorb, Bestätigung, eigene Tickets
- `context_processors.py`: Anzahl im Warenkorb für die Navigation
- `templatetags/club_crests.py`: Vereinswappen in Vorlagen
- `logging/`: Logger der App
- `test_seat_picker.py`: Tests zur Platzwahl

### `access/`: Zutrittskontrolle

- `models.py`: Aufenthalte im Stadion, Zutrittsprotokoll, Sicherheitsalarme
- `services.py`: `AccessService` (Eintritt, Austritt) und `SecurityAlertService`
- `views.py`, `templates/`: simuliertes Drehkreuz und Alarmliste

### `static/`

- `css/`: Bootstrap, Icons samt Schriften (`fonts/`), `application.css`, `matchday.css`
- `js/`: Bootstrap, `theme.js`, `matchday.js` (Platzwahl)
- `img/`: Favicons und Vereinswappen (`clubs/`, Quellen in `SOURCES.md`)

### `containers/`

- `compose.yaml`: Betrieb mit Django, MariaDB und nginx
- `compose.test.yaml`: Tests gegen MariaDB
- `django-app/`, `nginx/`: Dockerfiles und Konfiguration
- `initial_data.sql`: Datenbankinhalt beim ersten Start (**veraltet**, enthält noch das alte Shop-Schema)

### `doc/` und `.vscode/`

- `doc/lab_instructions/`: Aufgabenstellung (PDF) und Projektbericht (DOCX)
- `.vscode/`: Debug-, Test- und Erweiterungseinstellungen

## Dateien im Hauptverzeichnis

| Datei | Inhalt |
|---|---|
| `manage.py` | Django-Befehle |
| `justfile` | Kurzbefehle (`just seed`, `just test`, `just runserver` usw.) |
| `pyproject.toml`, `uv.lock`, `.python-version` | Abhängigkeiten und Python-Version |
| `README.md` | Einstieg |
| `PROJECT.md` | Anforderungen und Aufgabenliste |
| `NEXT_SESSION.md` | Übergabenotiz |
| `CONTEXT.md`, `PROJECT_OVERVIEW.md`, `PROJECT_STRUCTURE.md` | **veraltet**, beschreiben noch den ursprünglichen Shop |
| `LICENSE` | Lizenz |
| `.gitignore`, `.gitattributes`, `.editorconfig`, `.dockerignore` | Werkzeugeinstellungen |

Lokal erzeugt und nicht in Git: `.venv/`, `db.sqlite3`, `__pycache__/`.

## URLs

| Adresse | App | Zweck |
|---|---|---|
| `/` | `core` | Weiterleitung zur Spielliste |
| `/tickets/` | `orders` | Ticketkauf |
| `/gate/` | `access` | Drehkreuz, Alarme unter `/gate/alerts/` |
| `/stadium/statistics/` | `stadiums` | Statistik |
| `/accounts/` | `customers` | Login und Registrierung |
| `/admin/` | Django | Stammdaten und Spielstatus |
