from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .facility_access import user_can_access_patient
from .models import (
    AuditEvent, Appointment, ClinicalEncounter, ClinicalEncounterAddendum, ClinicQueueEntry, Doctor, Patient,
)


def _audit(actor, action, label, object_pk, metadata=None):
    AuditEvent.objects.create(
        actor=actor, action=action, model_label=label, object_pk=str(object_pk),
        metadata=metadata or {},
    )


@transaction.atomic
def check_in_patient(*, patient, doctor, actor, reason='', appointment=None, arrived_at=None):
    """Create the next per-doctor daily ticket, serializing token allocation."""
    doctor = Doctor.objects.select_for_update().get(pk=doctor.pk)
    patient = Patient.objects.select_for_update().get(pk=patient.pk)
    if not patient.is_active:
        raise ValidationError({'patient': 'Inactive patient records cannot be checked in.'})
    if not user_can_access_patient(actor, patient):
        raise ValidationError({'patient': 'This patient is outside your assigned facility or department scope.'})
    if not doctor.is_available:
        raise ValidationError({'doctor': 'This doctor is not currently available.'})

    arrived_at = arrived_at or timezone.now()
    local_arrival = timezone.localtime(arrived_at)
    queue_date = local_arrival.date()

    if appointment is not None:
        appointment = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if appointment.patient_id != patient.pk or appointment.doctor_id != doctor.pk:
            raise ValidationError({'appointment': 'The appointment must match the selected patient and doctor.'})
        if appointment.status != Appointment.Status.SCHEDULED:
            raise ValidationError({'appointment': 'Only scheduled appointments can be checked in.'})
        if timezone.localtime(appointment.appointment_date).date() != queue_date:
            raise ValidationError({'appointment': 'Only appointments scheduled for today can be checked in.'})
        if ClinicQueueEntry.objects.filter(appointment=appointment).exists():
            raise ValidationError({'appointment': 'This appointment has already been checked in.'})

    last_number = ClinicQueueEntry.objects.filter(
        doctor=doctor, queue_date=queue_date
    ).order_by('-queue_number').values_list('queue_number', flat=True).first() or 0
    entry = ClinicQueueEntry(
        patient=patient, doctor=doctor, appointment=appointment,
        queue_date=queue_date, queue_number=last_number + 1,
        reason=reason.strip(), checked_in_by=actor, arrived_at=arrived_at,
    )
    entry.full_clean()
    entry.save()
    _audit(actor, 'create', 'patients.clinicqueueentry', entry.pk, {'queue_number': entry.queue_number})
    return entry


@transaction.atomic
def transition_queue_entry(*, queue_entry, target_status, actor):
    """Apply only valid outpatient queue transitions and retain their timestamps."""
    entry = ClinicQueueEntry.objects.select_for_update().select_related(
        'patient', 'doctor'
    ).get(pk=queue_entry.pk)
    transitions = {
        ClinicQueueEntry.Status.WAITING: {
            ClinicQueueEntry.Status.CALLED, ClinicQueueEntry.Status.CANCELLED,
            ClinicQueueEntry.Status.NO_SHOW,
        },
        ClinicQueueEntry.Status.CALLED: {
            ClinicQueueEntry.Status.IN_CONSULTATION, ClinicQueueEntry.Status.CANCELLED,
            ClinicQueueEntry.Status.NO_SHOW,
        },
        ClinicQueueEntry.Status.IN_CONSULTATION: {ClinicQueueEntry.Status.COMPLETED},
        ClinicQueueEntry.Status.COMPLETED: set(),
        ClinicQueueEntry.Status.CANCELLED: set(),
        ClinicQueueEntry.Status.NO_SHOW: set(),
    }
    if target_status not in transitions.get(entry.status, set()):
        raise ValidationError(
            f'Cannot move a queue ticket from {entry.status} to {target_status}.'
        )

    now = timezone.now()
    if target_status == ClinicQueueEntry.Status.CALLED:
        entry.called_at = now
        update_fields = ('status', 'called_at')
    elif target_status == ClinicQueueEntry.Status.IN_CONSULTATION:
        entry.consultation_started_at = now
        update_fields = ('status', 'consultation_started_at')
        encounter = ClinicalEncounter.objects.filter(queue_entry=entry).first()
        if encounter is None:
            existing = None
            if entry.appointment_id:
                existing = ClinicalEncounter.objects.filter(appointment_id=entry.appointment_id).first()
            if existing and existing.queue_entry_id != entry.pk:
                raise ValidationError('This appointment already has a different clinical encounter.')
            ClinicalEncounter.objects.create(
                patient=entry.patient, doctor=entry.doctor, queue_entry=entry,
                appointment=entry.appointment, authored_by=actor,
            )
    elif target_status in {ClinicQueueEntry.Status.CANCELLED, ClinicQueueEntry.Status.NO_SHOW}:
        if entry.appointment_id:
            appointment = Appointment.objects.select_for_update().get(pk=entry.appointment_id)
            if appointment.status == Appointment.Status.SCHEDULED:
                appointment.status = (
                    Appointment.Status.CANCELLED
                    if target_status == ClinicQueueEntry.Status.CANCELLED
                    else Appointment.Status.NO_SHOW
                )
                appointment.save(update_fields=('status',))
                _audit(actor, 'update', 'patients.appointment', appointment.pk, {'status': appointment.status})
        update_fields = ('status',)
    elif target_status == ClinicQueueEntry.Status.COMPLETED:
        encounter = ClinicalEncounter.objects.filter(queue_entry=entry).first()
        if encounter is None or encounter.status != ClinicalEncounter.Status.SIGNED:
            raise ValidationError('The clinician must sign the encounter before completing this queue ticket.')
        entry.completed_at = now
        update_fields = ('status', 'completed_at')
    else:
        update_fields = ('status',)

    entry.status = target_status
    entry.save(update_fields=update_fields)
    _audit(actor, 'update', 'patients.clinicqueueentry', entry.pk, {'status': target_status})
    return entry


