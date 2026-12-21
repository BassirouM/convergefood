"""Le vrai Kobo par HTTP, en deux dialectes.

- KoboToolbox, API v2 : `KOBO_API=kobotoolbox` (réglage par défaut).
- Ona, API v1, la technologie de MoDa au PAM : `KOBO_API=ona`. Écrit d'après l'API publique d'Ona ;
  pas encore essayé sur MoDa.

Les deux clients ont la même interface que le Kobo simulé (`kobo/sources.py`). `normalize` ramène une soumission
d'Ona au format que la plateforme connaît, celui de KoboToolbox.

Une saisie faite dans la plateforme part au format OpenRosa, celui des téléphones (KoboCollect, ODK Collect) :
un fichier XML envoyé à l'adresse de réception des soumissions. Les deux serveurs l'acceptent, et l'ancien envoi
en JSON de KoboToolbox (API v1) a été retiré en 2026.
"""
from __future__ import annotations

import ipaddress
import logging
import re
from dataclasses import dataclass
from http.cookiejar import DefaultCookiePolicy
from urllib.parse import urljoin, urlsplit
from xml.sax.saxutils import escape, quoteattr

import requests
from django.conf import settings
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from kobo.formats import NBSP, STATUS_LABELS, STATUS_UIDS, CheckStep, KoboError, submissions_label, validation_record
from kobo.registry import KoboForm

logger = logging.getLogger("convergefood")

CONNECT_SECONDS, READ_SECONDS = 10, 30
RETRIES = 3  # reprises après une courte panne du serveur ou du réseau
RETRY_STATUSES = (429, 502, 503, 504)
RETRIED_METHODS = frozenset({"GET", "PATCH"})  # jamais un envoi de soumission : il pourrait arriver deux fois
MAX_PAGES = 500
MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024
CHUNK_BYTES = 64 * 1024
DEFAULT_PORTS = {"http": 80, "https": 443}
GROUP_STARTS = ("begin_group", "begin_repeat", "begin group", "begin repeat")
GROUP_ENDS = ("end_group", "end_repeat", "end group", "end repeat")
ONA_REVIEW = {"1": "approved", "2": "not_approved", "3": "on_hold"}
ONA_REVIEW_CODES = {status: code for code, status in ONA_REVIEW.items()}
WRONG_API = f"Réponse inattendue du serveur{NBSP}: vérifiez KOBO_URL et KOBO_API (kobotoolbox ou ona)."
OPENROSA_HEADERS = {"X-OpenRosa-Version": "1.0"}
RECEIVED = (201, 202)  # 202 : soumission déjà reçue sous le même numéro unique ; Kobo ne la garde qu'une fois
XML_NAME = re.compile(r"[A-Za-z_][\w.-]*\Z")
NEUTRAL_ROOT = "data"  # racine quand l'identifiant du formulaire n'est pas un nom XML
SUBMISSION_LABEL = "Envoi des saisies"


@dataclass(frozen=True)
class FormInfo:
    title: str
    submissions: int | None
    questions: frozenset[str]  # chemins des questions : « etat », ou « groupe/etat » dans un groupe


@dataclass(frozen=True)
class FormIdentity:
    """Ce que le serveur exige pour ranger une soumission dans le bon formulaire."""

    id_string: str
    uuid: str  # identifiant unique du formulaire déployé ; vide si le serveur ne le donne pas


def review_record(status: str) -> dict:
    """Une revue d'Ona au format de la plateforme. Ona donne le statut seul : ni le compte, ni la date."""
    return {"uid": STATUS_UIDS[status], "label": STATUS_LABELS[status], "by_whom": ""}


def normalize(payload: dict) -> dict:
    """Ramène une soumission au format de la plateforme. Sans effet sur une soumission de KoboToolbox."""
    status = ONA_REVIEW.get(str(payload.get("_review_status", "")).strip())
    if status and not payload.get("_validation_status"):
        return {**payload, "_validation_status": review_record(status)}
    return payload


def _origin(url: str) -> tuple[str, str, int] | None:
    parts = urlsplit(url)
    if parts.scheme not in DEFAULT_PORTS or not parts.hostname:
        return None
    return parts.scheme, parts.hostname.lower(), parts.port or DEFAULT_PORTS[parts.scheme]


