"""Transactional inpatient admission, transfer and discharge operations."""
from functools import wraps

from django.core.exceptions import ValidationError

from .facility_access import user_can_access_patient, user_can_access_ward, user_can_access_doctor
from django.db import transaction
from django.utils import timezone

from .middleware import audit_context, current_audit_context
from .models import Admission, AdmissionTransfer, Bed, Patient, StockMovement, SupplyItem, SupplyLot


def audit_service_actor(function):
    """Preserve request audit context or supply the explicit service actor."""
    @wraps(function)
    def wrapper(*args, **kwargs):
        current_actor, request_path = current_audit_context()
        actor = kwargs.get("actor")
        if current_actor is not None or actor is None:
            return function(*args, **kwargs)
        with audit_context(actor.pk, request_path):
            return function(*args, **kwargs)
    return wrapper


@transaction.atomic
@audit_service_actor
def admit_patient(*, patient, bed, actor, attending_doctor=None, reason=""):
    """Admit one active patient to one available bed."""
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    bed = Bed.objects.select_for_update().select_related("ward").get(pk=bed.pk)

    if not patient.is_active:
        raise ValidationError({"patient": "Inactive patient records cannot be admitted."})
    if not user_can_access_patient(actor, patient):
        raise ValidationError({"patient": "This patient is outside your assigned facility or department scope."})
    if not user_can_access_ward(actor, bed.ward):
        raise ValidationError({"bed": "The selected ward is outside your assigned branch or department scope."})
    if attending_doctor and not user_can_access_doctor(actor, attending_doctor):
        raise ValidationError({"attending_doctor": "The selected doctor is outside your assigned department scope."})
    if Admission.objects.select_for_update().filter(
        patient=patient, status=Admission.Status.ADMITTED
    ).exists():
        raise ValidationError({"patient": "This patient already has an active admission."})
    if bed.is_occupied and patient.assigned_bed_id != bed.pk:
        raise ValidationError({"bed": "This bed is already occupied."})
    if patient.assigned_bed_id and patient.assigned_bed_id != bed.pk:
        raise ValidationError({
            "patient": "The patient already has a bed assignment. Resolve it before creating an admission."
        })

    admission = Admission(
        patient=patient,
        ward=bed.ward,
        bed=bed,
        attending_doctor=attending_doctor,
        reason=reason.strip(),
        admitted_by=actor,
    )
    admission.full_clean()
    admission.save()

    if patient.assigned_bed_id != bed.pk:
        patient.assigned_bed = bed
        patient.save(update_fields=("assigned_bed",))
    return admission


@transaction.atomic
@audit_service_actor
def transfer_admission(*, admission, new_bed, actor, reason):
    """Move an active admission and retain a transfer history record."""
    admission = Admission.objects.select_for_update().select_related(
        "patient", "ward", "bed"
    ).get(pk=admission.pk)
    new_bed = Bed.objects.select_for_update().select_related("ward").get(pk=new_bed.pk)

    if not user_can_access_patient(actor, admission.patient):
        raise ValidationError({"admission": "This patient is outside your assigned facility or department scope."})
    if not user_can_access_ward(actor, new_bed.ward):
        raise ValidationError({"bed": "The destination ward is outside your assigned branch or department scope."})
    if admission.status != Admission.Status.ADMITTED:
        raise ValidationError({"admission": "Only active admissions can be transferred."})
    if new_bed.pk == admission.bed_id:
        raise ValidationError({"bed": "The patient is already assigned to this bed."})
    if new_bed.is_occupied:
        raise ValidationError({"bed": "The selected bed is already occupied."})

    transfer = AdmissionTransfer(
        admission=admission,
        from_ward=admission.ward,
        from_bed=admission.bed,
        to_ward=new_bed.ward,
        to_bed=new_bed,
        performed_by=actor,
        reason=reason.strip(),
    )
    transfer.full_clean()
    transfer.save()

    admission.ward = new_bed.ward
    admission.bed = new_bed
    admission.full_clean()
    admission.save(update_fields=("ward", "bed", "updated_at"))

    patient = Patient.objects.select_for_update().get(pk=admission.patient_id)
    patient.assigned_bed = new_bed
    patient.save(update_fields=("assigned_bed",))
    return admission


@transaction.atomic
@audit_service_actor
def discharge_admission(*, admission, actor, discharge_summary=""):
    """Discharge an active admission and release its bed without deleting history."""
    admission = Admission.objects.select_for_update().select_related(
        "patient", "bed"
    ).get(pk=admission.pk)
    if not user_can_access_patient(actor, admission.patient):
        raise ValidationError({"admission": "This patient is outside your assigned facility or department scope."})
    if admission.status != Admission.Status.ADMITTED:
        raise ValidationError({"admission": "This admission has already been discharged."})

    admission.status = Admission.Status.DISCHARGED
    admission.discharged_at = timezone.now()
    admission.discharge_summary = discharge_summary.strip()
    admission.discharged_by = actor
    admission.full_clean()
    admission.save(update_fields=(
        "status", "discharged_at", "discharge_summary", "discharged_by", "updated_at"
    ))

    patient = Patient.objects.select_for_update().get(pk=admission.patient_id)
    if patient.assigned_bed_id == admission.bed_id:
        patient.assigned_bed = None
        patient.save(update_fields=("assigned_bed",))
    else:
        Bed.objects.filter(pk=admission.bed_id).update(is_occupied=False)
    return admission



@transaction.atomic
@audit_service_actor
def record_stock_movement(
    *, lot, movement_type, quantity, actor, reference="", notes=""
):
    """Record a receipt, issue, or controlled adjustment against one supply lot.

    The lot row is locked on databases that support SELECT FOR UPDATE. A
    database check constraint provides a second guard against negative stock.
    Every stock change creates an immutable-in-the-UI ledger entry.
    """
    lot = SupplyLot.objects.select_for_update().select_related("item").get(pk=lot.pk)
    item = SupplyItem.objects.select_for_update().get(pk=lot.item_id)

    if not item.is_active:
        raise ValidationError({"lot": "Stock movements are disabled for inactive supply items."})
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise ValidationError({"quantity": "Enter a whole-number quantity of at least one."})
    if movement_type in {
        StockMovement.MovementType.ADJUSTMENT_IN,
        StockMovement.MovementType.ADJUSTMENT_OUT,
    } and not notes.strip():
        raise ValidationError({"notes": "Explain the reason for every stock adjustment."})

    movement = StockMovement(
        lot=lot,
        movement_type=movement_type,
        quantity=quantity,
        reference=reference.strip(),
        notes=notes.strip(),
        actor=actor,
    )
    movement.full_clean()

    outgoing_types = {
        StockMovement.MovementType.ISSUE,
        StockMovement.MovementType.ADJUSTMENT_OUT,
    }
    if movement_type in outgoing_types:
        if (
            movement_type == StockMovement.MovementType.ISSUE
            and lot.expiry_date
            and lot.expiry_date < timezone.localdate()
        ):
            raise ValidationError({"lot": "Expired lots cannot be issued. Use a documented write-off adjustment."})
        if quantity > lot.quantity_on_hand:
            raise ValidationError({
                "quantity": (
                    f"Insufficient stock in lot {lot.lot_code}: "
                    f"{lot.quantity_on_hand} {item.unit_of_measure} available."
                )
            })
        lot.quantity_on_hand -= quantity
    else:
        lot.quantity_on_hand += quantity

    lot.save(update_fields=("quantity_on_hand", "updated_at"))
    movement.save()
    return movement
