# AlgaSat – Software Plan

**What the software does:** every day it reads satellite ocean-colour data for the coastal zones that each user defines, computes an algae-risk status per zone, shows it in a web app, and sends alerts by e-mail and Telegram in French and Arabic.

This document covers the software only (web app, data pipeline, alerts, billing). The problem, the solution, the business model, the pitch and the event material are in `AlgaSat_Project_Notes.md`.

**The website is the production product, not a demo or a pitch.** It contains the solution only: the status of each zone, the alerts, the account and the subscription. It has no page that explains or showcases the problem, no demo or replay content, and no pitch material.

**It is a SaaS app.** Nothing is readable without an account and an active plan. The public pages are the **landing page**, login, sign-up and pricing. The landing page tells visitors what AlgaSat is and what it does. There is no public map, no example data, no teaser and no blurred preview of locked content. Examples belong in the pitch, not in the app.

---

## 1. Scope

**In scope:**
1. **Custom zones:** each user adds their own zones by dropping a pin on the map or entering GPS coordinates.
2. A daily job that pulls the latest satellite data from Copernicus Marine, with no manual input.
3. A score per zone: how abnormal today's chlorophyll is compared with the same time of year in past years.
4. A status per zone: **Normal / Vigilance / Prélèvement prioritaire** (or "Pas de données récentes").
5. A web app: map, zone card, 60-day curve against the normal range.
6. A short bulletin in French and Arabic per zone.
7. Alerts by **Telegram and e-mail**, through one replaceable channel module.
8. Accounts, three subscription plans, checkout through a payment provider (a simulated provider for now), extra e-mail recipients, and an admin page (Django admin).
9. A `backtest` command (not a web page): compares the score with known closure dates to tune the thresholds.

**Out of scope:**
- No "toxic / safe" wording anywhere. The software only recommends where to sample first; the laboratory stays the authority.
- Real payment is not part of the current build. Checkout runs on a **simulated provider** behind the same interface a real provider (for example Stripe or a Moroccan payment gateway) would use. `PAYMENT_MODE=simulated|live` selects it. The app never stores card numbers in either mode.
- No problem showcase, no demo or replay content, no back-test page, no public status map, no sample data, no locked or blurred previews. The landing page describes the product only.
- No manual entry of satellite data. Zones are created by users from a point on the map; all satellite data comes from the API.
- No free-drawn polygons: a zone is a box around a point.
- No e-mail verification, password reset, PDF invoices, or full multi-user organisations (roles, invitations, separate logins).
- WhatsApp and SMS channels (the channel module is built so they can be added later).

---

## 2. Technologies

| Layer | Technology | Why |
|---|---|---|
| Language | Python 3.11+ | One language for data and web |
| Web framework | **Django** | Accounts, admin, ORM, forms, migrations, e-mail built in |
| Database | SQLite in development, **PostgreSQL in production** | Zero setup locally; handles many users' zones in production; a settings change in Django |
| Data pull | `copernicusmarine`, `xarray`, `netcdf4`, `numpy`, `pandas` | Official client, free |
| Pages | Django templates + **HTMX**, Tailwind via CDN | No Node, no build step |
| Map and charts | Leaflet (map) and Chart.js (curves), both from a CDN | Simple |
| Daily job | Django management command + `cron` (or APScheduler) | `python manage.py run_daily` |
| Alerts | Channel module: Telegram Bot API + e-mail (Django `send_mail`; Gmail app password or Brevo/Resend free tier) | Free, no approval |
| Later | WhatsApp Business API, SMS gateway | Paid and needs approval; added as new channel files |
| Bulletin | Text template; optional Gemini free tier on top | App works if the LLM is down |
| Billing | Own `billing` app with a payment-provider interface; simulated provider for now | Real provider can be plugged in later |
| Tests | `pytest` + `pytest-django` | Score, bulletin, billing, notify |

All components are free. Check Gemini's current free-tier terms before using it; the template stays the default.

---

## 3. Architecture

```
Copernicus Marine  ──►  monitor/services/ingest.py ──► Database ◄── Django ORM
 (NRT + history)         score.py, bulletin.py          │
                         (run by `manage.py run_daily`)  ├──► Django pages (map, zone, pricing, account)
                                                         ├──► Django admin (users, plans, payments, zones)
                                                         └──► alerts/notify.py ──► channels: Telegram, e-mail
```

