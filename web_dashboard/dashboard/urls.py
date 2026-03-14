from django.urls import path
from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("relatorios/", views.relatorios, name="relatorios"),
    # API JSON endpoints
    path("api/config/", views.api_config, name="api_config"),
    path("api/current/", views.api_current, name="api_current"),
    path("api/readings/", views.api_readings, name="api_readings"),
    path("api/stats/", views.api_stats, name="api_stats"),
    path("api/report/", views.api_report, name="api_report"),
    path("api/ingest/", views.api_ingest, name="api_ingest"),
]
