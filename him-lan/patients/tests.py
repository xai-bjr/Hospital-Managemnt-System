from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .forms import AppointmentForm, PatientForm
from .models import (
    Appointment, AuditEvent, Bed, Department, Doctor, Invoice,
    InvoiceItem, Patient, VitalSign, Ward,
)


PATIENT_PERMISSIONS = (
    "view_patient", "add_patient", "change_patient", "deactivate_patient",
    "view_appointment", "add_appointment", "change_appointment",
    "view_auditevent",
)


class StaffTestCase(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff = user_model.objects.create_user(
            username="staff-user", password="test-only-password", is_staff=True
        )
        permissions = Permission.objects.filter(
            content_type__app_label="patients", codename__in=PATIENT_PERMISSIONS
        )
        self.staff.user_permissions.add(*permissions)
        self.client.force_login(self.staff)
        self.api_client = APIClient()
        self.api_client.force_authenticate(self.staff)


class PatientWorkflowTests(StaffTestCase):
    def test_patient_receives_unique_local_health_id(self):
        patient = Patient.objects.create(first_name="Avery", last_name="Example")
        another = Patient.objects.create(first_name="Riley", last_name="Example")
        self.assertRegex(patient.health_id, r"^HIM-[A-F0-9]{12}$")
        self.assertNotEqual(patient.health_id, another.health_id)
        self.assertFalse(Patient._meta.get_field("health_id").editable)

    def test_patient_form_uses_current_fields_and_hides_scan_upload(self):
        form = PatientForm()
        self.assertIn("date_of_birth", form.fields)
        self.assertIn("assigned_bed", form.fields)
        self.assertNotIn("age", form.fields)
        self.assertNotIn("medical_history", form.fields)
        self.assertNotIn("scan_file_3d", form.fields)

    def test_patient_can_be_registered_from_web_form_and_audited(self):
        response = self.client.post(
            reverse("patient_add"),
            {
                "first_name": "Avery", "last_name": "Example", "gender": "O",
                "blood_group": "", "contact_number": "", "emergency_contact": "",
                "address": "", "insurance_provider": "", "insurance_policy_number": "",
                "allergies": "", "assigned_bed": "",
            },
        )
        self.assertRedirects(response, reverse("patient_list"))
        patient = Patient.objects.get(first_name="Avery")
        self.assertRegex(patient.health_id, r"^HIM-[A-F0-9]{12}$")
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff, action="create",
            model_label="patients.patient", object_pk=str(patient.pk),
        ).exists())

    def test_duplicate_identity_details_are_rejected(self):
        Patient.objects.create(
            first_name="Jordan", last_name="Example",
            date_of_birth="2000-01-02", contact_number="03001234567",
        )
        form = PatientForm(data={
            "first_name": "Jordan", "last_name": "Example",
            "date_of_birth": "2000-01-02", "contact_number": "03001234567",
            "gender": "M", "assigned_bed": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("contact_number", form.errors)

    def test_future_date_of_birth_is_rejected(self):
        form = PatientForm(data={
            "first_name": "Alex", "last_name": "Example",
            "date_of_birth": "2999-01-01", "gender": "O", "assigned_bed": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("date_of_birth", form.errors)

    def test_patient_directory_search_and_pagination(self):
        patient = Patient.objects.create(
            first_name="Jordan", last_name="Example", contact_number="03001234567"
        )
        response = self.client.get(reverse("patient_list"), {"q": patient.health_id})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Jordan Example")
        self.assertContains(response, patient.health_id)
        self.assertEqual(response.context["page_obj"].paginator.per_page, 25)

    def test_deactivation_preserves_history_and_releases_bed(self):
        ward = Ward.objects.create(name="Ward A", ward_type="General", capacity=2)
        bed = Bed.objects.create(ward=ward, bed_number="01")
        patient = Patient.objects.create(
            first_name="Sam", last_name="Example", assigned_bed=bed
        )
        department = Department.objects.create(name="General")
        doctor = Doctor.objects.create(
            first_name="Taylor", last_name="Doctor", department=department,
            specialization="General medicine", phone="03000000000",
        )
        appointment = Appointment.objects.create(
            patient=patient, doctor=doctor, appointment_date="2030-01-01T10:00:00Z"
        )
        invoice = Invoice.objects.create(patient=patient)
        VitalSign.objects.create(
            patient=patient, blood_pressure="120/80",
            heart_rate=70, temperature=Decimal("36.80"),
        )
        response = self.client.post(reverse("patient_delete", args=[patient.pk]))
        self.assertRedirects(response, reverse("patient_list"))
        patient.refresh_from_db()
        bed.refresh_from_db()
        self.assertFalse(patient.is_active)
        self.assertIsNone(patient.assigned_bed)
        self.assertFalse(bed.is_occupied)
        self.assertTrue(Appointment.objects.filter(pk=appointment.pk).exists())
        self.assertTrue(Invoice.objects.filter(pk=invoice.pk).exists())
        self.assertEqual(patient.vital_signs.count(), 1)
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff, action="deactivate", object_pk=str(patient.pk)
        ).exists())

    def test_patient_deactivation_is_not_triggered_by_get(self):
        patient = Patient.objects.create(first_name="Ari", last_name="Example")
        response = self.client.get(reverse("patient_delete", args=[patient.pk]))
        self.assertEqual(response.status_code, 200)
        patient.refresh_from_db()
        self.assertTrue(patient.is_active)


class BedAndWardTests(StaffTestCase):
    def test_patient_assignment_updates_bed_occupancy(self):
        ward = Ward.objects.create(name="Ward A", ward_type="General", capacity=1)
        bed = Bed.objects.create(ward=ward, bed_number="01")
        patient = Patient.objects.create(
            first_name="Robin", last_name="Example", assigned_bed=bed
        )
        bed.refresh_from_db()
        self.assertTrue(bed.is_occupied)
        patient.assigned_bed = None
        patient.save(update_fields=("assigned_bed",))
        bed.refresh_from_db()
        self.assertFalse(bed.is_occupied)

    def test_same_bed_cannot_be_assigned_to_two_patients(self):
        ward = Ward.objects.create(name="Ward A", ward_type="General", capacity=1)
        bed = Bed.objects.create(ward=ward, bed_number="01")
        Patient.objects.create(first_name="One", last_name="Example", assigned_bed=bed)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Patient.objects.create(first_name="Two", last_name="Example", assigned_bed=bed)

    def test_bed_number_is_unique_within_ward(self):
        ward = Ward.objects.create(name="Ward A", ward_type="General", capacity=2)
        Bed.objects.create(ward=ward, bed_number="01")
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Bed.objects.create(ward=ward, bed_number="01")

    def test_ward_capacity_must_be_positive(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Ward.objects.create(name="Invalid", ward_type="General", capacity=0)


class AppointmentTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(first_name="Jamie", last_name="Example")
        department = Department.objects.create(name="General")
        self.doctor = Doctor.objects.create(
            first_name="Taylor", last_name="Doctor", department=department,
            specialization="General medicine", phone="03000000000",
        )

    def test_database_prevents_duplicate_scheduled_doctor_time(self):
        Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date="2030-01-01T10:00:00Z",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Appointment.objects.create(
                    patient=self.patient, doctor=self.doctor,
                    appointment_date="2030-01-01T10:00:00Z",
                )

    def test_cancelled_appointment_does_not_block_slot(self):
        Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date="2030-01-01T10:00:00Z",
            status=Appointment.Status.CANCELLED,
        )
        Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date="2030-01-01T10:00:00Z",
            status=Appointment.Status.SCHEDULED,
        )
        self.assertEqual(Appointment.objects.count(), 2)

    def test_form_detects_exact_time_conflict(self):
        Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date="2030-01-01T10:00:00Z",
        )
        form = AppointmentForm(data={
            "patient": self.patient.pk, "doctor": self.doctor.pk,
            "appointment_date": "2030-01-01T10:00",
            "status": Appointment.Status.SCHEDULED, "reason": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("appointment_date", form.errors)

    def test_unavailable_doctor_fails_model_validation(self):
        self.doctor.is_available = False
        self.doctor.save()
        appointment = Appointment(
            patient=self.patient, doctor=self.doctor,
            appointment_date="2030-01-01T10:00:00Z",
        )
        with self.assertRaises(ValidationError):
            appointment.full_clean()

    def test_appointment_page_requires_permission(self):
        response = self.client.get(reverse("appointment_list"))
        self.assertEqual(response.status_code, 200)


class DashboardAuditAndHealthTests(StaffTestCase):
    def test_dashboard_counts_and_paid_invoice_total(self):
        patient = Patient.objects.create(
            first_name="Morgan", last_name="Example", gender="F"
        )
        department = Department.objects.create(name="General")
        doctor = Doctor.objects.create(
            first_name="Taylor", last_name="Doctor", department=department,
            specialization="General medicine", phone="555-0100", is_available=True,
        )
        Doctor.objects.create(
            first_name="Casey", last_name="Doctor", department=department,
            specialization="General medicine", phone="555-0101", is_available=False,
        )
        Appointment.objects.create(
            patient=patient, doctor=doctor,
            appointment_date="2030-01-01T10:00:00Z", status="Scheduled",
        )
        Appointment.objects.create(
            patient=patient, doctor=doctor,
            appointment_date="2030-01-02T10:00:00Z", status="Cancelled",
        )
        paid_invoice = Invoice.objects.create(
            patient=patient, is_paid=True, payment_method="Cash"
        )
        InvoiceItem.objects.create(
            invoice=paid_invoice, description="Consultation", cost=Decimal("125.50")
        )
        unpaid_invoice = Invoice.objects.create(patient=patient, is_paid=False)
        InvoiceItem.objects.create(
            invoice=unpaid_invoice, description="Unpaid consultation",
            cost=Decimal("50.00"),
        )
        ward = Ward.objects.create(name="A", ward_type="General", capacity=1)
        bed = Bed.objects.create(ward=ward, bed_number="1")
        Patient.objects.create(first_name="Occupied", last_name="Bed", assigned_bed=bed)

        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_doctors"], 1)
        self.assertEqual(response.context["pending_appointments"], 1)
        self.assertEqual(response.context["total_revenue"], Decimal("125.50"))
        self.assertEqual(response.context["occupied_beds"], 1)
        self.assertEqual(response.context["available_beds"], 0)
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff, action="view", model_label="patients.dashboard"
        ).exists())

    def test_empty_dashboard_handles_zero_beds(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["bed_occupancy_rate"], 0)

    def test_health_endpoints(self):
        self.assertEqual(self.client.get(reverse("health_live")).status_code, 200)
        ready = self.client.get(reverse("health_ready"))
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json()["database"], "ok")


