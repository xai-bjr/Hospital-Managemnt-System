import django.db.models.deletion
import django.utils.timezone
import uuid
from django.conf import settings
from django.db import migrations, models


def generate_emergency_visit_number():
    return f"ED-{uuid.uuid4().hex[:16].upper()}"


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0020_facility_department_scopes"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EmergencyVisit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("visit_number", models.CharField(default=generate_emergency_visit_number, editable=False, max_length=24, unique=True)),
                ("arrival_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("arrival_mode", models.CharField(choices=[("Walk-in", "Walk-in"), ("Ambulance", "Ambulance"), ("Police", "Police"), ("Inter-facility transfer", "Inter-facility transfer"), ("Other", "Other")], max_length=32)),
                ("presenting_complaint", models.TextField()),
                ("status", models.CharField(choices=[("Arrived", "Arrived"), ("Triaged", "Triaged"), ("Waiting", "Waiting"), ("In treatment", "In treatment"), ("Admitted", "Admitted"), ("Discharged", "Discharged"), ("Transferred", "Transferred"), ("Left without being seen", "Left without being seen")], db_index=True, default="Arrived", max_length=32)),
                ("disposition_note", models.TextField(blank=True)),
                ("closed_at", models.DateTimeField(blank=True, null=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("admission", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="emergency_visits", to="patients.admission")),
                ("assigned_doctor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="emergency_visits", to="patients.doctor")),
                ("closed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_emergency_visits_closed", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_emergency_visits_created", to=settings.AUTH_USER_MODEL)),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="emergency_visits", to="patients.patient")),
            ],
            options={
                "ordering": ("status", "arrival_at", "pk"),
                "permissions": [("transition_emergencyvisit", "Can transition an emergency visit")],
            },
        ),
        migrations.AddIndex(
            model_name="emergencyvisit",
            index=models.Index(fields=["status", "arrival_at"], name="ed_visit_status_time_idx"),
        ),
        migrations.AddIndex(
            model_name="emergencyvisit",
            index=models.Index(fields=["patient", "arrival_at"], name="ed_visit_patient_time_idx"),
        ),
        migrations.CreateModel(
            name="EmergencyTriageAssessment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("acuity", models.CharField(choices=[("Resuscitation", "Resuscitation"), ("Emergent", "Emergent"), ("Urgent", "Urgent"), ("Less urgent", "Less urgent"), ("Non-urgent", "Non-urgent")], max_length=20)),
                ("assessed_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("presenting_details", models.TextField()),
                ("temperature_c", models.DecimalField(blank=True, decimal_places=1, max_digits=4, null=True)),
                ("heart_rate_bpm", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("respiratory_rate_bpm", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("systolic_bp_mmhg", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("diastolic_bp_mmhg", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("oxygen_saturation_pct", models.DecimalField(blank=True, decimal_places=1, max_digits=4, null=True)),
                ("pain_score", models.PositiveSmallIntegerField(blank=True, null=True)),
                ("assessed_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_emergency_triage_assessments", to=settings.AUTH_USER_MODEL)),
                ("visit", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="triage_assessments", to="patients.emergencyvisit")),
            ],
            options={"ordering": ("-assessed_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="emergencytriageassessment",
            index=models.Index(fields=["visit", "assessed_at"], name="ed_triage_visit_time_idx"),
        ),
    ]
