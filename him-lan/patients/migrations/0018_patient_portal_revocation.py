import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0017_patient_portal"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="patientportalaccount",
            name="disabled_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="patientportalaccount",
            name="disable_reason",
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name="patientportalaccount",
            name="disabled_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="hims_patient_portal_accounts_disabled",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
