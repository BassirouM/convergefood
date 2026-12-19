from django.urls import path

from digest import views

app_name = "digest"

urlpatterns = [
    path("demo/courriels/", views.emails, name="emails"),
    path("demo/courriels/envoyer/", views.send_now, name="send_now"),
]
