from django.apps import AppConfig
from django.core.signals import request_finished


class KoboConfig(AppConfig):
    name = "kobo"
    verbose_name = "Kobo (soumissions et synchronisations)"

    def ready(self) -> None:
        from kobo.sources import close_kobo

        # La connexion vers Kobo sert toute une page (une synchronisation et ses photos), puis elle est fermée.
        request_finished.connect(close_kobo, dispatch_uid="kobo.close_kobo")
