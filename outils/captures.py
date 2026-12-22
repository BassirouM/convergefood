"""Captures d'écran de chaque page, pour la relecture visuelle et les documents de démonstration.

    .venv\\Scripts\\python.exe outils\\captures.py             toutes les pages
    .venv\\Scripts\\python.exe outils\\captures.py prix coop   seulement les captures dont le nom contient ces mots

Le script démarre waitress sur le port 8765, ouvre une session par connexion rapide pour chaque profil, capture
chaque page à 1440 x 900 (ordinateur) et 390 x 844 (téléphone) dans docs/captures/, signale les pages qui ne
répondent pas 200, qui débordent en largeur ou qui écrivent une erreur dans la console, puis arrête le serveur.
Le navigateur de Playwright est cherché dans .venv (PLAYWRIGHT_BROWSERS_PATH=0) ; pour l'y installer :
    set PLAYWRIGHT_BROWSERS_PATH=0
    .venv\\Scripts\\python.exe -m playwright install chromium --only-shell
"""
from __future__ import annotations

import io
import os
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", "0")  # navigateur rangé dans .venv, rien ailleurs sur l'ordinateur

from PIL import Image  # noqa: E402
from playwright.sync_api import BrowserContext, sync_playwright  # noqa: E402

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "docs" / "captures"
HOST, PORT = "127.0.0.1", 8765
ROOT = f"http://{HOST}:{PORT}"
PHONE = "telephone"
SIZES = {"ordinateur": (1440, 900), PHONE: (390, 844)}
START_SECONDS = 30
PALETTE_COLORS = 256  # captures plus légères ; l'interface n'a que des aplats
SAVE_TRIES, SAVE_PAUSE = 5, 1.0  # Windows garde parfois une image ouverte un instant (aperçu, antivirus) : on réessaie

# Contraste des textes (WCAG AA : 4,5:1, ou 3:1 pour un grand texte) après ouverture de tous les <details> (menus,
# volets) : un texte blanc sur le fond blanc d'un menu ouvert, par exemple, est signalé. Le fond retenu est le premier
# fond opaque des parents ; un texte posé sur une image, ou dessiné en SVG, n'est pas contrôlé.
CONTRAST_CHECK = r"""() => {
    const rgb = value => {
        const match = value.match(/rgba?\(([^)]+)\)/);
        if (!match) return null;
        const parts = match[1].split(/[ ,\/]+/).filter(Boolean).map(Number);
        return {r: parts[0], g: parts[1], b: parts[2], a: parts.length > 3 ? parts[3] : 1};
    };
    const luminance = color => {
        const channel = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
        return 0.2126 * channel(color.r) + 0.7152 * channel(color.g) + 0.0722 * channel(color.b);
    };
    const background = element => {
        for (let node = element; node; node = node.parentElement) {
            const style = getComputedStyle(node);
            if (style.backgroundImage !== 'none') return null;
            const color = rgb(style.backgroundColor);
            if (color && color.a >= 0.5) return color;
        }
        return {r: 255, g: 255, b: 255, a: 1};
    };
    document.querySelectorAll('details').forEach(details => { details.open = true; });
    const found = [];
    const seen = new Set();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
        const text = walker.currentNode.textContent.trim();
        const element = walker.currentNode.parentElement;
        if (!text || !element || seen.has(element) || element.closest('svg')) continue;
        seen.add(element);
        const style = getComputedStyle(element);
        const box = element.getBoundingClientRect();
        if (style.visibility === 'hidden' || box.width < 2 || box.height < 2 || Number(style.opacity) === 0) continue;
        const front = rgb(style.color);
        const back = background(element);
        if (!front || !back) continue;
        const light = Math.max(luminance(front), luminance(back));
        const dark = Math.min(luminance(front), luminance(back));
        const ratio = (light + 0.05) / (dark + 0.05);
        const size = parseFloat(style.fontSize);
        const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
        if (ratio < (large ? 3 : 4.5)) found.push(`« ${text.slice(0, 28)} » ${ratio.toFixed(1)}:1`);
    }
    return found.slice(0, 6).join(' ; ');
}"""

