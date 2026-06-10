from datetime import date

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import queries
from .demo import ROLE_TO_USERNAME, ensure_maria, ensure_seed
from .export import screening_json_dict, screening_pdf_bytes
from .forms import (
    MUSTForm,
    NoteForm,
    NRS2002Form,
    PatientForm,
    ReferralUpdateForm,
    TaskForm,
)
from .models import (
    FollowUpTask,
    Patient,
    Referral,
    ReferralStatus,
    RiskCategory,
    Screening,
    ScreeningType,
    TaskStatus,
)
from .permissions import role_required
from .scoring import score_must, score_nrs2002
from .services import apply_result


# --------------------------------------------------------------------------- #
# Public / demo entry
# --------------------------------------------------------------------------- #
def landing(request):
    today = date.today()
    return render(request, "nrq/landing.html", {"metrics": queries.dashboard_stats(today)})


def pricing(request):
    return render(request, "nrq/pricing.html")


def demo_login(request, role):
    """One-click demo login for a role. Demo mode only; auto-seeds if needed."""
    if not settings.DEMO_MODE:
        raise Http404("Demo mode is disabled.")
    ensure_seed()
    username = ROLE_TO_USERNAME.get(role)
    if not username:
        return redirect("login")
    from django.contrib.auth.models import User

    user = User.objects.filter(username=username).first()
    if user:
        login(request, user)
        messages.success(request, f"Signed in to the demo as {role.title()}.")
        return redirect("dashboard")
    return redirect("login")


@login_required
def demo_scenario(request):
    """Guided 5-minute demo walkthrough centered on patient Maria Gonzalez."""
    maria = ensure_maria()
    return render(request, "nrq/demo_scenario.html", {
        "maria": maria,
        "latest": maria.latest_screening(),
    })


# --------------------------------------------------------------------------- #
# Dashboard
# --------------------------------------------------------------------------- #
@login_required
def dashboard(request):
    today = date.today()
    open_refs = queries.filter_referrals({"filter": "open"}, today=today)
    snapshot = {
        "new": open_refs.filter(status=ReferralStatus.NEW).count(),
        "in_review": open_refs.filter(status=ReferralStatus.IN_REVIEW).count(),
        "intervention": open_refs.filter(status=ReferralStatus.INTERVENTION_STARTED).count(),
        "overdue": open_refs.filter(reassessment_due__lt=today).count(),
    }
    high_priority = (
        Screening.objects.select_related("patient")
        .filter(risk_category=RiskCategory.HIGH)
        .order_by("-created_at")[:6]
    )
    ctx = {
        "stats": queries.dashboard_stats(today),
        "high_priority": high_priority,
        "snapshot": snapshot,
        "open_referrals": open_refs[:6],
        "reassess": queries.reassessment_today(today),
    }
    return render(request, "nrq/dashboard.html", ctx)


# --------------------------------------------------------------------------- #
# Reports & settings
# --------------------------------------------------------------------------- #
@login_required
def reports(request):
    return render(request, "nrq/reports.html", {"r": queries.report_data()})


@login_required
def settings_page(request):
    return render(request, "nrq/settings.html")


# --------------------------------------------------------------------------- #
# Patients
# --------------------------------------------------------------------------- #
@login_required
def patient_list(request):
    q = request.GET.get("q", "").strip()
    patients = Patient.objects.all()
    if q:
        patients = patients.filter(last_name__icontains=q) | patients.filter(mrn__icontains=q)
    return render(request, "nrq/patient_list.html", {"patients": patients.distinct(), "q": q})


@role_required("Nurse")
def patient_create(request):
    form = PatientForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        patient = form.save()
        messages.success(request, f"Patient {patient.full_name} created.")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "nrq/patient_form.html", {"form": form, "title": "New Patient"})


