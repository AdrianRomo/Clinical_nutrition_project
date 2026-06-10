"""Glue between the deterministic scoring module and the database models.

Keeps side-effects (creating referrals / tasks) out of the pure scoring code.
"""

from datetime import date, timedelta

from .models import FollowUpTask, Referral, ReferralStatus
from .scoring import ScoringResult


def apply_result(screening, result: ScoringResult, *, today=None):
    """Persist a ScoringResult onto a (saved) Screening and spawn side-effects.

    Creates a dietitian Referral when recommended and a FollowUpTask when the
    result specifies one. Returns (referral, task) — either may be None.
    """
    today = today or date.today()

    screening.total_score = result.total_score
    screening.risk_category = result.risk_category
    screening.score_breakdown = {"items": result.breakdown}
    screening.recommended_action = result.recommended_action
    screening.reassessment_due = result.reassessment_due(today)
    screening.referral_created = result.referral_recommended

    # Persist the screening first so FKs (referral/task -> screening) are valid.
    screening.save()

    referral = None
    if result.referral_recommended:
        referral = Referral.objects.create(
            patient=screening.patient,
            screening=screening,
            status=ReferralStatus.NEW,
            risk_category=result.risk_category,
            reassessment_due=screening.reassessment_due,
        )

    task = None
    if result.task:
        spec = result.task
        task = FollowUpTask.objects.create(
            patient=screening.patient,
            screening=screening,
            referral=referral,
            task_type=spec["task_type"],
            due_date=today + timedelta(days=spec["due_offset_days"]),
            priority=spec["priority"],
        )

    return referral, task
