from django import forms
from django.core.exceptions import ValidationError

from .facility_access import patient_queryset_for_user, filter_patient_linked_queryset
from .models import (
    Doctor, Medication, MedicationAdministration, MedicationBatch,
    MedicationPrescription, MedicationPrescriptionItem, MedicationStockMovement,
    Patient, ClinicalEncounter,
)


class MedicationForm(forms.ModelForm):
    class Meta:
        model = Medication
        fields = (
            "medication_code", "generic_name", "brand_name", "strength",
            "dosage_form", "default_route", "dispensing_unit", "is_active",
        )
        widgets = {
            "medication_code": forms.TextInput(attrs={"class": "form-control"}),
            "generic_name": forms.TextInput(attrs={"class": "form-control"}),
            "brand_name": forms.TextInput(attrs={"class": "form-control"}),
            "strength": forms.TextInput(attrs={"class": "form-control"}),
            "dosage_form": forms.TextInput(attrs={"class": "form-control"}),
            "default_route": forms.TextInput(attrs={"class": "form-control"}),
            "dispensing_unit": forms.TextInput(attrs={"class": "form-control"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class MedicationBatchForm(forms.ModelForm):
    class Meta:
        model = MedicationBatch
        fields = ("medication", "lot_code", "expiry_date", "storage_location")
        widgets = {
            "medication": forms.Select(attrs={"class": "form-select"}),
            "lot_code": forms.TextInput(attrs={"class": "form-control"}),
            "expiry_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "storage_location": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["medication"].queryset = Medication.objects.filter(is_active=True).order_by("generic_name")


class PharmacyStockMovementForm(forms.Form):
    batch = forms.ModelChoiceField(
        queryset=MedicationBatch.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    movement_type = forms.ChoiceField(
        choices=(
            (MedicationStockMovement.MovementType.RECEIPT, "Receive stock"),
            (MedicationStockMovement.MovementType.ADJUSTMENT_IN, "Adjustment in"),
            (MedicationStockMovement.MovementType.ADJUSTMENT_OUT, "Adjustment out"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    quantity = forms.IntegerField(min_value=1, widget=forms.NumberInput(attrs={"class": "form-control", "min": 1}))
    reference = forms.CharField(max_length=100, required=False, widget=forms.TextInput(attrs={"class": "form-control"}))
    notes = forms.CharField(max_length=500, required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["batch"].queryset = MedicationBatch.objects.select_related("medication").order_by("medication__generic_name", "lot_code")

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("movement_type") in {
            MedicationStockMovement.MovementType.ADJUSTMENT_IN,
            MedicationStockMovement.MovementType.ADJUSTMENT_OUT,
        } and not cleaned.get("notes", "").strip():
            self.add_error("notes", "Explain every manual stock adjustment.")
        return cleaned


class MedicationPrescriptionForm(forms.ModelForm):
    class Meta:
        model = MedicationPrescription
        fields = ("patient", "encounter", "prescriber")
        widgets = {
            "patient": forms.Select(attrs={"class": "form-select"}),
            "encounter": forms.Select(attrs={"class": "form-select"}),
            "prescriber": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["patient"].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by("last_name", "first_name")
        self.fields["encounter"].queryset = filter_patient_linked_queryset(
            user,
            ClinicalEncounter.objects.select_related("patient").filter(
                status=ClinicalEncounter.Status.SIGNED
            ),
        ).order_by("-pk")
        self.fields["encounter"].required = False
        self.fields["prescriber"].queryset = Doctor.objects.order_by("last_name", "first_name")


class MedicationPrescriptionItemForm(forms.ModelForm):
    class Meta:
        model = MedicationPrescriptionItem
        fields = (
            "medication", "dose_text", "route", "frequency_text",
            "duration_days", "quantity", "instructions",
        )
        widgets = {
            "medication": forms.Select(attrs={"class": "form-select"}),
            "dose_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Prescriber-entered dose"}),
            "route": forms.TextInput(attrs={"class": "form-control"}),
            "frequency_text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Prescriber-entered schedule"}),
            "duration_days": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 365}),
            "quantity": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "instructions": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["medication"].queryset = Medication.objects.filter(is_active=True).order_by("generic_name", "strength")


class AllergyReviewForm(forms.Form):
    allergy_review_note = forms.CharField(
        label="Allergy and medication history review note",
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        help_text="Record what was reviewed. The system does not perform allergy or interaction checking.",
    )


class PrescriptionCancelForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}))


class MedicationDispenseForm(forms.Form):
    quantity = forms.IntegerField(min_value=1, widget=forms.NumberInput(attrs={"class": "form-control", "min": 1}))


class MedicationAdministrationForm(forms.ModelForm):
    class Meta:
        model = MedicationAdministration
        fields = (
            "admission", "scheduled_for", "status", "dose_administered",
            "route", "units_administered", "reason",
        )
        widgets = {
            "admission": forms.Select(attrs={"class": "form-select"}),
            "scheduled_for": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "dose_administered": forms.TextInput(attrs={"class": "form-control"}),
            "route": forms.TextInput(attrs={"class": "form-control"}),
            "units_administered": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "reason": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, prescription_item, **kwargs):
        super().__init__(*args, **kwargs)
        from .models import Admission
        self.fields["admission"].queryset = Admission.objects.filter(
            patient_id=prescription_item.prescription.patient_id,
            status=Admission.Status.ADMITTED,
        ).order_by("-admitted_at")
        self.fields["admission"].required = False
        self.fields["scheduled_for"].required = False

    def clean(self):
        cleaned = super().clean()
        status = cleaned.get("status")
        if status == MedicationAdministration.Status.GIVEN:
            if not cleaned.get("dose_administered", "").strip() or not cleaned.get("route", "").strip():
                raise ValidationError("For a given dose, record the administered dose and route.")
        elif status and not cleaned.get("reason", "").strip():
            self.add_error("reason", "Explain why the dose was refused, withheld, or omitted.")
        return cleaned
