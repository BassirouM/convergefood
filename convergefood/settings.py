"""Réglages du projet ConvergeFood, lus dans le fichier .env (modèle : .env.exemple)."""
from __future__ import annotations

import os
import secrets
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from django.utils.csp import CSP
from dotenv import load_dotenv

from convergefood.database import database_settings

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"
ENV_EXAMPLE_FILE = BASE_DIR / ".env.exemple"
load_dotenv(ENV_FILE)

# Pendant les tests, toute connexion vers l'extérieur est refusée (voir core/testing.py).
TEST_RUNNER = "core.testing.LocalOnlyRunner"
TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"


def env_str(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "oui", "yes", "on"}


def _ensure_secret_key() -> str:
    """Renvoie SECRET_KEY ; la crée et l'écrit dans .env au premier démarrage."""
    key = env_str("SECRET_KEY")
    if key:
        return key
    key = secrets.token_urlsafe(50)
    try:
        if ENV_FILE.exists():
            text = ENV_FILE.read_text(encoding="utf-8")
        elif ENV_EXAMPLE_FILE.exists():
            text = ENV_EXAMPLE_FILE.read_text(encoding="utf-8")
        else:
            text = ""
        lines = [line for line in text.splitlines() if not line.startswith("SECRET_KEY=")]
        lines.insert(0, f"SECRET_KEY={key}")
        ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass
    os.environ["SECRET_KEY"] = key
    return key


def _parse_date(text: str) -> date | None:
    if not text:
        return None
    return date.fromisoformat(text)


SECRET_KEY = _ensure_secret_key()

# --- Démonstration -----------------------------------------------------------
DEMO_MODE = env_bool("DEMO_MODE", True)
# La date simulée ne vaut qu'en démonstration : en production, la date du jour est la vraie date à Douala,
# même si une ligne DEMO_TODAY reste dans .env.
DEMO_TODAY = _parse_date(env_str("DEMO_TODAY", "2027-04-19")) if DEMO_MODE else None
DEFAULT_DEMO_PASSWORD = "Demo-2027"  # publié avec le code : refusé dès que l'application a une adresse sur Internet
DEMO_PASSWORD = env_str("DEMO_PASSWORD", DEFAULT_DEMO_PASSWORD)
DEMO_QUICK_LOGIN = env_bool("DEMO_QUICK_LOGIN", True)
DEMO_DATA_DIR = BASE_DIR / "demo"

# --- Kobo ----------------------------------------------------------------------
KOBO_MODE = env_str("KOBO_MODE", "mock")
# Dialecte du vrai serveur : « kobotoolbox » (API v2) ou « ona » (API v1, la technologie de MoDa au PAM).
KOBO_API = env_str("KOBO_API", "kobotoolbox").lower()
KOBO_PAGE_SIZE = int(env_str("KOBO_PAGE_SIZE", "1000"))  # soumissions lues par requête
KOBO_RETRY_BACKOFF = float(env_str("KOBO_RETRY_BACKOFF", "1"))  # attente entre deux reprises, doublée à chaque fois
KOBO_URL = env_str("KOBO_URL", "https://kf.kobotoolbox.org")
KOBO_TOKEN = env_str("KOBO_TOKEN")
KOBO_ASSET_UID = env_str("KOBO_ASSET_UID")
KOBO_MOCK_ASSET_UID = env_str("KOBO_MOCK_ASSET_UID", "aDemoSuiviEngagement27")
KOBO_MOCK_TOKEN = env_str("KOBO_MOCK_TOKEN", "demo-token")
# Un formulaire Kobo par source de données de terrain (suivi, stock, prix, SBCC) : voir kobo/registry.py.
KOBO_ASSET_UID_STOCK = env_str("KOBO_ASSET_UID_STOCK")
KOBO_ASSET_UID_PRIX = env_str("KOBO_ASSET_UID_PRIX")
KOBO_ASSET_UID_SBCC = env_str("KOBO_ASSET_UID_SBCC")
KOBO_MOCK_ASSET_UID_STOCK = env_str("KOBO_MOCK_ASSET_UID_STOCK", "aDemoMouvementStock27")
KOBO_MOCK_ASSET_UID_PRIX = env_str("KOBO_MOCK_ASSET_UID_PRIX", "aDemoReleveDePrix27")
KOBO_MOCK_ASSET_UID_SBCC = env_str("KOBO_MOCK_ASSET_UID_SBCC", "aDemoSeanceSbcc27")


