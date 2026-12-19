from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

from .facility_access import patient_queryset_for_user
from .models import Patient, PatientPortalAccount, PortalAppointmentRequest, Doctor


class PortalAccountLinkForm(forms.Form):
    user = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
        label="Existing non-staff login",
    )
    patient = forms.ModelChoiceField(
        queryset=Patient.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    verification_method = forms.ChoiceField(
        choices=PatientPortalAccount.VerificationMethod.choices,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    verification_note = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        help_text="Record the verification method and outcome only. Never enter document numbers or copies.",
    )
    consent_confirmed = forms.BooleanField(
        required=True,
        label="Patient or authorized representative consent has been recorded",
    )

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        user_model = get_user_model()
        self.fields["user"].queryset = user_model.objects.filter(
            is_active=True, is_staff=False, hims_patient_portal_access__isnull=True
        ).order_by("username")
        self.fields["patient"].queryset = patient_queryset_for_user(
            user, Patient.objects.filter(is_active=True, portal_account__isnull=True)
        ).order_by("last_name", "first_name")


class PortalAppointmentRequestForm(forms.ModelForm):
    requested_for = forms.DateTimeField(
        input_formats=("%Y-%m-%dT%H:%M",),
        widget=forms.DateTimeInput(
            attrs={"class": "form-control", "type": "datetime-local"},
            format="%Y-%m-%dT%H:%M",
        ),
    )

    class Meta:
        model = PortalAppointmentRequest
        fields = ("requested_doctor", "requested_for", "reason")
        widgets = {
            "requested_doctor": forms.Select(attrs={"class": "form-select"}),
            "reason": forms.TextInput(attrs={"class": "form-control", "maxlength": 255}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["requested_doctor"].queryset = Doctor.objects.filter(
            is_available=True
        ).order_by("last_name", "first_name")
        self.fields["requested_doctor"].required = False
        self.fields["reason"].required = False

    def clean_requested_for(self):
        value = self.cleaned_data["requested_for"]
        if value <= timezone.now():
            raise ValidationError("Choose a future date and time.")
        return value


class PortalRequestReviewForm(forms.Form):
    assigned_doctor = forms.ModelChoiceField(
        queryset=Doctor.objects.filter(is_available=True).order_by("last_name", "first_name"),
        required=False,
        label="Assign doctor (required when no preference was selected)",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    decision = forms.ChoiceField(
        choices=(
            (PortalAppointmentRequest.Status.ACCEPTED, "Accept and schedule"),
            (PortalAppointmentRequest.Status.DECLINED, "Decline"),
        ),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    decision_note = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )


class PortalRequestCancelForm(forms.Form):
    reason = forms.CharField(
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2})
    )
