"""Controlled pharmacy stock, prescribing, dispensing and administration services."""
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Case, IntegerField, Sum, Value, When
from django.utils import timezone

from .facility_access import user_can_access_patient
from .middleware import audit_context, current_audit_context
from .models import (
    Admission, MedicationAdministration, MedicationBatch,
    MedicationPrescription, MedicationPrescriptionItem, MedicationStockMovement,
)


def _service_audit(actor):
    current_actor, request_path = current_audit_context()
    if current_actor is None and actor is not None:
        return audit_context(actor.pk, request_path)
    return audit_context(current_actor, request_path)


@transaction.atomic
def create_medication_prescription(*, patient, prescriber, actor, encounter=None):
    patient.refresh_from_db()
    if not patient.is_active:
        raise ValidationError({"patient": "Inactive patients cannot receive prescriptions."})
    if not user_can_access_patient(actor, patient):
        raise ValidationError({"patient": "This patient is outside your assigned facility or department scope."})
    if encounter and encounter.patient_id != patient.pk:
        raise ValidationError({"encounter": "The selected encounter belongs to another patient."})
    prescription = MedicationPrescription(
        patient=patient,
        encounter=encounter,
        prescriber=prescriber,
        created_by=actor,
    )
    prescription.full_clean()
    with _service_audit(actor):
        prescription.save()
    return prescription


@transaction.atomic
def add_prescription_item(*, prescription, medication, cleaned_data, actor):
    prescription = MedicationPrescription.objects.select_for_update().select_related("patient").get(pk=prescription.pk)
    if not user_can_access_patient(actor, prescription.patient):
        raise ValidationError("This patient is outside your assigned facility or department scope.")
    if prescription.status != MedicationPrescription.Status.DRAFT:
        raise ValidationError("Items can only be added to a draft prescription.")
    item = MedicationPrescriptionItem(prescription=prescription, medication=medication, **cleaned_data)
    item.full_clean()
    item.save()
    return item


@transaction.atomic
def sign_medication_prescription(*, prescription, actor, allergy_review_note):
    prescription = MedicationPrescription.objects.select_for_update().get(pk=prescription.pk)
    if prescription.status != MedicationPrescription.Status.DRAFT:
        raise ValidationError("Only a draft prescription can be signed.")
    if not prescription.items.exists():
        raise ValidationError("Add at least one medication item before signing.")
    note = (allergy_review_note or "").strip()
    if not note:
        raise ValidationError({"allergy_review_note": "Record that the patient allergy list was reviewed."})
    now = timezone.now()
    prescription.status = MedicationPrescription.Status.SIGNED
    prescription.signed_by = actor
    prescription.signed_at = now
    prescription.allergy_reviewed_by = actor
    prescription.allergy_reviewed_at = now
    prescription.allergy_review_note = note
    prescription.full_clean()
    with _service_audit(actor):
        prescription.save(update_fields=(
            "status", "signed_by", "signed_at", "allergy_reviewed_by",
            "allergy_reviewed_at", "allergy_review_note", "updated_at",
        ))
    return prescription


@transaction.atomic
def cancel_medication_prescription(*, prescription, actor, reason):
    prescription = MedicationPrescription.objects.select_for_update().get(pk=prescription.pk)
    if prescription.status == MedicationPrescription.Status.CANCELLED:
        raise ValidationError("This prescription is already cancelled.")
    if not reason or not reason.strip():
        raise ValidationError({"reason": "A cancellation reason is required."})
    prescription.status = MedicationPrescription.Status.CANCELLED
    prescription.cancelled_by = actor
    prescription.cancelled_at = timezone.now()
    prescription.cancellation_reason = reason.strip()
    prescription.full_clean()
    with _service_audit(actor):
        prescription.save(update_fields=(
            "status", "cancelled_by", "cancelled_at", "cancellation_reason", "updated_at",
        ))
    return prescription


@transaction.atomic
def record_pharmacy_stock_movement(
    *, batch, movement_type, quantity, actor, reference="", notes=""
):
    """Receive or adjust stock with a reasoned, attributed ledger entry."""
    batch = MedicationBatch.objects.select_for_update().select_related("medication").get(pk=batch.pk)
    if not batch.medication.is_active:
        raise ValidationError({"batch": "Stock movements are disabled for inactive medicines."})
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise ValidationError({"quantity": "Enter a whole-number quantity of at least one."})
    if movement_type not in {
        MedicationStockMovement.MovementType.RECEIPT,
        MedicationStockMovement.MovementType.ADJUSTMENT_IN,
        MedicationStockMovement.MovementType.ADJUSTMENT_OUT,
    }:
        raise ValidationError({"movement_type": "Dispensing is performed only from a signed prescription."})
    movement = MedicationStockMovement(
        batch=batch, movement_type=movement_type, quantity=quantity,
        reference=reference.strip(), notes=notes.strip(), actor=actor,
    )
    movement.full_clean()
    if movement_type == MedicationStockMovement.MovementType.ADJUSTMENT_OUT:
        if quantity > batch.quantity_on_hand:
            raise ValidationError({"quantity": "The adjustment exceeds available stock."})
        batch.quantity_on_hand -= quantity
    else:
        batch.quantity_on_hand += quantity
    with _service_audit(actor):
        batch.save(update_fields=("quantity_on_hand", "updated_at"))
        movement.save()
    return movement


