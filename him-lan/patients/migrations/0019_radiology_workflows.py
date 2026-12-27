import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
from patients.models import generate_imaging_accession


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0018_patient_portal_revocation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ImagingOrder",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("accession_number", models.CharField(default=generate_imaging_accession, editable=False, max_length=24, unique=True)),
                ("modality", models.CharField(choices=[("X-ray", "X-ray"), ("CT", "CT"), ("MRI", "MRI"), ("Ultrasound", "Ultrasound"), ("Mammography", "Mammography"), ("Fluoroscopy", "Fluoroscopy"), ("Nuclear medicine", "Nuclear medicine"), ("PET/CT", "PET/CT")], max_length=24)),
                ("body_site", models.CharField(max_length=120)),
                ("procedure_name", models.CharField(max_length=180)),
                ("clinical_indication", models.TextField()),
                ("priority", models.CharField(choices=[("Routine", "Routine"), ("Urgent", "Urgent"), ("STAT", "STAT")], default="Routine", max_length=8)),
                ("status", models.CharField(choices=[("Ordered", "Ordered"), ("Scheduled", "Scheduled"), ("In progress", "In progress"), ("Performed", "Performed"), ("Reported", "Reported"), ("Cancelled", "Cancelled")], db_index=True, default="Ordered", max_length=16)),
                ("requested_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("scheduled_for", models.DateTimeField(blank=True, null=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("performed_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("cancellation_reason", models.TextField(blank=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("cancelled_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_orders_cancelled", to=settings.AUTH_USER_MODEL)),
                ("encounter", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="imaging_orders", to="patients.clinicalencounter")),
                ("ordering_doctor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="imaging_orders", to="patients.doctor")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="imaging_orders", to="patients.patient")),
                ("performed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_orders_performed", to=settings.AUTH_USER_MODEL)),
                ("requested_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_orders_requested", to=settings.AUTH_USER_MODEL)),
                ("scheduled_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_orders_scheduled", to=settings.AUTH_USER_MODEL)),
                ("started_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_orders_started", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-requested_at", "-pk"),
                "permissions": [("cancel_imagingorder", "Can cancel eligible imaging orders")],
            },
        ),
        migrations.AddIndex(
            model_name="imagingorder",
            index=models.Index(fields=["status", "requested_at"], name="img_order_status_date_idx"),
        ),
        migrations.AddIndex(
            model_name="imagingorder",
            index=models.Index(fields=["patient", "requested_at"], name="img_order_pat_date_idx"),
        ),
        migrations.CreateModel(
            name="ImagingReport",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("technique", models.TextField(blank=True)),
                ("findings", models.TextField()),
                ("impression", models.TextField()),
                ("recommendations", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("Draft", "Draft"), ("Submitted", "Awaiting verification"), ("Verified", "Verified")], db_index=True, default="Draft", max_length=12)),
                ("authored_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("verified_at", models.DateTimeField(blank=True, null=True)),
                ("authored_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_reports_authored", to=settings.AUTH_USER_MODEL)),
                ("order", models.OneToOneField(on_delete=django.db.models.deletion.PROTECT, related_name="report", to="patients.imagingorder")),
                ("submitted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_reports_submitted", to=settings.AUTH_USER_MODEL)),
                ("verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_imaging_reports_verified", to=settings.AUTH_USER_MODEL)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ("-authored_at", "-pk"),
                "permissions": [("verify_imagingreport", "Can independently verify imaging reports")],
            },
        ),
        migrations.AddIndex(
            model_name="imagingreport",
            index=models.Index(fields=["status", "authored_at"], name="img_report_status_idx"),
        ),
    ]