# Mise en page : un élément ou un texte qui sort de son cadre (ou de l'écran), un contenu coupé par un cadre qui
# masque ce qui dépasse, deux textes qui se chevauchent. Un contenu placé dans un cadre qui défile (tableau sur
# téléphone, filtres) n'est pas un débordement. Les menus fermés ne comptent pas ; un élément sorti exprès de
# l'écran par la gauche (lien d'évitement, piège à robots) non plus.
LAYOUT_CHECK = r"""() => {
    const TOL = 1;
    const vw = document.documentElement.clientWidth;
    const cache = new Map();
    const st = el => { let s = cache.get(el); if (!s) { s = getComputedStyle(el); cache.set(el, s); } return s; };
    const scrollsX = el => /(auto|scroll)/.test(st(el).overflowX);
    const clipsX = el => /(hidden|clip)/.test(st(el).overflowX);
    const clipsY = el => /(hidden|clip)/.test(st(el).overflowY);
    const scrollsY = el => /(auto|scroll)/.test(st(el).overflowY);
    const positioned = el => /(absolute|fixed)/.test(st(el).position);
    const boxy = el => !/^(inline|contents)$/.test(st(el).display);
    const containerOf = el => { let n = el.parentElement; while (n && !boxy(n)) n = n.parentElement; return n; };
    const top = el => el === document.body || el === document.documentElement;
    const scrollsBetween = (el, upTo) => {
        for (let n = el.parentElement; n; n = n.parentElement) { if (scrollsX(n)) return true; if (n === upTo) break; }
        return false;
    };
    const inScroller = el => { for (let n = el.parentElement; n && !top(n); n = n.parentElement) if (scrollsX(n)) return true; return false; };
    const layer = el => { for (let n = el; n && !top(n); n = n.parentElement) if (/(absolute|fixed|sticky)/.test(st(n).position)) return n; return document.body; };
    const name = el => {
        const parts = [];
        for (let n = el, i = 0; n && !top(n) && i < 3; n = n.parentElement, i++) {
            const cls = (n.getAttribute('class') || '').trim().split(/\s+/).filter(Boolean).slice(0, 2);
            parts.unshift(n.tagName.toLowerCase() + (cls.length ? '.' + cls.join('.') : ''));
        }
        const text = (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 30);
        return parts.join(' > ') + (text ? ` « ${text} »` : '');
    };
    const found = new Set();
    const flagged = new Set();
    const folded = el => {  // dans un volet fermé (hors de son résumé) : Chromium le mesure, mais rien ne s'affiche
        const d = el.closest('details:not([open])');
        if (!d || d === el) return false;
        const summary = d.querySelector(':scope > summary');
        return !(summary && summary.contains(el));
    };
    const skipTag = el => /^(script|style|template|option|title|noscript)$/i.test(el.tagName) || (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') || folded(el);
    for (const el of document.body.querySelectorAll('*')) {
        if (skipTag(el)) continue;
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2 || r.right <= 0) continue;
        if (!inScroller(el) && (r.right > vw + TOL || r.left < -TOL)) {
            found.add(`sort de l'écran : ${name(el)} (${Math.round(r.left)} à ${Math.round(r.right)} px pour ${vw} px)`);
            flagged.add(el);
            continue;
        }
        if (positioned(el)) continue;
        const box = containerOf(el);
        if (!box || top(box) || flagged.has(box)) continue;
        const b = box.getBoundingClientRect();
        const wide = (r.right > b.right + TOL || r.left < b.left - TOL) && !scrollsBetween(el, box);
        const tall = r.bottom > b.bottom + TOL && !scrollsY(box);
        if (wide || tall) {
            const cut = (wide && clipsX(box)) || (tall && clipsY(box));
            const how = cut ? 'coupé par son cadre' : 'dépasse de son cadre';
            const size = wide ? `${Math.round(r.width)} px dans ${Math.round(b.width)} px` : `${Math.round(r.bottom - b.bottom)} px en bas`;
            found.add(`${how} : ${name(el)} (${size}, cadre ${name(box).split(' « ')[0]})`);
            flagged.add(el);
        }
    }
    const texts = new Map();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
        const node = walker.currentNode;
        const el = node.parentElement;
        if (!el || !node.textContent.trim() || skipTag(el) || el.closest('svg')) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        const rects = Array.from(range.getClientRects()).filter(q => q.width > 1 && q.height > 1);
        if (!rects.length) continue;
        const u = rects.reduce((a, q) => ({left: Math.min(a.left, q.left), right: Math.max(a.right, q.right),
                                           top: Math.min(a.top, q.top), bottom: Math.max(a.bottom, q.bottom)}),
                               {left: Infinity, right: -Infinity, top: Infinity, bottom: -Infinity});
        const block = boxy(el) ? el : containerOf(el);
        if (block && !top(block) && !flagged.has(block)) {
            const b = block.getBoundingClientRect();
            if (b.width < 2 || b.height < 2) continue;  // texte réservé aux lecteurs d'écran
            if ((u.right > b.right + TOL || u.left < b.left - TOL) && !scrollsX(block) && !scrollsBetween(el, block)) {
                found.add(`texte ${clipsX(block) ? 'coupé' : 'qui dépasse'} : ${name(el)} (${Math.round(u.right - u.left)} px dans ${Math.round(b.width)} px)`);
            }
        }
        const prev = texts.get(el);
        texts.set(el, prev ? {left: Math.min(prev.left, u.left), right: Math.max(prev.right, u.right),
                              top: Math.min(prev.top, u.top), bottom: Math.max(prev.bottom, u.bottom)} : u);
    }
    for (const t of document.querySelectorAll('svg text')) {
        const q = t.getBoundingClientRect();
        const pad = q.height * 0.2;  // la boîte d'un texte SVG compte la place des accents et des jambages
        if (q.width > 1 && q.height > 1) texts.set(t, {left: q.left, right: q.right, top: q.top + pad, bottom: q.bottom - pad});
    }
    const boxes = Array.from(texts, ([el, u]) => ({el, u, layer: layer(el), svg: el.closest('svg')}))
        .sort((p, q) => p.u.top - q.u.top);
    for (let i = 0; i < boxes.length; i++) {
        const p = boxes[i];
        for (let j = i + 1; j < boxes.length && boxes[j].u.top < p.u.bottom; j++) {
            const q = boxes[j];
            if (p.layer !== q.layer || p.svg !== q.svg || p.el.contains(q.el) || q.el.contains(p.el)) continue;
            const w = Math.min(p.u.right, q.u.right) - Math.max(p.u.left, q.u.left);
            const h = Math.min(p.u.bottom, q.u.bottom) - Math.max(p.u.top, q.u.top);
            if (w > 2 && h > 2) found.add(`textes superposés : ${name(p.el)} / ${name(q.el)}`);
        }
    }
    if (document.documentElement.scrollWidth > vw) found.add(`page plus large que l'écran : ${document.documentElement.scrollWidth} px pour ${vw} px`);
    return Array.from(found).slice(0, 12);
}"""

