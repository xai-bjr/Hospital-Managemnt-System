import uuid
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone


def generate_health_id():
    """Create a locally unique, non-semantic prototype health identifier."""
    return f"HIM-{uuid.uuid4().hex[:12].upper()}"




class FacilityBranch(models.Model):
    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=160)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("name", "code")
        permissions = [
            ("manage_facilitybranch", "Can manage facility branches"),
        ]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Department(models.Model):
    branch = models.ForeignKey(FacilityBranch, on_delete=models.PROTECT, null=True, blank=True, related_name="departments")
    name = models.CharField(max_length=100)
    head_doctor = models.CharField(max_length=100, blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ("name",)

    def __str__(self):
        return self.name


class Ward(models.Model):
    class WardType(models.TextChoices):
        GENERAL = "General", "General"
        ICU = "ICU", "ICU"
        PEDIATRICS = "Pediatrics", "Pediatrics"
        MATERNITY = "Maternity", "Maternity"

    name = models.CharField(max_length=50)
    ward_type = models.CharField(max_length=50, choices=WardType.choices)
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    branch = models.ForeignKey(
        "patients.FacilityBranch", on_delete=models.PROTECT,
        null=True, blank=True, related_name="wards",
    )
    department = models.ForeignKey(
        "patients.Department", on_delete=models.PROTECT,
        null=True, blank=True, related_name="wards",
    )

    class Meta:
        ordering = ("name",)
        constraints = [
            models.CheckConstraint(
                condition=Q(capacity__gte=1),
                name="ward_capacity_positive",
            )
        ]

    def clean(self):
        super().clean()
        if self.department_id and self.department.branch_id != self.branch_id:
            raise ValidationError({
                "department": "The ward department must belong to its selected branch."
            })
        from .facility_access import facility_scope_enforced
        if facility_scope_enforced() and not self.branch_id:
            raise ValidationError({
                "branch": "Assign this ward to a branch before enabling facility scopes."
            })
        if self.pk and self.capacity < self.beds.count():
            raise ValidationError({
                "capacity": "Ward capacity cannot be lower than the number of configured beds."
            })

    def __str__(self):
        return f"{self.name} ({self.ward_type})"


class Bed(models.Model):
    ward = models.ForeignKey(Ward, on_delete=models.PROTECT, related_name="beds")
    bed_number = models.CharField(max_length=10)
    is_occupied = models.BooleanField(default=False)

    class Meta:
        ordering = ("ward__name", "bed_number")
        constraints = [
            models.UniqueConstraint(
                fields=("ward", "bed_number"), name="uniq_bed_number_per_ward"
            )
        ]

    def clean(self):
        super().clean()
        if not self.ward_id:
            return
        beds = Bed.objects.filter(ward_id=self.ward_id)
        if self.pk:
            beds = beds.exclude(pk=self.pk)
        if beds.count() >= self.ward.capacity:
            raise ValidationError({"ward": "The ward has reached its configured bed capacity."})

    def __str__(self):
        return f"{self.ward.name} - Bed {self.bed_number}"


class Doctor(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    department = models.ForeignKey(
        Department, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="doctors",
    )
    specialization = models.CharField(max_length=100)
    phone = models.CharField(max_length=20)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ("last_name", "first_name")

    def __str__(self):
        return f"Dr. {self.first_name} {self.last_name} ({self.specialization})"


class Patient(models.Model):
    branch = models.ForeignKey(FacilityBranch, on_delete=models.PROTECT, null=True, blank=True, related_name="patients")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, null=True, blank=True, related_name="patients")
    health_id = models.CharField(
        max_length=16, unique=True, default=generate_health_id, editable=False
    )
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField(null=True, blank=True)
    gender = models.CharField(
        max_length=10,
        choices=[("M", "Male"), ("F", "Female"), ("O", "Other")],
        null=True,
        blank=True,
    )
    blood_group = models.CharField(max_length=5, blank=True)
    contact_number = models.CharField(max_length=20, blank=True)
    emergency_contact = models.CharField(max_length=100, blank=True)
    address = models.TextField(blank=True)
    insurance_provider = models.CharField(max_length=100, blank=True)
    insurance_policy_number = models.CharField(max_length=50, blank=True)
    allergies = models.TextField(blank=True, help_text="List any known allergies")
    assigned_bed = models.OneToOneField(
        Bed,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="current_patient",
    )
    # Legacy storage slot only; not exposed until secure file validation and
    # private media delivery/retention are designed.
    scan_file_3d = models.FileField(upload_to="models_3d/", blank=True, null=True)
    admission_date = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("-admission_date", "-pk")
        indexes = [
            models.Index(fields=("is_active", "last_name"), name="patient_active_name_idx"),
        ]
        permissions = [
            ("deactivate_patient", "Can deactivate patient records"),
        ]

    def save(self, *args, **kwargs):
        """Persist the patient and keep the bed occupancy flag synchronized."""
        if not self.health_id:
            self.health_id = generate_health_id()
        with transaction.atomic():
            previous_bed_id = None
            if self.pk and not self.is_active:
                # Serialize deactivation with admit_patient(), which locks this
                # same patient row before checking activity and creating admission.
                Patient.objects.select_for_update().filter(pk=self.pk).values_list(
                    "pk", flat=True
                ).first()
                if Admission.objects.select_for_update().filter(
                    patient_id=self.pk, status=Admission.Status.ADMITTED
                ).exists():
                    raise ValidationError(
                        "Discharge the active admission before deactivating this patient record."
                    )
            if self.pk:
                previous_bed_id = (
                    Patient.objects.filter(pk=self.pk)
                    .values_list("assigned_bed_id", flat=True)
                    .first()
                )
            super().save(*args, **kwargs)
            if previous_bed_id and previous_bed_id != self.assigned_bed_id:
                Bed.objects.filter(pk=previous_bed_id).update(is_occupied=False)
            if self.assigned_bed_id:
                Bed.objects.filter(pk=self.assigned_bed_id).update(
                    is_occupied=self.is_active
                )

    def __str__(self):
        return f"{self.first_name} {self.last_name} ({self.health_id})"


class VitalSign(models.Model):
    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="vital_signs"
    )
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    blood_pressure = models.CharField(max_length=20, help_text="e.g., 120/80")
    heart_rate = models.PositiveIntegerField(help_text="Beats per minute")
    temperature = models.DecimalField(
        max_digits=5, decimal_places=2, help_text="Record the unit alongside the value"
    )
    weight_kg = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    class Meta:
        ordering = ("-recorded_at",)

    def __str__(self):
        return f"Vital signs for {self.patient} at {self.recorded_at:%Y-%m-%d %H:%M}"


class Appointment(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "Scheduled", "Scheduled"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"
        NO_SHOW = "No-show", "No-show"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="appointments"
    )
    doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="appointments"
    )
    appointment_date = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(
        default=30,
        validators=[MinValueValidator(5), MaxValueValidator(240)],
        help_text="Scheduled slot duration in minutes (5 to 240).",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.SCHEDULED
    )
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ("appointment_date",)
        indexes = [
            models.Index(fields=("status", "appointment_date"), name="appt_status_date_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("doctor", "appointment_date"),
                condition=Q(status="Scheduled"),
                name="uniq_scheduled_doctor_slot",
            ),
            models.CheckConstraint(
                condition=Q(duration_minutes__gte=5, duration_minutes__lte=240),
                name="appointment_duration_range",
            ),
        ]

    def clean(self):
        super().clean()
        if self.status != self.Status.SCHEDULED:
            return
        errors = {}
        if self.doctor_id and not self.doctor.is_available:
            errors["doctor"] = "This doctor is not marked available for scheduling."
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot be scheduled."
        if self.doctor_id and self.appointment_date:
            from .appointment_utils import find_appointment_conflict

            conflict = find_appointment_conflict(
                doctor_id=self.doctor_id,
                starts_at=self.appointment_date,
                duration_minutes=self.duration_minutes,
                exclude_pk=self.pk,
            )
            if conflict:
                errors["appointment_date"] = (
                    f"This slot overlaps appointment #{conflict.pk} "
                    f"({conflict.appointment_date:%Y-%m-%d %H:%M} for "
                    f"{conflict.duration_minutes} minutes)."
                )
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.patient} — {self.doctor} — {self.appointment_date:%Y-%m-%d %H:%M}"


class Invoice(models.Model):
    PAYMENT_METHOD_CHOICES = [
        ("Cash", "Cash at counter"),
        ("Card at counter", "Card at counter"),
        ("Cheque", "Cheque"),
        ("Insurance settlement", "Insurance settlement"),
    ]

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="invoices"
    )
    encounter = models.OneToOneField(
        "ClinicalEncounter", null=True, blank=True,
        on_delete=models.PROTECT, related_name="billing_invoice",
    )
    currency_code = models.CharField(max_length=3, default="PKR")
    date_issued = models.DateTimeField(auto_now_add=True)
    is_paid = models.BooleanField(default=False)
    payment_method = models.CharField(
        max_length=50, choices=PAYMENT_METHOD_CHOICES, blank=True
    )

    def clean(self):
        super().clean()
        if self.is_paid and not self.payment_method:
            raise ValidationError({
                "payment_method": "Select the staff-recorded in-person or insurer settlement method."
            })
        if not self.is_paid and self.payment_method:
            raise ValidationError({
                "payment_method": "A settlement method can only be recorded for a paid invoice."
            })

    def total_amount(self):
        total = self.items.aggregate(total=models.Sum("cost"))["total"]
        return total if total is not None else Decimal("0.00")

    total_amount.short_description = "Total"

    def paid_amount(self):
        total = self.payments.aggregate(total=models.Sum("amount"))["total"]
        if total is not None:
            return total
        # Compatibility for older invoices settled before payment receipts existed.
        return self.total_amount() if self.is_paid else Decimal("0.00")

    def balance_due(self):
        if self.is_paid and not self.payments.exists():
            return Decimal("0.00")
        balance = self.total_amount() - self.paid_amount()
        return max(balance, Decimal("0.00"))

    def __str__(self):
        return f"Invoice #{self.pk} - {self.patient}"


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(
        Invoice, related_name="items", on_delete=models.CASCADE
    )
    description = models.CharField(max_length=200)
    cost = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )

    class Meta:
        ordering = ("pk",)
        constraints = [
            models.CheckConstraint(
                condition=Q(cost__gte=Decimal("0.00")),
                name="invoice_item_cost_nonnegative",
            ),
        ]

    def __str__(self):
        return f"{self.description} ({self.cost})"


class AuditEvent(models.Model):
    ACTION_CHOICES = [
        ("view", "View"),
        ("create", "Create"),
        ("update", "Update"),
        ("deactivate", "Deactivate"),
    ]

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hims_audit_events",
    )
    action = models.CharField(max_length=16, choices=ACTION_CHOICES)
    model_label = models.CharField(max_length=128)
    object_pk = models.CharField(max_length=64, blank=True)
    request_path = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now, db_index=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(fields=("model_label", "object_pk"), name="audit_object_idx"),
            models.Index(fields=("actor", "created_at"), name="audit_actor_date_idx"),
        ]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M:%S} {self.action} {self.model_label}#{self.object_pk}"

