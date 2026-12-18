# Generated for the inpatient admission and bed-transfer workflow.
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


def migrate_legacy_bed_assignments(apps, schema_editor):
    """Convert existing patient-level bed assignments into active admissions."""
    alias = schema_editor.connection.alias
    Patient = apps.get_model("patients", "Patient")
    Bed = apps.get_model("patients", "Bed")
    Admission = apps.get_model("patients", "Admission")

    legacy_patients = Patient.objects.using(alias).filter(
        is_active=True, assigned_bed__isnull=False
    )
    for patient in legacy_patients.iterator():
        bed = Bed.objects.using(alias).get(pk=patient.assigned_bed_id)
        Admission.objects.using(alias).get_or_create(
            patient_id=patient.pk,
            status="Admitted",
            defaults={
                "ward_id": bed.ward_id,
                "bed_id": bed.pk,
                "admitted_at": patient.admission_date,
                "reason": "Migrated from the legacy patient bed assignment.",
            },
        )
        Bed.objects.using(alias).filter(pk=bed.pk).update(is_occupied=True)


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0005_alter_vitalsign_temperature"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Admission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("Admitted", "Admitted"), ("Discharged", "Discharged")], db_index=True, default="Admitted", max_length=16)),
                ("reason", models.TextField(blank=True)),
                ("admitted_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("discharged_at", models.DateTimeField(blank=True, null=True)),
                ("discharge_summary", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("admitted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="hims_admissions_created", to=settings.AUTH_USER_MODEL)),
                ("attending_doctor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="admissions", to="patients.doctor")),
                ("bed", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="admissions", to="patients.bed")),
                ("discharged_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="hims_admissions_discharged", to=settings.AUTH_USER_MODEL)),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="admissions", to="patients.patient")),
                ("ward", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="admissions", to="patients.ward")),
            ],
            options={
                "ordering": ("-admitted_at", "-pk"),
                "indexes": [models.Index(fields=["status", "admitted_at"], name="admission_status_date_idx")],
            },
        ),
        migrations.CreateModel(
            name="AdmissionTransfer",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reason", models.CharField(max_length=500)),
                ("occurred_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("admission", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transfers", to="patients.admission")),
                ("from_bed", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transfers_from", to="patients.bed")),
                ("from_ward", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transfers_from", to="patients.ward")),
                ("performed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="hims_bed_transfers", to=settings.AUTH_USER_MODEL)),
                ("to_bed", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transfers_to", to="patients.bed")),
                ("to_ward", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="transfers_to", to="patients.ward")),
            ],
            options={"ordering": ("-occurred_at", "-pk")},
        ),
        migrations.AddConstraint(
            model_name="admission",
            constraint=models.UniqueConstraint(condition=models.Q(("status", "Admitted")), fields=("patient",), name="uniq_active_admission_patient"),
        ),
        migrations.AddConstraint(
            model_name="admission",
            constraint=models.UniqueConstraint(condition=models.Q(("status", "Admitted")), fields=("bed",), name="uniq_active_admission_bed"),
        ),
        migrations.AddConstraint(
            model_name="admission",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("discharged_at__isnull", True), ("status", "Admitted"))
                    | models.Q(("discharged_at__isnull", False), ("status", "Discharged"))
                ),
                name="adm_discharge_state_ok",
            ),
        ),
        migrations.RunPython(
            migrate_legacy_bed_assignments,
            migrations.RunPython.noop,
        ),
    ]
