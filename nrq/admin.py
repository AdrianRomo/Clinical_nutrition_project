from django.contrib import admin

from .models import ClinicalNote, FollowUpTask, Patient, Referral, Screening


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("mrn", "last_name", "first_name", "ward", "room_bed", "is_active")
    search_fields = ("mrn", "last_name", "first_name")
    list_filter = ("is_active", "ward", "sex")


@admin.register(Screening)
class ScreeningAdmin(admin.ModelAdmin):
    list_display = ("patient", "screening_type", "risk_category", "total_score",
                    "referral_created", "reassessment_due", "created_at")
    list_filter = ("screening_type", "risk_category", "referral_created")
    search_fields = ("patient__mrn", "patient__last_name")


@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "status", "risk_category", "assigned_dietitian",
                    "reassessment_due", "created_at")
    list_filter = ("status", "risk_category")
    search_fields = ("patient__mrn", "patient__last_name")


@admin.register(FollowUpTask)
class FollowUpTaskAdmin(admin.ModelAdmin):
    list_display = ("patient", "task_type", "priority", "status", "due_date", "assigned_to")
    list_filter = ("task_type", "priority", "status")


@admin.register(ClinicalNote)
class ClinicalNoteAdmin(admin.ModelAdmin):
    list_display = ("patient", "referral", "author", "created_at")
