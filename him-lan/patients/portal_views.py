"""Patient portal with a single staff-verified patient identity per login."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset
from .portal_forms import PortalAccountLinkForm, PortalAppointmentRequestForm, PortalRequestReviewForm, PortalRequestCancelForm
from .models import AuditEvent, Doctor, PatientPortalAccount, PortalAppointmentRequest
from .portal_services import (
    cancel_portal_appointment_request, create_portal_appointment_request,
    disable_patient_portal_account, provision_patient_portal_account,
    review_portal_appointment_request,
)


def _portal_account(request):
    if request.user.is_staff:
        raise PermissionDenied
    return get_object_or_404(filter_patient_linked_queryset(request.user, PatientPortalAccount.objects.select_related("patient", "user")),
        user=request.user,
        is_enabled=True,
        patient__is_active=True,
    )


def _audit(request, label, pk=""):
    AuditEvent.objects.create(
        actor=request.user,
        action="view",
        model_label=label,
        object_pk=str(pk),
        request_path=request.path[:255],
        metadata={},
    )


@login_required(login_url="portal_login")
def patient_portal_dashboard(request):
    account = _portal_account(request)
    patient = account.patient
    appointments = patient.appointments.select_related("doctor", "doctor__department").order_by("-appointment_date")[:20]
    requests = account.appointment_requests.select_related("requested_doctor", "appointment").all()[:20]
    _audit(request, "patients.patientportalaccount", account.pk)
    return render(request, "patients/portal_dashboard.html", {
        "account": account,
        "patient": patient,
        "appointments": appointments,
        "portal_requests": requests,
    })


@login_required(login_url="portal_login")
def patient_portal_appointment_request(request):
    account = _portal_account(request)
    form = PortalAppointmentRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            create_portal_appointment_request(
                account=account,
                requested_for=form.cleaned_data["requested_for"],
                requested_doctor=form.cleaned_data.get("requested_doctor"),
                reason=form.cleaned_data.get("reason", ""),
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, "Appointment request sent. It is not a confirmed appointment until staff accept it.")
            return redirect("patient_portal_dashboard")
    _audit(request, "patients.patientportalaccount", f"{account.pk}:appointment-request")
    return render(request, "patients/portal_appointment_request_form.html", {"form": form})


@login_required(login_url="portal_login")
def patient_portal_request_cancel(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    account = _portal_account(request)
    portal_request = get_object_or_404(filter_patient_linked_queryset(request.user, PortalAppointmentRequest.objects.all()), pk=pk, account=account
    )
    form = PortalRequestCancelForm(request.POST)
    if form.is_valid():
        try:
            cancel_portal_appointment_request(
                portal_request=portal_request,
                account=account,
                reason=form.cleaned_data["reason"],
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Appointment request cancelled.")
    else:
        messages.error(request, "Enter a reason to cancel the request.")
    return redirect("patient_portal_dashboard")


@staff_permission_required("patients.add_patientportalaccount", require_patient_view=True)
def portal_account_link(request):
    form = PortalAccountLinkForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            account = provision_patient_portal_account(
                user=form.cleaned_data["user"],
                patient=form.cleaned_data["patient"],
                verification_method=form.cleaned_data["verification_method"],
                verification_note=form.cleaned_data["verification_note"],
                consent_confirmed=form.cleaned_data["consent_confirmed"],
                verified_by=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Portal access linked to patient {account.patient.health_id}.")
            return redirect("portal_account_list")
    return render(request, "patients/portal_staff_form.html", {"form": form})


@staff_permission_required("patients.view_portalappointmentrequest", require_patient_view=True)
def portal_request_review_list(request):
    requests = PortalAppointmentRequest.objects.select_related(
        "account__patient", "requested_doctor", "appointment", "reviewed_by"
    ).order_by("status", "requested_for")
    _audit(request, "patients.portalappointmentrequest", "list")
    return render(request, "patients/portal_staff_requests.html", {
        "portal_requests": requests,
        "can_review": request.user.has_perm("patients.review_portalappointmentrequest"),
        "doctors": Doctor.objects.filter(is_available=True).order_by("last_name", "first_name"),
    })


@staff_permission_required("patients.review_portalappointmentrequest", require_patient_view=True)
def portal_request_review(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    portal_request = get_object_or_404(filter_patient_linked_queryset(request.user, PortalAppointmentRequest.objects.all()), pk=pk)
    form = PortalRequestReviewForm(request.POST)
    if form.is_valid():
        try:
            review_portal_appointment_request(
                portal_request=portal_request,
                reviewer=request.user,
                decision=form.cleaned_data["decision"],
                decision_note=form.cleaned_data.get("decision_note", ""),
                assigned_doctor=form.cleaned_data.get("assigned_doctor"),
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, f"Portal request #{portal_request.pk} reviewed.")
    else:
        messages.error(request, "Choose an action and provide any required explanation.")
    return redirect("portal_request_review_list")


@staff_permission_required("patients.view_patientportalaccount", require_patient_view=True)
def portal_account_list(request):
    accounts = PatientPortalAccount.objects.select_related(
        "patient", "user", "identity_verified_by", "disabled_by"
    ).order_by("-created_at")
    _audit(request, "patients.patientportalaccount", "list")
    return render(request, "patients/portal_staff_accounts.html", {
        "accounts": accounts,
        "can_disable": request.user.has_perm("patients.manage_patientportalaccount"),
    })


@staff_permission_required("patients.manage_patientportalaccount", require_patient_view=True)
def portal_account_disable(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    account = get_object_or_404(filter_patient_linked_queryset(request.user, PatientPortalAccount.objects.all()), pk=pk)
    reason = request.POST.get("reason", "").strip()
    try:
        disable_patient_portal_account(account=account, actor=request.user, reason=reason)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"Portal access for {account.patient.health_id} has been disabled.")
    return redirect("portal_account_list")
