from django.utils import timezone
from rest_framework import serializers

from .models import (
    Appointment, ClinicalEncounter, ClinicalEncounterAddendum,
    ClinicQueueEntry, Doctor, Patient,
)


class ClinicQueueEntrySerializer(serializers.ModelSerializer):
    patient_display = serializers.StringRelatedField(source='patient', read_only=True)
    doctor_display = serializers.StringRelatedField(source='doctor', read_only=True)
    encounter_id = serializers.SerializerMethodField()

    class Meta:
        model = ClinicQueueEntry
        fields = (
            'id', 'patient', 'patient_display', 'doctor', 'doctor_display',
            'appointment', 'queue_date', 'queue_number', 'reason', 'status',
            'arrived_at', 'called_at', 'consultation_started_at', 'completed_at',
            'checked_in_by', 'encounter_id',
        )
        read_only_fields = fields

    def get_encounter_id(self, obj):
        try:
            return obj.clinical_encounter.pk
        except ClinicalEncounter.DoesNotExist:
            return None


class ClinicQueueCheckInSerializer(serializers.Serializer):
    patient = serializers.PrimaryKeyRelatedField(queryset=Patient.objects.filter(is_active=True))
    doctor = serializers.PrimaryKeyRelatedField(queryset=Doctor.objects.filter(is_available=True))
    appointment = serializers.PrimaryKeyRelatedField(
        queryset=Appointment.objects.filter(status=Appointment.Status.SCHEDULED, clinic_queue_entry__isnull=True),
        required=False, allow_null=True,
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)

    def create(self, validated_data):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError
        from .clinic_services import check_in_patient

        try:
            return check_in_patient(actor=self.context['request'].user, **validated_data)
        except DjangoValidationError as exc:
            detail = getattr(exc, 'message_dict', {'detail': exc.messages})
            raise ValidationError(detail) from exc


class ClinicalEncounterSerializer(serializers.ModelSerializer):
    patient_display = serializers.StringRelatedField(source='patient', read_only=True)
    doctor_display = serializers.StringRelatedField(source='doctor', read_only=True)

    class Meta:
        model = ClinicalEncounter
        fields = (
            'id', 'patient', 'patient_display', 'doctor', 'doctor_display',
            'queue_entry', 'appointment', 'status', 'chief_complaint',
            'history_of_present_illness', 'medical_history_review', 'examination',
            'assessment', 'plan', 'follow_up_instructions', 'follow_up_date',
            'authored_by', 'signed_by', 'signed_at', 'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'patient', 'doctor', 'patient_display', 'doctor_display',
            'queue_entry', 'appointment', 'status', 'authored_by', 'signed_by',
            'signed_at', 'created_at', 'updated_at',
        )

    def validate_follow_up_date(self, value):
        if value and value < timezone.localdate():
            raise serializers.ValidationError('Follow-up date cannot be in the past.')
        return value

class ClinicalEncounterAddendumSerializer(serializers.ModelSerializer):
    author_display = serializers.StringRelatedField(source="authored_by", read_only=True)

    class Meta:
        model = ClinicalEncounterAddendum
        fields = (
            "id", "encounter", "reason", "content", "authored_by",
            "author_display", "created_at",
        )
        read_only_fields = fields


class ClinicalEncounterAddendumInputSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)
    content = serializers.CharField()

    def validate_reason(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Explain why this addendum is being added.")
        return value

    def validate_content(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Addendum content cannot be empty.")
        return value
