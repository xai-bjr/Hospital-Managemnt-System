import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0014_nursing_observations"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Referral",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("destination_specialty", models.CharField(max_length=120)),
                ("destination_facility", models.CharField(blank=True, max_length=160)),
                ("referral_reason", models.TextField()),
                ("clinical_summary", models.TextField(blank=True)),
                ("external_reference", models.CharField(blank=True, max_length=80)),
                ("status", models.CharField(choices=[("Draft", "Draft"), ("Sent", "Sent"), ("Accepted", "Accepted"), ("Completed", "Completed"), ("Cancelled", "Cancelled")], db_index=True, default="Draft", max_length=12)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("sent_at", models.DateTimeField(blank=True, null=True)),
                ("accepted_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("cancelled_at", models.DateTimeField(blank=True, null=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="hims_referrals_created", to=settings.AUTH_USER_MODEL)),
                ("encounter", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="referrals", to="patients.clinicalencounter")),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="referrals", to="patients.patient")),
                ("referring_doctor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="referrals_made", to="patients.doctor")),
                ("referred_to_doctor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="referrals_received", to="patients.doctor")),
                ("updated_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="hims_referrals_updated", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("-created_at", "-pk"),
                "indexes": [
                    models.Index(fields=["patient", "created_at"], name="referral_patient_date_idx"),
                    models.Index(fields=["status", "updated_at"], name="referral_status_updated_idx"),
                ],
            },
        ),
        migrations.AddConstraint(
            model_name="referral",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("sent_at__isnull", True), ("status", "Draft"))
                    | models.Q(("status", "Cancelled"))
                    | models.Q(("sent_at__isnull", False), ("status__in", ("Sent", "Accepted", "Completed")))
                ),
                name="referral_sent_timestamp_state",
            ),
        ),
        migrations.AddConstraint(
            model_name="referral",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("accepted_at__isnull", True), ("status__in", ("Draft", "Sent")))
                    | models.Q(("status", "Cancelled"))
                    | models.Q(("accepted_at__isnull", False), ("status__in", ("Accepted", "Completed")))
                ),
                name="referral_accepted_timestamp_state",
            ),
        ),
        migrations.AddConstraint(
            model_name="referral",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("completed_at__isnull", False), ("status", "Completed"))
                    | models.Q(("completed_at__isnull", True), ("status__in", ("Draft", "Sent", "Accepted", "Cancelled")))
                ),
                name="referral_completed_timestamp_state",
            ),
        ),
        migrations.AddConstraint(
            model_name="referral",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("cancelled_at__isnull", False), ("status", "Cancelled"))
                    | models.Q(("cancelled_at__isnull", True), ("status__in", ("Draft", "Sent", "Accepted", "Completed")))
                ),
                name="referral_cancelled_timestamp_state",
            ),
        ),
        migrations.CreateModel(
            name="ReferralEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("Created", "Created"), ("Sent", "Sent"), ("Accepted", "Accepted"), ("Completed", "Completed"), ("Cancelled", "Cancelled")], max_length=12)),
                ("notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="hims_referral_events", to=settings.AUTH_USER_MODEL)),
                ("referral", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="patients.referral")),
            ],
            options={
                "ordering": ("created_at", "pk"),
                "indexes": [
                    models.Index(fields=["referral", "created_at"], name="referral_event_date_idx"),
                ],
            },
        ),
    ]
