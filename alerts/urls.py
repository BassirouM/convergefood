from django.urls import path

from alerts import views

app_name = "alerts"

urlpatterns = [
    path("alertes/", views.alert_list, name="list"),
    path("ma-cooperative/alertes/", views.coop_tab, name="coop_tab"),
]
