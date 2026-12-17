from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0004_audit_events"),
    ]

    operations = [
        migrations.AlterField(
            model_name="vitalsign",
            name="temperature",
            field=models.DecimalField(
                decimal_places=2,
                help_text="Record the unit alongside the value",
                max_digits=5,
            ),
        ),
    ]
