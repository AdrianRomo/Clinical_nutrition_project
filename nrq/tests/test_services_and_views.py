"""Integration tests: side-effects, queue filters, reassessment, exports."""

from datetime import date, timedelta

import pytest

from nrq import queries
from nrq.models import (
    FollowUpTask,
    Referral,
    RiskCategory,
    Screening,
    ScreeningType,
    TaskPriority,
    TaskStatus,
)
from nrq.scoring import score_must, score_nrs2002
from nrq.services import apply_result


def _make_screening(patient, user, result, stype):
    s = Screening(patient=patient, screener=user, screening_type=stype, answers={})
    apply_result(s, result)
    return s


# --- automatic referral creation ---
def test_high_risk_nrs_creates_referral_and_task(patient, nurse):
    result = score_nrs2002(
        bmi_low="yes", weight_loss="yes", reduced_intake="yes", severely_ill="yes",
        nutritional_impairment=3, disease_severity=3, age=patient.age(),
    )
    s = _make_screening(patient, nurse, result, ScreeningType.NRS2002)
    assert s.referral_created is True
    assert Referral.objects.filter(patient=patient, risk_category=RiskCategory.HIGH).count() == 1
    assert FollowUpTask.objects.filter(patient=patient).exists()


def test_low_risk_creates_no_referral(patient, nurse):
    result = score_nrs2002(bmi_low="no", weight_loss="no", reduced_intake="no", severely_ill="no")
    s = _make_screening(patient, nurse, result, ScreeningType.NRS2002)
    assert s.referral_created is False
    assert Referral.objects.count() == 0


def test_reassessment_due_persisted(patient, nurse):
    result = score_nrs2002(bmi_low="no", weight_loss="no", reduced_intake="no", severely_ill="no")
    s = _make_screening(patient, nurse, result, ScreeningType.NRS2002)
    assert s.reassessment_due == date.today() + timedelta(days=7)


# --- referral queue filters ---
def test_referral_queue_filters(patient, nurse):
    high = score_must(height_cm=170, weight_kg=48, weight_loss_percent=12, acute_disease_effect=True)
    _make_screening(patient, nurse, high, ScreeningType.MUST)

    assert queries.filter_referrals({"filter": "open"}).count() == 1
    assert queries.filter_referrals({"filter": "high"}).count() == 1
    assert queries.filter_referrals({"filter": "medium"}).count() == 0
    assert queries.filter_referrals({"filter": "today"}).count() == 1
    assert queries.filter_referrals({"filter": "closed"}).count() == 0
    # ward filter
    assert queries.filter_referrals({"filter": "open", "ward": "Med-Surg 3"}).count() == 1
    assert queries.filter_referrals({"filter": "open", "ward": "Nowhere"}).count() == 0


def test_overdue_filter(patient, nurse):
    high = score_must(height_cm=170, weight_kg=48, weight_loss_percent=12, acute_disease_effect=True)
    _make_screening(patient, nurse, high, ScreeningType.MUST)
    ref = Referral.objects.first()
    ref.reassessment_due = date.today() - timedelta(days=1)
    ref.save()
    assert queries.filter_referrals({"filter": "overdue"}).count() == 1


# --- reassessment today logic ---
def test_reassessment_today_buckets(patient, nurse):
    today = date.today()
    # due today
    s1 = score_nrs2002(bmi_low="no", weight_loss="no", reduced_intake="no", severely_ill="no")
    sc1 = _make_screening(patient, nurse, s1, ScreeningType.NRS2002)
    sc1.reassessment_due = today
    sc1.save()
    # overdue
    Screening.objects.create(
        patient=patient, screener=nurse, screening_type=ScreeningType.NRS2002,
        risk_category=RiskCategory.LOW, reassessment_due=today - timedelta(days=3),
    )
    # high-priority open task
    FollowUpTask.objects.create(
        patient=patient, task_type="dietitian_assessment",
        due_date=today, priority=TaskPriority.HIGH, status=TaskStatus.OPEN,
    )
    buckets = queries.reassessment_today(today)
    assert buckets["due_today"].count() == 1
    assert buckets["overdue"].count() == 1
    assert buckets["high_priority_tasks"].count() == 1


# --- export routes ---
def test_pdf_export_route(client, patient, nurse):
    result = score_nrs2002(bmi_low="no", weight_loss="no", reduced_intake="no", severely_ill="no")
    s = _make_screening(patient, nurse, result, ScreeningType.NRS2002)
    client.force_login(nurse)
    resp = client.get(f"/screenings/{s.pk}/pdf/")
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/pdf"
    assert resp.content[:4] == b"%PDF"


def test_json_export_route(client, patient, nurse):
    result = score_must(height_cm=170, weight_kg=48, weight_loss_percent=12, acute_disease_effect=True)
    s = _make_screening(patient, nurse, result, ScreeningType.MUST)
    client.force_login(nurse)
    resp = client.get(f"/screenings/{s.pk}/json/")
    assert resp.status_code == 200
    data = resp.json()
    for key in ["patient", "screening_type", "total_score", "risk_category",
                "referral_status", "reassessment_due", "created_at", "raw_answers"]:
        assert key in data
    assert data["patient"]["mrn"] == "T-001"
    assert data["risk_category"] == RiskCategory.HIGH


# --- screening view end-to-end (creates referral) ---
def test_new_screening_post_creates_high_risk_referral(client, patient, nurse):
    client.force_login(nurse)
    resp = client.post(
        f"/patients/{patient.pk}/screen/",
        {
            "screening_type": "nrs2002",
            "bmi_low": "yes", "weight_loss": "yes",
            "reduced_intake": "yes", "severely_ill": "yes",
            "nutritional_impairment": "3", "disease_severity": "3",
        },
    )
    assert resp.status_code == 302
    s = Screening.objects.get(patient=patient)
    assert s.risk_category == RiskCategory.HIGH
    assert Referral.objects.filter(patient=patient).exists()


def test_dashboard_counts(client, patient, nurse):
    high = score_must(height_cm=170, weight_kg=48, weight_loss_percent=12, acute_disease_effect=True)
    _make_screening(patient, nurse, high, ScreeningType.MUST)
    stats = queries.dashboard_stats()
    assert stats["open_referrals"] == 1
    assert stats["high_risk_patients"] == 1
