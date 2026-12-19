from django.contrib import admin

from plans.models import Commitment, Cooperative, FollowUp, ImportRun, Market, Partner, Plan, ProgressDeclaration


@admin.register(Partner)
class PartnerAdmin(admin.ModelAdmin):
    list_display = ("code", "name")


@admin.register(Market)
class MarketAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "position")


@admin.register(Cooperative)
class CooperativeAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "commune", "department", "sector", "partner", "members", "women_members")
    list_filter = ("region", "department", "sector", "partner")
    search_fields = ("code", "name", "commune")


class CommitmentInline(admin.TabularInline):
    model = Commitment
    extra = 0
    fields = ("code", "domain", "text", "owner_role", "target", "unit", "due_date")


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ("cooperative", "year", "title", "validated_on")
    list_filter = ("year",)
    inlines = [CommitmentInline]


@admin.register(Commitment)
class CommitmentAdmin(admin.ModelAdmin):
    list_display = ("code", "text", "domain", "due_date", "target", "unit")
    list_filter = ("domain", "plan__cooperative")
    search_fields = ("code", "text")


@admin.register(FollowUp)
class FollowUpAdmin(admin.ModelAdmin):
    list_display = ("kobo_id", "commitment", "visit_date", "state", "value", "submitted_by")
    list_filter = ("state", "submitted_by", "commitment__plan__cooperative")
    search_fields = ("kobo_id", "commitment__code", "comment")
    date_hierarchy = "visit_date"


@admin.register(ImportRun)
class ImportRunAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "filename", "ok", "commitments_created", "commitments_updated")


@admin.register(ProgressDeclaration)
class ProgressDeclarationAdmin(admin.ModelAdmin):
    """Déclarations d'avancement : lues ici ; elles se confirment ou se renvoient depuis la plateforme."""

    list_display = ("commitment", "state", "value", "status", "declared_by", "declared_at", "decided_by", "decided_at")
    list_filter = ("status", "commitment__plan__cooperative")
    search_fields = ("commitment__code", "commitment__text", "comment", "remark")
    readonly_fields = ("submission_uuid",)
