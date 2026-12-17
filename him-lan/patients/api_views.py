from rest_framework import viewsets
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.response import Response

from .api_permissions import HIMSModelPermissions
from .middleware import audit_context
from .models import Appointment, AuditEvent, Patient
from .serializers import AppointmentSerializer, PatientSerializer


class AuditedStaffModelViewSet(viewsets.ModelViewSet):
    permission_classes = (HIMSModelPermissions,)
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def record_access(self, model_label, object_pk=""):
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
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    def perform_create(self, serializer):
        with audit_context(self.request.user.pk, self.request.path):
            serializer.save()

    def perform_update(self, serializer):
        with audit_context(self.request.user.pk, self.request.path):
            serializer.save()

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed("DELETE")


class PatientViewSet(AuditedStaffModelViewSet):
    queryset = Patient.objects.filter(is_active=True).select_related("assigned_bed")
    serializer_class = PatientSerializer
    search_fields = ("health_id", "first_name", "last_name", "contact_number")
    ordering_fields = ("first_name", "last_name", "admission_date")
    ordering = ("last_name", "first_name")


class AppointmentViewSet(AuditedStaffModelViewSet):
    queryset = Appointment.objects.select_related("patient", "doctor")
    serializer_class = AppointmentSerializer
    search_fields = (
        "patient__health_id",
        "patient__first_name",
        "patient__last_name",
        "doctor__first_name",
        "doctor__last_name",
    )
    ordering_fields = ("appointment_date", "status")
    ordering = ("appointment_date",)
