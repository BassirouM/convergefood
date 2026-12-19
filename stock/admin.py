from django.contrib import admin

from stock.models import StockItem, StockMovement, StockThreshold


@admin.register(StockItem)
class StockItemAdmin(admin.ModelAdmin):
    list_display = ("label", "code", "unit", "position")


@admin.register(StockThreshold)
class StockThresholdAdmin(admin.ModelAdmin):
    list_display = ("cooperative", "item", "threshold")
    list_filter = ("item",)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("day", "cooperative", "item", "kind", "reason", "quantity", "document", "kobo_id")
    list_filter = ("kind", "item", "cooperative")
    date_hierarchy = "day"
