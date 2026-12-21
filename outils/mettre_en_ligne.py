"""Mise en ligne temporaire de la démonstration : un lien https://….trycloudflare.com, sans compte.

METTRE_EN_LIGNE.bat (Windows) ou mettre_en_ligne.sh (Linux, macOS) lance ce script avec l'interpréteur de .venv.
Le script :
1. prépare l'application comme DEMARRER.bat (base, fichiers statiques, démonstration si la base est vide) ;
2. démarre waitress sur 127.0.0.1:8000 avec PUBLIC_MODE=1 ;
3. trouve cloudflared (PATH, dossiers d'installation ou outils\\cloudflared.exe), sinon l'installe avec winget,
   sinon le télécharge depuis la page des versions de Cloudflare ; sous Linux et macOS, il le cherche dans le PATH
   ou dans outils/cloudflared, et dit comment l'installer s'il manque, sans rien installer lui-même ;
4. ouvre un tunnel rapide (aucun compte), lit l'adresse publique, l'écrit dans instance\\lien_public.txt,
   l'affiche en grand et ouvre la page « Partager » avec le QR code ;
5. tourne jusqu'à Ctrl+C ou la fermeture de la fenêtre, puis arrête les deux processus et efface le lien.

Les tests n'utilisent que parse_tunnel_url : le tunnel n'est jamais ouvert pendant la construction.
"""
from __future__ import annotations

import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = BASE_DIR / "outils"
LINK_FILE = BASE_DIR / "instance" / "lien_public.txt"
TUNNEL_LOG = BASE_DIR / "instance" / "logs" / "tunnel.log"
HOST, PORT = "127.0.0.1", 8000
LOCAL_URL = f"http://{HOST}:{PORT}"
CLOUDFLARED_DOWNLOAD = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
WINGET_INSTALL = ["winget", "install", "--id", "Cloudflare.cloudflared", "-e",
                  "--accept-source-agreements", "--accept-package-agreements"]
WINDOWS = os.name == "nt"
INSTALL_HELP = ("cloudflared est introuvable. macOS : brew install cloudflared. Linux : le paquet cloudflared "
                "(https://pkg.cloudflare.com/) ou le fichier cloudflared-linux-amd64 de "
                "https://github.com/cloudflare/cloudflared/releases, copié sous le nom outils/cloudflared puis "
                "rendu exécutable (chmod +x outils/cloudflared). Ensuite, relancez.")
SERVER_START_SECONDS = 30
LINK_WAIT_SECONDS = 90

# L'adresse du tunnel rapide. api.trycloudflare.com est l'adresse technique que cloudflared appelle, pas le lien.
_TUNNEL_URL = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com\b", re.IGNORECASE)


def parse_tunnel_url(line: str) -> str | None:
    """L'adresse publique écrite par cloudflared dans une ligne de sa sortie, ou None."""
    match = _TUNNEL_URL.search(line or "")
    return match.group(0).lower() if match else None


def say(text: str = "") -> None:
    print(f"  {text}" if text else "", flush=True)


def port_in_use() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(1)
        return probe.connect_ex((HOST, PORT)) == 0