class Admission(models.Model):
    class Status(models.TextChoices):
        ADMITTED = "Admitted", "Admitted"
        DISCHARGED = "Discharged", "Discharged"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="admissions"
    )
    ward = models.ForeignKey(Ward, on_delete=models.PROTECT, related_name="admissions")
    bed = models.ForeignKey(Bed, on_delete=models.PROTECT, related_name="admissions")
    attending_doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, null=True, blank=True,
        related_name="admissions",
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ADMITTED, db_index=True
    )
    reason = models.TextField(blank=True)
    admitted_at = models.DateTimeField(default=timezone.now, db_index=True)
    discharged_at = models.DateTimeField(null=True, blank=True)
    discharge_summary = models.TextField(blank=True)
    admitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="hims_admissions_created",
    )
    discharged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="hims_admissions_discharged",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-admitted_at", "-pk")
        indexes = [
            models.Index(fields=("status", "admitted_at"), name="admission_status_date_idx"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("patient",),
                condition=Q(status="Admitted"),
                name="uniq_active_admission_patient",
            ),
            models.UniqueConstraint(
                fields=("bed",),
                condition=Q(status="Admitted"),
                name="uniq_active_admission_bed",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="Admitted", discharged_at__isnull=True)
                    | Q(status="Discharged", discharged_at__isnull=False)
                ),
                name="adm_discharge_state_ok",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and self.status == self.Status.ADMITTED:
            if not self.patient.is_active:
                errors["patient"] = "Inactive patient records cannot have an active admission."
        if self.ward_id and self.bed_id and self.bed.ward_id != self.ward_id:
            errors["bed"] = "The selected bed does not belong to the selected ward."
        if self.patient_id and self.ward_id:
            if self.patient.branch_id and self.ward.branch_id and self.patient.branch_id != self.ward.branch_id:
                errors["ward"] = "The ward must belong to the patient's assigned branch."
            if self.patient.department_id and self.ward.department_id and self.patient.department_id != self.ward.department_id:
                errors["ward"] = "The ward must match the patient's assigned department."
        if self.status == self.Status.ADMITTED and self.discharged_at:
            errors["discharged_at"] = "An active admission cannot have a discharge timestamp."
        if self.status == self.Status.DISCHARGED and not self.discharged_at:
            errors["discharged_at"] = "A discharged admission must have a discharge timestamp."
        if self.status == self.Status.ADMITTED and self.bed_id and self.patient_id:
            if self.bed.is_occupied and self.patient.assigned_bed_id != self.bed_id:
                errors["bed"] = "The selected bed is already occupied."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Admission #{self.pk} — {self.patient} — {self.status}"


class AdmissionTransfer(models.Model):
    admission = models.ForeignKey(
        Admission, on_delete=models.PROTECT, related_name="transfers"
    )
    from_ward = models.ForeignKey(
        Ward, on_delete=models.PROTECT, related_name="transfers_from"
    )
    from_bed = models.ForeignKey(
        Bed, on_delete=models.PROTECT, related_name="transfers_from"
    )
    to_ward = models.ForeignKey(
        Ward, on_delete=models.PROTECT, related_name="transfers_to"
    )
    to_bed = models.ForeignKey(
        Bed, on_delete=models.PROTECT, related_name="transfers_to"
    )
    reason = models.CharField(max_length=500)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="hims_bed_transfers",
    )

    class Meta:
        ordering = ("-occurred_at", "-pk")

    def clean(self):
        super().clean()
        errors = {}
        if self.from_bed_id and self.from_ward_id and self.from_bed.ward_id != self.from_ward_id:
            errors["from_bed"] = "The source bed must belong to the source ward."
        if self.to_bed_id and self.to_ward_id and self.to_bed.ward_id != self.to_ward_id:
            errors["to_bed"] = "The destination bed must belong to the destination ward."
        if self.from_bed_id and self.to_bed_id and self.from_bed_id == self.to_bed_id:
            errors["to_bed"] = "The destination bed must differ from the source bed."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.admission} — {self.from_bed} to {self.to_bed}"



class NursingObservation(models.Model):
    """Immutable, attributed nursing measurements linked to one admission."""

    admission = models.ForeignKey(
        Admission,
        on_delete=models.PROTECT,
        related_name="nursing_observations",
    )
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    temperature_c = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("25.0")), MaxValueValidator(Decimal("45.0"))],
        help_text="Degrees Celsius; enter the measured value only.",
    )
    heart_rate_bpm = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(300)],
        help_text="Beats per minute.",
    )
    respiratory_rate_bpm = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(100)],
        help_text="Breaths per minute.",
    )
    systolic_bp_mmhg = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(300)],
        help_text="Systolic pressure in mmHg.",
    )
    diastolic_bp_mmhg = models.PositiveSmallIntegerField(
        null=True, blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(300)],
        help_text="Diastolic pressure in mmHg.",
    )
    oxygen_saturation_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00")), MaxValueValidator(Decimal("100.00"))],
        help_text="Measured SpO2 percentage; no automated interpretation is provided.",
    )
    pain_score = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(10)],
        help_text="Patient-reported score on the configured 0–10 scale.",
    )
    notes = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hims_nursing_observations_recorded",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-recorded_at", "-pk")
        indexes = [
            models.Index(
                fields=("admission", "recorded_at"),
                name="nursing_adm_recorded_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(temperature_c__isnull=True)
                | Q(temperature_c__gte=Decimal("25.0"), temperature_c__lte=Decimal("45.0")),
                name="nursing_temperature_range",
            ),
            models.CheckConstraint(
                condition=Q(heart_rate_bpm__isnull=True)
                | Q(heart_rate_bpm__gte=1, heart_rate_bpm__lte=300),
                name="nursing_heart_rate_range",
            ),
            models.CheckConstraint(
                condition=Q(respiratory_rate_bpm__isnull=True)
                | Q(respiratory_rate_bpm__gte=1, respiratory_rate_bpm__lte=100),
                name="nursing_resp_rate_range",
            ),
            models.CheckConstraint(
                condition=Q(systolic_bp_mmhg__isnull=True)
                | Q(systolic_bp_mmhg__gte=1, systolic_bp_mmhg__lte=300),
                name="nursing_systolic_range",
            ),
            models.CheckConstraint(
                condition=Q(diastolic_bp_mmhg__isnull=True)
                | Q(diastolic_bp_mmhg__gte=1, diastolic_bp_mmhg__lte=300),
                name="nursing_diastolic_range",
            ),
            models.CheckConstraint(
                condition=Q(oxygen_saturation_percent__isnull=True)
                | Q(
                    oxygen_saturation_percent__gte=Decimal("0.00"),
                    oxygen_saturation_percent__lte=Decimal("100.00"),
                ),
                name="nursing_spo2_range",
            ),
            models.CheckConstraint(
                condition=Q(pain_score__isnull=True)
                | Q(pain_score__gte=0, pain_score__lte=10),
                name="nursing_pain_score_range",
            ),
            models.CheckConstraint(
                condition=(
                    Q(("systolic_bp_mmhg__isnull", True), ("diastolic_bp_mmhg__isnull", True))
                    | Q(
                        ("systolic_bp_mmhg__isnull", False),
                        ("diastolic_bp_mmhg__isnull", False),
                        ("systolic_bp_mmhg__gt", models.F("diastolic_bp_mmhg")),
                    )
                ),
                name="nursing_bp_pair_valid",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.admission_id:
            admission = self.admission
            if self.recorded_at and self.recorded_at < admission.admitted_at:
                errors["recorded_at"] = "Observation time cannot precede this admission."
            if (
                self.recorded_at
                and admission.discharged_at
                and self.recorded_at > admission.discharged_at
            ):
                errors["recorded_at"] = "Observation time cannot follow discharge."
        measurements = (
            self.temperature_c,
            self.heart_rate_bpm,
            self.respiratory_rate_bpm,
            self.systolic_bp_mmhg,
            self.diastolic_bp_mmhg,
            self.oxygen_saturation_percent,
            self.pain_score,
        )
        if not any(value is not None for value in measurements) and not self.notes.strip():
            errors["notes"] = "Enter at least one measurement or a nursing note."
        if (
            (self.systolic_bp_mmhg is None) != (self.diastolic_bp_mmhg is None)
        ):
            errors["systolic_bp_mmhg"] = "Enter both systolic and diastolic pressure values."
        if (
            self.systolic_bp_mmhg is not None
            and self.diastolic_bp_mmhg is not None
            and self.systolic_bp_mmhg <= self.diastolic_bp_mmhg
        ):
            errors["systolic_bp_mmhg"] = "Systolic pressure must be greater than diastolic pressure."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "Nursing observations are immutable; record a new observation to correct an entry."
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Nursing observations cannot be deleted.")

    def __str__(self):
        return f"Nursing observation #{self.pk} — admission #{self.admission_id}"


class SupplyItem(models.Model):
    """Non-prescribing stock catalogue for general hospital supplies."""

    class Category(models.TextChoices):
        PPE = "PPE", "Personal protective equipment"
        DRESSING = "Dressing", "Dressings and disposables"
        EQUIPMENT = "Equipment", "Non-drug equipment"
        CLEANING = "Cleaning", "Cleaning supplies"
        GENERAL = "General", "General supplies"

    name = models.CharField(max_length=120)
    item_code = models.CharField(max_length=40, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.GENERAL)
    unit_of_measure = models.CharField(max_length=24, help_text="For example: box, piece, pair, or pack.")
    reorder_level = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        indexes = [
            models.Index(fields=("is_active", "name"), name="supply_active_name_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(reorder_level__gte=0),
                name="supply_reorder_nonnegative",
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.item_code})"


class SupplyLot(models.Model):
    """A traceable batch of a general supply item."""

    item = models.ForeignKey(SupplyItem, on_delete=models.PROTECT, related_name="lots")
    lot_code = models.CharField(max_length=64)
    expiry_date = models.DateField(null=True, blank=True)
    quantity_on_hand = models.PositiveIntegerField(default=0)
    storage_location = models.CharField(max_length=120, blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("expiry_date", "lot_code")
        constraints = [
            models.UniqueConstraint(
                fields=("item", "lot_code"),
                name="uniq_supply_lot_per_item",
            ),
            models.CheckConstraint(
                condition=Q(quantity_on_hand__gte=0),
                name="supply_lot_qty_nonnegative",
            ),
        ]
        indexes = [
            models.Index(fields=("expiry_date", "quantity_on_hand"), name="supply_lot_expiry_qty_idx"),
        ]

    def __str__(self):
        return f"{self.item.item_code} · {self.lot_code}"


class StockMovement(models.Model):
    """Append-only stock ledger entries created through inventory services."""

    class MovementType(models.TextChoices):
        RECEIPT = "receipt", "Receipt"
        ISSUE = "issue", "Issue"
        ADJUSTMENT_IN = "adjust_in", "Adjustment in"
        ADJUSTMENT_OUT = "adjust_out", "Adjustment out"

    lot = models.ForeignKey(SupplyLot, on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField(max_length=16, choices=MovementType.choices)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    reference = models.CharField(max_length=100, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hims_stock_movements",
    )
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("-occurred_at", "-pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="stock_movement_qty_positive",
            )
        ]
        indexes = [
            models.Index(fields=("lot", "occurred_at"), name="stock_lot_movement_date_idx"),
        ]

    def clean(self):
        super().clean()
        if self.quantity < 1:
            raise ValidationError({"quantity": "Movement quantity must be at least one."})

    def __str__(self):
        return f"{self.get_movement_type_display()} · {self.lot} · {self.quantity}"


class ClinicQueueEntry(models.Model):
    """A daily outpatient queue ticket for a patient and a scheduled doctor."""

    class Status(models.TextChoices):
        WAITING = "Waiting", "Waiting"
        CALLED = "Called", "Called"
        IN_CONSULTATION = "In consultation", "In consultation"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"
        NO_SHOW = "No-show", "No-show"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="clinic_queue_entries"
    )
    doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="clinic_queue_entries"
    )
    appointment = models.OneToOneField(
        Appointment, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="clinic_queue_entry",
    )
    queue_date = models.DateField(default=timezone.localdate, db_index=True)
    queue_number = models.PositiveIntegerField()
    reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=24, choices=Status.choices, default=Status.WAITING, db_index=True
    )
    arrived_at = models.DateTimeField(default=timezone.now)
    called_at = models.DateTimeField(null=True, blank=True)
    consultation_started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    checked_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_clinic_check_ins",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("queue_date", "doctor__last_name", "queue_number")
        indexes = [
            models.Index(
                fields=("queue_date", "doctor", "status"),
                name="clinic_queue_day_idx",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("doctor", "queue_date", "queue_number"),
                name="uniq_doctor_daily_queue_number",
            ),
            models.CheckConstraint(
                condition=Q(queue_number__gte=1),
                name="clinic_queue_number_positive",
            ),
        ]
        permissions = [
            ("manage_clinic_queue", "Can manage outpatient clinic queues"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot be checked in."
        if self.doctor_id and not self.doctor.is_available:
            errors["doctor"] = "This doctor is not currently available."
        if self.appointment_id:
            if self.appointment.patient_id != self.patient_id:
                errors["appointment"] = "The appointment belongs to a different patient."
            if self.appointment.doctor_id != self.doctor_id:
                errors["appointment"] = "The appointment belongs to a different doctor."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Queue {self.queue_number} — {self.patient} — {self.doctor}"


class ClinicalEncounter(models.Model):
    """Clinician-authored outpatient note with a draft and signed lifecycle."""

    class Status(models.TextChoices):
        DRAFT = "Draft", "Draft"
        SIGNED = "Signed", "Signed"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="clinical_encounters"
    )
    doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="clinical_encounters"
    )
    queue_entry = models.OneToOneField(
        ClinicQueueEntry, null=True, blank=True, on_delete=models.PROTECT,
        related_name="clinical_encounter",
    )
    appointment = models.OneToOneField(
        Appointment, null=True, blank=True, on_delete=models.PROTECT,
        related_name="clinical_encounter",
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    chief_complaint = models.TextField(blank=True)
    history_of_present_illness = models.TextField(blank=True)
    medical_history_review = models.TextField(blank=True)
    examination = models.TextField(blank=True)
    assessment = models.TextField(blank=True)
    plan = models.TextField(blank=True)
    follow_up_instructions = models.TextField(blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    authored_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_encounters_authored",
    )
    signed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_encounters_signed",
    )
    signed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(
                fields=("patient", "created_at"),
                name="encounter_patient_date_idx",
            ),
            models.Index(fields=("doctor", "status"), name="encounter_doctor_status_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(status="Draft", signed_at__isnull=True)
                    | Q(status="Signed", signed_at__isnull=False)
                ),
                name="encounter_sign_state_ok",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.queue_entry_id:
            if self.queue_entry.patient_id != self.patient_id:
                errors["queue_entry"] = "The queue ticket belongs to a different patient."
            if self.queue_entry.doctor_id != self.doctor_id:
                errors["queue_entry"] = "The queue ticket belongs to a different doctor."
        if self.appointment_id:
            if self.appointment.patient_id != self.patient_id:
                errors["appointment"] = "The appointment belongs to a different patient."
            if self.appointment.doctor_id != self.doctor_id:
                errors["appointment"] = "The appointment belongs to a different doctor."
        if self.status == self.Status.SIGNED and not self.signed_at:
            errors["signed_at"] = "A signed encounter must have a signing timestamp."
        if self.status == self.Status.DRAFT and self.signed_at:
            errors["signed_at"] = "A draft encounter cannot have a signing timestamp."
        if self.follow_up_date and self.follow_up_date < timezone.localdate():
            errors["follow_up_date"] = "Follow-up date cannot be in the past."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk and ClinicalEncounter.objects.filter(
            pk=self.pk, status=self.Status.SIGNED
        ).exists():
            raise ValidationError(
                "Signed encounters are immutable. Use a separately reviewed addendum workflow."
            )
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Encounter #{self.pk} — {self.patient} — {self.created_at:%Y-%m-%d}"


