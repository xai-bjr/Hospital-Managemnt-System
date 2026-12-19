from django.core.exceptions import ValidationError as DjangoValidationError
from .facility_access import FacilityScopedQuerysetMixin
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .api_permissions import HIMSModelPermissions
from .models import AuditEvent, Referral
from .referral_api_serializers import (
    ReferralCreateSerializer,
    ReferralSerializer,
    ReferralTransitionSerializer,
)
from .referral_services import transition_referral


class ReferralViewSet(FacilityScopedQuerysetMixin, viewsets.ModelViewSet):
    permission_classes = (HIMSModelPermissions,)
    queryset = Referral.objects.select_related(
        "patient", "encounter", "referring_doctor", "referred_to_doctor",
        "created_by", "updated_by",
    ).prefetch_related("events__actor")
    serializer_class = ReferralSerializer
    http_method_names = ["get", "post", "head", "options"]
    search_fields = (
        "patient__health_id",
        "patient__first_name",
        "patient__last_name",
        "destination_specialty",
        "destination_facility",
        "referral_reason",
    )
    ordering_fields = ("created_at", "updated_at", "status")
    ordering = ("-created_at", "-pk")

    def get_queryset(self):
        if not self.request.user.has_perm("patients.view_patient"):
            raise PermissionDenied("Patient-record access permission is required.")
        queryset = super().get_queryset()
        raw_status = self.request.query_params.get("status")
        if raw_status:
            if raw_status not in Referral.Status.values:
                raise ValidationError({"status": "Unknown referral status."})
            queryset = queryset.filter(status=raw_status)
        raw_patient = self.request.query_params.get("patient")
        if raw_patient:
            if not raw_patient.isdigit():
                raise ValidationError({"patient": "Patient must be a numeric identifier."})
            queryset = queryset.filter(patient_id=int(raw_patient))
        return queryset

    def _record_access(self, object_pk):
        AuditEvent.objects.create(
            actor=self.request.user,
            action="view",
            model_label="patients.referral",
            object_pk=str(object_pk),
            request_path=self.request.path[:255],
            metadata={"source": "api"},
        )

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        self._record_access("list")
        return response

    def retrieve(self, request, *args, **kwargs):
        referral = self.get_object()
        self._record_access(referral.pk)
        return Response(self.get_serializer(referral).data)

    def create(self, request, *args, **kwargs):
        serializer = ReferralCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        referral = serializer.save()
        return Response(
            ReferralSerializer(referral, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=("post",))
    def transition(self, request, pk=None):
        referral = self.get_object()
        serializer = ReferralTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            referral = transition_referral(
                referral=referral,
                target_status=serializer.validated_data["status"],
                actor=request.user,
                notes=serializer.validated_data.get("notes", ""),
            )
        except DjangoValidationError as exc:
            detail = getattr(exc, "message_dict", {"detail": exc.messages})
            raise ValidationError(detail) from exc
        return Response(
            ReferralSerializer(referral, context=self.get_serializer_context()).data
        )
