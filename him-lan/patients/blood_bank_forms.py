from django import forms
from django.contrib.auth import get_user_model

from .facility_access import (
    facility_branch_queryset_for_user, facility_department_queryset_for_user,
    facility_scope_enforced, doctor_queryset_for_user,
    patient_queryset_for_user, user_can_assign_patient_scope,
)
from .models import (
    BloodProductAllocation, BloodProductRequest, BloodProductUnit,
    Department, Doctor, FacilityBranch, Patient,
)
from .blood_bank_access import blood_unit_queryset_for_user


User = get_user_model()


class BloodProductUnitForm(forms.ModelForm):
    class Meta:
        model = BloodProductUnit
        fields = (
            "branch", "department", "unit_number", "component",
            "abo_group", "rh_type", "collected_at", "expires_at",
            "storage_location",
        )
        widgets = {
            "branch": forms.Select(attrs={"class": "form-select"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "unit_number": forms.TextInput(attrs={"class": "form-control"}),
            "component": forms.Select(attrs={"class": "form-select"}),
            "abo_group": forms.Select(attrs={"class": "form-select"}),
            "rh_type": forms.Select(attrs={"class": "form-select"}),
            "collected_at": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "expires_at": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "storage_location": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["branch"].queryset = facility_branch_queryset_for_user(user)
        branch_id = self.data.get(self.add_prefix("branch")) or getattr(self.instance, "branch_id", None)
        self.fields["department"].queryset = facility_department_queryset_for_user(
            user, branch_id=branch_id or None
        )
        if facility_scope_enforced():
            self.fields["branch"].required = True

    def clean(self):
        cleaned = super().clean()
        branch = cleaned.get("branch")
        department = cleaned.get("department")
        if department and branch and department.branch_id != branch.pk:
            self.add_error("department", "Choose a department belonging to the selected branch.")
        if facility_scope_enforced() and not user_can_assign_patient_scope(
            self.user, branch, department
        ):
            self.add_error("branch", "This inventory location is outside your assigned scope.")
        return cleaned


class BloodUnitScreeningForm(forms.Form):
    screening_status = forms.ChoiceField(
        choices=(
            (BloodProductUnit.ScreeningStatus.PASSED, "Passed — as recorded by authorized screening staff"),
            (BloodProductUnit.ScreeningStatus.FAILED, "Failed — quarantine/discard"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    verifier = forms.ModelChoiceField(
        queryset=User.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Independent verifier",
    )
    note = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["verifier"].queryset = User.objects.filter(
            is_active=True, is_staff=True
        ).exclude(pk=getattr(user, "pk", None)).order_by("username")


class BloodProductRequestForm(forms.ModelForm):
    class Meta:
        model = BloodProductRequest
        fields = ("patient", "component", "units_requested", "requested_by", "request_note")
        widgets = {
            "patient": forms.Select(attrs={"class": "form-select"}),
            "component": forms.Select(attrs={"class": "form-select"}),
            "units_requested": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 8}),
            "requested_by": forms.Select(attrs={"class": "form-select"}),
            "request_note": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["patient"].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True)
        ).order_by("last_name", "first_name")
        self.fields["requested_by"].queryset = doctor_queryset_for_user(
            user, Doctor.objects.filter(is_available=True)
        ).order_by("last_name", "first_name")


class BloodUnitReservationForm(forms.Form):
    unit = forms.ModelChoiceField(
        queryset=BloodProductUnit.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, blood_request, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        qs = blood_unit_queryset_for_user(
            user,
            BloodProductUnit.objects.filter(
                component=blood_request.component,
                status=BloodProductUnit.Status.AVAILABLE,
                screening_status=BloodProductUnit.ScreeningStatus.PASSED,
            ),
        ).order_by("expires_at", "unit_number")
        if blood_request.patient.branch_id:
            qs = qs.filter(branch_id=blood_request.patient.branch_id)
        self.fields["unit"].queryset = qs


class BloodCrossmatchForm(forms.Form):
    sample_reference = forms.CharField(
        max_length=80, widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    compatibility_result = forms.ChoiceField(
        choices=(
            (BloodProductAllocation.CompatibilityResult.COMPATIBLE, "Compatible — recorded by qualified staff"),
            (BloodProductAllocation.CompatibilityResult.INCOMPATIBLE, "Incompatible — do not issue"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    verifier = forms.ModelChoiceField(
        queryset=User.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Independent verifier",
    )
    note = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["verifier"].queryset = User.objects.filter(
            is_active=True, is_staff=True
        ).exclude(pk=getattr(user, "pk", None)).order_by("username")


class BloodProductIssueForm(forms.Form):
    patient_identity_confirmed = forms.BooleanField(required=True)
    unit_identity_confirmed = forms.BooleanField(required=True)
    issue_checker = forms.ModelChoiceField(
        queryset=User.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Independent issue checker",
    )
    note = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["issue_checker"].queryset = User.objects.filter(
            is_active=True, is_staff=True
        ).exclude(pk=getattr(user, "pk", None)).order_by("username")