# Serveurs publics de KoboToolbox : l'adresse où chacun reçoit les soumissions (format OpenRosa, celui des téléphones).
KOBO_PUBLIC_SUBMISSION = {
    "https://kf.kobotoolbox.org": "https://kc.kobotoolbox.org/submission",
    "https://eu.kobotoolbox.org": "https://kc-eu.kobotoolbox.org/submission",
}


def kobo_submission_default(api: str, url: str) -> str:
    """Adresse qui reçoit les saisies faites dans la plateforme, quand elle n'est pas réglée. Seuls les serveurs publics
    de KoboToolbox en ont une : le jeton ne part jamais vers un autre serveur que celui qui est réglé. Avec Ona,
    l'adresse se déduit du serveur lui-même (voir `kobo/http.py`)."""
    return KOBO_PUBLIC_SUBMISSION.get(url.rstrip("/"), "") if api == "kobotoolbox" else ""


KOBO_SUBMISSION_URL = env_str("KOBO_SUBMISSION_URL", kobo_submission_default(KOBO_API, KOBO_URL))
# Réception en direct (service REST de Kobo) : vide = désactivée.
KOBO_WEBHOOK_TOKEN = env_str("KOBO_WEBHOOK_TOKEN")

SITE_URL = env_str("SITE_URL", "http://127.0.0.1:8000").rstrip("/")
APP_VERSION = env_str("APP_VERSION", "1.0.0")

# Modules actifs. « tous » (ou rien) : tous les modules installés. Sinon, les noms à garder, séparés par des virgules
# (registre, alertes, stocks, prix, sbcc…) ; le suivi des plans et la liaison Kobo sont toujours actifs.
# Les modules se déclarent eux-mêmes (fichier `module.py` de chaque application) : voir `core/modules.py`.
MODULES = tuple(part.strip().lower() for part in env_str("MODULES", "tous").split(",") if part.strip())

# --- Sécurité et mise en ligne -------------------------------------------------
PUBLIC_MODE = env_bool("PUBLIC_MODE", False)
DEBUG = env_bool("DEBUG", False) and not PUBLIC_MODE

ALLOWED_HOSTS = ["127.0.0.1", "localhost", "[::1]", "testserver"]
ALLOWED_HOSTS += [h.strip() for h in env_str("ALLOWED_HOSTS").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS: list[str] = []
if PUBLIC_MODE:
    ALLOWED_HOSTS.append(".trycloudflare.com")
    CSRF_TRUSTED_ORIGINS.append("https://*.trycloudflare.com")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# --- Dossiers locaux (base, médias, journaux, courriels) ------------------------
INSTANCE_DIR = BASE_DIR / "instance"
PUBLIC_URL = env_str("PUBLIC_URL")  # adresse durable de l'application hébergée (page « Partager »), sinon vide
if PUBLIC_URL.startswith("https://"):
    # Hébergement durable derrière un relais HTTPS (Caddy, voir docs/DEPLOIEMENT.md) : l'adresse publique reçoit
    # les formulaires, le relais dit que la connexion est chiffrée, les cookies ne circulent qu'en HTTPS.
    _public = urlsplit(PUBLIC_URL)
    ALLOWED_HOSTS.append(_public.hostname)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_public.netloc}")
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    # Une requête arrivée en clair est renvoyée vers HTTPS. Le relais le fait déjà : c'est une seconde barrière.
    # Pas avec le lien temporaire (PUBLIC_MODE) : l'ordinateur de démonstration s'ouvre lui-même en http.
    SECURE_SSL_REDIRECT = not PUBLIC_MODE
PUBLIC_LINK_FILE = INSTANCE_DIR / "lien_public.txt"  # lien du tunnel rapide, écrit par outils/mettre_en_ligne.py
MEDIA_ROOT = INSTANCE_DIR / "media"
LOG_DIR = INSTANCE_DIR / "logs"
LOG_FILE = LOG_DIR / "app.log"
EMAIL_FILE_PATH = INSTANCE_DIR / "courriels"
STATIC_ROOT = BASE_DIR / "staticfiles"
# L'archive du code source de la page « À propos », préparée à chaque mise à jour par `manage.py preparer_archive`.
SOURCE_ARCHIVE_DIR = INSTANCE_DIR / "code-source"
for _folder in (INSTANCE_DIR, MEDIA_ROOT, LOG_DIR, EMAIL_FILE_PATH, STATIC_ROOT):
    _folder.mkdir(parents=True, exist_ok=True)