def _session(token: str) -> requests.Session:
    retry = Retry(total=RETRIES, connect=RETRIES, read=RETRIES, status=RETRIES, status_forcelist=RETRY_STATUSES,
                  allowed_methods=RETRIED_METHODS, backoff_factor=settings.KOBO_RETRY_BACKOFF,
                  respect_retry_after_header=False, raise_on_status=False)
    session = requests.Session()
    for scheme in DEFAULT_PORTS:
        session.mount(f"{scheme}://", HTTPAdapter(max_retries=retry))
    session.headers.update({"Authorization": f"Token {token}", "Accept": "application/json"})
    session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))  # aucun cookie gardé : le jeton suffit
    return session


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _parent(host: str) -> str:
    """Le domaine au-dessus d'un nom : « kc.exemple.org » → « exemple.org ». Vide s'il n'en resterait qu'un mot."""
    rest = host.partition(".")[2]
    return rest if "." in rest else ""


def same_site(base: str, target: str) -> bool:
    """Vrai si `target` est sur le serveur de `base` : la même adresse, ou un nom voisin du même domaine
    (KoboToolbox reçoit les soumissions sur « kc.… » et sert son API sur « kf.… »), sans quitter HTTPS.

    C'est un garde-fou contre une adresse restée d'un ancien réglage : les deux valeurs viennent du fichier `.env`."""
    here, there = _origin(base), _origin(target)
    if here is None or there is None:
        return False
    if here == there:
        return True
    (scheme, host, _), (other_scheme, other, _) = here, there
    if scheme == "https" and other_scheme != "https":
        return False
    if host == other:
        return True
    if _is_ip(host) or _is_ip(other):
        return False
    neighbours = _parent(host) != "" and _parent(host) == _parent(other)
    return neighbours or other.endswith(f".{host}") or host.endswith(f".{other}")


def _nest(fields: dict) -> dict:
    """« meta/instanceID » → {"meta": {"instanceID": …}} : les groupes d'une soumission."""
    nested: dict = {}
    for key, value in fields.items():
        node = nested
        parts = key.split("/")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
    return nested


def _elements(node: dict) -> str:
    return "".join(f"<{name}>{_elements(value) if isinstance(value, dict) else escape(str(value))}</{name}>"
                   for name, value in node.items())


def openrosa_xml(identity: FormIdentity, payload: dict) -> bytes:
    """La soumission au format OpenRosa. Les champs que Kobo remplit lui-même (« _id », « _submitted_by »…) n'en font
    pas partie ; l'identifiant unique du formulaire est celui que le serveur vient de donner."""
    fields = {key: value for key, value in payload.items() if not key.startswith("_") and key != "formhub/uuid"}
    if identity.uuid:
        fields = {"formhub/uuid": identity.uuid, **fields}
    root = identity.id_string if XML_NAME.match(identity.id_string) else NEUTRAL_ROOT
    xml = f'<?xml version="1.0" encoding="utf-8"?><{root} id={quoteattr(identity.id_string)}>{_elements(_nest(fields))}</{root}>'
    return xml.encode("utf-8")


def explain(error: Exception, form: KoboForm, writing: bool = False) -> str:
    """Ce qui s'est passé et quoi corriger, pour la page et le journal. Le détail technique va dans le journal du serveur."""
    if isinstance(error, KoboError):
        return str(error)
    if isinstance(error, ValueError) or not isinstance(error, requests.RequestException):
        return WRONG_API  # la réponse n'est pas du JSON (page d'accueil, page de connexion) ou n'a pas la forme attendue
    response = getattr(error, "response", None)
    if response is None:
        return f"Serveur injoignable{NBSP}: vérifiez KOBO_URL et le réseau ({type(error).__name__})."
    code = response.status_code
    if code == 401:
        return f"Jeton refusé (401){NBSP}: vérifiez KOBO_TOKEN."
    if code == 403:
        right = "d'écrire dans" if writing else "de lire"
        return f"Accès refusé (403){NBSP}: le compte du jeton n'a pas le droit {right} ce formulaire."
    if code == 404:
        return f"Formulaire introuvable (404){NBSP}: vérifiez {form.live_setting} et KOBO_URL."
    if code in RETRY_STATUSES or code >= 500:
        return f"Le serveur a répondu {code}{NBSP}: réessayez plus tard."
    return f"Le serveur a refusé la demande ({code})."


