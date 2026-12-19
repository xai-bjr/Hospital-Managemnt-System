from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers

from .appointment_services import save_appointment
from .appointment_utils import find_appointment_conflict
from .facility_access import user_can_assign_patient_scope

from .models import (
    Admission, AdmissionTransfer, Appointment, Bed, Department, Doctor,
    Invoice, InvoiceItem, Patient, VitalSign, Ward,
)
from .services import admit_patient


class PatientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Patient
        fields = (
            "health_id", "branch", "department", "first_name", "last_name", "date_of_birth", "gender",
            "blood_group", "contact_number", "emergency_contact", "address",
            "insurance_provider", "insurance_policy_number", "allergies",
            "assigned_bed", "admission_date", "is_active",
        )
        read_only_fields = ("health_id", "admission_date", "is_active", "assigned_bed")

    def validate_date_of_birth(self, value):
        if value and value > timezone.localdate():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        branch = attrs.get("branch", getattr(self.instance, "branch", None))
        department = attrs.get("department", getattr(self.instance, "department", None))
        if department and branch and department.branch_id != branch.pk:
            raise serializers.ValidationError({
                "department": "Choose a department from the selected branch."
            })
        request = self.context.get("request")
        if request and not user_can_assign_patient_scope(request.user, branch, department):
            raise serializers.ValidationError({
                "branch": "You may only register a patient inside your assigned branch or department."
            })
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
        fields = ("id", "patient", "doctor", "appointment_date", "duration_minutes", "status", "reason")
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
        duration_minutes = attrs.get(
            "duration_minutes",
            getattr(self.instance, "duration_minutes", 30),
        )
        if doctor and appointment_date and status == Appointment.Status.SCHEDULED:
            conflict = find_appointment_conflict(
                doctor_id=doctor.pk,
                starts_at=appointment_date,
                duration_minutes=duration_minutes,
                exclude_pk=self.instance.pk if self.instance else None,
            )
            if conflict:
                raise serializers.ValidationError({
                    "appointment_date": (
                        f"This slot overlaps appointment #{conflict.pk}; "
                        "choose a time after the existing appointment ends."
                    )
                })
        return attrs

    def create(self, validated_data):
        from django.core.exceptions import ValidationError as DjangoValidationError

        try:
            return save_appointment(appointment=Appointment(**validated_data))
        except DjangoValidationError as exc:
            detail = getattr(exc, "message_dict", {"detail": exc.messages})
            raise serializers.ValidationError(detail) from exc

    def update(self, instance, validated_data):
        from django.core.exceptions import ValidationError as DjangoValidationError

        for field, value in validated_data.items():
            setattr(instance, field, value)
        try:
            return save_appointment(appointment=instance)
        except DjangoValidationError as exc:
            detail = getattr(exc, "message_dict", {"detail": exc.messages})
            raise serializers.ValidationError(detail) from exc



class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ("id", "name", "head_doctor", "description")


class DoctorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Doctor
        fields = ("id", "first_name", "last_name", "department", "specialization", "is_available")


class WardSerializer(serializers.ModelSerializer):
    bed_count = serializers.SerializerMethodField()

    class Meta:
        model = Ward
        fields = ("id", "name", "ward_type", "capacity", "bed_count")

    def get_bed_count(self, obj):
        return obj.beds.count()


class BedSerializer(serializers.ModelSerializer):
    class Meta:
        model = Bed
        fields = ("id", "ward", "bed_number", "is_occupied")


class VitalSignSerializer(serializers.ModelSerializer):
    class Meta:
        model = VitalSign
        fields = ("id", "patient", "recorded_at", "blood_pressure", "heart_rate", "temperature", "weight_kg")
        read_only_fields = ("id", "recorded_at")

    def validate_patient(self, value):
        if not value.is_active:
            raise serializers.ValidationError("Inactive patient records cannot receive new vital-sign entries.")
        return value


class InvoiceItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvoiceItem
        fields = ("id", "description", "cost")


class InvoiceSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, read_only=True)
    total = serializers.SerializerMethodField()

    class Meta:
        model = Invoice
        fields = ("id", "patient", "date_issued", "is_paid", "payment_method", "items", "total")
        read_only_fields = fields

    def get_total(self, obj):
        return obj.total_amount()


class AdmissionTransferRecordSerializer(serializers.ModelSerializer):
    from_ward = serializers.StringRelatedField(read_only=True)
    from_bed = serializers.StringRelatedField(read_only=True)
    to_ward = serializers.StringRelatedField(read_only=True)
    to_bed = serializers.StringRelatedField(read_only=True)
    performed_by = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = AdmissionTransfer
        fields = ("id", "from_ward", "from_bed", "to_ward", "to_bed", "reason", "occurred_at", "performed_by")


class AdmissionSerializer(serializers.ModelSerializer):
    patient_health_id = serializers.CharField(source="patient.health_id", read_only=True)
    transfers = AdmissionTransferRecordSerializer(many=True, read_only=True)

    class Meta:
        model = Admission
        fields = (
            "id", "patient", "patient_health_id", "ward", "bed", "attending_doctor",
            "status", "reason", "admitted_at", "discharged_at", "discharge_summary",
            "admitted_by", "discharged_by", "created_at", "updated_at", "transfers",
        )
        read_only_fields = fields


class AdmissionCreateSerializer(serializers.Serializer):
    patient = serializers.PrimaryKeyRelatedField(queryset=Patient.objects.filter(is_active=True))
    bed = serializers.PrimaryKeyRelatedField(queryset=Bed.objects.select_related("ward").all())
    attending_doctor = serializers.PrimaryKeyRelatedField(
        queryset=Doctor.objects.filter(is_available=True), required=False, allow_null=True
    )
    reason = serializers.CharField(required=False, allow_blank=True, max_length=5000)

    def create(self, validated_data):
        actor = self.context["request"].user
        try:
            return admit_patient(actor=actor, **validated_data)
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise serializers.ValidationError(exc.message_dict) from exc
            raise serializers.ValidationError({"detail": exc.messages}) from exc


class AdmissionDischargeSerializer(serializers.Serializer):
    discharge_summary = serializers.CharField(required=False, allow_blank=True, max_length=10000)


class AdmissionTransferSerializer(serializers.Serializer):
    bed = serializers.PrimaryKeyRelatedField(queryset=Bed.objects.select_related("ward").all())
    reason = serializers.CharField(max_length=500)
