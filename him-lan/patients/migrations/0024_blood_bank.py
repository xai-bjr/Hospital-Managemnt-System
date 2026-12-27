import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0023_operating_theatre"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="BloodProductUnit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("unit_number", models.CharField(max_length=48, unique=True)),
                ("component", models.CharField(choices=[("Red cells", "Packed red cells"), ("Platelets", "Platelets"), ("Plasma", "Fresh frozen plasma"), ("Cryoprecipitate", "Cryoprecipitate"), ("Whole blood", "Whole blood"), ("Other", "Other component")], max_length=24)),
                ("abo_group", models.CharField(choices=[("A", "A"), ("B", "B"), ("AB", "AB"), ("O", "O"), ("Unknown", "Not recorded")], default="Unknown", max_length=8)),
                ("rh_type", models.CharField(choices=[("Positive", "Positive"), ("Negative", "Negative"), ("Unknown", "Not recorded")], default="Unknown", max_length=12)),
                ("collected_at", models.DateField()),
                ("expires_at", models.DateField()),
                ("screening_status", models.CharField(choices=[("Pending", "Pending"), ("Passed", "Passed"), ("Failed", "Failed")], default="Pending", max_length=12)),
                ("screened_at", models.DateTimeField(blank=True, null=True)),
                ("screening_verified_at", models.DateTimeField(blank=True, null=True)),
                ("screening_note", models.TextField(blank=True)),
                ("status", models.CharField(choices=[("Quarantined", "Quarantined"), ("Available", "Available"), ("Reserved", "Reserved"), ("Issued", "Issued"), ("Discarded", "Discarded"), ("Expired", "Expired")], db_index=True, default="Quarantined", max_length=12)),
                ("storage_location", models.CharField(blank=True, max_length=120)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("branch", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="blood_product_units", to="patients.facilitybranch")),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_units_created", to=settings.AUTH_USER_MODEL)),
                ("department", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="blood_product_units", to="patients.department")),
                ("screened_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_units_screened", to=settings.AUTH_USER_MODEL)),
                ("screening_verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_units_screening_verified", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("expires_at", "unit_number"),
                "permissions": [("manage_bloodproductunit", "Can manage blood-component inventory")],
            },
        ),
        migrations.AddIndex(
            model_name="bloodproductunit",
            index=models.Index(fields=["branch", "status", "expires_at"], name="blood_branch_status_exp_idx"),
        ),
        migrations.AddIndex(
            model_name="bloodproductunit",
            index=models.Index(fields=["component", "screening_status"], name="blood_component_screen_idx"),
        ),
        migrations.CreateModel(
            name="BloodProductRequest",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("component", models.CharField(choices=[("Red cells", "Packed red cells"), ("Platelets", "Platelets"), ("Plasma", "Fresh frozen plasma"), ("Cryoprecipitate", "Cryoprecipitate"), ("Whole blood", "Whole blood"), ("Other", "Other component")], max_length=24)),
                ("units_requested", models.PositiveSmallIntegerField(validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(8)])),
                ("request_note", models.TextField()),
                ("status", models.CharField(choices=[("Requested", "Requested"), ("Partially fulfilled", "Partially fulfilled"), ("Fulfilled", "Fulfilled"), ("Cancelled", "Cancelled")], db_index=True, default="Requested", max_length=20)),
                ("requested_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("created_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_product_requests_created", to=settings.AUTH_USER_MODEL)),
                ("patient", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="blood_product_requests", to="patients.patient")),
                ("requested_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="blood_product_requests", to="patients.doctor")),
            ],
            options={"ordering": ("-requested_at", "-pk")},
        ),
        migrations.CreateModel(
            name="BloodProductAllocation",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("Reserved", "Reserved"), ("Crossmatched", "Crossmatched"), ("Issued", "Issued"), ("Cancelled", "Cancelled")], db_index=True, default="Reserved", max_length=16)),
                ("compatibility_result", models.CharField(choices=[("Pending", "Pending"), ("Compatible", "Compatible (staff recorded)"), ("Incompatible", "Incompatible (staff recorded)")], default="Pending", max_length=16)),
                ("sample_reference", models.CharField(blank=True, max_length=80)),
                ("crossmatch_performed_at", models.DateTimeField(blank=True, null=True)),
                ("crossmatch_verified_at", models.DateTimeField(blank=True, null=True)),
                ("patient_identity_confirmed", models.BooleanField(default=False)),
                ("unit_identity_confirmed", models.BooleanField(default=False)),
                ("issued_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("crossmatch_performed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_crossmatches_performed", to=settings.AUTH_USER_MODEL)),
                ("crossmatch_verified_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_crossmatches_verified", to=settings.AUTH_USER_MODEL)),
                ("issue_checked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_unit_issues_checked", to=settings.AUTH_USER_MODEL)),
                ("issued_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_units_issued", to=settings.AUTH_USER_MODEL)),
                ("request", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="allocations", to="patients.bloodproductrequest")),
                ("unit", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="allocations", to="patients.bloodproductunit")),
            ],
            options={"ordering": ("-created_at", "-pk")},
        ),
        migrations.AddConstraint(
            model_name="bloodproductallocation",
            constraint=models.UniqueConstraint(fields=("unit",), name="blood_unit_alloc_unique"),
        ),
        migrations.CreateModel(
            name="BloodBankEvent",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("event_type", models.CharField(choices=[("Unit registered", "Unit registered"), ("Screening", "Screening result recorded"), ("Requested", "Blood product requested"), ("Reserved", "Unit reserved"), ("Crossmatch", "Crossmatch attestation recorded"), ("Issued", "Unit issued")], max_length=20)),
                ("note", models.TextField(blank=True)),
                ("occurred_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_bank_events", to=settings.AUTH_USER_MODEL)),
                ("allocation", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="events", to="patients.bloodproductallocation")),
                ("request", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="events", to="patients.bloodproductrequest")),
                ("second_person", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_blood_bank_events_verified", to=settings.AUTH_USER_MODEL)),
                ("unit", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="events", to="patients.bloodproductunit")),
            ],
            options={"ordering": ("occurred_at", "pk")},
        ),
    ]
