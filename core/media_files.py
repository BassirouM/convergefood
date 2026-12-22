"""Sons et vidéos des contenus de conseil : vérifiés à l'arrivée, servis par morceaux aux téléphones.

Un fichier n'est gardé que si son en-tête est celui d'un format que les navigateurs des téléphones lisent : MP3, M4A,
OGG, WebM ou WAV pour le son, MP4 ou WebM pour la vidéo. Son nom d'origine n'est jamais repris.
"""
from __future__ import annotations

import math

from django import forms
from django.utils.translation import gettext, gettext_lazy
from django.conf import settings

HEAD_BYTES = 16
AUDIO_EXTENSIONS = {"mp3": ".mp3", "m4a": ".m4a", "mp4": ".m4a", "ogg": ".ogg", "webm": ".webm", "wav": ".wav"}
VIDEO_EXTENSIONS = {"mp4": ".mp4", "webm": ".webm"}
CONTENT_TYPES = {".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg", ".wav": "audio/wav",
                 ".webm": "video/webm", ".mp4": "video/mp4"}
AUDIO_REFUSED = {
    "amr": gettext_lazy("Format AMR (dictaphone d'un téléphone)\u00a0: les navigateurs ne le lisent pas. "
                        "Enregistrez le message en MP3 ou en M4A."),
    "3gp": gettext_lazy("Format 3GP\u00a0: les navigateurs ne le lisent pas. Enregistrez le message en MP3 ou en M4A."),
}
VIDEO_REFUSED = {
    "mov": gettext_lazy("Vidéo d'iPhone (MOV)\u00a0: exportez-la en MP4, le format que lisent tous les téléphones, puis réessayez."),
    "3gp": gettext_lazy("Format 3GP\u00a0: exportez la vidéo en MP4, puis réessayez."),
    "m4a": gettext_lazy("Ce fichier est un son\u00a0: mettez-le dans «\u00a0Message audio\u00a0»."),
}


def sniff(head: bytes) -> str:
    """Le format reconnu à l'en-tête du fichier ; vide s'il n'est pas reconnu."""
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand.startswith(b"3g"):
            return "3gp"
        if brand == b"qt  ":
            return "mov"
        return "m4a" if brand in (b"M4A ", b"M4B ") else "mp4"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm"
    if head.startswith(b"RIFF") and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"#!AMR"):
        return "amr"
    return ""


def size_text(size: int) -> str:
    """« 350 ko », « 1,2 Mo », « 5 Mo »."""
    from core.templatetags.fr import english

    if size < 1024 * 1024:
        return f"{max(1, math.ceil(size / 1024))}\u00a0{'KB' if english() else 'ko'}"
    megabytes = round(size / (1024 * 1024), 1)
    if english():
        return f"{megabytes:.1f}".removesuffix(".0") + "\u00a0MB"
    text = f"{megabytes:.1f}".replace(".", ",").removesuffix(",0")
    return f"{text}\u00a0Mo"


def _head(upload) -> bytes:
    upload.seek(0)
    head = upload.read(HEAD_BYTES)
    upload.seek(0)
    return head


def _check(upload, limit: int, accepted: dict, refused: dict, unknown: str) -> str:
    if upload.size > limit:
        raise forms.ValidationError(gettext("%(limit)s au plus\u00a0: ce fichier fait %(size)s.") % {
            "limit": size_text(limit), "size": size_text(upload.size)})
    found = sniff(_head(upload))
    if found in accepted:
        return accepted[found]
    raise forms.ValidationError(refused.get(found, unknown))


def audio_extension(upload) -> str:
    """L'extension à donner au son envoyé ; `ValidationError` qui dit quoi faire s'il ne convient pas."""
    return _check(upload, settings.MAX_AUDIO_UPLOAD_BYTES, AUDIO_EXTENSIONS, AUDIO_REFUSED,
                  gettext("Ce fichier n'est pas un fichier audio lisible\u00a0: choisissez un MP3, un M4A, un OGG ou un WAV."))


def video_extension(upload) -> str:
    return _check(upload, settings.MAX_VIDEO_UPLOAD_BYTES, VIDEO_EXTENSIONS, VIDEO_REFUSED,
                  gettext("Ce fichier n'est pas une vidéo lisible\u00a0: choisissez une vidéo MP4."))
