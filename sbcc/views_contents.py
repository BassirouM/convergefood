"""« Contenus de conseil » : les agences proposent des messages et des conseils (texte, photo, audio, vidéo), le PAM
les valide ou les renvoie avec une remarque. Seuls les contenus publiés arrivent aux coopératives."""
from __future__ import annotations

from dataclasses import dataclass

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db.models import Max
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.utils.translation import gettext

from core import permissions as perms
from core import review
from sbcc.forms_contents import AdviceForm, MessageForm
from sbcc.models import THEMES, CropAdvice, SbccMessage

KINDS = {"message": SbccMessage, "conseil": CropAdvice}
KIND_LABELS = {"message": "Message de sensibilisation", "conseil": "Conseil agricole"}
MESSAGE_PREFIXES = {"nutrition": "NUT", "hygiene": "HYG", "post_recolte": "REC", "genre": "GEN"}
STATE_CLASSES = {review.PENDING: "attente", review.PUBLISHED: "publie", review.RETURNED: "renvoye"}


@dataclass(frozen=True)
class ContentRow:
    kind: str
    item: object
    can_edit: bool

    @property
    def kind_label(self) -> str:
        return KIND_LABELS[self.kind]

    @property
    def edit_url(self) -> str:
        name = "sbcc:message_edit" if self.kind == "message" else "sbcc:advice_edit"
        return reverse(name, args=[self.item.code])

    @property
    def state_class(self) -> str:
        return STATE_CLASSES[self.item.review_status]

    @property
    def topic(self) -> str:
        return THEMES[self.item.theme] if self.kind == "message" else self.item.get_sector_display()


def _rows(user, kind: str, queryset) -> list[ContentRow]:
    return [ContentRow(kind, item, review.can_edit(user, item)) for item in queryset]


def _item(kind: str, code: str):
    model = KINDS.get(kind)
    item = model.objects.filter(code=code).first() if model is not None else None
    if item is None:
        raise Http404(gettext("Contenu introuvable."))
    return item


@perms.requires_module("sbcc")
@perms.allowed(perms.can_propose_content)
def contents(request):
    user = request.user
    message_items = review.visible_to(SbccMessage.objects.select_related("proposed_by__profile"), user)
    advice_items = review.visible_to(CropAdvice.objects.select_related("proposed_by__profile"), user)
    reviewer = perms.can_review_content(user)
    waiting = sorted(
        _rows(user, "message", message_items.filter(review_status=review.PENDING))
        + _rows(user, "conseil", advice_items.filter(review_status=review.PENDING)),
        key=lambda row: (row.item.proposed_at is None, row.item.proposed_at))
    organization = perms.user_organization(user)
    own = [] if reviewer else (
        _rows(user, "message", message_items.filter(organization=organization))
        + _rows(user, "conseil", advice_items.filter(organization=organization)))
    return render(request, "sbcc/contenus.html", {
        "reviewer": reviewer, "waiting": waiting if reviewer else [], "own": own, "organization": organization,
        "messages_rows": _rows(user, "message", review.published(message_items)),
        "advice_rows": _rows(user, "conseil", review.published(advice_items).order_by("sector", "position")),
    })


def _next_code(kind: str, item) -> str:
    prefix = MESSAGE_PREFIXES.get(item.theme, "MSG") if kind == "message" else item.sector[:3].upper()
    model = KINDS[kind]
    taken = set(model.objects.filter(code__startswith=f"{prefix}-").values_list("code", flat=True))
    number = 1
    while f"{prefix}-{number:02d}" in taken:
        number += 1
    return f"{prefix}-{number:02d}"


def _next_position(kind: str, item) -> int:
    model = KINDS[kind]
    group = {"theme": item.theme} if kind == "message" else {"sector": item.sector}
    highest = model.objects.filter(**group).aggregate(top=Max("position"))["top"]
    return 0 if highest is None else highest + 1


def _edit(request, kind: str, item=None):
    user = request.user
    if item is None and not perms.can_propose_content(user):
        raise PermissionDenied
    if item is not None and not review.can_edit(user, item):
        raise PermissionDenied
    form_class = MessageForm if kind == "message" else AdviceForm
    form = form_class(request.POST or None, request.FILES or None, instance=item)
    if request.method == "POST" and form.is_valid():
        content = form.save(commit=False)
        if content.pk is None:
            content.code = _next_code(kind, content)
            content.position = _next_position(kind, content)
        published_now = review.submit(content, user)
        replaced = form.apply_files(content)
        content.save()
        for name in replaced:
            content.audio.storage.delete(name)
        if published_now:
            messages.success(request, gettext("Message publié\u00a0: les coopératives le voient dès maintenant.")
                             if kind == "message" else gettext("Conseil publié\u00a0: les coopératives le voient dès maintenant."))
        else:
            messages.success(request, gettext("Message envoyé à la coordination\u00a0: il sera publié après sa validation.")
                             if kind == "message"
                             else gettext("Conseil envoyé à la coordination\u00a0: il sera publié après sa validation."))
        return redirect("sbcc:contents")
    return render(request, "sbcc/contenu_form.html", {
        "form": form, "kind": kind, "item": item, "reviewer": perms.can_review_content(user),
        "title": _form_title(kind, item, perms.can_review_content(user)),
    })


def _form_title(kind: str, item, reviewer: bool) -> str:
    if item is not None:
        return gettext("Modifier le message") if kind == "message" else gettext("Modifier le conseil")
    if reviewer:
        return gettext("Ajouter un message") if kind == "message" else gettext("Ajouter un conseil")
    return gettext("Proposer un message") if kind == "message" else gettext("Proposer un conseil")


@perms.requires_module("sbcc")
def message_add(request):
    return _edit(request, "message")


@perms.requires_module("sbcc")
def message_edit(request, code: str):
    return _edit(request, "message", _item("message", code))


@perms.requires_module("sbcc")
def advice_add(request):
    return _edit(request, "conseil")


@perms.requires_module("sbcc")
def advice_edit(request, code: str):
    return _edit(request, "conseil", _item("conseil", code))


@require_POST
@perms.requires_module("sbcc")
@perms.allowed(perms.can_review_content)
def content_publish(request, kind: str, code: str):
    item = _item(kind, code)
    try:
        review.publish(item, request.user)
    except review.ReviewError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, gettext("«\u00a0%(title)s\u00a0» est publié\u00a0: les coopératives le voient.") % {"title": item.title})
    return redirect("sbcc:contents")


@require_POST
@perms.requires_module("sbcc")
@perms.allowed(perms.can_review_content)
def content_send_back(request, kind: str, code: str):
    item = _item(kind, code)
    try:
        review.send_back(item, request.user, request.POST.get("remarque", ""))
    except review.ReviewError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, gettext("«\u00a0%(title)s\u00a0» est renvoyé à l'agence avec votre remarque.") % {"title": item.title})
    return redirect("sbcc:contents")
