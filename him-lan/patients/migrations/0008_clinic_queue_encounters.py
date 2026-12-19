import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('patients', '0007_stores_inventory'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='ClinicQueueEntry',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('queue_date', models.DateField(db_index=True, default=django.utils.timezone.localdate)),
                ('queue_number', models.PositiveIntegerField()),
                ('reason', models.CharField(blank=True, max_length=255)),
                ('status', models.CharField(choices=[('Waiting', 'Waiting'), ('Called', 'Called'), ('In consultation', 'In consultation'), ('Completed', 'Completed'), ('Cancelled', 'Cancelled'), ('No-show', 'No-show')], db_index=True, default='Waiting', max_length=24)),
                ('arrived_at', models.DateTimeField(default=django.utils.timezone.now)),
                ('called_at', models.DateTimeField(blank=True, null=True)),
                ('consultation_started_at', models.DateTimeField(blank=True, null=True)),
                ('completed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('appointment', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='clinic_queue_entry', to='patients.appointment')),
                ('checked_in_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_clinic_check_ins', to=settings.AUTH_USER_MODEL)),
                ('doctor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='clinic_queue_entries', to='patients.doctor')),
                ('patient', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='clinic_queue_entries', to='patients.patient')),
            ],
            options={
                'ordering': ('queue_date', 'doctor__last_name', 'queue_number'),
                'permissions': [('manage_clinic_queue', 'Can manage outpatient clinic queues')],
                'indexes': [models.Index(fields=['queue_date', 'doctor', 'status'], name='clinic_queue_day_idx')],
            },
        ),
        migrations.CreateModel(
            name='ClinicalEncounter',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('status', models.CharField(choices=[('Draft', 'Draft'), ('Signed', 'Signed')], db_index=True, default='Draft', max_length=12)),
                ('chief_complaint', models.TextField(blank=True)),
                ('history_of_present_illness', models.TextField(blank=True)),
                ('medical_history_review', models.TextField(blank=True)),
                ('examination', models.TextField(blank=True)),
                ('assessment', models.TextField(blank=True)),
                ('plan', models.TextField(blank=True)),
                ('follow_up_instructions', models.TextField(blank=True)),
                ('follow_up_date', models.DateField(blank=True, null=True)),
                ('signed_at', models.DateTimeField(blank=True, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('appointment', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='clinical_encounter', to='patients.appointment')),
                ('authored_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_encounters_authored', to=settings.AUTH_USER_MODEL)),
                ('doctor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='clinical_encounters', to='patients.doctor')),
                ('patient', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='clinical_encounters', to='patients.patient')),
                ('queue_entry', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='clinical_encounter', to='patients.clinicqueueentry')),
                ('signed_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='hims_encounters_signed', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ('-created_at', '-pk'),
                'indexes': [
                    models.Index(fields=['patient', 'created_at'], name='encounter_patient_date_idx'),
                    models.Index(fields=['doctor', 'status'], name='encounter_doctor_status_idx'),
                ],
            },
        ),
        migrations.AddConstraint(
            model_name='clinicqueueentry',
            constraint=models.UniqueConstraint(fields=('doctor', 'queue_date', 'queue_number'), name='uniq_doctor_daily_queue_number'),
        ),
        migrations.AddConstraint(
            model_name='clinicqueueentry',
            constraint=models.CheckConstraint(condition=models.Q(('queue_number__gte', 1)), name='clinic_queue_number_positive'),
        ),
        migrations.AddConstraint(
            model_name='clinicalencounter',
            constraint=models.CheckConstraint(condition=(models.Q(('status', 'Draft'), ('signed_at__isnull', True)) | models.Q(('status', 'Signed'), ('signed_at__isnull', False))), name='encounter_sign_state_ok'),
        ),
    ]