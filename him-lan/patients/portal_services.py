"""Staff-verified patient portal access and self-service appointment requests."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .appointment_services import save_appointment
from .facility_access import user_can_access_patient
from .middleware import audit_context, current_audit_context
from .models import Appointment, PatientPortalAccount, PortalAppointmentRequest


def _audit_as(actor):
    current_actor, request_path = current_audit_context()
    if current_actor is None and actor is not None:
        return audit_context(actor.pk, request_path)
    return audit_context(current_actor, request_path)


@transaction.atomic
def provision_patient_portal_account(
    *, user, patient, verification_method, verification_note,
    consent_confirmed, verified_by,
):
    """Link a pre-created non-staff login only after staff records verification and consent."""
    if user.is_staff or not user.is_active:
        raise ValidationError({"user": "Choose an active non-staff user account."})
    if not patient.is_active:
        raise ValidationError({"patient": "Inactive patient records cannot use the portal."})
    if not user_can_access_patient(verified_by, patient):
        raise ValidationError({"patient": "This patient is outside your assigned facility or department scope."})
    if not consent_confirmed:
        raise ValidationError({"consent_confirmed": "Record the patient's consent before enabling access."})
    if not verification_note or not verification_note.strip():
        raise ValidationError({"verification_note": "Record how the identity was verified."})
    account = PatientPortalAccount(
        user=user,
        patient=patient,
        verification_method=verification_method,
        verification_note=verification_note.strip(),
        identity_verified_by=verified_by,
        identity_verified_at=timezone.now(),
        consent_at=timezone.now(),
        is_enabled=True,
    )
    account.full_clean()
    with _audit_as(verified_by):
        account.save()
    return account


@transaction.atomic
def create_portal_appointment_request(
    *, account, requested_for, requested_doctor=None, reason="",
):
    account = PatientPortalAccount.objects.select_for_update().select_related("patient").get(pk=account.pk)
    if not account.is_enabled or not account.patient.is_active:
        raise ValidationError("Patient portal access is not enabled.")
    if requested_for <= timezone.now():
        raise ValidationError({"requested_for": "Choose a future date and time."})
    request = PortalAppointmentRequest(
        account=account,
        requested_for=requested_for,
        requested_doctor=requested_doctor,
        reason=(reason or "").strip(),
    )
    request.full_clean()
    with _audit_as(account.user):
        request.save()
    return request


@transaction.atomic
def cancel_portal_appointment_request(*, portal_request, account, reason):
    portal_request = PortalAppointmentRequest.objects.select_for_update().get(
        pk=portal_request.pk, account=account
    )
    if portal_request.status != PortalAppointmentRequest.Status.REQUESTED:
        raise ValidationError("Only requests still awaiting review can be cancelled.")
    if not reason or not reason.strip():
        raise ValidationError({"reason": "Enter a cancellation reason."})
    portal_request.status = PortalAppointmentRequest.Status.CANCELLED
    portal_request.decision_note = reason.strip()
    portal_request.full_clean()
    with _audit_as(account.user):
        portal_request.save(update_fields=("status", "decision_note"))
    return portal_request


@transaction.atomic
def review_portal_appointment_request(*, portal_request, reviewer, decision, decision_note="", assigned_doctor=None):
    portal_request = PortalAppointmentRequest.objects.select_for_update().get(pk=portal_request.pk)
    if portal_request.status != PortalAppointmentRequest.Status.REQUESTED:
        raise ValidationError("This portal request has already been reviewed.")
    if decision not in {
        PortalAppointmentRequest.Status.ACCEPTED,
        PortalAppointmentRequest.Status.DECLINED,
    }:
        raise ValidationError({"decision": "Choose accept or decline."})
    now = timezone.now()
    if decision == PortalAppointmentRequest.Status.ACCEPTED:
        doctor = assigned_doctor or portal_request.requested_doctor
        if doctor is None:
            raise ValidationError({"assigned_doctor": "Assign a doctor before accepting this request."})
        if not doctor.is_available:
            raise ValidationError({"assigned_doctor": "The selected doctor is not available for scheduling."})
        appointment = Appointment(
            patient=portal_request.account.patient,
            doctor=doctor,
            appointment_date=portal_request.requested_for,
            duration_minutes=30,
            reason=portal_request.reason,
            status=Appointment.Status.SCHEDULED,
        )
        with _audit_as(reviewer):
            appointment = save_appointment(appointment=appointment)
        portal_request.appointment = appointment
        portal_request.status = decision
        portal_request.reviewed_by = reviewer
        portal_request.reviewed_at = now
        portal_request.decision_note = (decision_note or "").strip()
    else:
        if not decision_note or not decision_note.strip():
            raise ValidationError({"decision_note": "Explain why the request was declined."})
        portal_request.status = decision
        portal_request.reviewed_by = reviewer
        portal_request.reviewed_at = now
        portal_request.decision_note = decision_note.strip()
    portal_request.full_clean()
    with _audit_as(reviewer):
        portal_request.save()
    return portal_request


@transaction.atomic
def disable_patient_portal_account(*, account, actor, reason):
    account = PatientPortalAccount.objects.select_for_update().get(pk=account.pk)
    if not account.is_enabled:
        raise ValidationError("This portal account is already disabled.")
    if not actor.is_staff:
        raise ValidationError("Only an authorized staff account can disable portal access.")
    if not reason or not reason.strip():
        raise ValidationError({"reason": "A reason is required to disable portal access."})
    account.is_enabled = False
    account.disabled_by = actor
    account.disabled_at = timezone.now()
    account.disable_reason = reason.strip()
    account.full_clean()
    with _audit_as(actor):
        account.save(update_fields=(
            "is_enabled", "disabled_by", "disabled_at", "disable_reason", "updated_at",
        ))
    return account
