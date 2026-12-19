# AlgaSat backend runbook

Implements the technical handoff (revision 2, 18 December 2026): Part A (ingestion) and Part B (processing, zone statuses, storage, API). The frontend contract is in [FRONTEND_INTEGRATION.md](FRONTEND_INTEGRATION.md).

AlgaSat produces **monitoring indicators**. It never says that water or shellfish are toxic or safe; laboratory analysis remains the authority.

## Architecture

```
Copernicus Marine ──(ingest, daily 06:30 UTC, 7-day lookback)──▶ MinIO raw/ + raw_asset READY
                                                                       │
                                         worker (every 10 min)  ◀──────┘
   baselines (monthly Q50/Q90/Q95, SST day-of-year P90) ─▶ processed/ COG + PNG, bloom_event
   zone statuses (per zone, day, layer) ─▶ zone_status, zone_alert ─▶ alerts outbox ─▶ Email / WhatsApp
   site reports (on demand) ─▶ reports/ PDF + CSV
                                                                       │
                     web: Django + REST API (/api, docs at /api/docs/) ◀┘   PostgreSQL + PostGIS
```

| Docker service | Role |
|---|---|
| `db` | PostgreSQL 16 + PostGIS 3.4 |
| `minio` / `minio-init` | Object storage, bucket `algasat-data` |
| `web` | Migrations, regional tiles, the existing Django pages and the REST API (gunicorn, port 8000) |
| `ingest` | `manage.py ingest --loop --at 06:30` |
| `worker` | `manage.py process_ready --loop --interval 600`: processing, statuses, alerts, site reports |

## Start

```sh
cp .env.example .env    # set passwords, DJANGO_SECRET_KEY, Copernicus credentials, email / WhatsApp
docker compose up --build -d
docker compose run --rm web python manage.py createsuperuser             # Django admin at /admin/
docker compose run --rm web python manage.py seed_demo --password <pw>  # optional SYNTHETIC demo data
```

Without Docker: `cd backend && pip install -r requirements-worker.txt && python manage.py migrate && python manage.py seed_regions && python manage.py runserver` (SQLite + local folder `backend/object-store/`).

### Vercel web deployment

Use the Django preset with `backend` as the project root and enable access to files outside the root directory. Leave the install and build overrides unset. The web function uses `requirements.txt`. The build stages templates, JSON and PDF fonts before Vercel collects static files. Run the workers and the full test suite with `requirements-worker.txt`.

Set a stable `DJANGO_SECRET_KEY`, the `POSTGRES_*` connection variables and any custom domains in `DJANGO_ALLOWED_HOSTS`. Run migrations once from a trusted release environment against the same PostgreSQL database. Connect the web app and worker to the same object store. Without PostgreSQL the temporary SQLite preview loses writes on cold starts.

## Real data: first run

1. Create a Copernicus Marine account and put `COPERNICUSMARINE_SERVICE_USERNAME` / `_PASSWORD` in `.env`.
2. `python manage.py resolve_datasets` lists the dataset IDs and variables of the SST NRT, SST REP and SPM MY products. Copy the chosen IDs into `.env` (`ALGASAT_SST_NRT_DATASET_ID`, `ALGASAT_SST_REP_DATASET_ID`, `ALGASAT_SPM_MY_DATASET_ID`) and check `ALGASAT_SST_VARIABLE`. Until then, ingestion skips those layers.
3. Backfill the history, which is resumable (rerun to retry failed days):
   ```sh
   python manage.py ingest --dataset B --aoi souss-massa --start 2017-01-01 --end 2025-12-31   # CHL MY
   python manage.py ingest --dataset H --aoi souss-massa --start 2010-01-01 --end 2023-12-31   # SST REP
   python manage.py ingest --dataset I --aoi souss-massa --start 2017-01-01 --end 2025-12-31   # SPM MY
   ```
   For the hackathon demo, a sample is enough, for example the demo month(s) of 2019–2025 for CHL.
4. `python manage.py ingest` downloads the last 7 days (A, F, G). Then `python manage.py process_ready` builds the baselines automatically and computes everything.
5. Optional: `python manage.py build_baseline --aoi souss-massa --layer chl --cutoff 2026-01-01` pre-builds all 12 months.

Dataset letters follow the handoff: A CHL NRT 1 km, B CHL MY 1 km, F SPM NRT, G SST NRT, H SST REP, I SPM MY. The 300 m display, reflectance (D) and plankton groups (E) are not wired yet (post-MVP).

## Commands

| Command | Purpose |
|---|---|
| `seed_regions` | Create/update regional tiles from `data/aoi_tiles.json` (Souss-Massa active, Dakhla ready but inactive) |
| `ingest` | Daily download with lookback (`--loop --at HH:MM`), or backfill (`--dataset --aoi --start --end`) |
| `resolve_datasets` | Toolbox describe of the products whose dataset ID must be resolved |
| `register_raw_asset` | Register local NetCDF files as READY assets (manual ingestion) |
| `build_baseline` | Monthly baselines and the SST heatwave climatology |
| `process_ready` | Process + statuses + alerts + reports (`--loop`, `--skip-alerts`) |
| `refresh_statuses` | Recompute zone statuses (`--zone ID`) |
| `seed_demo` | SYNTHETIC demo data and account |

## How the method works (prototype thresholds, in `backend/processing/layers.py`)

