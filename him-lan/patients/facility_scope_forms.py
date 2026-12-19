from django import forms
from django.contrib.auth import get_user_model

from .models import Department, FacilityBranch, StaffFacilityScope


class FacilityBranchForm(forms.ModelForm):
    class Meta:
        model = FacilityBranch
        fields = ("code", "name", "address", "is_active")
        widgets = {
            "code": forms.TextInput(attrs={"class": "form-control", "maxlength": 24}),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class StaffFacilityScopeForm(forms.Form):
    SCOPE_CHOICES = (
        ("branch", "All departments in one branch"),
        ("department", "One department in one branch"),
        ("global", "All branches and departments (exceptional access)"),
    )
    user = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    scope_type = forms.ChoiceField(
        choices=SCOPE_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    branch = forms.ModelChoiceField(
        queryset=FacilityBranch.objects.none(), required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    department = forms.ModelChoiceField(
        queryset=Department.objects.none(), required=False,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user_model = get_user_model()
        self.fields["user"].queryset = user_model.objects.filter(
            is_active=True, is_staff=True
        ).order_by("username")
        self.fields["branch"].queryset = FacilityBranch.objects.filter(
            is_active=True
        ).order_by("name")
        self.fields["department"].queryset = Department.objects.filter(
            branch__is_active=True
        ).select_related("branch").order_by("branch__name", "name")

    def clean(self):
        cleaned = super().clean()
        scope_type = cleaned.get("scope_type")
        branch = cleaned.get("branch")
        department = cleaned.get("department")
        if scope_type == "global" and (branch or department):
            raise forms.ValidationError("Global access cannot also specify a branch or department.")
        if scope_type == "branch" and (not branch or department):
            raise forms.ValidationError("Select one branch and leave department blank.")
        if scope_type == "department":
            if not branch or not department:
                raise forms.ValidationError("Select both a branch and department.")
            if department.branch_id != branch.pk:
                raise forms.ValidationError("The department must belong to the selected branch.")
        return cleaned


class FacilityScopeRevocationForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2})
    )
