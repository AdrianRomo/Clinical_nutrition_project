"""Unit tests for the deterministic scoring module (no DB needed)."""

from datetime import date

import pytest

from nrq.scoring import (
    REASSESS_HIGH_DAYS,
    REASSESS_MEDIUM_DAYS,
    REASSESS_ROUTINE_DAYS,
    age_adjustment,
    calc_bmi,
    must_bmi_score,
    must_weight_loss_score,
    score_must,
    score_nrs2002,
)
from nrq.models import RiskCategory


# --- NRS-2002 ---
def test_nrs_all_no_is_low_risk_no_referral():
    r = score_nrs2002(bmi_low="no", weight_loss="no", reduced_intake="no", severely_ill="no")
    assert r.risk_category == RiskCategory.LOW
    assert r.total_score == 0
    assert r.referral_recommended is False
    assert r.reassess_offset_days == REASSESS_ROUTINE_DAYS


def test_nrs_unknown_triggers_final_scoring():
    # Any "unknown" must move past pre-screen into final scoring.
    r = score_nrs2002(
        bmi_low="no", weight_loss="unknown", reduced_intake="no", severely_ill="no",
        nutritional_impairment=1, disease_severity=1,
    )
    assert r.total_score == 2
    assert r.risk_category == RiskCategory.LOW
    assert r.referral_recommended is False


def test_nrs_high_risk_creates_referral():
    r = score_nrs2002(
        bmi_low="yes", weight_loss="yes", reduced_intake="yes", severely_ill="yes",
        nutritional_impairment=2, disease_severity=1,
    )
    assert r.total_score == 3
    assert r.risk_category == RiskCategory.HIGH
    assert r.referral_recommended is True
    assert r.reassess_offset_days == REASSESS_HIGH_DAYS


@pytest.mark.parametrize("age,expected", [(69, 0), (70, 1), (85, 1), (None, 0)])
def test_age_adjustment(age, expected):
    assert age_adjustment(age) == expected


def test_nrs_age_adjustment_tips_into_high_risk():
    # 1 + 1 + age(1) = 3 -> high
    r = score_nrs2002(
        bmi_low="yes", weight_loss="no", reduced_intake="no", severely_ill="no",
        nutritional_impairment=1, disease_severity=1, age=82,
    )
    assert r.total_score == 3
    assert r.risk_category == RiskCategory.HIGH


# --- MUST ---
def test_calc_bmi():
    assert calc_bmi(170, 72) == 24.9
    assert calc_bmi(0, 72) is None


@pytest.mark.parametrize("bmi,score", [(25, 0), (20.1, 0), (20, 1), (18.5, 1), (18.4, 2)])
def test_must_bmi_score_boundaries(bmi, score):
    assert must_bmi_score(bmi) == score


@pytest.mark.parametrize("pct,score", [(4.9, 0), (5, 1), (10, 1), (10.1, 2)])
def test_must_weight_loss_boundaries(pct, score):
    assert must_weight_loss_score(pct) == score


def test_must_low_risk():
    r = score_must(height_cm=170, weight_kg=72, weight_loss_percent=2, acute_disease_effect=False)
    assert r.total_score == 0
    assert r.risk_category == RiskCategory.LOW
    assert r.referral_recommended is False


def test_must_medium_risk_schedules_task():
    r = score_must(height_cm=170, weight_kg=57, weight_loss_percent=2, acute_disease_effect=False)
    assert r.total_score == 1  # BMI 19.7 -> 1
    assert r.risk_category == RiskCategory.MEDIUM
    assert r.referral_recommended is False
    assert r.task["due_offset_days"] == REASSESS_MEDIUM_DAYS


def test_must_high_risk_creates_referral():
    r = score_must(height_cm=170, weight_kg=48, weight_loss_percent=12, acute_disease_effect=True)
    assert r.total_score >= 2
    assert r.risk_category == RiskCategory.HIGH
    assert r.referral_recommended is True
    assert r.reassess_offset_days == REASSESS_HIGH_DAYS


# --- reassessment due date calc ---
def test_reassessment_due_date():
    r = score_nrs2002(bmi_low="no", weight_loss="no", reduced_intake="no", severely_ill="no")
    assert r.reassessment_due(date(2026, 1, 1)) == date(2026, 1, 8)
