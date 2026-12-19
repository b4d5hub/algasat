from django.conf import settings
from django.contrib import admin
from django.urls import include, path

from portal import views as v
from portal.geocoding import search as place_search

urlpatterns = [
    path("", v.home, name="home"),
    path("api/places/", place_search, name="place_search"),
    path("contact/", v.contact, name="contact"),
    path("deployment/", v.deployment, name="deployment"),
    path("terms/", v.pilot_info, {"page": "terms"}, name="terms"),
    path("privacy/", v.pilot_info, {"page": "privacy"}, name="privacy"),
    path("pricing/", v.pricing, name="pricing"),
    path("signup/", v.signup, name="signup"),
    path("login/", v.login_view, name="login"),
    path("logout/", v.logout_view, name="logout"),
    path("language/", v.language, name="language"),
    path("checkout/<str:key>/", v.checkout, name="checkout"),
    path("receipt/<uuid:invoice>/", v.receipt, name="receipt"),
    path("dashboard/", v.dashboard, name="dashboard"),
    path("alerts/", v.dashboard, {"alerts": True}, name="alerts"),
    path("bulletins/", v.dashboard, {"archive": True}, name="bulletins"),
    path("history/", v.dashboard, {"timeline": True}, name="history"),
    path("reports/", v.reports, name="reports"),
    path("reports/status/", v.report_status, name="report_status"),
    path("reports/new/", v.report_order, name="report_order"),
    path("reports/<int:pk>/thumbnail/", v.report_thumbnail, name="report_thumbnail"),
    path("reports/<int:pk>/preview/", v.download_report, {"preview": True}, name="preview_report"),
    path("reports/<int:pk>/download/", v.download_report, name="download_report"),
    path("reports/<uuid:pk>/preview/", v.generated_report, {"preview": True}, name="preview_report"),
    path("reports/<uuid:pk>/download/", v.generated_report, name="download_report"),
    path("reports/<uuid:pk>/csv/", v.generated_report, {"csv_file": True}, name="report_csv"),
    path("setup/", v.setup, name="setup"),
    path("zones/", v.dashboard, {"manage": True}, name="zones"),
    path("zones/<int:pk>/alerts/", v.zone_alerts, name="zone_alerts"),
    path("zones/new/", v.add_zone, name="zone_add"),
    path("zones/<int:pk>/", v.zone_detail, name="zone"),
    path("zones/<int:pk>/edit/", v.edit_zone, name="zone_edit"),
    path("zones/<int:pk>/delete/", v.delete_zone, name="zone_delete"),
    path("zones/<int:pk>/series.json", v.series, name="series"),
    path("zones/<int:pk>/export.csv", v.export, name="export"),
    path("settings/", v.settings_page, name="settings"),
    path("account/", v.account, name="account"),
    path("account/cancel/", v.cancel, name="cancel"),
    path("account/test/", v.alert_test, name="alert_test"),
    path("alerts/unsubscribe/<str:token>/", v.unsubscribe, name="unsubscribe"),
    path("health/", v.health, name="health"),
    path("admin/", admin.site.urls),
    path("", include("api.urls")),
]

if settings.DEBUG:
    urlpatterns.append(path("zones/demo/<int:pk>/edit/", v.edit_zone_demo, name="zone_edit_demo"))
    urlpatterns.append(path("zones/demo/<int:pk>/", v.zone_detail_demo, name="zone_demo"))
    urlpatterns.append(path("zones/new/demo/", v.add_zone_demo, name="zone_add_demo"))
    urlpatterns.append(path("reports/new/demo/", v.report_order_demo, name="report_order_demo"))
    urlpatterns.append(path("settings/demo/", v.settings_demo, name="settings_demo"))
    urlpatterns.append(path("alerts/demo/", v.dashboard_demo, {"alerts": True}, name="alerts_demo"))
    urlpatterns.append(path("bulletins/demo/", v.dashboard_demo, {"archive": True}, name="bulletins_demo"))
    urlpatterns.append(path("history/demo/", v.dashboard_demo, {"timeline": True}, name="history_demo"))
    urlpatterns.append(path("zones/demo/", v.dashboard_demo, {"manage": True}, name="zones_demo"))
    urlpatterns.append(path("zones/demo/<int:pk>/alerts/", v.demo_alerts, name="demo_alerts"))
    urlpatterns.append(path("reports/demo/", v.dashboard_demo, {"library": True}, name="reports_demo"))
    urlpatterns.append(path("dashboard/demo/", v.dashboard_demo, name="dashboard_demo"))

handler404 = "portal.views.not_found"
handler500 = "portal.views.server_error"
