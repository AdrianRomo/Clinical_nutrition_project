"""Reusable querysets for the queue, reassessment, and dashboard.

Centralized so the same logic is unit-tested once and reused by views.
"""

from collections import Counter
from datetime import date, timedelta

from django.db.models import Count

from .models import (
    OPEN_REFERRAL_STATUSES,
    FollowUpTask,
    Patient,
    Referral,
    ReferralStatus,
    RiskCategory,
    Screening,
    TaskPriority,
    TaskStatus,
    TaskType,
)

# Ordered queue filters shown as pills (key -> human label).
REFERRAL_FILTERS = {
    "open": "All open",
    "new": "New",
    "high": "High risk",
    "today": "Created today",
    "overdue": "Overdue",
    "mine": "My referrals",
    "closed": "Closed",
}


def filter_referrals(params, *, today=None, user=None):
    """Apply referral-queue filters from a request-params-like dict."""
    today = today or date.today()
    qs = Referral.objects.select_related("patient", "assigned_dietitian", "screening")

    f = params.get("filter", "open")
    if f == "high":
        qs = qs.filter(status__in=OPEN_REFERRAL_STATUSES, risk_category=RiskCategory.HIGH)
    elif f == "medium":
        qs = qs.filter(status__in=OPEN_REFERRAL_STATUSES, risk_category=RiskCategory.MEDIUM)
    elif f == "new":
        qs = qs.filter(status=ReferralStatus.NEW)
    elif f == "today":
        qs = qs.filter(created_at__date=today)
    elif f == "overdue":
        qs = qs.filter(status__in=OPEN_REFERRAL_STATUSES, reassessment_due__lt=today)
    elif f == "mine":
        qs = qs.filter(status__in=OPEN_REFERRAL_STATUSES)
        qs = qs.filter(assigned_dietitian=user) if user else qs.none()
    elif f == "closed":
        qs = qs.filter(status__in=[ReferralStatus.CLOSED, ReferralStatus.NOT_APPROPRIATE])
    else:  # "open"
        qs = qs.filter(status__in=OPEN_REFERRAL_STATUSES)

    ward = params.get("ward")
    if ward:
        qs = qs.filter(patient__ward=ward)

    return qs.order_by("-created_at")


def reassessment_today(today=None):
    """Patients/screenings/tasks that need attention today.

    Returns due-today screenings, overdue screenings, and open high-priority
    nutrition tasks.
    """
    today = today or date.today()

    due_today = (
        Screening.objects.select_related("patient")
        .filter(reassessment_due=today)
        .order_by("patient__last_name")
    )
    overdue = (
        Screening.objects.select_related("patient")
        .filter(reassessment_due__lt=today)
        .order_by("reassessment_due")
    )
    upcoming = (
        Screening.objects.select_related("patient")
        .filter(reassessment_due__gt=today, reassessment_due__lte=today + timedelta(days=3))
        .order_by("reassessment_due")
    )
    high_priority_tasks = (
        FollowUpTask.objects.select_related("patient")
        .filter(
            status=TaskStatus.OPEN,
            priority__in=[TaskPriority.HIGH, TaskPriority.URGENT],
        )
        .order_by("due_date")
    )
    return {
        "due_today": due_today,
        "overdue": overdue,
        "upcoming": upcoming,
        "high_priority_tasks": high_priority_tasks,
    }


def dashboard_stats(today=None):
    today = today or date.today()
    open_refs = Referral.objects.filter(status__in=OPEN_REFERRAL_STATUSES)
    return {
        "screened_today": Screening.objects.filter(created_at__date=today).count(),
        "open_referrals": open_refs.count(),
        "high_risk_patients": Screening.objects.filter(risk_category=RiskCategory.HIGH)
        .values("patient")
        .distinct()
        .count(),
        "reassess_today": Screening.objects.filter(reassessment_due=today).count(),
        "overdue_reassess": Screening.objects.filter(reassessment_due__lt=today).count(),
        # Average screening -> first referral review (placeholder metric).
        "avg_review_hours": _avg_review_hours(),
    }


def _avg_review_hours():
    reviewed = Referral.objects.filter(
        first_reviewed_at__isnull=False, screening__isnull=False
    ).select_related("screening")
    deltas = [
        (r.first_reviewed_at - r.screening.created_at).total_seconds() / 3600.0
        for r in reviewed
    ]
    if not deltas:
        return None
    return round(sum(deltas) / len(deltas), 1)


