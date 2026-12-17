from django.utils import timezone
from rest_framework import serializers

from .models import Appointment, Patient


class PatientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = (
            "health_id", "first_name", "last_name", "date_of_birth", "gender",
            "blood_group", "contact_number", "emergency_contact", "address",
            "insurance_provider", "insurance_policy_number", "allergies",
            "assigned_bed", "admission_date", "is_active",
        )
        read_only_fields = ("health_id", "admission_date", "is_active")

    def validate_date_of_birth(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return value

    def validate_assigned_bed(self, value):
        if value and value.is_occupied:
            current_bed_id = (
                self.instance.assigned_bed_id if self.instance is not None else None
            )
            if value.pk != current_bed_id:
                raise serializers.ValidationError("This bed is already marked occupied.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        first_name = attrs.get("first_name", getattr(self.instance, "first_name", ""))
        last_name = attrs.get("last_name", getattr(self.instance, "last_name", ""))
        dob = attrs.get("date_of_birth", getattr(self.instance, "date_of_birth", None))
        contact = attrs.get("contact_number", getattr(self.instance, "contact_number", ""))
        if first_name and last_name and dob and contact:
            candidates = Patient.objects.filter(
                first_name__iexact=first_name.strip(),
                last_name__iexact=last_name.strip(),
                date_of_birth=dob,
                contact_number=contact.strip(),
            )
            if self.instance:
                candidates = candidates.exclude(pk=self.instance.pk)
            if candidates.exists():
                raise serializers.ValidationError({
                    "contact_number": "A matching patient record already exists; review it before creating a duplicate."
                })
        return attrs


class AppointmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Appointment
        fields = ("id", "patient", "doctor", "appointment_date", "status", "reason")
        read_only_fields = ("id",)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        patient = attrs.get("patient", getattr(self.instance, "patient", None))
        doctor = attrs.get("doctor", getattr(self.instance, "doctor", None))
        appointment_date = attrs.get(
            "appointment_date", getattr(self.instance, "appointment_date", None)
        )
        status = attrs.get(
            "status",
            getattr(self.instance, "status", Appointment.Status.SCHEDULED),
        )
        if patient and not patient.is_active:
            raise serializers.ValidationError({
                "patient": "Inactive patient records cannot be scheduled."
            })
        if doctor and status == Appointment.Status.SCHEDULED and not doctor.is_available:
            raise serializers.ValidationError({
                "doctor": "This doctor is not marked available."
            })
        if doctor and appointment_date and status == Appointment.Status.SCHEDULED:
            conflicts = Appointment.objects.filter(
                doctor=doctor,
                appointment_date=appointment_date,
                status=Appointment.Status.SCHEDULED,
            )
            if self.instance:
                conflicts = conflicts.exclude(pk=self.instance.pk)
            if conflicts.exists():
                raise serializers.ValidationError({
                    "appointment_date": "This doctor already has a scheduled appointment at that time."
                })
        return attrs
