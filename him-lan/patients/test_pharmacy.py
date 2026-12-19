from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Doctor, Medication, MedicationAdministration, MedicationBatch,
    MedicationPrescription, MedicationStockMovement, Patient,
)
from .pharmacy_services import (
    add_prescription_item, create_medication_prescription,
    dispense_prescription_item, record_medication_administration,
    record_pharmacy_stock_movement, sign_medication_prescription,
)


class PharmacyWorkflowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff = user_model.objects.create_user(
            username="pharmacy-clinician", password="synthetic-test-password", is_staff=True
        )
        self.patient = Patient.objects.create(
            first_name="Taylor", last_name="Synthetic", allergies="Example allergy record"
        )
        self.doctor = Doctor.objects.create(
            first_name="Casey", last_name="Clinician", specialization="General Medicine", phone="000"
        )
        self.medication = Medication.objects.create(
            medication_code="SYN-001", generic_name="Synthetic sample medicine",
            brand_name="Demo only", strength="10 mg", dosage_form="tablet",
            default_route="oral", dispensing_unit="tablet",
        )
        self.prescription = create_medication_prescription(
            patient=self.patient, prescriber=self.doctor, actor=self.staff
        )
        self.item = add_prescription_item(
            prescription=self.prescription, medication=self.medication,
            cleaned_data={
                "dose_text": "Example dose entered by test clinician",
                "route": "oral", "frequency_text": "Example schedule",
                "duration_days": 5, "quantity": 8, "instructions": "Synthetic test only",
            },
        )

    def receive(self, batch, quantity):
        return record_pharmacy_stock_movement(
            batch=batch, movement_type=MedicationStockMovement.MovementType.RECEIPT,
            quantity=quantity, actor=self.staff, reference="SYNTHETIC-RECEIPT",
        )

    def sign(self):
        return sign_medication_prescription(
            prescription=self.prescription, actor=self.staff,
            allergy_review_note="Synthetic test review note; not clinical advice.",
        )

    def test_draft_cannot_be_dispensed(self):
        batch = MedicationBatch.objects.create(
            medication=self.medication, lot_code="DRAFT-1",
            expiry_date=timezone.localdate() + timedelta(days=30),
        )
        self.receive(batch, 4)
        with self.assertRaises(ValidationError):
            dispense_prescription_item(prescription_item=self.item, actor=self.staff, quantity=1)
        batch.refresh_from_db()
        self.assertEqual(batch.quantity_on_hand, 4)

    def test_signing_requires_items_and_allergy_review_note(self):
        empty = create_medication_prescription(
            patient=self.patient, prescriber=self.doctor, actor=self.staff
        )
        with self.assertRaises(ValidationError):
            sign_medication_prescription(prescription=empty, actor=self.staff, allergy_review_note="Reviewed")
        with self.assertRaises(ValidationError):
            sign_medication_prescription(prescription=self.prescription, actor=self.staff, allergy_review_note="")
        self.prescription.refresh_from_db()
        self.assertEqual(self.prescription.status, MedicationPrescription.Status.DRAFT)

    def test_fefo_dispensing_skips_expired_stock_and_uses_earliest_expiry(self):
        today = timezone.localdate()
        expired = MedicationBatch.objects.create(medication=self.medication, lot_code="EXPIRED", expiry_date=today - timedelta(days=1))
        earliest = MedicationBatch.objects.create(medication=self.medication, lot_code="EARLIEST", expiry_date=today + timedelta(days=5))
        later = MedicationBatch.objects.create(medication=self.medication, lot_code="LATER", expiry_date=today + timedelta(days=20))
        self.receive(expired, 10)
        self.receive(earliest, 3)
        self.receive(later, 5)
        self.sign()
        movements = dispense_prescription_item(prescription_item=self.item, actor=self.staff, quantity=6)
        self.assertEqual([(m.batch.lot_code, m.quantity) for m in movements], [("EARLIEST", 3), ("LATER", 3)])
        expired.refresh_from_db()
        earliest.refresh_from_db()
        later.refresh_from_db()
        self.assertEqual(expired.quantity_on_hand, 10)
        self.assertEqual(earliest.quantity_on_hand, 0)
        self.assertEqual(later.quantity_on_hand, 2)

    def test_insufficient_stock_rolls_back_all_batch_changes(self):
        batch = MedicationBatch.objects.create(
            medication=self.medication, lot_code="ONLY-1",
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        self.receive(batch, 4)
        self.sign()
        with self.assertRaises(ValidationError):
            dispense_prescription_item(prescription_item=self.item, actor=self.staff, quantity=5)
        batch.refresh_from_db()
        self.assertEqual(batch.quantity_on_hand, 4)
        self.assertFalse(self.item.dispense_movements.exists())

    def test_dispensing_cannot_exceed_prescribed_quantity(self):
        batch = MedicationBatch.objects.create(
            medication=self.medication, lot_code="MAX-1",
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        self.receive(batch, 20)
        self.sign()
        with self.assertRaises(ValidationError):
            dispense_prescription_item(prescription_item=self.item, actor=self.staff, quantity=9)
        batch.refresh_from_db()
        self.assertEqual(batch.quantity_on_hand, 20)

    def test_given_administration_requires_dispensed_units_and_limits_cumulative_units(self):
        batch = MedicationBatch.objects.create(
            medication=self.medication, lot_code="ADMIN-1",
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        self.receive(batch, 3)
        self.sign()
        kwargs = {
            "prescription_item": self.item, "actor": self.staff,
            "status": MedicationAdministration.Status.GIVEN,
            "dose_administered": "Example dose", "route": "oral", "units_administered": 1,
        }
        with self.assertRaises(ValidationError):
            record_medication_administration(**kwargs)
        dispense_prescription_item(prescription_item=self.item, actor=self.staff, quantity=2)
        event = record_medication_administration(**{**kwargs, "units_administered": 2})
        self.assertEqual(event.recorded_by, self.staff)
        with self.assertRaises(ValidationError):
            record_medication_administration(**kwargs)

    def test_refused_event_requires_reason_and_consumes_no_stock(self):
        self.sign()
        with self.assertRaises(ValidationError):
            record_medication_administration(
                prescription_item=self.item, actor=self.staff,
                status=MedicationAdministration.Status.REFUSED,
            )
        event = record_medication_administration(
            prescription_item=self.item, actor=self.staff,
            status=MedicationAdministration.Status.REFUSED,
            reason="Synthetic patient refusal example",
        )
        self.assertEqual(event.units_administered, 0)

    def test_stock_and_administration_ledgers_are_append_only(self):
        batch = MedicationBatch.objects.create(
            medication=self.medication, lot_code="IMMUTABLE",
            expiry_date=timezone.localdate() + timedelta(days=10),
        )
        movement = self.receive(batch, 2)
        with self.assertRaises(ValidationError):
            movement.delete()
        self.sign()
        event = record_medication_administration(
            prescription_item=self.item, actor=self.staff,
            status=MedicationAdministration.Status.OMITTED,
            reason="Synthetic omitted-dose test",
        )
        with self.assertRaises(ValidationError):
            event.delete()

    def test_pharmacy_dashboard_requires_explicit_model_permission(self):
        client = Client()
        client.force_login(self.staff)
        self.assertEqual(client.get(reverse("pharmacy_dashboard")).status_code, 403)
        permission = Permission.objects.get(
            content_type__app_label="patients", codename="view_medication"
        )
        self.staff.user_permissions.add(permission)
        self.staff = get_user_model().objects.get(pk=self.staff.pk)
        client.force_login(self.staff)
        self.assertEqual(client.get(reverse("pharmacy_dashboard")).status_code, 200)
