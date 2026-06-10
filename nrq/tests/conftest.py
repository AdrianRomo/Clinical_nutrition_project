from datetime import date, timedelta

import pytest
from django.contrib.auth.models import Group, User

from nrq.models import Patient, ROLES


@pytest.fixture
def roles(db):
    return {name: Group.objects.get_or_create(name=name)[0] for name in ROLES}


@pytest.fixture
def nurse(db, roles):
    u = User.objects.create_user("nurse1", password="pw")
    u.groups.add(roles["Nurse"])
    return u


@pytest.fixture
def dietitian(db, roles):
    u = User.objects.create_user("diet1", password="pw")
    u.groups.add(roles["Dietitian"])
    return u


@pytest.fixture
def patient(db):
    return Patient.objects.create(
        first_name="Test", last_name="Patient", mrn="T-001",
        date_of_birth=date(1950, 1, 1),  # elderly -> age adjustment
        ward="Med-Surg 3", room_bed="301-A",
        admission_date=date.today() - timedelta(days=2),
        primary_diagnosis="Demo (fake).",
    )
