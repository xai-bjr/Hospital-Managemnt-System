from datetime import timedelta

from .models import Appointment


MAX_APPOINTMENT_DURATION_MINUTES = 240


def find_appointment_conflict(
    *, doctor_id, starts_at, duration_minutes, exclude_pk=None
):
    """Return a scheduled appointment that overlaps the requested time range.

    Appointments are half-open intervals: a slot ending exactly when another
    begins is allowed. The bounded query is safe because durations are capped
    at 240 minutes by both model validation and a database constraint.
    """
    if not doctor_id or not starts_at or not duration_minutes:
        return None

    ends_at = starts_at + timedelta(minutes=duration_minutes)
    earliest_candidate = starts_at - timedelta(
        minutes=MAX_APPOINTMENT_DURATION_MINUTES
    )
    candidates = Appointment.objects.filter(
        doctor_id=doctor_id,
        status=Appointment.Status.SCHEDULED,
        appointment_date__gte=earliest_candidate,
        appointment_date__lt=ends_at,
    ).order_by("appointment_date", "pk")
    if exclude_pk:
        candidates = candidates.exclude(pk=exclude_pk)

    for candidate in candidates:
        candidate_ends_at = candidate.appointment_date + timedelta(
            minutes=candidate.duration_minutes
        )
        if candidate.appointment_date < ends_at and candidate_ends_at > starts_at:
            return candidate
    return None
