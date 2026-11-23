from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("email", "full_name", "company", "role", "is_active", "must_change_password", "last_login")
    list_filter = ("company", "role", "is_active", "is_staff")
    list_select_related = ("company",)
    search_fields = ("email", "full_name")
    ordering = ("full_name",)
    exclude = ("password", "groups", "user_permissions")
    readonly_fields = ("last_login", "created_at", "updated_at")
