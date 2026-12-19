"""Blood-bank traceability services.

All compatibility results are manually entered and independently verified by
qualified staff. This module intentionally contains no ABO/Rh compatibility
algorithm and does not recommend a unit for transfusion.
"""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .facility_access import (
    user_can_access_doctor, user_can_access_patient, user_can_assign_patient_scope,
)
from .models import (
    AuditEvent, BloodBankEvent, BloodProductAllocation, BloodProductRequest,
    BloodProductUnit, Doctor, Patient,
)


def _audit(actor, action, model_label, object_pk, request_path=""):
    AuditEvent.objects.create(
        actor=actor,
        action=action,
        model_label=model_label,
        object_pk=str(object_pk),
        request_path=request_path[:255],
        metadata={"source": "blood-bank"},
    )


def _check_two_staff(actor, second_person, patient=None, unit=None):
    if not actor or not actor.is_active or not actor.is_staff:
        raise ValidationError("The action requires an active staff account.")
    if not second_person or not second_person.is_active or not second_person.is_staff:
        raise ValidationError("A second active staff member must independently verify this step.")
    if actor.pk == second_person.pk:
        raise ValidationError("The operator and independent verifier must be different people.")
    if patient and (
        not user_can_access_patient(actor, patient)
        or not user_can_access_patient(second_person, patient)
    ):
        raise ValidationError("Both staff members must be authorized for this patient.")
    if unit and (
        not user_can_assign_patient_scope(actor, unit.branch, unit.department)
        or not user_can_assign_patient_scope(second_person, unit.branch, unit.department)
    ):
        raise ValidationError("Both staff members must be authorized for this blood-bank location.")


@transaction.atomic
def create_blood_product_unit(*, cleaned_data, actor, request_path=""):
    branch = cleaned_data["branch"]
    department = cleaned_data.get("department")
    if not user_can_assign_patient_scope(actor, branch, department):
        raise ValidationError({"branch": "This inventory location is outside your assigned facility scope."})
    unit = BloodProductUnit(**cleaned_data, created_by=actor)
    unit.status = BloodProductUnit.Status.QUARANTINED
    unit.screening_status = BloodProductUnit.ScreeningStatus.PENDING
    unit.full_clean()
    unit.save()
    BloodBankEvent.objects.create(
        unit=unit, event_type=BloodBankEvent.EventType.UNIT_REGISTERED,
        actor=actor, note="Blood-component unit registered in quarantine.",
    )
    _audit(actor, "create", "patients.bloodproductunit", unit.pk, request_path)
    return unit


@transaction.atomic
def record_blood_unit_screening(
    *, unit, actor, verifier, screening_status, note="", request_path="",
):
    unit = BloodProductUnit.objects.select_for_update().select_related(
        "branch", "department"
    ).get(pk=unit.pk)
    if unit.status != BloodProductUnit.Status.QUARANTINED:
        raise ValidationError("Only quarantined units can receive a screening result.")
    _check_two_staff(actor, verifier, unit=unit)
    if screening_status not in {
        BloodProductUnit.ScreeningStatus.PASSED,
        BloodProductUnit.ScreeningStatus.FAILED,
    }:
        raise ValidationError({"screening_status": "Select a final staff-entered screening result."})
    if unit.expires_at <= timezone.localdate() and screening_status == BloodProductUnit.ScreeningStatus.PASSED:
        raise ValidationError({"screening_status": "An expired unit cannot be released as available."})
    now = timezone.now()
    unit.screening_status = screening_status
    unit.screened_by = actor
    unit.screening_verified_by = verifier
    unit.screened_at = now
    unit.screening_verified_at = now
    unit.screening_note = (note or "").strip()
    unit.status = (
        BloodProductUnit.Status.AVAILABLE
        if screening_status == BloodProductUnit.ScreeningStatus.PASSED
        else BloodProductUnit.Status.DISCARDED
    )
    unit._allow_blood_workflow_change = True
    unit.full_clean()
    unit.save(update_fields=(
        "screening_status", "screened_by", "screening_verified_by",
        "screened_at", "screening_verified_at", "screening_note",
        "status", "updated_at",
    ))
    BloodBankEvent.objects.create(
        unit=unit, event_type=BloodBankEvent.EventType.SCREENING,
        actor=actor, second_person=verifier,
        note=f"{screening_status}: {(note or '').strip()}",
    )
    _audit(actor, "update", "patients.bloodproductunit", unit.pk, request_path)
    return unit


