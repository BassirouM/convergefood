"""Contrôle de santé pour Docker et pour la surveillance : code de sortie 0 si l'application répond."""
import json
import sys
import urllib.error
import urllib.request

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000/sante/"
TIMEOUT_SECONDS = 4


def healthy() -> bool:
    try:
        with urllib.request.urlopen(URL, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (adresse locale)
            return response.status == 200 and json.load(response).get("etat") == "ok"
    except (urllib.error.URLError, OSError, ValueError):
        return False


if __name__ == "__main__":
    sys.exit(0 if healthy() else 1)
