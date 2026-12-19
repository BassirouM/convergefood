from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from core.models import AccessRequest, AuditEntry, UserProfile

admin.site.site_title = "Administration ConvergeFood"
admin.site.index_title = "Données et comptes"


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False
    extra = 0


User = get_user_model()
admin.site.unregister(User)


@admin.register(User)
class ProfileUserAdmin(UserAdmin):
    inlines = [UserProfileInline]
    list_display = ("username", "profile_name", "profile_role", "is_active")

    @admin.display(description="nom affiché")
    def profile_name(self, user):
        return getattr(getattr(user, "profile", None), "display_name", "")

    @admin.display(description="profil")
    def profile_role(self, user):
        profile = getattr(user, "profile", None)
        return profile.get_role_display() if profile else ""


@admin.register(AccessRequest)
class AccessRequestAdmin(admin.ModelAdmin):
    list_display = ("user", "cooperative", "status", "created_at", "decided_by", "decided_at")
    list_filter = ("status", "cooperative")
    search_fields = ("user__username", "user__profile__display_name", "cooperative__name")
    raw_id_fields = ("user", "decided_by")


@admin.register(AuditEntry)
class AuditEntryAdmin(admin.ModelAdmin):
    """Journal des accès : lecture seule, même pour l'administration ; une ligne ne se modifie ni ne s'efface ici."""

    list_display = ("at", "action", "actor_name", "target_name", "cooperative", "detail")
    list_filter = ("action", "cooperative")
    search_fields = ("actor_name", "target_name", "cooperative__name", "detail")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
