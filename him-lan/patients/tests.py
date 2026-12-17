from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import PatientForm
from .models import (
    Appointment,
    Bed,
    Department,
    Doctor,
    Invoice,
    InvoiceItem,
    Patient,
    Ward,
)


class PatientWorkflowTests(TestCase):
    def test_patient_form_uses_existing_model_fields(self):
        form = PatientForm()

        self.assertIn("date_of_birth", form.fields)
        self.assertNotIn("age", form.fields)
        self.assertNotIn("medical_history", form.fields)

    def test_patient_can_be_registered_from_the_web_form(self):
        response = self.client.post(
            reverse("patient_add"),
            {
                "first_name": "Avery",
                "last_name": "Example",
                "gender": "O",
                "blood_group": "",
                "contact_number": "",
                "emergency_contact": "",
                "address": "",
                "insurance_provider": "",
                "insurance_policy_number": "",
                "allergies": "",
                "assigned_bed": "",
            },
        )

        self.assertRedirects(response, reverse("patient_list"))
        self.assertTrue(Patient.objects.filter(first_name="Avery").exists())

    def test_patient_scan_upload_is_saved(self):
        uploaded_file = SimpleUploadedFile(
            "scan.stl",
            b"sample scan data",
            content_type="application/octet-stream",
        )
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("patient_add"),
                    {
                        "first_name": "Sam",
                        "last_name": "Example",
                        "gender": "O",
                        "blood_group": "",
                        "contact_number": "",
                        "emergency_contact": "",
                        "address": "",
                        "insurance_provider": "",
                        "insurance_policy_number": "",
                        "allergies": "",
                        "assigned_bed": "",
                        "scan_file_3d": uploaded_file,
                    },
                )

        self.assertRedirects(response, reverse("patient_list"))
        patient = Patient.objects.get(first_name="Sam")
        self.assertTrue(patient.scan_file_3d.name.endswith("scan.stl"))

    def test_patient_directory_displays_date_of_birth_instead_of_missing_age(self):
        patient = Patient.objects.create(
            first_name="Jordan",
            last_name="Example",
            gender="M",
        )

        response = self.client.get(reverse("patient_list"))

        self.assertContains(response, "Jordan Example")
        self.assertContains(response, "Not provided")


class DashboardTests(TestCase):
    def test_about_page_explains_current_scope_and_payment_policy(self):
        response = self.client.get(reverse("about"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "In-person payment only")
        self.assertContains(response, "not a feature-completion claim")

    def test_dashboard_counts_only_scheduled_appointments_and_paid_invoice_items(self):
        patient = Patient.objects.create(
            first_name="Morgan",
            last_name="Example",
            gender="F",
        )
        department = Department.objects.create(name="General")
        Doctor.objects.create(
            first_name="Taylor",
            last_name="Doctor",
            department=department,
            specialization="General medicine",
            phone="555-0100",
            is_available=True,
        )
        Doctor.objects.create(
            first_name="Casey",
            last_name="Doctor",
            department=department,
            specialization="General medicine",
            phone="555-0101",
            is_available=False,
        )
        Appointment.objects.create(
            patient=patient,
            doctor=Doctor.objects.first(),
            appointment_date="2030-01-01T10:00:00Z",
            status="Scheduled",
        )
        Appointment.objects.create(
            patient=patient,
            doctor=Doctor.objects.first(),
            appointment_date="2030-01-02T10:00:00Z",
            status="Cancelled",
        )
        paid_invoice = Invoice.objects.create(patient=patient, is_paid=True)
        InvoiceItem.objects.create(
            invoice=paid_invoice,
            description="Consultation",
            cost="125.50",
        )
        unpaid_invoice = Invoice.objects.create(patient=patient, is_paid=False)
        InvoiceItem.objects.create(
            invoice=unpaid_invoice,
            description="Unpaid consultation",
            cost="50.00",
        )
        ward = Ward.objects.create(name="A", ward_type="General", capacity=2)
        Bed.objects.create(ward=ward, bed_number="1", is_occupied=True)
        Bed.objects.create(ward=ward, bed_number="2", is_occupied=False)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["active_doctors"], 1)
        self.assertEqual(response.context["pending_appointments"], 1)
        self.assertEqual(response.context["total_revenue"], 125.50)
        self.assertEqual(response.context["occupied_beds"], 1)
        self.assertEqual(response.context["available_beds"], 1)

    def test_empty_dashboard_renders(self):
        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Hospital overview")


class PaymentMethodTests(TestCase):
    def test_invoice_methods_are_staff_recorded_in_person_or_insurer_settlement(self):
        labels = {value: label for value, label in Invoice.PAYMENT_METHOD_CHOICES}

        self.assertIn("Cash", labels)
        self.assertIn("Card at counter", labels)
        self.assertIn("Cheque", labels)
        self.assertIn("Insurance settlement", labels)
        self.assertFalse(any("online" in label.lower() for label in labels.values()))