1. **Decode** (B2.1): CF decoding (fill value, scale, offset). Missing, non-finite and, for CHL/SPM, non-positive values are rejected. SST is converted from kelvin to °C. Optional uncertainty and flag masks can be configured once confirmed on a real file.
2. **Baseline** (B2.2): per pixel and calendar month, Q50/Q90/Q95 with the pinned `linear` method, from valid observations strictly before the target date. A pixel is accepted with at least 30 valid days spanning at least 3 years. MY products are preferred, with NRT filling the gaps. History grids that differ are aligned with documented linear interpolation.
3. **Classification**: 1 = above Q95, 0 = not, 255 = No Data. Anomaly = value / Q50 (CHL, SPM) or value − Q50 (SST).
4. **Blooms** (B2.6, CHL): 8-neighbour clusters of at least 2 pixels become valid EPSG:4326 MultiPolygons with geodesic area. A proximity record is written when a polygon touches a zone buffer (metric, default 5 km).
5. **Zone status** (B2.3), per zone, day and layer:
   - coverage < 0.30, or less than half the zone with an accepted baseline → `NO_DATA`;
   - ≥ 10% of pixels above Q95 **and** a candidate cluster of at least 2 px → `PRELEVEMENT_PRIORITAIRE`;
   - ≥ 10% above Q90, **or** the anomaly rising 3 valid days in a row to at least 1.2 × Q50 (SST: +0.5 °C), **or** a candidate bloom of at least 5 px touching the buffer → `VIGILANCE`;
   - otherwise `NORMAL`.

   The displayed status is the highest of the last 3 valid days (within 10 days). A cloudy day shows `NO_DATA` and does not reset the zone.
6. **Marine heatwaves** (B2.4, SST): Hobday et al. (2016). Day-of-year P90 with an 11-day window and 31-day smoothing; at least 5 days above it; gaps of 2 days or fewer are joined.
7. **Alerts**: processing writes a status change (excluding `NO_DATA`) for recent days to the `alerts` outbox. The alerts module sends Email and WhatsApp in French or Arabic, with advice by zone type and the disclaimer. Synthetic data is never sent.

**Two placeholders were tightened during testing.** Both need validation with the biotech member:

- The rising-anomaly rule now needs the latest value to be clearly above normal. Without that, 1.03 → 1.05 → 1.07 triggered Vigilance.
- Proximity raises a status only for events of 5 pixels or more. By definition about 5% of pixels exceed Q95 every day, so 2-pixel "events" are frequent noise. Proximity records are still stored for every event.

## Outputs and storage

```
raw/copernicus/{dataset_id}/{dataset_version}/{date}/{aoi_id}/{variable_set_hash}/{sha256}.nc
baseline/{aoi_id}/{layer}/{version_key}/month=MM.nc | doy_p90.nc
processed/{detector_version}/{aoi_id}/{date}/{run_id}/{layer}/value.tif, anomaly.tif, anomaly_value.tif, value.png, anomaly.png, events.geojson
reports/{report_id}/report.pdf, report.csv
```

Tables: `aoi`, `ingestion_run`, `ingestion_lock`, `raw_asset`, `baseline_version`, `processing_run`, `raster_asset`, `bloom_event`, `zone_alert`, `zone_status`, `site_report` (app `processing`); user zones are `portal_zone` (typed polygons); `alerts_statusnotification` is the outbox. On PostgreSQL, `aoi` and `bloom_event` get generated PostGIS `geom` columns with GIST indexes.

**Idempotency:** the run key is a hash of the AOI, layer, date, input asset IDs, baseline, detector version and settings. Reruns do nothing. A newer revision (by `fetched_at`) creates a new run, the old one stops being current, and statuses follow.

The existing Django pages (`portal`, `monitor`) now read real CHL statuses: the worker writes `portal.Observation` rows and `Zone.baseline`.

## Tests

`cd backend && python manage.py test` runs 52 tests. They cover:

- **Statuses:** quantiles, candidate and ratio cases (below, equal, above threshold, no baseline, invalid value, zero denominator); each status, the 0.30 coverage cut-off, No Data, smoothing, one status change and an unchanged status.
- **Geometry and outputs:** connectivity, geodesic area, distance and buffer; COG georeferencing, units and No Data.
- **Reruns and revisions:** idempotent reruns, new revisions, all-missing input (No Data, no bloom alert), checksum mismatch.
- **Heatwaves.**
- **Ingestion:** success, deduplication, retries with backoff, UNAVAILABLE dates, invalid files never READY, locks, lookback, resumable backfill.
- **API:** authentication, plans, zone validation and isolation, monitoring endpoints, site reports, email dispatch, the synthetic-alert guard and the WhatsApp payload.

All tests pass on SQLite and on PostgreSQL 16 + PostGIS 3.4. Test fixtures are synthetic, not satellite data.

## Not done yet / to validate

- **Live Copernicus downloads have not been tested** from here; the code follows the Toolbox API (v2) and is tested with a fake downloader. Run `resolve_datasets` and one `ingest` first.
- **Docker images** were not built here (Docker Hub was blocked); the compose file is validated and the same requirements install and pass the tests in a clean environment.
- **The demo the handoff asks for still needs real data:** seven real days, and a check for false positives in sediment-rich and upwelling areas.
- **All thresholds are placeholders** to agree on with the biotech member and to backtest.
- **WhatsApp:** messages outside a 24-hour conversation need an approved Meta template (`WHATSAPP_TEMPLATE`).
- **Not built yet (post-MVP):** B2.5 spectral and plankton-group context, the optional DINO rule, the 300 m display, the B4 MODIS detector and B5 species detection. The PDF report is in French only.
