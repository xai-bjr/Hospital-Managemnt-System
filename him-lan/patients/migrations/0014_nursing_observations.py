import decimal
import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0013_clinical_encounter_addenda"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="NursingObservation",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("recorded_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                (
                    "temperature_c",
                    models.DecimalField(
                        blank=True,
                        decimal_places=1,
                        help_text="Degrees Celsius; enter the measured value only.",
                        max_digits=4,
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(decimal.Decimal("25.0")),
                            django.core.validators.MaxValueValidator(decimal.Decimal("45.0")),
                        ],
                    ),
                ),
                (
                    "heart_rate_bpm",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Beats per minute.",
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(300),
                        ],
                    ),
                ),
                (
                    "respiratory_rate_bpm",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Breaths per minute.",
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(100),
                        ],
                    ),
                ),
                (
                    "systolic_bp_mmhg",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Systolic pressure in mmHg.",
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(300),
                        ],
                    ),
                ),
                (
                    "diastolic_bp_mmhg",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Diastolic pressure in mmHg.",
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(1),
                            django.core.validators.MaxValueValidator(300),
                        ],
                    ),
                ),
                (
                    "oxygen_saturation_percent",
                    models.DecimalField(
                        blank=True,
                        decimal_places=2,
                        help_text="Measured SpO2 percentage; no automated interpretation is provided.",
                        max_digits=5,
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(decimal.Decimal("0.00")),
                            django.core.validators.MaxValueValidator(decimal.Decimal("100.00")),
                        ],
                    ),
                ),
                (
                    "pain_score",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Patient-reported score on the configured 0–10 scale.",
                        null=True,
                        validators=[
                            django.core.validators.MinValueValidator(0),
                            django.core.validators.MaxValueValidator(10),
                        ],
                    ),
                ),
                ("notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "admission",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="nursing_observations",
                        to="patients.admission",
                    ),
                ),
                (
                    "recorded_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="hims_nursing_observations_recorded",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ("-recorded_at", "-pk"),
                "indexes": [
                    models.Index(
                        fields=["admission", "recorded_at"],
                        name="nursing_adm_recorded_idx",
                    ),
                ],
            },
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("temperature_c__isnull", True))
                    | models.Q(
                        ("temperature_c__gte", decimal.Decimal("25.0")),
                        ("temperature_c__lte", decimal.Decimal("45.0")),
                    )
                ),
                name="nursing_temperature_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("heart_rate_bpm__isnull", True))
                    | models.Q(("heart_rate_bpm__gte", 1), ("heart_rate_bpm__lte", 300))
                ),
                name="nursing_heart_rate_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("respiratory_rate_bpm__isnull", True))
                    | models.Q(("respiratory_rate_bpm__gte", 1), ("respiratory_rate_bpm__lte", 100))
                ),
                name="nursing_resp_rate_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("systolic_bp_mmhg__isnull", True))
                    | models.Q(("systolic_bp_mmhg__gte", 1), ("systolic_bp_mmhg__lte", 300))
                ),
                name="nursing_systolic_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("diastolic_bp_mmhg__isnull", True))
                    | models.Q(("diastolic_bp_mmhg__gte", 1), ("diastolic_bp_mmhg__lte", 300))
                ),
                name="nursing_diastolic_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("oxygen_saturation_percent__isnull", True))
                    | models.Q(
                        ("oxygen_saturation_percent__gte", decimal.Decimal("0.00")),
                        ("oxygen_saturation_percent__lte", decimal.Decimal("100.00")),
                    )
                ),
                name="nursing_spo2_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("pain_score__isnull", True))
                    | models.Q(("pain_score__gte", 0), ("pain_score__lte", 10))
                ),
                name="nursing_pain_score_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="nursingobservation",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(("systolic_bp_mmhg__isnull", True), ("diastolic_bp_mmhg__isnull", True))
                    | models.Q(
                        ("systolic_bp_mmhg__isnull", False),
                        ("diastolic_bp_mmhg__isnull", False),
                        ("systolic_bp_mmhg__gt", models.F("diastolic_bp_mmhg")),
                    )
                ),
                name="nursing_bp_pair_valid",
            ),
        ),
    ]