class ClinicalEncounterAddendum(models.Model):
    """Append-only, attributed amendment attached to an already signed encounter."""

    encounter = models.ForeignKey(
        ClinicalEncounter,
        on_delete=models.PROTECT,
        related_name="addenda",
    )
    reason = models.CharField(max_length=500)
    content = models.TextField()
    authored_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hims_encounter_addenda_authored",
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [
            models.Index(
                fields=("encounter", "created_at"),
                name="encounter_addenda_date_idx",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.encounter_id and self.encounter.status != ClinicalEncounter.Status.SIGNED:
            errors["encounter"] = "Addenda can only be attached to a signed encounter."
        if not self.reason or not self.reason.strip():
            errors["reason"] = "Explain why this addendum is being added."
        if not self.content or not self.content.strip():
            errors["content"] = "Addendum content cannot be empty."
        if self.pk:
            errors["__all__"] = "Addenda are immutable; create a new addendum instead."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Encounter addenda are immutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Encounter addenda cannot be deleted.")

    def __str__(self):
        return f"Addendum #{self.pk} — encounter #{self.encounter_id}"


class Referral(models.Model):
    """Clinician-authored referral coordination record; no triage or recommendation logic."""

    class Status(models.TextChoices):
        DRAFT = "Draft", "Draft"
        SENT = "Sent", "Sent"
        ACCEPTED = "Accepted", "Accepted"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"

    patient = models.ForeignKey(
        Patient,
        on_delete=models.PROTECT,
        related_name="referrals",
    )
    encounter = models.ForeignKey(
        ClinicalEncounter,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="referrals",
    )
    referring_doctor = models.ForeignKey(
        Doctor,
        on_delete=models.PROTECT,
        related_name="referrals_made",
    )
    referred_to_doctor = models.ForeignKey(
        Doctor,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="referrals_received",
    )
    destination_specialty = models.CharField(max_length=120)
    destination_facility = models.CharField(max_length=160, blank=True)
    referral_reason = models.TextField()
    clinical_summary = models.TextField(blank=True)
    external_reference = models.CharField(max_length=80, blank=True)
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.DRAFT,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hims_referrals_created",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hims_referrals_updated",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(
                fields=("patient", "created_at"),
                name="referral_patient_date_idx",
            ),
            models.Index(
                fields=("status", "updated_at"),
                name="referral_status_updated_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(status="Draft", sent_at__isnull=True)
                    | Q(status="Cancelled")
                    | Q(status__in=("Sent", "Accepted", "Completed"), sent_at__isnull=False)
                ),
                name="referral_sent_ts",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status__in=("Draft", "Sent"), accepted_at__isnull=True)
                    | Q(status="Cancelled")
                    | Q(status__in=("Accepted", "Completed"), accepted_at__isnull=False)
                ),
                name="referral_accepted_ts",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="Completed", completed_at__isnull=False)
                    | Q(status__in=("Draft", "Sent", "Accepted", "Cancelled"), completed_at__isnull=True)
                ),
                name="referral_completed_ts",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="Cancelled", cancelled_at__isnull=False)
                    | Q(status__in=("Draft", "Sent", "Accepted", "Completed"), cancelled_at__isnull=True)
                ),
                name="referral_cancelled_ts",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            original_status = Referral.objects.filter(pk=self.pk).values_list(
                "status", flat=True
            ).first()
            if (
                original_status != self.status
                and not getattr(self, "_allow_status_transition", False)
            ):
                raise ValidationError(
                    "Referral status must be changed through the hand-off service."
                )
        self.full_clean()
        return super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and not self.pk and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot receive new referrals."
        if self.encounter_id and self.patient_id:
            if self.encounter.patient_id != self.patient_id:
                errors["encounter"] = "The selected encounter belongs to a different patient."
        if not self.destination_specialty.strip():
            errors["destination_specialty"] = "Enter the destination specialty or service."
        if not self.referral_reason.strip():
            errors["referral_reason"] = "Enter the clinician's reason for referral."
        timestamp_state = (
            (self.status in {self.Status.SENT, self.Status.ACCEPTED, self.Status.COMPLETED}, self.sent_at, "sent_at"),
            (self.status in {self.Status.ACCEPTED, self.Status.COMPLETED}, self.accepted_at, "accepted_at"),
            (self.status == self.Status.COMPLETED, self.completed_at, "completed_at"),
            (self.status == self.Status.CANCELLED, self.cancelled_at, "cancelled_at"),
        )
        for required, value, field in timestamp_state:
            if required and value is None:
                errors[field] = "This timestamp is required for the selected referral status."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Referral #{self.pk} — {self.patient} — {self.destination_specialty}"


class ReferralEvent(models.Model):
    """Append-only referral hand-off history."""

    class EventType(models.TextChoices):
        CREATED = "Created", "Created"
        SENT = "Sent", "Sent"
        ACCEPTED = "Accepted", "Accepted"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"

    referral = models.ForeignKey(
        Referral,
        on_delete=models.PROTECT,
        related_name="events",
    )
    event_type = models.CharField(max_length=12, choices=EventType.choices)
    notes = models.TextField(blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="hims_referral_events",
    )
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [
            models.Index(
                fields=("referral", "created_at"),
                name="referral_event_date_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Referral events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Referral events cannot be deleted.")

    def __str__(self):
        return f"{self.event_type} — referral #{self.referral_id}"


class BillingCatalogItem(models.Model):
    """A priced, non-clinical service catalogue entry used for encounter billing."""

    class Category(models.TextChoices):
        CONSULTATION = "Consultation", "Consultation"
        PROCEDURE = "Procedure", "Procedure"
        LABORATORY = "Laboratory", "Laboratory"
        IMAGING = "Imaging", "Imaging"
        OTHER = "Other", "Other"

    item_code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=160)
    category = models.CharField(
        max_length=20, choices=Category.choices, default=Category.OTHER
    )
    description = models.TextField(blank=True)
    default_price = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency_code = models.CharField(max_length=3, default="PKR")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("category", "name")
        constraints = [
            models.CheckConstraint(
                condition=Q(default_price__gte=Decimal("0.00")),
                name="billing_catalog_price_nonnegative",
            )
        ]
        indexes = [
            models.Index(
                fields=("is_active", "category", "name"),
                name="billing_catalog_active_idx",
            ),
        ]

    def __str__(self):
        return f"{self.item_code} — {self.name}"


