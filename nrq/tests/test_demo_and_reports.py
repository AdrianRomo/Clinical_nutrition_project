"""Tests for new demo-mode, reports, and queue/task filtering behavior."""

from datetime import date, timedelta

import pytest

from nrq import queries
from nrq.models import (
    FollowUpTask,
    Referral,
    ReferralStatus,
    RiskCategory,
    Screening,
    ScreeningType,
    TaskPriority,
    TaskStatus,
    TaskType,
)
from nrq.scoring import score_must, score_nrs2002
from nrq.services import apply_result


def _high(patient, user):
    s = Screening(patient=patient, screener=user, screening_type=ScreeningType.MUST, answers={})
    apply_result(
        s,
        score_must(height_cm=170, weight_kg=48, weight_loss_percent=12, acute_disease_effect=True),
    )
    return s


# --- public landing ---
def test_landing_is_public(client, db):
    resp = client.get("/")
    assert resp.status_code == 200
    assert b"Catch nutrition risk" in resp.content


# --- one-click demo login ---
def test_demo_login_signs_in_and_seeds(client, db):
    resp = client.get("/demo/login/nurse/")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/dashboard/"
    # session is now authenticated -> dashboard renders
    assert client.get("/dashboard/").status_code == 200


def test_demo_login_unknown_role_redirects_to_login(client, db):
    resp = client.get("/demo/login/wizard/")
    assert resp.status_code == 302
    assert "login" in resp.headers["Location"]


# --- new queue filters ---
def test_referral_filter_new_and_mine(patient, nurse, dietitian):
    _high(patient, nurse)
    ref = Referral.objects.first()
    assert queries.filter_referrals({"filter": "new"}).count() == 1
    # not assigned yet
    assert queries.filter_referrals({"filter": "mine"}, user=dietitian).count() == 0
    ref.assigned_dietitian = dietitian
    ref.status = ReferralStatus.IN_REVIEW
    ref.save()
    assert queries.filter_referrals({"filter": "mine"}, user=dietitian).count() == 1
    # "new" no longer matches once moved to in_review
    assert queries.filter_referrals({"filter": "new"}).count() == 0


# --- task list views ---
def test_task_list_views(client, patient, nurse):
    today = date.today()
    FollowUpTask.objects.create(patient=patient, task_type=TaskType.WEIGHT_CHECK,
                                due_date=today - timedelta(days=1), assigned_to=nurse)
    FollowUpTask.objects.create(patient=patient, task_type=TaskType.WEIGHT_CHECK,
                                due_date=today, assigned_to=nurse)
    client.force_login(nurse)
    assert client.get("/tasks/?view=overdue").status_code == 200
    assert client.get("/tasks/?view=today").status_code == 200
    assert client.get("/tasks/?view=mine").status_code == 200


# --- reports aggregation ---
def test_report_data_counts(patient, nurse):
    _high(patient, nurse)
    r = queries.report_data()
    assert r["screenings_total"] == 1
    assert r["risk_distribution"][2]["key"] == "high"
    assert r["risk_distribution"][2]["count"] == 1
    assert any(w["count"] >= 1 for w in r["high_by_ward"])
    assert r["reassessment"]["completion_pct"] in range(0, 101)


def test_reports_page_renders(client, patient, nurse):
    _high(patient, nurse)
    client.force_login(nurse)
    assert client.get("/reports/").status_code == 200


# --- reassessment upcoming bucket ---
def test_reassessment_upcoming_bucket(patient, nurse):
    today = date.today()
    Screening.objects.create(
        patient=patient, screener=nurse, screening_type=ScreeningType.NRS2002,
        risk_category=RiskCategory.LOW, reassessment_due=today + timedelta(days=2),
    )
    buckets = queries.reassessment_today(today)
    assert buckets["upcoming"].count() == 1


# --- screening wizard entry ---
def test_screening_start_lists_patient(client, patient, nurse):
    client.force_login(nurse)
    resp = client.get("/screen/")
    assert resp.status_code == 200
    assert patient.last_name.encode() in resp.content
