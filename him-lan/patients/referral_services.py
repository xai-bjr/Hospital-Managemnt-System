from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .facility_access import user_can_access_patient
from .models import AuditEvent, Referral, ReferralEvent


@transaction.atomic
def create_referral(*, cleaned_data, actor):
    """Create a draft referral and its first attributed history event."""
    patient = cleaned_data["patient"]
    if not user_can_access_patient(actor, patient):
        raise ValidationError({"patient": "This patient is outside your assigned facility or department scope."})
    referral = Referral(
        **cleaned_data,
        created_by=actor,
        updated_by=actor,
    )
    referral.full_clean()
    referral.save()
    ReferralEvent.objects.create(
        referral=referral,
        event_type=ReferralEvent.EventType.CREATED,
        actor=actor,
        notes="Referral draft created.",
    )
    AuditEvent.objects.create(
        actor=actor,
        action="create",
        model_label="patients.referral",
        object_pk=str(referral.pk),
        metadata={"status": referral.status},
    )
    return referral


@transaction.atomic
def transition_referral(*, referral, target_status, actor, notes=""):
    """Apply one permitted referral hand-off transition with immutable history."""
    locked = Referral.objects.select_for_update().select_related("patient").get(pk=referral.pk)
    if not user_can_access_patient(actor, locked.patient):
        raise ValidationError("This patient is outside your assigned facility or department scope.")
    allowed = {
        Referral.Status.DRAFT: {Referral.Status.SENT, Referral.Status.CANCELLED},
        Referral.Status.SENT: {Referral.Status.ACCEPTED, Referral.Status.CANCELLED},
        Referral.Status.ACCEPTED: {Referral.Status.COMPLETED, Referral.Status.CANCELLED},
        Referral.Status.COMPLETED: set(),
        Referral.Status.CANCELLED: set(),
    }
    if target_status not in allowed.get(locked.status, set()):
        raise ValidationError({
            "status": f"A referral cannot move from {locked.status} to {target_status}."
        })
    notes = (notes or "").strip()
    if target_status == Referral.Status.CANCELLED and not notes:
        raise ValidationError({
            "notes": "Explain why this referral is being cancelled."
        })

    now = timezone.now()
    locked.status = target_status
    locked.updated_by = actor
    if target_status == Referral.Status.SENT:
        locked.sent_at = now
    elif target_status == Referral.Status.ACCEPTED:
        locked.accepted_at = now
    elif target_status == Referral.Status.COMPLETED:
        locked.completed_at = now
    elif target_status == Referral.Status.CANCELLED:
        locked.cancelled_at = now

    locked._allow_status_transition = True
    locked.full_clean()
    locked.save(update_fields=(
        "status",
        "updated_by",
        "sent_at",
        "accepted_at",
        "completed_at",
        "cancelled_at",
        "updated_at",
    ))
    ReferralEvent.objects.create(
        referral=locked,
        event_type=target_status,
        actor=actor,
        notes=notes,
    )
    AuditEvent.objects.create(
        actor=actor,
        action="update",
        model_label="patients.referral",
        object_pk=str(locked.pk),
        metadata={"status": target_status},
    )
    return locked