One Django project, one web process (`gunicorn`), plus two commands: `run_daily` (cron) and `run_bot` (Telegram bot, long-running).

---

## 4. Data sources

| Need | Source | Notes |
|---|---|---|
| Latest chlorophyll-a (CHL), plankton groups | Copernicus Marine `OCEANCOLOUR_GLO_BGC_L3_NRT_009_101` | Multi-sensor 4 km daily; 300 m OLCI (Sentinel-3) CHL only |
| History for the baseline | `OCEANCOLOUR_GLO_BGC_L3_MY_009_103` | Same variables, 1997 onward |
| Optional finer view | `OCEANCOLOUR_ATL_BGC_L3_NRT_009_111` (1 km, North Atlantic) | Optional |

**Verify before coding, do not rely on memory:**
```bash
copernicusmarine describe --contains OCEANCOLOUR_GLO_BGC_L3
```
Check the exact dataset IDs, variable names (`CHL`, `DINO`, `DIATO`), time coverage, and that the dates in `events.json` exist in NRT or MY.

**Credit text (footer of every page):**
- "Contains modified Copernicus Sentinel data"
- The Copernicus Marine acknowledgement as required by the product page.
- The map tile provider's attribution (OpenStreetMap or the provider used).

Only sources with licences that allow commercial use are used; Global Fishing Watch API and Open-Meteo free tier are excluded.

**Supported area and regional store (how custom zones stay cheap):**
- The app covers a defined **supported area**, a bounding box in `data/region.json` (starting with the Moroccan coasts). A pin outside it is refused with "Zone pas encore couverte".
- Each day, `run_daily` downloads **one regional grid** for the supported area and computes every user's zones from it. It never downloads per zone.
- The history for the same area is downloaded once into a regional store in `data/cache/`. A new zone's baseline is computed from this local store, so it is ready in seconds to minutes with no extra download.
- Extending the area means editing `region.json` and rebuilding the store.

---

## 5. Project structure

```
algasat/
├─ manage.py
├─ README.md
├─ .env.example              # COPERNICUS_USER, COPERNICUS_PASS, TELEGRAM_TOKEN, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD, GEMINI_KEY, SECRET_KEY
├─ config/                   # settings.py, urls.py
├─ data/
│  ├─ region.json            # supported area (bounding box), default and minimum zone box size
│  ├─ thresholds.json        # score thresholds (see section 7)
│  ├─ events.json            # known closures (site coordinates, date, source link), used only by the `backtest` command
│  └─ cache/                 # regional store: latest + history grids; the app runs from it without network
├─ monitor/                  # APP 1: satellite data + score
│  ├─ models.py              # Zone, Observation, Baseline, Score, Bulletin
│  ├─ services/
│  │   ├─ ingest.py          # download the regional grid, compute each zone's median
│  │   ├─ baseline.py        # seasonal baseline of a zone, from the regional history store
│  │   ├─ zones.py           # create a zone from a point: box, sea and pixel check, baseline
│  │   ├─ score.py           # z-score + status
│  │   └─ bulletin.py        # template + optional LLM
│  ├─ management/commands/
│  │   ├─ build_region_store.py   # downloads the regional history store (once, and when the area changes)
│  │   ├─ build_baseline.py       # rebuilds all baselines
│  │   ├─ backtest.py        # score vs events.json → report for threshold tuning
│  │   ├─ seed_dev.py        # test users and subscriptions, development only
│  │   └─ run_daily.py       # ingest → score → bulletin → notify (--date to process a past day)
│  ├─ views.py, urls.py      # dashboard, zone pages, zone creation, JSON for charts
│  └─ templates/monitor/
├─ accounts/                 # APP 2: users
│  ├─ models.py              # custom User, ExtraRecipient
│  └─ views.py, forms.py, templates/  # sign up, login, my account
├─ billing/                  # APP 3: plans, subscriptions, payments
│  ├─ models.py              # Plan, Subscription, Payment
│  ├─ providers/             # base.py, simulated.py  (a real provider is one more file)
│  ├─ services.py            # charge(), cancel(), has_active_plan()
│  └─ views.py, templates/   # pricing, checkout, success
├─ alerts/                   # APP 4: notifications
│  ├─ channels/              # base.py, telegram.py, email.py  (whatsapp.py, sms.py later)
│  ├─ notify.py              # decides who gets an alert, calls the channels
│  ├─ models.py              # AlertLog
│  └─ management/commands/run_bot.py   # Telegram bot
├─ templates/base.html       # layout, FR/AR switch, footer credits
├─ static/
└─ tests/                    # score, bulletin, billing, notify
```

