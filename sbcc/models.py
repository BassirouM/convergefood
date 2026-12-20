"""Module « Nutrition et conseils » : séances SBCC, messages de sensibilisation et conseils par filière.

Les séances arrivent par le formulaire Kobo « Séance SBCC ». Les messages et les conseils portent un texte, une photo,
un message audio et, pour un conseil, une vidéo. Les agences les proposent ; le PAM les valide avant leur publication
(voir `core/review.py`).
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass

from django.core.files.base import ContentFile
from django.db import models
from django.templatetags.static import static

from core import images, review
from core.media_files import size_text
from plans.constants import SECTORS
from plans.models import Cooperative

THEMES = {
    "nutrition": "Nutrition",
    "hygiene": "Hygiène",
    "post_recolte": "Après la récolte",
    "genre": "Femmes et décisions",
}
THEME_ICONS = {"nutrition": "domaine-nutrition", "hygiene": "goutte", "post_recolte": "stock",
               "genre": "domaine-femmes-jeunes"}
KINDS = {
    "causerie": "Causerie",
    "demonstration": "Démonstration culinaire",
    "visite": "Visite à domicile",
    "assemblee": "Séance en assemblée",
}
FACILITATORS = {
    "agent": "Agent du partenaire",
    "animatrice": "Animatrice du partenaire",
    "relais": "Relais communautaire",
    "pam": "Équipe nutrition du programme",
}
MONTHS_ALL_YEAR = ""


IMAGE_FOLDER = "sbcc"
AUDIO_FOLDER = "sbcc/audio"
VIDEO_FOLDER = "sbcc/video"
ADVICE_IMAGE_FOLDER = "sbcc/conseils"
# Langues des messages audio : le français et les langues parlées dans les trois régions du projet.
LANGUAGES = {
    "fr": "Français",
    "ff": "Fulfulde",
    "shu": "Arabe choa",
    "tui": "Toupouri",
    "mcn": "Massa",
    "maf": "Mafa",
    "kr": "Kanuri",
    "gya": "Gbaya",
    "mdd": "Mboum",
    "autre": "Autre langue",
}
# Formats acceptés pour l'image de l'équipe (noms donnés par Pillow ; « MPO » : photos de certains téléphones).
ACCEPTED_IMAGE_FORMATS = ("JPEG", "MPO", "PNG", "WEBP")
FULL_SIDE = 1200  # image de l'équipe : assez pour l'écran et pour la fiche imprimée
SMALL_SIDE = 480  # version légère, pour les téléphones
PHOTO_FOLDER = "sbcc/photos"  # fichiers statiques <code>.jpg (800 × 500) et <code>-480.webp (téléphones)
COMMONS = "https://commons.wikimedia.org/wiki/File:"
CC_BY_SA_4 = ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/deed.fr")


@dataclass(frozen=True)
class Photo:
    """Photo d'illustration sous licence libre (Wikimedia Commons), créditée sous l'image et dans docs/CREDITS_PHOTOS.md."""

    alt: str
    author: str
    license: str
    license_url: str
    source_url: str


def _commons(alt: str, author: str, file_name: str, licence: tuple[str, str] = CC_BY_SA_4) -> Photo:
    return Photo(alt, author, licence[0], licence[1], COMMONS + file_name)


# Une photo par message, pour la démonstration. L'équipe nutrition la remplace par son image validée
# (« Changer l'image ») avant un usage réel, notamment pour le consentement des personnes photographiées.
PHOTOS = {
    "NUT-01": _commons("Marché de Bafia, au Cameroun : plantains, légumes à feuilles et graines en vente.",
                       "Bediong", "Vegetable_Market_Scene_in_Bafia_-_Cameroon.jpg"),
    "NUT-02": _commons("Une mère allaite ses deux bébés, entourée de femmes et d'enfants.",
                       "Lomoraronald", "A_mother_breastfeeding_her_twin_children_in_South_Sudan.jpg"),
    "NUT-03": _commons("Deux tasses de bouillie épaisse de mil, avec une cuillère.",
                       "T.K. Naliaka", "Rouy_-_soungouf_millet_flour_porridge_5._with_fond%C3%A9_arraw_porridge.jpg"),
    "NUT-04": _commons("Plateau d'œufs de poule.", "Kondah", "Eggs_1.jpg"),
    "NUT-05": _commons("Sachet de sel iodé.", "Ethantrott", "Iodized_salt_packet.jpg"),
    "NUT-06": _commons("Trois femmes préparent un repas ensemble, dehors.", "Sid Mbog", "La_cuisine_au_village_-_5.jpg"),
    "HYG-01": _commons("Mains lavées au savon sous l'eau qui coule.",
                       "Olivier Moukodi", "Lavage_des_mains_%C3%A0_de_l%27eau_courante.jpg"),
    "HYG-02": _commons("Bidon d'eau fermé, muni d'un robinet, posé sur un tabouret.",
                       "SAgbley", "Veronica_Bucket_(gallon).jpg"),
    "REC-01": _commons("Trois hommes étalent le maïs en couche mince pour le sécher au soleil.",
                       "Cut angles", "Spreading_the_maize.jpg"),
    "REC-02": _commons("Formation au stockage du grain : un groupe autour de sacs de stockage.",
                       "ICIPE", "Icipe_orientation_grain_traders_Africa.jpg",
                       ("CC BY 2.0", "https://creativecommons.org/licenses/by/2.0/deed.fr")),
    "REC-03": _commons("Une femme trie des grains de maïs sur un van.",
                       "IRAKOZE Juliette", "Triage_des_graines_de_ma%C3%AFs.jpg"),
    "GEN-01": _commons("Une femme prend la parole au micro pendant une réunion publique.",
                       "AMISOM Public Information", "2015_10_Karan_Community_Policing-15_(21284479792).jpg",
                       ("CC0", "https://creativecommons.org/publicdomain/zero/1.0/deed.fr")),
}


def _size(stored) -> str:
    """« 350 ko » : ce que coûte le fichier à télécharger ; vide s'il manque."""
    if not stored:
        return ""
    try:
        return size_text(stored.size)
    except OSError:
        return ""


