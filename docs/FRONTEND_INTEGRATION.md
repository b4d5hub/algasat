# AlgaSat — Frontend integration guide

This guide is for the frontend developer. It explains how to connect the frontend to the AlgaSat backend: running it, signing users in, drawing zones, showing statuses, maps, history and reports.

- **Interactive reference (every endpoint, try it live):** `http://localhost:8000/api/docs/` (Swagger). The raw OpenAPI schema is at `/api/schema/`, and you can use it to generate a typed client.
- **Base URL:** `http://localhost:8000/api` in development.
- **All requests and responses are JSON**, except map files (PNG/GeoTIFF), CSV and PDF downloads.

---

## 1. Run the backend on your machine

**Option A: Docker (full stack: PostgreSQL/PostGIS, MinIO, API, workers)**

```sh
cp .env.example .env          # set POSTGRES_PASSWORD, MINIO_ACCESS_KEY, MINIO_SECRET_KEY, DJANGO_SECRET_KEY
docker compose up --build -d
docker compose run --rm web python manage.py seed_demo --password demo-pass-2026
```

**Option B: plain Python (SQLite + local folder, fastest)**

```sh
cd backend
python -m pip install -r requirements-worker.txt
python manage.py migrate
python manage.py seed_demo --password demo-pass-2026
python manage.py runserver
```

`seed_demo` creates **synthetic demo data**: 7 recent days of chlorophyll, sea temperature and turbidity on the Souss-Massa tile, plus the demo account **`demo@algasat.local` / `demo-pass-2026`** (Institution plan) with two zones. On those days a chlorophyll anomaly grows offshore Agadir and a warm episode starts, so you will see every status. Run it again on another day to get fresh "recent" dates.

**CORS:** the API accepts browser calls from `http://localhost:3000` and `http://localhost:5173`. To allow another origin, set `ALGASAT_CORS_ORIGINS` in `.env` (comma-separated).

---

## 2. Rules the interface must follow

These come from the project's scientific and legal constraints. Please treat them as requirements.

1. **Never say a zone is "toxic", "safe", "sain" or "dangereux".** Statuses are monitoring indicators. Show the `disclaimer` returned by the API (or its FR/AR version from `/api/meta`) on the dashboard, zone pages and reports.
2. **`NO_DATA` is not `NORMAL`.** Clouds or missing data give `NO_DATA`. Display it as "Pas de donnée récente" / "لا توجد بيانات حديثة", in a neutral grey, never in green.
3. **Synthetic data must be labelled.** When a response has `"synthetic": true`, show a visible badge such as "Données de démonstration". Real Copernicus data has `false`.
4. **No "AI" wording.** The team's rule: describe the analysis as comparing water colour with the seasonal history.
5. **Alert channels are Email and WhatsApp.**
6. **Status colours:** use the brand guide (`brand/AlgaSat brand guide.md` in the project). Severity order: `NORMAL` (0) < `VIGILANCE` (1) < `PRELEVEMENT_PRIORITAIRE` (2). `NO_DATA` has no severity.

---

## 3. Authentication

Token authentication. Register or log in once, store the token, and send it on every request:

```
Authorization: Token 7e09a30b1a31c7f9c26c55dd3e92042d5fe37753
```

| Action | Request | Response |
|---|---|---|
| Register | `POST /auth/register` `{email, password, name, organisation, language: "fr"\|"ar"}` | `201 {token, account}` |
| Log in | `POST /auth/login` `{email, password}` | `200 {token, account}` · `401 invalid_credentials` |
| Log out | `POST /auth/logout` | `204` (the token is deleted) |
| Current account | `GET /account` | `account` |

Login and register are rate-limited (20 per minute per IP), so expect `429 too_many_requests`.

A minimal fetch wrapper:

