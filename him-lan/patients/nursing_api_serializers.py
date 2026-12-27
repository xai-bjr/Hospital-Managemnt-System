from rest_framework import serializers

from .models import Admission, NursingObservation


class NursingObservationSerializer(serializers.ModelSerializer):
    patient_display = serializers.StringRelatedField(
        source="admission.patient",
        read_only=True,
    )
    recorded_by_display = serializers.StringRelatedField(
        source="recorded_by",
        read_only=True,
    )
    admission = serializers.PrimaryKeyRelatedField(
        queryset=Admission.objects.filter(status=Admission.Status.ADMITTED)
    )

    class Meta:
        model = NursingObservation
        fields = (
            "id", "admission", "patient_display", "recorded_at",
            "temperature_c", "heart_rate_bpm", "respiratory_rate_bpm",
            "systolic_bp_mmhg", "diastolic_bp_mmhg",
            "oxygen_saturation_percent", "pain_score", "notes",
            "recorded_by", "recorded_by_display", "created_at",
        )
        read_only_fields = (
            "id", "patient_display", "recorded_at",
            "recorded_by", "recorded_by_display", "created_at",
        )

    def create(self, validated_data):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from rest_framework.exceptions import ValidationError
        from .nursing_services import record_nursing_observation

        admission = validated_data.pop("admission")
        try:
            return record_nursing_observation(
                admission=admission,
                actor=self.context["request"].user,
                cleaned_data=validated_data,
            )
        except DjangoValidationError as exc:
            detail = getattr(exc, "message_dict", {"detail": exc.messages})
            raise ValidationError(detail) from exc
