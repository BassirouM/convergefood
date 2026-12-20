"""Le module « Plans d'engagement » : ce qu'il apporte à la plateforme (voir `core/modules.py`)."""
from core.modules import AlertType, ModuleSpec, NavEntry
from kobo.registry import KoboForm

MODULE = ModuleSpec(
    "plans", "Plans d'engagement",
    "Engagements de chaque coopérative, visites de suivi, retards, tableau de bord et courriel du lundi.",
    "plans", order=10, urls="plans.urls", audience="Coordination, partenaires, coopératives, agences",
    nav=(
        NavEntry("dashboard", "Tableau de bord", "tableau-de-bord", "plans:dashboard", order=20, for_cooperatives=True, group="suivi"),
        NavEntry("plans", "Coopératives", "cooperative", "plans:list", order=30, group="suivi",
                 prefixes=("/engagements/", "/retards/", "/cooperatives/", "/import/")),
        NavEntry("declarations", "Déclarations", "message", "plans:declarations", order=82, group="verifier",
                 allowed="core.permissions.can_view_declarations", badge="plans.declarations.pending_count"),
    ),
    coop_tabs=(
        NavEntry("coop_plan", "Mon plan", "plans", "plans:coop_home", order=20, prefixes=("/plans/", "/engagements/")),
    ),
    record_tabs=(NavEntry("engagements", "Engagements", "plans", "plans:plan", order=10),
                 NavEntry("visites", "Visites", "telephone", "plans:plan_visits", order=20)),
    forms=(KoboForm(
        "suivi", "Suivi d'un engagement", "suivi_engagement", None, "aDemoSuiviEngagement27",
        "KOBO_MOCK_ASSET_UID", "KOBO_ASSET_UID", "kobo.sync.apply_followup", 41_730_000,
        "Visite d'un agent : état et valeur d'un engagement, commentaire, photo de preuve.",
        clear="kobo.sync.clear_followups",
        fields=("cooperative", "engagement", "date_visite", "etat", "valeur_atteinte", "commentaire", "photo"),
        xlsform="kobo.followup_form.xlsform",
    ),),
    alert_types=(AlertType("engagement_en_retard", "Engagement en retard", "attention"),
                 AlertType("echeance_proche", "Échéance dans les 14 jours", "horloge"),
                 AlertType("sans_visite", "Coopérative sans visite", "visites")),
    media={"preuves": "plans.media.photo_visible", "declarations": "plans.media.declaration_photo_visible"},
    hooks={"alerts": "plans.alerts.plan_alerts", "demo_checks": "core.demo.plan_checks",
           "demo_reset": "plans.demo.reset", "demo_finish": "plans.demo.finish",
           "home_summary": "plans.services.home_summary", "todo": "plans.todo.for_user",
           "coop_actions": "plans.todo.coop_actions", "coop_summary": "plans.services.coop_summary",
           "coverage": "plans.coverage.coverage",
           "references": "plans.reference.references"},
)
