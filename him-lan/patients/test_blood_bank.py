from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .blood_bank_services import (
    create_blood_product_request, create_blood_product_unit,
    issue_blood_product_unit, record_blood_crossmatch,
    record_blood_unit_screening, reserve_blood_product_unit,
)
from .models import (
    BloodBankEvent, BloodProductAllocation, BloodProductRequest,
    BloodProductUnit, Department, Doctor, FacilityBranch, Patient,
)


class BloodBankWorkflowTests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.operator = users.objects.create_user(
            username="bloodbank-operator", password="synthetic-password",
            is_staff=True,
        )
        self.verifier = users.objects.create_user(
            username="bloodbank-verifier", password="synthetic-password",
            is_staff=True,
        )
        self.issue_checker = users.objects.create_user(
            username="bloodbank-issue-checker", password="synthetic-password",
            is_staff=True,
        )
        self.branch = FacilityBranch.objects.create(
            code="BB-TEST", name="Synthetic Blood Bank Branch",
        )
        self.department = Department.objects.create(
            branch=self.branch, name="Synthetic Blood Bank",
        )
        self.patient = Patient.objects.create(
            branch=self.branch, department=self.department,
            first_name="Synthetic", last_name="Blood Patient",
        )
        self.doctor = Doctor.objects.create(
            first_name="Sam", last_name="Example",
            department=self.department, specialization="Medicine",
            phone="0000000000",
        )

    def create_unit(self, *, expires=None, component=None):
        return create_blood_product_unit(
            cleaned_data={
                "branch": self.branch,
                "department": self.department,
                "unit_number": f"SYN-BB-{BloodProductUnit.objects.count() + 1:04d}",
                "component": component or BloodProductUnit.Component.RED_CELLS,
                "abo_group": BloodProductUnit.ABOGroup.O_GROUP,
                "rh_type": BloodProductUnit.RhType.POSITIVE,
                "collected_at": timezone.localdate() - timedelta(days=1),
                "expires_at": expires or timezone.localdate() + timedelta(days=20),
                "storage_location": "Synthetic store",
            },
            actor=self.operator,
        )

    def create_request(self, component=None):
        return create_blood_product_request(
            cleaned_data={
                "patient": self.patient,
                "component": component or BloodProductUnit.Component.RED_CELLS,
                "units_requested": 1,
                "requested_by": self.doctor,
                "request_note": "Synthetic test request only; not for clinical use.",
            },
            actor=self.operator,
        )

    def pass_screening(self, unit):
        return record_blood_unit_screening(
            unit=unit,
            actor=self.operator,
            verifier=self.verifier,
            screening_status=BloodProductUnit.ScreeningStatus.PASSED,
            note="Synthetic screening result entered by test staff.",
        )

    def test_new_unit_starts_quarantined(self):
        unit = self.create_unit()
        self.assertEqual(unit.status, BloodProductUnit.Status.QUARANTINED)
        self.assertEqual(unit.screening_status, BloodProductUnit.ScreeningStatus.PENDING)
        self.assertEqual(unit.events.get().event_type, BloodBankEvent.EventType.UNIT_REGISTERED)

    def test_passed_screening_requires_two_different_staff(self):
        unit = self.create_unit()
        with self.assertRaises(ValidationError):
            record_blood_unit_screening(
                unit=unit,
                actor=self.operator,
                verifier=self.operator,
                screening_status=BloodProductUnit.ScreeningStatus.PASSED,
            )
        unit = self.pass_screening(unit)
        self.assertEqual(unit.status, BloodProductUnit.Status.AVAILABLE)
        self.assertEqual(unit.screening_verified_by, self.verifier)

    def test_failed_screening_discards_unit(self):
        unit = self.create_unit()
        unit = record_blood_unit_screening(
            unit=unit, actor=self.operator, verifier=self.verifier,
            screening_status=BloodProductUnit.ScreeningStatus.FAILED,
            note="Synthetic failed screening.",
        )
        self.assertEqual(unit.status, BloodProductUnit.Status.DISCARDED)

    def test_expired_unit_cannot_be_released(self):
        unit = self.create_unit(expires=timezone.localdate() - timedelta(days=1))
        with self.assertRaises(ValidationError):
            self.pass_screening(unit)

    def test_component_type_must_match_request(self):
        unit = self.create_unit(component=BloodProductUnit.Component.PLATELETS)
        self.pass_screening(unit)
        request = self.create_request(component=BloodProductUnit.Component.RED_CELLS)
        with self.assertRaises(ValidationError):
            reserve_blood_product_unit(
                blood_request=request, unit=unit, actor=self.operator,
            )

    def test_crossmatch_incompatible_result_cannot_be_issued(self):
        unit = self.create_unit()
        self.pass_screening(unit)
        request = self.create_request()
        allocation = reserve_blood_product_unit(
            blood_request=request, unit=unit, actor=self.operator,
        )
        allocation = record_blood_crossmatch(
            allocation=allocation,
            actor=self.operator,
            verifier=self.verifier,
            sample_reference="SYN-SAMPLE-001",
            compatibility_result=BloodProductAllocation.CompatibilityResult.INCOMPATIBLE,
            note="Synthetic incompatible result entered by staff.",
        )
        self.assertEqual(allocation.status, BloodProductAllocation.Status.CROSSMATCHED)
        with self.assertRaises(ValidationError):
            issue_blood_product_unit(
                allocation=allocation,
                actor=self.operator,
                issue_checker=self.issue_checker,
                patient_identity_confirmed=True,
                unit_identity_confirmed=True,
            )

    def test_issue_requires_independent_checker_and_both_identity_checks(self):
        unit = self.create_unit()
        self.pass_screening(unit)
        request = self.create_request()
        allocation = reserve_blood_product_unit(
            blood_request=request, unit=unit, actor=self.operator,
        )
        allocation = record_blood_crossmatch(
            allocation=allocation, actor=self.operator, verifier=self.verifier,
            sample_reference="SYN-SAMPLE-002",
            compatibility_result=BloodProductAllocation.CompatibilityResult.COMPATIBLE,
        )
        with self.assertRaises(ValidationError):
            issue_blood_product_unit(
                allocation=allocation, actor=self.operator, issue_checker=self.operator,
                patient_identity_confirmed=True, unit_identity_confirmed=True,
            )
        issued = issue_blood_product_unit(
            allocation=allocation, actor=self.operator, issue_checker=self.issue_checker,
            patient_identity_confirmed=True, unit_identity_confirmed=True,
            note="Synthetic test issue attestation.",
        )
        self.assertEqual(issued.status, BloodProductAllocation.Status.ISSUED)
        issued.unit.refresh_from_db()
        self.assertEqual(issued.unit.status, BloodProductUnit.Status.ISSUED)
        request.refresh_from_db()
        self.assertEqual(request.status, BloodProductRequest.Status.FULFILLED)

    def test_abo_rh_values_are_just_recorded_and_not_used_to_calculate_compatibility(self):
        unit = self.create_unit()
        self.pass_screening(unit)
        request = self.create_request()
        allocation = reserve_blood_product_unit(
            blood_request=request, unit=unit, actor=self.operator,
        )
        self.assertEqual(unit.abo_group, BloodProductUnit.ABOGroup.O_GROUP)
        self.assertEqual(unit.rh_type, BloodProductUnit.RhType.POSITIVE)
        self.assertEqual(
            allocation.compatibility_result,
            BloodProductAllocation.CompatibilityResult.PENDING,
        )
