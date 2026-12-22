"""La langue de chaque page : celle du compte, sinon celle choisie sur ce navigateur, sinon le français.

Le réglage de langue du téléphone (en-tête Accept-Language) ne compte pas : au Cameroun, beaucoup de téléphones sont
réglés en anglais alors que leur propriétaire lit le français. On change de langue avec les boutons « Français » et
« English » (page de connexion, menu du compte) ; le choix est gardé par le navigateur et, une fois connecté, par le
compte, qui le retrouve sur un autre téléphone et reçoit ses courriels dans cette langue.
"""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import ObjectDoesNotExist
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.utils import translation
from django.utils.cache import patch_vary_headers
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext, gettext_noop
from django.views.decorators.http import require_POST

FRENCH, ENGLISH = "fr", "en"
SUPPORTED = (FRENCH, ENGLISH)

# Les textes que static/js/app.js écrit lui-même, en français. Une page anglaise les lui donne traduits dans un bloc
# JSON (tag {% textes_js %}) ; une page française ne donne rien et le script garde ses textes. Chaque t("…") du
# script doit figurer ici (test_bilingual le vérifie).
JS_TEXTS = (
    gettext_noop("Cible : "),
    gettext_noop("Lien copié"),
    gettext_noop("Copiez le lien :"),
    gettext_noop("\u00a0: photo réduite à %s pour l'envoi"),
    gettext_noop("\u00a0Ko"),
    gettext_noop("\u00a0Mo"),
    gettext_noop(","),
    gettext_noop("L'envoi gardé est parti\u00a0: il est enregistré."),
    gettext_noop("envois gardés sont partis\u00a0: ils sont enregistrés."),
    gettext_noop("1 envoi attend le réseau\u00a0: il partira tout seul."),
    gettext_noop("envois attendent le réseau\u00a0: ils partiront tout seuls."),
    gettext_noop("1 envoi gardé n'a pas été accepté\u00a0: refaites-le."),
    gettext_noop("envois gardés n'ont pas été acceptés\u00a0: refaites-les."),
    gettext_noop("Afficher le mot de passe"),
    gettext_noop("Afficher les mots de passe"),
    gettext_noop("Écouter"),
    gettext_noop("Arrêter"),
)


def js_texts() -> dict[str, str]:
    """Les textes du script dans la langue de la page ; rien en français, où le script a déjà les siens."""
    if (translation.get_language() or FRENCH).startswith(FRENCH):
        return {}
    return {text: gettext(text) for text in JS_TEXTS}


def account_language(user) -> str:
    """La langue gardée par le compte, ou une chaîne vide (personne de connecté, compte sans profil)."""
    if user is None or not user.is_authenticated:
        return ""
    try:
        language = user.profile.language
    except ObjectDoesNotExist:
        return ""
    return language if language in SUPPORTED else ""


def keep_on_account(user, language: str) -> None:
    try:
        profile = user.profile
    except ObjectDoesNotExist:
        return
    if profile.language != language:
        profile.language = language
        profile.save(update_fields=["language"])


def chosen_language(request) -> str:
    cookie = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, "")
    return (account_language(getattr(request, "user", None))
            or (cookie if cookie in SUPPORTED else "")
            or settings.LANGUAGE_CODE)


class LanguageMiddleware:
    """Active la langue choisie le temps de la réponse : vues, gabarits, messages, pages d'erreur."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        language = chosen_language(request)
        request.LANGUAGE_CODE = language
        with translation.override(language):
            response = self.get_response(request)
        response.headers.setdefault("Content-Language", language)
        patch_vary_headers(response, ("Cookie",))
        return response


@login_not_required
@require_POST
def choose_language(request):
    language = request.POST.get("langue", "")
    if language not in SUPPORTED:
        return HttpResponseBadRequest("Langue inconnue. / Unknown language.")
    following = request.POST.get("suivant") or "/"
    if not url_has_allowed_host_and_scheme(following, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        following = "/"
    if request.user.is_authenticated:
        keep_on_account(request.user, language)
    response = redirect(following)
    response.set_cookie(
        settings.LANGUAGE_COOKIE_NAME, language,
        max_age=settings.LANGUAGE_COOKIE_AGE, path=settings.LANGUAGE_COOKIE_PATH,
        domain=settings.LANGUAGE_COOKIE_DOMAIN, secure=settings.LANGUAGE_COOKIE_SECURE,
        httponly=settings.LANGUAGE_COOKIE_HTTPONLY, samesite=settings.LANGUAGE_COOKIE_SAMESITE,
    )
    return response