class AuthorizationTests(TestCase):
    def test_anonymous_user_is_redirected_from_protected_views(self):
        for route in (
            reverse("dashboard"), reverse("patient_list"),
            reverse("patient_add"), reverse("appointment_list"),
        ):
            with self.subTest(route=route):
                response = self.client.get(route)
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("login"), response.url)

    def test_staff_flag_without_model_permission_is_not_sufficient(self):
        user = get_user_model().objects.create_user(
            username="unprivileged-staff", password="test-only-password", is_staff=True
        )
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("patient_list")).status_code, 403)

    def test_api_requires_authentication_and_view_permission(self):
        route = reverse("api-patient-list")
        self.assertEqual(APIClient().get(route).status_code, 403)
        user = get_user_model().objects.create_user(
            username="api-staff", password="test-only-password", is_staff=True
        )
        view_permission = Permission.objects.get(
            content_type__app_label="patients", codename="view_patient"
        )
        user.user_permissions.add(view_permission)
        api_client = APIClient()
        api_client.force_authenticate(user)
        self.assertEqual(api_client.get(route).status_code, 200)

    def test_patient_api_disables_delete(self):
        user = get_user_model().objects.create_user(
            username="api-user", password="test-only-password", is_staff=True
        )
        permissions = Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("view_patient", "delete_patient"),
        )
        user.user_permissions.add(*permissions)
        api_client = APIClient()
        api_client.force_authenticate(user)
        patient = Patient.objects.create(first_name="Taylor", last_name="Example")
        response = api_client.delete(reverse("api-patient-detail", args=[patient.pk]))
        self.assertEqual(response.status_code, 405)
        patient.refresh_from_db()
        self.assertTrue(patient.is_active)

    def test_login_page_is_available(self):
        self.assertEqual(self.client.get(reverse("login")).status_code, 200)