```ts
const API = import.meta.env.VITE_API_URL ?? "http://localhost:8000/api";

export class ApiError extends Error {
  constructor(public status: number, public code: string, public detail: string,
              public fields?: Record<string, string[]>) { super(detail); }
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem("algasat_token");
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Token ${token}` } : {}),
               ...init.headers },
  });
  if (res.status === 204) return undefined as T;
  const body = await res.json();
  if (!res.ok) throw new ApiError(res.status, body.error, body.detail, body.fields);
  return body as T;
}
```

---

## 4. Errors

Every error has the same shape:

```json
{"error": "validation_error", "detail": "Some fields are invalid.", "fields": {"geometry": ["The zone is mostly on land; draw it on the sea."]}}
```

| HTTP | `error` | What to do |
|---|---|---|
| 400 | `validation_error` | Show `fields[<name>]` under each input (`non_field_errors` = general message) |
| 400 | `invalid_parameter` | Bug in a query parameter (date format, layer name, range > 366 days) |
| 401 | `authentication_required`, `invalid_credentials` | Go to the login page |
| 402 | `subscription_required` | Go to the pricing page (no active plan) |
| 403 | `history_limit` | Requested dates older than the plan allows; `detail` gives the oldest date |
| 403 | `export_not_in_plan` | CSV export is Institution only: show an upgrade hint |
| 404 | `not_found` | Unknown item, or an item that belongs to another account |
| 409 | `duplicate_email`, `plan_conflict`, `recipient_limit`, `duplicate_recipient` | Show `detail` |
| 429 | `too_many_requests` | Retry later |
| 503 | `payment_unavailable` | — |

---

## 5. Plans and account

- `GET /plans` (public): the three plans with their limits (`zones`, `max_zone_area_km2`, `extra_recipients`, `history_days`, `export`, `channels`). Use it for the pricing page.
- `POST /account/subscription` `{plan: "essentiel"|"pro"|"institution"}`: **simulated payment** for the prototype. Returns `201 {invoice, amount_mad, account}`, or `409 plan_conflict` if the user's zones or recipients exceed the new plan.
- `DELETE /account/subscription`: cancels the plan (`cancelled: true`).
- `PATCH /account` `{organisation?, language?, channels?, whatsapp_number?}`
  - `channels` is a list of `"email"` and/or `"whatsapp"`. The Essentiel plan allows exactly one.
  - `whatsapp_number` is required with WhatsApp, in E.164 format (`+212600112233`).
- `GET|POST /account/recipients` `{email}`, `DELETE /account/recipients/{id}`: extra email recipients (Pro 3, Institution 10).
- `POST /account/test-alert`: sends a test message on each channel. Returns `{results: {email: "sent"|"failed"|"unavailable", ...}}`.
- `GET /account/notifications`: the last 100 status changes and how they were sent.

The `account.plan` object is `null` when there is no active plan. All monitoring endpoints then answer `402`.

---

## 6. Regions and zones

### Supported regions

`GET /regions` (public) returns the regional tiles where data is downloaded. Today that is Souss-Massa only; Dakhla will be switched on later. Draw them on the map so users know where they can create zones:

```json
{"regions": [{"id": "bc22ecbb-…", "slug": "souss-massa", "name": "Souss-Massa", "bbox": [-10.6, 29.2, -9.2, 31.3], "geometry": {…MultiPolygon…}}]}
```

### Zone object

```json
{
  "id": 3, "name": "Lot Sara", "kind": "farm",
  "geometry": {"type": "Polygon", "coordinates": [[[-9.79, 30.41], [-9.75, 30.41], [-9.76, 30.44], [-9.79, 30.44], [-9.79, 30.41]]]},
  "area_km2": 11.183, "buffer_m": 3000, "effective_buffer_m": 3000,
  "region": {"id": "bc22ecbb-…", "slug": "souss-massa", "name": "Souss-Massa"},
  "revision": 1, "latitude": 30.42, "longitude": -9.77
}
```

- `kind` is one of `farm`, `desalination_intake`, `coastal_site`, `project_site`. It changes the advice text in alerts.
- **GeoJSON coordinates are `[longitude, latitude]`.** Leaflet uses `[lat, lng]`, so convert carefully (`layer.toGeoJSON()` does it for you).
- `buffer_m` is the proximity distance for nearby candidate blooms (500 to 50,000 m). `null` means the default of 5,000 m; `effective_buffer_m` is the value actually used.
- `revision` increases when the shape or the buffer changes. Statuses are then recomputed by the worker (within about 10 minutes), and the zone shows `NO_DATA` until that happens.

### Endpoints

| Action | Request |
|---|---|
| List | `GET /zones` → `{zones: [...], limit}` |
| Create | `POST /zones` `{name, kind, geometry, buffer_m?}` → `201` zone with `statuses` |
| Read | `GET /zones/{id}` → zone with `statuses` (latest per layer) |
| Update | `PATCH /zones/{id}` (any of name, kind, geometry, buffer_m) |
| Delete | `DELETE /zones/{id}` → `204` |

**Validation errors on `geometry`** (show them next to the drawing tool):

- not a GeoJSON Polygon, invalid shape (for example a self-crossing "bow tie"), or more than 500 points;
- outside every supported region;
- mostly on land;
- smaller than 4 km² (too few 1 km satellite pixels), or larger than the plan allows (`max_zone_area_km2`);
- zone count over the plan limit (`non_field_errors`).

Creating or editing a zone never downloads anything. The zone is cut out of the regional data that is already there.

Drawing with Leaflet (for example with the Leaflet-Geoman plugin):

```ts
map.on("pm:create", async ({ layer }) => {
  const geometry = (layer as L.Polygon).toGeoJSON().geometry;   // [lng, lat] order, ready to send
  try {
    const zone = await api<Zone>("/zones", { method: "POST",
      body: JSON.stringify({ name: form.name, kind: form.kind, geometry }) });
  } catch (e) {
    if (e instanceof ApiError && e.fields?.geometry) showError(e.fields.geometry[0]);
  }
});
```

---

## 7. Statuses: the core of the product

Each zone gets **one status per day and per layer**:

| Layer | Key | Units | What it is |
|---|---|---|---|
| Chlorophyll-a | `chl` | mg m⁻³ | Main indicator (algae) |
| Sea surface temperature | `sst` | °C | Temperature anomaly plus marine heatwaves |
| Suspended matter (turbidity) | `spm` | g m⁻³ | Turbidity, mainly for desalination intakes |

| Status | FR | AR | Meaning |
|---|---|---|---|
| `NORMAL` | Normal | عادي | Values within the usual seasonal range |
| `VIGILANCE` | Vigilance | يقظة | Unusual variation: watch the zone |
| `PRELEVEMENT_PRIORITAIRE` | Prélèvement prioritaire | أخذ عينات ذو أولوية | Marked anomaly: prioritise laboratory sampling |
| `NO_DATA` | Pas de donnée récente | لا توجد بيانات حديثة | Clouds, missing data, too little history, or not processed yet |

`GET /meta` returns these labels, the layers and the zone kinds, so the frontend does not need to hard-code them.

### Dashboard

`GET /dashboard` returns every zone with its latest status for each layer. Zones are sorted by chlorophyll severity (Prélèvement first):

```json
{"zones": [{"id": 1, "name": "Parc conchylicole Agadir (démo)", "kind": "farm", "geometry": {…},
            "statuses": {"chl": {"date": "2026-12-17", "status": "PRELEVEMENT_PRIORITAIRE", "label": "Chlorophyll-a", …},
                         "sst": {"status": "PRELEVEMENT_PRIORITAIRE", "marine_heatwave": true, …},
                         "spm": {"status": "VIGILANCE", …}}}],
 "disclaimer": "…"}
