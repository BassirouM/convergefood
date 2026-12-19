from django.contrib import admin

from registry.models import CooperativeDocument, CooperativeSheet, SheetUpdate


@admin.register(CooperativeSheet)
class CooperativeSheetAdmin(admin.ModelAdmin):
    list_display = ("cooperative", "young_members", "area_ha", "storage_t", "last_assembly", "confirmed_at")
    search_fields = ("cooperative__name", "registration")
    raw_id_fields = ("confirmed_by",)


@admin.register(SheetUpdate)
class SheetUpdateAdmin(admin.ModelAdmin):
    list_display = ("cooperative", "status", "proposed_at", "decided_at", "decided_by")
    list_filter = ("status",)
    search_fields = ("cooperative__name", "note", "remark")
    raw_id_fields = ("proposed_by", "decided_by")


@admin.register(CooperativeDocument)
class CooperativeDocumentAdmin(admin.ModelAdmin):
    list_display = ("cooperative", "title", "category", "document_date", "uploaded_at")
    list_filter = ("category",)
    search_fields = ("cooperative__name", "title")
    raw_id_fields = ("uploaded_by",)
