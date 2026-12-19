from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Appointment, Doctor


@transaction.atomic
def save_appointment(*, appointment):
    """Validate and save an appointment while serializing writes per doctor."""
    doctor = Doctor.objects.select_for_update().get(pk=appointment.doctor_id)
    appointment.doctor = doctor
    if not appointment.patient.is_active:
        raise ValidationError({"patient": "Inactive patient records cannot be scheduled."})
    if appointment.status == Appointment.Status.SCHEDULED and not doctor.is_available:
        raise ValidationError({"doctor": "This doctor is not marked available for scheduling."})
    appointment.full_clean()
    appointment.save()
    return appointment