def report_data(today=None, days=14):
    """Aggregates for the Reports page. Pure ORM, no AI — audit-friendly counts."""
    today = today or date.today()
    start = today - timedelta(days=days - 1)

    # Screenings per day (zero-filled across the window).
    per_day = {
        row["created_at__date"]: row["n"]
        for row in Screening.objects.filter(created_at__date__gte=start)
        .values("created_at__date")
        .annotate(n=Count("id"))
    }
    screenings_by_day = [
        {"date": start + timedelta(days=i), "count": per_day.get(start + timedelta(days=i), 0)}
        for i in range(days)
    ]

    # Risk distribution across all screenings.
    risk_counts = {r: 0 for r in (RiskCategory.LOW, RiskCategory.MEDIUM, RiskCategory.HIGH)}
    for row in Screening.objects.values("risk_category").annotate(n=Count("id")):
        risk_counts[row["risk_category"]] = row["n"]
    risk_distribution = [
        {"label": "Low", "key": "low", "count": risk_counts.get(RiskCategory.LOW, 0)},
        {"label": "Medium", "key": "medium", "count": risk_counts.get(RiskCategory.MEDIUM, 0)},
        {"label": "High", "key": "high", "count": risk_counts.get(RiskCategory.HIGH, 0)},
    ]

    # Open referrals by status.
    status_counts = Counter()
    for r in Referral.objects.filter(status__in=OPEN_REFERRAL_STATUSES):
        status_counts[r.get_status_display()] += 1
    referrals_by_status = [{"label": k, "count": v} for k, v in status_counts.items()]

    # Reassessment completion (nutrition reassessment + dietitian assessment tasks).
    reassess_types = [TaskType.NUTRITION_REASSESSMENT, TaskType.DIETITIAN_ASSESSMENT]
    reassess_qs = FollowUpTask.objects.filter(task_type__in=reassess_types)
    done = reassess_qs.filter(status=TaskStatus.DONE).count()
    open_ct = reassess_qs.filter(status=TaskStatus.OPEN).count()
    overdue_ct = reassess_qs.filter(status=TaskStatus.OPEN, due_date__lt=today).count()
    total_re = done + open_ct
    completion_pct = round(100 * done / total_re) if total_re else 0

    # High-risk patients by ward (latest screening high).
    ward_counts = Counter()
    high = (
        Screening.objects.filter(risk_category=RiskCategory.HIGH)
        .select_related("patient")
        .values("patient", "patient__ward")
        .distinct()
    )
    for row in high:
        ward_counts[row["patient__ward"] or "Unassigned"] += 1
    high_by_ward = sorted(
        ({"ward": k, "count": v} for k, v in ward_counts.items()),
        key=lambda x: -x["count"],
    )

    return {
        "window_days": days,
        "screenings_by_day": screenings_by_day,
        "screenings_total": sum(d["count"] for d in screenings_by_day),
        "screenings_max": max((d["count"] for d in screenings_by_day), default=0),
        "risk_distribution": risk_distribution,
        "risk_total": sum(r["count"] for r in risk_distribution),
        "referrals_by_status": referrals_by_status,
        "reassessment": {
            "done": done, "open": open_ct, "overdue": overdue_ct,
            "completion_pct": completion_pct,
        },
        "high_by_ward": high_by_ward,
        "high_by_ward_max": max((w["count"] for w in high_by_ward), default=0),
    }


def patient_alerts(patient, today=None):
    """In-app alert strings for a patient."""
    today = today or date.today()
    alerts = []
    latest = patient.latest_screening()
    if latest and latest.risk_category == RiskCategory.HIGH:
        alerts.append(("high", "Patient has high nutrition risk."))
    overdue_ref = patient.referrals.filter(
        status__in=OPEN_REFERRAL_STATUSES, reassessment_due__lt=today
    ).exists()
    if overdue_ref:
        alerts.append(("warning", "Referral follow-up is overdue."))
    if latest and latest.reassessment_due and latest.reassessment_due <= today:
        alerts.append(("warning", "Reassessment is due today."))
    if not patient.screenings.exists() and patient.admission_date <= today - timedelta(days=7):
        alerts.append(("info", "Patient has not been screened in 7 days since admission."))
    return alerts
