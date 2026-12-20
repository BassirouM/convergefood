"""Page « Sauvegarde » : le super administrateur télécharge une archive de la base et des fichiers envoyés.

L'archive est faite dans un dossier temporaire, envoyée, puis effacée : rien ne s'accumule sur le serveur. Elle
part sans les sessions ouvertes : qui la trouverait ne peut reprendre la session de personne. Sur un hébergement
sans tâche planifiée, c'est la sauvegarde qui se fait sans ligne de commande."""
import logging
import shutil
import tempfile
from pathlib import Path

from django.http import FileResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods

from core import audit, backup
from core import permissions as perms
from core.models import AuditEntry

logger = logging.getLogger(__name__)
UNAVAILABLE = 503
KILOBYTE = 1024


class ArchiveDownload(FileResponse):
    """L'archive, puis le ménage : son dossier temporaire est effacé quand l'envoi est fini ou abandonné."""

    def __init__(self, *args, folder: Path, **kwargs):
        super().__init__(*args, **kwargs)
        self._folder = folder

    def close(self):
        super().close()
        shutil.rmtree(self._folder, ignore_errors=True)


def work_folder() -> Path:
    return Path(tempfile.mkdtemp(prefix="convergefood-telechargement-"))


@require_http_methods(["GET", "POST"])
@perms.allowed(perms.can_download_backup)
def backup_page(request):
    if request.method == "GET":
        return render(request, "core/sauvegarde.html")
    folder = work_folder()
    try:
        made = backup.create(folder, keep=1, with_sessions=False)
    except (backup.BackupError, OSError) as error:
        shutil.rmtree(folder, ignore_errors=True)
        logger.exception("Sauvegarde à télécharger : échec")
        return render(request, "core/sauvegarde.html", {"error": str(error)}, status=UNAVAILABLE)
    audit.record(AuditEntry.BACKUP_DOWNLOADED, actor=request.user,
                 detail=f"{made.archive.name}, {max(1, round(made.size_bytes / KILOBYTE))} Ko")
    response = ArchiveDownload(made.archive.open("rb"), folder=folder, as_attachment=True,
                               filename=made.archive.name, content_type="application/zip")
    response["Cache-Control"] = "no-store"
    return response