@transaction.atomic
def dispense_prescription_item(*, prescription_item, actor, quantity):
    """Dispense a signed order using first-expiry-first-out batch selection."""
    item = MedicationPrescriptionItem.objects.select_for_update().select_related(
        "prescription", "medication"
    ).get(pk=prescription_item.pk)
    if not user_can_access_patient(actor, item.prescription.patient):
        raise ValidationError("This patient is outside your assigned facility or department scope.")
    if item.prescription.status != MedicationPrescription.Status.SIGNED:
        raise ValidationError("Only signed prescriptions can be dispensed.")
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise ValidationError({"quantity": "Enter a whole-number quantity of at least one."})

    already_dispensed = item.dispense_movements.filter(
        movement_type=MedicationStockMovement.MovementType.DISPENSE
    ).aggregate(total=Sum("quantity"))["total"] or 0
    remaining_order = item.quantity - already_dispensed
    if quantity > remaining_order:
        raise ValidationError({"quantity": f"Only {remaining_order} unit(s) remain on this prescription item."})

    today = timezone.localdate()
    batches = list(
        MedicationBatch.objects.select_for_update().filter(
            medication=item.medication,
            quantity_on_hand__gt=0,
        ).filter(
            # An unknown expiry date is not assumed safe to dispense.
            expiry_date__isnull=False,
            expiry_date__gte=today,
        ).annotate(
            expiry_null_order=Case(
                When(expiry_date__isnull=True, then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            )
        ).order_by("expiry_null_order", "expiry_date", "pk")
    )
    available = sum(batch.quantity_on_hand for batch in batches)
    if available < quantity:
        raise ValidationError({
            "quantity": f"Only {available} unexpired unit(s) are available; no stock was issued."
        })

    movements = []
    remaining = quantity
    for batch in batches:
        if remaining == 0:
            break
        take = min(batch.quantity_on_hand, remaining)
        batch.quantity_on_hand -= take
        movement = MedicationStockMovement(
            batch=batch,
            movement_type=MedicationStockMovement.MovementType.DISPENSE,
            quantity=take,
            prescription_item=item,
            reference=f"Prescription #{item.prescription_id}",
            actor=actor,
        )
        movement.full_clean()
        batch.save(update_fields=("quantity_on_hand", "updated_at"))
        movement.save()
        movements.append(movement)
        remaining -= take
    return movements


@transaction.atomic
def record_medication_administration(
    *, prescription_item, actor, status, dose_administered="",
    route="", units_administered=0, reason="", admission=None, scheduled_for=None,
):
    item = MedicationPrescriptionItem.objects.select_for_update().select_related(
        "prescription", "prescription__patient"
    ).get(pk=prescription_item.pk)
    if not user_can_access_patient(actor, item.prescription.patient):
        raise ValidationError("This patient is outside your assigned facility or department scope.")
    if item.prescription.status != MedicationPrescription.Status.SIGNED:
        raise ValidationError("Only signed prescriptions may have administration records.")
    if admission:
        admission = Admission.objects.select_for_update().get(pk=admission.pk)
        if admission.patient_id != item.prescription.patient_id:
            raise ValidationError({"admission": "The admission belongs to a different patient."})
        if admission.status != Admission.Status.ADMITTED:
            raise ValidationError({"admission": "Only an active admission can be linked."})
    if status == MedicationAdministration.Status.GIVEN:
        dispensed = item.dispense_movements.filter(
            movement_type=MedicationStockMovement.MovementType.DISPENSE
        ).aggregate(total=Sum("quantity"))["total"] or 0
        administered = item.administrations.filter(
            status=MedicationAdministration.Status.GIVEN
        ).aggregate(total=Sum("units_administered"))["total"] or 0
        if units_administered > dispensed - administered:
            raise ValidationError({
                "units_administered": "This exceeds the dispensed units remaining for this prescription item."
            })
    record = MedicationAdministration(
        prescription_item=item,
        admission=admission,
        scheduled_for=scheduled_for,
        status=status,
        dose_administered=dose_administered.strip(),
        route=route.strip(),
        units_administered=units_administered,
        reason=reason.strip(),
        recorded_by=actor,
    )
    record.full_clean()
    with _service_audit(actor):
        record.save()
    return record
