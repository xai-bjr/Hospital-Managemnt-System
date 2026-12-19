from django.core.exceptions import ValidationError
from django.db import transaction

from .facility_access import user_can_access_patient
from .models import Admission, AuditEvent, NursingObservation


@transaction.atomic
def record_nursing_observation(*, admission, actor, cleaned_data):
    """Create one immutable observation for an active admission."""
    locked_admission = Admission.objects.select_for_update().select_related("patient").get(pk=admission.pk)
    if not user_can_access_patient(actor, locked_admission.patient):
        raise ValidationError({"admission": "This patient is outside your assigned facility or department scope."})
    if locked_admission.status != Admission.Status.ADMITTED:
        raise ValidationError(
            {"admission": "Nursing observations can only be recorded for an active admission."}
        )

    observation = NursingObservation(
        admission=locked_admission,
        recorded_by=actor,
        **cleaned_data,
    )
    observation.save()
    AuditEvent.objects.create(
        actor=actor,
        action="create",
        model_label="patients.nursingobservation",
        object_pk=str(observation.pk),
        metadata={"admission_id": locked_admission.pk},
    )
    return observation
