"""Les adresses de la plateforme : l'administration, puis les pages de chaque module installé."""
from django.contrib import admin
from django.urls import include, path

from core.modules import installed_modules

admin.site.site_header = "Administration : plans d'engagement ConvergeFood"


def root_patterns() -> list:
    """Chaque module donne son fichier d'adresses (champ `urls` de son `ModuleSpec`) : rien à ajouter ici."""
    return [path("admin/", admin.site.urls),
            *(path("", include(module.urls)) for module in installed_modules() if module.urls)]


urlpatterns = root_patterns()
