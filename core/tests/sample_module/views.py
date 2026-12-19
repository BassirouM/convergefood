from django.http import HttpResponse


def home(request):
    return HttpResponse("Page du module d'essai")


def record(request, code):
    return HttpResponse(f"Module d'essai, coopérative {code}")
