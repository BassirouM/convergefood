from django.urls import path

from registry import views, views_documents

app_name = "registry"

urlpatterns = [
    path("ma-cooperative/", views.coop_home, name="coop_home"),
    path("ma-cooperative/fiche/", views.sheet_edit, name="sheet_edit"),
    path("ma-cooperative/documents/", views_documents.coop_documents, name="coop_documents"),
    path("ma-cooperative/documents/ajouter/", views_documents.coop_document_add, name="coop_document_add"),
    path("cooperatives/<str:code>/", views_documents.cooperative_page, name="cooperative"),
    path("cooperatives/<str:code>/documents/ajouter/", views_documents.cooperative_document_add,
         name="cooperative_document_add"),
    path("documents/<int:pk>/retirer/", views_documents.document_remove, name="document_remove"),
    path("mises-a-jour/", views.updates, name="updates"),
    path("mises-a-jour/<int:pk>/confirmer/", views.confirm, name="confirm"),
    path("mises-a-jour/<int:pk>/renvoyer/", views.send_back, name="send_back"),
]
