import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0022_icu_flowsheet"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="OperatingTheatre",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("location", models.CharField(blank=True, max_length=180)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("branch", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="operating_theatres", to="patients.facilitybranch")),
                ("department", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="operating_theatres", to="patients.department")),
            ],
            options={
                "ordering": ("branch__name", "name"),
                "permissions": [("manage_operatingtheatre", "Can manage operating theatre resources")],
            },
        ),
        migrations.AddConstraint(
            model_name="operatingtheatre",
            constraint=models.UniqueConstraint(fields=("branch", "name"), name="op_theatre_branch_nm_uniq"),
        ),
        migrations.CreateModel(
            name="SurgicalCase",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("planned_start", models.DateTimeField(db_index=True)),
                ("planned_duration_minutes", models.PositiveSmallIntegerField(default=60, validators=[django.core.validators.MinValueValidator(5), django.core.validators.MaxValueValidator(720)])),
                ("procedure_name", models.CharField(max_length=180)),
                ("clinical_indication", models.TextField()),
                ("status", models.CharField(choices=[("Planned", "Planned"), ("Preparation", "Pre-operative preparation"), ("In Theatre", "In theatre"), ("Recovery", "Recovery"), ("Completed", "Completed"), ("Cancelled", "Cancelled")], db_index=True, default="Planned", max_length=16)),
                ("patient_identity_confirmed", models.BooleanField(default=False)),
                ("consent_record_reviewed", models.BooleanField(default=False)),
                ("procedure_and_site_confirmed", models.BooleanField(default=False)),
                ("anaesthesia_review_recorded", models.BooleanField(default=False)),
                ("blood_plan_reviewed", models.BooleanField(default=False)),
                ("checklist_reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("actual_start", models.DateTimeField(blank=True, null=True)),
                ("actual_end", models.DateTimeField(blank=True, null=True)),
                ("procedure_summary", models.TextField(blank=True)),
                ("recovery_handover_note", models.TextField(blank=True)),
                ("cancellation_reason", models.TextField(blank=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("anaesthetist", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="surgical_cases_as_anaesthetist", to="patients.doctor")),
                ("checklist_reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_surgical_checklists_reviewed", to=settings.AUTH_USER_MODEL)),
                ("completed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_surgical_cases_completed", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_surgical_cases_created", to=settings.AUTH_USER_MODEL)),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="surgical_cases", to="patients.patient")),
                ("surgeon", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="surgical_cases_as_surgeon", to="patients.doctor")),
                ("theatre", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="surgical_cases", to="patients.operatingtheatre")),
            ],
            options={"ordering": ("planned_start", "pk")},
        ),
        migrations.AddIndex(
            model_name="surgicalcase",
            index=models.Index(fields=["theatre", "planned_start"], name="surg_theatre_start_idx"),
        ),
        migrations.AddIndex(
            model_name="surgicalcase",
            index=models.Index(fields=["patient", "planned_start"], name="surg_patient_start_idx"),
        ),
        migrations.AddIndex(
            model_name="surgicalcase",
            index=models.Index(fields=["status", "planned_start"], name="surg_status_start_idx"),
        ),
        migrations.CreateModel(
            name="SurgicalCaseEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_status", models.CharField(blank=True, max_length=16)),
                ("to_status", models.CharField(max_length=16)),
                ("note", models.TextField(blank=True)),
                ("occurred_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_surgical_case_events", to=settings.AUTH_USER_MODEL)),
                ("surgical_case", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="patients.surgicalcase")),
            ],
            options={"ordering": ("occurred_at", "pk")},
        ),
    ]
