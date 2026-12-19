from django import forms

from .facility_access import patient_queryset_for_user, filter_patient_linked_queryset
from .models import ClinicalEncounter, Doctor, ImagingOrder, Patient


class ImagingOrderForm(forms.ModelForm):
    class Meta:
        model = ImagingOrder
        fields = (
            "patient", "ordering_doctor", "encounter", "modality",
            "body_site", "procedure_name", "clinical_indication", "priority",
        )
        widgets = {
            "patient": forms.Select(attrs={"class": "form-select"}),
            "ordering_doctor": forms.Select(attrs={"class": "form-select"}),
            "encounter": forms.Select(attrs={"class": "form-select"}),
            "modality": forms.Select(attrs={"class": "form-select"}),
            "body_site": forms.TextInput(attrs={"class": "form-control"}),
            "procedure_name": forms.TextInput(attrs={"class": "form-control"}),
            "clinical_indication": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "priority": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["patient"].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by("last_name", "first_name")
        self.fields["ordering_doctor"].queryset = Doctor.objects.filter(
            is_available=True
        ).order_by("last_name", "first_name")
        self.fields["encounter"].queryset = filter_patient_linked_queryset(
            user,
            ClinicalEncounter.objects.filter(
                status=ClinicalEncounter.Status.SIGNED
            ).select_related("patient", "doctor"),
        ).order_by("-created_at")
        self.fields["encounter"].required = False

    def clean(self):
        cleaned = super().clean()
        patient = cleaned.get("patient")
        doctor = cleaned.get("ordering_doctor")
        encounter = cleaned.get("encounter")
        if encounter and patient and encounter.patient_id != patient.pk:
            self.add_error("encounter", "Select a signed encounter belonging to this patient.")
        if encounter and doctor and encounter.doctor_id != doctor.pk:
            self.add_error("ordering_doctor", "The ordering doctor must match the selected encounter.")
        return cleaned


class ImagingScheduleForm(forms.Form):
    scheduled_for = forms.DateTimeField(
        input_formats=("%Y-%m-%dT%H:%M",),
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )


class ImagingCancellationForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2})
    )


class ImagingReportForm(forms.Form):
    technique = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
    findings = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 6})
    )
    impression = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3})
    )
    recommendations = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
