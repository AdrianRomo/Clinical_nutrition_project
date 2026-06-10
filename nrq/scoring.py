"""Centralized, deterministic nutrition-risk scoring.

ALL scoring logic lives here. No AI/LLM. Pure functions, easy to unit-test
and to change when local policy changes. Views/models call into this module;
they never re-implement scoring.

Clinical note: this is decision *support*. It does not replace clinical
judgment or local hospital policy.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from .models import RiskCategory, ScreeningType, TaskPriority, TaskType, TriState

# Reassessment cadence (days) keyed to outcome severity.
REASSESS_HIGH_DAYS = 1
REASSESS_MEDIUM_DAYS = 3
REASSESS_ROUTINE_DAYS = 7

AGE_ADJUSTMENT_THRESHOLD = 70


@dataclass
class ScoringResult:
    """Deterministic output of a screening calculation."""

    screening_type: str
    total_score: int
    risk_category: str
    breakdown: list = field(default_factory=list)  # [{"label", "value"}]
    referral_recommended: bool = False
    reassess_offset_days: int = REASSESS_ROUTINE_DAYS
    recommended_action: str = ""
    # Optional follow-up task spec: {"task_type", "due_offset_days", "priority"}
    task: dict | None = None

    def reassessment_due(self, base=None):
        base = base or date.today()
        if self.reassess_offset_days is None:
            return None
        return base + timedelta(days=self.reassess_offset_days)


def _is_no(value):
    return str(value).strip().lower() == TriState.NO


# --------------------------------------------------------------------------- #
# NRS-2002-style
# --------------------------------------------------------------------------- #
NRS_PRESCREEN_KEYS = ("bmi_low", "weight_loss", "reduced_intake", "severely_ill")


def age_adjustment(age):
    """+1 point when patient is 70 or older."""
    return 1 if age is not None and age >= AGE_ADJUSTMENT_THRESHOLD else 0


def score_nrs2002(
    *,
    bmi_low,
    weight_loss,
    reduced_intake,
    severely_ill,
    nutritional_impairment=0,
    disease_severity=0,
    age=None,
):
    """Score an NRS-2002-style screening.

    Pre-screen answers are tri-state ("yes"/"no"/"unknown"). If all four are
    "no" -> low risk, routine reassessment. Otherwise the final score drives
    the outcome.
    """
    prescreen = {
        "BMI < 20.5": bmi_low,
        "Weight loss (last 3 months)": weight_loss,
        "Reduced intake (last week)": reduced_intake,
        "Severely ill": severely_ill,
    }
    all_no = all(_is_no(v) for v in (bmi_low, weight_loss, reduced_intake, severely_ill))

    breakdown = [{"label": f"Pre-screen — {k}", "value": str(v)} for k, v in prescreen.items()]

    if all_no:
        return ScoringResult(
            screening_type=ScreeningType.NRS2002,
            total_score=0,
            risk_category=RiskCategory.LOW,
            breakdown=breakdown,
            referral_recommended=False,
            reassess_offset_days=REASSESS_ROUTINE_DAYS,
            recommended_action="All pre-screen answers negative. Low risk. Re-screen in 7 days.",
        )

    nutritional_impairment = int(nutritional_impairment or 0)
    disease_severity = int(disease_severity or 0)
    age_points = age_adjustment(age)
    total = nutritional_impairment + disease_severity + age_points

    breakdown += [
        {"label": "Nutritional impairment score", "value": str(nutritional_impairment)},
        {"label": "Disease severity score", "value": str(disease_severity)},
        {"label": "Age ≥ 70 adjustment", "value": f"+{age_points}"},
    ]

    if total >= 3:
        return ScoringResult(
            screening_type=ScreeningType.NRS2002,
            total_score=total,
            risk_category=RiskCategory.HIGH,
            breakdown=breakdown,
            referral_recommended=True,
            reassess_offset_days=REASSESS_HIGH_DAYS,
            recommended_action=(
                "High nutrition risk (≥ 3). Automatic dietitian referral created. "
                "Reassess in 1 day unless the dietitian changes it."
            ),
            task={
                "task_type": TaskType.DIETITIAN_ASSESSMENT,
                "due_offset_days": REASSESS_HIGH_DAYS,
                "priority": TaskPriority.HIGH,
            },
        )

    return ScoringResult(
        screening_type=ScreeningType.NRS2002,
        total_score=total,
        risk_category=RiskCategory.LOW,
        breakdown=breakdown,
        referral_recommended=False,
        reassess_offset_days=REASSESS_ROUTINE_DAYS,
        recommended_action="Low/moderate risk (0–2). No automatic referral. Re-screen in 7 days.",
    )


# --------------------------------------------------------------------------- #
# MUST-style
# --------------------------------------------------------------------------- #
def calc_bmi(height_cm, weight_kg):
    """BMI from height in cm and weight in kg. Returns None if inputs invalid."""
    try:
        h = float(height_cm) / 100.0
        w = float(weight_kg)
    except (TypeError, ValueError):
        return None
    if h <= 0 or w <= 0:
        return None
    return round(w / (h * h), 1)


def must_bmi_score(bmi):
    if bmi is None:
        return 0
    if bmi > 20:
        return 0
    if bmi >= 18.5:
        return 1
    return 2


def must_weight_loss_score(percent):
    pct = float(percent or 0)
    if pct < 5:
        return 0
    if pct <= 10:
        return 1
    return 2


def must_acute_score(acute_disease_effect):
    return 2 if str(acute_disease_effect).strip().lower() in {"yes", "true", "1"} else 0


def score_must(*, height_cm, weight_kg, weight_loss_percent=0, acute_disease_effect=False):
    """Score a MUST-style screening."""
    bmi = calc_bmi(height_cm, weight_kg)
    bmi_pts = must_bmi_score(bmi)
    wl_pts = must_weight_loss_score(weight_loss_percent)
    acute_pts = must_acute_score(acute_disease_effect)
    total = bmi_pts + wl_pts + acute_pts

    breakdown = [
        {"label": "BMI", "value": "n/a" if bmi is None else f"{bmi}"},
        {"label": "BMI score", "value": str(bmi_pts)},
        {"label": f"Weight loss {float(weight_loss_percent or 0):g}%", "value": str(wl_pts)},
        {"label": "Acute disease score", "value": str(acute_pts)},
    ]

    if total >= 2:
        return ScoringResult(
            screening_type=ScreeningType.MUST,
            total_score=total,
            risk_category=RiskCategory.HIGH,
            breakdown=breakdown,
            referral_recommended=True,
            reassess_offset_days=REASSESS_HIGH_DAYS,
            recommended_action=(
                "High risk (≥ 2). Automatic dietitian referral created. Reassess tomorrow."
            ),
            task={
                "task_type": TaskType.DIETITIAN_ASSESSMENT,
                "due_offset_days": REASSESS_HIGH_DAYS,
                "priority": TaskPriority.HIGH,
            },
        )
    if total == 1:
        return ScoringResult(
            screening_type=ScreeningType.MUST,
            total_score=total,
            risk_category=RiskCategory.MEDIUM,
            breakdown=breakdown,
            referral_recommended=False,
            reassess_offset_days=REASSESS_MEDIUM_DAYS,
            recommended_action="Medium risk (1). Observe and document intake. Reassessment task in 3 days.",
            task={
                "task_type": TaskType.NUTRITION_REASSESSMENT,
                "due_offset_days": REASSESS_MEDIUM_DAYS,
                "priority": TaskPriority.NORMAL,
            },
        )
    return ScoringResult(
        screening_type=ScreeningType.MUST,
        total_score=total,
        risk_category=RiskCategory.LOW,
        breakdown=breakdown,
        referral_recommended=False,
        reassess_offset_days=REASSESS_ROUTINE_DAYS,
        recommended_action="Low risk (0). Routine care. Re-screen in 7 days.",
    )