**Django admin** (register the models): Zone, Observation, Score, Plan, Subscription, Payment, User, AlertLog, with an admin action "send test alert".

---

## 6. Data models

```
monitor:   Zone(owner, name, lat, lon, box_size_km, polygon_geojson, baseline_status, quality_note)   # owner = the user who created it; baseline_status: pending | ready | insufficient_history
           Observation(zone, date, chl_median, dino_share, valid_pixels, total_pixels, source)
           Baseline(zone, day_of_year, chl_median, chl_mad, n_years)
           Score(zone, date, z_score, status, data_age_days, quality)
           Bulletin(zone, date, lang, text)
accounts:  User(email, name, org_name, lang, channels, telegram_chat_id, telegram_link_code)   # channels e.g. ["email","telegram"]
           ExtraRecipient(user, email, created_at)       # extra e-mail addresses that get the same alert (no login)
billing:   Plan(name, price_mad, zones_limit, max_box_size_km, extra_recipients_limit, features)
           Subscription(user, plan, status, started_at, renews_at)       # active | cancelled | expired
           Payment(user, subscription, amount_mad, status, invoice_no, provider, created_at)   # provider: simulated | live provider name
alerts:    AlertLog(user, zone, date, channel, status, error)
```

**Plans (seeded by a data migration; prices are placeholder values):**

| Plan | Zones | Max zone size | Alert channels | History | Extra e-mail recipients | Other |
|---|---|---|---|---|---|---|
| Essentiel | 1 | 15 × 15 km | Telegram or e-mail | – | 0 | FR/AR bulletin |
| Pro | up to 5 | 30 × 30 km | Telegram and e-mail | 60 days | up to 3 | – |
| Institution | up to 25 | 50 × 50 km | Telegram and e-mail | 60 days | up to 10 | CSV export |

All numbers in this table are placeholders. The minimum zone size is the same for every plan (8 × 8 km, two satellite pixels across at 4 km) and is a setting in `region.json`.

**Access rule:** only the landing page, login, sign-up and pricing are public. A logged-in user without an active plan is redirected to pricing and sees nothing else. With an active plan, a user sees only the zones they created, up to the plan limit.

**Zones**

A zone belongs to the user who creates it. There is no fixed list.

Creating a zone (`/zones/new/`, also the first step of the first-time setup):
1. The user drops a pin on the map or types GPS coordinates, and names the zone.
2. A point outside the supported area is refused ("Zone pas encore couverte").
3. The user sets the **size** of the box (a square, in km) with a slider. The default is 10 × 10 km. The slider runs from the minimum size (8 × 8 km) to the **maximum of the user's plan** (see the plans table); the form and the server both refuse a larger size. The app draws the box on the map as the slider moves and builds it around the point.
4. It checks that the box is mostly sea and has enough clear satellite pixels in the history. If not, it proposes the nearest valid position offshore, and the user accepts or cancels.
5. It saves the zone with `baseline_status = pending` and computes the baseline from the regional store in the background. The zone shows "En préparation" until it is ready, then gets a status like any other zone.
6. If the position has too few years of valid history (a setting, for example 5), the zone is not scored and shows "Pas assez d'historique pour cette position".

A user can rename, move (steps 2–5 run again) or delete a zone. Zones count toward the plan limit and are visible only to their owner. Because the box is placed by the user and not checked by hand, the zone page shows the data quality next to the status.

Why a box around a point and not free-drawn polygons: with 4 km pixels, small or oddly shaped polygons give few valid pixels and noisy scores.

Why the size is limited: below the minimum, a box holds too few pixels and the score is noisy. Above the maximum, the box covers too much water and land, dilutes the signal, and costs more to compute. Larger limits are a reason to upgrade the plan. Resizing a zone runs steps 4–5 again, so a zone can be resized or moved a limited number of times per day (a setting).

