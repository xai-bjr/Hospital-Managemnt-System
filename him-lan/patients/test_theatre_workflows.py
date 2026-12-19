from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from .theatre_services import (
    create_operating_theatre, create_surgical_case,
    record_surgical_checklist, transition_surgical_case,
)
from .models import (
    Department, Doctor, FacilityBranch, OperatingTheatre,
    Patient, SurgicalCase, SurgicalCaseEvent,
)


class OperatingTheatreWorkflowTests(TestCase):
    def setUp(self):
        self.staff = get_user_model().objects.create_user(
            username="theatre-coordinator", password="synthetic-test-password",
            is_staff=True,
        )
        self.branch = FacilityBranch.objects.create(
            code="TEST-OT", name="Synthetic Test Branch",
        )
        self.department = Department.objects.create(
            branch=self.branch, name="Synthetic Surgery",
        )
        self.patient = Patient.objects.create(
            branch=self.branch, department=self.department,
            first_name="Synthetic", last_name="Surgical Patient",
        )
        self.surgeon = Doctor.objects.create(
            first_name="Amina", last_name="Example",
            department=self.department, specialization="Surgery",
            phone="0000000000",
        )
        self.anaesthetist = Doctor.objects.create(
            first_name="Bilal", last_name="Example",
            department=self.department, specialization="Anaesthesia",
            phone="0000000001",
        )
        self.theatre = OperatingTheatre.objects.create(
            branch=self.branch, department=self.department,
            name="Synthetic Theatre 1",
        )
        self.start = timezone.now() + timedelta(days=2)

    def create_case(self, **overrides):
        data = {
            "patient": self.patient,
            "theatre": self.theatre,
            "surgeon": self.surgeon,
            "anaesthetist": self.anaesthetist,
            "planned_start": self.start,
            "planned_duration_minutes": 90,
            "procedure_name": "Synthetic procedure record",
            "clinical_indication": "Synthetic indication for software testing only.",
        }
        data.update(overrides)
        return create_surgical_case(
            cleaned_data=data, actor=self.staff, request_path="/theatre/tests/",
        )

    def test_case_is_created_with_an_auditable_event(self):
        case = self.create_case()
        self.assertEqual(case.status, SurgicalCase.Status.PLANNED)
        event = case.events.get()
        self.assertEqual(event.actor, self.staff)
        self.assertEqual(event.to_status, SurgicalCase.Status.PLANNED)

    def test_same_theatre_overlapping_schedule_is_rejected(self):
        self.create_case()
        with self.assertRaises(ValidationError):
            self.create_case(planned_start=self.start + timedelta(minutes=45))

    def test_adjacent_case_is_allowed(self):
        self.create_case()
        next_case = self.create_case(
            planned_start=self.start + timedelta(minutes=90),
        )
        self.assertEqual(next_case.status, SurgicalCase.Status.PLANNED)

    def test_theatre_workflow_requires_checklist_and_attributed_handover(self):
        case = self.create_case()
        case = transition_surgical_case(
            surgical_case=case, actor=self.staff,
            target_status=SurgicalCase.Status.PREPARATION,
        )
        with self.assertRaises(ValidationError):
            transition_surgical_case(
                surgical_case=case, actor=self.staff,
                target_status=SurgicalCase.Status.IN_THEATRE,
            )
        case = record_surgical_checklist(
            surgical_case=case, actor=self.staff,
            cleaned_data={
                "patient_identity_confirmed": True,
                "consent_record_reviewed": True,
                "procedure_and_site_confirmed": True,
                "anaesthesia_review_recorded": True,
                "blood_plan_reviewed": True,
            },
        )
        self.assertTrue(case.checklist_complete)
        case = transition_surgical_case(
            surgical_case=case, actor=self.staff,
            target_status=SurgicalCase.Status.IN_THEATRE,
        )
        self.assertIsNotNone(case.actual_start)
        with self.assertRaises(ValidationError):
            transition_surgical_case(
                surgical_case=case, actor=self.staff,
                target_status=SurgicalCase.Status.RECOVERY,
            )
        case = transition_surgical_case(
            surgical_case=case, actor=self.staff,
            target_status=SurgicalCase.Status.RECOVERY,
            note="Synthetic operative summary.",
        )
        with self.assertRaises(ValidationError):
            transition_surgical_case(
                surgical_case=case, actor=self.staff,
                target_status=SurgicalCase.Status.COMPLETED,
            )
        case = transition_surgical_case(
            surgical_case=case, actor=self.staff,
            target_status=SurgicalCase.Status.COMPLETED,
            note="Synthetic recovery handover note.",
        )
        self.assertEqual(case.status, SurgicalCase.Status.COMPLETED)
        self.assertEqual(case.completed_by, self.staff)
        self.assertEqual(case.events.count(), 5)

    def test_cancellation_requires_a_reason_and_is_terminal(self):
        case = self.create_case()
        with self.assertRaises(ValidationError):
            transition_surgical_case(
                surgical_case=case, actor=self.staff,
                target_status=SurgicalCase.Status.CANCELLED,
            )
        case = transition_surgical_case(
            surgical_case=case, actor=self.staff,
            target_status=SurgicalCase.Status.CANCELLED,
            note="Synthetic test cancellation.",
        )
        self.assertEqual(case.status, SurgicalCase.Status.CANCELLED)
        with self.assertRaises(ValidationError):
            transition_surgical_case(
                surgical_case=case, actor=self.staff,
                target_status=SurgicalCase.Status.PREPARATION,
            )

    def test_case_status_cannot_be_changed_directly(self):
        case = self.create_case()
        case.status = SurgicalCase.Status.PREPARATION
        with self.assertRaises(ValidationError):
            case.save()

    def test_event_history_is_append_only(self):
        case = self.create_case()
        event = case.events.first()
        event.note = "Edited"
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()

    @override_settings(HIMS_ENFORCE_FACILITY_SCOPES=True)
    def test_out_of_scope_staff_cannot_schedule_case(self):
        other_branch = FacilityBranch.objects.create(
            code="TEST-OT-2", name="Other Synthetic Branch",
        )
        other_dept = Department.objects.create(
            branch=other_branch, name="Other Synthetic Surgery",
        )
        other_patient = Patient.objects.create(
            branch=other_branch, department=other_dept,
            first_name="Other", last_name="Synthetic",
        )
        with self.assertRaises(ValidationError):
            self.create_case(patient=other_patient)