# --- Applications --------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "plans",
    "kobo",
    "digest",
    "registry",
    "stock",
    "prices",
    "alerts",
    "sbcc",
    "convergence",
    "resources",
]

MIDDLEWARE = [
    # En premier : compresse les pages à l'envoi (cinq à dix fois moins d'octets sur un réseau 3G).
    "core.middleware.TextGZipMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "core.middleware.BrowserFeaturesMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Langue de la page : celle du compte, sinon celle choisie sur ce navigateur, sinon le français.
    "core.language.LanguageMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "core.middleware.AccessGateMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    # Après l'authentification et les messages : un envoi de formulaire n'est enregistré qu'une fois (core/once.py).
    "core.once.SingleSubmissionMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "convergefood.urls"
WSGI_APPLICATION = "convergefood.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.app",
            ],
        },
    }
]

# PostgreSQL en production (DATABASE_URL=postgres://…), sinon le fichier SQLite de instance/ (démonstration).
DATABASES = {"default": database_settings(env_str("DATABASE_URL"), INSTANCE_DIR / "db.sqlite3")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
if TESTING:
    # Tests rapides : hachage léger, uniquement pendant python manage.py test.
    PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    # Les tests rechargent la démonstration : leurs fichiers vont dans un dossier temporaire, jamais dans
    # instance/media (les photos et documents de la démonstration en cours restent intacts).
    # Tous les fichiers temporaires des tests restent dans le projet : instance/essais/<processus>/, effacé à la fin.
    # Le dossier d'une suite interrompue est effacé par une suite suivante, au bout de 12 heures.
    import atexit
    import shutil
    import tempfile
    import time

    TESTS_TMP_ROOT = INSTANCE_DIR / "essais"
    TESTS_TMP_ROOT.mkdir(parents=True, exist_ok=True)
    for _stale in TESTS_TMP_ROOT.iterdir():
        if _stale.is_dir() and time.time() - _stale.stat().st_mtime > 12 * 3600:
            shutil.rmtree(_stale, ignore_errors=True)
    tempfile.tempdir = tempfile.mkdtemp(prefix=f"{os.getpid()}-", dir=TESTS_TMP_ROOT)
    # Le journal des tests reste dans leur dossier : celui de l'application en cours n'est ni rempli ni renommé
    # (sous Windows, un fichier ouvert par le serveur ne peut pas changer de nom).
    LOG_FILE = Path(tempfile.tempdir) / "app.log"

    def _clean_test_folder(folder: str = tempfile.tempdir) -> None:
        import logging

        logging.shutdown()  # ferme le journal des tests avant d'effacer son dossier
        shutil.rmtree(folder, ignore_errors=True)

    atexit.register(_clean_test_folder)
    MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="media-"))
    SOURCE_ARCHIVE_DIR = Path(tempfile.tempdir) / "code-source"  # jamais l'archive préparée pour le vrai site

LOGIN_URL = "/connexion/"
# Demandes d'accès des membres : au plus N par adresse IP et par heure (formulaire public).
ACCESS_REQUEST_LIMIT = int(env_str("ACCESS_REQUEST_LIMIT", "5"))
LOGIN_REDIRECT_URL = "/"
# Formulaire expiré : une page en français qui dit quoi faire, à la place de la page anglaise de Django.
CSRF_FAILURE_VIEW = "core.views_errors.expired_form"
LOGOUT_REDIRECT_URL = "/connexion/"
# Durée de session : une journée de travail au bureau (PAM, sous-bureau, agences) ; un mois sur le terrain
# (coopérative, membre, agent), pour ne pas retaper le mot de passe à chaque passage de réseau (core/signals.py).
SESSION_COOKIE_AGE = 8 * 60 * 60
FIELD_SESSION_DAYS = int(env_str("FIELD_SESSION_DAYS", "30"))
# Le contrôle de santé est appelé depuis le serveur lui-même, en http, sans passer par le relais HTTPS.
SECURE_REDIRECT_EXEMPT = [r"^sante/$"]
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
# HSTS : les navigateurs n'utiliseront plus que HTTPS pour ce site pendant ce nombre de secondes (0 = non envoyé).
SECURE_HSTS_SECONDS = int(env_str("SECURE_HSTS_SECONDS", "0"))
# Étendre HSTS à tous les sous-domaines, ou demander l'inscription dans la liste des navigateurs, engage tout le
# domaine de l'organisation qui héberge : c'est une décision de son service informatique. Les deux remarques
# correspondantes de « check --deploy » sont donc acceptées, pas oubliées.
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)
SECURE_HSTS_PRELOAD = env_bool("SECURE_HSTS_PRELOAD", False)
SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

