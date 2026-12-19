"""Audited operating-theatre scheduling and checklist workflow.

This is a coordination record, not a surgical or anaesthetic decision-support tool.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .facility_access import (
    user_can_access_doctor, user_can_access_patient, user_can_access_theatre,
)
from .middleware import audit_context
from .models import (
    AuditEvent, OperatingTheatre, SurgicalCase, SurgicalCaseEvent,
)


def _audit(actor, action, model_label, object_pk, request_path=""):
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        model_label=model_label,
        object_pk=str(object_pk),
        request_path=request_path[:255],
        metadata={"source": "operating-theatre"},
    )


@transaction.atomic
def create_operating_theatre(*, cleaned_data, actor):
    theatre = OperatingTheatre(**cleaned_data)
    if not user_can_access_theatre(actor, theatre):
        raise ValidationError({"branch": "The theatre is outside your assigned facility or department scope."})
    theatre.full_clean()
    with audit_context(actor.pk, ""):
        theatre.save()
        _audit(actor, "create", "patients.operatingtheatre", theatre.pk)
    return theatre


@transaction.atomic
def create_surgical_case(*, cleaned_data, actor, request_path=""):
    patient = cleaned_data["patient"]
    theatre = OperatingTheatre.objects.select_for_update().get(pk=cleaned_data["theatre"].pk)
    surgeon = cleaned_data["surgeon"]
    anaesthetist = cleaned_data.get("anaesthetist")
    patient.refresh_from_db()
    if not patient.is_active or not user_can_access_patient(actor, patient):
        raise ValidationError({"patient": "The patient is inactive or outside your assigned facility scope."})
    if not theatre.is_active or not user_can_access_theatre(actor, theatre):
        raise ValidationError({"theatre": "The selected theatre is inactive or outside your assigned scope."})
    if not user_can_access_doctor(actor, surgeon):
        raise ValidationError({"surgeon": "The selected surgeon is outside your assigned department scope."})
    if anaesthetist and not user_can_access_doctor(actor, anaesthetist):
        raise ValidationError({"anaesthetist": "The selected anaesthetist is outside your assigned department scope."})
    if patient.branch_id and theatre.branch_id and patient.branch_id != theatre.branch_id:
        raise ValidationError({"theatre": "The theatre must be in the patient's assigned branch."})
    case = SurgicalCase(**cleaned_data, created_by=actor)
    case.full_clean()
    with audit_context(actor.pk, request_path):
        case.save()
        SurgicalCaseEvent.objects.create(
            surgical_case=case,
            from_status="",
            to_status=case.status,
            actor=actor,
            note="Surgical case scheduled.",
        )
        _audit(actor, "create", "patients.surgicalcase", case.pk, request_path)
    return case


@transaction.atomic
def record_surgical_checklist(*, surgical_case, actor, cleaned_data, request_path=""):
    case = SurgicalCase.objects.select_for_update().select_related(
        "patient", "theatre"
    ).get(pk=surgical_case.pk)
    if not user_can_access_patient(actor, case.patient) or not user_can_access_theatre(actor, case.theatre):
        raise ValidationError("This surgical case is outside your assigned facility or department scope.")
    if case.status not in {SurgicalCase.Status.PLANNED, SurgicalCase.Status.PREPARATION}:
        raise ValidationError("The pre-operative checklist is locked once the case enters theatre.")
    for field in (
        "patient_identity_confirmed", "consent_record_reviewed",
        "procedure_and_site_confirmed", "anaesthesia_review_recorded",
        "blood_plan_reviewed",
    ):
        setattr(case, field, bool(cleaned_data.get(field)))
    case.checklist_reviewed_by = actor
    case.checklist_reviewed_at = timezone.now()
    case.full_clean()
    with audit_context(actor.pk, request_path):
        case.save(update_fields=(
            "patient_identity_confirmed", "consent_record_reviewed",
            "procedure_and_site_confirmed", "anaesthesia_review_recorded",
            "blood_plan_reviewed", "checklist_reviewed_by",
            "checklist_reviewed_at", "updated_at",
        ))
        _audit(actor, "update", "patients.surgicalcase", case.pk, request_path)
    return case


@transaction.atomic
def transition_surgical_case(
    *, surgical_case, actor, target_status, note="", request_path="",
):
    case = SurgicalCase.objects.select_for_update().select_related(
        "patient", "theatre"
    ).get(pk=surgical_case.pk)
    if not user_can_access_patient(actor, case.patient) or not user_can_access_theatre(actor, case.theatre):
        raise ValidationError("This surgical case is outside your assigned facility or department scope.")
    allowed = {
        SurgicalCase.Status.PLANNED: {
            SurgicalCase.Status.PREPARATION, SurgicalCase.Status.CANCELLED,
        },
        SurgicalCase.Status.PREPARATION: {
            SurgicalCase.Status.IN_THEATRE, SurgicalCase.Status.CANCELLED,
        },
        SurgicalCase.Status.IN_THEATRE: {SurgicalCase.Status.RECOVERY},
        SurgicalCase.Status.RECOVERY: {SurgicalCase.Status.COMPLETED},
        SurgicalCase.Status.COMPLETED: set(),
        SurgicalCase.Status.CANCELLED: set(),
    }
    if target_status not in allowed.get(case.status, set()):
        raise ValidationError(f"Cannot move a surgical case from {case.status} to {target_status}.")
    note = (note or "").strip()
    if target_status == SurgicalCase.Status.IN_THEATRE and not case.checklist_complete:
        raise ValidationError("All checklist items must be confirmed and attributed before theatre entry.")
    if target_status == SurgicalCase.Status.CANCELLED and not note:
        raise ValidationError({"note": "A cancellation reason is required."})
    if target_status == SurgicalCase.Status.RECOVERY and not note:
        raise ValidationError({"note": "Record the procedure summary before recovery handover."})
    if target_status == SurgicalCase.Status.COMPLETED and not note:
        raise ValidationError({"note": "Record the recovery handover before completion."})

    previous = case.status
    now = timezone.now()
    case.status = target_status
    fields = ["status", "updated_at"]
    if target_status == SurgicalCase.Status.IN_THEATRE:
        case.actual_start = now
        fields.append("actual_start")
    elif target_status == SurgicalCase.Status.RECOVERY:
        case.actual_end = now
        case.procedure_summary = note
        fields.extend(["actual_end", "procedure_summary"])
    elif target_status == SurgicalCase.Status.COMPLETED:
        case.recovery_handover_note = note
        case.completed_by = actor
        case.completed_at = now
        fields.extend(["recovery_handover_note", "completed_by", "completed_at"])
    elif target_status == SurgicalCase.Status.CANCELLED:
        case.cancellation_reason = note
        fields.append("cancellation_reason")
    case._allow_status_transition = True
    case.full_clean()
    with audit_context(actor.pk, request_path):
        case.save(update_fields=tuple(fields))
        SurgicalCaseEvent.objects.create(
            surgical_case=case, from_status=previous, to_status=target_status,
            actor=actor, note=note,
        )
        _audit(actor, "transition", "patients.surgicalcase", case.pk, request_path)
    return case