---

## 7. Score logic

For each zone and day:

1. Take the valid pixels inside the zone polygon. Compute the **median CHL**.
2. Quality = `valid_pixels / total_pixels`. If below about 30%, the day counts as "no data" (cloud).
3. Baseline: from the history product, for the same day of the year ±15 days, over all past years: **median** and **MAD**.
4. Robust score:

```
z = (CHL_today − baseline_median) / (1.4826 × MAD)
```

5. Smoothing: use the **max of the last 3 valid days**, so one noisy day does not trigger an alert.
6. Status (starting values in `data/thresholds.json`, adjustable after the back-test):

| Status | Rule |
|---|---|
| Normal | z < 2 |
| Vigilance | 2 ≤ z < 3.5, or z rising 3 days in a row |
| Prélèvement prioritaire | z ≥ 3.5, or Vigilance and DINO share above its own baseline |

7. Every reading carries its **data age** and **quality**. A stale or cloudy reading must never look fresh.

**Fallbacks:**
- DINO variable missing or empty → CHL-only score.
- No clear pixels for more than 5 days → status "Pas de données récentes" (grey), never "Normal".
- Coastal pixels too noisy at 4 km → move the zone box offshore, or use the 300 m product.

---

## 8. Bulletin (FR + AR)

**Step 1 – Template (always works):**
- FR: `{Zone} – {date} : {status}. Chlorophylle {x}× la normale saisonnière. Dernière image claire : il y a {n} jour(s). Conseil : {action}.`
- AR: same sentence in an Arabic template, checked by a native speaker.

Actions per status:
- Normal → "Pas d'anomalie détectée par satellite."
- Vigilance → "Surveillez la zone, préparez un prélèvement."
- Prélèvement prioritaire → "Demandez un prélèvement en priorité. Ne présumez pas que les moules sont sûres ou toxiques : seul le laboratoire décide."

**Step 2 – optional LLM (Gemini):** pass the numbers and the template, ask for a short plain-language FR and AR version. On any error or timeout, fall back to the template.

---

## 9. Pages and URLs

| URL | Page | Access |
|---|---|---|
| `/` | **Landing page** for visitors (see section 10). Logged-in users are redirected to `/dashboard/` (active plan) or `/pricing/` (no plan) | Public |
| `/dashboard/` | **Dashboard:** map of the supported area with one coloured marker per zone of the user, and the list of the user's zones with status and data age | Active plan |
| `/zones/<id>/` | **Zone card:** status badge, advice, bulletin, 60-day chart with normal band, data age. Only for the owner's zones | Active plan |
| `/zones/<id>/series.json` | Chart data for Chart.js. Only for the owner's zones | Active plan |
| `/pricing/` | The 3 plans | Public |
| `/signup/`, `/login/`, `/logout/` | Django auth views | Public |
| `/checkout/<plan>/` | **Checkout:** order summary, payment form, "Payer" → loading → success page with invoice number | User |
| `/setup/` | First-time setup: add your first zone, choose channels and extra recipients, test alert | User |
| `/zones/new/` | Add a zone by dropping a pin on the map or entering GPS coordinates (section 6, "Zones"). Rename, move and delete from the zone card | Active plan |
| `/account/` | Plan and renewal date, your zones (plan limit), channels, "Connecter Telegram" code, extra e-mail recipients (plan limit), cancel plan | User |
| `/zones/<id>/export.csv` | CSV export | Institution plan |
| `/admin/` | Django admin | Staff |
| `/health/` | Time of the last successful `run_daily` (for monitoring) | Staff |

HTMX handles small updates (add/delete zone, language switch, "Payer" button) without custom JavaScript. Arabic pages use `dir="rtl"`.

**Access control:** a decorator `@plan_required` calls `billing.services.has_active_plan(user)`.

**Checkout rules:**
- `billing.services.charge()` calls the provider chosen by `PAYMENT_MODE`. The app **never stores any card number**.
- `simulated` provider (current): accepts the test card and returns "paid". The checkout page shows a banner "Paiement simulé – aucune carte réelle, aucun débit" **only in this mode**. In `live` mode the banner disappears and the live provider handles the card.
- A successful charge creates a `Payment` and an active `Subscription` (renews in 30 days).