class ApiWorkflowTests(StaffTestCase):
    def test_patient_api_supports_search_and_pagination(self):
        patient = Patient.objects.create(first_name="Robin", last_name="Example")
        Patient.objects.create(first_name="Casey", last_name="Example")
        response = self.api_client.get(
            reverse("api-patient-list"),
            {"search": patient.health_id, "page": 1},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["health_id"], patient.health_id)

    def test_patient_api_create_returns_unique_id(self):
        response = self.api_client.post(
            reverse("api-patient-list"),
            {"first_name": "Alex", "last_name": "Example"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertRegex(response.data["health_id"], r"^HIM-[A-F0-9]{12}$")

    def test_api_lists_are_audited(self):
        self.api_client.get(reverse("api-patient-list"))
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff, action="view",
            model_label="patients.patient", object_pk="list",
        ).exists())


class PaymentAndRolesTests(StaffTestCase):
    def test_payment_methods_are_staff_recorded_settlements(self):
        labels = {value: label for value, label in Invoice.PAYMENT_METHOD_CHOICES}
        self.assertEqual(
            set(labels),
            {"Cash", "Card at counter", "Cheque", "Insurance settlement"},
        )
        self.assertFalse(any("online" in label.lower() for label in labels.values()))

    def test_invoice_requires_settlement_method_when_paid(self):
        patient = Patient.objects.create(first_name="Casey", last_name="Example")
        with self.assertRaises(ValidationError):
            Invoice(patient=patient, is_paid=True).full_clean()

    def test_empty_invoice_total_is_decimal_zero(self):
        patient = Patient.objects.create(first_name="Casey", last_name="Example")
        invoice = Invoice.objects.create(patient=patient)
        self.assertEqual(invoice.total_amount(), Decimal("0.00"))

    def test_negative_invoice_items_are_rejected(self):
        patient = Patient.objects.create(first_name="Casey", last_name="Example")
        invoice = Invoice.objects.create(patient=patient)
        item = InvoiceItem(invoice=invoice, description="Invalid", cost=Decimal("-1.00"))
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_standard_groups_are_provisioned_without_user_assignment(self):
        call_command("setup_hims_roles")
        front_desk = Group.objects.get(name="HIMS Front Desk")
        codenames = set(front_desk.permissions.values_list("codename", flat=True))
        self.assertIn("add_patient", codenames)
        self.assertIn("deactivate_patient", codenames)
        self.assertIn("view_appointment", codenames)
        self.assertNotIn("delete_patient", codenames)


class IntegrationBoundaryTests(TestCase):
    def test_unconfigured_provider_fails_closed(self):
        from .integrations.base import IntegrationNotConfigured, require_provider

        with self.assertRaises(IntegrationNotConfigured):
            require_provider(None, "Laboratory")
