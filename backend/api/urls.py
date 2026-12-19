from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from . import views as v

urlpatterns = [
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="api-docs"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="api-schema"), name="api-redoc"),
    path("api/health", v.health, name="api-health"),
    path("api/meta", v.meta, name="api-meta"),
    path("api/plans", v.plans, name="api-plans"),
    path("api/regions", v.regions, name="api-regions"),
    path("api/auth/register", v.register, name="api-register"),
    path("api/auth/login", v.login, name="api-login"),
    path("api/auth/logout", v.logout, name="api-logout"),
    path("api/account", v.account, name="api-account"),
    path("api/account/subscription", v.subscription, name="api-subscription"),
    path("api/account/recipients", v.recipients, name="api-recipients"),
    path("api/account/recipients/<int:pk>", v.recipient_detail, name="api-recipient"),
    path("api/account/test-alert", v.test_alert, name="api-test-alert"),
    path("api/account/notifications", v.notifications, name="api-notifications"),
    path("api/dashboard", v.dashboard, name="api-dashboard"),
    path("api/zones", v.zones, name="api-zones"),
    path("api/zones/<int:pk>", v.zone_detail, name="api-zone"),
    path("api/zones/<int:pk>/status", v.zone_status, name="api-zone-status"),
    path("api/zones/<int:pk>/history", v.zone_history, name="api-zone-history"),
    path("api/zones/<int:pk>/alerts", v.zone_alerts, name="api-zone-alerts"),
    path("api/zones/<int:pk>/export.csv", v.zone_export, name="api-zone-export"),
    path("api/monitoring/areas/<uuid:aoi_id>/dates", v.area_dates, name="api-area-dates"),
    path("api/monitoring/areas/<uuid:aoi_id>/layers", v.area_layers, name="api-area-layers"),
    path("api/monitoring/areas/<uuid:aoi_id>/blooms", v.area_blooms, name="api-area-blooms"),
    path("api/rasters/<uuid:raster_id>", v.raster, name="api-raster"),
    path("api/site-reports", v.site_reports, name="api-site-reports"),
    path("api/site-reports/<uuid:report_id>", v.site_report_detail, name="api-site-report"),
    path("api/site-reports/<uuid:report_id>/<str:fmt>", v.site_report_file, name="api-site-report-file"),
]
