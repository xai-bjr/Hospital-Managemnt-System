import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0016_pharmacy_workflows"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PatientPortalAccount",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("verification_method", models.CharField(choices=[("In person identity check", "In-person identity check"), ("Existing verified contact", "Existing verified contact"), ("Authorized guardian", "Authorized guardian")], max_length=40)),
                ("verification_note", models.TextField(help_text="Staff attestation only; do not enter identity document numbers or copies.")),
                ("identity_verified_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("consent_at", models.DateTimeField()),
                ("is_enabled", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("identity_verified_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_portal_identities_verified", to=settings.AUTH_USER_MODEL)),
                ("patient", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="portal_account", to="patients.patient")),
                ("user", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="hims_patient_portal_access", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-created_at",),
                "permissions": [("manage_patientportalaccount", "Can provision and disable patient portal accounts")],
            },
        ),
        migrations.CreateModel(
            name="PortalAppointmentRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("requested_for", models.DateTimeField()),
                ("reason", models.CharField(blank=True, max_length=255)),
                ("status", models.CharField(choices=[("Requested", "Requested"), ("Accepted", "Accepted"), ("Declined", "Declined"), ("Cancelled", "Cancelled")], db_index=True, default="Requested", max_length=12)),
                ("requested_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("decision_note", models.TextField(blank=True)),
                ("account", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="appointment_requests", to="patients.patientportalaccount")),
                ("appointment", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="portal_request", to="patients.appointment")),
                ("requested_doctor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="portal_appointment_requests", to="patients.doctor")),
                ("reviewed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_portal_requests_reviewed", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-requested_at", "-pk"),
                "permissions": [("review_portalappointmentrequest", "Can accept or decline portal appointment requests")],
            },
        ),
        migrations.AddIndex(
            model_name="portalappointmentrequest",
            index=models.Index(fields=["status", "requested_for"], name="portal_req_status_date_idx"),
        ),
        migrations.AddIndex(
            model_name="portalappointmentrequest",
            index=models.Index(fields=["account", "requested_at"], name="portal_req_account_date_idx"),
        ),
    ]
