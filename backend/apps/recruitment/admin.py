from django.contrib import admin

from .models import Application, Candidate, Job


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "department", "hiring_manager", "status", "closes_on")
    list_filter = ("company", "status")
    search_fields = ("title",)
    list_select_related = ("company", "department", "hiring_manager")
    readonly_fields = ("status", "approved_at", "approved_by", "created_at", "updated_at")


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "company")
    list_filter = ("company",)
    search_fields = ("full_name", "email")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate", "job", "status", "company", "created_at")
    list_filter = ("company", "status")
    search_fields = ("candidate__full_name", "candidate__email", "job__title")
    list_select_related = ("candidate", "job", "company")
    readonly_fields = ("status", "cv_file", "created_at", "updated_at")
