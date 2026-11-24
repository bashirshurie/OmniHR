from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    """Read-only: reviews change through the audited API workflow (BR-31, BR-36)."""

    list_display = ("employee", "period", "reviewer", "overall", "status", "company")
    list_filter = ("company", "status", "period")
    readonly_fields = [f.name for f in Review._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
