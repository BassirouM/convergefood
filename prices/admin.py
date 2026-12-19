from django.contrib import admin

from prices.models import PriceProduct, PriceRecord


@admin.register(PriceProduct)
class PriceProductAdmin(admin.ModelAdmin):
    list_display = ("label", "code", "unit", "position")


@admin.register(PriceRecord)
class PriceRecordAdmin(admin.ModelAdmin):
    list_display = ("week", "market", "product", "price", "submitted_by", "kobo_id")
    list_filter = ("market", "product")
    date_hierarchy = "week"