**Footer on every page:** Copernicus credit, map credit, "Outil d'aide à la décision, ne remplace pas les analyses officielles."

---

## 10. UI and UX

Visual references: `AlgaSat – UI mockups` (map, zone card FR and AR, pricing, checkout). The simulated-payment banner and the "prix indicatifs de démonstration" line in those mockups are development-only and must not ship in live mode.

### Users
| User | Device | Needs |
|---|---|---|
| Farmer / site manager | Phone, often outdoors, FR or AR, not technical | One glance: "Is my zone OK today? What do I do?" |
| Shipping-centre staff | Phone + laptop | Compare several zones, get alerts |
| Institution analyst | Laptop | History, evidence, export |

### Design rules
1. **Mobile first.** Design for a 360 px phone, then widen. Tap targets at least 44 px, text at least 16 px.
2. **Status in one glance:** colour **and** icon **and** word, never colour alone.
3. **Plain words.** No "z-score" on the main screens. Say "Algues : 2,8× la normale pour la saison".
4. **Always show data age and quality** next to the status.
5. **Never say safe or toxic.** Wording is "prélèvement", "surveillance", "laboratoire décide".
6. **Two clicks to the bulletin:** map → zone → bulletin.
7. **French by default, Arabic one tap away** (right-to-left, Noto Sans Arabic, Western digits).
8. **Light pages:** no large JS bundles, no heavy images.

### Status design
| Status | Colour | Icon | Label (FR) | Label (AR) |
|---|---|---|---|---|
| Normal | Green | ✓ circle | Normal | عادي |
| Vigilance | Orange | ⚠ triangle | Vigilance | يقظة |
| Prélèvement prioritaire | Red | ! octagon | Prélèvement prioritaire | أخذ عينات ذات أولوية |
| No recent data | Grey | ? circle | Pas de données récentes | لا توجد بيانات حديثة |

Arabic labels need a native-speaker check. Colours must pass contrast AA.

### Screens

**Landing page (public home).** It explains the product and leads to sign-up. It shows no live or sample data. Sections, in order:
1. **Header:** logo, FR/AR switch, "Connexion", "Créer un compte".
2. **Hero:** one sentence on what AlgaSat does ("Une alerte satellite chaque jour pour vos zones conchylicoles"), one sentence on how you receive it (e-mail and Telegram, in French and Arabic), button "Créer un compte".
3. **How it works, 3 steps:** the satellite reads the sea every day → each of your zones gets a status → you get a short alert on your phone or inbox.
4. **The three statuses explained:** Normal, Vigilance, Prélèvement prioritaire, each with its colour, icon and what to do. This is a legend, not data.
5. **What you get:** your own zones (drop a pin on the map or enter GPS coordinates), a dashboard with map and 60-day curve, daily bulletin in FR/AR, alerts by e-mail and Telegram, extra e-mail recipients for your team.
6. **Who it is for:** farms, shipping centres, monitoring bodies.
7. **What it does not do:** it does not measure toxins and does not say a zone is toxic or safe; it tells you where to sample first, and the laboratory decides.
8. **Plans:** the three plans in short, linking to `/pricing/`.
9. **Footer:** Copernicus credit, contact, legal links.

1. **Dashboard:** Leaflet map, one status marker per zone of the user, zone list with badge and data age, top bar (logo, FR/AR switch, account), footer credits.
2. **Zone card:** zone name and status badge; one-sentence advice; data age and quality; bulletin; 60-day chart (line = algae level, band = normal range for the season, dot = today).
3. **Pricing:** three plan cards, Pro highlighted, price in MAD, zones, channels, extra recipients, one button each.
4. **Sign-up / login:** name, organisation, e-mail, password; errors in the chosen language.
5. **Checkout:** order summary, payment form, "Payer" button, success page. In simulated mode: test card pre-filled and the "Paiement simulé" banner.
6. **First-time setup (3 steps):** add your first zone (pin or GPS) → choose channels and extra recipients → "Envoyer une alerte test".
7. **My account:** plan, renewal date, zones, channels, Telegram code, extra recipients, cancel.
8. **Admin:** Django admin.

