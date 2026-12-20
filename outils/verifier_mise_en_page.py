"""Contrôle de la mise en page de toutes les pages, de 320 à 1440 px de large.

    .venv\\Scripts\\python.exe outils\\verifier_mise_en_page.py                     toutes les pages, 8 largeurs
    .venv\\Scripts\\python.exe outils\\verifier_mise_en_page.py stock prix          pages dont le nom contient ces mots
    .venv\\Scripts\\python.exe outils\\verifier_mise_en_page.py --largeurs 800,390  seulement ces largeurs

Pour chaque page et chaque largeur, le script signale : un élément ou un texte qui sort de son cadre ou de l'écran,
un contenu coupé par son cadre, deux textes superposés, un texte trop pâle pour son fond. Il démarre son propre
serveur (port 8765, comme outils/captures.py), garde une capture de chaque page à revoir dans
instance/mise_en_page/, puis arrête le serveur. Code de sortie 1 s'il reste une page à revoir.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from playwright.sync_api import sync_playwright  # noqa: E402

from outils.captures import (ADMIN, AGENCY, AGENT, BASE_DIR, COOP, CONTRAST_CHECK, LAYOUT_CHECK, MEMBER, ROOT,  # noqa: E402
                             SHOTS, TEAM, Shot, log_in, port_in_use, say, start_server)

WIDTHS = (320, 360, 390, 768, 800, 1024, 1280, 1440)
PHONE_MAX = 767
OUT_DIR = BASE_DIR / "instance" / "mise_en_page"

# Pages sans capture dans la documentation : formulaires, erreurs, pages secondaires.
EXTRA = (
    Shot("demander-un-acces", "", "/demander-un-acces/"),
    Shot("hors-ligne", "", "/hors-ligne/"),
    Shot("code", "", "/code/"),
    Shot("code-par-courriel", "", "/code/par-courriel/"),
    Shot("introuvable", "", "/page-qui-n-existe-pas/"),
    Shot("acces-en-attente", "demande.esp", "/acces-en-attente/"),
    Shot("mot-de-passe", TEAM, "/mot-de-passe/"),
    Shot("comptes-demo", TEAM, "/demo/comptes/"),
    Shot("reinitialiser", TEAM, "/demo/reinitialiser/"),
    Shot("prix-saisir", TEAM, "/prix/saisir/"),
    Shot("prix-importer", TEAM, "/prix/importer/"),
    Shot("prix-mais", TEAM, "/prix/mais/"),
    Shot("visites-espoir", TEAM, "/plans/ESP/visites/"),
    Shot("engagement-esp-04", TEAM, "/engagements/ESP-04/"),
    Shot("sbcc-espoir", TEAM, "/sbcc/ESP/"),
    Shot("stock-espoir", TEAM, "/stocks/ESP/"),
    Shot("fiche-riz-blanc-espoir", TEAM, "/stocks/ESP/riz_blanc/fiche/"),
    Shot("document-ajouter-equipe", TEAM, "/cooperatives/ESP/documents/ajouter/"),
    Shot("introuvable-connecte", TEAM, "/page-qui-n-existe-pas/"),
    Shot("seance-ajouter", AGENT, "/sbcc/ajouter/"),
    Shot("entree-ajouter", AGENT, "/stocks/ESP/entree/ajouter/"),
    Shot("sortie-ajouter", AGENT, "/stocks/ESP/sortie/ajouter/"),
    Shot("interdit", AGENT, "/acces/"),
    Shot("agent-accueil", AGENT, "/"),
    Shot("document-ajouter-coop", COOP, "/ma-cooperative/documents/ajouter/"),
    Shot("membres-coop", COOP, "/acces/"),
    Shot("membre-ajouter-coop", COOP, "/acces/ajouter/"),
    Shot("compte-ajouter-admin", ADMIN, "/acces/ajouter/"),
    Shot("comptes-recherche", ADMIN, "/acces/?q=agent"),
    Shot("journal-acces-admin", ADMIN, "/acces/journal/"),
    Shot("sauvegarde-admin", ADMIN, "/sauvegarde/"),
    Shot("journal-acces-coop", COOP, "/acces/journal/"),
    Shot("declaration-en-attente-coop", COOP, "/engagements/ESP-07/"),
    Shot("declaration-en-attente-agent", AGENT, "/engagements/ESP-07/"),
    Shot("declarer", COOP, "/engagements/ESP-06/declarer/"),
    Shot("declarations-agent", AGENT, "/declarations/"),
    Shot("declarations-pam", TEAM, "/declarations/"),
    Shot("membre-mon-plan", MEMBER, "/ma-cooperative/plan/"),
    Shot("agence-accueil", AGENCY, "/"),
    Shot("agence-plan-espoir", AGENCY, "/plans/ESP/"),
    Shot("agence-alertes", AGENCY, "/alertes/"),
)
PAGES = SHOTS + EXTRA


def check(context, shot: Shot, width: int) -> list[str]:
    page = context.new_page()
    response = page.goto(f"{ROOT}{shot.path}", wait_until="networkidle")
    problems = [] if response is not None and response.status < 500 else [f"statut {response.status if response else 'aucun'}"]
    problems += page.evaluate(LAYOUT_CHECK)
    unreadable = page.evaluate(CONTRAST_CHECK)  # ouvre aussi les menus : à faire après le contrôle de mise en page
    if unreadable:
        problems.append(f"texte peu lisible : {unreadable}")
    if problems:
        page.evaluate("() => document.querySelectorAll('details').forEach(d => { d.open = false; })")
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(OUT_DIR / f"{shot.name}-{width}.png"), full_page=True)
    page.close()
    return problems


def parse(arguments: list[str]) -> tuple[list[str], tuple[int, ...]]:
    widths, words = WIDTHS, []
    iterator = iter(arguments)
    for argument in iterator:
        if argument == "--largeurs":
            widths = tuple(int(value) for value in next(iterator, "").split(",") if value.strip())
        else:
            words.append(argument)
    return words, widths


def run(arguments: list[str]) -> int:
    words, widths = parse(arguments)
    pages = [shot for shot in PAGES if not words or any(word in shot.name for word in words)]
    if not pages or not widths:
        say("Aucune page ou aucune largeur ne correspond.")
        return 1
    if port_in_use():
        say("Le port 8765 est déjà utilisé : arrêtez l'autre serveur, puis relancez.")
        return 1
    for old in OUT_DIR.glob("*.png"):
        old.unlink()
    server = start_server(sys.executable)
    failures = 0
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=["--lang=fr-FR"])
            for width in widths:
                height = 760 if width <= PHONE_MAX else 900
                for profile in dict.fromkeys(shot.profile for shot in pages):
                    context = browser.new_context(viewport={"width": width, "height": height}, locale="fr-FR")
                    if profile:
                        log_in(context, profile)
                    for shot in (item for item in pages if item.profile == profile):
                        problems = check(context, shot, width)
                        failures += bool(problems)
                        if problems:
                            say(f"À VOIR  {shot.name} à {width} px")
                            for problem in problems:
                                say(f"        - {problem}")
                    context.close()
                say(f"{width} px : fait")
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
    say(f"{len(pages) * len(widths)} vues contrôlées, {failures} à revoir"
        + (f" (captures dans {OUT_DIR.relative_to(BASE_DIR)})." if failures else "."))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(run(sys.argv[1:]))