TEAM, AGENT, AGENCY, ADMIN = "suivi.maroua", "agent.b", "agence.fao", "admin"
COOP, MEMBER, AGENCY_ADMIN = "coop.esp", "membre.esp", "admin.fao"


@dataclass(frozen=True)
class Shot:
    name: str
    profile: str  # "" : sans compte
    path: str
    language: str = ""  # "en" : la page en anglais, choisie comme avec le bouton « English »


SHOTS = (
    Shot("connexion", "", "/connexion/"),
    Shot("connexion-anglais", "", "/connexion/", language="en"),
    Shot("a-propos", "", "/a-propos/"),
    Shot("code", "", "/code/"),
    Shot("demander-un-acces", "", "/demander-un-acces/"),
    Shot("hors-ligne", "", "/hors-ligne/"),
    Shot("accueil", TEAM, "/"),
    Shot("modules", TEAM, "/modules/"),
    Shot("tableau-de-bord", TEAM, "/tableau-de-bord/"),
    Shot("plans", TEAM, "/plans/"),
    Shot("plan-espoir", TEAM, "/plans/ESP/"),
    Shot("engagement-esp-07", TEAM, "/engagements/ESP-07/"),
    Shot("retards", TEAM, "/retards/"),
    Shot("cooperative-espoir", TEAM, "/cooperatives/ESP/"),
    Shot("profil-cooperative", TEAM, "/cooperatives/ESP/profil/"),
    Shot("maturite-ajouter", TEAM, "/cooperatives/ESP/maturite/ajouter/"),
    Shot("fiche-corriger", TEAM, "/cooperatives/LUM/fiche/corriger/"),
    Shot("diagnostic-corriger", TEAM, "/cooperatives/ESP/diagnostic/corriger/"),
    Shot("ressources-coordination", TEAM, "/ressources/"),
    Shot("alertes", TEAM, "/alertes/"),
    Shot("stocks", TEAM, "/stocks/"),
    Shot("stock-avenir", TEAM, "/stocks/AVE/"),
    Shot("fiche-de-stock", TEAM, "/stocks/AVE/riz_paddy/fiche/"),
    Shot("prix", TEAM, "/prix/"),
    Shot("prix-oignon", TEAM, "/prix/oignon/"),
    Shot("sbcc", TEAM, "/sbcc/"),
    Shot("messages-sbcc", TEAM, "/sbcc/messages/"),
    Shot("conseils", TEAM, "/sbcc/conseils/"),
    Shot("mises-a-jour", TEAM, "/mises-a-jour/"),
    Shot("synchronisation", TEAM, "/synchronisation/"),
    Shot("validation-kobo", TEAM, "/kobo/validation/"),
    Shot("import", TEAM, "/import/"),
    Shot("import-fiches", TEAM, "/import/fiches/"),
    Shot("courriels", TEAM, "/demo/courriels/"),
    Shot("partager", TEAM, "/partager/"),
    Shot("acces", ADMIN, "/acces/"),
    Shot("compte-ajouter-admin", ADMIN, "/acces/ajouter/"),
    Shot("journal-acces-admin", ADMIN, "/acces/journal/"),
    Shot("sauvegarde-admin", ADMIN, "/sauvegarde/"),
    Shot("declarations-pam", TEAM, "/declarations/"),
    Shot("contenus", TEAM, "/sbcc/contenus/"),
    Shot("seance-ajouter-equipe", TEAM, "/sbcc/ajouter/"),
    Shot("prix-saisir", TEAM, "/prix/saisir/"),
    Shot("reinitialiser", TEAM, "/demo/reinitialiser/"),
    Shot("agence-accueil", AGENCY, "/"),
    Shot("agence-message-ajouter", AGENCY_ADMIN, "/sbcc/messages/ajouter/"),
    Shot("agence-conseil-ajouter", AGENCY_ADMIN, "/sbcc/conseils/ajouter/"),
    Shot("simulation-kobo", TEAM, "/kobo/simulation/"),
    Shot("agent-accueil", AGENT, "/"),
    Shot("declarations", AGENT, "/declarations/"),
    Shot("agence-tableau-de-bord", AGENCY, "/tableau-de-bord/"),
    Shot("agence-tableau-de-bord-anglais", AGENCY, "/tableau-de-bord/", language="en"),
    Shot("ressources", AGENCY, "/ressources/"),
    Shot("agence-profil", AGENCY, "/cooperatives/ESP/profil/"),
    Shot("ressource-ajouter", AGENCY_ADMIN, "/ressources/ajouter/"),
    Shot("coop-accueil", COOP, "/ma-cooperative/"),
    Shot("coop-accueil-anglais", COOP, "/ma-cooperative/", language="en"),
    Shot("coop-tableau-de-bord", COOP, "/tableau-de-bord/"),
    Shot("coop-mon-plan", COOP, "/ma-cooperative/plan/"),
    Shot("coop-stock", COOP, "/ma-cooperative/stock/"),
    Shot("coop-prix", COOP, "/ma-cooperative/prix/"),
    Shot("coop-conseils", COOP, "/ma-cooperative/conseils/"),
    Shot("coop-alertes", COOP, "/ma-cooperative/alertes/"),
    Shot("coop-plus", COOP, "/ma-cooperative/plus/"),
    Shot("envoi-garde", COOP, "/hors-ligne/envoi-garde/"),
    Shot("coop-documents", COOP, "/ma-cooperative/documents/"),
    Shot("coop-fiche", COOP, "/ma-cooperative/fiche/"),
    Shot("coop-profil", COOP, "/ma-cooperative/profil/"),
    Shot("coop-engagement", COOP, "/engagements/ESP-06/"),
    Shot("declarer", COOP, "/engagements/ESP-06/declarer/"),
    Shot("declaration-en-attente-coop", COOP, "/engagements/ESP-07/"),
    Shot("coop-entree", COOP, "/stocks/ESP/entree/ajouter/"),
    Shot("coop-sortie", COOP, "/stocks/ESP/sortie/ajouter/"),
    Shot("document-ajouter-coop", COOP, "/ma-cooperative/documents/ajouter/"),
    Shot("membres-coop", COOP, "/acces/"),
    Shot("membre-ajouter-coop", COOP, "/acces/ajouter/"),
    Shot("membre-accueil", MEMBER, "/ma-cooperative/"),
)


