import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
from django.utils import timezone


class Migration(migrations.Migration):
    dependencies = [
        ("patients", "0003_phase1_core_hardening"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AuditEvent",
            fields=[
                ("id", models.BigAutoField(
                    auto_created=True,
                    primary_key=True,
                    serialize=False,
                    verbose_name="ID",
                )),
                ("action", models.CharField(
                    choices=[
                        ("view", "View"),
                        ("create", "Create"),
                        ("update", "Update"),
                        ("deactivate", "Deactivate"),
                    ],
                    max_length=16,
                )),
                ("model_label", models.CharField(max_length=128)),
                ("object_pk", models.CharField(blank=True, max_length=64)),
                ("request_path", models.CharField(blank=True, max_length=255)),
                ("created_at", models.DateTimeField(default=timezone.now, db_index=True)),
                ("metadata", models.JSONField(blank=True, default=dict)),
                ("actor", models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name="hims_audit_events",
                    to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"ordering": ("-created_at", "-pk")},
        ),
        migrations.AddIndex(
            model_name="auditevent",
            index=models.Index(
                fields=["model_label", "object_pk"],
                name="audit_object_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="auditevent",
            index=models.Index(
                fields=["actor", "created_at"],
                name="audit_actor_date_idx",
            ),
        ),
    ]
