"""Demo-mode helpers: deterministic fake data, demo users, guided scenario.

NO real patient data — everything here is invented for demos and tests.
Used by both the `seed_demo` management command and the in-app one-click
demo login / "Run demo scenario" flow so a demo works without manual setup.
"""

import random
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.db import transaction

from .models import (
    ROLES,
    FollowUpTask,
    Patient,
    Screening,
    ScreeningType,
    TaskPriority,
    TaskType,
)
from .scoring import score_must, score_nrs2002
from .services import apply_result

DEMO_USERS = {
    "nurse_demo": ("Nurse", False),
    "dietitian_demo": ("Dietitian", False),
    "admin_demo": ("Admin", True),
}
ROLE_TO_USERNAME = {
    "nurse": "nurse_demo",
    "dietitian": "dietitian_demo",
    "admin": "admin_demo",
}

FAKE_PATIENTS = [
    ("Ava", "Whitfield", "F", "Med-Surg 3", "301-A", "Community-acquired pneumonia"),
    ("Liam", "Castellano", "M", "Med-Surg 3", "302-B", "COPD exacerbation"),
    ("Noah", "Brennan", "M", "ICU", "ICU-2", "Sepsis, post-op"),
    ("Mia", "Okonkwo", "F", "Oncology", "O-12", "Chemotherapy, poor intake"),
    ("Ethan", "Larsson", "M", "Geriatrics", "G-7", "Hip fracture, frailty"),
    ("Sofia", "Delgado", "F", "Geriatrics", "G-9", "Dementia, weight loss"),
    ("Jack", "Romano", "M", "Med-Surg 1", "101-A", "Elective hernia repair"),
    ("Emma", "Nakamura", "F", "Med-Surg 1", "104-C", "Pyelonephritis"),
    ("Lucas", "Abramowitz", "M", "Surgical", "S-5", "Bowel obstruction"),
    ("Olivia", "Fernandez", "F", "Oncology", "O-3", "GI malignancy, cachexia"),
]

# Guided scenario patient — intentionally left UNSCREENED so the demo can
# screen her live and watch the high-risk referral get created.
MARIA_MRN = "DEMO-MARIA"


def ensure_demo_users():
    """Create/refresh the three demo accounts and their role groups."""
    groups = {name: Group.objects.get_or_create(name=name)[0] for name in ROLES}
    out = {}
    for username, (role, is_staff) in DEMO_USERS.items():
        user, _ = User.objects.get_or_create(
            username=username,
            defaults={"email": f"{username}@example.test"},
        )
        user.set_password(settings.DEMO_PASSWORD)
        user.is_staff = is_staff
        user.is_superuser = is_staff
        user.save()
        user.groups.add(groups[role])
        out[username] = user
    return out


def ensure_maria():
    """The guided-scenario patient (recent weight loss, reduced intake)."""
    today = date.today()
    patient, _ = Patient.objects.get_or_create(
        mrn=MARIA_MRN,
        defaults=dict(
            first_name="Maria",
            last_name="Gonzalez",
            sex="F",
            ward="Med-Surg 2",
            room_bed="214-A",
            date_of_birth=today - timedelta(days=73 * 365),
            admission_date=today - timedelta(days=3),
            primary_diagnosis="Recent unintentional weight loss, reduced oral intake.",
            attending_clinician="Dr. A. Pearson",
        ),
    )
    return patient


@transaction.atomic
def seed_demo_data(reset=True):
    """Seed deterministic fake demo data. Returns a short summary string."""
    random.seed(42)
    today = date.today()

    users = ensure_demo_users()
    nurse = users["nurse_demo"]

    if reset:
        Patient.objects.all().delete()

    patients = []
    for i, (first, last, sex, ward, room, dx) in enumerate(FAKE_PATIENTS):
        age = random.choice([45, 58, 63, 71, 74, 80, 85, 88])
        patients.append(
            Patient.objects.create(
                first_name=first, last_name=last, mrn=f"DEMO-{1000 + i}",
                date_of_birth=today - timedelta(days=age * 365 + random.randint(0, 364)),
                sex=sex, ward=ward, room_bed=room,
                admission_date=today - timedelta(days=random.randint(0, 12)),
                primary_diagnosis=dx,
            )
        )

    high_specs = [
        dict(bmi_low="yes", weight_loss="yes", reduced_intake="yes", severely_ill="yes",
             nutritional_impairment=3, disease_severity=3),
        dict(bmi_low="yes", weight_loss="yes", reduced_intake="no", severely_ill="yes",
             nutritional_impairment=2, disease_severity=2),
    ]
    n_high = 0
    for idx, patient in enumerate(patients):
        if idx % 2 == 0:  # NRS-2002
            if n_high < 3:
                spec = high_specs[n_high % len(high_specs)]
                n_high += 1
            else:
                spec = dict(bmi_low="no", weight_loss="no", reduced_intake="no",
                            severely_ill="no", nutritional_impairment=0, disease_severity=0)
            result = score_nrs2002(age=patient.age(), **spec)
            answers, stype = {**spec}, ScreeningType.NRS2002
        else:  # MUST
            if n_high < 3:
                must_spec = dict(height_cm=170, weight_kg=48,
                                 weight_loss_percent=12, acute_disease_effect=True)
                n_high += 1
            else:
                must_spec = dict(height_cm=170, weight_kg=72,
                                 weight_loss_percent=2, acute_disease_effect=False)
            result = score_must(**must_spec)
            answers, stype = {**must_spec}, ScreeningType.MUST

        screening = Screening(patient=patient, screener=nurse, screening_type=stype,
                              answers=answers, notes="Demo screening (fake data).")
        apply_result(screening, result, today=today)

    for patient in patients[:5]:
        FollowUpTask.objects.get_or_create(
            patient=patient, task_type=TaskType.INTAKE_MONITORING,
            due_date=today + timedelta(days=random.randint(0, 2)),
            defaults={"priority": TaskPriority.NORMAL, "assigned_to": nurse},
        )

    ensure_maria()

    return (
        f"Seeded {len(patients)} patients, {Screening.objects.count()} screenings, "
        f"{n_high} high-risk referrals, {FollowUpTask.objects.count()} tasks "
        f"(+ guided patient Maria Gonzalez)."
    )


def ensure_seed():
    """Seed demo data only if the database looks empty (idempotent for demo login)."""
    ensure_demo_users()
    if not Patient.objects.exists():
        seed_demo_data(reset=False)
    else:
        ensure_maria()