```

### Status of one zone

`GET /zones/{id}/status?layer=chl` returns the latest status. Add `&date=YYYY-MM-DD` for a given day.

```json
{
  "zone_id": 1, "zone_revision": 1, "date": "2026-12-17", "layer": "chl",
  "status": "PRELEVEMENT_PRIORITAIRE", "raw_status": "PRELEVEMENT_PRIORITAIRE",
  "reasons": ["share_above_q95", "candidate_cluster"],
  "coverage": 1.0, "valid_pixels": 30, "water_pixels": 30, "baseline_fraction": 1.0,
  "share_above_q90": 1.0, "share_above_q95": 1.0,
  "median_value": 3.616, "units": "mg m-3",
  "median_anomaly": 3.74, "anomaly_kind": "ratio",
  "seasonal": {"q50": 0.96, "q90": 1.25, "q95": 1.35},
  "cluster_pixels": 281, "near_candidate_bloom": true,
  "marine_heatwave": null, "heatwave_threshold": null,
  "baseline_version": "21cb0e89-…", "detector_version": "anomaly-q95-v2", "synthetic": true,
  "disclaimer": "Satellite indicator for monitoring. It does not measure toxins; only laboratory analysis is authoritative."
}
```

How to show the fields:

- `status` is what the user sees. `raw_status` is that day alone. They differ because the backend **keeps the highest status of the last 3 valid days**, so one normal-looking day does not reset a zone. You can say "Statut maintenu (3 derniers jours valides)" when they differ.
- `coverage` is the share of the zone's water seen by the satellite that day (0 to 1). Below 0.30 the status is `NO_DATA`. Show it as "Couverture : 80 %".
- `median_anomaly`:
  - when `anomaly_kind` is `"ratio"` (chl, spm), it is the value divided by the seasonal median: `3.74` means "3.7 × la normale saisonnière";
  - when it is `"delta"` (sst), it is °C above the seasonal median: `+1.6 °C`.
- `seasonal.q50` is the usual value for this month, and `q90`/`q95` are the high thresholds. Useful as a band on charts.
- `marine_heatwave` is `true` during a marine heatwave (SST only). Show a "Vague de chaleur marine" badge.
- `reasons` explains the status. Possible codes:

| Code | FR wording suggestion |
|---|---|
| `share_above_q95` | Une part importante de la zone dépasse le seuil saisonnier haut |
| `candidate_cluster` | Anomalie regroupée sur plusieurs pixels voisins |
| `share_above_q90` | Valeurs au-dessus de l'habituel sur une partie de la zone |
| `anomaly_rising` | Hausse sur trois jours consécutifs |
| `candidate_bloom_nearby` | Une anomalie de chlorophylle est proche de la zone |
| `low_coverage` | Trop peu d'eau visible (nuages) |
| `baseline_insufficient` | Historique insuffisant pour comparer |
| `no_water_pixels` | Zone trop petite ou trop proche de la côte pour le satellite |
| `outside_supported_region` | Hors des régions suivies |
| `no_processed_observation` | Pas encore d'observation traitée |

### History (charts)

`GET /zones/{id}/history?layer=chl&from=2026-11-18&to=2026-12-17` returns **one entry per calendar day**, with `NO_DATA` for days without an observation, so you can chart them directly. Each day has the same fields as the status. For a chart, use:

- `median_value` as the line;
- `seasonal.q50` as the usual value;
- `seasonal.q95` as the high threshold;
- `status` as the point colour.

`from` and `to` default to the last 30 days. History is limited by plan: Essentiel 7 days, Pro 60 days, Institution 365 days. An older `from` returns `403 history_limit`.

### Zone alerts (proximity and status changes)

`GET /zones/{id}/alerts?from=…&to=…` returns:

- `proximity`: candidate-bloom polygons that touched the zone buffer, each with `distance_m` and the polygon itself (`event`, a GeoJSON Feature).
- `status_changes`: `[{date, layer, previous_status, status, notified_at}]`, for a timeline ("Le 13/12 : Normal → Prélèvement prioritaire").

### CSV export (Institution plan)

`GET /zones/{id}/export.csv?from=…&to=…` returns one row per day and layer. Other plans get `403 export_not_in_plan`.

---

## 8. Map layers

Each regional tile has daily images for each layer.

1. `GET /monitoring/areas/{region_id}/dates?layer=chl&from=…&to=…` lists the days that have data, with coverage. Use it to fill the date picker.
2. `GET /monitoring/areas/{region_id}/layers?date=2026-12-17&layer=chl` lists the images for that day:

```json
{
  "layer": "chl", "source_date": "2026-12-17", "coverage_status": "observed", "coverage_fraction": 0.81, "synthetic": true,
  "layers": [
    {"kind": "value_png", "format": "PNG", "url": "http://localhost:8000/api/rasters/bc19…",
     "leaflet_bounds": [[29.2, -10.6], [31.3, -9.2]], "units": "mg m-3",
     "legend": {"colormap": "viridis", "min": 0.05, "max": 20.0, "scale": "log10", "units": "mg m-3"}},
    {"kind": "anomaly_png", "format": "PNG", "url": "…", "leaflet_bounds": [[29.2, -10.6], [31.3, -9.2]],
     "legend": {"classes": {"0": {"label": "no_candidate", "colour": "#2e9e6b"},
                            "1": {"label": "candidate", "colour": "#d7301f"},
                            "255": {"label": "no_data", "colour": "transparent"}}}},
    {"kind": "value_cog", "format": "COG", …}, {"kind": "anomaly_cog", …}, {"kind": "anomaly_ratio_cog", …}
  ]
}
```

- Use the **PNG** layers on the map: `value_png` (the values) and `anomaly_png` (red = anomaly, green = normal). Clouds and land are transparent.
- The **COG** layers are GeoTIFFs for GIS users and downloads.
- `coverage_status: "unknown"` with an empty `layers` list means there is no observation that day. Show "Pas de donnée", never "aucune anomalie".

**Image URLs need the token**, and an `<img>` or `L.imageOverlay(url)` cannot send headers. Download the image with `fetch` first:

```ts
async function addOverlay(map: L.Map, layer: RasterLayer) {
  const res = await fetch(layer.url, { headers: { Authorization: `Token ${localStorage.getItem("algasat_token")}` } });
  const objectUrl = URL.createObjectURL(await res.blob());
  return L.imageOverlay(objectUrl, layer.leaflet_bounds, { opacity: 0.8 }).addTo(map);
}
// Call URL.revokeObjectURL(objectUrl) when the overlay is removed.
```

The images use a latitude/longitude grid. On a Web Mercator Leaflet map the stretch is negligible at this scale.

3. `GET /monitoring/areas/{region_id}/blooms?from=…&to=…` returns the **candidate-bloom polygons** (chlorophyll) as a GeoJSON FeatureCollection, ready for `L.geoJSON(data)`. Each feature has `date`, `area_km2`, `pixel_count`, `max_chl_mg_m3` and `mean_anomaly_ratio`. Call them "zones d'anomalie de chlorophylle", never "efflorescences toxiques".

---

## 9. Site reports (PDF + CSV)

A report covers the history of a zone, or of any polygon drawn on the map, over a period.

1. `POST /site-reports` with `{zone_id}` **or** `{geometry, name}`, plus `{period_start, period_end, layers?: ["chl", "sst", "spm"]}`. The answer is `202` with `status: "PENDING"` and an `id`.
2. Poll `GET /site-reports/{id}` every few seconds until `status` is `SUCCEEDED` or `FAILED` (then read `error`). It is computed by the worker, not during the request. It can take from a few seconds to minutes for long periods.
3. When it succeeds, `pdf_url` and `csv_url` are set. Download them with `fetch` and the token, as for images, then save them (`URL.createObjectURL` plus a temporary `<a download>`).
4. `summary` holds the figures you can show without opening the PDF: `summary.chl.valid_days`, `share_above_q95`, `seasonal[]` (monthly median and quartiles, good for a chart), and for SST `heatwave_days` and `longest_heatwave_days`.

`GET /site-reports` lists the account's reports, most recent first.

---

## 10. Suggested screens and their calls

| Screen | Calls |
|---|---|
| Landing / pricing | `GET /plans`, `GET /regions`, `GET /meta` |
| Sign up / log in | `POST /auth/register`, `POST /auth/login` |
| Choose plan | `POST /account/subscription` |
| Dashboard (map + list) | `GET /dashboard`, `GET /regions`, optional overlays (`/monitoring/areas/{id}/layers`) |
| Draw / edit zone | `POST /zones`, `PATCH /zones/{id}`, `DELETE /zones/{id}` |
| Zone page | `GET /zones/{id}`, `GET /zones/{id}/history?layer=…`, `GET /zones/{id}/alerts` |
| Map explorer | `/monitoring/areas/{id}/dates`, `/layers`, `/blooms` |
| Alert settings | `GET/PATCH /account`, `/account/recipients`, `POST /account/test-alert`, `GET /account/notifications` |
| Reports | `POST /site-reports`, `GET /site-reports`, `GET /site-reports/{id}` |

---

## 11. TypeScript types

```ts
export type LayerKey = "chl" | "sst" | "spm";
export type Status = "NORMAL" | "VIGILANCE" | "PRELEVEMENT_PRIORITAIRE" | "NO_DATA";
export type ZoneKind = "farm" | "desalination_intake" | "coastal_site" | "project_site";

