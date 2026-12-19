from django import forms

from .facility_access import (
    doctor_queryset_for_user, facility_branch_queryset_for_user,
    facility_department_queryset_for_user, patient_queryset_for_user,
    theatre_queryset_for_user, user_can_assign_patient_scope,
)
from .models import (
    Doctor, OperatingTheatre, Patient, SurgicalCase,
)


class OperatingTheatreForm(forms.ModelForm):
    class Meta:
        model = OperatingTheatre
        fields = ("branch", "department", "name", "location", "is_active")
        widgets = {
            "branch": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "location": forms.TextInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["branch"].queryset = facility_branch_queryset_for_user(user)
        branch_id = self.data.get(self.add_prefix("branch")) or getattr(self.instance, "branch_id", None)
        self.fields["department"].queryset = facility_department_queryset_for_user(
            user, branch_id=branch_id or None
        )
        if self.fields["branch"].queryset.exists():
            self.fields["branch"].required = True

    def clean(self):
        cleaned = super().clean()
        branch = cleaned.get("branch")
        department = cleaned.get("department")
        if department and branch and department.branch_id != branch.pk:
            self.add_error("department", "Choose a department from the selected branch.")
        if branch and not user_can_assign_patient_scope(self.user, branch, department):
            self.add_error("branch", "You cannot manage theatres outside your assigned facility scope.")
        return cleaned


class SurgicalCaseForm(forms.ModelForm):
    class Meta:
        model = SurgicalCase
        fields = (
            "patient", "theatre", "surgeon", "anaesthetist",
            "planned_start", "planned_duration_minutes",
            "procedure_name", "clinical_indication",
        )
        widgets = {
            "patient": forms.Select(attrs={"class": "form-select"}),
            "theatre": forms.Select(attrs={"class": "form-select"}),
            "surgeon": forms.Select(attrs={"class": "form-select"}),
            "anaesthetist": forms.Select(attrs={"class": "form-select"}),
            "planned_start": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "planned_duration_minutes": forms.NumberInput(attrs={"class": "form-control", "min": 5, "max": 720}),
            "procedure_name": forms.TextInput(attrs={"class": "form-control"}),
            "clinical_indication": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["patient"].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by("last_name", "first_name")
        self.fields["theatre"].queryset = theatre_queryset_for_user(
            user, OperatingTheatre.objects.filter(is_active=True)
        )
        self.fields["surgeon"].queryset = doctor_queryset_for_user(
            user, Doctor.objects.filter(is_available=True)
        ).order_by("last_name", "first_name")
        self.fields["anaesthetist"].queryset = doctor_queryset_for_user(
            user, Doctor.objects.filter(is_available=True)
        ).order_by("last_name", "first_name")
        self.fields["anaesthetist"].required = False


class SurgicalChecklistForm(forms.Form):
    patient_identity_confirmed = forms.BooleanField(
        required=False, label="Patient identity was checked against the approved identifiers."
    )
    consent_record_reviewed = forms.BooleanField(
        required=False, label="The current consent record was reviewed."
    )
    procedure_and_site_confirmed = forms.BooleanField(
        required=False, label="The planned procedure and site were independently confirmed."
    )
    anaesthesia_review_recorded = forms.BooleanField(
        required=False, label="The required anaesthesia review was recorded."
    )
    blood_plan_reviewed = forms.BooleanField(
        required=False, label="The blood/component plan or documented decision was reviewed."
    )


class SurgicalTransitionForm(forms.Form):
    target_status = forms.ChoiceField(choices=(), widget=forms.Select(attrs={"class": "form-select"}))
    note = forms.CharField(required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}))

    def __init__(self, *args, surgical_case, **kwargs):
        super().__init__(*args, **kwargs)
        transitions = {
            SurgicalCase.Status.PLANNED: {
                SurgicalCase.Status.PREPARATION, SurgicalCase.Status.CANCELLED,
            },
            SurgicalCase.Status.PREPARATION: {
                SurgicalCase.Status.IN_THEATRE, SurgicalCase.Status.CANCELLED,
            },
            SurgicalCase.Status.IN_THEATRE: {SurgicalCase.Status.RECOVERY},
            SurgicalCase.Status.RECOVERY: {SurgicalCase.Status.COMPLETED},
        }
        allowed = transitions.get(surgical_case.status, set())
        self.fields["target_status"].choices = [
            (value, label) for value, label in SurgicalCase.Status.choices
            if value in allowed
        ]
