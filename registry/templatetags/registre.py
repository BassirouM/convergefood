"""Balises du registre : les pistes du diagnostic, sur la page du plan d'engagement de la coopérative."""
from __future__ import annotations

from django import template

from core import permissions as perms

register = template.Library()


@register.inclusion_tag("registry/_pistes.html")
def diagnostic_hints(cooperative):
    """Les besoins et la programmation proposés par le diagnostic : des pistes, la coopérative choisit ses engagements."""
    from registry.maturity import priorities_of
    from registry.models import Diagnostic

    if cooperative is None or not perms.module_enabled("registre"):
        return {"priorities": []}
    return {"priorities": priorities_of(Diagnostic.objects.filter(cooperative=cooperative).first())}
