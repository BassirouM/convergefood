"""Pages publiques des codes à usage unique : choisir son mot de passe avec un code, recevoir un code par courriel.

Le code donné par un administrateur se crée dans « Membres et accès » (`views_access.give_code`)."""
from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import NON_FIELD_ERRORS
from django.shortcuts import redirect, render
from django.utils.translation import gettext

from core import codes, network, throttle
from core.forms import LOGIN_SCOPE, MailCodeForm, UseCodeForm

USE_TEMPLATE = "core/code.html"
MAIL_TEMPLATE = "core/code_courriel.html"


@login_not_required
def use_code(request):
    """Identifiant, code reçu, nouveau mot de passe : le compte est ouvert tout de suite."""
    if request.user.is_authenticated:
        return redirect("core:home")
    device = network.client_ip(request)
    if request.method == "POST" and throttle.count(codes.DEVICE_SCOPE, device) >= codes.DEVICE_LIMIT:
        return render(request, USE_TEMPLATE, {"form": UseCodeForm(request=request), "limited": True}, status=429)
    form = UseCodeForm(request.POST if request.method == "POST" else None, request=request)
    if request.method == "POST":
        if form.is_valid():
            account = form.account
            codes.set_password(account, form.cleaned_data["password1"])
            throttle.clear(LOGIN_SCOPE, account.get_username())
            login(request, account, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, gettext("Mot de passe enregistré : la session est ouverte."))
            return redirect("core:home")
        if form.has_error(NON_FIELD_ERRORS, "wrong_code"):
            throttle.hit(codes.DEVICE_SCOPE, device, codes.WINDOW_SECONDS)
    return render(request, USE_TEMPLATE, {"form": form})


@login_not_required
def mail_code(request):
    """Le code part vers l'adresse du compte. La réponse est la même, que le compte existe ou non."""
    if request.user.is_authenticated:
        return redirect("core:home")
    if request.method != "POST":
        return render(request, MAIL_TEMPLATE, {"form": MailCodeForm()})
    device = network.client_ip(request)
    if throttle.count(codes.MAIL_DEVICE_SCOPE, device) >= codes.MAIL_DEVICE_LIMIT:
        return render(request, MAIL_TEMPLATE, {"form": MailCodeForm(), "limited": True}, status=429)
    throttle.hit(codes.MAIL_DEVICE_SCOPE, device, codes.WINDOW_SECONDS)
    form = MailCodeForm(request.POST)
    if not form.is_valid():
        return render(request, MAIL_TEMPLATE, {"form": form})
    codes.request_by_mail(form.cleaned_data["username"])
    return render(request, MAIL_TEMPLATE, {"form": MailCodeForm(), "sent": True})
