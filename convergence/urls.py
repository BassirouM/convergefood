from django.urls import path

from convergence import views

app_name = "convergence"

urlpatterns = [
    path("convergence/", views.home, name="accueil"),
    path("convergence/note/", views.note, name="note"),
]
