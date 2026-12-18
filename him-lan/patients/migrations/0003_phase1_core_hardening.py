import uuid
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import migrations, models
from django.db.models import Count, Q
import django.db.models.deletion
from django.utils import timezone
import patients.models


def validate_existing_data(apps, schema_editor):
    """Fail with actionable errors rather than discarding data during constraint creation."""
    database = schema_editor.connection.alias
    Ward = apps.get_model("patients", "Ward")
    Bed = apps.get_model("patients", "Bed")
    Appointment = apps.get_model("patients", "Appointment")
    InvoiceItem = apps.get_model("patients", "InvoiceItem")

    invalid_wards = Ward.objects.using(database).filter(capacity__lt=1).count()
    duplicate_beds = list(
        Bed.objects.using(database)
        .values("ward_id", "bed_number")
        .annotate(total=Count("pk"))
        .filter(total__gt=1)[:5]
    )
    duplicate_slots = list(
        Appointment.objects.using(database)
        .filter(status="Scheduled")
        .values("doctor_id", "appointment_date")
        .annotate(total=Count("pk"))
        .filter(total__gt=1)[:5]
    )
    negative_items = InvoiceItem.objects.using(database).filter(cost__lt=Decimal("0.00")).count()

    problems = []
    if invalid_wards:
        problems.append(f"{invalid_wards} ward(s) have capacity below 1")
    if duplicate_beds:
        problems.append(f"duplicate bed labels exist (examples: {duplicate_beds})")
    if duplicate_slots:
        problems.append(f"duplicate scheduled doctor/time slots exist (examples: {duplicate_slots})")
    if negative_items:
        problems.append(f"{negative_items} invoice item(s) have negative costs")
    if problems:
        raise RuntimeError(
            "HIMS migration 0003 refused to create database constraints because existing "
            "records need review first: " + "; ".join(problems)
        )


def populate_health_ids(apps, schema_editor):
    Patient = apps.get_model("patients", "Patient")
    database = schema_editor.connection.alias
    for patient in Patient.objects.using(database).filter(health_id__isnull=True).iterator():
        patient.health_id = f"HIM-{uuid.uuid4().hex[:12].upper()}"
        patient.save(update_fields=("health_id",), using=database)


