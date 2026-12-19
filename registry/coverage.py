"""Colonne « Fiche de la coopérative » de la vue Convergence (point d'extension `coverage`) : une personne désignée
tient la fiche à jour, le PAM la confirme."""
from __future__ import annotations

from django.db.models import Count

from core import permissions as perms
from core.coverage import ACTIVE, MISSING, WATCH, Cell, Coverage
from core.models import UserProfile
from core.modules import counted
from registry.models import CooperativeDocument, CooperativeSheet, SheetUpdate
from registry.services import missing_count


def coverage(cooperatives) -> Coverage:
    ids = [coop.pk for coop in cooperatives]
    with_admin = set(UserProfile.objects.filter(role=perms.COOPERATIVE, cooperative_id__in=ids, user__is_active=True)
                     .values_list("cooperative_id", flat=True))
    pending = set(SheetUpdate.objects.filter(cooperative_id__in=ids, status=SheetUpdate.PENDING)
                  .values_list("cooperative_id", flat=True))
    confirmed = set(CooperativeSheet.objects.filter(cooperative_id__in=ids, confirmed_at__isnull=False)
                    .values_list("cooperative_id", flat=True))
    documents = dict(CooperativeDocument.objects.filter(cooperative_id__in=ids).values("cooperative_id")
                     .annotate(total=Count("pk")).values_list("cooperative_id", "total"))
    cells = {}
    for coop in cooperatives:
        if coop.pk not in with_admin:
            cells[coop.pk] = Cell(MISSING, "Pas d'administrateur désigné")
        elif coop.pk in pending:
            cells[coop.pk] = Cell(WATCH, "Mise à jour à confirmer")
        elif coop.pk not in confirmed:
            cells[coop.pk] = Cell(WATCH, "Fiche à confirmer")
        elif missing := missing_count(coop):
            cells[coop.pk] = Cell(WATCH, counted(missing, "1 information manque", "informations manquent"))
        else:
            cells[coop.pk] = Cell(ACTIVE, f"Fiche à jour, {counted(documents.get(coop.pk, 0), '1 document', 'documents')}")
    return Coverage("registry", "Fiche de la coopérative", 20, cells)
