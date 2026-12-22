from django.urls import path

from core import (language, views, views_about, views_access, views_backup, views_codes, views_demo, views_health,
                  views_media, views_pwa, views_share)

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("modules/", views.modules_page, name="modules"),
    path("modules/referentiels/", views.load_references, name="load_references"),
    path("ma-cooperative/plus/", views.more, name="more"),
    path("connexion/", views.LoginView.as_view(), name="login"),
    path("langue/", language.choose_language, name="language"),
    path("deconnexion/", views.LogoutView.as_view(), name="logout"),
    path("mot-de-passe/", views.PasswordChangeView.as_view(), name="password"),
    path("demander-un-acces/", views_access.request_access, name="request_access"),
    path("acces-en-attente/", views_access.access_pending, name="access_pending"),
    path("code/", views_codes.use_code, name="use_code"),
    path("code/par-courriel/", views_codes.mail_code, name="mail_code"),
    path("acces/code/<int:user_id>/", views_access.give_code, name="give_code"),
    path("acces/ajouter/", views_access.add_account, name="add_account"),
    path("acces/journal/", views_access.journal, name="access_journal"),
    path("acces/compte/<int:user_id>/<slug:state>/", views_access.account_state, name="account_state"),
    path("acces/", views_access.access_page, name="access"),
    path("partager/", views_share.share, name="share"),
    path("sauvegarde/", views_backup.backup_page, name="backup"),
    path("a-propos/", views_about.about, name="about"),
    path("a-propos/code-source.zip", views_about.source_download, name="source_download"),
    path("acces/<int:user_id>/<str:action>/", views_access.access_action, name="access_action"),
    path("demo/connexion-rapide/<str:username>/", views_demo.quick_login, name="quick_login"),
    path("demo/comptes/", views_demo.demo_accounts, name="demo_accounts"),
    path("demo/reinitialiser/", views_demo.demo_reset, name="demo_reset"),
    path("media/<path:path>", views_media.media, name="media"),
    path("manifest.webmanifest", views_pwa.manifest, name="manifest"),
    path("sw.js", views_pwa.service_worker, name="service_worker"),
    path("hors-ligne/", views_pwa.offline, name="offline"),
    path("hors-ligne/envoi-garde/", views_pwa.kept, name="kept"),
    path("sante/", views_health.health, name="health"),
]
