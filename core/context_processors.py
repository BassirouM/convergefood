"""Variables communes à tous les gabarits : démonstration, date simulée, menu, profil."""
from __future__ import annotations

from django.conf import settings

from core import dates, pwa
from core.views_demo import quick_accounts, quick_login_enabled


def app(request):
    quick = quick_login_enabled()
    context = {
        "DEMO_MODE": settings.DEMO_MODE,
        "QUICK_LOGIN": quick,
        "QUICK_ACCOUNTS": quick_accounts() if quick else (),
        "BASE_TEMPLATE": "base.html",
        "TODAY": dates.today(),
        "GENERATED_AT": dates.now(),
        "APP_VERSION": settings.APP_VERSION,
        "STATIC_VERSION": pwa.static_version(),
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        from core.navigation import user_context

        context.update(user_context(request))
    return context
