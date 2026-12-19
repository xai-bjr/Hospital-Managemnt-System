from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone

from .facility_access import patient_queryset_for_user, filter_patient_linked_queryset
from .models import Appointment, ClinicalEncounter, Doctor, Patient


class ClinicCheckInForm(forms.Form):
    patient = forms.ModelChoiceField(
        queryset=Patient.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    doctor = forms.ModelChoiceField(
        queryset=Doctor.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    appointment = forms.ModelChoiceField(
        queryset=Appointment.objects.none(), required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    reason = forms.CharField(
        required=False, max_length=255,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Optional visit reason'}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        self.fields['patient'].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by('last_name', 'first_name')
        self.fields['doctor'].queryset = Doctor.objects.filter(is_available=True).order_by('last_name', 'first_name')
        self.fields['appointment'].queryset = filter_patient_linked_queryset(
            user,
            Appointment.objects.filter(
                status=Appointment.Status.SCHEDULED,
                appointment_date__date=today,
                clinic_queue_entry__isnull=True,
            ).select_related('patient', 'doctor'),
        ).order_by('appointment_date')

    def clean(self):
        cleaned = super().clean()
        appointment = cleaned.get('appointment')
        patient = cleaned.get('patient')
        doctor = cleaned.get('doctor')
        if appointment and patient and appointment.patient_id != patient.pk:
            self.add_error('appointment', 'Select an appointment belonging to this patient.')
        if appointment and doctor and appointment.doctor_id != doctor.pk:
            self.add_error('appointment', 'Select the doctor booked for this appointment.')
        return cleaned


class ClinicalEncounterForm(forms.ModelForm):
    class Meta:
        model = ClinicalEncounter
        fields = (
            'chief_complaint', 'history_of_present_illness', 'medical_history_review',
            'examination', 'assessment', 'plan', 'follow_up_instructions', 'follow_up_date',
        )
        widgets = {
            'chief_complaint': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'history_of_present_illness': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'medical_history_review': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'examination': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'assessment': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'plan': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'follow_up_instructions': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
            'follow_up_date': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}),
        }

    def clean_follow_up_date(self):
        follow_up_date = self.cleaned_data.get('follow_up_date')
        if follow_up_date and follow_up_date < timezone.localdate():
            raise ValidationError('Follow-up date cannot be in the past.')
        return follow_up_date

class ClinicalEncounterAddendumForm(forms.Form):
    reason = forms.CharField(
        max_length=500,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )
    content = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 6}),
    )

    def clean_reason(self):
        value = self.cleaned_data["reason"].strip()
        if not value:
            raise ValidationError("Explain why this addendum is being added.")
        return value

    def clean_content(self):
        value = self.cleaned_data["content"].strip()
        if not value:
            raise ValidationError("Addendum content cannot be empty.")
        return value
