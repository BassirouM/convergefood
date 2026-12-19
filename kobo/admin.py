from django.contrib import admin

from kobo.models import KoboExchange, MockSubmission, SyncRun


@admin.register(MockSubmission)
class MockSubmissionAdmin(admin.ModelAdmin):
    list_display = ("kobo_id", "asset_uid", "created_at", "updated_at")
    list_filter = ("asset_uid",)
    search_fields = ("kobo_id",)


@admin.register(SyncRun)
class SyncRunAdmin(admin.ModelAdmin):
    list_display = ("started_at", "mode", "received", "created", "updated", "unchanged", "error_count", "triggered_by")


@admin.register(KoboExchange)
class KoboExchangeAdmin(admin.ModelAdmin):
    list_display = ("at", "direction", "form", "operation", "count", "ok", "user")
    list_filter = ("direction", "form", "ok")
    readonly_fields = [field.name for field in KoboExchange._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