def prepare(python: str) -> None:
    """Comme DEMARRER.bat : base à jour, fichiers statiques, démonstration chargée si la base est vide."""
    for command in (["migrate", "--noinput"], ["collectstatic", "--noinput"]):
        subprocess.run([python, "manage.py", *command], cwd=BASE_DIR, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([python, "manage.py", "demo_setup", "--si-vide"], cwd=BASE_DIR, check=True)


def start_server(python: str) -> subprocess.Popen:
    """waitress derrière le tunnel : seul cloudflared, sur cette machine, peut annoncer que la page est en https."""
    command = [python, "-m", "waitress", f"--listen={HOST}:{PORT}", f"--trusted-proxy={HOST}",
               "--trusted-proxy-headers=x-forwarded-proto", "convergefood.wsgi:application"]
    return subprocess.Popen(command, cwd=BASE_DIR, env={**os.environ, "PUBLIC_MODE": "1"})


def wait_for_server(server: subprocess.Popen) -> bool:
    deadline = time.monotonic() + SERVER_START_SECONDS
    while time.monotonic() < deadline:
        if server.poll() is not None:
            return False
        if port_in_use():
            return True
        time.sleep(0.5)
    return False


def local_cloudflared() -> Path:
    """Le programme posé à la main dans le dossier outils."""
    return TOOLS_DIR / ("cloudflared.exe" if WINDOWS else "cloudflared")


def find_cloudflared() -> str | None:
    candidates = [shutil.which("cloudflared")]
    if WINDOWS:
        for variable in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(variable):
                candidates.append(str(Path(os.environ[variable]) / "cloudflared" / "cloudflared.exe"))
        if os.environ.get("LOCALAPPDATA"):
            links = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet" / "Links"
            candidates.append(str(links / "cloudflared.exe"))
    candidates.append(str(local_cloudflared()))
    return next((path for path in candidates if path and Path(path).is_file()), None)


def install_cloudflared() -> str | None:
    if not WINDOWS:  # Linux, macOS : rien n'est installé à la place de l'utilisateur
        say(INSTALL_HELP)
        return None
    if shutil.which("winget"):
        say("Installation de cloudflared avec winget (une seule fois)...")
        subprocess.run(WINGET_INSTALL, check=False)
        found = find_cloudflared()
        if found:
            return found
    say("Téléchargement de cloudflared (une seule fois)...")
    target = local_cloudflared()
    partial = target.with_suffix(".part")
    try:
        urllib.request.urlretrieve(CLOUDFLARED_DOWNLOAD, partial)
        partial.replace(target)
    except OSError as error:
        partial.unlink(missing_ok=True)
        say(f"Téléchargement impossible : {error}")
        return None
    return str(target)


def open_tunnel(cloudflared: str) -> subprocess.Popen:
    command = [cloudflared, "tunnel", "--url", LOCAL_URL, "--no-autoupdate"]
    return subprocess.Popen(command, cwd=BASE_DIR, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")


def follow_tunnel(tunnel: subprocess.Popen, links: queue.Queue) -> None:
    """Lit toute la sortie de cloudflared (sinon il se bloque), la garde dans un journal et signale le lien."""
    if tunnel.stdout is None:
        return
    TUNNEL_LOG.parent.mkdir(parents=True, exist_ok=True)
    found = False
    with TUNNEL_LOG.open("a", encoding="utf-8") as log:
        for line in tunnel.stdout:
            log.write(line)
            log.flush()
            link = None if found else parse_tunnel_url(line)
            if link:
                found = True
                links.put(link)


def show(link: str) -> None:
    width = max(len(link), 52) + 6
    say("+" + "-" * width + "+")
    say("|" + " " * width + "|")
    say("|   Lien à partager :".ljust(width + 1) + "|")
    say(("|   " + link).ljust(width + 1) + "|")
    say("|" + " " * width + "|")
    say("+" + "-" * width + "+")
    say()
    say("La page Partager s'ouvre avec le QR code pour les téléphones.")
    say("Ce lien marche tant que cette fenêtre reste ouverte. Données fictives uniquement.")
    say("Pour arrêter : fermez cette fenêtre ou appuyez sur Ctrl+C.")


def stop(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def run() -> int:
    python = sys.executable
    say("Mise en ligne temporaire de la démonstration ConvergeFood")
    say()
    LINK_FILE.unlink(missing_ok=True)
    if port_in_use():
        start, link = ("DEMARRER.bat", "METTRE_EN_LIGNE.bat") if WINDOWS else ("demarrer.sh", "mettre_en_ligne.sh")
        say(f"Le port 8000 est déjà utilisé : arrêtez l'application lancée par {start}, puis relancez {link}.")
        return 1
    say("Préparation de l'application...")
    try:
        prepare(python)
    except subprocess.CalledProcessError:
        say("La préparation a échoué : lancez DEMARRER.bat pour lire le message, puis réessayez.")
        return 1
    server = tunnel = None
    try:
        server = start_server(python)
        if not wait_for_server(server):
            say(f"Le serveur n'a pas démarré. Le journal est dans {Path('instance', 'logs', 'app.log')}.")
            return 1
        cloudflared = find_cloudflared() or install_cloudflared()
        if cloudflared is None:
            say(f"cloudflared est introuvable : copiez {local_cloudflared().name} dans le dossier outils, puis relancez.")
            return 1
        say("Ouverture du lien public (quelques secondes)...")
        tunnel = open_tunnel(cloudflared)
        links: queue.Queue = queue.Queue()
        threading.Thread(target=follow_tunnel, args=(tunnel, links), daemon=True).start()
        try:
            link = links.get(timeout=LINK_WAIT_SECONDS)
        except queue.Empty:
            say(f"Cloudflare n'a pas donné de lien. Vérifiez Internet ; le détail est dans "
                f"{Path('instance', 'logs', 'tunnel.log')}.")
            return 1
        LINK_FILE.parent.mkdir(parents=True, exist_ok=True)
        LINK_FILE.write_text(link + "\n", encoding="utf-8")
        show(link)
        webbrowser.open(f"{LOCAL_URL}/partager/")
        while server.poll() is None and tunnel.poll() is None:
            time.sleep(1)
        say("Le serveur ou le tunnel s'est arrêté : le lien ne marche plus.")
        return 1
    except KeyboardInterrupt:
        say()
        say("Arrêt demandé : le lien public est fermé.")
        return 0
    finally:
        LINK_FILE.unlink(missing_ok=True)
        stop(tunnel)
        stop(server)


if __name__ == "__main__":
    sys.exit(run())
