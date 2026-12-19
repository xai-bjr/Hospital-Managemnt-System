from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0011_laboratory_workflow"),
    ]

    operations = [
        migrations.AddField(
            model_name="appointment",
            name="duration_minutes",
            field=models.PositiveSmallIntegerField(
                default=30,
                help_text="Scheduled slot duration in minutes (5 to 240).",
                validators=[MinValueValidator(5), MaxValueValidator(240)],
            ),
        ),
        migrations.AddConstraint(
            model_name="appointment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    duration_minutes__gte=5,
                    duration_minutes__lte=240,
                ),
                name="appointment_duration_range",
            ),
        ),
    ]