**Add / edit zone screen (`/zones/new/`):** map with a draggable pin and a search by GPS coordinates; name field; size slider from the minimum to the plan's maximum, with the box drawn live on the map; "max pour votre abonnement" shown at the end of the slider, linking to pricing; validation message (sea check, clear pixels, supported area); "Enregistrer" button.

The zone card keeps a one-line note on what the data cannot show (clouds, no toxin measure), next to the data age. No separate explanation pages.

### Alert message design (e-mail and Telegram)
```
🟠 {Nom de la zone} – Vigilance
Algues : 2,8× la normale pour la saison.
Dernière image claire : il y a 1 jour.
Conseil : surveillez la zone, préparez un prélèvement.
Le laboratoire reste l'autorité (INRH/ONSSA).
```
First line = status and zone, so it reads in a notification preview. Same lines in Arabic for AR users. E-mail adds the zone link and an unsubscribe link.

### Screen states
| State | What the user sees |
|---|---|
| Loading | Skeleton blocks, not a blank page |
| No data (clouds) | Grey badge, "Pas de données récentes", last known status and its date |
| No active plan | Redirect to the pricing page; no content preview |
| Error | Short message and a retry link, no technical text |
| No zone yet | "Ajoutez votre première zone" button leading to `/zones/new/` |

### UI components
Status badge, zone card, plan card, alert banner, all in `base.html` and shared partials.

### UX checks
- A person outside the team reads a zone's status and advice in 10 seconds.
- Every screen works in Arabic (right-to-left) and French on a phone, and on a slow connection.

---

## 11. Alert channels

**Channel module (`alerts/channels/`):** every channel has the same function, so a new channel is one new file.

```python
# channels/base.py
class Channel:
    name: str
    def send(self, user, subject: str, text: str) -> bool: ...

# channels/telegram.py  -> TelegramChannel
# channels/email.py     -> EmailChannel
# channels/whatsapp.py  -> (later) WhatsAppChannel
# channels/sms.py       -> (later) SmsChannel
```

`notify.py` reads the user's chosen channels and decides whether to alert: status changed or Vigilance/Prioritaire, zone owned by the user, plan active, not already sent today (per `AlertLog`). It then calls `send` on each channel. A failed channel is logged and does not block the others.

**Extra recipients:** when the e-mail channel is on, `notify.py` also sends the same e-mail to every `ExtraRecipient` of the user (no login, no Telegram). The owner manages them on `/account/`, limited by the plan. Each e-mail has a signed-token unsubscribe link. Each send is written to `AlertLog`.

**E-mail:**
- Subject `[AlgaSat] {Zone} : {status}`; body = the bulletin in the user's language, the data age, and the "laboratoire décide" line.
- Sender: Gmail SMTP with an app password (limited daily volume), or a free tier of Brevo/Resend. Credentials in `.env`.
- Unsubscribe line in every e-mail.

**Telegram bot (`manage.py run_bot`):**
- `/start CODE` links the chat to the account (code from "Connecter Telegram"). Zones and language come from the account. Without a code or an active plan: "Abonnez-vous sur le site".
- `/status` returns the status of the user's zones.
- Library: `python-telegram-bot` or plain HTTPS calls to the Bot API. The bot is created with BotFather.

**Admin action:** "send test alert" sends a real alert on the user's chosen channels.

---

## 12. Build order and milestones

Build in this order. Each step needs only the steps before it.

| Step | Content | Result |
|---|---|---|
| 1 | Django project, 4 apps, models, migrations, `build_region_store`, seed plans, `base.html` | Empty app runs |
| 2 | `ingest.py` (regional grid, zone median CHL per day), `baseline.py`, regional store | Real numbers per zone per day |
| 3 | `score.py`, `run_daily`, map and zone card on real data | **Milestone 1: data → score → map works** |
| 4 | Bulletin template FR/AR, 60-day chart, status states | Zone card complete |
| 5 | Sign-up/login, plans, pricing, simulated checkout, `@plan_required`, zone creation by pin or GPS (`zones.py`, `/zones/new/`) | **Milestone 2: accounts and simulated billing work** |
| 6 | `notify.py`, e-mail and Telegram channels, link code, alert-on-change, `AlertLog`, extra recipients, test-alert action | **Milestone 3: alerts reach a phone and an inbox** |
| 7 | First-time setup, account page, admin configuration | Full user flow |
| 8 | `backtest` command (tune thresholds against `events.json`), CSV export | **Milestone 4: tuned thresholds and export** |
| 9 | Optional: LLM bulletin, 300 m view, deployment | Extras |

