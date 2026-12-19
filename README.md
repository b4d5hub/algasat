# AlgaSat

AlgaSat helps coastal teams prioritize algae sampling. Users define monitoring zones on a map and follow chlorophyll observations in French or Arabic. Laboratory testing remains the authority on safety.

## Run the current app

From the repository root, with a Python 3.11+ virtual environment active, run

```sh
cd backend
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8767
```

Open [the local app](http://127.0.0.1:8767/). Checkout runs in test mode. Measurements depend on observations and seasonal reference data. See the [setup notes](frontend/README.md) for environment settings.

## Repository layout

| Directory | Responsibility |
| --- | --- |
| [frontend](frontend/) | Django templates, styles, fonts, maps and charts |
| [backend/config](backend/config/) | Django settings, routing and WSGI |
| [backend/accounts](backend/accounts/) | Authentication and notification preference forms |
| [backend/billing](backend/billing/) | Plans, limits and subscription eligibility |
| [backend/monitor](backend/monitor/) | Zone placement, observation filtering, seasonal comparisons and bulletin display |
| [backend/processing](backend/processing/) | Copernicus ingestion, baselines, CHL/SST/SPM rasters, bloom polygons, zone statuses, site reports ([runbook](docs/BACKEND_RUNBOOK.md)) |
| [backend/api](backend/api/) | REST API for the frontend, docs at `/api/docs/` ([integration guide](docs/FRONTEND_INTEGRATION.md)) |
| [backend/alerts](backend/alerts/) | Status-change alerts by Email and WhatsApp (FR/AR), test notifications |
| [backend/portal](backend/portal/) | Request handlers, translations, shared models and migration history |
| [backend/tests](backend/tests/) | Integration tests across modules |
| [data](data/) | Coverage bounds, quality and freshness limits, planned scoring thresholds and an empty backtest event list |
| [scripts](scripts/) | Optional product preview capture with Playwright and Chrome |
| [docs](docs/) | Product brief, software plan and design guidelines |

The web app uses SQLite locally. The database and downloaded data stay outside Git. For configuration, export the variables in [.env.example](.env.example) in your shell. Django reads the process environment directly.

## Development

Run these commands from `backend/` to reproduce the [GitHub Actions checks](.github/workflows/ci.yml).

```sh
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python manage.py collectstatic --noinput
```

Create a short-lived branch such as `feature/dashboard` from `main` and open a pull request against `main`. Include schema migrations and tests with the change.

## Planned data flow

Copernicus downloads, automated scoring, scheduled alerts, bot linking and production PostgreSQL are planned integrations. The current dashboard reads stored observations.

```mermaid
flowchart LR
    Source[Copernicus Marine] -->|One regional grid per day| Job[run_daily]
    Job --> Score[Zone scores and FR/AR bulletins]
    Score --> DB[(PostgreSQL)]
    Browser[Browser] <-->|HTML and forms| Web[Django web app]
    Web <--> DB
    DB -->|Saved results and recipients| Alerts[Alert service]
    Job -->|After saving results| Alerts
    Alerts --> Email[Email]
    Alerts --> Telegram[Telegram]
    Bot[run_bot] <-->|Chat linking| Telegram
    Bot <--> DB
```

See the [software plan](docs/AlgaSat_Software_Plan.md), [product brief](docs/PRODUCT.md) and [design guidelines](docs/DESIGN.md).