@role_required("Nurse")
def patient_edit(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    form = PatientForm(request.POST or None, instance=patient)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Patient updated.")
        return redirect("patient_detail", pk=patient.pk)
    return render(request, "nrq/patient_form.html",
                  {"form": form, "title": f"Edit {patient.full_name}"})


@login_required
def patient_detail(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    ctx = {
        "patient": patient,
        "today": date.today(),
        "screenings": patient.screenings.all()[:20],
        "referrals": patient.referrals.all(),
        "tasks": patient.tasks.filter(status=TaskStatus.OPEN),
        "alerts": queries.patient_alerts(patient),
        "notes": patient.notes.all()[:10],
    }
    return render(request, "nrq/patient_detail.html", ctx)


# --------------------------------------------------------------------------- #
# Screening
# --------------------------------------------------------------------------- #
@login_required
def screening_start(request):
    """Step 1 of the screening wizard: pick the patient to screen."""
    q = request.GET.get("q", "").strip()
    patients = Patient.objects.filter(is_active=True)
    if q:
        patients = patients.filter(last_name__icontains=q) | patients.filter(mrn__icontains=q)
    return render(request, "nrq/screening_start.html", {
        "patients": patients.distinct()[:25],
        "q": q,
    })


def _screening_form(screening_type, data=None):
    if screening_type == ScreeningType.MUST:
        return MUSTForm(data)
    return NRS2002Form(data)


@role_required("Nurse")
def new_screening(request, pk):
    patient = get_object_or_404(Patient, pk=pk)
    screening_type = (
        request.GET.get("screening_type") or request.GET.get("type") or ScreeningType.NRS2002
    )
    if screening_type not in ScreeningType.values:
        screening_type = ScreeningType.NRS2002

    if request.method == "POST":
        screening_type = request.POST.get("screening_type", screening_type)
        if screening_type not in ScreeningType.values:
            screening_type = ScreeningType.NRS2002
        form = _screening_form(screening_type, request.POST)
        if form.is_valid():
            screening = _save_screening(patient, screening_type, form.cleaned_data, request.user)
            return redirect("screening_result", pk=screening.pk)
    else:
        form = _screening_form(screening_type)

    ctx = {
        "patient": patient,
        "form": form,
        "screening_type": screening_type,
        "ScreeningType": ScreeningType,
    }
    # HTMX: swap only the form fieldset when the type selector changes.
    if request.headers.get("HX-Request"):
        return render(request, "nrq/_screening_fields.html", ctx)
    return render(request, "nrq/screening_form.html", ctx)


def _save_screening(patient, screening_type, cd, user):
    notes = cd.get("notes", "")
    if screening_type == ScreeningType.MUST:
        answers = {
            "height_cm": cd["height_cm"],
            "weight_kg": cd["weight_kg"],
            "weight_loss_percent": cd["weight_loss_percent"],
            "acute_disease_effect": cd["acute_disease_effect"],
        }
        result = score_must(
            height_cm=cd["height_cm"],
            weight_kg=cd["weight_kg"],
            weight_loss_percent=cd["weight_loss_percent"],
            acute_disease_effect=cd["acute_disease_effect"],
        )
    else:
        answers = {
            "bmi_low": cd["bmi_low"],
            "weight_loss": cd["weight_loss"],
            "reduced_intake": cd["reduced_intake"],
            "severely_ill": cd["severely_ill"],
            "nutritional_impairment": cd.get("nutritional_impairment") or 0,
            "disease_severity": cd.get("disease_severity") or 0,
        }
        result = score_nrs2002(
            bmi_low=cd["bmi_low"],
            weight_loss=cd["weight_loss"],
            reduced_intake=cd["reduced_intake"],
            severely_ill=cd["severely_ill"],
            nutritional_impairment=cd.get("nutritional_impairment") or 0,
            disease_severity=cd.get("disease_severity") or 0,
            age=patient.age(),
        )

    screening = Screening(
        patient=patient,
        screener=user,
        screening_type=screening_type,
        answers=answers,
        notes=notes,
    )
    apply_result(screening, result)
    return screening


@login_required
def screening_result(request, pk):
    screening = get_object_or_404(
        Screening.objects.select_related("patient", "screener"), pk=pk
    )
    return render(request, "nrq/screening_result.html", {
        "screening": screening,
        "referral": screening.referrals.first(),
        "breakdown": screening.score_breakdown.get("items", []),
    })


@login_required
def screening_pdf(request, pk):
    screening = get_object_or_404(Screening, pk=pk)
    pdf = screening_pdf_bytes(screening)
    resp = HttpResponse(pdf, content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="screening_{screening.pk}.pdf"'
    return resp


@login_required
def screening_json(request, pk):
    screening = get_object_or_404(Screening, pk=pk)
    resp = JsonResponse(screening_json_dict(screening), json_dumps_params={"indent": 2})
    resp["Content-Disposition"] = f'attachment; filename="screening_{screening.pk}.json"'
    return resp


# --------------------------------------------------------------------------- #
# Referral queue
# --------------------------------------------------------------------------- #
@login_required
def referral_queue(request):
    today = date.today()
    referrals = queries.filter_referrals(request.GET, today=today, user=request.user)
    wards = (
        Patient.objects.exclude(ward="").values_list("ward", flat=True).distinct().order_by("ward")
    )
    ctx = {
        "referrals": referrals,
        "today": today,
        "filters": queries.REFERRAL_FILTERS,
        "active_filter": request.GET.get("filter", "open"),
        "active_ward": request.GET.get("ward", ""),
        "wards": wards,
    }
    if request.headers.get("HX-Request"):
        return render(request, "nrq/_referral_table.html", ctx)
    return render(request, "nrq/referral_queue.html", ctx)


@login_required
def referral_detail(request, pk):
    referral = get_object_or_404(
        Referral.objects.select_related("patient", "screening", "assigned_dietitian"), pk=pk
    )
    return render(request, "nrq/referral_detail.html", {
        "referral": referral,
        "form": ReferralUpdateForm(instance=referral),
        "note_form": NoteForm(),
        "notes": referral.notes.all(),
        "tasks": referral.tasks.all(),
    })


def _mark_first_review(referral):
    if referral.first_reviewed_at is None:
        referral.first_reviewed_at = timezone.now()


@role_required("Dietitian")
@require_POST
def referral_update(request, pk):
    referral = get_object_or_404(Referral, pk=pk)
    form = ReferralUpdateForm(request.POST, instance=referral)
    if form.is_valid():
        ref = form.save(commit=False)
        _mark_first_review(ref)
        ref.save()
        messages.success(request, "Referral updated.")
    return redirect("referral_detail", pk=pk)


@role_required("Dietitian")
@require_POST
def referral_assign_self(request, pk):
    referral = get_object_or_404(Referral, pk=pk)
    referral.assigned_dietitian = request.user
    if referral.status == ReferralStatus.NEW:
        referral.status = ReferralStatus.IN_REVIEW
    _mark_first_review(referral)
    referral.save()
    if request.headers.get("HX-Request"):
        return render(request, "nrq/_referral_row.html",
                      {"referral": referral, "today": date.today()})
    return redirect("referral_detail", pk=pk)


@role_required("Dietitian")
@require_POST
def referral_add_note(request, pk):
    referral = get_object_or_404(Referral, pk=pk)
    form = NoteForm(request.POST)
    if form.is_valid():
        note = form.save(commit=False)
        note.patient = referral.patient
        note.referral = referral
        note.author = request.user
        note.save()
        messages.success(request, "Note added.")
    return redirect("referral_detail", pk=pk)


@role_required("Dietitian")
@require_POST
def referral_close(request, pk):
    referral = get_object_or_404(Referral, pk=pk)
    referral.status = ReferralStatus.CLOSED
    _mark_first_review(referral)
    referral.save()
    messages.success(request, "Referral closed.")
    return redirect("referral_detail", pk=pk)


# --------------------------------------------------------------------------- #
# Tasks & reassessment
# --------------------------------------------------------------------------- #
TASK_VIEWS = {
    "open": "All open",
    "mine": "My tasks",
    "today": "Due today",
    "overdue": "Overdue",
    "done": "Done",
}


@login_required
def task_list(request):
    today = date.today()
    view = request.GET.get("view", "open")
    tasks = FollowUpTask.objects.select_related("patient", "assigned_to")
    if view == "done":
        tasks = tasks.filter(status=TaskStatus.DONE)
    elif view == "mine":
        tasks = tasks.filter(status=TaskStatus.OPEN, assigned_to=request.user)
    elif view == "today":
        tasks = tasks.filter(status=TaskStatus.OPEN, due_date=today)
    elif view == "overdue":
        tasks = tasks.filter(status=TaskStatus.OPEN, due_date__lt=today)
    else:  # open
        view = "open"
        tasks = tasks.filter(status=TaskStatus.OPEN)
    return render(request, "nrq/task_list.html", {
        "tasks": tasks, "today": today, "views": TASK_VIEWS, "active_view": view,
    })


@login_required
def task_create(request):
    form = TaskForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Task created.")
        return redirect("task_list")
    return render(request, "nrq/task_form.html", {"form": form, "title": "New Task"})


@login_required
@require_POST
def task_done(request, pk):
    task = get_object_or_404(FollowUpTask, pk=pk)
    task.status = TaskStatus.DONE
    task.save()
    if request.headers.get("HX-Request"):
        return render(request, "nrq/_task_row.html", {"task": task})
    return redirect("task_list")


@login_required
def reassessment_today(request):
    return render(request, "nrq/reassessment_today.html", queries.reassessment_today())
