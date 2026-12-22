from __future__ import annotations

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.utils.translation import gettext

from core import permissions as perms
from core import review
from resources import files, rules, services
from resources.forms import ResourceForm
from resources.models import CATEGORIES, Resource

MODULE = "ressources"
TEXT_MAX = 80


@perms.requires_module(MODULE)
@perms.allowed(rules.can_view)
def library(request):
    user = request.user
    category = request.GET.get("type", "")
    category = category if category in dict(CATEGORIES) else ""
    text = " ".join(request.GET.get("q", "").split())[:TEXT_MAX]
    groups = services.library(user, category, text)
    reviewer = rules.can_decide(user)
    return render(request, "resources/bibliotheque.html", {
        "groups": groups, "count": sum(len(group.rows) for group in groups), "categories": CATEGORIES,
        "category": category, "text": text, "filtered": bool(category or text), "has_any": services.has_any(user),
        "can_add": rules.can_add(user), "reviewer": reviewer, "can_remove": perms.is_pam(user),
        "waiting": services.waiting(user), "own": services.own_proposals(user),
    })


@perms.requires_module(MODULE)
@perms.allowed(rules.can_add)
def add(request):
    form = ResourceForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            item = services.add(form.cleaned_data, request.user)
        except (review.ReviewError, files.DocumentError) as error:
            form.add_error(None, str(error))
        else:
            if item.is_published:
                messages.success(request, gettext("«\u00a0%(title)s\u00a0» est publiée\u00a0: les agences et le MINADER la voient.") % {
                    "title": item.title})
            else:
                messages.success(request, gettext("«\u00a0%(title)s\u00a0» est proposée\u00a0: la coordination la valide avant de la publier.") % {
                    "title": item.title})
            return redirect("resources:library")
    return render(request, "resources/ajouter.html", {"form": form, "reviewer": rules.can_decide(request.user)})


def _item(pk: int) -> Resource:
    return get_object_or_404(Resource, pk=pk)


@require_POST
@perms.requires_module(MODULE)
@perms.allowed(rules.can_decide)
def publish(request, pk: int):
    item = _item(pk)
    try:
        review.publish(item, request.user)
    except review.ReviewError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, gettext("«\u00a0%(title)s\u00a0» est publiée\u00a0: les agences et le MINADER la voient.") % {
            "title": item.title})
    return redirect("resources:library")


@require_POST
@perms.requires_module(MODULE)
@perms.allowed(rules.can_decide)
def send_back(request, pk: int):
    item = _item(pk)
    try:
        review.send_back(item, request.user, request.POST.get("remarque", ""))
    except review.ReviewError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, gettext("«\u00a0%(title)s\u00a0» est renvoyée à l'agence avec votre remarque.") % {"title": item.title})
    return redirect("resources:library")


@require_POST
@perms.requires_module(MODULE)
@perms.allowed(rules.can_view)
def remove(request, pk: int):
    item = get_object_or_404(services.visible(request.user), pk=pk)
    if not rules.can_remove(request.user, item):
        raise PermissionDenied(gettext("Seule la coordination retire une ressource publiée."))
    title = services.remove(item, request.user)
    messages.success(request, gettext("«\u00a0%(title)s\u00a0» est retirée de la bibliothèque.") % {"title": title})
    return redirect("resources:library")
