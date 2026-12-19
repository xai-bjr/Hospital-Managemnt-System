from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .models import Doctor, ImagingOrder, ImagingReport, Patient
from .radiology_services import (
    cancel_imaging_order, create_imaging_order, create_imaging_report_draft,
    mark_imaging_performed, schedule_imaging_order, start_imaging_order,
    submit_imaging_report, update_imaging_report_draft, verify_imaging_report,
)


class RadiologyWorkflowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.author = user_model.objects.create_user(
            username="radiology-author", password="synthetic-password", is_staff=True
        )
        self.verifier = user_model.objects.create_user(
            username="radiology-verifier", password="synthetic-password", is_staff=True
        )
        self.patient = Patient.objects.create(first_name="Synthetic", last_name="Imaging")
        self.doctor = Doctor.objects.create(
            first_name="Taylor", last_name="Ordering", specialization="Radiology", phone="000"
        )
        self.order = create_imaging_order(
            patient=self.patient,
            ordering_doctor=self.doctor,
            actor=self.author,
            modality=ImagingOrder.Modality.XRAY,
            body_site="Synthetic test body site",
            procedure_name="Synthetic test radiograph",
            clinical_indication="Test-only indication",
            priority=ImagingOrder.Priority.ROUTINE,
        )

    def perform(self):
        schedule_imaging_order(
            order=self.order, actor=self.author,
            scheduled_for=timezone.now() + timedelta(hours=2),
        )
        start_imaging_order(order=self.order, actor=self.author)
        self.order = mark_imaging_performed(order=self.order, actor=self.author)

    def create_report(self):
        return create_imaging_report_draft(
            order=self.order,
            actor=self.author,
            cleaned_data={
                "technique": "Synthetic technique",
                "findings": "Synthetic findings for automated test only.",
                "impression": "Synthetic impression for automated test only.",
                "recommendations": "",
            },
        )

    def test_inactive_patient_cannot_receive_imaging_order(self):
        inactive = Patient.objects.create(
            first_name="Inactive", last_name="Synthetic", is_active=False
        )
        with self.assertRaises(ValidationError):
            create_imaging_order(
                patient=inactive,
                ordering_doctor=self.doctor,
                actor=self.author,
                modality=ImagingOrder.Modality.CT,
                body_site="Test",
                procedure_name="Test",
                clinical_indication="Test",
                priority=ImagingOrder.Priority.ROUTINE,
            )

    def test_study_must_be_scheduled_before_start_and_performance(self):
        with self.assertRaises(ValidationError):
            start_imaging_order(order=self.order, actor=self.author)
        self.perform()
        self.assertEqual(self.order.status, ImagingOrder.Status.PERFORMED)
        self.assertIsNotNone(self.order.performed_by_id)
        self.assertIsNotNone(self.order.performed_at)

    def test_cancellation_requires_reason_and_is_not_allowed_after_start(self):
        with self.assertRaises(ValidationError):
            cancel_imaging_order(order=self.order, actor=self.author, reason="")
        cancelled = cancel_imaging_order(
            order=self.order, actor=self.author, reason="Synthetic cancellation"
        )
        self.assertEqual(cancelled.status, ImagingOrder.Status.CANCELLED)
        with self.assertRaises(ValidationError):
            start_imaging_order(order=cancelled, actor=self.author)

    def test_report_requires_performed_study_and_nonempty_report_text(self):
        with self.assertRaises(ValidationError):
            self.create_report()
        self.perform()
        with self.assertRaises(ValidationError):
            create_imaging_report_draft(
                order=self.order,
                actor=self.author,
                cleaned_data={
                    "technique": "", "findings": "",
                    "impression": "", "recommendations": "",
                },
            )

    def test_report_requires_second_person_verification_and_locks_when_submitted(self):
        self.perform()
        report = self.create_report()
        report = update_imaging_report_draft(
            report=report,
            actor=self.author,
            cleaned_data={
                "technique": "Updated synthetic technique",
                "findings": "Updated synthetic findings.",
                "impression": "Updated synthetic impression.",
                "recommendations": "",
            },
        )
        report = submit_imaging_report(report=report, actor=self.author)
        with self.assertRaises(ValidationError):
            update_imaging_report_draft(
                report=report,
                actor=self.author,
                cleaned_data={
                    "technique": "Changed",
                    "findings": "Changed",
                    "impression": "Changed",
                    "recommendations": "",
                },
            )
        with self.assertRaises(ValidationError):
            verify_imaging_report(report=report, actor=self.author)
        final = verify_imaging_report(report=report, actor=self.verifier)
        self.assertEqual(final.status, ImagingReport.Status.VERIFIED)
        self.assertEqual(final.order.status, ImagingOrder.Status.REPORTED)
        with self.assertRaises(ValidationError):
            final.delete()

    def test_direct_order_status_change_is_blocked(self):
        self.order.status = ImagingOrder.Status.CANCELLED
        with self.assertRaises(ValidationError):
            self.order.save()
