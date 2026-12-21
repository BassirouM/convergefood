from django.urls import path

from registry import views, views_documents, views_fiches, views_profile

app_name = "registry"

urlpatterns = [
    path("ma-cooperative/", views.coop_home, name="coop_home"),
    path("ma-cooperative/fiche/", views.sheet_edit, name="sheet_edit"),
    path("ma-cooperative/profil/", views_profile.coop_profile, name="coop_profile"),
    path("ma-cooperative/documents/", views_documents.coop_documents, name="coop_documents"),
    path("ma-cooperative/documents/ajouter/", views_documents.coop_document_add, name="coop_document_add"),
    path("cooperatives/<str:code>/", views_documents.cooperative_page, name="cooperative"),
    path("cooperatives/<str:code>/documents/ajouter/", views_documents.cooperative_document_add,
         name="cooperative_document_add"),
    path("cooperatives/<str:code>/profil/", views_profile.cooperative_profile, name="profile"),
    path("cooperatives/<str:code>/fiche/corriger/", views_profile.sheet_correct, name="sheet_correct"),
    path("cooperatives/<str:code>/maturite/ajouter/", views_profile.maturity_add, name="maturity_add"),
    path("cooperatives/<str:code>/maturite/<int:pk>/corriger/", views_profile.maturity_correct,
         name="maturity_correct"),
    path("cooperatives/<str:code>/diagnostic/corriger/", views_profile.diagnostic_correct, name="diagnostic_correct"),
    path("import/fiches/", views_fiches.import_page, name="fiches_import"),
    path("import/fiches/confirmer/", views_fiches.import_confirm, name="fiches_confirm"),
    path("documents/<int:pk>/retirer/", views_documents.document_remove, name="document_remove"),
    path("mises-a-jour/", views.updates, name="updates"),
    path("mises-a-jour/<int:pk>/confirmer/", views.confirm, name="confirm"),
    path("mises-a-jour/<int:pk>/renvoyer/", views.send_back, name="send_back"),
]
