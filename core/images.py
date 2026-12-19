"""Images allégées pour le réseau 3G.

Une photo de téléphone pèse plusieurs mégaoctets et contient souvent la position GPS de la prise de vue. La plateforme
n'en garde qu'une copie réduite, remise dans le bon sens, sans aucune métadonnée. L'original reste dans Kobo.
"""
from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

JPEG = "JPEG"
WEBP = "WEBP"
SAVE_OPTIONS = {
    JPEG: {"quality": 78, "optimize": True, "progressive": True},
    WEBP: {"quality": 72, "method": 4},
}
# Seuls ces lecteurs sont essayés : Pillow en connaît des dizaines, dont certains fragiles.
# Les photos « MPO » de certains téléphones sont lues par le lecteur JPEG.
READABLE_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_PIXELS = 60_000_000  # au-delà, le fichier n'est pas décodé : il occuperait trop de mémoire
PALETTE_MODES = ("P", "PA", "1")  # réduites sans lissage par Pillow : on les convertit d'abord
WHITE = (255, 255, 255)


def reduce(data: bytes, max_side: int, image_format: str = JPEG) -> bytes | None:
    """L'image réduite (plus grand côté de `max_side` pixels au plus, jamais agrandie), dans le bon sens et sans
    métadonnées. Renvoie None si le fichier n'est pas une image lisible."""
    try:
        with Image.open(BytesIO(data), formats=READABLE_FORMATS) as source:
            if source.width * source.height > MAX_PIXELS:
                logger.warning("Image trop grande pour être réduite : %s × %s pixels.", source.width, source.height)
                return None
            image = source.convert("RGBA") if source.mode in PALETTE_MODES else source
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            upright = ImageOps.exif_transpose(image)
            return _encode(_pixels_only(upright, keep_alpha=image_format == WEBP), image_format)
    except Exception as error:  # noqa: BLE001 : un fichier abîmé fait lever à Pillow des erreurs de toutes sortes
        logger.warning("Image illisible (%s) : %s", type(error).__name__, error)
        return None


def _pixels_only(image: Image.Image, keep_alpha: bool) -> Image.Image:
    """Une image neuve qui ne reprend que les pixels : aucune métadonnée (EXIF, XMP, commentaire) ne peut suivre.
    Sans transparence possible (JPEG), le dessin est posé sur fond blanc."""
    rgba = image.convert("RGBA")
    if keep_alpha and image.has_transparency_data:
        clean = Image.new("RGBA", rgba.size)
        clean.paste(rgba)
        return clean
    clean = Image.new("RGB", rgba.size, WHITE)
    clean.paste(rgba, mask=rgba.getchannel("A"))
    return clean


def _encode(image: Image.Image, image_format: str) -> bytes:
    buffer = BytesIO()
    image.save(buffer, image_format, **SAVE_OPTIONS[image_format])
    return buffer.getvalue()