class MediaContent(review.Reviewed):
    """Ce qu'un message et un conseil ont en commun : la validation par la coordination et le message audio."""

    audio = models.FileField("message audio", upload_to=AUDIO_FOLDER, blank=True, max_length=120)
    audio_language = models.CharField("langue du message audio", max_length=10, choices=LANGUAGES.items(), blank=True)

    class Meta:
        abstract = True

    @property
    def _language(self) -> str:
        return "" if self.audio_language in ("", "autre") else LANGUAGES.get(self.audio_language, "").lower()

    @property
    def audio_label(self) -> str:
        """« Message audio en fulfulde »."""
        return f"Message audio en {self._language}" if self._language else "Message audio"

    @property
    def audio_short_label(self) -> str:
        return f"Audio en {self._language}" if self._language else "Audio"

    @property
    def audio_size(self) -> str:
        return _size(self.audio)


class SbccMessage(MediaContent):
    code = models.CharField("code", max_length=12, unique=True)
    theme = models.CharField("thème", max_length=20, choices=THEMES.items())
    title = models.CharField("titre", max_length=120)
    text = models.TextField("message")
    audience = models.CharField("public", max_length=80, blank=True)
    status = models.CharField("statut", max_length=80, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    image = models.FileField("image de l'équipe", upload_to=IMAGE_FOLDER, blank=True, max_length=120)
    image_small = models.FileField("image de l'équipe, version légère", upload_to=IMAGE_FOLDER, blank=True,
                                   max_length=120)

    class Meta:
        ordering = ["position", "code"]
        verbose_name = "message SBCC"
        verbose_name_plural = "messages SBCC"

    def __str__(self) -> str:
        return f"{self.code} {self.title}"

    @property
    def picture_url(self) -> str:
        """L'image de l'équipe si elle existe, sinon la photo d'illustration fournie, sinon rien."""
        if self.image:
            return self.image.url
        return static(f"{PHOTO_FOLDER}/{self.code.lower()}.jpg") if self.code in PHOTOS else ""

    @property
    def picture_small_url(self) -> str:
        """La version légère de la même image, pour les téléphones."""
        if self.image:
            return (self.image_small or self.image).url
        return static(f"{PHOTO_FOLDER}/{self.code.lower()}-{SMALL_SIDE}.webp") if self.code in PHOTOS else ""

    @property
    def picture_alt(self) -> str:
        if self.image:
            return f"Image du message « {self.title} »"
        photo = PHOTOS.get(self.code)
        return photo.alt if photo else ""

    @property
    def picture_credit(self) -> Photo | None:
        """Le crédit à écrire sous la photo fournie ; l'image de l'équipe n'en demande pas."""
        return None if self.image else PHOTOS.get(self.code)

    def replace_image(self, upload) -> None:
        """Enregistre l'image de l'équipe, réduite et sans métadonnées, avec sa version légère ; supprime l'ancienne.
        Lève `ValueError` si le fichier n'est pas une image lisible."""
        upload.seek(0)
        data = upload.read()
        full = images.reduce(data, FULL_SIDE, images.WEBP)
        small = images.reduce(data, SMALL_SIDE, images.WEBP)
        if full is None or small is None:
            raise ValueError("image illisible")
        old_names = [stored.name for stored in (self.image, self.image_small) if stored]
        stem = f"{self.code.lower()}-{secrets.token_hex(4)}"
        self.image.save(f"{stem}.webp", ContentFile(full), save=False)
        self.image_small.save(f"{stem}-{SMALL_SIDE}.webp", ContentFile(small), save=False)
        self.save(update_fields=["image", "image_small"])
        for name in old_names:
            self.image.storage.delete(name)

    def remove_image(self) -> None:
        """Remet la photo d'origine : les fichiers de l'équipe sont supprimés."""
        if not self.image:
            return
        for stored in (self.image, self.image_small):
            if stored:
                stored.delete(save=False)
        self.save(update_fields=["image", "image_small"])


class SbccSession(models.Model):
    """Une séance = une soumission du formulaire Kobo « Séance SBCC » (`kobo_id`)."""
    day = models.DateField("date")
    cooperative = models.ForeignKey(Cooperative, on_delete=models.PROTECT, related_name="sbcc_sessions")
    theme = models.CharField("thème", max_length=20, choices=THEMES.items())
    kind = models.CharField("type", max_length=20, choices=KINDS.items())
    messages = models.ManyToManyField(SbccMessage, related_name="sessions", blank=True, verbose_name="messages utilisés")
    facilitator = models.CharField("animée par", max_length=20, choices=FACILITATORS.items())
    women = models.PositiveIntegerField("participantes (femmes)", default=0)
    men = models.PositiveIntegerField("participants (hommes)", default=0)
    youth = models.PositiveIntegerField("dont jeunes de 15 à 35 ans", default=0)
    place = models.CharField("lieu", max_length=120, blank=True)
    notes = models.TextField("notes", blank=True)
    kobo_id = models.BigIntegerField("identifiant Kobo", unique=True, null=True, blank=True)
    submitted_by = models.CharField("saisi par (compte Kobo)", max_length=60, blank=True)
    entered_at = models.DateTimeField("saisi le", null=True, blank=True)

    class Meta:
        ordering = ["-day", "-kobo_id"]
        indexes = [models.Index(fields=["cooperative", "day"])]
        verbose_name = "séance SBCC"
        verbose_name_plural = "séances SBCC"

    def __str__(self) -> str:
        return f"{self.day} {self.cooperative.code} {self.theme}"

    @property
    def participants(self) -> int:
        return self.women + self.men


class CropAdvice(MediaContent):
    """Conseil pratique pour une filière, à une période de l'année (mois vides : toute l'année).
    Liens souples, par code, vers un article de stock et un produit suivi sur les marchés :
    le module fonctionne même si les modules Stocks ou Prix sont désactivés."""
    code = models.CharField("code", max_length=12, unique=True)
    sector = models.CharField("filière", max_length=20, choices=SECTORS.items())
    months = models.CharField("mois (numéros séparés par des virgules)", max_length=40, blank=True)
    title = models.CharField("titre", max_length=120)
    text = models.TextField("conseil")
    stock_item = models.CharField("article de stock lié", max_length=40, blank=True)
    price_product = models.CharField("produit suivi sur les marchés", max_length=40, blank=True)
    status = models.CharField("statut", max_length=80, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    image = models.FileField("photo", upload_to=ADVICE_IMAGE_FOLDER, blank=True, max_length=120)
    image_small = models.FileField("photo, version légère", upload_to=ADVICE_IMAGE_FOLDER, blank=True, max_length=120)
    video = models.FileField("vidéo", upload_to=VIDEO_FOLDER, blank=True, max_length=120)

    picture_credit = None  # les photos d'un conseil viennent des agences : pas de crédit à écrire

    class Meta:
        ordering = ["sector", "position", "code"]
        verbose_name = "conseil par filière"
        verbose_name_plural = "conseils par filière"

    def __str__(self) -> str:
        return f"{self.code} {self.title}"

    @property
    def month_list(self) -> list[int]:
        return sorted({int(part) for part in self.months.replace(";", ",").split(",") if part.strip().isdigit()
                       and 1 <= int(part) <= 12})

    @property
    def season(self) -> str:
        """« juin et juillet », « de mars à mai », « toute l'année »."""
        from sbcc.services import months_text

        return months_text(self.month_list)

    @property
    def picture_url(self) -> str:
        return self.image.url if self.image else ""

    @property
    def picture_small_url(self) -> str:
        return (self.image_small or self.image).url if self.image else ""

    @property
    def picture_alt(self) -> str:
        return f"Photo du conseil « {self.title} »" if self.image else ""

    @property
    def video_size(self) -> str:
        return _size(self.video)
