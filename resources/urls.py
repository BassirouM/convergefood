from django.urls import path

from resources import views

app_name = "resources"

urlpatterns = [
    path("ressources/", views.library, name="library"),
    path("ressources/ajouter/", views.add, name="add"),
    path("ressources/<int:pk>/publier/", views.publish, name="publish"),
    path("ressources/<int:pk>/renvoyer/", views.send_back, name="send_back"),
    path("ressources/<int:pk>/retirer/", views.remove, name="remove"),
]
