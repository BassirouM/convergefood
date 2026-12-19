from django.urls import path

from sbcc import views, views_contents

app_name = "sbcc"

urlpatterns = [
    path("sbcc/", views.sbcc_home, name="home"),
    path("sbcc/messages/", views.messages_page, name="messages"),
    path("sbcc/messages/ajouter/", views_contents.message_add, name="message_add"),
    path("sbcc/messages/<str:code>/modifier/", views_contents.message_edit, name="message_edit"),
    path("sbcc/messages/<str:code>/image/", views.message_image, name="message_image"),
    path("sbcc/conseils/", views.advice_page, name="advice"),
    path("sbcc/conseils/ajouter/", views_contents.advice_add, name="advice_add"),
    path("sbcc/conseils/<str:code>/modifier/", views_contents.advice_edit, name="advice_edit"),
    path("sbcc/contenus/", views_contents.contents, name="contents"),
    path("sbcc/contenus/<str:kind>/<str:code>/valider/", views_contents.content_publish, name="content_publish"),
    path("sbcc/contenus/<str:kind>/<str:code>/renvoyer/", views_contents.content_send_back, name="content_send_back"),
    path("sbcc/ajouter/", views.session_add, name="add"),
    path("ma-cooperative/conseils/", views.coop_tab, name="coop_tab"),
    path("sbcc/<str:code>/", views.cooperative_sbcc, name="cooperative"),
]
