from django.urls import path

from core.tests.sample_module import views

app_name = "exemple"

urlpatterns = [path("exemple/", views.home, name="home"), path("exemple/<str:code>/", views.record, name="record")]