class HttpClient:
    """Ce que les deux dialectes ont en commun : jeton, reprises, photos, envoi d'une saisie, test de connexion."""

    mode = "live"
    api = ""

    def __init__(self, url: str, token: str, submission_url: str = ""):
        self.url = url.rstrip("/")
        self.submission_url = submission_url
        self.page_size = settings.KOBO_PAGE_SIZE
        self.session = _session(token)

    def _request(self, method: str, url: str, **options) -> requests.Response:
        response = self.session.request(method, url, timeout=(CONNECT_SECONDS, READ_SECONDS), **options)
        response.raise_for_status()
        return response

    def _json(self, url: str, **options):
        return self._request("GET", url, **options).json()

    def _write(self, method: str, url: str, **options) -> requests.Response:
        """Une écriture ne suit jamais une redirection : elle arriverait changée en lecture, et passerait pour réussie."""
        response = self._request(method, url, allow_redirects=False, **options)
        if 300 <= response.status_code < 400:
            raise KoboError(f"Le serveur renvoie vers une autre adresse ({response.status_code}){NBSP}: vérifiez que "
                            "KOBO_URL commence par https et désigne le bon serveur.")
        return response

    # --- photos ---------------------------------------------------------------------------------------

    def _trusted(self, url: str) -> bool:
        """On ne télécharge, et on n'envoie le jeton, qu'au serveur configuré ou à son adresse d'envoi."""
        target = self.submission_target()
        allowed = {_origin(self.url)} | ({_origin(target)} if target and same_site(self.url, target) else set())
        return _origin(url) is not None and _origin(url) in allowed

    def attachment(self, attachment: dict) -> bytes | None:
        link = str(attachment.get("download_url") or "")
        url = urljoin(f"{self.url}/", link)  # Ona donne l'adresse sans le serveur
        if not link or not self._trusted(url):
            return None
        with self.session.get(url, stream=True, timeout=(CONNECT_SECONDS, READ_SECONDS)) as response:
            response.raise_for_status()
            declared = response.headers.get("Content-Length", "")
            if declared.isdigit() and int(declared) > MAX_ATTACHMENT_BYTES:
                return None
            content = bytearray()
            for chunk in response.iter_content(CHUNK_BYTES):
                content += chunk
                if len(content) > MAX_ATTACHMENT_BYTES:  # taille non annoncée : on s'arrête dès la limite
                    return None
            return bytes(content)

    # --- saisie faite dans la plateforme ----------------------------------------------------------------

    def submission_target(self) -> str:
        return self.submission_url

    def _submission_problem(self) -> str:
        """Pourquoi les saisies ne peuvent pas partir, ou une chaîne vide. Aucune requête."""
        target = self.submission_target()
        if not target:
            return (f"Réglage KOBO_SUBMISSION_URL absent{NBSP}: donnez l'adresse où votre serveur Kobo reçoit les "
                    "soumissions (elle finit par /submission).")
        if not same_site(self.url, target):
            return (f"KOBO_SUBMISSION_URL ({target}) n'est pas sur le serveur de KOBO_URL{NBSP}: ni la saisie ni le "
                    "jeton n'y sont envoyés. Corrigez ce réglage.")
        return ""

    def form_identity(self, form: KoboForm) -> FormIdentity:
        raise NotImplementedError

    def submit(self, form: KoboForm, payload: dict, attachments=()) -> None:
        """Envoie une saisie. Jamais rejouée d'office : une saisie rejouée sous un autre numéro arriverait deux fois.
        Une photo voyage avec elle, comme depuis un téléphone : `attachments` liste (nom du fichier, contenu, type),
        et la réponse à la question porte ce nom de fichier."""
        problem = self._submission_problem()
        if problem:
            raise KoboError(problem)
        xml = openrosa_xml(self.form_identity(form), payload)
        files = {"xml_submission_file": ("soumission.xml", xml, "text/xml"),
                 **{name: (name, content, mimetype) for name, content, mimetype in attachments}}
        try:
            response = self._write("POST", self.submission_target(), headers=OPENROSA_HEADERS, files=files)
        except requests.HTTPError as error:
            logger.warning("Kobo a refusé une saisie (%s) : %s", error.response.status_code, error.response.text[:300])
            if error.response.status_code == 404:
                raise KoboError(f"Adresse d'envoi ou formulaire introuvable (404){NBSP}: vérifiez KOBO_SUBMISSION_URL "
                                f"et {form.live_setting}.") from error
            raise
        if response.status_code not in RECEIVED:
            raise KoboError(f"Le serveur n'a pas accusé réception de la saisie ({response.status_code}){NBSP}: "
                            "vérifiez KOBO_SUBMISSION_URL.")

    def delete_submission(self, form: KoboForm, kobo_id: int) -> None:
        """Supprime une soumission dans Kobo. Sert à retirer les soumissions d'un essai de liaison, rien d'autre."""
        raise NotImplementedError

    # --- test de connexion ----------------------------------------------------------------------------------

    def form_info(self, form: KoboForm) -> FormInfo:
        raise NotImplementedError

    def check(self, forms: list[KoboForm]) -> list[CheckStep]:
        """Lit la description de chaque formulaire, puis dit où partiront les saisies. Ne modifie rien."""
        problem = self._submission_problem()
        ready = f"Les saisies faites dans la plateforme partent vers {self.submission_target()}"
        return [*(self._check_form(form) for form in forms), CheckStep(SUBMISSION_LABEL, not problem, problem or ready)]

    def _check_form(self, form: KoboForm) -> CheckStep:
        if not form.live_uid:
            return CheckStep(form.title, False, f"Réglage {form.live_setting} absent{NBSP}: donnez l'identifiant du formulaire.")
        try:
            info = self.form_info(form)
        except (requests.RequestException, KoboError, ValueError, KeyError, TypeError, AttributeError) as error:
            return CheckStep(form.title, False, explain(error, form))
        count = submissions_label(info.submissions)
        missing = [name for name in form.fields if name not in info.questions] if info.questions else []
        if missing:
            asked = deposited_questions(form)
            missing = [name for name in missing if name in asked]
        if missing:
            return CheckStep(form.title, False, f"Formulaire trouvé («{NBSP}{info.title}{NBSP}», {count}), mais ces questions "
                             f"manquent ou sont dans un groupe{NBSP}: {', '.join(missing)}.")
        checked = "questions attendues présentes" if info.questions else "questions non vérifiées"
        return CheckStep(form.title, True, f"Formulaire «{NBSP}{info.title}{NBSP}»{NBSP}: {count}, {checked}.")


