"""La bibliothèque des ressources : ce que chaque compte voit, rangé par type ; recherche, ajout, retrait."""
from __future__ import annotations

from dataclasses import dataclass

from django.db.models import Q

from core import permissions as perms
from core import review
from core.text import fold
from resources import files, rules
from resources.models import CATEGORIES, Resource


@dataclass(frozen=True)
class Row:
    item: Resource
    kind: str  # « PDF », « PowerPoint » ; vide pour un simple lien
    size: str  # « 2,4\u00a0Mo » ; vide pour un simple lien


@dataclass(frozen=True)
class Group:
    code: str
    label: str
    rows: list[Row]


def row(item: Resource) -> Row:
    if not item.file:
        return Row(item, "", "")
    return Row(item, files.kind_label(item.extension), files.size_label(item.size))


def visible(user):
    """Tout pour la coordination ; pour une agence, ce qui est publié et ses propres propositions ; sinon, ce qui est
    publié. Rien pour un compte qui n'a pas accès aux ressources."""
    if not rules.can_view(user):
        return Resource.objects.none()
    return review.visible_to(Resource.objects.select_related("proposed_by__profile"), user)


def library(user, category: str = "", text: str = "") -> list[Group]:
    """Les ressources publiées, par type ; la recherche ne tient compte ni des accents ni des majuscules."""
    items = review.published(visible(user))
    if category:
        items = items.filter(category=category)
    needle = fold(" ".join(text.split()))
    if needle:
        items = items.filter(Q(title__plain__contains=needle) | Q(summary__plain__contains=needle))
    found: dict[str, list[Row]] = {}
    for item in items:
        found.setdefault(item.category, []).append(row(item))
    return [Group(code, label, found[code]) for code, label in CATEGORIES if code in found]


def waiting(user) -> list[Row]:
    """Les propositions des agences qui attendent la coordination, les plus anciennes d'abord."""
    if not rules.can_decide(user):
        return []
    items = visible(user).filter(review_status=review.PENDING).order_by("proposed_at", "id")
    return [row(item) for item in items]


def own_proposals(user) -> list[Row]:
    """Pour l'administrateur d'une agence : ses propositions pas encore publiées (en attente ou renvoyées)."""
    if rules.can_decide(user) or not rules.can_add(user):
        return []
    items = visible(user).exclude(review_status=review.PUBLISHED).filter(organization=perms.user_organization(user))
    return [row(item) for item in items.order_by("-proposed_at", "-id")]


def pending_count(user) -> int:
    """Le nombre affiché sur l'entrée du menu de la coordination."""
    if not rules.can_decide(user):
        return 0
    return Resource.objects.filter(review_status=review.PENDING).count()


def add(data: dict, by) -> Resource:
    """Ajoute une ressource : publiée tout de suite pour la coordination, en attente de validation pour une agence."""
    if not rules.can_add(by):
        raise review.ReviewError("Seules la coordination et les agences ajoutent des ressources.")
    upload = data.get("file")
    if upload:
        files.check_upload(upload)
    item = Resource(title=data["title"].strip(), category=data["category"], summary=(data.get("summary") or "").strip(),
                    document_date=data["document_date"], link=data.get("link") or "", size=upload.size if upload else 0)
    review.submit(item, by)
    if upload:
        item.file.save(upload.name, upload, save=False)
    item.save()
    return item


def has_any(user) -> bool:
    return review.published(visible(user)).exists()


def remove(item: Resource, by) -> str:
    if not rules.can_remove(by, item):
        raise review.ReviewError("Seule la coordination retire une ressource publiée.")
    title, storage, name = item.title, item.file.storage, item.file.name
    item.delete()
    if name:
        storage.delete(name)
    return title
