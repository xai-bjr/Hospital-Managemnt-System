import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models
from decimal import Decimal


class Migration(migrations.Migration):
    dependencies = [
        ('patients', '0009_appointment_no_show_status'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='invoice',
            name='encounter',
            field=models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='billing_invoice', to='patients.clinicalencounter'),
        ),
        migrations.AddField(
            model_name='invoice',
            name='currency_code',
            field=models.CharField(default='PKR', max_length=3),
        ),
        migrations.CreateModel(
            name='BillingCatalogItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('item_code', models.CharField(max_length=40, unique=True)),
                ('name', models.CharField(max_length=160)),
                ('category', models.CharField(choices=[('Consultation', 'Consultation'), ('Procedure', 'Procedure'), ('Laboratory', 'Laboratory'), ('Imaging', 'Imaging'), ('Other', 'Other')], default='Other', max_length=20)),
                ('description', models.TextField(blank=True)),
                ('default_price', models.DecimalField(decimal_places=2, max_digits=10, validators=[django.core.validators.MinValueValidator(Decimal('0.00'))])),
                ('currency_code', models.CharField(default='PKR', max_length=3)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ('category', 'name'),
                'indexes': [models.Index(fields=['is_active', 'category', 'name'], name='billing_catalog_active_idx')],
            },
        ),
        migrations.CreateModel(
            name='EncounterCharge',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('description', models.CharField(max_length=200)),
                ('quantity', models.PositiveIntegerField(default=1)),
                ('unit_price', models.DecimalField(decimal_places=2, max_digits=10, validators=[django.core.validators.MinValueValidator(Decimal('0.00'))])),
                ('currency_code', models.CharField(default='PKR', max_length=3)),
                ('status', models.CharField(choices=[('Posted', 'Posted'), ('Invoiced', 'Invoiced'), ('Voided', 'Voided')], db_index=True, default='Posted', max_length=12)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('void_reason', models.CharField(blank=True, max_length=500)),
                ('voided_at', models.DateTimeField(blank=True, null=True)),
                ('billing_item', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='encounter_charges', to='patients.billingcatalogitem')),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_encounter_charges_created', to=settings.AUTH_USER_MODEL)),
                ('encounter', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='charges', to='patients.clinicalencounter')),
                ('invoice', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='encounter_charges', to='patients.invoice')),
                ('voided_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_encounter_charges_voided', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ('created_at', 'pk'),
                'indexes': [models.Index(fields=['encounter', 'status'], name='encounter_charge_status_idx')],
            },
        ),
        migrations.CreateModel(
            name='InvoicePayment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('amount', models.DecimalField(decimal_places=2, max_digits=10, validators=[django.core.validators.MinValueValidator(Decimal('0.01'))])),
                ('payment_method', models.CharField(choices=[('Cash', 'Cash at counter'), ('Card at counter', 'Card at counter'), ('Cheque', 'Cheque'), ('Insurance settlement', 'Insurance settlement')], max_length=50)),
                ('reference', models.CharField(blank=True, max_length=100)),
                ('received_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('received_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_invoice_payments_received', to=settings.AUTH_USER_MODEL)),
                ('invoice', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='payments', to='patients.invoice')),
            ],
            options={
                'ordering': ('received_at', 'pk'),
                'indexes': [models.Index(fields=['invoice', 'received_at'], name='invoice_payment_date_idx')],
            },
        ),
        migrations.AddConstraint(
            model_name='billingcatalogitem',
            constraint=models.CheckConstraint(condition=models.Q(('default_price__gte', Decimal('0.00'))), name='billing_catalog_price_nonnegative'),
        ),
        migrations.AddConstraint(
            model_name='encountercharge',
            constraint=models.CheckConstraint(condition=models.Q(('quantity__gte', 1)), name='encounter_charge_qty_positive'),
        ),
        migrations.AddConstraint(
            model_name='encountercharge',
            constraint=models.CheckConstraint(condition=models.Q(('unit_price__gte', Decimal('0.00'))), name='encounter_charge_price_nonnegative'),
        ),
        migrations.AddConstraint(
            model_name='encountercharge',
            constraint=models.CheckConstraint(condition=(models.Q(('invoice__isnull', False), ('status', 'Invoiced')) | models.Q(('invoice__isnull', True), ('status__in', ('Posted', 'Voided')))), name='encounter_charge_invoice_state_ok'),
        ),
        migrations.AddConstraint(
            model_name='invoicepayment',
            constraint=models.CheckConstraint(condition=models.Q(('amount__gt', Decimal('0.00'))), name='invoice_payment_amount_positive'),
        ),
    ]