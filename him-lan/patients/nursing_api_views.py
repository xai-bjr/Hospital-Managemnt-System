from .facility_access import FacilityScopedQuerysetMixin
from rest_framework import status, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from .api_permissions import HIMSModelPermissions
from .models import AuditEvent, NursingObservation
from .nursing_api_serializers import NursingObservationSerializer


class NursingObservationViewSet(FacilityScopedQuerysetMixin, viewsets.ModelViewSet):
    permission_classes = (HIMSModelPermissions,)
    queryset = NursingObservation.objects.select_related(
        "admission", "admission__patient", "recorded_by"
    ).all()
    serializer_class = NursingObservationSerializer
    http_method_names = ["get", "post", "head", "options"]
    search_fields = (
        "admission__patient__health_id",
        "admission__patient__first_name",
        "admission__patient__last_name",
        "notes",
    )
    ordering_fields = ("recorded_at", "created_at")
    ordering = ("-recorded_at", "-pk")

    def get_queryset(self):
        user = self.request.user
        if not user.has_perm("patients.view_patient"):
            raise PermissionDenied("Patient-record access permission is required.")
        if not user.has_perm("patients.view_admission"):
            raise PermissionDenied("Admission-record access permission is required.")
        queryset = super().get_queryset()
        raw_admission = self.request.query_params.get("admission")
        if raw_admission:
            if not raw_admission.isdigit():
                raise ValidationError({"admission": "Admission must be a numeric identifier."})
            queryset = queryset.filter(admission_id=int(raw_admission))
        return queryset

    def _record_access(self, object_pk):
        AuditEvent.objects.create(
            actor=self.request.user,
            action="view",
            model_label="patients.nursingobservation",
            object_pk=str(object_pk),
            request_path=self.request.path[:255],
            metadata={"source": "api"},
        )

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        self._record_access("list")
        return response

    def retrieve(self, request, *args, **kwargs):
        observation = self.get_object()
        self._record_access(observation.pk)
        return Response(self.get_serializer(observation).data)

    def create(self, request, *args, **kwargs):
        if not request.user.has_perm("patients.view_admission"):
            raise PermissionDenied("Admission-record access permission is required.")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        observation = serializer.save()
        return Response(
            self.get_serializer(observation).data,
            status=status.HTTP_201_CREATED,
        )