export interface Plan { key: string; name: string; price_mad: number; zones: number; max_zone_size_km: number;
  max_zone_area_km2: number; extra_recipients: number; history_days: number; export: boolean; channels: number; }

export interface Account { email: string; name: string; organisation: string; language: "fr" | "ar";
  channels: ("email" | "whatsapp")[]; whatsapp_number: string; plan: Plan | null;
  plan_expires_on: string | null; cancelled: boolean; }

export interface StatusInfo {
  date?: string; layer?: LayerKey; status: Status; raw_status: Status; reasons: string[];
  coverage: number | null; valid_pixels?: number; water_pixels?: number; baseline_fraction?: number;
  share_above_q90?: number | null; share_above_q95?: number | null;
  median_value?: number | null; units?: string; median_anomaly?: number | null; anomaly_kind?: "ratio" | "delta";
  seasonal?: { q50: number | null; q90: number | null; q95: number | null };
  cluster_pixels?: number; near_candidate_bloom?: boolean;
  marine_heatwave?: boolean | null; heatwave_threshold?: number | null;
  baseline_version?: string; detector_version?: string; synthetic: boolean;
}

export interface Zone { id: number; name: string; kind: ZoneKind; geometry: GeoJSON.Polygon; area_km2: number;
  buffer_m: number | null; effective_buffer_m: number; revision: number; latitude: number; longitude: number;
  region: { id: string; slug: string; name: string } | null;
  statuses?: Record<LayerKey, StatusInfo & { label: string }>; }

