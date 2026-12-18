# AlgaSat frontend

The app uses Django templates, local assets and native form submissions. Leaflet handles zone placement and Chart.js renders stored observations.

Run from the repository root.

```text
cd backend
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 127.0.0.1:8767
```

The local preview starts with no zones or observations. Sign up, choose a plan in test mode and place your first zone. Staff can use Django admin after running `python manage.py createsuperuser`.

The preview uses the existing indicative plan prices. Set `ALGASAT_DB` to select another SQLite file. The pilot bounds and geometry limits are in [region.json](../data/region.json).

The Copernicus service must supply observations and seasonal references before zones show measurements. SMTP test alerts use the `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` and `DEFAULT_FROM_EMAIL` settings. Telegram requires a token, bot username and a linked chat. Live billing requires a payment provider.

Visual tokens and component styles follow `../docs/DESIGN.md`. Manrope, DM Sans, and Noto Sans Arabic are hosted locally with their licenses in `assets/fonts/`. Arabic retains its script-specific font and right-to-left layout.
