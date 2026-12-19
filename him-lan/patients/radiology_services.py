"""Manual imaging order, examination and independently verified reporting services."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .facility_access import user_can_access_patient
from .middleware import audit_context, current_audit_context
from .models import ClinicalEncounter, Doctor, ImagingOrder, ImagingReport, Patient


def _audit_as(actor):
    current_actor, request_path = current_audit_context()
    if current_actor is None and actor is not None:
        return audit_context(actor.pk, request_path)
    return audit_context(current_actor, request_path)


def _save_order(order, actor, update_fields=None):
    order._allow_status_transition = True
    order.full_clean()
    with _audit_as(actor):
        order.save(update_fields=update_fields)
    return order


@transaction.atomic
def create_imaging_order(
    *, patient, ordering_doctor, actor, modality, body_site,
    procedure_name, clinical_indication, priority, encounter=None,
):
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    doctor = Doctor.objects.get(pk=ordering_doctor.pk)
    if not patient.is_active:
        raise ValidationError({"patient": "Inactive patients cannot receive new imaging orders."})
    if not user_can_access_patient(actor, patient):
        raise ValidationError({"patient": "This patient is outside your assigned facility or department scope."})
    if not doctor.is_available:
        raise ValidationError({"ordering_doctor": "The selected doctor is not available."})
    if encounter:
        encounter = ClinicalEncounter.objects.get(pk=encounter.pk)
        if encounter.patient_id != patient.pk:
            raise ValidationError({"encounter": "The encounter belongs to a different patient."})
        if encounter.doctor_id != doctor.pk:
            raise ValidationError({"ordering_doctor": "The ordering doctor must match the signed encounter."})
        if encounter.status != ClinicalEncounter.Status.SIGNED:
            raise ValidationError({"encounter": "Only a signed encounter can be linked."})
    order = ImagingOrder(
        patient=patient, encounter=encounter, ordering_doctor=doctor,
        modality=modality, body_site=body_site.strip(),
        procedure_name=procedure_name.strip(),
        clinical_indication=clinical_indication.strip(),
        priority=priority, requested_by=actor,
    )
    order.full_clean()
    with _audit_as(actor):
        order.save()
    return order


@transaction.atomic
def schedule_imaging_order(*, order, actor, scheduled_for):
    order = ImagingOrder.objects.select_for_update().get(pk=order.pk)
    if order.status != ImagingOrder.Status.ORDERED:
        raise ValidationError("Only a newly ordered imaging study can be scheduled.")
    if scheduled_for <= timezone.now():
        raise ValidationError({"scheduled_for": "Choose a future examination time."})
    order.status = ImagingOrder.Status.SCHEDULED
    order.scheduled_for = scheduled_for
    order.scheduled_by = actor
    return _save_order(order, actor, ("status", "scheduled_for", "scheduled_by", "updated_at"))


@transaction.atomic
def start_imaging_order(*, order, actor):
    order = ImagingOrder.objects.select_for_update().get(pk=order.pk)
    if order.status != ImagingOrder.Status.SCHEDULED:
        raise ValidationError("Only a scheduled imaging study can be started.")
    order.status = ImagingOrder.Status.IN_PROGRESS
    order.started_at = timezone.now()
    order.started_by = actor
    return _save_order(order, actor, ("status", "started_at", "started_by", "updated_at"))


@transaction.atomic
def mark_imaging_performed(*, order, actor):
    order = ImagingOrder.objects.select_for_update().get(pk=order.pk)
    if order.status != ImagingOrder.Status.IN_PROGRESS:
        raise ValidationError("Only an imaging study in progress can be marked performed.")
    order.status = ImagingOrder.Status.PERFORMED
    order.performed_at = timezone.now()
    order.performed_by = actor
    return _save_order(order, actor, ("status", "performed_at", "performed_by", "updated_at"))


@transaction.atomic
def cancel_imaging_order(*, order, actor, reason):
    order = ImagingOrder.objects.select_for_update().get(pk=order.pk)
    if order.status not in {ImagingOrder.Status.ORDERED, ImagingOrder.Status.SCHEDULED}:
        raise ValidationError("An imaging study cannot be cancelled after acquisition has started.")
    if not reason or not reason.strip():
        raise ValidationError({"reason": "A cancellation reason is required."})
    order.status = ImagingOrder.Status.CANCELLED
    order.cancelled_at = timezone.now()
    order.cancelled_by = actor
    order.cancellation_reason = reason.strip()
    return _save_order(order, actor, (
        "status", "cancelled_at", "cancelled_by", "cancellation_reason", "updated_at",
    ))


@transaction.atomic
def create_imaging_report_draft(*, order, actor, cleaned_data):
    order = ImagingOrder.objects.select_for_update().get(pk=order.pk)
    if order.status != ImagingOrder.Status.PERFORMED:
        raise ValidationError("A report can only be drafted after the study is marked performed.")
    if ImagingReport.objects.filter(order=order).exists():
        raise ValidationError("A report already exists for this imaging order.")
    report = ImagingReport(order=order, authored_by=actor, **cleaned_data)
    report.full_clean()
    with _audit_as(actor):
        report.save()
    return report


@transaction.atomic
def update_imaging_report_draft(*, report, actor, cleaned_data):
    report = ImagingReport.objects.select_for_update().get(pk=report.pk)
    if report.status != ImagingReport.Status.DRAFT:
        raise ValidationError("Only draft imaging reports can be edited.")
    if actor.pk != report.authored_by_id:
        raise ValidationError("Only the report author can edit a draft.")
    for field in ("technique", "findings", "impression", "recommendations"):
        setattr(report, field, cleaned_data.get(field, ""))
    report.full_clean()
    with _audit_as(actor):
        report.save(update_fields=(
            "technique", "findings", "impression", "recommendations", "updated_at",
        ))
    return report


@transaction.atomic
def submit_imaging_report(*, report, actor):
    report = ImagingReport.objects.select_for_update().get(pk=report.pk)
    if report.status != ImagingReport.Status.DRAFT:
        raise ValidationError("Only a draft imaging report can be submitted.")
    if actor.pk != report.authored_by_id:
        raise ValidationError("The report author must submit their own draft.")
    report.status = ImagingReport.Status.SUBMITTED
    report.submitted_by = actor
    report.submitted_at = timezone.now()
    report._allow_status_transition = True
    report.full_clean()
    with _audit_as(actor):
        report.save(update_fields=("status", "submitted_by", "submitted_at", "updated_at"))
    return report


@transaction.atomic
def verify_imaging_report(*, report, actor):
    report = ImagingReport.objects.select_for_update().get(pk=report.pk)
    if report.status != ImagingReport.Status.SUBMITTED:
        raise ValidationError("Only a submitted imaging report can be verified.")
    if actor.pk == report.submitted_by_id:
        raise ValidationError("A different authorised staff member must verify this report.")
    report.status = ImagingReport.Status.VERIFIED
    report.verified_by = actor
    report.verified_at = timezone.now()
    report._allow_status_transition = True
    report.full_clean()
    with _audit_as(actor):
        report.save(update_fields=("status", "verified_by", "verified_at", "updated_at"))
    order = ImagingOrder.objects.select_for_update().get(pk=report.order_id)
    if order.status != ImagingOrder.Status.PERFORMED:
        raise ValidationError("The imaging order is no longer awaiting its report.")
    order.status = ImagingOrder.Status.REPORTED
    _save_order(order, actor, ("status", "updated_at"))
    return report