def synchronize_bed_flags(apps, schema_editor):
    Patient = apps.get_model("patients", "Patient")
    Bed = apps.get_model("patients", "Bed")
    database = schema_editor.connection.alias
    Bed.objects.using(database).update(is_occupied=False)
    occupied_bed_ids = (
        Patient.objects.using(database)
        .filter(is_active=True, assigned_bed__isnull=False)
        .values_list("assigned_bed_id", flat=True)
    )
    Bed.objects.using(database).filter(pk__in=occupied_bed_ids).update(is_occupied=True)


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0002_alter_invoice_payment_method"),
    ]

    operations = [
        migrations.AddField(
            model_name="patient",
            name="is_active",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="patient",
            name="health_id",
            field=models.CharField(blank=True, editable=False, max_length=16, null=True),
        ),
        migrations.RunPython(populate_health_ids, migrations.RunPython.noop),
        migrations.RunPython(validate_existing_data, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="patient",
            name="health_id",
            field=models.CharField(
                default=patients.models.generate_health_id,
                editable=False,
                max_length=16,
                unique=True,
            ),
        ),
        migrations.AlterModelOptions(name="department", options={"ordering": ("name",)}),
        migrations.AlterModelOptions(name="ward", options={"ordering": ("name",)}),
        migrations.AlterField(
            model_name="ward",
            name="capacity",
            field=models.PositiveIntegerField(validators=[MinValueValidator(1)]),
        ),
        migrations.AddConstraint(
            model_name="ward",
            constraint=models.CheckConstraint(
                condition=Q(capacity__gte=1),
                name="ward_capacity_positive",
            ),
        ),
        migrations.AlterField(
            model_name="bed",
            name="ward",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="beds",
                to="patients.ward",
            ),
        ),
        migrations.AlterModelOptions(
            name="bed",
            options={"ordering": ("ward__name", "bed_number")},
        ),
        migrations.AddConstraint(
            model_name="bed",
            constraint=models.UniqueConstraint(
                fields=("ward", "bed_number"),
                name="uniq_bed_number_per_ward",
            ),
        ),
        migrations.AlterField(
            model_name="doctor",
            name="department",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="doctors",
                to="patients.department",
            ),
        ),
        migrations.AlterModelOptions(
            name="doctor",
            options={"ordering": ("last_name", "first_name")},
        ),
        migrations.AlterField(
            model_name="patient",
            name="gender",
            field=models.CharField(
                blank=True,
                choices=[("M", "Male"), ("F", "Female"), ("O", "Other")],
                max_length=10,
                null=True,
            ),
        ),
        migrations.AlterField(
            model_name="patient",
            name="assigned_bed",
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="current_patient",
                to="patients.bed",
            ),
        ),
        migrations.AlterModelOptions(
            name="patient",
            options={
                "ordering": ("-admission_date", "-pk"),
                "permissions": [
                    ("deactivate_patient", "Can deactivate patient records")
                ],
            },
        ),
        migrations.AddIndex(
            model_name="patient",
            index=models.Index(
                fields=["is_active", "last_name"],
                name="patient_active_name_idx",
            ),
        ),
        migrations.AlterField(
            model_name="vitalsign",
            name="recorded_at",
            field=models.DateTimeField(db_index=True, default=timezone.now),
        ),
        migrations.AlterField(
            model_name="vitalsign",
            name="heart_rate",
            field=models.PositiveIntegerField(help_text="Beats per minute"),
        ),
        migrations.AlterField(
            model_name="vitalsign",
            name="weight_kg",
            field=models.DecimalField(
                blank=True,
                decimal_places=2,
                max_digits=5,
                null=True,
                validators=[MinValueValidator(Decimal("0.01"))],
            ),
        ),
        migrations.AlterField(
            model_name="vitalsign",
            name="patient",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="vital_signs",
                to="patients.patient",
            ),
        ),
        migrations.AlterModelOptions(
            name="vitalsign",
            options={"ordering": ("-recorded_at",)},
        ),
        migrations.AlterField(
            model_name="appointment",
            name="patient",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="appointments",
                to="patients.patient",
            ),
        ),
        migrations.AlterField(
            model_name="appointment",
            name="doctor",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="appointments",
                to="patients.doctor",
            ),
        ),
        migrations.AlterModelOptions(
            name="appointment",
            options={"ordering": ("appointment_date",)},
        ),
        migrations.AddConstraint(
            model_name="appointment",
            constraint=models.UniqueConstraint(
                condition=Q(status="Scheduled"),
                fields=("doctor", "appointment_date"),
                name="uniq_scheduled_doctor_slot",
            ),
        ),
        migrations.AddIndex(
            model_name="appointment",
            index=models.Index(
                fields=["status", "appointment_date"],
                name="appt_status_date_idx",
            ),
        ),
        migrations.AlterField(
            model_name="invoice",
            name="patient",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="invoices",
                to="patients.patient",
            ),
        ),
        migrations.AlterField(
            model_name="invoiceitem",
            name="cost",
            field=models.DecimalField(
                decimal_places=2,
                max_digits=10,
                validators=[MinValueValidator(Decimal("0.00"))],
            ),
        ),
        migrations.AlterModelOptions(
            name="invoiceitem",
            options={"ordering": ("pk",)},
        ),
        migrations.AddConstraint(
            model_name="invoiceitem",
            constraint=models.CheckConstraint(
                condition=Q(cost__gte=Decimal("0.00")),
                name="invoice_item_cost_nonnegative",
            ),
        ),
        migrations.RunPython(synchronize_bed_flags, migrations.RunPython.noop),
    ]
