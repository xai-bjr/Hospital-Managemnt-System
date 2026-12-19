from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .facility_access import user_can_access_patient
from .models import (
    AuditEvent, ClinicalEncounter, Doctor, LabOrder, LabOrderItem,
    LabTestCatalog, Patient,
)


def _audit(actor, action, label, object_pk, metadata=None):
    AuditEvent.objects.create(
        actor=actor, action=action, model_label=label, object_pk=str(object_pk),
        metadata=metadata or {},
    )


def _refresh_order_status(order):
    items = list(order.items.values_list('status', flat=True))
    if not items:
        return order
    if all(status in {LabOrderItem.Status.VERIFIED, LabOrderItem.Status.CANCELLED} for status in items):
        order.status = (
            LabOrder.Status.COMPLETED
            if any(status == LabOrderItem.Status.VERIFIED for status in items)
            else LabOrder.Status.CANCELLED
        )
    elif any(status != LabOrderItem.Status.ORDERED for status in items):
        order.status = LabOrder.Status.IN_PROGRESS
    else:
        order.status = LabOrder.Status.ORDERED
    order.save(update_fields=('status', 'updated_at'))
    return order


@transaction.atomic
def create_lab_order(*, patient, ordering_doctor, tests, actor, encounter=None, clinical_notes=''):
    """Create a lab order and immutable test-definition snapshots."""
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    ordering_doctor = Doctor.objects.get(pk=ordering_doctor.pk)
    if not patient.is_active:
        raise ValidationError({'patient': 'Inactive patient records cannot receive new laboratory orders.'})
    if not user_can_access_patient(actor, patient):
        raise ValidationError({'patient': 'This patient is outside your assigned facility or department scope.'})
    if encounter is not None:
        encounter = ClinicalEncounter.objects.get(pk=encounter.pk)
        if encounter.patient_id != patient.pk:
            raise ValidationError({'encounter': 'The encounter belongs to a different patient.'})
        if encounter.doctor_id != ordering_doctor.pk:
            raise ValidationError({'ordering_doctor': 'The selected doctor does not own this encounter.'})
    requested_test_ids = [test.pk for test in tests]
    if not requested_test_ids:
        raise ValidationError({'tests': 'Select at least one active laboratory test.'})
    if len(set(requested_test_ids)) != len(requested_test_ids):
        raise ValidationError({'tests': 'The same laboratory test cannot be added twice to one order.'})
    selected_tests = list(
        LabTestCatalog.objects.select_for_update().filter(
            pk__in=requested_test_ids, is_active=True
        ).order_by('pk')
    )
    if len(selected_tests) != len(requested_test_ids):
        raise ValidationError({'tests': 'One or more selected laboratory tests are inactive or unavailable.'})
    order = LabOrder(
        patient=patient, encounter=encounter, ordering_doctor=ordering_doctor,
        clinical_notes=(clinical_notes or '').strip(), ordered_by=actor,
    )
    order.full_clean()
    order.save()
    items = []
    for test in selected_tests:
        item = LabOrderItem(
            order=order, test=test, specimen_type=test.specimen_type,
            result_unit=test.result_unit, reference_range_snapshot=test.reference_range,
        )
        item.full_clean()
        item.save()
        items.append(item)
    _audit(actor, 'create', 'patients.laborder', order.pk, {
        'patient_id': patient.pk, 'test_count': len(items),
        'accessions': [item.accession_number for item in items],
    })
    return order


@transaction.atomic
def collect_lab_sample(*, item, actor):
    item = LabOrderItem.objects.select_for_update().get(pk=item.pk)
    if item.order.status in {LabOrder.Status.CANCELLED, LabOrder.Status.COMPLETED}:
        raise ValidationError('This laboratory order is already closed.')
    if item.status != LabOrderItem.Status.ORDERED:
        raise ValidationError('Only an ordered test can be collected.')
    item.status = LabOrderItem.Status.COLLECTED
    item.collected_at = timezone.now()
    item.collected_by = actor
    item.full_clean()
    item.save(update_fields=('status', 'collected_at', 'collected_by', 'updated_at'))
    _refresh_order_status(item.order)
    _audit(actor, 'update', 'patients.laborderitem', item.pk, {
        'status': item.status, 'accession_number': item.accession_number,
    })
    return item