class EncounterCharge(models.Model):
    """Immutable price snapshot attached to an outpatient encounter."""

    class Status(models.TextChoices):
        POSTED = "Posted", "Posted"
        INVOICED = "Invoiced", "Invoiced"
        VOIDED = "Voided", "Voided"

    encounter = models.ForeignKey(
        ClinicalEncounter, on_delete=models.PROTECT, related_name="charges"
    )
    billing_item = models.ForeignKey(
        BillingCatalogItem, on_delete=models.PROTECT, related_name="encounter_charges"
    )
    invoice = models.ForeignKey(
        Invoice, null=True, blank=True, on_delete=models.PROTECT,
        related_name="encounter_charges",
    )
    description = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    currency_code = models.CharField(max_length=3, default="PKR")
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.POSTED, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_encounter_charges_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    void_reason = models.CharField(max_length=500, blank=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_encounter_charges_voided",
    )

    class Meta:
        ordering = ("created_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="encounter_charge_qty_positive",
            ),
            models.CheckConstraint(
                condition=Q(unit_price__gte=Decimal("0.00")),
                name="encounter_charge_price_nonnegative",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="Invoiced", invoice__isnull=False)
                    | Q(status__in=("Posted", "Voided"), invoice__isnull=True)
                ),
                name="encounter_charge_invoice_state_ok",
            ),
        ]
        indexes = [
            models.Index(
                fields=("encounter", "status"),
                name="encounter_charge_status_idx",
            ),
        ]

    @property
    def line_total(self):
        return (self.unit_price * self.quantity).quantize(Decimal("0.01"))

    def clean(self):
        super().clean()
        errors = {}
        if self.status == self.Status.INVOICED and not self.invoice_id:
            errors["invoice"] = "An invoiced charge must reference its invoice."
        if self.status != self.Status.INVOICED and self.invoice_id:
            errors["invoice"] = "Only invoiced charges may reference an invoice."
        if self.status == self.Status.VOIDED:
            if not self.void_reason.strip():
                errors["void_reason"] = "A reason is required to void a charge."
            if not self.voided_at or not self.voided_by_id:
                errors["voided_at"] = "A voided charge must record who voided it and when."
        elif self.voided_at or self.voided_by_id or self.void_reason:
            errors["status"] = "Void details are only allowed on a voided charge."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = EncounterCharge.objects.filter(pk=self.pk).values_list(
                "status", flat=True
            ).first()
            if previous in {self.Status.INVOICED, self.Status.VOIDED}:
                raise ValidationError("Invoiced or voided charges are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Billing charges are retained; void an unbilled charge with a reason.")

    def __str__(self):
        return f"{self.description} × {self.quantity} — {self.line_total} {self.currency_code}"


class InvoicePayment(models.Model):
    """Immutable receipt for a staff-recorded counter or insurer settlement."""

    invoice = models.ForeignKey(
        Invoice, on_delete=models.PROTECT, related_name="payments"
    )
    amount = models.DecimalField(
        max_digits=10, decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    payment_method = models.CharField(
        max_length=50, choices=Invoice.PAYMENT_METHOD_CHOICES
    )
    reference = models.CharField(max_length=100, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_invoice_payments_received",
    )
    received_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ("received_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=Decimal("0.00")),
                name="invoice_payment_amount_positive",
            )
        ]
        indexes = [
            models.Index(
                fields=("invoice", "received_at"),
                name="invoice_payment_date_idx",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.pk and InvoicePayment.objects.filter(pk=self.pk).exists():
            raise ValidationError("Payment receipts are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Payment receipts are immutable and cannot be deleted.")

    def __str__(self):
        return f"Receipt #{self.pk} — Invoice #{self.invoice_id} — {self.amount}"


def generate_lab_accession():
    """Generate a non-semantic unique accession for a synthetic lab workflow."""
    return f"LAB-{uuid.uuid4().hex[:12].upper()}"


class LabTestCatalog(models.Model):
    """Administrative catalogue of laboratory test definitions."""

    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=140)
    specimen_type = models.CharField(max_length=80)
    result_unit = models.CharField(max_length=40, blank=True)
    reference_range = models.CharField(
        max_length=160, blank=True,
        help_text="Informational text configured by the laboratory; not a clinical interpretation.",
    )
    instructions = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("name",)
        indexes = [
            models.Index(fields=("is_active", "name"), name="lab_test_active_name_idx"),
        ]

    def __str__(self):
        return f"{self.code} — {self.name}"


class LabOrder(models.Model):
    class Status(models.TextChoices):
        ORDERED = "Ordered", "Ordered"
        IN_PROGRESS = "In progress", "In progress"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="lab_orders"
    )
    encounter = models.ForeignKey(
        ClinicalEncounter, null=True, blank=True, on_delete=models.PROTECT,
        related_name="lab_orders",
    )
    ordering_doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="lab_orders"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ORDERED, db_index=True
    )
    clinical_notes = models.TextField(blank=True)
    ordered_at = models.DateTimeField(default=timezone.now, db_index=True)
    ordered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_lab_orders_created",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-ordered_at", "-pk")
        indexes = [
            models.Index(fields=("status", "ordered_at"), name="lab_order_status_date_idx"),
            models.Index(fields=("patient", "ordered_at"), name="lab_order_patient_date_idx"),
        ]
        permissions = [
            ("cancel_laborder", "Can cancel eligible laboratory orders"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot receive new laboratory orders."
        if self.encounter_id:
            if self.encounter.patient_id != self.patient_id:
                errors["encounter"] = "The encounter belongs to a different patient."
            if self.encounter.doctor_id != self.ordering_doctor_id:
                errors["ordering_doctor"] = "The ordering doctor must match the selected encounter."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Lab order #{self.pk} — {self.patient}"


class LabOrderItem(models.Model):
    class Status(models.TextChoices):
        ORDERED = "Ordered", "Ordered"
        COLLECTED = "Collected", "Collected"
        IN_PROGRESS = "In progress", "In progress"
        RESULTED = "Resulted", "Resulted"
        VERIFIED = "Verified", "Verified"
        CANCELLED = "Cancelled", "Cancelled"

    order = models.ForeignKey(
        LabOrder, on_delete=models.PROTECT, related_name="items"
    )
    test = models.ForeignKey(
        LabTestCatalog, on_delete=models.PROTECT, related_name="order_items"
    )
    accession_number = models.CharField(
        max_length=24, unique=True, default=generate_lab_accession, editable=False
    )
    specimen_type = models.CharField(max_length=80)
    result_unit = models.CharField(max_length=40, blank=True)
    reference_range_snapshot = models.CharField(max_length=160, blank=True)
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.ORDERED, db_index=True
    )
    collected_at = models.DateTimeField(null=True, blank=True)
    collected_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_lab_samples_collected",
    )
    resulted_at = models.DateTimeField(null=True, blank=True)
    resulted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_lab_results_entered",
    )
    result_value = models.TextField(blank=True)
    result_notes = models.TextField(blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="hims_lab_results_verified",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("created_at", "pk")
        indexes = [
            models.Index(fields=("status", "created_at"), name="lab_item_status_date_idx"),
            models.Index(fields=("order", "status"), name="lab_item_order_status_idx"),
        ]
        permissions = [
            ("verify_laborderitem", "Can independently verify laboratory results"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(status="Ordered", collected_at__isnull=True, collected_by__isnull=True)
                    | Q(status__in=("Collected", "In progress", "Resulted", "Verified", "Cancelled"))
                ),
                name="lab_item_collection_state_ok",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status__in=("Ordered", "Collected", "In progress", "Cancelled"), resulted_at__isnull=True, resulted_by__isnull=True)
                    | Q(status__in=("Resulted", "Verified"), resulted_at__isnull=False, resulted_by__isnull=False)
                ),
                name="lab_item_result_state_ok",
            ),
            models.CheckConstraint(
                condition=(
                    Q(status="Verified", verified_at__isnull=False, verified_by__isnull=False)
                    | Q(status__in=("Ordered", "Collected", "In progress", "Resulted", "Cancelled"), verified_at__isnull=True, verified_by__isnull=True)
                ),
                name="lab_item_verification_state_ok",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.test_id and self.order_id and self.order.status == LabOrder.Status.CANCELLED:
            errors["order"] = "Items cannot be modified on a cancelled laboratory order."
        if self.status in {
            self.Status.COLLECTED, self.Status.IN_PROGRESS, self.Status.RESULTED, self.Status.VERIFIED
        } and (not self.collected_at or not self.collected_by_id):
            errors["collected_at"] = "A collected sample must record who collected it and when."
        if self.status in {self.Status.RESULTED, self.Status.VERIFIED}:
            if not self.result_value.strip() or not self.resulted_at or not self.resulted_by_id:
                errors["result_value"] = "A result value, author and timestamp are required."
        if self.status == self.Status.VERIFIED:
            if not self.verified_at or not self.verified_by_id:
                errors["verified_at"] = "A verified result must record who verified it and when."
        elif self.verified_at or self.verified_by_id:
            errors["verified_at"] = "Verification metadata is only permitted for verified results."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = LabOrderItem.objects.filter(pk=self.pk).values(
                "status", "result_value", "result_notes", "resulted_at", "resulted_by_id"
            ).first()
            if previous and previous["status"] == self.Status.VERIFIED:
                raise ValidationError(
                    "Verified laboratory results are immutable; use a reviewed correction workflow."
                )
            if previous and previous["status"] == self.Status.RESULTED:
                result_fields = ("result_value", "result_notes", "resulted_at", "resulted_by_id")
                changed_result = any(
                    previous[field] != getattr(self, field)
                    for field in result_fields
                )
                if changed_result:
                    raise ValidationError(
                        "Submitted laboratory results are locked; use a reviewed correction workflow."
                    )
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Laboratory order items are retained and cannot be deleted.")

    def __str__(self):
        return f"{self.accession_number} — {self.test.name}"


class Medication(models.Model):
    """Medication catalogue. This is not a clinical decision-support database."""

    medication_code = models.CharField(max_length=40, unique=True)
    generic_name = models.CharField(max_length=160)
    brand_name = models.CharField(max_length=160, blank=True)
    strength = models.CharField(max_length=80, help_text="Catalogue strength as printed by the manufacturer.")
    dosage_form = models.CharField(max_length=80, help_text="For example: tablet, capsule, vial, or solution.")
    default_route = models.CharField(max_length=80, help_text="A descriptive route; prescriber confirms each order.")
    dispensing_unit = models.CharField(max_length=40, help_text="Stock unit, such as tablet, vial, or bottle.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("generic_name", "strength", "brand_name")
        indexes = [
            models.Index(fields=("is_active", "generic_name"), name="med_active_name_idx"),
        ]

    def __str__(self):
        label = f"{self.generic_name} {self.strength}"
        return f"{label} ({self.medication_code})"


class MedicationBatch(models.Model):
    """Traceable drug batch; stock changes only through the pharmacy service."""

    medication = models.ForeignKey(
        Medication, on_delete=models.PROTECT, related_name="batches"
    )
    lot_code = models.CharField(max_length=64)
    expiry_date = models.DateField(null=True, blank=True)
    quantity_on_hand = models.PositiveIntegerField(default=0)
    storage_location = models.CharField(max_length=120, blank=True)
    received_at = models.DateTimeField(default=timezone.now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("expiry_date", "lot_code")
        constraints = [
            models.UniqueConstraint(
                fields=("medication", "lot_code"), name="pharm_batch_unique"
            ),
            models.CheckConstraint(
                condition=Q(quantity_on_hand__gte=0), name="pharm_batch_qty_nonneg"
            ),
        ]
        indexes = [
            models.Index(
                fields=("expiry_date", "quantity_on_hand"),
                name="pharm_batch_expiry_idx",
            ),
        ]

    def __str__(self):
        return f"{self.medication.medication_code} · {self.lot_code}"


class MedicationPrescription(models.Model):
    class Status(models.TextChoices):
        DRAFT = "Draft", "Draft"
        SIGNED = "Signed", "Signed"
        CANCELLED = "Cancelled", "Cancelled"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="medication_prescriptions"
    )
    encounter = models.ForeignKey(
        ClinicalEncounter, on_delete=models.PROTECT, null=True, blank=True,
        related_name="medication_prescriptions",
    )
    prescriber = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="medication_prescriptions"
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_medication_prescriptions_created",
    )
    signed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_medication_prescriptions_signed",
    )
    signed_at = models.DateTimeField(null=True, blank=True)
    allergy_review_note = models.TextField(blank=True)
    allergy_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_medication_allergy_reviews",
    )
    allergy_reviewed_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_medication_prescriptions_cancelled",
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [
            models.Index(fields=("patient", "created_at"), name="med_rx_patient_date_idx"),
            models.Index(fields=("status", "created_at"), name="med_rx_status_date_idx"),
        ]
        permissions = [
            ("sign_medicationprescription", "Can sign medication prescriptions"),
            ("cancel_medicationprescription", "Can cancel medication prescriptions"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot receive new prescriptions."
        if self.encounter_id and self.patient_id:
            if self.encounter.patient_id != self.patient_id:
                errors["encounter"] = "The encounter must belong to the selected patient."
        if self.status == self.Status.SIGNED and not (
            self.signed_by_id and self.signed_at and self.allergy_reviewed_by_id
            and self.allergy_reviewed_at and self.allergy_review_note.strip()
        ):
            errors["status"] = "A signed prescription requires attributed allergy review and signature."
        if self.status == self.Status.CANCELLED and not (
            self.cancelled_by_id and self.cancelled_at and self.cancellation_reason.strip()
        ):
            errors["status"] = "A cancelled prescription requires an actor, time, and reason."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Prescription #{self.pk} — {self.patient}"


class MedicationPrescriptionItem(models.Model):
    prescription = models.ForeignKey(
        MedicationPrescription, on_delete=models.PROTECT, related_name="items"
    )
    medication = models.ForeignKey(
        Medication, on_delete=models.PROTECT, related_name="prescription_items"
    )
    dose_text = models.CharField(max_length=120)
    route = models.CharField(max_length=80)
    frequency_text = models.CharField(max_length=120)
    duration_days = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(365)]
    )
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    instructions = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("pk",)
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="med_rx_item_qty_positive"
            ),
            models.CheckConstraint(
                condition=Q(duration_days__gte=1) & Q(duration_days__lte=365),
                name="med_rx_item_days_range",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.prescription_id and self.prescription.status != MedicationPrescription.Status.DRAFT:
            errors["prescription"] = "Items can only be added while the prescription is a draft."
        if self.medication_id and not self.medication.is_active:
            errors["medication"] = "Inactive catalogue entries cannot be prescribed."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.medication} — prescription #{self.prescription_id}"


