"""Create clearly labelled synthetic records for local device testing."""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from patients.models import (
    Admission, Appointment, Bed, Department, Doctor, Patient,
    StockMovement, SupplyItem, SupplyLot, Ward,
)
from patients.services import admit_patient, record_stock_movement


class Command(BaseCommand):
    help = "Load idempotent synthetic HIMS demo records. Never use for real patient data."

    def handle(self, *args, **options):
        department, _ = Department.objects.get_or_create(
            name="DEMO General Department",
            defaults={"head_doctor": "Demo Doctor", "description": "Synthetic local test data."},
        )
        doctor, _ = Doctor.objects.get_or_create(
            first_name="Demo",
            last_name="Doctor",
            specialization="Demo only",
            phone="0000000000",
            defaults={"department": department, "is_available": True},
        )
        ward, _ = Ward.objects.get_or_create(
            name="DEMO Test Ward",
            defaults={"ward_type": Ward.WardType.GENERAL, "capacity": 3},
        )
        bed_a, _ = Bed.objects.get_or_create(ward=ward, bed_number="DEMO-01")
        Bed.objects.get_or_create(ward=ward, bed_number="DEMO-02")

        patient, _ = Patient.objects.get_or_create(
            first_name="Demo",
            last_name="Patient Alpha",
            defaults={"address": "Synthetic record for local software testing."},
        )
        if not Admission.objects.filter(
            patient=patient, status=Admission.Status.ADMITTED
        ).exists() and patient.assigned_bed_id is None and not bed_a.is_occupied:
            admit_patient(
                patient=patient,
                bed=bed_a,
                attending_doctor=doctor,
                reason="Synthetic demo admission only",
                actor=None,
            )

        if not Appointment.objects.filter(
            patient=patient,
            doctor=doctor,
            reason="Synthetic demo appointment only",
        ).exists():
            Appointment.objects.create(
                patient=patient,
                doctor=doctor,
                appointment_date=timezone.now() + timedelta(days=7),
                status=Appointment.Status.SCHEDULED,
                reason="Synthetic demo appointment only",
            )

        item, _ = SupplyItem.objects.get_or_create(
            item_code="DEMO-MASK-001",
            defaults={
                "name": "Demo disposable masks",
                "category": SupplyItem.Category.PPE,
                "unit_of_measure": "box",
                "reorder_level": 5,
            },
        )
        lot, _ = SupplyLot.objects.get_or_create(
            item=item,
            lot_code="DEMO-BATCH-001",
            defaults={
                "expiry_date": timezone.localdate() + timedelta(days=365),
                "storage_location": "Demo store shelf",
            },
        )
        if not StockMovement.objects.filter(
            lot=lot, reference="DEMO-INITIAL-RECEIPT"
        ).exists():
            record_stock_movement(
                lot=lot,
                movement_type=StockMovement.MovementType.RECEIPT,
                quantity=25,
                actor=None,
                reference="DEMO-INITIAL-RECEIPT",
                notes="Synthetic initial balance for local UI testing.",
            )

        self.stdout.write(self.style.SUCCESS(
            "Synthetic demo records are ready: one patient, one admission, "
            "one appointment and one supplies batch. No user account was created."
        ))
