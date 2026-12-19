from django.urls import path

from stock import views

app_name = "stock"

urlpatterns = [
    path("stocks/", views.stock_list, name="list"),
    path("ma-cooperative/stock/", views.coop_tab, name="coop_tab"),
    path("stocks/<str:code>/", views.cooperative_stock, name="cooperative"),
    path("stocks/<str:code>/<str:kind>/ajouter/", views.movement_add, name="movement_add"),
    path("stocks/<str:code>/<str:article>/fiche/", views.stock_card_page, name="card"),
]