def say(text: str) -> None:
    print(text, flush=True)


def port_in_use() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, PORT)) == 0


def start_server(python: str, quick_login: bool = True) -> subprocess.Popen:
    """Sans connexion rapide, les pages ouvertes sans compte sont celles d'un site en ligne."""
    env = {**os.environ, "DEMO_QUICK_LOGIN": "true" if quick_login else "false"}
    for command in (["migrate", "--noinput"], ["collectstatic", "--noinput"], ["demo_setup", "--si-vide"]):
        subprocess.run([python, "manage.py", *command], cwd=BASE_DIR, check=True, stdout=subprocess.DEVNULL, env=env)
    server = subprocess.Popen([python, "-m", "waitress", f"--listen={HOST}:{PORT}", "convergefood.wsgi:application"],
                              cwd=BASE_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    deadline = time.monotonic() + START_SECONDS
    while time.monotonic() < deadline and server.poll() is None:
        if port_in_use():
            return server
        time.sleep(0.5)
    server.kill()
    raise RuntimeError("le serveur de captures n'a pas démarré")


def log_in(context: BrowserContext, username: str) -> None:
    """Connexion rapide de démonstration : même formulaire que les boutons de la page de connexion."""
    page = context.new_page()
    page.goto(f"{ROOT}/connexion/")
    token = next(cookie.get("value", "") for cookie in context.cookies() if cookie.get("name") == "csrftoken")
    response = context.request.post(f"{ROOT}/demo/connexion-rapide/{username}/",
                                    form={"csrfmiddlewaretoken": token}, max_redirects=0)
    page.close()
    if response.status not in (301, 302, 303):
        raise RuntimeError(f"connexion rapide refusée pour {username} ({response.status})")


def choose_language(context: BrowserContext, language: str) -> None:
    """Comme le bouton « Français / English » : le témoin du navigateur et, pour un compte connecté, son profil."""
    token = next((cookie.get("value", "") for cookie in context.cookies() if cookie.get("name") == "csrftoken"), "")
    if not token:
        page = context.new_page()
        page.goto(f"{ROOT}/connexion/")
        page.close()
        token = next(cookie.get("value", "") for cookie in context.cookies() if cookie.get("name") == "csrftoken")
    response = context.request.post(f"{ROOT}/langue/", form={"csrfmiddlewaretoken": token, "langue": language,
                                                             "suivant": "/"}, max_redirects=0)
    if response.status not in (301, 302, 303):
        raise RuntimeError(f"choix de la langue refusé ({response.status})")


def save(png: bytes, target: Path) -> None:
    image = Image.open(io.BytesIO(png)).convert("RGB").quantize(colors=PALETTE_COLORS, dither=Image.Dither.NONE)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    for attempt in range(1, SAVE_TRIES + 1):
        try:
            target.write_bytes(buffer.getvalue())
            return
        except OSError:
            if attempt == SAVE_TRIES:
                raise
            time.sleep(SAVE_PAUSE)


def capture(context: BrowserContext, shot: Shot, size_name: str) -> list[str]:
    """Capture une page ; renvoie les problèmes vus (statut, débordement, erreurs de console)."""
    page = context.new_page()
    errors: list[str] = []
    page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)
    if shot.language:
        choose_language(context, shot.language)
    response = page.goto(f"{ROOT}{shot.path}", wait_until="networkidle")
    problems = []
    if response is None or response.status != 200:
        problems.append(f"statut {response.status if response else 'aucun'}")
    scroll_width, client_width = page.evaluate(
        "() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]")
    if scroll_width > client_width:
        problems.append(f"déborde : {scroll_width} px pour {client_width} px")
    # Une carte dans une grille n'a pas de marge haute : la grille a déjà son écart (sinon, cartes décalées).
    shifted = page.evaluate("""() => Array.from(document.querySelectorAll('.card + .card')).filter(card => {
        const parent = getComputedStyle(card.parentElement).display;
        return /grid|flex/.test(parent) && parseFloat(getComputedStyle(card).marginTop) > 0;
    }).map(card => card.parentElement.className).join(', ')""")
    if shifted:
        problems.append(f"carte décalée dans : {shifted}")
    problems.extend(f"console : {text[:120]}" for text in errors)
    # Téléphone : un écran, comme sur l'appareil (en pleine page, la barre d'onglets fixe tomberait au milieu).
    save(page.screenshot(full_page=size_name != PHONE), OUT_DIR / f"{shot.name}-{size_name}.png")
    if shot.language:
        choose_language(context, "fr")  # retour au français, pour les captures suivantes et pour le compte
    # Après la capture : menus et volets ouverts, chaque texte visible doit se lire sur son fond.
    unreadable = page.evaluate(CONTRAST_CHECK)
    if unreadable:
        problems.append(f"texte peu lisible : {unreadable}")
    page.close()
    return problems