@transaction.atomic
def start_lab_processing(*, item, actor):
    item = LabOrderItem.objects.select_for_update().get(pk=item.pk)
    if item.status != LabOrderItem.Status.COLLECTED:
        raise ValidationError('A sample must be collected before laboratory processing starts.')
    item.status = LabOrderItem.Status.IN_PROGRESS
    item.full_clean()
    item.save(update_fields=('status', 'updated_at'))
    _refresh_order_status(item.order)
    _audit(actor, 'update', 'patients.laborderitem', item.pk, {'status': item.status})
    return item


@transaction.atomic
def enter_lab_result(*, item, result_value, actor, result_notes=''):
    item = LabOrderItem.objects.select_for_update().get(pk=item.pk)
    if item.status != LabOrderItem.Status.IN_PROGRESS:
        raise ValidationError('Results can only be entered after the sample is collected and processing has started.')
    result_value = (result_value or '').strip()
    if not result_value:
        raise ValidationError({'result_value': 'Enter the laboratory result value.'})
    item.result_value = result_value[:2000]
    item.result_notes = (result_notes or '').strip()
    item.resulted_at = timezone.now()
    item.resulted_by = actor
    item.status = LabOrderItem.Status.RESULTED
    item.full_clean()
    item.save(update_fields=(
        'result_value', 'result_notes', 'resulted_at', 'resulted_by', 'status', 'updated_at',
    ))
    _refresh_order_status(item.order)
    _audit(actor, 'update', 'patients.laborderitem', item.pk, {
        'status': item.status, 'accession_number': item.accession_number,
    })
    return item


@transaction.atomic
def verify_lab_result(*, item, actor):
    item = LabOrderItem.objects.select_for_update().get(pk=item.pk)
    if item.status != LabOrderItem.Status.RESULTED:
        raise ValidationError('Only a resulted test can be verified.')
    if item.resulted_by_id == actor.pk:
        raise ValidationError('A different authorised staff member must verify this result.')
    item.status = LabOrderItem.Status.VERIFIED
    item.verified_at = timezone.now()
    item.verified_by = actor
    item.full_clean()
    item.save(update_fields=('status', 'verified_at', 'verified_by', 'updated_at'))
    _refresh_order_status(item.order)
    _audit(actor, 'update', 'patients.laborderitem', item.pk, {
        'status': item.status, 'verified_by_id': actor.pk,
    })
    return item


@transaction.atomic
def cancel_lab_order(*, order, actor, reason):
    order = LabOrder.objects.select_for_update().get(pk=order.pk)
    reason = (reason or '').strip()
    if not reason:
        raise ValidationError({'reason': 'A cancellation reason is required.'})
    if order.status in {LabOrder.Status.COMPLETED, LabOrder.Status.CANCELLED}:
        raise ValidationError('A completed or cancelled laboratory order cannot be cancelled again.')
    items = list(order.items.select_for_update())
    if any(item.status in {LabOrderItem.Status.RESULTED, LabOrderItem.Status.VERIFIED} for item in items):
        raise ValidationError('An order with entered or verified results cannot be cancelled through this workflow.')
    for item in items:
        item.status = LabOrderItem.Status.CANCELLED
        item.save(update_fields=('status', 'updated_at'))
    order.status = LabOrder.Status.CANCELLED
    order.clinical_notes = (
        f'{order.clinical_notes}\nCancellation reason: {reason}'
    ).strip()
    order.save(update_fields=('status', 'clinical_notes', 'updated_at'))
    _audit(actor, 'update', 'patients.laborder', order.pk, {
        'status': order.status, 'cancellation_reason': reason[:500],
    })
    return order