"""Emergency arrival, triage and disposition services.

Acuity categories are entered by trained staff. This module does not calculate
triage scores or clinical priority.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .facility_access import user_can_access_patient
from .middleware import audit_context, current_audit_context
from .models import (
    Admission, Doctor, EmergencyTriageAssessment, EmergencyVisit, Patient,
)


def _audit_as(actor):
    current_actor, request_path = current_audit_context()
    if current_actor is None and actor is not None:
        return audit_context(actor.pk, request_path)
    return audit_context(current_actor, request_path)


def _save_visit(visit, actor, fields):
    visit._allow_status_transition = True
    visit.full_clean()
    with _audit_as(actor):
        visit.save(update_fields=tuple(fields) + ("updated_at",))
    return visit


@transaction.atomic
def create_emergency_visit(*, patient, arrival_mode, presenting_complaint, actor):
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    if not patient.is_active:
        raise ValidationError({"patient": "An inactive patient record cannot be used for a new emergency visit."})
    if not user_can_access_patient(actor, patient):
        raise ValidationError({"patient": "This patient is outside your assigned facility or department scope."})
    visit = EmergencyVisit(
        patient=patient,
        arrival_mode=arrival_mode,
        presenting_complaint=presenting_complaint.strip(),
        created_by=actor,
    )
    visit.full_clean()
    with _audit_as(actor):
        visit.save()
    return visit


@transaction.atomic
def record_emergency_triage(*, visit, actor, cleaned_data):
    visit = EmergencyVisit.objects.select_for_update().select_related("patient").get(pk=visit.pk)
    if not user_can_access_patient(actor, visit.patient):
        raise ValidationError("This patient is outside your assigned facility or department scope.")
    if visit.status in {
        EmergencyVisit.Status.ADMITTED, EmergencyVisit.Status.DISCHARGED,
        EmergencyVisit.Status.TRANSFERRED, EmergencyVisit.Status.LEFT_WITHOUT_BEING_SEEN,
    }:
        raise ValidationError("Triage cannot be added to a closed emergency visit.")
    assessment = EmergencyTriageAssessment(
        visit=visit, assessed_by=actor, **cleaned_data
    )
    assessment.full_clean()
    with _audit_as(actor):
        assessment.save()
    if visit.status == EmergencyVisit.Status.ARRIVED:
        visit.status = EmergencyVisit.Status.TRIAGED
        _save_visit(visit, actor, ("status",))
    return assessment


@transaction.atomic
def transition_emergency_visit(
    *, visit, actor, target_status, disposition_note="", assigned_doctor=None,
    admission=None,
):
    visit = EmergencyVisit.objects.select_for_update().select_related("patient").get(pk=visit.pk)
    if not user_can_access_patient(actor, visit.patient):
        raise ValidationError("This patient is outside your assigned facility or department scope.")
    terminal = {
        EmergencyVisit.Status.ADMITTED,
        EmergencyVisit.Status.DISCHARGED,
        EmergencyVisit.Status.TRANSFERRED,
        EmergencyVisit.Status.LEFT_WITHOUT_BEING_SEEN,
    }
    if visit.status in terminal:
        raise ValidationError("A closed emergency visit cannot be reopened through this workflow.")
    allowed = {
        EmergencyVisit.Status.TRIAGED: {
            EmergencyVisit.Status.WAITING,
            EmergencyVisit.Status.IN_TREATMENT,
            EmergencyVisit.Status.ADMITTED,
            EmergencyVisit.Status.DISCHARGED,
            EmergencyVisit.Status.TRANSFERRED,
            EmergencyVisit.Status.LEFT_WITHOUT_BEING_SEEN,
        },
        EmergencyVisit.Status.ARRIVED: {
            EmergencyVisit.Status.TRIAGED,
            EmergencyVisit.Status.WAITING,
            EmergencyVisit.Status.IN_TREATMENT,
            EmergencyVisit.Status.ADMITTED,
            EmergencyVisit.Status.DISCHARGED,
            EmergencyVisit.Status.TRANSFERRED,
            EmergencyVisit.Status.LEFT_WITHOUT_BEING_SEEN,
        },
        EmergencyVisit.Status.WAITING: {
            EmergencyVisit.Status.IN_TREATMENT,
            EmergencyVisit.Status.ADMITTED,
            EmergencyVisit.Status.DISCHARGED,
            EmergencyVisit.Status.TRANSFERRED,
            EmergencyVisit.Status.LEFT_WITHOUT_BEING_SEEN,
        },
        EmergencyVisit.Status.IN_TREATMENT: {
            EmergencyVisit.Status.WAITING,
            EmergencyVisit.Status.ADMITTED,
            EmergencyVisit.Status.DISCHARGED,
            EmergencyVisit.Status.TRANSFERRED,
        },
    }
    if target_status not in allowed.get(visit.status, set()):
        raise ValidationError("That emergency visit status transition is not allowed.")
    if target_status == EmergencyVisit.Status.IN_TREATMENT:
        if assigned_doctor is None:
            raise ValidationError({"assigned_doctor": "Assign a doctor before starting treatment."})
        doctor = Doctor.objects.get(pk=assigned_doctor.pk)
        if not doctor.is_available:
            raise ValidationError({"assigned_doctor": "The selected doctor is not available."})
        visit.assigned_doctor = doctor
    if target_status == EmergencyVisit.Status.ADMITTED:
        if admission is None:
            raise ValidationError({"admission": "Select the inpatient admission before closing as admitted."})
        admission = Admission.objects.get(pk=admission.pk)
        if admission.patient_id != visit.patient_id:
            raise ValidationError({"admission": "The admission belongs to a different patient."})
        visit.admission = admission
    fields = ["status"]
    if target_status in terminal:
        if not disposition_note or not disposition_note.strip():
            raise ValidationError({"disposition_note": "Enter the clinical disposition and handover note."})
        visit.disposition_note = disposition_note.strip()
        visit.closed_at = timezone.now()
        visit.closed_by = actor
        fields.extend(("disposition_note", "closed_at", "closed_by"))
    if target_status == EmergencyVisit.Status.IN_TREATMENT:
        fields.append("assigned_doctor")
    if target_status == EmergencyVisit.Status.ADMITTED:
        fields.append("admission")
    visit.status = target_status
    return _save_visit(visit, actor, fields)
