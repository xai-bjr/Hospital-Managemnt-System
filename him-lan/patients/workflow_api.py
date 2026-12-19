from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .api_permissions import HIMSModelPermissions
from .clinic_services import (
    check_in_patient,
    save_encounter_draft,
    sign_clinical_encounter,
    transition_queue_entry,
)
from .models import ClinicalEncounter, ClinicQueueEntry, Doctor, Patient, Appointment


def _validation_detail(exc):
    if hasattr(exc, "message_dict"):
        return exc.message_dict
    return {"detail": exc.messages}


def _raise_validation(exc):
    raise ValidationError(_validation_detail(exc)) from exc


class ClinicQueueEntrySerializer(serializers.ModelSerializer):
    patient_display = serializers.StringRelatedField(source="patient", read_only=True)
    doctor_display = serializers.StringRelatedField(source="doctor", read_only=True)

    class Meta:
        model = ClinicQueueEntry
        fields = (
            "id", "patient", "patient_display", "doctor", "doctor_display",
            "appointment", "queue_date", "queue_number", "reason", "status",
            "arrived_at", "called_at", "consultation_started_at", "completed_at",
            "checked_in_by", "created_at",
        )
        read_only_fields = fields


class ClinicCheckInSerializer(serializers.Serializer):
    patient = serializers.PrimaryKeyRelatedField(
        queryset=Patient.objects.filter(is_active=True)
    )
    doctor = serializers.PrimaryKeyRelatedField(
        queryset=Doctor.objects.filter(is_available=True)
    )
    appointment = serializers.PrimaryKeyRelatedField(
        queryset=Appointment.objects.filter(status=Appointment.Status.SCHEDULED),
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=255)


class ClinicalEncounterSerializer(serializers.ModelSerializer):
    patient_display = serializers.StringRelatedField(source="patient", read_only=True)
    doctor_display = serializers.StringRelatedField(source="doctor", read_only=True)

    class Meta:
        model = ClinicalEncounter
        fields = (
            "id", "patient", "patient_display", "doctor", "doctor_display",
            "queue_entry", "appointment", "status", "chief_complaint",
            "history_of_present_illness", "medical_history_review", "examination",
            "assessment", "plan", "follow_up_instructions", "follow_up_date",
            "authored_by", "signed_by", "signed_at", "created_at", "updated_at",
        )
        read_only_fields = fields


class ClinicalEncounterDraftSerializer(serializers.Serializer):
    chief_complaint = serializers.CharField(required=False, allow_blank=True)
    history_of_present_illness = serializers.CharField(required=False, allow_blank=True)
    medical_history_review = serializers.CharField(required=False, allow_blank=True)
    examination = serializers.CharField(required=False, allow_blank=True)
    assessment = serializers.CharField(required=False, allow_blank=True)
    plan = serializers.CharField(required=False, allow_blank=True)
    follow_up_instructions = serializers.CharField(required=False, allow_blank=True)
    follow_up_date = serializers.DateField(required=False, allow_null=True)

    def validate_follow_up_date(self, value):
        from django.utils import timezone

        if value and value < timezone.localdate():
            raise serializers.ValidationError("Follow-up date cannot be in the past.")
        return value


class AuditedWorkflowViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = (HIMSModelPermissions,)
    http_method_names = ["get", "post", "head", "options"]

    def record_access(self, model_label, object_pk=""):
        from .models import AuditEvent

        AuditEvent.objects.create(
            actor=self.request.user,
            action="view",
            model_label=model_label,
            object_pk=str(object_pk),
            request_path=self.request.path[:255],
            metadata={"source": "api"},
        )

    def list(self, request, *args, **kwargs):
        self.record_access(self.queryset.model._meta.label_lower, "list")
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        self.record_access(self.queryset.model._meta.label_lower, instance.pk)
        return Response(self.get_serializer(instance).data)


class ClinicQueueViewSet(AuditedWorkflowViewSet):
    queryset = ClinicQueueEntry.objects.select_related(
        "patient", "doctor", "appointment", "checked_in_by"
    )
    serializer_class = ClinicQueueEntrySerializer

    def get_queryset(self):
        queryset = super().get_queryset()
        raw_date = self.request.query_params.get("date")
        selected_date = parse_date(raw_date) if raw_date else timezone.localdate()
        if selected_date is None:
            raise ValidationError({"date": "Use YYYY-MM-DD for the queue date."})
        queryset = queryset.filter(queue_date=selected_date)
        doctor_id = self.request.query_params.get("doctor")
        if doctor_id:
            if not doctor_id.isdigit():
                raise ValidationError({"doctor": "Doctor must be a numeric identifier."})
            queryset = queryset.filter(doctor_id=int(doctor_id))
        return queryset

    def create(self, request, *args, **kwargs):
        input_serializer = ClinicCheckInSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        try:
            entry = check_in_patient(
                patient=input_serializer.validated_data["patient"],
                doctor=input_serializer.validated_data["doctor"],
                appointment=input_serializer.validated_data.get("appointment"),
                reason=input_serializer.validated_data.get("reason", ""),
                actor=request.user,
            )
        except DjangoValidationError as exc:
            _raise_validation(exc)
        self.record_access("patients.clinicqueueentry", entry.pk)
        return Response(
            ClinicQueueEntrySerializer(entry).data,
            status=status.HTTP_201_CREATED,
        )

    def _transition(self, request, target_status):
        entry = self.get_object()
        try:
            entry = transition_queue_entry(
                queue_entry=entry, target_status=target_status, actor=request.user
            )
        except DjangoValidationError as exc:
            _raise_validation(exc)
        return Response(ClinicQueueEntrySerializer(entry).data)

    @action(detail=True, methods=("post",))
    def call(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.CALLED)

    @action(detail=True, methods=("post",))
    def start(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.IN_CONSULTATION)

    @action(detail=True, methods=("post",))
    def cancel(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.CANCELLED)

    @action(detail=True, methods=("post",))
    def no_show(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.NO_SHOW)


class ClinicalEncounterViewSet(AuditedWorkflowViewSet):
    queryset = ClinicalEncounter.objects.select_related(
        "patient", "doctor", "queue_entry", "appointment", "authored_by", "signed_by"
    )
    serializer_class = ClinicalEncounterSerializer

    def get_queryset(self):
        if not self.request.user.has_perm("patients.view_patient"):
            raise PermissionDenied("Patient-record access permission is required.")
        return super().get_queryset()

    @action(detail=True, methods=("post",))
    def save_draft(self, request, pk=None):
        encounter = self.get_object()
        input_serializer = ClinicalEncounterDraftSerializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        try:
            encounter = save_encounter_draft(
                encounter=encounter,
                actor=request.user,
                cleaned_data=input_serializer.validated_data,
            )
        except DjangoValidationError as exc:
            _raise_validation(exc)
        return Response(ClinicalEncounterSerializer(encounter).data)

    @action(detail=True, methods=("post",))
    def sign(self, request, pk=None):
        encounter = self.get_object()
        try:
            encounter = sign_clinical_encounter(
                encounter=encounter, actor=request.user
            )
        except DjangoValidationError as exc:
            _raise_validation(exc)
        return Response(ClinicalEncounterSerializer(encounter).data)
