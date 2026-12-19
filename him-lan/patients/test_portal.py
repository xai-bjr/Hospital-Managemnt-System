from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Appointment, Doctor, Patient, PatientPortalAccount, PortalAppointmentRequest
from .portal_services import (
    cancel_portal_appointment_request, create_portal_appointment_request,
    disable_patient_portal_account, provision_patient_portal_account,
    review_portal_appointment_request,
)


class PatientPortalTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff = user_model.objects.create_user(
            username="portal-staff", password="synthetic-test-password", is_staff=True
        )
        self.portal_user = user_model.objects.create_user(
            username="portal-patient", password="synthetic-test-password", is_staff=False
        )
        self.patient = Patient.objects.create(first_name="Portal", last_name="Patient")
        self.other_patient = Patient.objects.create(first_name="Other", last_name="Person")
        self.doctor = Doctor.objects.create(
            first_name="Morgan", last_name="TestDoctor",
            specialization="General Medicine", phone="000",
        )
        self.account = provision_patient_portal_account(
            user=self.portal_user,
            patient=self.patient,
            verification_method=PatientPortalAccount.VerificationMethod.IN_PERSON,
            verification_note="Synthetic test identity verification",
            consent_confirmed=True,
            verified_by=self.staff,
        )
        self.client = Client()
        self.client.force_login(self.portal_user)

    def test_account_linking_requires_consent_and_staff_verification(self):
        with self.assertRaises(ValidationError):
            provision_patient_portal_account(
                user=get_user_model().objects.create_user(
                    username="unconsented", password="test", is_staff=False
                ),
                patient=self.other_patient,
                verification_method=PatientPortalAccount.VerificationMethod.VERIFIED_CONTACT,
                verification_note="Synthetic verification",
                consent_confirmed=False,
                verified_by=self.staff,
            )
        with self.assertRaises(ValidationError):
            provision_patient_portal_account(
                user=get_user_model().objects.create_user(
                    username="bad-verifier", password="test", is_staff=False
                ),
                patient=self.other_patient,
                verification_method=PatientPortalAccount.VerificationMethod.VERIFIED_CONTACT,
                verification_note="Synthetic verification",
                consent_confirmed=True,
                verified_by=self.portal_user,
            )

    def test_portal_dashboard_only_displays_linked_patient_data(self):
        Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date=timezone.now() + timedelta(days=2),
        )
        Appointment.objects.create(
            patient=self.other_patient, doctor=self.doctor,
            appointment_date=timezone.now() + timedelta(days=3),
        )
        response = self.client.get(reverse("patient_portal_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.patient.health_id)
        self.assertNotContains(response, self.other_patient.health_id)

    def test_patient_can_submit_only_a_request_not_a_confirmed_appointment(self):
        portal_request = create_portal_appointment_request(
            account=self.account,
            requested_for=timezone.now() + timedelta(days=5),
            requested_doctor=self.doctor,
            reason="Synthetic appointment request",
        )
        self.assertEqual(portal_request.status, PortalAppointmentRequest.Status.REQUESTED)
        self.assertEqual(Appointment.objects.filter(patient=self.patient).count(), 0)

    def test_staff_acceptance_creates_normal_appointment(self):
        portal_request = create_portal_appointment_request(
            account=self.account,
            requested_for=timezone.now() + timedelta(days=5),
            requested_doctor=self.doctor,
            reason="Synthetic appointment request",
        )
        accepted = review_portal_appointment_request(
            portal_request=portal_request,
            reviewer=self.staff,
            decision=PortalAppointmentRequest.Status.ACCEPTED,
        )
        self.assertEqual(accepted.status, PortalAppointmentRequest.Status.ACCEPTED)
        self.assertIsNotNone(accepted.appointment_id)
        self.assertEqual(accepted.appointment.patient_id, self.patient.pk)
        self.assertEqual(accepted.appointment.status, Appointment.Status.SCHEDULED)

    def test_decline_requires_reason_and_is_attributed(self):
        portal_request = create_portal_appointment_request(
            account=self.account, requested_for=timezone.now() + timedelta(days=5)
        )
        with self.assertRaises(ValidationError):
            review_portal_appointment_request(
                portal_request=portal_request, reviewer=self.staff,
                decision=PortalAppointmentRequest.Status.DECLINED,
            )
        declined = review_portal_appointment_request(
            portal_request=portal_request, reviewer=self.staff,
            decision=PortalAppointmentRequest.Status.DECLINED,
            decision_note="Synthetic schedule unavailable",
        )
        self.assertEqual(declined.reviewed_by, self.staff)

    def test_patient_can_cancel_only_own_pending_request(self):
        portal_request = create_portal_appointment_request(
            account=self.account, requested_for=timezone.now() + timedelta(days=5)
        )
        cancel_portal_appointment_request(
            portal_request=portal_request, account=self.account,
            reason="Patient changed plans",
        )
        portal_request.refresh_from_db()
        self.assertEqual(portal_request.status, PortalAppointmentRequest.Status.CANCELLED)

    def test_staff_account_is_rejected_from_patient_portal(self):
        client = Client()
        client.force_login(self.staff)
        response = client.get(reverse("patient_portal_dashboard"))
        self.assertEqual(response.status_code, 403)

    def test_portal_user_cannot_access_staff_patient_directory(self):
        response = self.client.get(reverse("patient_list"))
        self.assertEqual(response.status_code, 403)

    def test_patient_portal_requires_staff_linking(self):
        user_model = get_user_model()
        unlinked = user_model.objects.create_user(
            username="not-linked", password="test-password", is_staff=False
        )
        client = Client()
        client.force_login(unlinked)
        response = client.get(reverse("patient_portal_dashboard"))
        self.assertEqual(response.status_code, 404)


    def test_staff_can_revoke_portal_access_and_patient_session_is_denied(self):
        disabled = disable_patient_portal_account(
            account=self.account,
            actor=self.staff,
            reason="Synthetic revocation test",
        )
        self.assertFalse(disabled.is_enabled)
        self.assertEqual(disabled.disabled_by, self.staff)
        response = self.client.get(reverse("patient_portal_dashboard"))
        self.assertEqual(response.status_code, 404)

    def test_staff_login_is_rejected_by_patient_portal_authentication(self):
        client = Client()
        response = client.post(
            reverse("portal_login"),
            {"username": self.staff.username, "password": "synthetic-test-password"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)
