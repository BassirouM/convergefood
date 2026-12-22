"""Variables communes à tous les gabarits : démonstration, date simulée, menu, profil."""
from __future__ import annotations

from django.conf import settings
from django.utils.translation import gettext

from core import brand, dates, pwa
from core.views_demo import quick_accounts, quick_login_enabled


def app(request):
    quick = quick_login_enabled()
    context = {
        "DEMO_MODE": settings.DEMO_MODE,
        "TEST_SITE": gettext(brand.TEST_SITE) if settings.DEMO_MODE else "",
        "TEST_SITE_USE": gettext(brand.TEST_SITE_USE),
        "APP_SHORT_NAME": brand.app_names(settings.DEMO_MODE)[1],
        "THEME_COLOR": brand.theme_color(settings.DEMO_MODE),
        "ICON_SUFFIX": brand.icon_suffix(settings.DEMO_MODE),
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
