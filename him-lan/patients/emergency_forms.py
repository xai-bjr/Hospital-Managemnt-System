from django import forms

from .facility_access import patient_queryset_for_user, filter_patient_linked_queryset
from .models import (
    Admission, Doctor, EmergencyTriageAssessment, EmergencyVisit, Patient,
)


class EmergencyVisitForm(forms.ModelForm):
    class Meta:
        model = EmergencyVisit
        fields = ("patient", "arrival_mode", "presenting_complaint")
        widgets = {
            "patient": forms.Select(attrs={"class": "form-select"}),
            "arrival_mode": forms.Select(attrs={"class": "form-select"}),
            "presenting_complaint": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["patient"].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by("last_name", "first_name")


class EmergencyTriageForm(forms.ModelForm):
    class Meta:
        model = EmergencyTriageAssessment
        fields = (
            "acuity", "presenting_details", "temperature_c", "heart_rate_bpm",
            "respiratory_rate_bpm", "systolic_bp_mmhg", "diastolic_bp_mmhg",
            "oxygen_saturation_pct", "pain_score",
        )
        widgets = {
            "acuity": forms.Select(attrs={"class": "form-select"}),
            "presenting_details": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if field.widget.__class__.__name__ not in {"Select", "Textarea"}:
                field.widget.attrs.update({"class": "form-control"})


class EmergencyTransitionForm(forms.Form):
    target_status = forms.ChoiceField(
        choices=(
            (EmergencyVisit.Status.WAITING, "Waiting"),
            (EmergencyVisit.Status.IN_TREATMENT, "In treatment"),
            (EmergencyVisit.Status.ADMITTED, "Admitted"),
            (EmergencyVisit.Status.DISCHARGED, "Discharged"),
            (EmergencyVisit.Status.TRANSFERRED, "Transferred"),
            (EmergencyVisit.Status.LEFT_WITHOUT_BEING_SEEN, "Left without being seen"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    assigned_doctor = forms.ModelChoiceField(
        queryset=Doctor.objects.none(), required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    admission = forms.ModelChoiceField(
        queryset=Admission.objects.none(), required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    disposition_note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    def __init__(self, *args, patient=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_doctor"].queryset = Doctor.objects.filter(
            is_available=True
        ).order_by("last_name", "first_name")
        admissions = Admission.objects.select_related("patient").filter(patient=patient) if patient else Admission.objects.none()
        self.fields["admission"].queryset = filter_patient_linked_queryset(user, admissions).order_by("-pk")