def deposited_questions(form: KoboForm) -> set[str]:
    """Les questions du formulaire tel que la plateforme le dépose aujourd'hui. Une question à choix sans aucune réponse
    possible n'y est pas, Kobo refuserait le formulaire : les messages SBCC, tant qu'aucun n'est publié."""
    if not form.xlsform:
        return set(form.fields)
    from kobo import xlsform  # lit la base : seulement quand une question manque

    return {question.name for question in xlsform.definition(form).questions}


class KoboToolboxClient(HttpClient):
    """KoboToolbox, API v2."""

    api = "kobotoolbox"

    def _asset(self, form: KoboForm) -> str:
        return f"{self.url}/api/v2/assets/{form.asset_uid}"

    def _own(self, link) -> str | None:
        """L'adresse de la page suivante, ramenée au serveur configuré : derrière un relais mal réglé, Kobo la
        donne parfois en http ou sous un autre nom."""
        if not link:
            return None
        base, parts = urlsplit(self.url), urlsplit(str(link))
        return f"{base.scheme}://{base.netloc}{parts.path}" + (f"?{parts.query}" if parts.query else "")

    def fetch_all(self, form: KoboForm) -> list[dict]:
        url: str | None = f"{self._asset(form)}/data/"
        params: dict | None = {"format": "json", "limit": self.page_size}
        results: list[dict] = []
        seen: set[str] = set()
        while url and url not in seen and len(seen) < MAX_PAGES:
            seen.add(url)
            data = self._json(url, params=params)
            if not isinstance(data, dict):
                raise KoboError(WRONG_API)
            results.extend(data.get("results", []))
            url, params = self._own(data.get("next")), None
        return results

    def set_validation_status(self, form: KoboForm, kobo_id: int, status: str, by_whom: str) -> dict:
        response = self._write("PATCH", f"{self._asset(form)}/data/{kobo_id}/validation_status/",
                               json={"validation_status.uid": STATUS_UIDS[status]})
        data = response.json() if response.content else {}
        return data if isinstance(data, dict) and data.get("uid") else validation_record(status, by_whom)

    def delete_submission(self, form: KoboForm, kobo_id: int) -> None:
        self._write("DELETE", f"{self._asset(form)}/data/{kobo_id}/")

    def _described(self, form: KoboForm) -> dict:
        data = self._json(f"{self._asset(form)}/", params={"format": "json"})
        if not isinstance(data, dict):
            raise KoboError(WRONG_API)
        return data

    def form_identity(self, form: KoboForm) -> FormIdentity:
        """Dans KoboToolbox, le nom d'un formulaire déployé est son identifiant (uid)."""
        return FormIdentity(form.asset_uid, str(self._described(form).get("deployment__uuid") or ""))

    def form_info(self, form: KoboForm) -> FormInfo:
        data = self._described(form)
        questions, groups = set(), []
        for row in (data.get("content") or {}).get("survey") or []:
            name, kind = row.get("name") or row.get("$autoname") or "", str(row.get("type", ""))
            if kind in GROUP_STARTS:
                groups.append(name)
            elif kind in GROUP_ENDS:
                groups = groups[:-1]
            elif name:
                questions.add("/".join([*groups, name]))
        return FormInfo(str(data["name"]), data.get("deployment__submission_count"), frozenset(questions))


