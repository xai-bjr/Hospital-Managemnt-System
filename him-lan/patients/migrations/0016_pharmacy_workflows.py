import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0015_referral_coordination"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Medication",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("medication_code", models.CharField(max_length=40, unique=True)),
                ("generic_name", models.CharField(max_length=160)),
                ("brand_name", models.CharField(blank=True, max_length=160)),
                ("strength", models.CharField(help_text="Catalogue strength as printed by the manufacturer.", max_length=80)),
                ("dosage_form", models.CharField(help_text="For example: tablet, capsule, vial, or solution.", max_length=80)),
                ("default_route", models.CharField(help_text="A descriptive route; prescriber confirms each order.", max_length=80)),
                ("dispensing_unit", models.CharField(help_text="Stock unit, such as tablet, vial, or bottle.", max_length=40)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ("generic_name", "strength", "brand_name")},
        ),
        migrations.AddIndex(
            model_name="medication",
            index=models.Index(fields=["is_active", "generic_name"], name="med_active_name_idx"),
        ),
        migrations.CreateModel(
            name="MedicationBatch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("lot_code", models.CharField(max_length=64)),
                ("expiry_date", models.DateField(blank=True, null=True)),
                ("quantity_on_hand", models.PositiveIntegerField(default=0)),
                ("storage_location", models.CharField(blank=True, max_length=120)),
                ("received_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("medication", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="batches", to="patients.medication")),
            ],
            options={"ordering": ("expiry_date", "lot_code")},
        ),
        migrations.AddConstraint(
            model_name="medicationbatch",
            constraint=models.UniqueConstraint(fields=("medication", "lot_code"), name="pharm_batch_unique"),
        ),
        migrations.AddConstraint(
            model_name="medicationbatch",
            constraint=models.CheckConstraint(condition=Q(("quantity_on_hand__gte", 0)), name="pharm_batch_qty_nonneg"),
        ),
        migrations.AddIndex(
            model_name="medicationbatch",
            index=models.Index(fields=["expiry_date", "quantity_on_hand"], name="pharm_batch_expiry_idx"),
        ),
        migrations.CreateModel(
            name="MedicationPrescription",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("Draft", "Draft"), ("Signed", "Signed"), ("Cancelled", "Cancelled")], db_index=True, default="Draft", max_length=12)),
                ("signed_at", models.DateTimeField(blank=True, null=True)),
                ("allergy_review_note", models.TextField(blank=True)),
                ("allergy_reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("cancellation_reason", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("allergy_reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_medication_allergy_reviews", to=settings.AUTH_USER_MODEL)),
                ("cancelled_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_medication_prescriptions_cancelled", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_medication_prescriptions_created", to=settings.AUTH_USER_MODEL)),
                ("encounter", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="medication_prescriptions", to="patients.clinicalencounter")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="medication_prescriptions", to="patients.patient")),
                ("prescriber", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="medication_prescriptions", to="patients.doctor")),
                ("signed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_medication_prescriptions_signed", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-created_at", "-pk"),
                "permissions": [
                    ("sign_medicationprescription", "Can sign medication prescriptions"),
                    ("cancel_medicationprescription", "Can cancel medication prescriptions"),
                ],
            },
        ),
        migrations.AddIndex(
            model_name="medicationprescription",
            index=models.Index(fields=["patient", "created_at"], name="med_rx_patient_date_idx"),
        ),
        migrations.AddIndex(
            model_name="medicationprescription",
            index=models.Index(fields=["status", "created_at"], name="med_rx_status_date_idx"),
        ),
        migrations.CreateModel(
            name="MedicationPrescriptionItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("dose_text", models.CharField(max_length=120)),
                ("route", models.CharField(max_length=80)),
                ("frequency_text", models.CharField(max_length=120)),
                ("duration_days", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(365)])),
                ("quantity", models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ("instructions", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("medication", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="prescription_items", to="patients.medication")),
                ("prescription", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="items", to="patients.medicationprescription")),
            ],
            options={"ordering": ("pk",)},
        ),
        migrations.AddConstraint(
            model_name="medicationprescriptionitem",
            constraint=models.CheckConstraint(condition=Q(("quantity__gte", 1)), name="med_rx_item_qty_positive"),
        ),
        migrations.AddConstraint(
            model_name="medicationprescriptionitem",
            constraint=models.CheckConstraint(condition=Q(("duration_days__gte", 1), ("duration_days__lte", 365)), name="med_rx_item_days_range"),
        ),
        migrations.CreateModel(
            name="MedicationStockMovement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("movement_type", models.CharField(choices=[("Receipt", "Receipt"), ("Dispense", "Dispense"), ("Adjustment in", "Adjustment in"), ("Adjustment out", "Adjustment out")], max_length=16)),
                ("quantity", models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ("reference", models.CharField(blank=True, max_length=100)),
                ("notes", models.CharField(blank=True, max_length=500)),
                ("occurred_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_medication_stock_movements", to=settings.AUTH_USER_MODEL)),
                ("batch", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="movements", to="patients.medicationbatch")),
                ("prescription_item", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="dispense_movements", to="patients.medicationprescriptionitem")),
            ],
            options={"ordering": ("-occurred_at", "-pk")},
        ),
        migrations.AddConstraint(
            model_name="medicationstockmovement",
            constraint=models.CheckConstraint(condition=Q(("quantity__gte", 1)), name="pharm_move_qty_positive"),
        ),
        migrations.AddIndex(
            model_name="medicationstockmovement",
            index=models.Index(fields=["batch", "occurred_at"], name="pharm_move_batch_date_idx"),
        ),
        migrations.CreateModel(
            name="MedicationAdministration",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("scheduled_for", models.DateTimeField(blank=True, null=True)),
                ("administered_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("status", models.CharField(choices=[("Given", "Given"), ("Refused", "Refused"), ("Withheld", "Withheld"), ("Omitted", "Omitted")], max_length=12)),
                ("dose_administered", models.CharField(blank=True, max_length=120)),
                ("route", models.CharField(blank=True, max_length=80)),
                ("units_administered", models.PositiveIntegerField(default=0, help_text="Stock units consumed, not a clinical dose conversion.")),
                ("reason", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("admission", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="medication_administrations", to="patients.admission")),
                ("prescription_item", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="administrations", to="patients.medicationprescriptionitem")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_medication_administrations_recorded", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-administered_at", "-pk")},
        ),
        migrations.AddConstraint(
            model_name="medicationadministration",
            constraint=models.CheckConstraint(condition=Q(("units_administered__gte", 0)), name="med_admin_units_nonneg"),
        ),
        migrations.AddIndex(
            model_name="medicationadministration",
            index=models.Index(fields=["prescription_item", "administered_at"], name="med_admin_item_date_idx"),
        ),
    ]
