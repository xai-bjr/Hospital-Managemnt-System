import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0021_emergency_workflows"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ICUFlowSheetEntry",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("parameter", models.CharField(choices=[
                    ("Heart rate", "Heart rate"),
                    ("Respiratory rate", "Respiratory rate"),
                    ("Systolic blood pressure", "Systolic blood pressure"),
                    ("Diastolic blood pressure", "Diastolic blood pressure"),
                    ("Oxygen saturation", "Oxygen saturation"),
                    ("Temperature", "Temperature"),
                    ("Glasgow Coma Scale", "Glasgow Coma Scale"),
                    ("Urine output", "Urine output"),
                    ("Fluid intake", "Fluid intake"),
                    ("Fluid output", "Fluid output"),
                    ("Respiratory support", "Respiratory support"),
                    ("Ventilator setting", "Ventilator setting"),
                    ("Other", "Other observation"),
                ], max_length=32)),
                ("numeric_value", models.DecimalField(blank=True, decimal_places=3, max_digits=12, null=True)),
                ("text_value", models.CharField(blank=True, max_length=180)),
                ("unit", models.CharField(blank=True, max_length=24)),
                ("note", models.TextField(blank=True)),
                ("recorded_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("admission", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="icu_flowsheet_entries", to="patients.admission")),
                ("recorded_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="hims_icu_flowsheet_entries_recorded", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ("-recorded_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="icuflowsheetentry",
            index=models.Index(fields=["admission", "recorded_at"], name="icu_sheet_adm_time_idx"),
        ),
    ]
