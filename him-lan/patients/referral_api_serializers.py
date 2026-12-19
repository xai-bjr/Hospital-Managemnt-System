from rest_framework import serializers

from .models import (
    ClinicalEncounter,
    Doctor,
    Patient,
    Referral,
    ReferralEvent,
)


class ReferralEventSerializer(serializers.ModelSerializer):
    actor_display = serializers.StringRelatedField(source="actor", read_only=True)

    class Meta:
        model = ReferralEvent
        fields = ("id", "event_type", "notes", "actor", "actor_display", "created_at")
        read_only_fields = fields


class ReferralSerializer(serializers.ModelSerializer):
    patient_display = serializers.StringRelatedField(source="patient", read_only=True)
    referring_doctor_display = serializers.StringRelatedField(
        source="referring_doctor",
        read_only=True,
    )
    referred_to_doctor_display = serializers.StringRelatedField(
        source="referred_to_doctor",
        read_only=True,
    )
    events = ReferralEventSerializer(many=True, read_only=True)

    class Meta:
        model = Referral
        fields = (
            "id", "patient", "patient_display", "encounter",
            "referring_doctor", "referring_doctor_display",
            "referred_to_doctor", "referred_to_doctor_display",
            "destination_specialty", "destination_facility",
            "referral_reason", "clinical_summary", "external_reference",
            "status", "created_by", "updated_by", "created_at", "updated_at",
            "sent_at", "accepted_at", "completed_at", "cancelled_at", "events",
        )
        read_only_fields = (
            "id", "status", "created_by", "updated_by", "created_at", "updated_at",
            "sent_at", "accepted_at", "completed_at", "cancelled_at", "events",
        )


class ReferralCreateSerializer(serializers.Serializer):
    patient = serializers.PrimaryKeyRelatedField(
        queryset=Patient.objects.filter(is_active=True)
    )
    encounter = serializers.PrimaryKeyRelatedField(
        queryset=ClinicalEncounter.objects.filter(
            status=ClinicalEncounter.Status.SIGNED
        ),
        required=False,
        allow_null=True,
    )
    referring_doctor = serializers.PrimaryKeyRelatedField(
        queryset=Doctor.objects.filter(is_available=True)
    )
    referred_to_doctor = serializers.PrimaryKeyRelatedField(
        queryset=Doctor.objects.filter(is_available=True),
        required=False,
        allow_null=True,
    )
    destination_specialty = serializers.CharField(max_length=120)
    destination_facility = serializers.CharField(
        max_length=160,
        required=False,
        allow_blank=True,
    )
    referral_reason = serializers.CharField()
    clinical_summary = serializers.CharField(required=False, allow_blank=True)
    external_reference = serializers.CharField(
        max_length=80,
        required=False,
        allow_blank=True,
    )

    def validate(self, attrs):
        patient = attrs["patient"]
        encounter = attrs.get("encounter")
        if encounter and encounter.patient_id != patient.pk:
            raise serializers.ValidationError({
                "encounter": "The selected encounter belongs to a different patient."
            })
        return attrs

    def create(self, validated_data):
        from django.core.exceptions import ValidationError as DjangoValidationError

        from .referral_services import create_referral

        try:
            return create_referral(
                cleaned_data=validated_data,
                actor=self.context["request"].user,
            )
        except DjangoValidationError as exc:
            detail = getattr(exc, "message_dict", {"detail": exc.messages})
            raise serializers.ValidationError(detail) from exc


class ReferralTransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=(
            Referral.Status.SENT,
            Referral.Status.ACCEPTED,
            Referral.Status.COMPLETED,
            Referral.Status.CANCELLED,
        )
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)
