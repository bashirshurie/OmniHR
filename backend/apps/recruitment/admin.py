from django.contrib import admin

from .models import Application, Candidate, CandidateScore, Interview, Job, Offer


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


@admin.register(CandidateScore)
class CandidateScoreAdmin(admin.ModelAdmin):
    list_display = ("application", "scorer", "skills", "experience", "culture", "company")
    list_filter = ("company",)
    list_select_related = ("application__candidate", "application__job", "scorer", "company")


@admin.register(Interview)
class InterviewAdmin(admin.ModelAdmin):
    list_display = ("application", "interviewer", "scheduled_at", "duration_min", "status", "company")
    list_filter = ("company", "status", "mode")
    list_select_related = ("application__candidate", "application__job", "interviewer", "company")
    readonly_fields = ("status", "created_at", "updated_at")


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("application", "salary", "start_date", "status", "expires_at", "company")
    list_filter = ("company", "status")
    list_select_related = ("application__candidate", "application__job", "company")
    readonly_fields = (
        "status",
        "approved_by",
        "approved_at",
        "sent_at",
        "expires_at",
        "responded_at",
        "created_at",
        "updated_at",
    )
