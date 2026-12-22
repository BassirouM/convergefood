"""Un compte de coopérative ne voit que sa coopérative, partout : accueil, tableau de bord, listes, alertes, exports.

Le test ouvre toutes les adresses de l'application avec ce compte, suit leurs liens et cherche le nom des quinze
autres coopératives dans chaque page et chaque export Excel. Il essaie aussi les adresses d'une autre coopérative.
"""
from __future__ import annotations

import io
import re
from collections import deque
from html import unescape

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import URLResolver, get_resolver, reverse
from openpyxl import load_workbook

from core.demo import run_demo_setup
from plans.models import Commitment, Cooperative
from stock.models import KINDS, StockItem

OWN, OTHER = "ESP", "AVE"
PAGE_LIMIT = 300
# /demo/comptes/ : la liste des comptes de test, ouverte sans connexion sur l'ordinateur de démonstration seulement
# (jamais sur un site en ligne) ; elle nomme donc toutes les coopératives, quel que soit le compte.
SKIPPED = ("/static/", "/media/", "/deconnexion/", "/demo/connexion-rapide/", "/demo/reinitialiser/", "/demo/comptes/",
           "/demo/courriels/envoyer/", "/a-propos/code-source.zip", "/acces/compte/", "/acces/code/", "/langue/")
# Noms de coopérative qui sont aussi des mots de l'interface (« Unité » d'un article de stock) : pour eux, seules
# les adresses de la coopérative trahiraient une fuite.
INTERFACE_WORDS = {"Unité"}
LINK = re.compile(r'href="(/[^"#]*)"')
TAG = re.compile(r"<[^>]+>")


def _plain_paths(patterns, prefix: str = ""):
    """Les adresses sans paramètre, qu'on peut ouvrir telles quelles."""
    for entry in patterns:
        route = prefix + str(entry.pattern)
        if isinstance(entry, URLResolver):
            yield from _plain_paths(entry.url_patterns, route)
        elif "<" not in route and not route.startswith("^"):
            yield "/" + route


def _body(response) -> bytes:
    return b"".join(response.streaming_content) if response.streaming else response.content


def _readable(response) -> str:
    """Le texte d'une page, ou toutes les cellules d'un export Excel."""
    kind = response.get("Content-Type", "")
    body = _body(response)
    if "spreadsheetml" in kind:
        book = load_workbook(io.BytesIO(body), read_only=True)
        return " ".join(str(value) for sheet in book.worksheets for row in sheet.iter_rows(values_only=True)
                        for value in row if value is not None)
    if kind.startswith("text/") or "json" in kind:
        return unescape(TAG.sub(" ", body.decode("utf-8", "replace")))
    return ""


class CooperativeIsolationTests(TestCase):
    maxDiff = None

    @classmethod
    def setUpTestData(cls):
        run_demo_setup()

    def _others(self) -> dict[str, str]:
        return dict(Cooperative.objects.exclude(code=OWN).values_list("code", "name"))

    def _leaks(self, text: str, others: dict[str, str]) -> list[str]:
        found = [name for name in others.values()
                 if name not in INTERFACE_WORDS and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text)]
        found += [code for code in others if re.search(rf"/{code}(/|-)", text)]
        return found

    def _crawl(self, username: str) -> dict[str, list[str]]:
        """Toutes les pages que le compte peut ouvrir, avec les autres coopératives qu'on y lit."""
        self.client.force_login(get_user_model().objects.get(username=username))
        others = self._others()
        queue = deque(["/"] + sorted(set(_plain_paths(get_resolver().url_patterns))))
        seen, opened, leaks = set(), 0, {}
        while queue and len(seen) < PAGE_LIMIT:
            path = queue.popleft()
            if path in seen or path.startswith(SKIPPED):
                continue
            seen.add(path)
            response = self.client.get(path)
            if response.status_code != 200:
                continue
            opened += 1
            text = _readable(response)
            found = self._leaks(text, others)
            if found:
                leaks[path] = found
            if "html" in response.get("Content-Type", ""):
                queue.extend(unescape(link) for link in LINK.findall(_body(response).decode("utf-8", "replace")))
        self.assertGreater(opened, 15, f"{username} : trop peu de pages ouvertes ({opened}), le test ne prouve rien")
        return leaks

    def test_cooperative_administrator_sees_only_its_cooperative(self):
        self.assertEqual(self._crawl("coop.esp"), {})

    def test_cooperative_member_sees_only_its_cooperative(self):
        self.assertEqual(self._crawl("membre.esp"), {})

    def test_dashboard_counts_only_its_cooperative(self):
        self.client.force_login(get_user_model().objects.get(username="coop.esp"))
        response = self.client.get(reverse("plans:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["data"].coops_total, 1)

    def test_addresses_of_another_cooperative_stay_closed(self):
        commitment = Commitment.objects.filter(plan__cooperative__code=OTHER).first()
        item = StockItem.objects.first()
        addresses = [reverse(name, args=[OTHER]) for name in (
            "plans:plan", "plans:plan_visits", "registry:cooperative", "registry:profile", "registry:cooperative_document_add",
            "registry:sheet_correct", "registry:maturity_add", "registry:diagnostic_correct", "sbcc:cooperative",
            "stock:cooperative")]
        addresses += [reverse("plans:commitment", args=[commitment.code]), reverse("plans:declare", args=[commitment.code]),
                      reverse("stock:card", args=[OTHER, item.code])]
        addresses += [reverse("stock:movement_add", args=[OTHER, kind]) for kind in KINDS]
        for username in ("coop.esp", "membre.esp"):
            self.client.force_login(get_user_model().objects.get(username=username))
            for address in addresses:
                with self.subTest(username=username, address=address):
                    response = self.client.get(address)
                    self.assertIn(response.status_code, (302, 403, 404))
                    if response.status_code == 302:
                        self.assertNotIn(OTHER, response["Location"])