export interface RasterLayer { id: string; kind: "value_png" | "anomaly_png" | "value_cog" | "anomaly_cog"
  | "anomaly_ratio_cog" | "anomaly_delta_cog"; format: "PNG" | "COG"; url: string;
  bounds: [number, number, number, number]; leaflet_bounds: [[number, number], [number, number]];
  units: string; nodata: string; width: number; height: number; legend: Record<string, unknown>; }

export interface SiteReport { id: string; name: string; zone_id: number | null; status: "PENDING" | "RUNNING"
  | "SUCCEEDED" | "FAILED"; error: string | null; period_start: string; period_end: string; layers: LayerKey[];
  pdf_url: string | null; csv_url: string | null; summary: Record<string, unknown> | null; created_at: string; }
```

---

## 12. Good to know

- **Data timing:** Copernicus publishes daily data with a delay of about a day. The ingestion worker downloads at 06:30 UTC with a 7-day lookback, and the processing worker runs every 10 minutes. "Today" usually has no data yet; show the latest `date` and its age ("il y a 2 jours").
- **Dates** are UTC calendar dates (`YYYY-MM-DD`). Timestamps are ISO 8601 UTC.
- **Languages:** the account `language` (`fr` or `ar`) chooses the language of alerts. UI texts are the frontend's. Use `/api/meta` for status labels in both languages. The PDF report is in French for now.
- **The existing Django pages** (`/dashboard/`, `/zones/…`) still work and now show real statuses. You can keep them or replace them with your frontend.
- **Questions or a field you need:** ask Youssef (backend). The Swagger page is always up to date with the code.
