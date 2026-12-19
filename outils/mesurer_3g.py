"""Mesure le poids et le temps de chargement des pages sur un réseau 3G simulé.

Un relais local ralentit tout ce qui passe entre le navigateur et l'application : débit limité dans chaque
sens et délai d'aller-retour, comme sur un téléphone en zone rurale. Le service worker passe lui aussi par
ce relais : la mesure vaut pour l'application installée sur le téléphone.

Usage (données de démonstration, comptes de test) :
    .venv/Scripts/python.exe outils/mesurer_3g.py                  les deux réseaux
    .venv/Scripts/python.exe outils/mesurer_3g.py faible           un seul réseau
    .venv/Scripts/python.exe outils/mesurer_3g.py --sortie f.json  garde les mesures dans un fichier
Le code de sortie vaut 1 si une page dépasse le budget (voir BUDGET_SECONDS et BUDGET_KB).
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from playwright.sync_api import sync_playwright  # noqa: E402

from outils import captures  # noqa: E402

RELAY_PORT = 8766
RELAY_ROOT = f"http://127.0.0.1:{RELAY_PORT}"
SEGMENT = 1460  # octets relayés d'un coup : les connexions se partagent le débit équitablement
PAGE_TIMEOUT_MS = 180_000
# Budget sur le réseau le plus faible, une fois l'application déjà ouverte une première fois.
BUDGET_SECONDS = 3.0
BUDGET_KB = 15.0


@dataclass(frozen=True)
class Link:
    key: str
    label: str
    down_kbit: int
    up_kbit: int
    round_trip_ms: int


LINKS = (
    Link("faible", "3G faible : 400 kbit/s, aller-retour de 400 ms", 400, 400, 400),
    Link("correcte", "3G correcte : 1,6 Mbit/s, aller-retour de 300 ms", 1600, 768, 300),
)
# (compte de démonstration, nom de la page, adresse)
PAGES = (
    ("coop.esp", "Accueil de la coopérative", "/ma-cooperative/"),
    ("coop.esp", "Mon plan", "/ma-cooperative/plan/"),
    ("coop.esp", "Stock du magasin", "/ma-cooperative/stock/"),
    ("coop.esp", "Formulaire d'entrée de stock", "/stocks/ESP/entree/ajouter/"),
    ("suivi.maroua", "Accueil de l'équipe", "/"),
    ("suivi.maroua", "Tableau de bord", "/tableau-de-bord/"),
    ("suivi.maroua", "Liste des coopératives", "/plans/"),
)


@dataclass(frozen=True)
class Measure:
    link: str
    page: str
    first_visit: bool
    seconds: float       # jusqu'à la page entièrement chargée
    first_paint: float   # premier affichage de contenu
    kb_down: float
    kb_up: float


class SlowLink:
    """Relais TCP qui imite une liaison lente.

    - Débit : une file par sens, partagée par toutes les connexions (elles se partagent la liaison).
    - Délai : chaque paquet arrive un demi-aller-retour plus tard, sans bloquer les suivants.
    - Ouverture d'une connexion : deux allers-retours (TCP puis TLS 1.3, comme en HTTPS)."""

    def __init__(self, link: Link) -> None:
        self.rate = {"down": link.down_kbit * 1000 / 8, "up": link.up_kbit * 1000 / 8}
        self.delay = link.round_trip_ms / 2000
        self.free_at = {"down": 0.0, "up": 0.0}
        self.count = {"down": 0, "up": 0}
        self.loop = asyncio.new_event_loop()
        self.server = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.server = self.loop.run_until_complete(asyncio.start_server(self._serve, "127.0.0.1", RELAY_PORT))
        self.loop.run_forever()
        self.loop.close()

    def start(self) -> None:
        self.thread.start()
        deadline = time.monotonic() + 10
        while self.server is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if self.server is None:
            raise RuntimeError("le relais 3G n'a pas démarré")

    async def _shutdown(self) -> None:
        self.server.close()
        tasks = [task for task in asyncio.all_tasks(self.loop) if task is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.loop.stop()

    def stop(self) -> None:
        asyncio.run_coroutine_threadsafe(self._shutdown(), self.loop)
        self.thread.join(timeout=10)

    def reset(self) -> None:
        self.count = {"down": 0, "up": 0}

    async def _serve(self, reader, writer) -> None:
        try:
            await asyncio.sleep(4 * self.delay)  # ouverture de la connexion : deux allers-retours
            upstream_reader, upstream_writer = await asyncio.open_connection(captures.HOST, captures.PORT)
        except OSError:
            writer.close()
            return
        await asyncio.gather(self._pipe(reader, upstream_writer, "up"), self._pipe(upstream_reader, writer, "down"),
                             return_exceptions=True)

    async def _pipe(self, reader, writer, direction: str) -> None:
        queue: asyncio.Queue = asyncio.Queue()
        sender = asyncio.ensure_future(self._deliver(queue, writer))
        try:
            while data := await reader.read(SEGMENT):
                start = max(self.loop.time(), self.free_at[direction])
                self.free_at[direction] = start + len(data) / self.rate[direction]
                self.count[direction] += len(data)
                queue.put_nowait((self.free_at[direction] + self.delay, data))
                await asyncio.sleep(0)  # laisse les autres connexions réserver leur tour
        except (ConnectionError, OSError):
            pass
        finally:
            queue.put_nowait((self.free_at[direction] + self.delay, b""))
            await asyncio.gather(sender, return_exceptions=True)

    async def _deliver(self, queue: asyncio.Queue, writer) -> None:
        try:
            while True:
                due, data = await queue.get()
                await asyncio.sleep(max(0.0, due - self.loop.time()))
                if not data:
                    break
                writer.write(data)
                await writer.drain()
        except (ConnectionError, OSError):
            pass
        finally:
            try:
                writer.close()
            except OSError:
                pass


PAINT = """() => {
  const paint = performance.getEntriesByName('first-contentful-paint')[0];
  return paint ? paint.startTime / 1000 : 0;
}"""


def visit(page, relay: SlowLink, link: Link, name: str, path: str, first_visit: bool) -> Measure:
    relay.reset()
    started = time.monotonic()
    page.goto(f"{RELAY_ROOT}{path}", wait_until="load")
    seconds = time.monotonic() - started
    first_paint = page.evaluate(PAINT)
    page.wait_for_load_state("networkidle")  # le service worker finit de garder ses fichiers
    return Measure(link.key, name, first_visit, round(seconds, 2), round(first_paint, 2),
                   round(relay.count["down"] / 1024, 1), round(relay.count["up"] / 1024, 1))


def log_in(context, username: str) -> None:
    token = next(cookie.get("value", "") for cookie in context.cookies() if cookie.get("name") == "csrftoken")
    response = context.request.post(f"{RELAY_ROOT}/demo/connexion-rapide/{username}/",
                                    form={"csrfmiddlewaretoken": token}, max_redirects=0)
    if response.status not in (301, 302, 303):
        raise RuntimeError(f"connexion rapide refusée pour {username} ({response.status})")


def measure_link(browser, link: Link) -> list[Measure]:
    relay = SlowLink(link)
    relay.start()
    results = []
    try:
        for index, account in enumerate(dict.fromkeys(account for account, _name, _path in PAGES)):
            context = browser.new_context(viewport={"width": 390, "height": 844}, locale="fr-FR")
            context.set_default_timeout(PAGE_TIMEOUT_MS)
            context.set_default_navigation_timeout(PAGE_TIMEOUT_MS)
            page = context.new_page()
            first = visit(page, relay, link, "Première visite : page de connexion", "/connexion/", True)
            if index == 0:
                results.append(first)
            log_in(context, account)
            for owner, name, path in PAGES:
                if owner == account:
                    results.append(visit(page, relay, link, name, path, False))
            context.close()
    finally:
        relay.stop()
    return results


def fr(number: float) -> str:
    return f"{number:.1f}".replace(".", ",")


def report(link: Link, measures: list[Measure]) -> list[str]:
    captures.say(f"\n{link.label}")
    captures.say(f"  {'Page':40} {'chargée':>9} {'affichée':>9} {'reçu':>9} {'envoyé':>8}")
    over = []
    for item in measures:
        captures.say(f"  {item.page:40} {fr(item.seconds):>7} s {fr(item.first_paint):>7} s "
                     f"{fr(item.kb_down):>6} Ko {fr(item.kb_up):>5} Ko")
        if link.key == "faible" and not item.first_visit and (item.seconds > BUDGET_SECONDS or item.kb_down > BUDGET_KB):
            over.append(f"{item.page} : {fr(item.seconds)} s, {fr(item.kb_down)} Ko")
    return over


def run(arguments: list[str]) -> int:
    output = None
    if "--sortie" in arguments:
        position = arguments.index("--sortie")
        output = Path(arguments[position + 1])
        arguments = arguments[:position] + arguments[position + 2:]
    links = [link for link in LINKS if not arguments or link.key in arguments]
    if captures.port_in_use():
        captures.say("Le port de mesure est occupé : fermez l'autre outil (captures, mise en page) puis relancez.")
        return 2
    server = captures.start_server(sys.executable)
    over, everything = [], []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(args=["--lang=fr-FR"])
            for link in links:
                measures = measure_link(browser, link)
                everything.extend(measures)
                over.extend(report(link, measures))
            browser.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
    if output is not None:
        output.write_text(json.dumps([asdict(item) for item in everything], ensure_ascii=False, indent=1),
                          encoding="utf-8")
    if over:
        captures.say(f"\nBudget dépassé en 3G faible (plus de {fr(BUDGET_SECONDS)} s ou de {fr(BUDGET_KB)} Ko) :")
        for line in over:
            captures.say(f"  {line}")
        return 1
    captures.say(f"\nBudget tenu en 3G faible : chaque page en moins de {fr(BUDGET_SECONDS)} s et de {fr(BUDGET_KB)} Ko.")
    return 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
