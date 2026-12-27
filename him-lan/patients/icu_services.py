"""ICU documentation services; no device integration or clinical decision support."""
from django.core.exceptions import ValidationError
from django.db import transaction

from .facility_access import user_can_access_patient
from .models import Admission, AuditEvent, ICUFlowSheetEntry


@transaction.atomic
def record_icu_flowsheet_entry(*, admission, actor, cleaned_data, request_path=""):
    admission = Admission.objects.select_for_update().select_related(
        "patient", "ward"
    ).get(pk=admission.pk)
    if admission.status != Admission.Status.ADMITTED:
        raise ValidationError({"admission": "Flowsheet entries require an active admission."})
    if admission.ward.ward_type != "ICU":
        raise ValidationError({"admission": "The admission must be assigned to a ward configured as ICU."})
    if not user_can_access_patient(actor, admission.patient):
        raise ValidationError({"admission": "This patient is outside your assigned facility scope."})
    entry = ICUFlowSheetEntry(
        admission=admission,
        recorded_by=actor,
        **cleaned_data,
    )
    entry.full_clean()
    entry.save()
    AuditEvent.objects.create(
        actor=actor,
        action="create",
        model_label="patients.icuflowsheetentry",
        object_pk=str(entry.pk),
        request_path=request_path[:255],
        metadata={"source": "icu-flowsheet"},
    )
    return entry
