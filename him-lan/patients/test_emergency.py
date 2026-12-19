from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .emergency_services import (
    create_emergency_visit, record_emergency_triage, transition_emergency_visit,
)
from .models import Doctor, EmergencyTriageAssessment, EmergencyVisit, Patient


class EmergencyWorkflowTests(TestCase):
    def setUp(self):
        user = get_user_model()
        self.staff = user.objects.create_user(
            username="ed-nurse", password="synthetic-password", is_staff=True
        )
        self.doctor = Doctor.objects.create(
            first_name="Emergency", last_name="Doctor",
            specialization="Emergency Medicine", phone="000",
        )
        self.patient = Patient.objects.create(
            first_name="Synthetic", last_name="ED Patient"
        )
        self.visit = create_emergency_visit(
            patient=self.patient,
            arrival_mode=EmergencyVisit.ArrivalMode.WALK_IN,
            presenting_complaint="Synthetic test complaint only",
            actor=self.staff,
        )

    def triage(self):
        return record_emergency_triage(
            visit=self.visit,
            actor=self.staff,
            cleaned_data={
                "acuity": EmergencyTriageAssessment.Acuity.URGENT,
                "presenting_details": "Synthetic test triage narrative",
                "temperature_c": 37.0,
                "heart_rate_bpm": 80,
                "respiratory_rate_bpm": 16,
                "systolic_bp_mmhg": 120,
                "diastolic_bp_mmhg": 80,
                "oxygen_saturation_pct": 98.0,
                "pain_score": 2,
            },
        )

    def test_arrival_creates_open_visit(self):
        self.assertEqual(self.visit.status, EmergencyVisit.Status.ARRIVED)
        self.assertTrue(self.visit.visit_number.startswith("ED-"))
        self.assertEqual(self.visit.created_by, self.staff)

    def test_triage_is_staff_entered_and_append_only(self):
        triage = self.triage()
        self.visit.refresh_from_db()
        self.assertEqual(self.visit.status, EmergencyVisit.Status.TRIAGED)
        self.assertEqual(triage.acuity, EmergencyTriageAssessment.Acuity.URGENT)
        with self.assertRaises(ValidationError):
            triage.delete()
        with self.assertRaises(ValidationError):
            triage.save()

    def test_invalid_triage_observation_bounds_are_rejected(self):
        with self.assertRaises(ValidationError):
            record_emergency_triage(
                visit=self.visit, actor=self.staff,
                cleaned_data={
                    "acuity": EmergencyTriageAssessment.Acuity.URGENT,
                    "presenting_details": "Test",
                    "oxygen_saturation_pct": 120,
                    "pain_score": 11,
                },
            )

    def test_staff_must_assign_doctor_before_treatment(self):
        self.triage()
        with self.assertRaises(ValidationError):
            transition_emergency_visit(
                visit=self.visit, actor=self.staff,
                target_status=EmergencyVisit.Status.IN_TREATMENT,
            )
        updated = transition_emergency_visit(
            visit=self.visit, actor=self.staff,
            target_status=EmergencyVisit.Status.IN_TREATMENT,
            assigned_doctor=self.doctor,
        )
        self.assertEqual(updated.assigned_doctor, self.doctor)

    def test_discharge_requires_an_attributed_disposition_note(self):
        self.triage()
        with self.assertRaises(ValidationError):
            transition_emergency_visit(
                visit=self.visit, actor=self.staff,
                target_status=EmergencyVisit.Status.DISCHARGED,
            )
        closed = transition_emergency_visit(
            visit=self.visit, actor=self.staff,
            target_status=EmergencyVisit.Status.DISCHARGED,
            disposition_note="Synthetic discharge note",
        )
        self.assertEqual(closed.status, EmergencyVisit.Status.DISCHARGED)
        self.assertEqual(closed.closed_by, self.staff)
        self.assertIsNotNone(closed.closed_at)

    def test_closed_visit_cannot_be_reopened(self):
        self.triage()
        transition_emergency_visit(
            visit=self.visit, actor=self.staff,
            target_status=EmergencyVisit.Status.DISCHARGED,
            disposition_note="Synthetic discharge",
        )
        with self.assertRaises(ValidationError):
            transition_emergency_visit(
                visit=self.visit, actor=self.staff,
                target_status=EmergencyVisit.Status.WAITING,
            )
