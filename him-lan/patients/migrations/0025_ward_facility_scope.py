import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0024_blood_bank"),
    ]

    operations = [
        migrations.AddField(
            model_name="ward",
            name="branch",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="wards", to="patients.facilitybranch",
            ),
        ),
        migrations.AddField(
            model_name="ward",
            name="department",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="wards", to="patients.department",
            ),
        ),
    ]
