from django.db.models.signals import post_save
from django.dispatch import receiver

from .middleware import current_audit_context
from .models import (
    Admission, AdmissionTransfer, Appointment, AuditEvent, Invoice, InvoiceItem,
    Medication, MedicationAdministration, MedicationBatch, MedicationPrescription,
    FacilityBranch, StaffFacilityScope, ImagingOrder, ImagingReport,
    EmergencyTriageAssessment, EmergencyVisit,
    MedicationPrescriptionItem, MedicationStockMovement,
    Patient, PatientPortalAccount,
    PortalAppointmentRequest, StockMovement,
    SupplyItem, SupplyLot, VitalSign,
)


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


@receiver(post_save, sender=Medication)
def audit_medication_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=MedicationBatch)
def audit_medication_batch_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=MedicationPrescription)
def audit_medication_prescription_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=MedicationPrescriptionItem)
def audit_medication_prescription_item_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=MedicationStockMovement)
def audit_medication_stock_movement_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=MedicationAdministration)
def audit_medication_administration_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=PatientPortalAccount)
def audit_patient_portal_account_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=PortalAppointmentRequest)
def audit_portal_appointment_request_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=ImagingOrder)
def audit_imaging_order_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=ImagingReport)
def audit_imaging_report_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=FacilityBranch)
def audit_facility_branch_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=StaffFacilityScope)
def audit_staff_facility_scope_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=EmergencyVisit)
def audit_emergency_visit_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)


@receiver(post_save, sender=EmergencyTriageAssessment)
def audit_emergency_triage_save(sender, instance, created, using, **kwargs):
    create_audit_event(instance, "create" if created else "update", using=using)