class MedicationStockMovement(models.Model):
    class MovementType(models.TextChoices):
        RECEIPT = "Receipt", "Receipt"
        DISPENSE = "Dispense", "Dispense"
        ADJUSTMENT_IN = "Adjustment in", "Adjustment in"
        ADJUSTMENT_OUT = "Adjustment out", "Adjustment out"

    batch = models.ForeignKey(
        MedicationBatch, on_delete=models.PROTECT, related_name="movements"
    )
    movement_type = models.CharField(max_length=16, choices=MovementType.choices)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    prescription_item = models.ForeignKey(
        MedicationPrescriptionItem, on_delete=models.PROTECT,
        null=True, blank=True, related_name="dispense_movements",
    )
    reference = models.CharField(max_length=100, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_medication_stock_movements",
    )
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("-occurred_at", "-pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1), name="pharm_move_qty_positive"
            ),
        ]
        indexes = [
            models.Index(
                fields=("batch", "occurred_at"), name="pharm_move_batch_date_idx"
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.movement_type == self.MovementType.DISPENSE and not self.prescription_item_id:
            errors["prescription_item"] = "A dispense movement must reference a prescription item."
        if self.movement_type != self.MovementType.DISPENSE and self.prescription_item_id:
            errors["prescription_item"] = "Only dispense movements may reference a prescription item."
        if self.movement_type in {
            self.MovementType.ADJUSTMENT_IN, self.MovementType.ADJUSTMENT_OUT,
        } and not self.notes.strip():
            errors["notes"] = "Explain every manual stock adjustment."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Medication stock movements are append-only.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Medication stock movements cannot be deleted.")

    def __str__(self):
        return f"{self.movement_type} · {self.batch} · {self.quantity}"


class MedicationAdministration(models.Model):
    class Status(models.TextChoices):
        GIVEN = "Given", "Given"
        REFUSED = "Refused", "Refused"
        WITHHELD = "Withheld", "Withheld"
        OMITTED = "Omitted", "Omitted"

    prescription_item = models.ForeignKey(
        MedicationPrescriptionItem, on_delete=models.PROTECT,
        related_name="administrations",
    )
    admission = models.ForeignKey(
        Admission, on_delete=models.PROTECT, null=True, blank=True,
        related_name="medication_administrations",
    )
    scheduled_for = models.DateTimeField(null=True, blank=True)
    administered_at = models.DateTimeField(default=timezone.now, db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices)
    dose_administered = models.CharField(max_length=120, blank=True)
    route = models.CharField(max_length=80, blank=True)
    units_administered = models.PositiveIntegerField(
        default=0,
        help_text="Stock units consumed, not a clinical dose conversion.",
    )
    reason = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_medication_administrations_recorded",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-administered_at", "-pk")
        indexes = [
            models.Index(
                fields=("prescription_item", "administered_at"),
                name="med_admin_item_date_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(units_administered__gte=0),
                name="med_admin_units_nonneg",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.prescription_item_id:
            prescription = self.prescription_item.prescription
            if prescription.status != MedicationPrescription.Status.SIGNED:
                errors["prescription_item"] = "Only signed prescriptions may be administered."
            if self.admission_id and self.admission.patient_id != prescription.patient_id:
                errors["admission"] = "The admission must belong to the prescribed patient."
            if self.admission_id and self.admission.status != Admission.Status.ADMITTED:
                errors["admission"] = "Medication administration requires an active admission."
        if self.status == self.Status.GIVEN:
            if not self.dose_administered.strip() or not self.route.strip():
                errors["dose_administered"] = "Record the administered dose and route."
            if self.units_administered < 1:
                errors["units_administered"] = "Record at least one stock unit for a given dose."
        else:
            if not self.reason.strip():
                errors["reason"] = "Record why the dose was refused, withheld, or omitted."
            if self.units_administered != 0:
                errors["units_administered"] = "A dose not given cannot consume stock units."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Medication administration records are append-only.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Medication administration records cannot be deleted.")

    def __str__(self):
        return f"{self.status} · prescription item #{self.prescription_item_id}"



class PatientPortalAccount(models.Model):
    """A single, staff-verified portal identity linked to one patient."""

    class VerificationMethod(models.TextChoices):
        IN_PERSON = "In person identity check", "In-person identity check"
        VERIFIED_CONTACT = "Existing verified contact", "Existing verified contact"
        AUTHORIZED_GUARDIAN = "Authorized guardian", "Authorized guardian"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_patient_portal_access",
    )
    patient = models.OneToOneField(
        Patient, on_delete=models.PROTECT, related_name="portal_account"
    )
    verification_method = models.CharField(
        max_length=40, choices=VerificationMethod.choices
    )
    verification_note = models.TextField(
        help_text="Staff attestation only; do not enter identity document numbers or copies."
    )
    identity_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_portal_identities_verified",
    )
    identity_verified_at = models.DateTimeField(default=timezone.now)
    consent_at = models.DateTimeField()
    is_enabled = models.BooleanField(default=True)
    disabled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_patient_portal_accounts_disabled",
    )
    disabled_at = models.DateTimeField(null=True, blank=True)
    disable_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        permissions = [
            ("manage_patientportalaccount", "Can provision and disable patient portal accounts"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.user_id and self.user.is_staff:
            errors["user"] = "Staff accounts cannot be used as patient portal identities."
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot be linked to the portal."
        if self.identity_verified_by_id and not self.identity_verified_by.is_staff:
            errors["identity_verified_by"] = "Identity verification must be recorded by an authorized staff account."
        if not self.verification_note.strip():
            errors["verification_note"] = "Record the method and outcome of identity verification."
        if self.consent_at and self.consent_at > timezone.now():
            errors["consent_at"] = "Consent time cannot be in the future."
        if self.is_enabled and not (
            self.identity_verified_by_id and self.identity_verified_at and self.consent_at
        ):
            errors["is_enabled"] = "An enabled portal account requires verified identity and recorded consent."
        if not self.is_enabled and not (
            self.disabled_by_id and self.disabled_at and self.disable_reason.strip()
        ):
            errors["is_enabled"] = "Disabled portal accounts require an attributed actor, timestamp, and reason."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Portal access for {self.patient.health_id}"


class PortalAppointmentRequest(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "Requested", "Requested"
        ACCEPTED = "Accepted", "Accepted"
        DECLINED = "Declined", "Declined"
        CANCELLED = "Cancelled", "Cancelled"

    account = models.ForeignKey(
        PatientPortalAccount, on_delete=models.PROTECT,
        related_name="appointment_requests",
    )
    requested_doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, null=True, blank=True,
        related_name="portal_appointment_requests",
    )
    requested_for = models.DateTimeField()
    reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.REQUESTED, db_index=True
    )
    appointment = models.OneToOneField(
        Appointment, on_delete=models.PROTECT, null=True, blank=True,
        related_name="portal_request",
    )
    requested_at = models.DateTimeField(default=timezone.now, db_index=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_portal_requests_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)

    class Meta:
        ordering = ("-requested_at", "-pk")
        indexes = [
            models.Index(fields=("status", "requested_for"), name="portal_req_status_date_idx"),
            models.Index(fields=("account", "requested_at"), name="portal_req_account_date_idx"),
        ]
        permissions = [
            ("review_portalappointmentrequest", "Can accept or decline portal appointment requests"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.account_id and not self.account.is_enabled:
            errors["account"] = "Disabled portal accounts cannot submit appointment requests."
        if self.requested_doctor_id and not self.requested_doctor.is_available:
            errors["requested_doctor"] = "The selected doctor is not currently available."
        if self.appointment_id and self.appointment.patient_id != self.account.patient_id:
            errors["appointment"] = "The accepted appointment must belong to the portal patient."
        if self.status == self.Status.ACCEPTED and not (
            self.appointment_id and self.reviewed_by_id and self.reviewed_at
        ):
            errors["status"] = "An accepted request must link to a staff-created appointment and reviewer."
        if self.status == self.Status.DECLINED and not (
            self.reviewed_by_id and self.reviewed_at and self.decision_note.strip()
        ):
            errors["status"] = "A declined request requires an attributed reviewer and explanation."
        if self.status == self.Status.CANCELLED and not self.decision_note.strip():
            errors["decision_note"] = "Record why the request was cancelled."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"Portal appointment request #{self.pk} · {self.account.patient.health_id}"


def generate_imaging_accession():
    """Generate a non-semantic local accession, not a PACS accession."""
    return f"IMG-{uuid.uuid4().hex[:16].upper()}"


class ImagingOrder(models.Model):
    class Modality(models.TextChoices):
        XRAY = "X-ray", "X-ray"
        CT = "CT", "CT"
        MRI = "MRI", "MRI"
        ULTRASOUND = "Ultrasound", "Ultrasound"
        MAMMOGRAPHY = "Mammography", "Mammography"
        FLUOROSCOPY = "Fluoroscopy", "Fluoroscopy"
        NUCLEAR = "Nuclear medicine", "Nuclear medicine"
        PET_CT = "PET/CT", "PET/CT"

    class Priority(models.TextChoices):
        ROUTINE = "Routine", "Routine"
        URGENT = "Urgent", "Urgent"
        STAT = "STAT", "STAT"

    class Status(models.TextChoices):
        ORDERED = "Ordered", "Ordered"
        SCHEDULED = "Scheduled", "Scheduled"
        IN_PROGRESS = "In progress", "In progress"
        PERFORMED = "Performed", "Performed"
        REPORTED = "Reported", "Reported"
        CANCELLED = "Cancelled", "Cancelled"

    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="imaging_orders")
    encounter = models.ForeignKey(
        ClinicalEncounter, on_delete=models.PROTECT, null=True, blank=True,
        related_name="imaging_orders",
    )
    ordering_doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT, related_name="imaging_orders")
    accession_number = models.CharField(max_length=24, unique=True, default=generate_imaging_accession, editable=False)
    modality = models.CharField(max_length=24, choices=Modality.choices)
    body_site = models.CharField(max_length=120)
    procedure_name = models.CharField(max_length=180)
    clinical_indication = models.TextField()
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.ROUTINE)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ORDERED, db_index=True)
    requested_at = models.DateTimeField(default=timezone.now, db_index=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_imaging_orders_requested",
    )
    scheduled_for = models.DateTimeField(null=True, blank=True)
    scheduled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_imaging_orders_scheduled",
    )
    started_at = models.DateTimeField(null=True, blank=True)
    started_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_imaging_orders_started",
    )
    performed_at = models.DateTimeField(null=True, blank=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_imaging_orders_performed",
    )
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_imaging_orders_cancelled",
    )
    cancellation_reason = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-requested_at", "-pk")
        indexes = [
            models.Index(fields=("status", "requested_at"), name="img_order_status_date_idx"),
            models.Index(fields=("patient", "requested_at"), name="img_order_pat_date_idx"),
        ]
        permissions = [
            ("cancel_imagingorder", "Can cancel eligible imaging orders"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patients cannot receive new imaging orders."
        if self.encounter_id:
            if self.encounter.patient_id != self.patient_id:
                errors["encounter"] = "The encounter belongs to a different patient."
            if self.encounter.status != ClinicalEncounter.Status.SIGNED:
                errors["encounter"] = "Imaging orders may only link to a signed encounter."
            if self.encounter.doctor_id != self.ordering_doctor_id:
                errors["ordering_doctor"] = "The ordering doctor must match the selected encounter."
        if self.status in {self.Status.SCHEDULED, self.Status.IN_PROGRESS, self.Status.PERFORMED, self.Status.REPORTED}:
            if not self.scheduled_for or not self.scheduled_by_id:
                errors["scheduled_for"] = "A scheduled study must record its time and scheduler."
        if self.status in {self.Status.IN_PROGRESS, self.Status.PERFORMED, self.Status.REPORTED}:
            if not self.started_at or not self.started_by_id:
                errors["started_at"] = "A study in progress must record who started it and when."
        if self.status in {self.Status.PERFORMED, self.Status.REPORTED}:
            if not self.performed_at or not self.performed_by_id:
                errors["performed_at"] = "A performed study must record who performed it and when."
        if self.status == self.Status.REPORTED:
            if not self.pk or not ImagingReport.objects.filter(
                order_id=self.pk, status=ImagingReport.Status.VERIFIED
            ).exists():
                errors["status"] = "An order can only be reported after independent report verification."
        if self.status == self.Status.CANCELLED:
            if not (self.cancelled_at and self.cancelled_by_id and self.cancellation_reason.strip()):
                errors["cancellation_reason"] = "Cancellation requires an actor, timestamp and reason."
        elif self.cancelled_at or self.cancelled_by_id or self.cancellation_reason:
            errors["cancellation_reason"] = "Cancellation details are only allowed on cancelled orders."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous_status = ImagingOrder.objects.filter(pk=self.pk).values_list("status", flat=True).first()
            if previous_status is not None and previous_status != self.status and not getattr(self, "_allow_status_transition", False):
                raise ValidationError("Imaging order status must change through the workflow service.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.accession_number} · {self.procedure_name}"


class ImagingReport(models.Model):
    class Status(models.TextChoices):
        DRAFT = "Draft", "Draft"
        SUBMITTED = "Submitted", "Awaiting verification"
        VERIFIED = "Verified", "Verified"

    order = models.OneToOneField(ImagingOrder, on_delete=models.PROTECT, related_name="report")
    technique = models.TextField(blank=True)
    findings = models.TextField()
    impression = models.TextField()
    recommendations = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    authored_at = models.DateTimeField(default=timezone.now)
    authored_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_imaging_reports_authored",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_imaging_reports_submitted",
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_imaging_reports_verified",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-authored_at", "-pk")
        indexes = [models.Index(fields=("status", "authored_at"), name="img_report_status_idx")]
        permissions = [
            ("verify_imagingreport", "Can independently verify imaging reports"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.order_id and self.order.status not in {ImagingOrder.Status.PERFORMED, ImagingOrder.Status.REPORTED}:
            errors["order"] = "A report can only be created for a performed imaging study."
        if self.status in {self.Status.SUBMITTED, self.Status.VERIFIED}:
            if not (self.findings.strip() and self.impression.strip()):
                errors["findings"] = "Submitted reports require findings and an impression."
            if not (self.submitted_by_id and self.submitted_at):
                errors["submitted_at"] = "A submitted report must record its author and submission time."
        elif self.submitted_by_id or self.submitted_at:
            errors["submitted_at"] = "Submission metadata is only allowed after submission."
        if self.status == self.Status.VERIFIED:
            if not self.verified_by_id or not self.verified_at:
                errors["verified_at"] = "A verified report must record who verified it and when."
            if self.verified_by_id and self.submitted_by_id == self.verified_by_id:
                errors["verified_by"] = "The verifier must be different from the report author."
        elif self.verified_by_id or self.verified_at:
            errors["verified_at"] = "Verification metadata is only allowed for verified reports."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = ImagingReport.objects.filter(pk=self.pk).values(
                "status", "technique", "findings", "impression", "recommendations",
                "authored_at", "authored_by_id", "submitted_at", "submitted_by_id",
            ).first()
            if previous:
                if previous["status"] == self.Status.VERIFIED:
                    raise ValidationError("Verified imaging reports are immutable.")
                if previous["status"] == self.Status.SUBMITTED:
                    protected = (
                        "technique", "findings", "impression", "recommendations",
                        "authored_at", "authored_by_id", "submitted_at", "submitted_by_id",
                    )
                    if any(previous[field] != getattr(self, field) for field in protected):
                        raise ValidationError("Submitted reports are locked pending independent verification.")
                if previous["status"] != self.status and not getattr(self, "_allow_status_transition", False):
                    raise ValidationError("Imaging report status must change through the workflow service.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Imaging reports are retained and cannot be deleted.")

    def __str__(self):
        return f"Report for {self.order.accession_number} ({self.status})"


class StaffFacilityScope(models.Model):
    """Explicit branch-wide, department-scoped, or global staff patient access."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_facility_scopes",
    )
    branch = models.ForeignKey(
        FacilityBranch, on_delete=models.PROTECT, null=True, blank=True,
        related_name="staff_scopes",
    )
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, null=True, blank=True,
        related_name="staff_scopes",
    )
    is_global = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_facility_scopes_granted",
    )
    granted_at = models.DateTimeField(default=timezone.now)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_facility_scopes_revoked",
    )
    revoked_at = models.DateTimeField(null=True, blank=True)
    revocation_reason = models.TextField(blank=True)

    class Meta:
        ordering = ("user__username", "branch__code", "department__name")
        constraints = [
            models.UniqueConstraint(
                fields=("user",), condition=Q(is_global=True),
                name="staff_scope_global_uniq",
            ),
            models.UniqueConstraint(
                fields=("user", "branch"),
                condition=Q(is_global=False, department__isnull=True),
                name="staff_scope_branch_uniq",
            ),
            models.UniqueConstraint(
                fields=("user", "branch", "department"),
                condition=Q(is_global=False, department__isnull=False),
                name="staff_scope_dept_uniq",
            ),
        ]
        permissions = [
            ("manage_stafffacilityscope", "Can grant and revoke staff facility scopes"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if not self.user_id or not self.user.is_staff or not self.user.is_active:
            errors["user"] = "Facility scopes can only be assigned to active staff accounts."
        if self.is_global and (self.branch_id or self.department_id):
            errors["is_global"] = "A global scope cannot also specify a branch or department."
        if not self.is_global and not self.branch_id:
            errors["branch"] = "A branch is required unless this is an explicitly global scope."
        if self.department_id and self.department.branch_id != self.branch_id:
            errors["department"] = "The department must belong to the selected branch."
        if self.is_active and (self.revoked_by_id or self.revoked_at or self.revocation_reason):
            errors["is_active"] = "Active scopes cannot have revocation details."
        if not self.is_active and not (
            self.revoked_by_id and self.revoked_at and self.revocation_reason.strip()
        ):
            errors["is_active"] = "Revoked scopes require an actor, timestamp and reason."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        if self.is_global:
            scope = "all branches and departments"
        elif self.department_id:
            scope = f"{self.branch.code} / {self.department.name}"
        else:
            scope = f"{self.branch.code} / all departments"
        return f"{self.user} · {scope}"


def generate_emergency_visit_number():
    return f"ED-{uuid.uuid4().hex[:16].upper()}"


class EmergencyVisit(models.Model):
    class ArrivalMode(models.TextChoices):
        WALK_IN = "Walk-in", "Walk-in"
        AMBULANCE = "Ambulance", "Ambulance"
        POLICE = "Police", "Police"
        TRANSFER = "Inter-facility transfer", "Inter-facility transfer"
        OTHER = "Other", "Other"

    class Status(models.TextChoices):
        ARRIVED = "Arrived", "Arrived"
        TRIAGED = "Triaged", "Triaged"
        WAITING = "Waiting", "Waiting"
        IN_TREATMENT = "In treatment", "In treatment"
        ADMITTED = "Admitted", "Admitted"
        DISCHARGED = "Discharged", "Discharged"
        TRANSFERRED = "Transferred", "Transferred"
        LEFT_WITHOUT_BEING_SEEN = "Left without being seen", "Left without being seen"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="emergency_visits"
    )
    visit_number = models.CharField(
        max_length=24, unique=True, default=generate_emergency_visit_number, editable=False
    )
    arrival_at = models.DateTimeField(default=timezone.now, db_index=True)
    arrival_mode = models.CharField(max_length=32, choices=ArrivalMode.choices)
    presenting_complaint = models.TextField()
    status = models.CharField(
        max_length=32, choices=Status.choices, default=Status.ARRIVED, db_index=True
    )
    assigned_doctor = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, null=True, blank=True,
        related_name="emergency_visits",
    )
    admission = models.ForeignKey(
        Admission, on_delete=models.PROTECT, null=True, blank=True,
        related_name="emergency_visits",
    )
    disposition_note = models.TextField(blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_emergency_visits_closed",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_emergency_visits_created",
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("status", "arrival_at", "pk")
        indexes = [
            models.Index(fields=("status", "arrival_at"), name="ed_visit_status_time_idx"),
            models.Index(fields=("patient", "arrival_at"), name="ed_visit_patient_time_idx"),
        ]
        permissions = [
            ("transition_emergencyvisit", "Can transition an emergency visit"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot be used for a new emergency visit."
        if self.admission_id and self.admission.patient_id != self.patient_id:
            errors["admission"] = "The admission must belong to this emergency patient."
        if self.status == self.Status.ADMITTED and not self.admission_id:
            errors["admission"] = "An admitted emergency visit must link to an inpatient admission."
        terminal = {
            self.Status.ADMITTED, self.Status.DISCHARGED, self.Status.TRANSFERRED,
            self.Status.LEFT_WITHOUT_BEING_SEEN,
        }
        if self.status in terminal and not (
            self.closed_at and self.closed_by_id and self.disposition_note.strip()
        ):
            errors["disposition_note"] = "A closed emergency visit requires an attributed disposition note."
        if self.status not in terminal and (self.closed_at or self.closed_by_id):
            errors["closed_at"] = "Closure metadata is only valid for a terminal emergency status."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous_status = EmergencyVisit.objects.filter(pk=self.pk).values_list(
                "status", flat=True
            ).first()
            if (
                previous_status is not None and previous_status != self.status
                and not getattr(self, "_allow_status_transition", False)
            ):
                raise ValidationError("Emergency visit status must change through the workflow service.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.visit_number} · {self.patient.health_id}"


class EmergencyTriageAssessment(models.Model):
    class Acuity(models.TextChoices):
        RESUSCITATION = "Resuscitation", "Resuscitation"
        EMERGENT = "Emergent", "Emergent"
        URGENT = "Urgent", "Urgent"
        LESS_URGENT = "Less urgent", "Less urgent"
        NON_URGENT = "Non-urgent", "Non-urgent"

    visit = models.ForeignKey(
        EmergencyVisit, on_delete=models.PROTECT, related_name="triage_assessments"
    )
    acuity = models.CharField(max_length=20, choices=Acuity.choices)
    assessed_at = models.DateTimeField(default=timezone.now, db_index=True)
    assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_emergency_triage_assessments",
    )
    presenting_details = models.TextField()
    temperature_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    heart_rate_bpm = models.PositiveSmallIntegerField(null=True, blank=True)
    respiratory_rate_bpm = models.PositiveSmallIntegerField(null=True, blank=True)
    systolic_bp_mmhg = models.PositiveSmallIntegerField(null=True, blank=True)
    diastolic_bp_mmhg = models.PositiveSmallIntegerField(null=True, blank=True)
    oxygen_saturation_pct = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    pain_score = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ("-assessed_at", "-pk")
        indexes = [
            models.Index(fields=("visit", "assessed_at"), name="ed_triage_visit_time_idx"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.pain_score is not None and self.pain_score > 10:
            errors["pain_score"] = "Pain score must be between 0 and 10."
        if self.oxygen_saturation_pct is not None and self.oxygen_saturation_pct > 100:
            errors["oxygen_saturation_pct"] = "Oxygen saturation must not exceed 100%."
        if self.temperature_c is not None and not (25 <= self.temperature_c <= 45):
            errors["temperature_c"] = "Temperature is outside the permitted data-entry range."
        if (self.systolic_bp_mmhg is None) != (self.diastolic_bp_mmhg is None):
            errors["systolic_bp_mmhg"] = "Enter both systolic and diastolic blood pressure or neither."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Emergency triage assessments are append-only.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Emergency triage assessments are retained and cannot be deleted.")

    def __str__(self):
        return f"{self.visit.visit_number} · {self.acuity}"



class ICUFlowSheetEntry(models.Model):
    """Immutable, staff-entered critical-care chart item for an active ICU admission."""

    class Parameter(models.TextChoices):
        HEART_RATE = "Heart rate", "Heart rate"
        RESPIRATORY_RATE = "Respiratory rate", "Respiratory rate"
        SYSTOLIC_BP = "Systolic blood pressure", "Systolic blood pressure"
        DIASTOLIC_BP = "Diastolic blood pressure", "Diastolic blood pressure"
        OXYGEN_SATURATION = "Oxygen saturation", "Oxygen saturation"
        TEMPERATURE = "Temperature", "Temperature"
        GCS = "Glasgow Coma Scale", "Glasgow Coma Scale"
        URINE_OUTPUT = "Urine output", "Urine output"
        FLUID_INTAKE = "Fluid intake", "Fluid intake"
        FLUID_OUTPUT = "Fluid output", "Fluid output"
        RESPIRATORY_SUPPORT = "Respiratory support", "Respiratory support"
        VENTILATOR_SETTING = "Ventilator setting", "Ventilator setting"
        OTHER = "Other", "Other observation"

    admission = models.ForeignKey(
        Admission, on_delete=models.PROTECT, related_name="icu_flowsheet_entries"
    )
    parameter = models.CharField(max_length=32, choices=Parameter.choices)
    numeric_value = models.DecimalField(
        max_digits=12, decimal_places=3, null=True, blank=True,
    )
    text_value = models.CharField(max_length=180, blank=True)
    unit = models.CharField(max_length=24, blank=True)
    note = models.TextField(blank=True)
    recorded_at = models.DateTimeField(default=timezone.now, db_index=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_icu_flowsheet_entries_recorded",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-recorded_at", "-pk")
        indexes = [
            models.Index(
                fields=("admission", "recorded_at"),
                name="icu_sheet_adm_time_idx",
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.admission_id:
            admission = self.admission
            if admission.status != Admission.Status.ADMITTED:
                errors["admission"] = "ICU flowsheet entries require an active admission."
            if admission.ward.ward_type != Ward.WardType.ICU:
                errors["admission"] = "The admission must be assigned to an ICU ward."
            if self.recorded_at and self.recorded_at < admission.admitted_at:
                errors["recorded_at"] = "The chart entry time cannot precede the admission."
            if (
                self.recorded_at and admission.discharged_at
                and self.recorded_at > admission.discharged_at
            ):
                errors["recorded_at"] = "The chart entry time cannot follow discharge."
        if self.numeric_value is None and not self.text_value.strip() and not self.note.strip():
            errors["numeric_value"] = "Enter a measured value, text value or note."
        if self.numeric_value is not None and not self.unit.strip():
            errors["unit"] = "Record the unit for a numeric measurement."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(
                "ICU flowsheet entries are immutable; append a new entry to correct a record."
            )
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("ICU flowsheet entries cannot be deleted.")

    def __str__(self):
        return f"{self.get_parameter_display()} · admission #{self.admission_id}"


class OperatingTheatre(models.Model):
    """A manually scheduled operating-room resource assigned to a facility."""

    branch = models.ForeignKey(
        FacilityBranch, on_delete=models.PROTECT, null=True, blank=True,
        related_name="operating_theatres",
    )
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, null=True, blank=True,
        related_name="operating_theatres",
    )
    name = models.CharField(max_length=120)
    location = models.CharField(max_length=180, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("branch__name", "name")
        constraints = [
            models.UniqueConstraint(
                fields=("branch", "name"),
                name="op_theatre_branch_nm_uniq",
            ),
        ]
        permissions = [
            ("manage_operatingtheatre", "Can manage operating theatre resources"),
        ]

    def clean(self):
        super().clean()
        if self.department_id and self.department.branch_id != self.branch_id:
            raise ValidationError({
                "department": "The theatre department must belong to its selected branch."
            })

    def __str__(self):
        return f"{self.name} ({self.branch.code if self.branch_id else 'Unassigned'})"


class SurgicalCase(models.Model):
    """Scheduling and staff-attested checklist record; not a clinical decision tool."""

    class Status(models.TextChoices):
        PLANNED = "Planned", "Planned"
        PREPARATION = "Preparation", "Pre-operative preparation"
        IN_THEATRE = "In Theatre", "In theatre"
        RECOVERY = "Recovery", "Recovery"
        COMPLETED = "Completed", "Completed"
        CANCELLED = "Cancelled", "Cancelled"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="surgical_cases"
    )
    theatre = models.ForeignKey(
        OperatingTheatre, on_delete=models.PROTECT, related_name="surgical_cases"
    )
    surgeon = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="surgical_cases_as_surgeon"
    )
    anaesthetist = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, null=True, blank=True,
        related_name="surgical_cases_as_anaesthetist",
    )
    planned_start = models.DateTimeField(db_index=True)
    planned_duration_minutes = models.PositiveSmallIntegerField(
        default=60,
        validators=[MinValueValidator(5), MaxValueValidator(720)],
    )
    procedure_name = models.CharField(max_length=180)
    clinical_indication = models.TextField()
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.PLANNED, db_index=True
    )
    patient_identity_confirmed = models.BooleanField(default=False)
    consent_record_reviewed = models.BooleanField(default=False)
    procedure_and_site_confirmed = models.BooleanField(default=False)
    anaesthesia_review_recorded = models.BooleanField(default=False)
    blood_plan_reviewed = models.BooleanField(default=False)
    checklist_reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_surgical_checklists_reviewed",
    )
    checklist_reviewed_at = models.DateTimeField(null=True, blank=True)
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    procedure_summary = models.TextField(blank=True)
    recovery_handover_note = models.TextField(blank=True)
    cancellation_reason = models.TextField(blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="hims_surgical_cases_completed",
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_surgical_cases_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("planned_start", "pk")
        indexes = [
            models.Index(fields=("theatre", "planned_start"), name="surg_theatre_start_idx"),
            models.Index(fields=("patient", "planned_start"), name="surg_patient_start_idx"),
            models.Index(fields=("status", "planned_start"), name="surg_status_start_idx"),
        ]

    @property
    def planned_end(self):
        return self.planned_start + timedelta(minutes=self.planned_duration_minutes)

    @property
    def checklist_complete(self):
        return all((
            self.patient_identity_confirmed,
            self.consent_record_reviewed,
            self.procedure_and_site_confirmed,
            self.anaesthesia_review_recorded,
            self.blood_plan_reviewed,
            self.checklist_reviewed_by_id,
            self.checklist_reviewed_at,
        ))

    def clean(self):
        super().clean()
        errors = {}
        if not self.procedure_name.strip():
            errors["procedure_name"] = "Record the planned procedure."
        if not self.clinical_indication.strip():
            errors["clinical_indication"] = "Record the clinician-entered indication."
        if self.patient_id and self.theatre_id and self.patient.branch_id and self.theatre.branch_id:
            if self.patient.branch_id != self.theatre.branch_id:
                errors["theatre"] = "The theatre must belong to the patient's assigned branch."
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "An inactive patient cannot be scheduled for surgery."
        if self.planned_start and self.theatre_id and self.planned_duration_minutes:
            active_statuses = (
                self.Status.PLANNED, self.Status.PREPARATION,
                self.Status.IN_THEATRE, self.Status.RECOVERY,
            )
            conflicts = SurgicalCase.objects.filter(
                theatre_id=self.theatre_id, status__in=active_statuses,
                planned_start__lt=self.planned_end,
            ).exclude(pk=self.pk)
            for existing in conflicts.only("planned_start", "planned_duration_minutes"):
                existing_end = existing.planned_start + timedelta(
                    minutes=existing.planned_duration_minutes
                )
                if self.planned_start < existing_end:
                    errors["planned_start"] = (
                        "This theatre already has a case in the selected time window."
                    )
                    break
        if self.status in {self.Status.IN_THEATRE, self.Status.RECOVERY, self.Status.COMPLETED}:
            if not self.checklist_complete:
                errors["status"] = "The five-item staff-attested pre-operative checklist must be reviewed before proceeding."
        if self.status in {self.Status.RECOVERY, self.Status.COMPLETED}:
            if not self.actual_start or not self.procedure_summary.strip():
                errors["procedure_summary"] = "Record the actual start and procedure summary before recovery."
        if self.status == self.Status.COMPLETED and not (
            self.actual_end and self.completed_by_id and self.completed_at
            and self.recovery_handover_note.strip()
        ):
            errors["recovery_handover_note"] = "Completion requires an attributed recovery handover and completion time."
        if self.status == self.Status.CANCELLED and not self.cancellation_reason.strip():
            errors["cancellation_reason"] = "Record why the planned case was cancelled."
        if self.actual_start and self.actual_end and self.actual_end < self.actual_start:
            errors["actual_end"] = "The actual end cannot precede the actual start."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = SurgicalCase.objects.filter(pk=self.pk).values_list(
                "status", flat=True
            ).first()
            if (
                previous is not None and previous != self.status
                and not getattr(self, "_allow_status_transition", False)
            ):
                raise ValidationError(
                    "Surgical case status must change through its workflow service."
                )
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.procedure_name} · {self.patient} · {self.planned_start:%Y-%m-%d %H:%M}"


class SurgicalCaseEvent(models.Model):
    surgical_case = models.ForeignKey(
        SurgicalCase, on_delete=models.PROTECT, related_name="events"
    )
    from_status = models.CharField(max_length=16, blank=True)
    to_status = models.CharField(max_length=16)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_surgical_case_events",
    )
    note = models.TextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("occurred_at", "pk")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Surgical case event history is append-only.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Surgical case event history cannot be deleted.")

    def __str__(self):
        return f"Surgical case #{self.surgical_case_id}: {self.from_status} → {self.to_status}"


class BloodProductUnit(models.Model):
    """One traceable blood-component unit; compatibility is never computed here."""

    class Component(models.TextChoices):
        RED_CELLS = "Red cells", "Packed red cells"
        PLATELETS = "Platelets", "Platelets"
        PLASMA = "Plasma", "Fresh frozen plasma"
        CRYOPRECIPITATE = "Cryoprecipitate", "Cryoprecipitate"
        WHOLE_BLOOD = "Whole blood", "Whole blood"
        OTHER = "Other", "Other component"

    class ABOGroup(models.TextChoices):
        A = "A", "A"
        B = "B", "B"
        AB = "AB", "AB"
        O_GROUP = "O", "O"
        UNKNOWN = "Unknown", "Not recorded"

    class RhType(models.TextChoices):
        POSITIVE = "Positive", "Positive"
        NEGATIVE = "Negative", "Negative"
        UNKNOWN = "Unknown", "Not recorded"

    class ScreeningStatus(models.TextChoices):
        PENDING = "Pending", "Pending"
        PASSED = "Passed", "Passed"
        FAILED = "Failed", "Failed"

    class Status(models.TextChoices):
        QUARANTINED = "Quarantined", "Quarantined"
        AVAILABLE = "Available", "Available"
        RESERVED = "Reserved", "Reserved"
        ISSUED = "Issued", "Issued"
        DISCARDED = "Discarded", "Discarded"
        EXPIRED = "Expired", "Expired"

    branch = models.ForeignKey(
        FacilityBranch, on_delete=models.PROTECT,
        related_name="blood_product_units",
    )
    department = models.ForeignKey(
        Department, on_delete=models.PROTECT, null=True, blank=True,
        related_name="blood_product_units",
    )
    unit_number = models.CharField(max_length=48, unique=True)
    component = models.CharField(max_length=24, choices=Component.choices)
    abo_group = models.CharField(max_length=8, choices=ABOGroup.choices, default=ABOGroup.UNKNOWN)
    rh_type = models.CharField(max_length=12, choices=RhType.choices, default=RhType.UNKNOWN)
    collected_at = models.DateField()
    expires_at = models.DateField()
    screening_status = models.CharField(
        max_length=12, choices=ScreeningStatus.choices,
        default=ScreeningStatus.PENDING,
    )
    screened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="hims_blood_units_screened",
    )
    screening_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="hims_blood_units_screening_verified",
    )
    screened_at = models.DateTimeField(null=True, blank=True)
    screening_verified_at = models.DateTimeField(null=True, blank=True)
    screening_note = models.TextField(blank=True)
    status = models.CharField(
        max_length=12, choices=Status.choices,
        default=Status.QUARANTINED, db_index=True,
    )
    storage_location = models.CharField(max_length=120, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_blood_units_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("expires_at", "unit_number")
        indexes = [
            models.Index(fields=("branch", "status", "expires_at"), name="blood_branch_status_exp_idx"),
            models.Index(fields=("component", "screening_status"), name="blood_component_screen_idx"),
        ]
        permissions = [
            ("manage_bloodproductunit", "Can manage blood-component inventory"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.department_id and self.department.branch_id != self.branch_id:
            errors["department"] = "The blood-bank department must belong to the selected branch."
        if self.collected_at and self.expires_at and self.expires_at <= self.collected_at:
            errors["expires_at"] = "Expiry date must be later than collection date."
        if self.status == self.Status.AVAILABLE:
            if self.screening_status != self.ScreeningStatus.PASSED:
                errors["status"] = "Only units with a documented passed screening may be available."
            if self.expires_at and self.expires_at <= timezone.localdate():
                errors["status"] = "An expired unit cannot be available."
        if self.screening_status != self.ScreeningStatus.PENDING and not (
            self.screened_by_id and self.screening_verified_by_id
            and self.screened_at and self.screening_verified_at
            and self.screened_by_id != self.screening_verified_by_id
        ):
            errors["screening_status"] = "A completed screening requires two distinct staff attestations."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = BloodProductUnit.objects.filter(pk=self.pk).values(
                "status", "screening_status"
            ).first()
            if previous and (
                previous["status"] != self.status
                or previous["screening_status"] != self.screening_status
            ) and not getattr(self, "_allow_blood_workflow_change", False):
                raise ValidationError("Blood unit status and screening change only through verified workflow services.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.unit_number} · {self.get_component_display()}"


class BloodProductRequest(models.Model):
    class Status(models.TextChoices):
        REQUESTED = "Requested", "Requested"
        PARTIAL = "Partially fulfilled", "Partially fulfilled"
        FULFILLED = "Fulfilled", "Fulfilled"
        CANCELLED = "Cancelled", "Cancelled"

    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="blood_product_requests"
    )
    component = models.CharField(max_length=24, choices=BloodProductUnit.Component.choices)
    units_requested = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(8)]
    )
    requested_by = models.ForeignKey(
        Doctor, on_delete=models.PROTECT, related_name="blood_product_requests"
    )
    request_note = models.TextField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.REQUESTED, db_index=True
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_blood_product_requests_created",
    )
    requested_at = models.DateTimeField(default=timezone.now, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-requested_at", "-pk")

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and not self.patient.is_active:
            errors["patient"] = "Inactive patient records cannot receive a blood-product request."
        if not self.request_note.strip():
            errors["request_note"] = "Record the requesting clinician's reason."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = BloodProductRequest.objects.filter(pk=self.pk).values_list(
                "status", flat=True
            ).first()
            if previous is not None and previous != self.status and not getattr(
                self, "_allow_blood_workflow_change", False
            ):
                raise ValidationError("Blood request status changes only through workflow services.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Blood request #{self.pk} · {self.patient}"


class BloodProductAllocation(models.Model):
    class Status(models.TextChoices):
        RESERVED = "Reserved", "Reserved"
        CROSSMATCHED = "Crossmatched", "Crossmatched"
        ISSUED = "Issued", "Issued"
        CANCELLED = "Cancelled", "Cancelled"

    class CompatibilityResult(models.TextChoices):
        PENDING = "Pending", "Pending"
        COMPATIBLE = "Compatible", "Compatible (staff recorded)"
        INCOMPATIBLE = "Incompatible", "Incompatible (staff recorded)"

    request = models.ForeignKey(
        BloodProductRequest, on_delete=models.PROTECT, related_name="allocations"
    )
    unit = models.ForeignKey(
        BloodProductUnit, on_delete=models.PROTECT, related_name="allocations"
    )
    status = models.CharField(
        max_length=16, choices=Status.choices, default=Status.RESERVED, db_index=True
    )
    compatibility_result = models.CharField(
        max_length=16, choices=CompatibilityResult.choices,
        default=CompatibilityResult.PENDING,
    )
    sample_reference = models.CharField(max_length=80, blank=True)
    crossmatch_performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="hims_crossmatches_performed",
    )
    crossmatch_verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="hims_crossmatches_verified",
    )
    crossmatch_performed_at = models.DateTimeField(null=True, blank=True)
    crossmatch_verified_at = models.DateTimeField(null=True, blank=True)
    patient_identity_confirmed = models.BooleanField(default=False)
    unit_identity_confirmed = models.BooleanField(default=False)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="hims_blood_units_issued",
    )
    issue_checked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="hims_blood_unit_issues_checked",
    )
    issued_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=("unit",), name="blood_unit_alloc_unique"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.request_id and self.unit_id and self.request.component != self.unit.component:
            errors["unit"] = "The component must match the requested component."
        if self.compatibility_result != self.CompatibilityResult.PENDING:
            if not (
                self.sample_reference.strip()
                and self.crossmatch_performed_by_id
                and self.crossmatch_verified_by_id
                and self.crossmatch_performed_at
                and self.crossmatch_verified_at
                and self.crossmatch_performed_by_id != self.crossmatch_verified_by_id
            ):
                errors["compatibility_result"] = "A manually recorded crossmatch requires a sample reference and two distinct staff attestations."
        if self.status == self.Status.ISSUED:
            if self.compatibility_result != self.CompatibilityResult.COMPATIBLE:
                errors["status"] = "A unit cannot be issued without a staff-recorded compatible crossmatch."
            if not (
                self.patient_identity_confirmed and self.unit_identity_confirmed
                and self.issued_by_id and self.issue_checked_by_id
                and self.issued_at and self.issued_by_id != self.issue_checked_by_id
            ):
                errors["status"] = "Issue requires two-person patient and unit identity checks."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.pk:
            previous = BloodProductAllocation.objects.filter(pk=self.pk).values(
                "status", "compatibility_result"
            ).first()
            if previous and (
                previous["status"] != self.status
                or previous["compatibility_result"] != self.compatibility_result
            ) and not getattr(self, "_allow_blood_workflow_change", False):
                raise ValidationError("Allocation state and crossmatch result change only through blood-bank services.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Unit {self.unit.unit_number} for request #{self.request_id}"


class BloodBankEvent(models.Model):
    class EventType(models.TextChoices):
        UNIT_REGISTERED = "Unit registered", "Unit registered"
        SCREENING = "Screening", "Screening result recorded"
        REQUESTED = "Requested", "Blood product requested"
        UNIT_RESERVED = "Reserved", "Unit reserved"
        CROSSMATCH = "Crossmatch", "Crossmatch attestation recorded"
        ISSUED = "Issued", "Unit issued"

    unit = models.ForeignKey(
        BloodProductUnit, on_delete=models.PROTECT, null=True, blank=True,
        related_name="events",
    )
    request = models.ForeignKey(
        BloodProductRequest, on_delete=models.PROTECT, null=True, blank=True,
        related_name="events",
    )
    allocation = models.ForeignKey(
        BloodProductAllocation, on_delete=models.PROTECT, null=True, blank=True,
        related_name="events",
    )
    event_type = models.CharField(max_length=20, choices=EventType.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="hims_blood_bank_events",
    )
    second_person = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        null=True, blank=True, related_name="hims_blood_bank_events_verified",
    )
    note = models.TextField(blank=True)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ("occurred_at", "pk")

    def clean(self):
        super().clean()
        linked = sum(bool(value) for value in (
            self.unit_id, self.request_id, self.allocation_id,
        ))
        if linked != 1:
            raise ValidationError("A blood-bank event must refer to exactly one unit, request or allocation.")

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Blood-bank events are append-only.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Blood-bank events cannot be deleted.")

    def __str__(self):
        return f"{self.get_event_type_display()} · {self.pk}"
