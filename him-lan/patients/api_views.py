from django.core.exceptions import ValidationError as DjangoValidationError
from .facility_access import FacilityScopedQuerysetMixin
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.response import Response

from .api_permissions import HIMSModelPermissions
from .middleware import audit_context
from .models import (
    Admission, Appointment, AuditEvent, Bed, Department, Doctor, Invoice,
    Patient, VitalSign, Ward,
)
from .serializers import (
    AdmissionCreateSerializer, AdmissionDischargeSerializer, AdmissionSerializer,
    AdmissionTransferSerializer, AppointmentSerializer, BedSerializer,
    DepartmentSerializer, DoctorSerializer, InvoiceSerializer, PatientSerializer,
    VitalSignSerializer, WardSerializer,
)
from .services import discharge_admission, transfer_admission


class AuditedStaffModelViewSet(FacilityScopedQuerysetMixin, viewsets.ModelViewSet):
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
            super().perform_create(serializer)

    def perform_update(self, serializer):
        with audit_context(self.request.user.pk, self.request.path):
            super().perform_update(serializer)

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed("DELETE")


class AuditedReadOnlyModelViewSet(FacilityScopedQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    permission_classes = (HIMSModelPermissions,)
    http_method_names = ["get", "head", "options"]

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
        return Response(self.get_serializer(instance).data)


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
        "patient__health_id", "patient__first_name", "patient__last_name",
        "doctor__first_name", "doctor__last_name",
    )
    ordering_fields = ("appointment_date", "status")
    ordering = ("appointment_date",)


class VitalSignViewSet(AuditedStaffModelViewSet):
    queryset = VitalSign.objects.filter(patient__is_active=True).select_related("patient")
    serializer_class = VitalSignSerializer
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    ordering_fields = ("recorded_at", "heart_rate", "temperature")
    ordering = ("-recorded_at",)


class DepartmentViewSet(AuditedReadOnlyModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    search_fields = ("name", "head_doctor")
    ordering_fields = ("name",)
    ordering = ("name",)


class DoctorViewSet(AuditedReadOnlyModelViewSet):
    queryset = Doctor.objects.select_related("department").all()
    serializer_class = DoctorSerializer
    search_fields = ("first_name", "last_name", "specialization")
    ordering_fields = ("first_name", "last_name", "is_available")
    ordering = ("last_name", "first_name")


class WardViewSet(AuditedReadOnlyModelViewSet):
    queryset = Ward.objects.all()
    serializer_class = WardSerializer
    search_fields = ("name", "ward_type")
    ordering_fields = ("name", "capacity")
    ordering = ("name",)


class BedViewSet(AuditedReadOnlyModelViewSet):
    queryset = Bed.objects.select_related("ward").all()
    serializer_class = BedSerializer
    search_fields = ("bed_number", "ward__name")
    ordering_fields = ("bed_number", "is_occupied")
    ordering = ("ward__name", "bed_number")


class InvoiceViewSet(AuditedReadOnlyModelViewSet):
    queryset = Invoice.objects.select_related("patient").prefetch_related("items").all()
    serializer_class = InvoiceSerializer
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    ordering_fields = ("date_issued", "is_paid")
    ordering = ("-date_issued",)


class AdmissionViewSet(AuditedStaffModelViewSet):
    queryset = Admission.objects.select_related(
        "patient", "ward", "bed", "attending_doctor", "admitted_by", "discharged_by"
    ).prefetch_related("transfers")
    serializer_class = AdmissionSerializer
    http_method_names = ["get", "post", "head", "options"]
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name", "bed__bed_number", "ward__name")

    def create(self, request, *args, **kwargs):
        input_serializer = self.get_serializer(data=request.data)
        input_serializer.is_valid(raise_exception=True)
        with audit_context(request.user.pk, request.path):
            admission = input_serializer.save()
        output_serializer = AdmissionSerializer(
            admission, context=self.get_serializer_context()
        )
        return Response(output_serializer.data, status=201)
    ordering_fields = ("admitted_at", "discharged_at", "status")
    ordering = ("-admitted_at",)

    def get_serializer_class(self):
        if self.action == "create":
            return AdmissionCreateSerializer
        if self.action == "discharge":
            return AdmissionDischargeSerializer
        if self.action == "transfer":
            return AdmissionTransferSerializer
        return AdmissionSerializer

    @action(detail=True, methods=("post",))
    def discharge(self, request, pk=None):
        admission = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with audit_context(request.user.pk, request.path):
                admission = discharge_admission(
                    admission=admission, actor=request.user,
                    discharge_summary=serializer.validated_data.get("discharge_summary", ""),
                )
        except DjangoValidationError as exc:
            detail = getattr(exc, "message_dict", {"detail": exc.messages})
            from rest_framework.exceptions import ValidationError
            raise ValidationError(detail) from exc
        return Response(AdmissionSerializer(admission, context=self.get_serializer_context()).data)

    @action(detail=True, methods=("post",))
    def transfer(self, request, pk=None):
        admission = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            with audit_context(request.user.pk, request.path):
                admission = transfer_admission(
                    admission=admission,
                    new_bed=serializer.validated_data["bed"],
                    actor=request.user,
                    reason=serializer.validated_data["reason"],
                )
        except DjangoValidationError as exc:
            detail = getattr(exc, "message_dict", {"detail": exc.messages})
            from rest_framework.exceptions import ValidationError
            raise ValidationError(detail) from exc
        return Response(AdmissionSerializer(admission, context=self.get_serializer_context()).data)
