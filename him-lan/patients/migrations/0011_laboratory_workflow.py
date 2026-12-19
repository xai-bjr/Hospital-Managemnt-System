import django.db.models.deletion
import django.utils.timezone
import patients.models
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('patients', '0010_clinic_billing_foundation'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='LabTestCatalog',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('code', models.CharField(max_length=40, unique=True)),
                ('name', models.CharField(max_length=140)),
                ('specimen_type', models.CharField(max_length=80)),
                ('result_unit', models.CharField(blank=True, max_length=40)),
                ('reference_range', models.CharField(blank=True, help_text='Informational text configured by the laboratory; not a clinical interpretation.', max_length=160)),
                ('instructions', models.TextField(blank=True)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ('name',),
                'indexes': [models.Index(fields=['is_active', 'name'], name='lab_test_active_name_idx')],
            },
        ),
        migrations.CreateModel(
            name='LabOrder',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('status', models.CharField(choices=[('Ordered', 'Ordered'), ('In progress', 'In progress'), ('Completed', 'Completed'), ('Cancelled', 'Cancelled')], db_index=True, default='Ordered', max_length=16)),
                ('clinical_notes', models.TextField(blank=True)),
                ('ordered_at', models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('encounter', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='lab_orders', to='patients.clinicalencounter')),
                ('ordered_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_lab_orders_created', to=settings.AUTH_USER_MODEL)),
                ('ordering_doctor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lab_orders', to='patients.doctor')),
                ('patient', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='lab_orders', to='patients.patient')),
            ],
            options={
                'ordering': ('-ordered_at', '-pk'),
                'permissions': [('cancel_laborder', 'Can cancel eligible laboratory orders')],
                'indexes': [
                    models.Index(fields=['status', 'ordered_at'], name='lab_order_status_date_idx'),
                    models.Index(fields=['patient', 'ordered_at'], name='lab_order_patient_date_idx'),
                ],
            },
        ),
        migrations.CreateModel(
            name='LabOrderItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('accession_number', models.CharField(default=patients.models.generate_lab_accession, editable=False, max_length=24, unique=True)),
                ('specimen_type', models.CharField(max_length=80)),
                ('result_unit', models.CharField(blank=True, max_length=40)),
                ('reference_range_snapshot', models.CharField(blank=True, max_length=160)),
                ('status', models.CharField(choices=[('Ordered', 'Ordered'), ('Collected', 'Collected'), ('In progress', 'In progress'), ('Resulted', 'Resulted'), ('Verified', 'Verified'), ('Cancelled', 'Cancelled')], db_index=True, default='Ordered', max_length=16)),
                ('collected_at', models.DateTimeField(blank=True, null=True)),
                ('resulted_at', models.DateTimeField(blank=True, null=True)),
                ('result_value', models.TextField(blank=True)),
                ('result_notes', models.TextField(blank=True)),
                ('verified_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('collected_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_lab_samples_collected', to=settings.AUTH_USER_MODEL)),
                ('order', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='items', to='patients.laborder')),
                ('resulted_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_lab_results_entered', to=settings.AUTH_USER_MODEL)),
                ('test', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='order_items', to='patients.labtestcatalog')),
                ('verified_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_lab_results_verified', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ('created_at', 'pk'),
                'permissions': [('verify_laborderitem', 'Can independently verify laboratory results')],
                'indexes': [
                    models.Index(fields=['status', 'created_at'], name='lab_item_status_date_idx'),
                    models.Index(fields=['order', 'status'], name='lab_item_order_status_idx'),
                ],
            },
        ),
        migrations.AddConstraint(
            model_name='laborderitem',
            constraint=models.CheckConstraint(condition=(models.Q(('collected_at__isnull', True), ('collected_by__isnull', True), ('status', 'Ordered')) | models.Q(('status__in', ('Collected', 'In progress', 'Resulted', 'Verified', 'Cancelled')))), name='lab_item_collection_state_ok'),
        ),
        migrations.AddConstraint(
            model_name='laborderitem',
            constraint=models.CheckConstraint(condition=(models.Q(('resulted_at__isnull', True), ('resulted_by__isnull', True), ('status__in', ('Ordered', 'Collected', 'In progress', 'Cancelled'))) | models.Q(('resulted_at__isnull', False), ('resulted_by__isnull', False), ('status__in', ('Resulted', 'Verified')))), name='lab_item_result_state_ok'),
        ),
        migrations.AddConstraint(
            model_name='laborderitem',
            constraint=models.CheckConstraint(condition=(models.Q(('status', 'Verified'), ('verified_at__isnull', False), ('verified_by__isnull', False)) | models.Q(('status__in', ('Ordered', 'Collected', 'In progress', 'Resulted', 'Cancelled')), ('verified_at__isnull', True), ('verified_by__isnull', True))), name='lab_item_verification_state_ok'),
        ),
    ]