class OnaClient(HttpClient):
    """Ona, API v1 (MoDa au PAM). L'identifiant d'un formulaire est son numéro."""

    api = "ona"

    def submission_target(self) -> str:
        return self.submission_url or f"{self.url}/api/v1/submissions"

    def _page(self, form: KoboForm, page: int) -> list | None:
        """Une page de soumissions ; None après la dernière (le serveur répond 404)."""
        try:
            rows = self._json(f"{self.url}/api/v1/data/{form.asset_uid}", params={"page": page, "page_size": self.page_size})
        except requests.HTTPError as error:
            if page > 1 and error.response is not None and error.response.status_code == 404:
                return None
            raise
        rows = rows.get("results") if isinstance(rows, dict) else rows
        if not isinstance(rows, list):
            raise KoboError(WRONG_API)
        return rows

    def fetch_all(self, form: KoboForm) -> list[dict]:
        results: list[dict] = []
        seen: set = set()
        for page in range(1, MAX_PAGES + 1):
            rows = self._page(form, page)
            fresh = [row for row in rows or [] if isinstance(row, dict) and row.get("_id") not in seen]
            seen.update(row.get("_id") for row in fresh)
            results.extend(normalize(row) for row in fresh)
            # Dernière page : incomplète, vide, ou sans rien de nouveau (serveur qui ignore la pagination).
            if not rows or len(rows) < self.page_size or not fresh:
                break
        return results

    def set_validation_status(self, form: KoboForm, kobo_id: int, status: str, by_whom: str) -> dict:
        note = f"Statut donné dans la plateforme ConvergeFood par {by_whom}."
        self._write("POST", f"{self.url}/api/v1/submissionreview",
                    json={"instance": kobo_id, "status": ONA_REVIEW_CODES[status], "note": note})
        return review_record(status)  # ce que la prochaine lecture donnera : elle ne signalera pas de changement

    def delete_submission(self, form: KoboForm, kobo_id: int) -> None:
        self._write("DELETE", f"{self.url}/api/v1/data/{form.asset_uid}/{kobo_id}")

    def _described(self, form: KoboForm) -> dict:
        data = self._json(f"{self.url}/api/v1/forms/{form.asset_uid}")
        if not isinstance(data, dict):
            raise KoboError(WRONG_API)
        return data

    def form_identity(self, form: KoboForm) -> FormIdentity:
        data = self._described(form)
        return FormIdentity(str(data.get("id_string") or form.id_string), str(data.get("uuid") or ""))

    def form_info(self, form: KoboForm) -> FormInfo:
        base = f"{self.url}/api/v1/forms/{form.asset_uid}"
        data = self._described(form)
        questions: set[str] = set()

        def collect(children, path: tuple[str, ...]) -> None:
            for child in children or []:
                name = str(child.get("name", ""))
                if child.get("children") and child.get("type") in ("group", "repeat"):
                    collect(child["children"], (*path, name))
                elif name:
                    questions.add("/".join([*path, name]))

        collect(self._json(f"{base}/form.json").get("children"), ())
        return FormInfo(str(data["title"]), data.get("num_of_submissions"), frozenset(questions))


CLIENTS = {client.api: client for client in (KoboToolboxClient, OnaClient)}