# Le navigateur ne charge que ce que l'application sert elle-même : aucun script écrit dans une page, aucun site
# extérieur. Un script injecté dans une page ne s'exécute donc pas.
# Les attributs style="…" restent permis (barres de progression, aperçu des courriels).
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
    # « data: » : les petites images écrites dans la feuille de style ; « blob: » : la photo lue sur le téléphone
    # pour la réduire avant l'envoi (static/js/app.js).
    "img-src": [CSP.SELF, "data:", "blob:"],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "manifest-src": [CSP.SELF],
    "worker-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

# --- Langue, fuseau ------------------------------------------------------------
# Le site parle français et anglais (core/language.py) ; le français reste la langue de départ. Les traductions
# anglaises sont dans locale/en/LC_MESSAGES (mises à jour par outils/traductions.py).
LANGUAGE_CODE = "fr"
LANGUAGES = [("fr", "Français"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_COOKIE_AGE = 365 * 24 * 3600
LANGUAGE_COOKIE_SAMESITE = "Lax"
LANGUAGE_COOKIE_HTTPONLY = True
LANGUAGE_COOKIE_SECURE = PUBLIC_URL.startswith("https://")
TIME_ZONE = "Africa/Douala"
USE_I18N = True
USE_TZ = True

# --- Fichiers statiques et médias ----------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
# Noms avec empreinte, fichiers compressés, gardés un an par le navigateur (préparés par collectstatic).
HASHED_STATIC_STORAGE = "core.storage.HashedStaticStorage"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        # Tests et mise au point : fichiers d'origine, sans collectstatic.
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if TESTING or DEBUG
        else HASHED_STATIC_STORAGE
    },
}
# Secours : un fichier absent de staticfiles/ est servi depuis static/ (sans compression ni longue garde).
WHITENOISE_USE_FINDERS = True
MEDIA_URL = "media/"

# Téléversements : images de 5 Mo, Excel et CSV de 2 Mo (contrôlés dans les formulaires)
MAX_IMAGE_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_AUDIO_UPLOAD_BYTES = 5 * 1024 * 1024  # environ cinq minutes de parole en MP3
MAX_VIDEO_UPLOAD_BYTES = 20 * 1024 * 1024  # une à deux minutes de vidéo pour téléphone
MAX_SHEET_UPLOAD_BYTES = 2 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024

# --- Courriels (démonstration : fichiers dans instance/courriels/) --------------
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "Tableau de bord ConvergeFood <no-reply@example.org>")
EMAIL_BACKEND = env_str(
    "EMAIL_BACKEND",
    "digest.mail.FileEmailBackend" if DEMO_MODE else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = env_str("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env_str("EMAIL_PORT", "25"))
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)

# --- Journal ------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "simple": {"format": "{asctime} {levelname} {name} : {message}", "style": "{"},
    },
    "handlers": {
        "file": {  # journal borné : 5 anciens fichiers de 2 Mo au plus, le disque ne se remplit pas
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_FILE),
            "maxBytes": 2 * 1024 * 1024,
            "backupCount": 5,
            "encoding": "utf-8",
            "delay": True,
            "formatter": "simple",
        },
        "console": {"class": "logging.StreamHandler", "formatter": "simple"},
    },
    "root": {"handlers": ["file"], "level": "INFO"},
    "loggers": {
        # En production, les avertissements et les erreurs vont aussi sur la sortie du service
        # (journal de systemd ou de Docker), que l'équipe informatique surveille déjà.
        "django": {"handlers": ["file"] if TESTING or DEMO_MODE else ["file", "console"], "level": "WARNING",
                   "propagate": False},
        "convergefood": {
            "handlers": ["file"] if TESTING else ["file", "console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