def run(words: list[str]) -> int:
    shots = [shot for shot in SHOTS if not words or any(word in shot.name for word in words)]
    if not shots:
        say("Aucune capture ne correspond à ces mots.")
        return 1
    if port_in_use():
        say(f"Le port {PORT} est déjà utilisé : arrêtez l'autre serveur, puis relancez.")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failures = 0
    # Les pages sans compte d'abord, sans connexion rapide : comme sur un site en ligne. Puis les autres.
    for public in (True, False):
        group = [shot for shot in shots if (not shot.profile) == public]
        if group:
            failures += capture_group(group, quick_login=not public)
    say(f"{len(shots) * len(SIZES)} captures dans docs/captures, {failures} à revoir.")
    return 1 if failures else 0


def capture_group(shots: list[Shot], quick_login: bool) -> int:
    server = start_server(sys.executable, quick_login=quick_login)
    failures = 0
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=["--lang=fr-FR"])  # dates des champs au format français
            for size_name, (width, height) in SIZES.items():
                for profile in dict.fromkeys(shot.profile for shot in shots):
                    context = browser.new_context(viewport={"width": width, "height": height}, locale="fr-FR")
                    if profile:
                        log_in(context, profile)
                    for shot in (item for item in shots if item.profile == profile):
                        problems = capture(context, shot, size_name)
                        failures += bool(problems)
                        say(f"{'ok ' if not problems else 'À VOIR'}  {shot.name}-{size_name}"
                            + (f"  ({' ; '.join(problems)})" if problems else ""))
                    context.close()
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
    deadline = time.monotonic() + 10  # le port se libère un peu après l'arrêt
    while port_in_use() and time.monotonic() < deadline:
        time.sleep(0.5)
    return failures


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
