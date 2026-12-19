from django.urls import path

from prices import views

app_name = "prices"

urlpatterns = [
    path("prix/", views.price_table_view, name="table"),
    path("prix/saisir/", views.survey_entry, name="entry"),
    path("prix/importer/", views.price_import, name="import"),
    path("prix/importer/modele.csv", views.import_template, name="import_template"),
    path("ma-cooperative/prix/", views.coop_tab, name="coop_tab"),
    path("prix/<slug:code>/", views.product_view, name="product"),
]
