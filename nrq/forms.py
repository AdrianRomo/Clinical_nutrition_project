from django import forms

from .models import (
    ClinicalNote,
    FollowUpTask,
    Patient,
    Referral,
    ScreeningType,
    TriState,
)

# Shared Tailwind-ish input classes.
INPUT = "w-full rounded border border-slate-300 px-3 py-2 text-sm focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
SELECT = INPUT


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = [
            "first_name", "last_name", "mrn", "date_of_birth", "sex",
            "ward", "room_bed", "admission_date", "primary_diagnosis",
            "attending_clinician", "is_active",
        ]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date", "class": INPUT}),
            "admission_date": forms.DateInput(attrs={"type": "date", "class": INPUT}),
            "primary_diagnosis": forms.Textarea(attrs={"rows": 2, "class": INPUT}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name in ("date_of_birth", "admission_date", "primary_diagnosis", "is_active"):
                continue
            css = SELECT if isinstance(field.widget, forms.Select) else INPUT
            field.widget.attrs.setdefault("class", css)


TRISTATE_CHOICES = TriState.choices
SCORE_CHOICES = [(0, "0 — none"), (1, "1 — mild"), (2, "2 — moderate"), (3, "3 — severe")]


class ScreeningTypeForm(forms.Form):
    screening_type = forms.ChoiceField(
        choices=ScreeningType.choices,
        widget=forms.Select(attrs={"class": SELECT}),
    )


class NRS2002Form(forms.Form):
    # Pre-screen
    bmi_low = forms.ChoiceField(label="BMI < 20.5?", choices=TRISTATE_CHOICES,
                                widget=forms.Select(attrs={"class": SELECT}))
    weight_loss = forms.ChoiceField(label="Weight loss in last 3 months?", choices=TRISTATE_CHOICES,
                                    widget=forms.Select(attrs={"class": SELECT}))
    reduced_intake = forms.ChoiceField(label="Reduced dietary intake in last week?",
                                       choices=TRISTATE_CHOICES,
                                       widget=forms.Select(attrs={"class": SELECT}))
    severely_ill = forms.ChoiceField(label="Severely ill?", choices=TRISTATE_CHOICES,
                                     widget=forms.Select(attrs={"class": SELECT}))
    # Final (only relevant when pre-screen not all "no")
    nutritional_impairment = forms.TypedChoiceField(
        label="Nutritional impairment score", choices=SCORE_CHOICES, coerce=int, required=False,
        initial=0, widget=forms.Select(attrs={"class": SELECT}))
    disease_severity = forms.TypedChoiceField(
        label="Disease severity score", choices=SCORE_CHOICES, coerce=int, required=False,
        initial=0, widget=forms.Select(attrs={"class": SELECT}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2, "class": INPUT}))


class MUSTForm(forms.Form):
    height_cm = forms.FloatField(label="Height (cm)", min_value=30, max_value=260,
                                 widget=forms.NumberInput(attrs={"class": INPUT, "step": "0.1"}))
    weight_kg = forms.FloatField(label="Weight (kg)", min_value=1, max_value=500,
                                 widget=forms.NumberInput(attrs={"class": INPUT, "step": "0.1"}))
    weight_loss_percent = forms.FloatField(
        label="Unintentional weight loss (%)", min_value=0, max_value=100, initial=0,
        widget=forms.NumberInput(attrs={"class": INPUT, "step": "0.1"}))
    acute_disease_effect = forms.BooleanField(
        label="No nutritional intake (or likely none) for > 5 days?", required=False,
        widget=forms.CheckboxInput(attrs={"class": "h-4 w-4 rounded border-slate-300"}))
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2, "class": INPUT}))


class ReferralUpdateForm(forms.ModelForm):
    class Meta:
        model = Referral
        fields = ["status", "assigned_dietitian", "reassessment_due"]
        widgets = {
            "status": forms.Select(attrs={"class": SELECT}),
            "assigned_dietitian": forms.Select(attrs={"class": SELECT}),
            "reassessment_due": forms.DateInput(attrs={"type": "date", "class": INPUT}),
        }


class NoteForm(forms.ModelForm):
    class Meta:
        model = ClinicalNote
        fields = ["body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 2, "class": INPUT,
                                                  "placeholder": "Add a note…"})}


class TaskForm(forms.ModelForm):
    class Meta:
        model = FollowUpTask
        fields = ["patient", "task_type", "due_date", "priority", "assigned_to", "notes"]
        widgets = {
            "patient": forms.Select(attrs={"class": SELECT}),
            "task_type": forms.Select(attrs={"class": SELECT}),
            "due_date": forms.DateInput(attrs={"type": "date", "class": INPUT}),
            "priority": forms.Select(attrs={"class": SELECT}),
            "assigned_to": forms.Select(attrs={"class": SELECT}),
            "notes": forms.Textarea(attrs={"rows": 2, "class": INPUT}),
        }
