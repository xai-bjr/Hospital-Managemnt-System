import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0019_radiology_workflows"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="FacilityBranch",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.CharField(max_length=24, unique=True)),
                ("name", models.CharField(max_length=160)),
                ("address", models.TextField(blank=True)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "ordering": ("name", "code"),
                "permissions": [("manage_facilitybranch", "Can manage facility branches")],
            },
        ),
        migrations.AddField(
            model_name="department",
            name="branch",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="departments", to="patients.facilitybranch"),
        ),
        migrations.AddField(
            model_name="patient",
            name="branch",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="patients", to="patients.facilitybranch"),
        ),
        migrations.AddField(
            model_name="patient",
            name="department",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="patients", to="patients.department"),
        ),
        migrations.CreateModel(
            name="StaffFacilityScope",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("is_global", models.BooleanField(default=False)),
                ("is_active", models.BooleanField(default=True)),
                ("granted_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("revocation_reason", models.TextField(blank=True)),
                ("branch", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="staff_scopes", to="patients.facilitybranch")),
                ("department", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="staff_scopes", to="patients.department")),
                ("granted_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_facility_scopes_granted", to=settings.AUTH_USER_MODEL)),
                ("revoked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="hims_facility_scopes_revoked", to=settings.AUTH_USER_MODEL)),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_facility_scopes", to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ("user__username", "branch__code", "department__name"),
                "permissions": [("manage_stafffacilityscope", "Can grant and revoke staff facility scopes")],
            },
        ),
        migrations.AddConstraint(
            model_name="stafffacilityscope",
            constraint=models.UniqueConstraint(condition=Q(is_global=True), fields=("user",), name="staff_scope_global_uniq"),
        ),
        migrations.AddConstraint(
            model_name="stafffacilityscope",
            constraint=models.UniqueConstraint(condition=Q(is_global=False, department__isnull=True), fields=("user", "branch"), name="staff_scope_branch_uniq"),
        ),
        migrations.AddConstraint(
            model_name="stafffacilityscope",
            constraint=models.UniqueConstraint(condition=Q(is_global=False, department__isnull=False), fields=("user", "branch", "department"), name="staff_scope_dept_uniq"),
        ),
    ]
