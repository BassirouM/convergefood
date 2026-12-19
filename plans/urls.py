from django.urls import path

from plans import views, views_coop, views_dashboard, views_import, views_declarations

app_name = "plans"

urlpatterns = [
    path("tableau-de-bord/", views_dashboard.dashboard, name="dashboard"),
    path("ma-cooperative/plan/", views_coop.coop_home, name="coop_home"),
    path("retards/", views_dashboard.late_list, name="late"),
    path("plans/", views.plan_list, name="list"),
    path("plans/<str:code>/", views.plan_detail, name="plan"),
    path("plans/<str:code>/visites/", views.plan_visits, name="plan_visits"),
    path("engagements/<str:code>/", views.commitment_detail, name="commitment"),
    path("engagements/<str:code>/declarer/", views_declarations.declare, name="declare"),
    path("declarations/", views_declarations.declaration_list, name="declarations"),
    path("declarations/<int:pk>/confirmer/", views_declarations.confirm, name="declaration_confirm"),
    path("declarations/<int:pk>/renvoyer/", views_declarations.send_back, name="declaration_send_back"),
    path("import/", views_import.import_page, name="import"),
    path("import/confirmer/", views_import.import_confirm, name="import_confirm"),
    path("import/modele.xlsx", views_import.import_template, name="import_template"),
]