@transaction.atomic
def create_blood_product_request(*, cleaned_data, actor, request_path=""):
    patient = Patient.objects.select_for_update().get(pk=cleaned_data["patient"].pk)
    doctor = Doctor.objects.get(pk=cleaned_data["requested_by"].pk)
    if not patient.is_active or not user_can_access_patient(actor, patient):
        raise ValidationError({"patient": "The patient is inactive or outside your assigned facility scope."})
    if not user_can_access_doctor(actor, doctor):
        raise ValidationError({"requested_by": "The requesting clinician is outside your assigned department scope."})
    request = BloodProductRequest(
        **{**cleaned_data, "patient": patient, "requested_by": doctor},
        created_by=actor,
    )
    request.full_clean()
    request.save()
    BloodBankEvent.objects.create(
        request=request, event_type=BloodBankEvent.EventType.REQUESTED,
        actor=actor, note=(request.request_note or "").strip(),
    )
    _audit(actor, "create", "patients.bloodproductrequest", request.pk, request_path)
    return request


@transaction.atomic
def reserve_blood_product_unit(*, blood_request, unit, actor, request_path=""):
    blood_request = BloodProductRequest.objects.select_for_update().select_related(
        "patient"
    ).get(pk=blood_request.pk)
    unit = BloodProductUnit.objects.select_for_update().select_related(
        "branch", "department"
    ).get(pk=unit.pk)
    if not user_can_access_patient(actor, blood_request.patient):
        raise ValidationError("This patient is outside your assigned facility or department scope.")
    if not user_can_assign_patient_scope(actor, unit.branch, unit.department):
        raise ValidationError("This blood-bank location is outside your assigned facility scope.")
    if blood_request.status in {
        BloodProductRequest.Status.FULFILLED,
        BloodProductRequest.Status.CANCELLED,
    }:
        raise ValidationError("This request is already closed.")
    if unit.status != BloodProductUnit.Status.AVAILABLE:
        raise ValidationError("Only available units may be reserved.")
    if unit.screening_status != BloodProductUnit.ScreeningStatus.PASSED:
        raise ValidationError("The unit does not have a passed, verified screening result.")
    if unit.expires_at <= timezone.localdate():
        raise ValidationError("The unit has expired and cannot be reserved.")
    if unit.component != blood_request.component:
        raise ValidationError("The component type does not match the request.")
    if (
        blood_request.patient.branch_id
        and unit.branch_id != blood_request.patient.branch_id
    ):
        raise ValidationError("The unit must be held by the patient's assigned branch; use an approved inter-branch transfer process.")
    active_allocations = blood_request.allocations.filter(
        status__in=(
            BloodProductAllocation.Status.RESERVED,
            BloodProductAllocation.Status.CROSSMATCHED,
            BloodProductAllocation.Status.ISSUED,
        )
    ).count()
    if active_allocations >= blood_request.units_requested:
        raise ValidationError("The requested number of units is already allocated.")
    allocation = BloodProductAllocation.objects.create(
        request=blood_request, unit=unit,
    )
    unit.status = BloodProductUnit.Status.RESERVED
    unit._allow_blood_workflow_change = True
    unit.save(update_fields=("status", "updated_at"))
    BloodBankEvent.objects.create(
        allocation=allocation, event_type=BloodBankEvent.EventType.UNIT_RESERVED,
        actor=actor, note="Unit reserved for the request; compatibility not determined by the application.",
    )
    _audit(actor, "create", "patients.bloodproductallocation", allocation.pk, request_path)
    return allocation