Steps 1–3 come first because everything else depends on real data reaching the screen.

---

## 13. Acceptance criteria

- [ ] `python manage.py run_daily` fetches fresh data and updates all zones with no manual input.
- [ ] Pages show status, bulletin (FR/AR), 60-day chart, data age and credits.
- [ ] The UI works on a 360 px phone in French and Arabic (right-to-left); status uses colour, icon and word.
- [ ] A new user can sign up, pay with the simulated checkout, pick a zone, choose e-mail and/or Telegram, and receive an alert on each chosen channel.
- [ ] First-time setup ends with a test alert that arrives.
- [ ] The owner can add extra e-mail recipients within the plan limit; they receive the alert; the unsubscribe link removes them.
- [ ] The landing page explains what the app does, with no sample or live data.
- [ ] Without an account, only the landing page, login, sign-up and pricing open. Without an active plan, a logged-in user sees only pricing. After cancelling, access closes again and alerts stop.
- [ ] A user can open only their own zones.
- [ ] A user can set the size of a zone between the minimum and the maximum of their plan. A larger size is refused by the form and by the server, and the message points to the plans.
- [ ] A user can create a zone from a pin or GPS coordinates. A point outside the supported area is refused; a point on land or with too few clear pixels is moved to a valid position or refused; the zone shows "En préparation", then a status.
- [ ] Django admin shows users, active subscriptions, simulated payments and the alert log.
- [ ] No card number is ever stored. In simulated mode, the checkout banner says so; in live mode it is absent.
- [ ] A new channel needs only one new file in `alerts/channels/`; a new payment provider needs only one new file in `billing/providers/`.
- [ ] `python manage.py backtest` prints the score around each closure in `events.json`.
- [ ] The site has no demo, replay or problem-showcase content.
- [ ] The app works from the cache without network access.
- [ ] The README explains how to run it in five commands (`pip install`, `migrate`, `build_region_store`, `run_daily`, `runserver`).

---

## 14. Technical risks and fallbacks

| Risk | Impact | Fallback |
|---|---|---|
| No network | Cannot download | Pre-downloaded cache |
| Clouds, no data today | Map looks empty | Show last clear image with its age; grey status, never "Normal" |
| Coastal pixels unusable at 4 km | Noisy zones | Move boxes offshore; use the 300 m OLCI product |
| `DINO` variable missing | No algae-type signal | CHL-only score (the base design) |
| Back-test does not show a clean signal | Thresholds hard to set | Adjust thresholds per zone; report the result as it is |
| Copernicus login or API change | Ingest fails | Cached files; run `describe` first |
| LLM fails or has unclear terms | No LLM bulletin | Template is the default |
| Telegram blocked | No Telegram alert | E-mail channel still works |
| E-mail lands in spam or SMTP blocked | No e-mail alert | Test with real inboxes; Brevo/Resend free tier; Telegram as backup |
| Database locked by the daily job and the web server (SQLite in development) | Write errors | PostgreSQL in production; WAL mode and short transactions in development |

---

## 15. Testing

- **Unit tests (`pytest`):** `score.py` (known inputs → known status, no-data cases), `bulletin.py` (FR and AR templates), `billing/services.py` (payment creates subscription, cancel locks access), `notify.py` (who gets an alert, no duplicate per day, extra recipients).
- **Integration:** one end-to-end run on cached data: `run_daily` → scores → bulletins → alerts logged.
- **Manual:** sign-up to alert flow on a phone; Arabic right-to-left pages; slow connection.

---

## 16. Setup prerequisites

- Copernicus Marine account (free).
- Telegram bot token (BotFather).
- An e-mail sender (Gmail app password, or a Brevo/Resend free account).
- Gemini API key (optional).
- Output of `copernicusmarine describe` saved: exact dataset IDs and variables.
- A small sample download (a few days, a box on the supported coast) confirming that the coastal data is not empty.
- `region.json` (the supported area) and `events.json` (site coordinates, closure dates, source links) for the `backtest` command.
