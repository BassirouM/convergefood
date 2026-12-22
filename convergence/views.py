"""Les pages du module « Convergence » : la vue d'ensemble et la note de situation en Word."""
from django.http import HttpResponse
from django.utils import translation
from django.utils.http import content_disposition_header
from django.shortcuts import render

from convergence import services
from convergence.module import MODULE
from convergence.note import build_note, filename
from core import permissions as perms
from plans.services import dashboard_data

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@perms.requires_module("convergence")
@perms.allowed(perms.can_view_modules)
def home(request):
    view = services.build(perms.scope_cooperatives(request.user))
    return render(request, "convergence/accueil.html", {
        "module": MODULE, "view": view, "chart": services.coverage_chart(view.totals),
    })


@perms.requires_module("convergence")
@perms.allowed(perms.can_view_modules)
def note(request):
    cooperatives = perms.scope_cooperatives(request.user)
    with translation.override("fr"):  # la note de situation (Word) reste en français, comme les guides Word
        content = build_note(services.build(cooperatives), dashboard_data(cooperatives))
    response = HttpResponse(content, content_type=DOCX)
    response["Content-Disposition"] = content_disposition_header(as_attachment=True, filename=filename())
    return response
