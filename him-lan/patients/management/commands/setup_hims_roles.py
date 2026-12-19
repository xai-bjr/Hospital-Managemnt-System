from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand


ROLE_PERMISSIONS = {
    "HIMS Administrators": {
        "emergencyvisit": ("view", "add", "change", "transition"),
        "emergencytriageassessment": ("view", "add"),
        "facilitybranch": ("view", "add", "change", "manage"),
        "stafffacilityscope": ("view", "manage"),
        "imagingorder": ("view", "add", "change", "cancel"),
        "imagingreport": ("view", "add", "change", "verify"),
        "patientportalaccount": ("view", "add", "change", "manage"),
        "portalappointmentrequest": ("view", "change", "review"),
        "medication": ("view", "add", "change"),
        "medicationbatch": ("view", "add"),
        "medicationstockmovement": ("view", "add"),
        "medicationprescription": ("view", "add", "change", "sign", "cancel"),
        "medicationprescriptionitem": ("view", "add"),
        "medicationadministration": ("view", "add"),
        "department": ("view", "add", "change"),
        "ward": ("view", "add", "change"),
        "bed": ("view", "add", "change"),
        "doctor": ("view", "add", "change"),
        "patient": ("view", "add", "change", "deactivate"),
        "vitalsign": ("view", "add", "change"),
        "appointment": ("view", "add", "change"),
        "admission": ("view", "add", "change"),
        "admissiontransfer": ("view",),
        "clinicqueueentry": ("view", "add", "change"),
        "clinicalencounter": ("view", "add", "change"),
        "clinicalencounteraddendum": ("add",),
        "referral": ("view", "add", "change"),
        "referralevent": ("view",),
        "nursingobservation": ("view", "add"),
        "billingcatalogitem": ("view", "add", "change"),
        "encountercharge": ("view", "add", "change"),
        "invoice": ("view", "add", "change"),
        "invoiceitem": ("view",),
        "invoicepayment": ("view", "add"),
        "labtestcatalog": ("view", "add", "change"),
        "laborder": ("view", "add", "change", "cancel"),
        "laborderitem": ("view", "add", "change", "verify"),
        "auditevent": ("view",),
    },
    "HIMS Front Desk": {
        "imagingorder": ("view",),
        "patientportalaccount": ("view", "add"),
        "portalappointmentrequest": ("view", "change", "review"),
        "department": ("view",),
        "ward": ("view",),
        "bed": ("view",),
        "doctor": ("view",),
        "patient": ("view", "add", "change", "deactivate"),
        "appointment": ("view", "add", "change"),
        "admission": ("view", "add", "change"),
        "admissiontransfer": ("view",),
        "clinicqueueentry": ("view", "add", "change"),
        "referral": ("view",),
        "referralevent": ("view",),
    },
    "HIMS Clinicians": {
        "emergencyvisit": ("view", "add", "transition"),
        "emergencytriageassessment": ("view", "add"),
        "imagingorder": ("view", "add"),
        "imagingreport": ("view",),
        "medication": ("view",),
        "medicationprescription": ("view", "add", "change", "sign", "cancel"),
        "medicationprescriptionitem": ("view", "add"),
        "department": ("view",),
        "doctor": ("view",),
        "patient": ("view",),
        "vitalsign": ("view", "add", "change"),
        "appointment": ("view",),
        "admission": ("view",),
        "admissiontransfer": ("view",),
        "clinicqueueentry": ("view", "change"),
        "nursingobservation": ("view",),
        "clinicalencounter": ("view", "add", "change"),
        "clinicalencounteraddendum": ("add",),
        "referral": ("view", "add", "change"),
        "referralevent": ("view",),
        "laborder": ("view", "add"),
        "laborderitem": ("view",),
    },
    "HIMS Nursing": {
        "medication": ("view",),
        "medicationprescription": ("view",),
        "medicationprescriptionitem": ("view",),
        "medicationadministration": ("view", "add"),
        "patient": ("view",),
        "admission": ("view",),
        "nursingobservation": ("view", "add"),
    },
    "HIMS Laboratory": {
        "patient": ("view",),
        "doctor": ("view",),
        "labtestcatalog": ("view",),
        "laborder": ("view",),
        "laborderitem": ("view", "change", "verify"),
    },
    "HIMS Stores": {
        "medication": ("view",),
        "medicationbatch": ("view", "add"),
        "medicationstockmovement": ("view", "add"),
        "supplyitem": ("view", "add", "change"),
        "supplylot": ("view", "add", "change"),
        "stockmovement": ("view", "add"),
    },
    "HIMS Pharmacists": {
        "patient": ("view",),
        "medication": ("view", "add", "change"),
        "medicationbatch": ("view", "add"),
        "medicationstockmovement": ("view", "add"),
        "medicationprescription": ("view",),
        "medicationprescriptionitem": ("view",),
        "medicationadministration": ("view",),
    },
    "HIMS Access Managers": {
        "facilitybranch": ("view", "add", "change", "manage"),
        "stafffacilityscope": ("view", "manage"),
    },
    "HIMS Emergency": {
        "patient": ("view",),
        "doctor": ("view",),
        "admission": ("view",),
        "emergencyvisit": ("view", "add", "transition"),
        "emergencytriageassessment": ("view", "add"),
    },
    "HIMS Operating Theatre": {
        "patient": ("view",),
        "surgicalcase": ("view", "add", "change"),
        "surgicalcaseevent": ("view",),
        "operatingtheatre": ("view",),
    },
    "HIMS Blood Bank": {
        "patient": ("view",),
        "doctor": ("view",),
        "bloodproductrequest": ("view", "add", "change"),
        "bloodproductallocation": ("view", "add", "change"),
        "bloodbankevent": ("view",),
    },
    "HIMS Blood Bank Manager": {
        "bloodproductunit": ("view", "add", "change", "manage"),
    },
    "HIMS Theatre Manager": {
        "operatingtheatre": ("view", "add", "change", "manage"),
    },
    "HIMS ICU": {
        "patient": ("view",),
        "admission": ("view",),
        "icuflowsheetentry": ("view", "add"),
        "bloodproductunit": ("view", "add", "change", "manage"),
        "bloodproductrequest": ("view", "add", "change"),
        "bloodproductallocation": ("view", "add", "change"),
        "bloodbankevent": ("view",),
    },
    "HIMS Radiology": {
        "patient": ("view",),
        "doctor": ("view",),
        "imagingorder": ("view", "change", "cancel"),
        "imagingreport": ("view", "add", "change", "verify"),
    },
    "HIMS Billing": {
        "patient": ("view",),
        "billingcatalogitem": ("view",),
        "encountercharge": ("view", "add", "change"),
        "invoice": ("view", "add"),
        "invoiceitem": ("view",),
        "invoicepayment": ("view", "add"),
    },
}


class Command(BaseCommand):
    help = "Create standard HIMS permission groups without assigning users."

    def handle(self, *args, **options):
        created_count = 0
        for group_name, model_rules in ROLE_PERMISSIONS.items():
            group, created = Group.objects.get_or_create(name=group_name)
            permissions = []
            for model_name, actions in model_rules.items():
                for action in actions:
                    codename = (
                        "deactivate_patient"
                        if action == "deactivate" and model_name == "patient"
                        else f"{action}_{model_name}"
                    )
                    permission = Permission.objects.filter(
                        content_type__app_label="patients",
                        codename=codename,
                    ).first()
                    if permission:
                        permissions.append(permission)
                    else:
                        self.stderr.write(
                            self.style.WARNING(f"Permission not found yet: {codename}")
                        )
            group.permissions.set(permissions)
            created_count += int(created)
            self.stdout.write(
                self.style.SUCCESS(
                    f"{'Created' if created else 'Updated'} {group_name}: {len(permissions)} permissions"
                )
            )
        self.stdout.write(self.style.SUCCESS(f"Role setup complete; {created_count} group(s) created."))