@transaction.atomic
def save_encounter_draft(*, encounter, actor, cleaned_data):
    """Save a draft note; signed notes are immutable through this workflow."""
    note = ClinicalEncounter.objects.select_for_update().get(pk=encounter.pk)
    if note.status != ClinicalEncounter.Status.DRAFT:
        raise ValidationError('Signed encounters are read-only. Create an addendum workflow to amend them.')
    allowed = (
        'chief_complaint', 'history_of_present_illness', 'medical_history_review',
        'examination', 'assessment', 'plan', 'follow_up_instructions', 'follow_up_date',
    )
    for field in allowed:
        if field in cleaned_data:
            setattr(note, field, cleaned_data[field])
    note.full_clean()
    note.save(update_fields=(*allowed, 'updated_at'))
    _audit(actor, 'update', 'patients.clinicalencounter', note.pk, {'status': note.status})
    return note


@transaction.atomic
def sign_clinical_encounter(*, encounter, actor):
    """Sign a reviewed note and complete its associated queue ticket."""
    note = ClinicalEncounter.objects.select_for_update().get(pk=encounter.pk)
    if note.status != ClinicalEncounter.Status.DRAFT:
        raise ValidationError('This encounter has already been signed.')
    if not note.assessment.strip() or not note.plan.strip():
        raise ValidationError({'assessment': 'Assessment and plan are required before signing.'})
    note.status = ClinicalEncounter.Status.SIGNED
    note.signed_at = timezone.now()
    note.signed_by = actor
    note.full_clean()
    note.save(update_fields=('status', 'signed_at', 'signed_by', 'updated_at'))
    _audit(actor, 'update', 'patients.clinicalencounter', note.pk, {'status': note.status, 'event': 'signed'})
    if note.appointment_id:
        appointment = Appointment.objects.select_for_update().get(pk=note.appointment_id)
        if appointment.status == Appointment.Status.SCHEDULED:
            appointment.status = Appointment.Status.COMPLETED
            appointment.save(update_fields=('status',))
            _audit(actor, 'update', 'patients.appointment', appointment.pk, {'status': appointment.status})
    if note.queue_entry_id:
        transition_queue_entry(
            queue_entry=note.queue_entry,
            target_status=ClinicQueueEntry.Status.COMPLETED, actor=actor,
        )
    return note

@transaction.atomic
def create_encounter_addendum(*, encounter, reason, content, actor):
    """Append a separate, attributed amendment without changing a signed note."""
    note = ClinicalEncounter.objects.select_for_update().get(pk=encounter.pk)
    if note.status != ClinicalEncounter.Status.SIGNED:
        raise ValidationError(
            {"encounter": "An addendum can only be attached to a signed encounter."}
        )
    addendum = ClinicalEncounterAddendum(
        encounter=note,
        reason=reason,
        content=content,
        authored_by=actor,
    )
    addendum.save()
    _audit(
        actor,
        "create",
        "patients.clinicalencounteraddendum",
        addendum.pk,
        {"encounter_id": note.pk},
    )
    return addendum
