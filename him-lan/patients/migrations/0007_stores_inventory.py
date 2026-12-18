# Generated for the Stores & Supplies inventory module.
import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0006_admission_transfer"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SupplyItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120)),
                ("item_code", models.CharField(max_length=40, unique=True)),
                ("category", models.CharField(
                    choices=[
                        ("PPE", "Personal protective equipment"),
                        ("Dressing", "Dressings and disposables"),
                        ("Equipment", "Non-drug equipment"),
                        ("Cleaning", "Cleaning supplies"),
                        ("General", "General supplies"),
                    ],
                    default="General",
                    max_length=20,
                )),
                ("unit_of_measure", models.CharField(
                    help_text="For example: box, piece, pair, or pack.",
                    max_length=24,
                )),
                ("reorder_level", models.PositiveIntegerField(default=0)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ("name",),
                "indexes": [
                    models.Index(fields=["is_active", "name"], name="supply_active_name_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="SupplyLot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("lot_code", models.CharField(max_length=64)),
                ("expiry_date", models.DateField(blank=True, null=True)),
                ("quantity_on_hand", models.PositiveIntegerField(default=0)),
                ("storage_location", models.CharField(blank=True, max_length=120)),
                ("received_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("item", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="lots",
                    to="patients.supplyitem",
                )),
            ],
            options={
                "ordering": ("expiry_date", "lot_code"),
                "indexes": [
                    models.Index(fields=["expiry_date", "quantity_on_hand"], name="supply_lot_expiry_qty_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="StockMovement",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("movement_type", models.CharField(
                    choices=[
                        ("receipt", "Receipt"),
                        ("issue", "Issue"),
                        ("adjust_in", "Adjustment in"),
                        ("adjust_out", "Adjustment out"),
                    ],
                    max_length=16,
                )),
                ("quantity", models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)])),
                ("reference", models.CharField(blank=True, max_length=100)),
                ("notes", models.CharField(blank=True, max_length=500)),
                ("occurred_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("actor", models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="hims_stock_movements",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("lot", models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name="movements",
                    to="patients.supplylot",
                )),
            ],
            options={
                "ordering": ("-occurred_at", "-pk"),
                "indexes": [
                    models.Index(fields=["lot", "occurred_at"], name="stock_lot_movement_date_idx"),
                ],
            },
        ),
        migrations.AddConstraint(
            model_name="supplyitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("reorder_level__gte", 0)),
                name="supply_reorder_nonnegative",
            ),
        ),
        migrations.AddConstraint(
            model_name="supplylot",
            constraint=models.UniqueConstraint(
                fields=("item", "lot_code"),
                name="uniq_supply_lot_per_item",
            ),
        ),
        migrations.AddConstraint(
            model_name="supplylot",
            constraint=models.CheckConstraint(
                condition=models.Q(("quantity_on_hand__gte", 0)),
                name="supply_lot_qty_nonnegative",
            ),
        ),
        migrations.AddConstraint(
            model_name="stockmovement",
            constraint=models.CheckConstraint(
                condition=models.Q(("quantity__gte", 1)),
                name="stock_movement_qty_positive",
            ),
        ),
    ]
