from django.contrib import admin

from .models import Offboarding


@admin.register(Offboarding)
class OffboardingAdmin(admin.ModelAdmin):
    """Read-only: offboarding changes go through the audited API workflow (BR-32, BR-36)."""

    list_display = ("employee", "company", "last_day", "reason", "status", "completed_at")
    list_filter = ("company", "status", "reason")
    readonly_fields = [f.name for f in Offboarding._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
