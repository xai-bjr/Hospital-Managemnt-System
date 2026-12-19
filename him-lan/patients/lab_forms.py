from django import forms

from .facility_access import patient_queryset_for_user, filter_patient_linked_queryset
from .models import ClinicalEncounter, Doctor, LabTestCatalog, Patient


class LabOrderForm(forms.Form):
    patient = forms.ModelChoiceField(
        queryset=Patient.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    ordering_doctor = forms.ModelChoiceField(
        queryset=Doctor.objects.none(),
        widget=forms.Select(attrs={'class': 'form-select'}),
        label='Ordering doctor',
    )
    encounter = forms.ModelChoiceField(
        queryset=ClinicalEncounter.objects.none(), required=False,
        widget=forms.Select(attrs={'class': 'form-select'}),
    )
    tests = forms.ModelMultipleChoiceField(
        queryset=LabTestCatalog.objects.none(),
        widget=forms.SelectMultiple(attrs={'class': 'form-select', 'size': 8}),
        help_text='Select one or more active tests. Each receives a separate accession number.',
    )
    clinical_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        label='Order notes',
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['patient'].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by('last_name', 'first_name')
        self.fields['ordering_doctor'].queryset = Doctor.objects.filter(
            is_available=True
        ).order_by('last_name', 'first_name')
        self.fields['encounter'].queryset = filter_patient_linked_queryset(
            user,
            ClinicalEncounter.objects.filter(
                status=ClinicalEncounter.Status.SIGNED
            ).select_related('patient', 'doctor'),
        ).order_by('-created_at')
        self.fields['tests'].queryset = LabTestCatalog.objects.filter(
            is_active=True
        ).order_by('name')

    def clean(self):
        cleaned = super().clean()
        patient = cleaned.get('patient')
        doctor = cleaned.get('ordering_doctor')
        encounter = cleaned.get('encounter')
        tests = cleaned.get('tests')
        if encounter and patient and encounter.patient_id != patient.pk:
            self.add_error('encounter', 'Select an encounter belonging to this patient.')
        if encounter and doctor and encounter.doctor_id != doctor.pk:
            self.add_error('ordering_doctor', 'The ordering doctor must match the selected encounter.')
        if tests and len(tests) == 0:
            self.add_error('tests', 'Select at least one test.')
        return cleaned


class LabResultForm(forms.Form):
    result_value = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        help_text='Enter the observed result as reported by the laboratory. Do not add automated diagnosis or treatment advice.',
    )
    result_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        label='Laboratory notes',
    )


class LabCancellationForm(forms.Form):
    reason = forms.CharField(
        max_length=500,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
    )