from django.db.models.signals import post_save
from django.dispatch import receiver

from .middleware import current_audit_context
from .models import Admission, AdmissionTransfer, Appointment, AuditEvent, Invoice, InvoiceItem, Patient, StockMovement, SupplyItem, SupplyLot, VitalSign


def create_audit_event(instance, action, *, using):
    actor_id, request_path = current_audit_context()
    AuditEvent.objects.using(using).create(
        actor_id=actor_id,
        action=action,
        model_label=instance._meta.label_lower,
        object_pk=str(instance.pk),
        request_path=request_path,
        metadata={},
    )


@receiver(post_save, sender=Patient)
def audit_patient_save(sender, instance, created, using, **kwargs):
    action = "create" if created else ("deactivate" if not instance.is_active else "update")
    create_audit_event(instance, action, using=using)


@receiver(post_save, sender=Appointment)
def audit_appointment_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=VitalSign)
def audit_vital_sign_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=Invoice)
def audit_invoice_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=InvoiceItem)
def audit_invoice_item_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=Admission)
def audit_admission_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=AdmissionTransfer)
def audit_admission_transfer_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)

@receiver(post_save, sender=SupplyItem)
def audit_supply_item_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=SupplyLot)
def audit_supply_lot_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=StockMovement)
def audit_stock_movement_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)
