import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
VERCEL = os.getenv("VERCEL") == "1"
DEBUG = not VERCEL and os.getenv("DJANGO_DEBUG", "1") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "local-preview-key" if DEBUG else "")
if VERCEL and not SECRET_KEY:
    from django.core.management.utils import get_random_secret_key

    SECRET_KEY = get_random_secret_key()
if not SECRET_KEY:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY is required.")

ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
WSGI_APPLICATION = "config.wsgi.application"
ROOT_URLCONF = "config.urls"
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "rest_framework.authtoken", "corsheaders", "drf_spectacular", "drf_spectacular_sidecar",
    "portal", "accounts", "billing", "monitor", "alerts", "processing", "api",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", "portal.ui.Language",
    "django.contrib.messages.middleware.MessageMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [FRONTEND / "templates"], "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages", "portal.ui.context",
    ]},
}]
DATABASES = {"default": {
    "ENGINE": "django.db.backends.sqlite3", "NAME": os.getenv("ALGASAT_DB", str(ROOT / "backend" / "db.sqlite3")),
    "OPTIONS": {"transaction_mode": "IMMEDIATE"},
}}
if os.getenv("POSTGRES_HOST"):
    # PostgreSQL + PostGIS (Docker / production).
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql", "HOST": os.environ["POSTGRES_HOST"],
        "PORT": os.getenv("POSTGRES_PORT", "5432"), "NAME": os.getenv("POSTGRES_DB", "algasat"),
        "USER": os.getenv("POSTGRES_USER", "algasat"), "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
    }}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_URL = "login"
LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français"), ("ar", "العربية")]
TIME_ZONE = "Africa/Casablanca"
USE_TZ = True
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG and os.getenv("DJANGO_SSL_REDIRECT", "1") == "1"
X_FRAME_OPTIONS = "DENY"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
STATIC_URL = "/static/"
MEDIA_ROOT = ROOT / "data" / "private"
STATIC_ROOT = ROOT / "collected-static"
STATICFILES_DIRS = [FRONTEND / "assets"]

VERCEL_TEMP_DB = VERCEL and DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3" and not os.getenv("ALGASAT_DB")
if VERCEL:
    from tempfile import mkdtemp

    backend = Path(__file__).resolve().parent.parent
    ALLOWED_HOSTS.extend(os.environ[name] for name in (
        "VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL",
    ) if os.getenv(name))
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    STATIC_ROOT = backend / "staticfiles"
    # Vercel bundles the backend directory as the function root.
    bundle = backend / "vercel_bundle"
    if bundle.is_dir():
        ROOT = bundle
        TEMPLATES[0]["DIRS"] = [bundle / "templates"]
        if not (FRONTEND / "assets").is_dir():
            FRONTEND = bundle
            STATICFILES_DIRS = []
    if VERCEL_TEMP_DB:
        DATABASES["default"]["NAME"] = Path(mkdtemp(prefix="algasat-")) / "db.sqlite3"

PAYMENT_MODE = os.getenv("PAYMENT_MODE", "simulated")
CONTACT_EMAIL = os.getenv("CONTACT_EMAIL", "")
TELEGRAM_BOT = os.getenv("TELEGRAM_BOT_USERNAME", "")
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
EMAIL_HOST = os.getenv("EMAIL_HOST", "")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER)
EMAIL_TIMEOUT = 6

PUBLIC_OPERATOR = os.getenv("ALGASAT_PUBLIC_OPERATOR", "")
GEOCODING_URL = os.getenv("ALGASAT_GEOCODING_URL", "https://nominatim.openstreetmap.org/search")
SATELLITE_TILE_URL = os.getenv("ALGASAT_SATELLITE_TILE_URL", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}")
STREET_TILE_URL = os.getenv("ALGASAT_STREET_TILE_URL", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}")

# ---------------------------------------------------------------- REST API for the frontend
SITE_URL = os.getenv("ALGASAT_SITE_URL", "http://localhost:8000")
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.TokenAuthentication",
                                       "rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "api.errors.handler",
    "DEFAULT_THROTTLE_RATES": {"anon": os.getenv("ALGASAT_AUTH_RATE", "20/min")},
}
SPECTACULAR_SETTINGS = {
    "TITLE": "AlgaSat API", "VERSION": "1.0.0", "SERVE_INCLUDE_SCHEMA": False,
    "DESCRIPTION": "Satellite monitoring of coastal zones. Statuses are monitoring indicators, never a toxicity "
                   "or harvest-safety verdict.",
    "SWAGGER_UI_DIST": "SIDECAR", "SWAGGER_UI_FAVICON_HREF": "SIDECAR", "REDOC_DIST": "SIDECAR",
    "COMPONENT_SPLIT_REQUEST": True,
}
CORS_ALLOWED_ORIGINS = [o for o in os.getenv("ALGASAT_CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o]
CORS_URLS_REGEX = r"^/api/.*$"
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
WHATSAPP_PHONE_NUMBER_ID = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
WHATSAPP_TEMPLATE = os.getenv("WHATSAPP_TEMPLATE", "")
WHATSAPP_API_VERSION = os.getenv("WHATSAPP_API_VERSION", "v21.0")

# ---------------------------------------------------------------- satellite processing
STORAGE = {
    "backend": os.getenv("ALGASAT_STORAGE", "local"),  # "minio" or "local"
    "bucket": os.getenv("ALGASAT_BUCKET", "algasat-data"),
    "local_root": os.getenv("ALGASAT_LOCAL_STORE", str(ROOT / "backend" / "object-store")),
    "minio_endpoint": os.getenv("MINIO_ENDPOINT", "localhost:9000"),
    "minio_access_key": os.getenv("MINIO_ACCESS_KEY", ""),
    "minio_secret_key": os.getenv("MINIO_SECRET_KEY", ""),
    "minio_secure": os.getenv("MINIO_SECURE", "0") == "1",
}
# Layer datasets and status thresholds: processing/layers.py. Prototype values, to be agreed
# and backtested; none of them certifies toxicity or shellfish safety.
PROCESSING = {
    "detector_version": "anomaly-q95-v2",
    "uncertainty_variable": "CHL_uncertainty",
    "max_uncertainty": None,          # e.g. 100 (%); None = no uncertainty mask
    "flag_variable": None,            # CF flag variable, once confirmed on provider files
    "flags_to_mask": [],
    "median_quantile": 0.5,
    "vigilance_quantile": 0.90,
    "candidate_quantile": 0.95,
    "quantile_method": "linear",      # numpy.nanquantile method, pinned
    "baseline_min_days": 30,
    "baseline_min_years": 3,
    "min_cluster_pixels": 2,
    "zone_buffer_m": int(os.getenv("ALGASAT_ZONE_BUFFER_M", "5000")),
    "max_attempts": 3,
    "status_lookback_days": int(os.getenv("ALGASAT_STATUS_LOOKBACK_DAYS", "60")),
    "notify_recent_days": 3,
    "ingestion_lookback_days": int(os.getenv("ALGASAT_INGESTION_LOOKBACK_DAYS", "7")),
}
# History visible in the API per plan (days); export = CSV download of zone history.
PLAN_HISTORY_DAYS = {"essentiel": 7, "pro": 60, "institution": 365}