@transaction.atomic
def record_blood_crossmatch(
    *, allocation, actor, verifier, sample_reference,
    compatibility_result, note="", request_path="",
):
    allocation = BloodProductAllocation.objects.select_for_update().select_related(
        "request__patient", "unit__branch", "unit__department"
    ).get(pk=allocation.pk)
    if allocation.status != BloodProductAllocation.Status.RESERVED:
        raise ValidationError("Only a reserved allocation can receive a crossmatch attestation.")
    _check_two_staff(actor, verifier, patient=allocation.request.patient, unit=allocation.unit)
    if compatibility_result not in {
        BloodProductAllocation.CompatibilityResult.COMPATIBLE,
        BloodProductAllocation.CompatibilityResult.INCOMPATIBLE,
    }:
        raise ValidationError({"compatibility_result": "Choose the result documented by the qualified blood-bank staff."})
    if not (sample_reference or "").strip():
        raise ValidationError({"sample_reference": "Record the laboratory sample reference."})
    now = timezone.now()
    allocation.compatibility_result = compatibility_result
    allocation.sample_reference = sample_reference.strip()
    allocation.crossmatch_performed_by = actor
    allocation.crossmatch_verified_by = verifier
    allocation.crossmatch_performed_at = now
    allocation.crossmatch_verified_at = now
    allocation.status = BloodProductAllocation.Status.CROSSMATCHED
    allocation._allow_blood_workflow_change = True
    allocation.full_clean()
    allocation.save(update_fields=(
        "compatibility_result", "sample_reference", "crossmatch_performed_by",
        "crossmatch_verified_by", "crossmatch_performed_at",
        "crossmatch_verified_at", "status",
    ))
    if compatibility_result == BloodProductAllocation.CompatibilityResult.INCOMPATIBLE:
        unit = allocation.unit
        unit.status = BloodProductUnit.Status.QUARANTINED
        unit._allow_blood_workflow_change = True
        unit.save(update_fields=("status", "updated_at"))
    BloodBankEvent.objects.create(
        allocation=allocation, event_type=BloodBankEvent.EventType.CROSSMATCH,
        actor=actor, second_person=verifier,
        note=f"Staff-recorded result: {compatibility_result}. Sample: {sample_reference.strip()}. {(note or '').strip()}",
    )
    _audit(actor, "update", "patients.bloodproductallocation", allocation.pk, request_path)
    return allocation


@transaction.atomic
def issue_blood_product_unit(
    *, allocation, actor, issue_checker,
    patient_identity_confirmed, unit_identity_confirmed,
    note="", request_path="",
):
    allocation = BloodProductAllocation.objects.select_for_update().select_related(
        "request__patient", "unit__branch", "unit__department"
    ).get(pk=allocation.pk)
    if allocation.status != BloodProductAllocation.Status.CROSSMATCHED:
        raise ValidationError("Only a crossmatched allocation can proceed to issue verification.")
    if allocation.compatibility_result != BloodProductAllocation.CompatibilityResult.COMPATIBLE:
        raise ValidationError("The manually recorded crossmatch is not marked compatible; the application will not override it.")
    _check_two_staff(
        actor, issue_checker, patient=allocation.request.patient,
        unit=allocation.unit,
    )
    if not patient_identity_confirmed or not unit_identity_confirmed:
        raise ValidationError("Both patient identity and unit identity checks must be attested.")
    now = timezone.now()
    allocation.patient_identity_confirmed = True
    allocation.unit_identity_confirmed = True
    allocation.issued_by = actor
    allocation.issue_checked_by = issue_checker
    allocation.issued_at = now
    allocation.status = BloodProductAllocation.Status.ISSUED
    allocation._allow_blood_workflow_change = True
    allocation.full_clean()
    allocation.save(update_fields=(
        "patient_identity_confirmed", "unit_identity_confirmed",
        "issued_by", "issue_checked_by", "issued_at", "status",
    ))
    unit = allocation.unit
    unit.status = BloodProductUnit.Status.ISSUED
    unit._allow_blood_workflow_change = True
    unit.save(update_fields=("status", "updated_at"))
    request = allocation.request
    issued_count = request.allocations.filter(
        status=BloodProductAllocation.Status.ISSUED
    ).count()
    request.status = (
        BloodProductRequest.Status.FULFILLED
        if issued_count >= request.units_requested
        else BloodProductRequest.Status.PARTIAL
    )
    request._allow_blood_workflow_change = True
    request.save(update_fields=("status", "updated_at"))
    BloodBankEvent.objects.create(
        allocation=allocation, event_type=BloodBankEvent.EventType.ISSUED,
        actor=actor, second_person=issue_checker, note=(note or "").strip(),
    )
    _audit(actor, "issue", "patients.bloodproductallocation", allocation.pk, request_path)
    return allocation
