from django.apps import AppConfig


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "Comptes et réglages"

    def ready(self) -> None:
        from core import checks  # noqa: F401  (enregistre les contrôles de `manage.py check`)
        from core import signals  # noqa: F401  (durée de session selon le profil)
        from core import text_db  # noqa: F401  (recherche et tri en français : champ__plain)
