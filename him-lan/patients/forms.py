from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from .facility_access import (
    facility_branch_queryset_for_user, facility_department_queryset_for_user,
    facility_scope_enforced, filter_patient_linked_queryset, patient_queryset_for_user,
    facility_resource_queryset_for_user, doctor_queryset_for_user,
    user_can_assign_patient_scope,
)
from .models import (
    Appointment, Bed, ClinicalEncounter, Department, Doctor, NursingObservation,
    Patient, Referral, StockMovement, SupplyItem, SupplyLot, Ward,
)


class PatientForm(forms.ModelForm):
    class Meta:
        model = Patient
        fields = (
            "branch", "department", "first_name", "last_name", "date_of_birth", "gender", "blood_group",
            "contact_number", "emergency_contact", "address", "insurance_provider",
            "insurance_policy_number", "allergies",
        )
        widgets = {
            "branch": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "first_name": forms.TextInput(attrs={"class": "form-control", "autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"class": "form-control", "autocomplete": "family-name"}),
            "date_of_birth": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "gender": forms.Select(attrs={"class": "form-select"}),
            "blood_group": forms.TextInput(attrs={"class": "form-control"}),
            "contact_number": forms.TextInput(attrs={"class": "form-control", "autocomplete": "tel"}),
            "emergency_contact": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "insurance_provider": forms.TextInput(attrs={"class": "form-control"}),
            "insurance_policy_number": forms.TextInput(attrs={"class": "form-control"}),
            "allergies": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["branch"].queryset = facility_branch_queryset_for_user(user)
        branch_id = (
            self.data.get(self.add_prefix("branch"))
            or getattr(self.instance, "branch_id", None)
        )
        self.fields["department"].queryset = facility_department_queryset_for_user(
            user, branch_id=branch_id or None
        )
        if facility_scope_enforced():
            self.fields["branch"].required = True

    def clean_date_of_birth(self):
        date_of_birth = self.cleaned_data.get("date_of_birth")
        if date_of_birth and date_of_birth > timezone.localdate():
            raise ValidationError("Date of birth cannot be in the future.")
        return date_of_birth

    def clean(self):
        cleaned = super().clean()
        first_name = cleaned.get("first_name")
        last_name = cleaned.get("last_name")
        date_of_birth = cleaned.get("date_of_birth")
        contact_number = cleaned.get("contact_number")
        branch = cleaned.get("branch", getattr(self.instance, "branch", None))
        department = cleaned.get("department", getattr(self.instance, "department", None))
        if department and branch and department.branch_id != branch.pk:
            self.add_error("department", "Choose a department from the selected branch.")
        if facility_scope_enforced() and not user_can_assign_patient_scope(
            self.user, branch, department
        ):
            self.add_error(
                "branch",
                "You may only register a patient inside your assigned branch or department.",
            )
        if first_name and last_name and date_of_birth and contact_number:
            duplicates = Patient.objects.filter(
                first_name__iexact=first_name.strip(),
                last_name__iexact=last_name.strip(),
                date_of_birth=date_of_birth,
                contact_number=contact_number.strip(),
            )
            if self.instance and self.instance.pk:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                self.add_error(
                    "contact_number",
                    "A patient with this name, date of birth, and contact number already exists. Review the existing record before registering another.",
                )
        return cleaned


class AppointmentForm(forms.ModelForm):
    appointment_date = forms.DateTimeField(
        input_formats=("%Y-%m-%dT%H:%M",),
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    class Meta:
        model = Appointment
        fields = ("patient", "doctor", "appointment_date", "duration_minutes", "status", "reason")
        widgets = {
            "patient": forms.Select(attrs={"class": "form-select"}),
            "doctor": forms.Select(attrs={"class": "form-select"}),
            "duration_minutes": forms.NumberInput(attrs={"class": "form-control", "min": 5, "max": 240, "step": 1}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "reason": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        patients = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        )
        if self.instance and self.instance.pk and self.instance.patient_id:
            patients = patient_queryset_for_user(
                user,
                Patient.objects.filter(
                    Q(is_active=True) | Q(pk=self.instance.patient_id)
                ),
            )
        self.fields["patient"].queryset = patients.order_by("last_name", "first_name")

        doctors = Doctor.objects.filter(is_available=True)
        if self.instance and self.instance.pk and self.instance.doctor_id:
            doctors = Doctor.objects.filter(
                Q(is_available=True) | Q(pk=self.instance.doctor_id)
            )
        self.fields["doctor"].queryset = doctor_queryset_for_user(
            user, doctors
        ).order_by("last_name", "first_name")

    def clean(self):
        return super().clean()



class DepartmentForm(forms.ModelForm):
    class Meta:
        model = Department
        fields = ("name", "head_doctor", "description")


class WardForm(forms.ModelForm):
    class Meta:
        model = Ward
        fields = ("name", "ward_type", "capacity")


class BedForm(forms.ModelForm):
    class Meta:
        model = Bed
        fields = ("ward", "bed_number")


class AdmissionForm(forms.Form):
    patient = forms.ModelChoiceField(
        queryset=Patient.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    bed = forms.ModelChoiceField(
        queryset=Bed.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    attending_doctor = forms.ModelChoiceField(
        queryset=Doctor.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    reason = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        patients = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True, assigned_bed__isnull=True)
        )
        self.fields["patient"].queryset = patients.order_by("last_name", "first_name")
        self.fields["bed"].queryset = facility_resource_queryset_for_user(
            user,
            Bed.objects.filter(is_occupied=False).select_related("ward"),
            branch_lookup="ward__branch_id",
            department_lookup="ward__department_id",
        ).order_by("ward__name", "bed_number")
        self.fields["attending_doctor"].queryset = doctor_queryset_for_user(
            user, Doctor.objects.filter(is_available=True)
        ).order_by("last_name", "first_name")


class BedTransferForm(forms.Form):
    bed = forms.ModelChoiceField(
        queryset=Bed.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    reason = forms.CharField(
        max_length=500,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["bed"].queryset = facility_resource_queryset_for_user(
            user,
            Bed.objects.filter(is_occupied=False).select_related("ward"),
            branch_lookup="ward__branch_id",
            department_lookup="ward__department_id",
        ).order_by("ward__name", "bed_number")


class DischargeForm(forms.Form):
    discharge_summary = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 4}),
    )



class SupplyItemForm(forms.ModelForm):
    class Meta:
        model = SupplyItem
        fields = ("name", "item_code", "category", "unit_of_measure", "reorder_level")
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "item_code": forms.TextInput(attrs={"class": "form-control"}),
            "category": forms.Select(attrs={"class": "form-select"}),
            "unit_of_measure": forms.TextInput(attrs={"class": "form-control"}),
            "reorder_level": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
        }


class SupplyLotForm(forms.ModelForm):
    class Meta:
        model = SupplyLot
        fields = ("item", "lot_code", "expiry_date", "storage_location")
        widgets = {
            "item": forms.Select(attrs={"class": "form-select"}),
            "lot_code": forms.TextInput(attrs={"class": "form-control"}),
            "expiry_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "storage_location": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["item"].queryset = SupplyItem.objects.filter(is_active=True).order_by("name")


class StockMovementForm(forms.Form):
    lot = forms.ModelChoiceField(
        queryset=SupplyLot.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    movement_type = forms.ChoiceField(
        choices=(
            (StockMovement.MovementType.RECEIPT, "Receive stock"),
            (StockMovement.MovementType.ISSUE, "Issue stock"),
            (StockMovement.MovementType.ADJUSTMENT_IN, "Adjustment in"),
            (StockMovement.MovementType.ADJUSTMENT_OUT, "Adjustment out / write-off"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    quantity = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 1, "step": 1}),
    )
    reference = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    notes = forms.CharField(
        max_length=500,
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lot"].queryset = SupplyLot.objects.filter(
            item__is_active=True
        ).select_related("item").order_by("item__name", "expiry_date", "lot_code")

    def clean(self):
        cleaned = super().clean()
        movement_type = cleaned.get("movement_type")
        notes = cleaned.get("notes", "").strip()
        if movement_type in {
            StockMovement.MovementType.ADJUSTMENT_IN,
            StockMovement.MovementType.ADJUSTMENT_OUT,
        } and not notes:
            self.add_error("notes", "Explain the reason for every stock adjustment.")
        return cleaned


class NursingObservationForm(forms.ModelForm):
    class Meta:
        model = NursingObservation
        fields = (
            "temperature_c",
            "heart_rate_bpm",
            "respiratory_rate_bpm",
            "systolic_bp_mmhg",
            "diastolic_bp_mmhg",
            "oxygen_saturation_percent",
            "pain_score",
            "notes",
        )
        widgets = {
            "temperature_c": forms.NumberInput(attrs={
                "class": "form-control", "min": "25", "max": "45", "step": "0.1",
            }),
            "heart_rate_bpm": forms.NumberInput(attrs={
                "class": "form-control", "min": 1, "max": 300,
            }),
            "respiratory_rate_bpm": forms.NumberInput(attrs={
                "class": "form-control", "min": 1, "max": 100,
            }),
            "systolic_bp_mmhg": forms.NumberInput(attrs={
                "class": "form-control", "min": 1, "max": 300,
            }),
            "diastolic_bp_mmhg": forms.NumberInput(attrs={
                "class": "form-control", "min": 1, "max": 300,
            }),
            "oxygen_saturation_percent": forms.NumberInput(attrs={
                "class": "form-control", "min": "0", "max": "100", "step": "0.01",
            }),
            "pain_score": forms.NumberInput(attrs={
                "class": "form-control", "min": 0, "max": 10,
            }),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }


class ReferralForm(forms.ModelForm):
    class Meta:
        model = Referral
        fields = (
            "patient",
            "encounter",
            "referring_doctor",
            "referred_to_doctor",
            "destination_specialty",
            "destination_facility",
            "referral_reason",
            "clinical_summary",
            "external_reference",
        )
        widgets = {
            "patient": forms.Select(attrs={"class": "form-select"}),
            "encounter": forms.Select(attrs={"class": "form-select"}),
            "referring_doctor": forms.Select(attrs={"class": "form-select"}),
            "referred_to_doctor": forms.Select(attrs={"class": "form-select"}),
            "destination_specialty": forms.TextInput(attrs={"class": "form-control"}),
            "destination_facility": forms.TextInput(attrs={"class": "form-control"}),
            "referral_reason": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "clinical_summary": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
            "external_reference": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["patient"].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by("last_name", "first_name")
        self.fields["encounter"].queryset = filter_patient_linked_queryset(
            user,
            ClinicalEncounter.objects.filter(
                status=ClinicalEncounter.Status.SIGNED
            ).select_related("patient", "doctor"),
        ).order_by("-created_at")
        self.fields["encounter"].required = False
        self.fields["referred_to_doctor"].queryset = Doctor.objects.filter(
            is_available=True
        ).order_by("last_name", "first_name")
        self.fields["referred_to_doctor"].required = False
        self.fields["referring_doctor"].queryset = Doctor.objects.filter(
            is_available=True
        ).order_by("last_name", "first_name")

    def clean(self):
        cleaned = super().clean()
        patient = cleaned.get("patient")
        encounter = cleaned.get("encounter")
        if patient and encounter and encounter.patient_id != patient.pk:
            self.add_error(
                "encounter",
                "The selected encounter belongs to a different patient.",
            )
        return cleaned


class ReferralActionForm(forms.Form):
    notes = forms.CharField(
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )
