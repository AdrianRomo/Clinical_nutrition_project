from datetime import date

from django.conf import settings
from django.db import models
from django.urls import reverse


# --- Role helpers (roles modeled as Django auth Groups) ---
ROLE_NURSE = "Nurse"
ROLE_DIETITIAN = "Dietitian"
ROLE_ADMIN = "Admin"
ROLES = (ROLE_NURSE, ROLE_DIETITIAN, ROLE_ADMIN)


class TriState(models.TextChoices):
    YES = "yes", "Yes"
    NO = "no", "No"
    UNKNOWN = "unknown", "Unknown"


class Sex(models.TextChoices):
    FEMALE = "F", "Female"
    MALE = "M", "Male"
    OTHER = "O", "Other / Unspecified"


class ScreeningType(models.TextChoices):
    NRS2002 = "nrs2002", "NRS-2002"
    MUST = "must", "MUST"


class RiskCategory(models.TextChoices):
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"


class ReferralStatus(models.TextChoices):
    NEW = "new", "New"
    IN_REVIEW = "in_review", "In review"
    ASSESSMENT_SCHEDULED = "assessment_scheduled", "Nutrition assessment scheduled"
    INTERVENTION_STARTED = "intervention_started", "Intervention started"
    CLOSED = "closed", "Closed"
    NOT_APPROPRIATE = "not_appropriate", "Not appropriate / duplicate"


OPEN_REFERRAL_STATUSES = [
    ReferralStatus.NEW,
    ReferralStatus.IN_REVIEW,
    ReferralStatus.ASSESSMENT_SCHEDULED,
    ReferralStatus.INTERVENTION_STARTED,
]


class TaskType(models.TextChoices):
    NUTRITION_REASSESSMENT = "nutrition_reassessment", "Nutrition reassessment"
    DIETITIAN_ASSESSMENT = "dietitian_assessment", "Dietitian assessment"
    INTAKE_MONITORING = "intake_monitoring", "Intake monitoring"
    WEIGHT_CHECK = "weight_check", "Weight check"
    SUPPLEMENT_REVIEW = "supplement_review", "Supplement review"
    OTHER = "other", "Other"


class TaskPriority(models.TextChoices):
    LOW = "low", "Low"
    NORMAL = "normal", "Normal"
    HIGH = "high", "High"
    URGENT = "urgent", "Urgent"


class TaskStatus(models.TextChoices):
    OPEN = "open", "Open"
    DONE = "done", "Done"
    CANCELLED = "cancelled", "Cancelled"


class Patient(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    mrn = models.CharField("Medical record number", max_length=50, unique=True)
    date_of_birth = models.DateField()
    sex = models.CharField(max_length=1, choices=Sex.choices, default=Sex.OTHER)
    ward = models.CharField("Ward/unit", max_length=100, blank=True)
    room_bed = models.CharField("Room/bed", max_length=50, blank=True)
    admission_date = models.DateField()
    primary_diagnosis = models.TextField("Primary diagnosis / reason for admission", blank=True)
    attending_clinician = models.CharField(max_length=150, blank=True)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        indexes = [
            models.Index(fields=["mrn"]),
            models.Index(fields=["admission_date"]),
            models.Index(fields=["ward"]),
        ]

    def __str__(self):
        return f"{self.last_name}, {self.first_name} ({self.mrn})"

    def get_absolute_url(self):
        return reverse("patient_detail", args=[self.pk])

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def age(self, on=None):
        on = on or date.today()
        born = self.date_of_birth
        return on.year - born.year - ((on.month, on.day) < (born.month, born.day))

    def latest_screening(self):
        return self.screenings.order_by("-created_at").first()


class Screening(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="screenings")
    screener = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="screenings"
    )
    screening_type = models.CharField(max_length=20, choices=ScreeningType.choices)

    # Raw answers (JSON keeps both workflows flexible & auditable).
    answers = models.JSONField(default=dict)

    # Calculated outputs.
    total_score = models.IntegerField(default=0)
    score_breakdown = models.JSONField(default=dict)
    risk_category = models.CharField(max_length=10, choices=RiskCategory.choices)

    referral_created = models.BooleanField(default=False)
    reassessment_due = models.DateField(null=True, blank=True)
    recommended_action = models.CharField(max_length=255, blank=True)

    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["risk_category"]),
            models.Index(fields=["reassessment_due"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return f"{self.get_screening_type_display()} for {self.patient.mrn} ({self.created_at:%Y-%m-%d})"

    def get_absolute_url(self):
        return reverse("screening_result", args=[self.pk])


class Referral(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="referrals")
    screening = models.ForeignKey(
        Screening, on_delete=models.SET_NULL, null=True, blank=True, related_name="referrals"
    )
    status = models.CharField(
        max_length=30, choices=ReferralStatus.choices, default=ReferralStatus.NEW
    )
    assigned_dietitian = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="referrals",
    )
    risk_category = models.CharField(max_length=10, choices=RiskCategory.choices)
    reassessment_due = models.DateField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    first_reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["risk_category"]),
            models.Index(fields=["reassessment_due"]),
        ]

    def __str__(self):
        return f"Referral #{self.pk} {self.patient.mrn} [{self.get_status_display()}]"

    def get_absolute_url(self):
        return reverse("referral_detail", args=[self.pk])

    @property
    def is_open(self):
        return self.status in OPEN_REFERRAL_STATUSES


class FollowUpTask(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="tasks")
    screening = models.ForeignKey(
        Screening, on_delete=models.SET_NULL, null=True, blank=True, related_name="tasks"
    )
    referral = models.ForeignKey(
        Referral, on_delete=models.SET_NULL, null=True, blank=True, related_name="tasks"
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    task_type = models.CharField(max_length=30, choices=TaskType.choices)
    due_date = models.DateField()
    priority = models.CharField(
        max_length=10, choices=TaskPriority.choices, default=TaskPriority.NORMAL
    )
    status = models.CharField(max_length=10, choices=TaskStatus.choices, default=TaskStatus.OPEN)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_date", "-priority"]
        indexes = [
            models.Index(fields=["due_date"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.get_task_type_display()} for {self.patient.mrn} due {self.due_date}"


class ClinicalNote(models.Model):
    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="notes")
    referral = models.ForeignKey(
        Referral, on_delete=models.CASCADE, null=True, blank=True, related_name="notes"
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="notes"
    )
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Note by {self.author} on {self.patient.mrn}"
