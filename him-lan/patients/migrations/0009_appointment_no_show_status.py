from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('patients', '0008_clinic_queue_encounters'),
    ]

    operations = [
        migrations.AlterField(
            model_name='appointment',
            name='status',
            field=models.CharField(choices=[('Scheduled', 'Scheduled'), ('Completed', 'Completed'), ('Cancelled', 'Cancelled'), ('No-show', 'No-show')], default='Scheduled', max_length=20),
        ),
    ]