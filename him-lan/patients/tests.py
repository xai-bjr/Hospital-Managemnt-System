from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .forms import AppointmentForm, PatientForm
from .models import (
    Admission, AdmissionTransfer, Appointment, AuditEvent, Bed, BillingCatalogItem,
    ClinicalEncounter, ClinicQueueEntry, Department, Doctor, EncounterCharge,
    Invoice, InvoiceItem, LabOrder, LabOrderItem, LabTestCatalog, NursingObservation,
    Patient, Referral, ReferralEvent,
    StockMovement, SupplyItem, SupplyLot, VitalSign, Ward,
)


PATIENT_PERMISSIONS = (
    "view_patient", "add_patient", "change_patient", "deactivate_patient",
    "view_appointment", "add_appointment", "change_appointment",
    "view_auditevent", "view_admission", "add_admission", "change_admission",
    "view_admissiontransfer", "view_vitalsign", "view_department", "view_doctor",
    "view_ward", "view_bed", "view_invoice",
    "view_supplyitem", "add_supplyitem", "change_supplyitem",
    "view_supplylot", "add_supplylot", "change_supplylot",
    "view_stockmovement", "add_stockmovement",
    "view_clinicqueueentry", "add_clinicqueueentry", "change_clinicqueueentry",
    "view_clinicalencounter", "add_clinicalencounter", "change_clinicalencounter",
    "add_clinicalencounteraddendum",
    "view_nursingobservation", "add_nursingobservation",
    "view_referral", "add_referral", "change_referral", "view_referralevent",
    "view_billingcatalogitem", "add_billingcatalogitem", "change_billingcatalogitem",
    "view_encountercharge", "add_encountercharge", "change_encountercharge",
    "add_invoice", "view_invoiceitem", "view_invoicepayment", "add_invoicepayment",
    "view_labtestcatalog", "add_labtestcatalog", "change_labtestcatalog",
    "view_laborder", "add_laborder", "change_laborder", "cancel_laborder",
    "view_laborderitem", "add_laborderitem", "change_laborderitem", "verify_laborderitem",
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
        self.assertNotIn("assigned_bed", form.fields)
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


class ReferralCoordinationTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            first_name="Referral",
            last_name="Synthetic Patient",
        )
        self.other_patient = Patient.objects.create(
            first_name="Other",
            last_name="Synthetic Patient",
        )
        department = Department.objects.create(name="Referral Test Clinic")
        self.referring_doctor = Doctor.objects.create(
            first_name="Alex",
            last_name="Referrer",
            department=department,
            specialization="General practice",
            phone="03000000101",
            is_available=True,
        )
        self.receiving_doctor = Doctor.objects.create(
            first_name="Sam",
            last_name="Receiver",
            department=department,
            specialization="Cardiology",
            phone="03000000102",
            is_available=True,
        )

    def create_referral(self):
        from .referral_services import create_referral

        return create_referral(
            cleaned_data={
                "patient": self.patient,
                "encounter": None,
                "referring_doctor": self.referring_doctor,
                "referred_to_doctor": self.receiving_doctor,
                "destination_specialty": "Cardiology",
                "destination_facility": "Synthetic Specialist Centre",
                "referral_reason": "Clinician-entered synthetic referral reason.",
                "clinical_summary": "Synthetic summary for workflow testing.",
                "external_reference": "SYN-REF-001",
            },
            actor=self.staff,
        )

    def test_create_referral_creates_draft_event_and_audit(self):
        referral = self.create_referral()
        self.assertEqual(referral.status, Referral.Status.DRAFT)
        self.assertEqual(referral.created_by, self.staff)
        self.assertEqual(referral.patient, self.patient)
        self.assertEqual(referral.events.count(), 1)
        self.assertEqual(
            referral.events.first().event_type,
            ReferralEvent.EventType.CREATED,
        )
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff,
            action="create",
            model_label="patients.referral",
            object_pk=str(referral.pk),
        ).exists())

    def test_referral_handoff_lifecycle_retains_each_event(self):
        from .referral_services import transition_referral

        referral = self.create_referral()
        referral = transition_referral(
            referral=referral,
            target_status=Referral.Status.SENT,
            actor=self.staff,
            notes="Synthetic sent hand-off.",
        )
        self.assertIsNotNone(referral.sent_at)
        referral = transition_referral(
            referral=referral,
            target_status=Referral.Status.ACCEPTED,
            actor=self.staff,
            notes="Synthetic receiving service acknowledgement.",
        )
        self.assertIsNotNone(referral.accepted_at)
        referral = transition_referral(
            referral=referral,
            target_status=Referral.Status.COMPLETED,
            actor=self.staff,
            notes="Synthetic referral completed.",
        )
        self.assertIsNotNone(referral.completed_at)
        self.assertEqual(referral.status, Referral.Status.COMPLETED)
        self.assertEqual(referral.events.count(), 4)
        self.assertEqual(
            list(referral.events.values_list("event_type", flat=True)),
            [
                ReferralEvent.EventType.CREATED,
                ReferralEvent.EventType.SENT,
                ReferralEvent.EventType.ACCEPTED,
                ReferralEvent.EventType.COMPLETED,
            ],
        )

    def test_invalid_referral_transition_is_rejected(self):
        from .referral_services import transition_referral

        referral = self.create_referral()
        with self.assertRaises(ValidationError):
            transition_referral(
                referral=referral,
                target_status=Referral.Status.ACCEPTED,
                actor=self.staff,
            )
        referral.refresh_from_db()
        self.assertEqual(referral.status, Referral.Status.DRAFT)
        self.assertEqual(referral.events.count(), 1)

    def test_cancellation_requires_reason_and_is_terminal(self):
        from .referral_services import transition_referral

        referral = self.create_referral()
        with self.assertRaises(ValidationError):
            transition_referral(
                referral=referral,
                target_status=Referral.Status.CANCELLED,
                actor=self.staff,
                notes="",
            )
        referral = transition_referral(
            referral=referral,
            target_status=Referral.Status.CANCELLED,
            actor=self.staff,
            notes="Synthetic cancellation reason.",
        )
        self.assertIsNotNone(referral.cancelled_at)
        with self.assertRaises(ValidationError):
            transition_referral(
                referral=referral,
                target_status=Referral.Status.SENT,
                actor=self.staff,
            )
        self.assertEqual(referral.events.count(), 2)

    def test_referral_status_cannot_be_changed_directly_on_model(self):
        referral = self.create_referral()
        referral.status = Referral.Status.SENT
        referral.sent_at = timezone.now()
        with self.assertRaises(ValidationError):
            referral.save()
        referral.refresh_from_db()
        self.assertEqual(referral.status, Referral.Status.DRAFT)

    def test_cancel_after_acceptance_retains_handoff_timestamps(self):
        from .referral_services import transition_referral

        referral = self.create_referral()
        referral = transition_referral(
            referral=referral,
            target_status=Referral.Status.SENT,
            actor=self.staff,
        )
        referral = transition_referral(
            referral=referral,
            target_status=Referral.Status.ACCEPTED,
            actor=self.staff,
        )
        accepted_at = referral.accepted_at
        referral = transition_referral(
            referral=referral,
            target_status=Referral.Status.CANCELLED,
            actor=self.staff,
            notes="Synthetic cancellation after acceptance.",
        )
        self.assertEqual(referral.status, Referral.Status.CANCELLED)
        self.assertIsNotNone(referral.sent_at)
        self.assertEqual(referral.accepted_at, accepted_at)
        self.assertIsNotNone(referral.cancelled_at)

    def test_referral_event_is_immutable(self):
        referral = self.create_referral()
        event = referral.events.first()
        event.notes = "Attempted history overwrite."
        with self.assertRaises(ValidationError):
            event.save()
        with self.assertRaises(ValidationError):
            event.delete()
        event.refresh_from_db()
        self.assertEqual(event.notes, "Referral draft created.")

    def test_referral_rejects_encounter_for_a_different_patient(self):
        encounter = ClinicalEncounter.objects.create(
            patient=self.other_patient,
            doctor=self.referring_doctor,
            status=ClinicalEncounter.Status.SIGNED,
            assessment="Synthetic encounter assessment",
            plan="Synthetic encounter plan",
            authored_by=self.staff,
            signed_by=self.staff,
            signed_at=timezone.now(),
        )
        from .referral_services import create_referral

        with self.assertRaises(ValidationError):
            create_referral(
                cleaned_data={
                    "patient": self.patient,
                    "encounter": encounter,
                    "referring_doctor": self.referring_doctor,
                    "destination_specialty": "Cardiology",
                    "referral_reason": "Synthetic mismatch test.",
                },
                actor=self.staff,
            )
        self.assertEqual(Referral.objects.count(), 0)

    def test_inactive_patient_cannot_receive_new_referral(self):
        from .referral_services import create_referral

        self.patient.is_active = False
        self.patient.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            create_referral(
                cleaned_data={
                    "patient": self.patient,
                    "referring_doctor": self.referring_doctor,
                    "destination_specialty": "Cardiology",
                    "referral_reason": "Synthetic inactive patient test.",
                },
                actor=self.staff,
            )

    def test_web_referral_create_list_detail_and_cancel(self):
        create_response = self.client.post(
            reverse("referral_add"),
            {
                "patient": self.patient.pk,
                "encounter": "",
                "referring_doctor": self.referring_doctor.pk,
                "referred_to_doctor": self.receiving_doctor.pk,
                "destination_specialty": "Cardiology",
                "destination_facility": "Synthetic Specialist Centre",
                "referral_reason": "Synthetic browser referral reason.",
                "clinical_summary": "Synthetic clinical summary.",
                "external_reference": "SYN-WEB-REF-1",
            },
        )
        referral = Referral.objects.get(patient=self.patient)
        self.assertRedirects(
            create_response,
            reverse("referral_detail", args=[referral.pk]),
        )
        listing = self.client.get(reverse("referral_list"), {"q": self.patient.health_id})
        self.assertEqual(listing.status_code, 200)
        self.assertContains(listing, "Synthetic Specialist Centre")

        detail = self.client.get(reverse("referral_detail", args=[referral.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "Synthetic browser referral reason")

        confirm = self.client.get(
            reverse("referral_action", args=[referral.pk, "cancel"])
        )
        self.assertEqual(confirm.status_code, 200)
        missing_reason = self.client.post(
            reverse("referral_action", args=[referral.pk, "cancel"]),
            {"notes": ""},
        )
        self.assertEqual(missing_reason.status_code, 200)
        self.assertContains(missing_reason, "Explain why this referral is being cancelled.")
        cancelled = self.client.post(
            reverse("referral_action", args=[referral.pk, "cancel"]),
            {"notes": "Synthetic browser cancellation."},
        )
        self.assertRedirects(
            cancelled,
            reverse("referral_detail", args=[referral.pk]),
        )
        referral.refresh_from_db()
        self.assertEqual(referral.status, Referral.Status.CANCELLED)

    def test_referral_api_create_list_and_transition(self):
        created = self.api_client.post(
            reverse("api-referral-list"),
            {
                "patient": self.patient.pk,
                "referring_doctor": self.referring_doctor.pk,
                "referred_to_doctor": self.receiving_doctor.pk,
                "destination_specialty": "Cardiology",
                "destination_facility": "Synthetic API Specialist Centre",
                "referral_reason": "Synthetic API referral reason.",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        referral_id = created.data["id"]
        self.assertEqual(created.data["status"], Referral.Status.DRAFT)
        listed = self.api_client.get(
            reverse("api-referral-list"),
            {"patient": self.patient.pk, "status": Referral.Status.DRAFT},
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["count"], 1)

        sent = self.api_client.post(
            reverse("api-referral-transition", args=[referral_id]),
            {"status": Referral.Status.SENT, "notes": "Synthetic API sent event."},
            format="json",
        )
        self.assertEqual(sent.status_code, 200, sent.data)
        self.assertEqual(sent.data["status"], Referral.Status.SENT)
        self.assertEqual(len(sent.data["events"]), 2)

    def test_referral_api_denies_patient_and_transition_permission_gaps(self):
        referral = self.create_referral()
        no_patient_reader = get_user_model().objects.create_user(
            username="referral-without-patient-view",
            password="test-only-password",
            is_staff=True,
        )
        no_patient_reader.user_permissions.add(Permission.objects.get(
            content_type__app_label="patients",
            codename="view_referral",
        ))
        no_patient_client = APIClient()
        no_patient_client.force_authenticate(no_patient_reader)
        self.assertEqual(
            no_patient_client.get(reverse("api-referral-list")).status_code,
            403,
        )

        no_change_reader = get_user_model().objects.create_user(
            username="referral-without-change",
            password="test-only-password",
            is_staff=True,
        )
        no_change_reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("view_patient", "view_referral", "add_referral"),
        ))
        no_change_client = APIClient()
        no_change_client.force_authenticate(no_change_reader)
        response = no_change_client.post(
            reverse("api-referral-transition", args=[referral.pk]),
            {"status": Referral.Status.SENT},
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_referral_roles_are_provisioned(self):
        call_command("setup_hims_roles")
        clinicians = Group.objects.get(name="HIMS Clinicians")
        permissions = set(clinicians.permissions.values_list("codename", flat=True))
        self.assertIn("view_referral", permissions)
        self.assertIn("add_referral", permissions)
        self.assertIn("change_referral", permissions)
        front_desk = Group.objects.get(name="HIMS Front Desk")
        self.assertIn(
            "view_referral",
            set(front_desk.permissions.values_list("codename", flat=True)),
        )


class PatientChartTests(StaffTestCase):
    def setUp(self):
        from datetime import timedelta

        super().setUp()
        self.patient = Patient.objects.create(
            first_name="Chart",
            last_name="Synthetic",
            contact_number="03000000000",
            allergies="Synthetic example allergy note",
        )
        department = Department.objects.create(name="Chart Test Clinic")
        doctor = Doctor.objects.create(
            first_name="Morgan",
            last_name="Clinician",
            department=department,
            specialization="General practice",
            phone="03000000001",
        )
        Appointment.objects.create(
            patient=self.patient,
            doctor=doctor,
            appointment_date=timezone.now() + timedelta(days=1),
            reason="Synthetic chart appointment reason",
        )
        invoice = Invoice.objects.create(patient=self.patient)
        InvoiceItem.objects.create(
            invoice=invoice,
            description="Synthetic chart invoice item",
            cost=Decimal("125.00"),
        )

    def test_chart_shows_only_sections_authorised_for_full_staff_user(self):
        response = self.client.get(
            reverse("patient_detail", args=[self.patient.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.patient.health_id)
        self.assertContains(response, "Synthetic example allergy note")
        self.assertContains(response, "Synthetic chart appointment reason")
        self.assertContains(response, "Synthetic chart invoice item")
        self.assertContains(response, "Appointments")
        self.assertContains(response, "Invoices and receipts")
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff,
            action="view",
            model_label="patients.patient",
            object_pk=str(self.patient.pk),
        ).exists())

    def test_patient_profile_permission_does_not_expose_other_modules(self):
        reader = get_user_model().objects.create_user(
            username="patient-profile-only",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(Permission.objects.get(
            content_type__app_label="patients",
            codename="view_patient",
        ))
        client = Client()
        client.force_login(reader)
        response = client.get(
            reverse("patient_detail", args=[self.patient.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.patient.health_id)
        self.assertNotContains(response, "Appointments")
        self.assertNotContains(response, "Synthetic chart appointment reason")
        self.assertNotContains(response, "Synthetic chart invoice item")
        self.assertNotContains(response, "Invoices and receipts")

    def test_patient_chart_returns_404_for_unknown_record(self):
        response = self.client.get(reverse("patient_detail", args=[999999]))
        self.assertEqual(response.status_code, 404)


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
        from datetime import datetime
        from django.utils import timezone

        Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date=timezone.make_aware(datetime(2030, 1, 1, 10, 0)),
        )
        form = AppointmentForm(data={
            "patient": self.patient.pk, "doctor": self.doctor.pk,
            "appointment_date": "2030-01-01T10:00",
            "duration_minutes": 30,
            "status": Appointment.Status.SCHEDULED, "reason": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("appointment_date", form.errors)

    def test_form_rejects_partially_overlapping_appointment(self):
        from datetime import datetime
        from django.utils import timezone

        start = timezone.make_aware(datetime(2030, 1, 1, 10, 0))
        Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            appointment_date=start,
            duration_minutes=45,
        )
        form = AppointmentForm(data={
            "patient": self.patient.pk,
            "doctor": self.doctor.pk,
            "appointment_date": "2030-01-01T10:30",
            "duration_minutes": 30,
            "status": Appointment.Status.SCHEDULED,
            "reason": "",
        })
        self.assertFalse(form.is_valid())
        self.assertIn("appointment_date", form.errors)

    def test_adjacent_appointments_are_allowed(self):
        from datetime import datetime
        from django.utils import timezone

        start = timezone.make_aware(datetime(2030, 1, 1, 10, 0))
        Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            appointment_date=start,
            duration_minutes=30,
        )
        form = AppointmentForm(data={
            "patient": self.patient.pk,
            "doctor": self.doctor.pk,
            "appointment_date": "2030-01-01T10:30",
            "duration_minutes": 30,
            "status": Appointment.Status.SCHEDULED,
            "reason": "",
        })
        self.assertTrue(form.is_valid(), form.errors)

    def test_appointment_duration_is_limited_to_five_through_240_minutes(self):
        appointment = Appointment(
            patient=self.patient,
            doctor=self.doctor,
            appointment_date="2030-01-01T10:00:00Z",
            duration_minutes=4,
        )
        with self.assertRaises(ValidationError):
            appointment.full_clean()

        appointment.duration_minutes = 241
        with self.assertRaises(ValidationError):
            appointment.full_clean()

    def test_api_rejects_partially_overlapping_appointment(self):
        from datetime import datetime, timedelta
        from django.utils import timezone

        start = timezone.make_aware(datetime(2030, 1, 1, 10, 0))
        Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            appointment_date=start,
            duration_minutes=45,
        )
        response = self.api_client.post(
            reverse("api-appointment-list"),
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "appointment_date": (start + timedelta(minutes=30)).isoformat(),
                "duration_minutes": 30,
                "status": Appointment.Status.SCHEDULED,
                "reason": "Synthetic overlap test",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("appointment_date", response.data)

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


class AdmissionWorkflowTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            first_name="Morgan", last_name="Inpatient"
        )
        self.ward_a = Ward.objects.create(
            name="Ward North", ward_type=Ward.WardType.GENERAL, capacity=2
        )
        self.ward_b = Ward.objects.create(
            name="Ward South", ward_type=Ward.WardType.GENERAL, capacity=2
        )
        self.bed_a = Bed.objects.create(ward=self.ward_a, bed_number="A-01")
        self.bed_b = Bed.objects.create(ward=self.ward_b, bed_number="B-01")

    def test_admit_assigns_bed_and_creates_audited_admission(self):
        from .services import admit_patient

        admission = admit_patient(
            patient=self.patient, bed=self.bed_a, actor=self.staff,
            reason="Synthetic administrative test",
        )
        self.patient.refresh_from_db()
        self.bed_a.refresh_from_db()
        self.assertEqual(admission.status, Admission.Status.ADMITTED)
        self.assertEqual(self.patient.assigned_bed_id, self.bed_a.pk)
        self.assertTrue(self.bed_a.is_occupied)
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff, model_label="patients.admission",
            object_pk=str(admission.pk), action="create",
        ).exists())

    def test_transfer_releases_old_bed_and_retains_transfer_history(self):
        from .services import admit_patient, transfer_admission

        admission = admit_patient(
            patient=self.patient, bed=self.bed_a, actor=self.staff, reason="Test"
        )
        transfer_admission(
            admission=admission, new_bed=self.bed_b, actor=self.staff,
            reason="Synthetic bed relocation",
        )
        self.patient.refresh_from_db()
        self.bed_a.refresh_from_db()
        self.bed_b.refresh_from_db()
        admission.refresh_from_db()
        self.assertEqual(admission.bed_id, self.bed_b.pk)
        self.assertEqual(admission.ward_id, self.ward_b.pk)
        self.assertEqual(self.patient.assigned_bed_id, self.bed_b.pk)
        self.assertFalse(self.bed_a.is_occupied)
        self.assertTrue(self.bed_b.is_occupied)
        transfer = AdmissionTransfer.objects.get(admission=admission)
        self.assertEqual(transfer.from_bed_id, self.bed_a.pk)
        self.assertEqual(transfer.to_bed_id, self.bed_b.pk)

    def test_discharge_releases_bed_but_retains_admission(self):
        from .services import admit_patient, discharge_admission

        admission = admit_patient(
            patient=self.patient, bed=self.bed_a, actor=self.staff, reason="Test"
        )
        discharge_admission(
            admission=admission, actor=self.staff,
            discharge_summary="Synthetic test closure",
        )
        admission.refresh_from_db()
        self.patient.refresh_from_db()
        self.bed_a.refresh_from_db()
        self.assertEqual(admission.status, Admission.Status.DISCHARGED)
        self.assertIsNotNone(admission.discharged_at)
        self.assertIsNone(self.patient.assigned_bed_id)
        self.assertFalse(self.bed_a.is_occupied)
        self.assertTrue(Admission.objects.filter(pk=admission.pk).exists())

    def test_second_active_admission_for_same_patient_is_rejected(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .services import admit_patient

        admit_patient(patient=self.patient, bed=self.bed_a, actor=self.staff)
        with self.assertRaises(DjangoValidationError):
            admit_patient(patient=self.patient, bed=self.bed_b, actor=self.staff)

    def test_occupied_bed_cannot_be_assigned_to_another_patient(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .services import admit_patient

        admit_patient(patient=self.patient, bed=self.bed_a, actor=self.staff)
        other = Patient.objects.create(first_name="Casey", last_name="Second")
        with self.assertRaises(DjangoValidationError):
            admit_patient(patient=other, bed=self.bed_a, actor=self.staff)

    def test_database_constraints_prevent_duplicate_active_admissions(self):
        from django.db import IntegrityError, transaction

        Admission.objects.create(
            patient=self.patient, ward=self.ward_a, bed=self.bed_a,
            admitted_by=self.staff,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Admission.objects.create(
                    patient=self.patient, ward=self.ward_a, bed=self.bed_b,
                    admitted_by=self.staff,
                )

    def test_admission_api_supports_admit_transfer_discharge(self):
        create = self.api_client.post(
            reverse("api-admission-list"),
            {"patient": self.patient.pk, "bed": self.bed_a.pk, "reason": "Synthetic API test"},
            format="json",
        )
        self.assertEqual(create.status_code, 201, create.data)
        admission_id = create.data["id"]

        moved = self.api_client.post(
            reverse("api-admission-transfer", args=[admission_id]),
            {"bed": self.bed_b.pk, "reason": "Synthetic API transfer"},
            format="json",
        )
        self.assertEqual(moved.status_code, 200, moved.data)
        self.assertEqual(moved.data["bed"], self.bed_b.pk)

        discharged = self.api_client.post(
            reverse("api-admission-discharge", args=[admission_id]),
            {"discharge_summary": "Synthetic API discharge"},
            format="json",
        )
        self.assertEqual(discharged.status_code, 200, discharged.data)
        self.assertEqual(discharged.data["status"], Admission.Status.DISCHARGED)
        self.assertIsNotNone(discharged.data["discharged_at"])

        self.patient.refresh_from_db()
        self.bed_a.refresh_from_db()
        self.bed_b.refresh_from_db()
        self.assertIsNone(self.patient.assigned_bed_id)
        self.assertFalse(self.bed_a.is_occupied)
        self.assertFalse(self.bed_b.is_occupied)

    def test_admission_api_does_not_allow_direct_delete_or_raw_update(self):
        from .services import admit_patient

        admission = admit_patient(
            patient=self.patient, bed=self.bed_a, actor=self.staff
        )
        delete = self.api_client.delete(
            reverse("api-admission-detail", args=[admission.pk])
        )
        update = self.api_client.patch(
            reverse("api-admission-detail", args=[admission.pk]),
            {"status": Admission.Status.DISCHARGED},
            format="json",
        )
        self.assertEqual(delete.status_code, 405)
        self.assertEqual(update.status_code, 405)

    def test_admission_api_actions_require_change_permission(self):
        from django.contrib.auth import get_user_model
        from .services import admit_patient

        admission = admit_patient(
            patient=self.patient, bed=self.bed_a, actor=self.staff
        )
        user = get_user_model().objects.create_user(
            username="read-only-admission", password="test-only-password", is_staff=True
        )
        user.user_permissions.add(Permission.objects.get(
            content_type__app_label="patients", codename="view_admission"
        ))
        client = APIClient()
        client.force_authenticate(user)
        response = client.post(
            reverse("api-admission-discharge", args=[admission.pk]),
            {"discharge_summary": "Not authorized"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        admission.refresh_from_db()
        self.assertEqual(admission.status, Admission.Status.ADMITTED)


    def test_patient_cannot_be_deactivated_while_admission_is_active(self):
        from .services import admit_patient

        admission = admit_patient(
            patient=self.patient, bed=self.bed_a, actor=self.staff, reason="Test"
        )
        response = self.client.post(
            reverse("patient_delete", args=[self.patient.pk])
        )
        self.assertRedirects(response, reverse("admission_list"))
        self.patient.refresh_from_db()
        self.bed_a.refresh_from_db()
        admission.refresh_from_db()
        self.assertTrue(self.patient.is_active)
        self.assertEqual(self.patient.assigned_bed_id, self.bed_a.pk)
        self.assertTrue(self.bed_a.is_occupied)
        self.assertEqual(admission.status, Admission.Status.ADMITTED)

    def test_model_rejects_direct_deactivation_of_active_admission(self):
        from django.core.exceptions import ValidationError as DjangoValidationError
        from .services import admit_patient

        admit_patient(patient=self.patient, bed=self.bed_a, actor=self.staff)
        self.patient.is_active = False
        with self.assertRaises(DjangoValidationError):
            self.patient.save(update_fields=("is_active",))



class InventoryWorkflowTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.item = SupplyItem.objects.create(
            name="Demo examination gloves",
            item_code="DEMO-GLOVE-01",
            category=SupplyItem.Category.PPE,
            unit_of_measure="box",
            reorder_level=5,
        )
        self.lot = SupplyLot.objects.create(
            item=self.item,
            lot_code="DEMO-LOT-001",
            storage_location="Demo store shelf A",
        )

    def test_receipt_and_issue_update_balance_and_keep_ledger(self):
        from .services import record_stock_movement

        receipt = record_stock_movement(
            lot=self.lot,
            movement_type=StockMovement.MovementType.RECEIPT,
            quantity=12,
            actor=self.staff,
            reference="DEMO-RECEIPT-001",
        )
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity_on_hand, 12)
        self.assertEqual(receipt.actor, self.staff)

        issue = record_stock_movement(
            lot=self.lot,
            movement_type=StockMovement.MovementType.ISSUE,
            quantity=4,
            actor=self.staff,
            reference="DEMO-ISSUE-001",
        )
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity_on_hand, 8)
        self.assertEqual(
            set(StockMovement.objects.filter(lot=self.lot).values_list("pk", flat=True)),
            {receipt.pk, issue.pk},
        )
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff,
            action="create",
            model_label="patients.stockmovement",
            object_pk=str(issue.pk),
        ).exists())

    def test_issue_cannot_reduce_stock_below_zero(self):
        from .services import record_stock_movement

        record_stock_movement(
            lot=self.lot,
            movement_type=StockMovement.MovementType.RECEIPT,
            quantity=3,
            actor=self.staff,
        )
        with self.assertRaises(ValidationError):
            record_stock_movement(
                lot=self.lot,
                movement_type=StockMovement.MovementType.ISSUE,
                quantity=4,
                actor=self.staff,
            )
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity_on_hand, 3)
        self.assertEqual(StockMovement.objects.filter(lot=self.lot).count(), 1)

    def test_inactive_item_rejects_stock_movement(self):
        from .services import record_stock_movement

        self.item.is_active = False
        self.item.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            record_stock_movement(
                lot=self.lot,
                movement_type=StockMovement.MovementType.RECEIPT,
                quantity=1,
                actor=self.staff,
            )
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity_on_hand, 0)

    def test_inventory_page_shows_balance_and_low_stock_warning(self):
        from .services import record_stock_movement

        record_stock_movement(
            lot=self.lot,
            movement_type=StockMovement.MovementType.RECEIPT,
            quantity=3,
            actor=self.staff,
        )
        response = self.client.get(reverse("inventory_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Demo examination gloves")
        self.assertContains(response, "Low stock")
        self.assertEqual(response.context["items"][0].on_hand, 3)

    def test_inventory_movement_web_form_records_receipt(self):
        response = self.client.post(
            reverse("stock_movement_add"),
            {
                "lot": self.lot.pk,
                "movement_type": StockMovement.MovementType.RECEIPT,
                "quantity": 9,
                "reference": "DEMO-WEB-RECEIPT",
                "notes": "Synthetic browser test",
            },
        )
        self.assertRedirects(response, reverse("inventory_list"))
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity_on_hand, 9)

    def test_stock_adjustments_require_explanatory_notes(self):
        from .forms import StockMovementForm

        base_data = {
            "lot": self.lot.pk,
            "movement_type": StockMovement.MovementType.ADJUSTMENT_OUT,
            "quantity": 1,
            "reference": "DEMO-COUNT",
            "notes": "",
        }
        form = StockMovementForm(data=base_data)
        self.assertFalse(form.is_valid())
        self.assertIn("notes", form.errors)

        base_data["notes"] = "Synthetic stock count correction"
        form = StockMovementForm(data=base_data)
        self.assertTrue(form.is_valid(), form.errors)

    def test_service_rejects_adjustment_without_explanation(self):
        from .services import record_stock_movement

        with self.assertRaises(ValidationError):
            record_stock_movement(
                lot=self.lot,
                movement_type=StockMovement.MovementType.ADJUSTMENT_IN,
                quantity=2,
                actor=self.staff,
                notes="",
            )
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity_on_hand, 0)
        self.assertEqual(StockMovement.objects.filter(lot=self.lot).count(), 0)

    def test_expired_lot_cannot_be_issued_but_can_be_written_off(self):
        from datetime import timedelta
        from django.utils import timezone
        from .services import record_stock_movement

        self.lot.expiry_date = timezone.localdate() - timedelta(days=1)
        self.lot.save(update_fields=("expiry_date",))
        record_stock_movement(
            lot=self.lot,
            movement_type=StockMovement.MovementType.RECEIPT,
            quantity=4,
            actor=self.staff,
        )
        with self.assertRaises(ValidationError):
            record_stock_movement(
                lot=self.lot,
                movement_type=StockMovement.MovementType.ISSUE,
                quantity=1,
                actor=self.staff,
            )
        record_stock_movement(
            lot=self.lot,
            movement_type=StockMovement.MovementType.ADJUSTMENT_OUT,
            quantity=4,
            actor=self.staff,
            notes="Synthetic expired stock write-off",
        )
        self.lot.refresh_from_db()
        self.assertEqual(self.lot.quantity_on_hand, 0)

    def test_demo_data_command_is_idempotent_and_synthetic(self):
        call_command("load_hims_demo_data")
        call_command("load_hims_demo_data")
        self.assertEqual(Patient.objects.filter(
            first_name="Demo", last_name="Patient Alpha"
        ).count(), 1)
        self.assertEqual(Appointment.objects.filter(
            reason="Synthetic demo appointment only"
        ).count(), 1)
        self.assertEqual(StockMovement.objects.filter(
            reference="DEMO-INITIAL-RECEIPT"
        ).count(), 1)
        self.assertEqual(Admission.objects.filter(
            patient__first_name="Demo",
            patient__last_name="Patient Alpha",
            status=Admission.Status.ADMITTED,
        ).count(), 1)

    def test_stores_role_is_provisioned_with_stock_permissions(self):
        call_command("setup_hims_roles")
        stores = Group.objects.get(name="HIMS Stores")
        codenames = set(stores.permissions.values_list("codename", flat=True))
        self.assertIn("view_supplyitem", codenames)
        self.assertIn("add_supplylot", codenames)
        self.assertIn("add_stockmovement", codenames)


class InventoryAuthorizationTests(TestCase):
    def test_staff_without_inventory_permission_is_denied(self):
        user = get_user_model().objects.create_user(
            username="no-inventory-permission",
            password="test-only-password",
            is_staff=True,
        )
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("inventory_list")).status_code, 403)


class ClinicQueueAndEncounterTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            first_name="Clinic", last_name="Patient"
        )
        self.department = Department.objects.create(name="General Practice")
        self.doctor = Doctor.objects.create(
            first_name="Taylor", last_name="Clinician",
            department=self.department, specialization="Family medicine",
            phone="03000000000", is_available=True,
        )

    def test_check_in_allocates_sequential_daily_tokens(self):
        from datetime import datetime
        from django.utils import timezone
        from .clinic_services import check_in_patient

        arrived_at = timezone.make_aware(datetime(2030, 1, 1, 10, 0))
        first = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff,
            reason="Synthetic walk-in", arrived_at=arrived_at,
        )
        second = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff,
            reason="Synthetic second visit", arrived_at=arrived_at,
        )
        self.assertEqual((first.queue_number, second.queue_number), (1, 2))
        self.assertEqual(first.queue_date, second.queue_date)
        self.assertEqual(first.status, ClinicQueueEntry.Status.WAITING)
        self.assertTrue(AuditEvent.objects.filter(
            model_label="patients.clinicqueueentry", object_pk=str(first.pk),
            action="create", actor=self.staff,
        ).exists())

    def test_check_in_rejects_inactive_patient_and_unavailable_doctor(self):
        from .clinic_services import check_in_patient

        self.patient.is_active = False
        self.patient.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            check_in_patient(
                patient=self.patient, doctor=self.doctor, actor=self.staff
            )
        self.patient.is_active = True
        self.patient.save(update_fields=("is_active",))
        self.doctor.is_available = False
        self.doctor.save(update_fields=("is_available",))
        with self.assertRaises(ValidationError):
            check_in_patient(
                patient=self.patient, doctor=self.doctor, actor=self.staff
            )

    def test_scheduled_appointment_can_only_be_checked_in_once(self):
        from datetime import datetime
        from django.utils import timezone
        from .clinic_services import check_in_patient

        appointment = Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date=timezone.make_aware(datetime(2030, 1, 1, 10, 0)),
        )
        check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff,
            appointment=appointment,
            arrived_at=timezone.make_aware(datetime(2030, 1, 1, 9, 45)),
        )
        with self.assertRaises(ValidationError):
            check_in_patient(
                patient=self.patient, doctor=self.doctor, actor=self.staff,
                appointment=appointment,
                arrived_at=timezone.make_aware(datetime(2030, 1, 1, 9, 50)),
            )

    def test_queue_state_machine_requires_signed_encounter_to_complete(self):
        from .clinic_services import (
            check_in_patient, save_encounter_draft, sign_clinical_encounter,
            transition_queue_entry,
        )

        entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff
        )
        with self.assertRaises(ValidationError):
            transition_queue_entry(
                queue_entry=entry, target_status=ClinicQueueEntry.Status.IN_CONSULTATION,
                actor=self.staff,
            )
        transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.CALLED,
            actor=self.staff,
        )
        entry = transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.IN_CONSULTATION,
            actor=self.staff,
        )
        encounter = ClinicalEncounter.objects.get(queue_entry=entry)
        with self.assertRaises(ValidationError):
            transition_queue_entry(
                queue_entry=entry, target_status=ClinicQueueEntry.Status.COMPLETED,
                actor=self.staff,
            )
        encounter = save_encounter_draft(
            encounter=encounter, actor=self.staff,
            cleaned_data={
                "chief_complaint": "Synthetic test concern",
                "assessment": "Clinician-entered test assessment",
                "plan": "Clinician-entered test plan",
            },
        )
        encounter = sign_clinical_encounter(encounter=encounter, actor=self.staff)
        entry.refresh_from_db()
        self.assertEqual(encounter.status, ClinicalEncounter.Status.SIGNED)
        self.assertEqual(encounter.signed_by, self.staff)
        self.assertIsNotNone(encounter.signed_at)
        self.assertEqual(entry.status, ClinicQueueEntry.Status.COMPLETED)
        self.assertIsNotNone(entry.completed_at)

    def test_encounter_cannot_be_signed_without_assessment_and_plan(self):
        from .clinic_services import (
            check_in_patient, transition_queue_entry, sign_clinical_encounter,
        )

        entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff
        )
        transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.CALLED,
            actor=self.staff,
        )
        transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.IN_CONSULTATION,
            actor=self.staff,
        )
        encounter = ClinicalEncounter.objects.get(queue_entry=entry)
        with self.assertRaises(ValidationError):
            sign_clinical_encounter(encounter=encounter, actor=self.staff)

    def test_signed_encounter_is_immutable_in_draft_service(self):
        from .clinic_services import (
            check_in_patient, save_encounter_draft, sign_clinical_encounter,
            transition_queue_entry,
        )

        entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff
        )
        transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.CALLED,
            actor=self.staff,
        )
        transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.IN_CONSULTATION,
            actor=self.staff,
        )
        encounter = ClinicalEncounter.objects.get(queue_entry=entry)
        encounter = save_encounter_draft(
            encounter=encounter, actor=self.staff,
            cleaned_data={"assessment": "Test assessment", "plan": "Test plan"},
        )
        encounter = sign_clinical_encounter(encounter=encounter, actor=self.staff)
        with self.assertRaises(ValidationError):
            save_encounter_draft(
                encounter=encounter, actor=self.staff,
                cleaned_data={"plan": "Attempted modification"},
            )
        encounter.plan = "Direct ORM edit attempt"
        with self.assertRaises(ValidationError):
            encounter.save()

    def test_clinic_pages_require_permissions_and_action_is_post_only(self):
        from .clinic_services import check_in_patient

        self.assertEqual(self.client.get(reverse("clinic_queue")).status_code, 200)
        self.assertEqual(self.client.get(reverse("clinic_check_in")).status_code, 200)
        entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff
        )
        response = self.client.get(
            reverse("clinic_queue_action", args=[entry.pk, "call"])
        )
        self.assertEqual(response.status_code, 405)

    def test_nursing_role_has_patient_admission_and_observation_permissions(self):
        call_command("setup_hims_roles")
        nursing = Group.objects.get(name="HIMS Nursing")
        codenames = set(nursing.permissions.values_list("codename", flat=True))
        self.assertIn("view_patient", codenames)
        self.assertIn("view_admission", codenames)
        self.assertIn("view_nursingobservation", codenames)
        self.assertIn("add_nursingobservation", codenames)
        self.assertNotIn("change_nursingobservation", codenames)
        self.assertNotIn("delete_nursingobservation", codenames)

    def test_clinician_role_includes_encounter_workflow_permissions(self):
        call_command("setup_hims_roles")
        clinicians = Group.objects.get(name="HIMS Clinicians")
        codenames = set(clinicians.permissions.values_list("codename", flat=True))
        self.assertIn("view_clinicalencounter", codenames)
        self.assertIn("add_clinicalencounter", codenames)
        self.assertIn("change_clinicalencounter", codenames)
        self.assertIn("change_clinicqueueentry", codenames)
        self.assertIn("add_clinicalencounteraddendum", codenames)


    def test_signing_linked_visit_completes_scheduled_appointment(self):
        from django.utils import timezone
        from .clinic_services import (
            check_in_patient, save_encounter_draft, sign_clinical_encounter,
            transition_queue_entry,
        )

        appointment = Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date=timezone.now(),
        )
        entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff,
            appointment=appointment,
        )
        transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.CALLED,
            actor=self.staff,
        )
        transition_queue_entry(
            queue_entry=entry, target_status=ClinicQueueEntry.Status.IN_CONSULTATION,
            actor=self.staff,
        )
        encounter = ClinicalEncounter.objects.get(queue_entry=entry)
        encounter = save_encounter_draft(
            encounter=encounter, actor=self.staff,
            cleaned_data={"assessment": "Synthetic assessment", "plan": "Synthetic plan"},
        )
        sign_clinical_encounter(encounter=encounter, actor=self.staff)
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, Appointment.Status.COMPLETED)


    def test_rest_api_check_in_queue_and_sign_encounter(self):
        queue_url = reverse("api-clinic-queue-list")
        created = self.api_client.post(
            queue_url,
            {"patient": self.patient.pk, "doctor": self.doctor.pk, "reason": "Synthetic API walk-in"},
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        entry_id = created.data["id"]
        self.assertEqual(created.data["queue_number"], 1)

        called = self.api_client.post(
            reverse("api-clinic-queue-call", args=[entry_id]), {}, format="json"
        )
        self.assertEqual(called.status_code, 200, called.data)
        started = self.api_client.post(
            reverse("api-clinic-queue-start", args=[entry_id]), {}, format="json"
        )
        self.assertEqual(started.status_code, 200, started.data)
        encounter_id = started.data["encounter_id"]
        self.assertTrue(encounter_id)

        updated = self.api_client.patch(
            reverse("api-clinical-encounter-detail", args=[encounter_id]),
            {"assessment": "Clinician-entered API assessment", "plan": "Clinician-entered API plan"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        signed = self.api_client.post(
            reverse("api-clinical-encounter-sign", args=[encounter_id]),
            {}, format="json",
        )
        self.assertEqual(signed.status_code, 200, signed.data)
        self.assertEqual(signed.data["status"], ClinicalEncounter.Status.SIGNED)

        queue = self.api_client.get(queue_url)
        self.assertEqual(queue.status_code, 200)
        self.assertEqual(queue.data["results"][0]["status"], ClinicQueueEntry.Status.COMPLETED)

    def test_queue_api_rejects_invalid_date_filter(self):
        response = self.api_client.get(reverse("api-clinic-queue-list"), {"date": "not-a-date"})
        self.assertEqual(response.status_code, 400)


    def test_cancel_and_no_show_release_scheduled_appointment_slots(self):
        from django.utils import timezone
        from .clinic_services import check_in_patient, transition_queue_entry

        appointment_time = timezone.now().replace(second=0, microsecond=0)
        first_appointment = Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date=appointment_time,
        )
        first_entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff,
            appointment=first_appointment,
        )
        transition_queue_entry(
            queue_entry=first_entry, target_status=ClinicQueueEntry.Status.CANCELLED,
            actor=self.staff,
        )
        first_appointment.refresh_from_db()
        self.assertEqual(first_appointment.status, Appointment.Status.CANCELLED)

        second_appointment = Appointment.objects.create(
            patient=self.patient, doctor=self.doctor,
            appointment_date=appointment_time,
        )
        second_entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff,
            appointment=second_appointment,
        )
        transition_queue_entry(
            queue_entry=second_entry, target_status=ClinicQueueEntry.Status.NO_SHOW,
            actor=self.staff,
        )
        second_appointment.refresh_from_db()
        self.assertEqual(second_appointment.status, Appointment.Status.NO_SHOW)


class ClinicBillingTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            first_name="Billing", last_name="Patient"
        )
        self.department = Department.objects.create(name="Billing Test Department")
        self.doctor = Doctor.objects.create(
            first_name="Taylor", last_name="Billing",
            department=self.department, specialization="General practice",
            phone="03000000000",
        )
        self.encounter = ClinicalEncounter.objects.create(
            patient=self.patient, doctor=self.doctor, authored_by=self.staff,
        )
        self.catalog_item = BillingCatalogItem.objects.create(
            item_code="CONSULT-DEMO-01",
            name="Demo consultation",
            category=BillingCatalogItem.Category.CONSULTATION,
            default_price=Decimal("150.00"),
            currency_code="PKR",
        )

    def add_charge(self, item=None, quantity=1):
        from .billing_services import add_encounter_charge

        return add_encounter_charge(
            encounter=self.encounter,
            billing_item=item or self.catalog_item,
            quantity=quantity,
            actor=self.staff,
        )

    def make_invoice(self):
        from .billing_services import create_invoice_from_encounter

        self.add_charge(quantity=2)
        return create_invoice_from_encounter(
            encounter=self.encounter, actor=self.staff
        )

    def test_charge_uses_catalogue_price_snapshot(self):
        charge = self.add_charge(quantity=2)
        self.assertEqual(charge.unit_price, Decimal("150.00"))
        self.assertEqual(charge.line_total, Decimal("300.00"))
        self.catalog_item.default_price = Decimal("175.00")
        self.catalog_item.save(update_fields=("default_price",))
        charge.refresh_from_db()
        self.assertEqual(charge.unit_price, Decimal("150.00"))
        self.assertEqual(charge.line_total, Decimal("300.00"))

    def test_charge_currency_snapshot_survives_catalogue_currency_change(self):
        self.add_charge()
        self.catalog_item.currency_code = "USD"
        self.catalog_item.save(update_fields=("currency_code",))
        from .billing_services import create_invoice_from_encounter

        invoice = create_invoice_from_encounter(
            encounter=self.encounter, actor=self.staff
        )
        self.assertEqual(invoice.currency_code, "PKR")

    def test_void_requires_reason_and_excludes_charge_from_invoice(self):
        from .billing_services import create_invoice_from_encounter, void_encounter_charge

        charge = self.add_charge(quantity=3)
        with self.assertRaises(ValidationError):
            void_encounter_charge(charge=charge, reason="", actor=self.staff)
        void_encounter_charge(
            charge=charge, reason="Duplicate synthetic charge", actor=self.staff
        )
        charge.refresh_from_db()
        self.assertEqual(charge.status, EncounterCharge.Status.VOIDED)
        with self.assertRaises(ValidationError):
            create_invoice_from_encounter(
                encounter=self.encounter, actor=self.staff
            )

    def test_invoice_generation_snapshots_posted_charges_once(self):
        from .billing_services import create_invoice_from_encounter, void_encounter_charge

        first = self.add_charge(quantity=2)
        second_item = BillingCatalogItem.objects.create(
            item_code="LAB-DEMO-01",
            name="Demo laboratory service",
            category=BillingCatalogItem.Category.LABORATORY,
            default_price=Decimal("75.50"),
            currency_code="PKR",
        )
        second = self.add_charge(item=second_item, quantity=2)
        third = self.add_charge(quantity=1)
        void_encounter_charge(
            charge=third, reason="Synthetic duplicate", actor=self.staff
        )

        invoice = create_invoice_from_encounter(
            encounter=self.encounter, actor=self.staff
        )
        first.refresh_from_db()
        second.refresh_from_db()
        third.refresh_from_db()
        self.assertEqual(invoice.patient_id, self.patient.pk)
        self.assertEqual(invoice.encounter_id, self.encounter.pk)
        self.assertEqual(invoice.currency_code, "PKR")
        self.assertEqual(invoice.items.count(), 2)
        self.assertEqual(invoice.total_amount(), Decimal("451.00"))
        self.assertEqual(first.status, EncounterCharge.Status.INVOICED)
        self.assertEqual(second.status, EncounterCharge.Status.INVOICED)
        self.assertEqual(first.invoice_id, invoice.pk)
        self.assertEqual(third.status, EncounterCharge.Status.VOIDED)
        with self.assertRaises(ValidationError):
            create_invoice_from_encounter(
                encounter=self.encounter, actor=self.staff
            )

    def test_payment_supports_partial_and_full_settlement(self):
        from .billing_services import record_invoice_payment

        invoice = self.make_invoice()
        first = record_invoice_payment(
            invoice=invoice, amount=Decimal("100.00"),
            payment_method="Cash", reference="COUNTER-DEMO-001",
            actor=self.staff,
        )
        invoice.refresh_from_db()
        self.assertEqual(first.amount, Decimal("100.00"))
        self.assertFalse(invoice.is_paid)
        self.assertEqual(invoice.payment_method, "")
        self.assertEqual(invoice.paid_amount(), Decimal("100.00"))
        self.assertEqual(invoice.balance_due(), Decimal("200.00"))

        second = record_invoice_payment(
            invoice=invoice, amount=Decimal("200.00"),
            payment_method="Cheque", reference="CHEQUE-DEMO-002",
            actor=self.staff,
        )
        invoice.refresh_from_db()
        self.assertEqual(second.amount, Decimal("200.00"))
        self.assertTrue(invoice.is_paid)
        self.assertEqual(invoice.payment_method, "Cheque")
        self.assertEqual(invoice.balance_due(), Decimal("0.00"))
        self.assertEqual(invoice.payments.count(), 2)

    def test_overpayment_and_unsupported_method_are_rejected(self):
        from .billing_services import record_invoice_payment

        invoice = self.make_invoice()
        with self.assertRaises(ValidationError):
            record_invoice_payment(
                invoice=invoice, amount=Decimal("300.01"),
                payment_method="Cash", actor=self.staff,
            )
        with self.assertRaises(ValidationError):
            record_invoice_payment(
                invoice=invoice, amount=Decimal("10.00"),
                payment_method="Online wallet", actor=self.staff,
            )
        self.assertEqual(invoice.payments.count(), 0)
        invoice.refresh_from_db()
        self.assertFalse(invoice.is_paid)

    def test_invoiced_charges_and_payment_receipts_are_immutable(self):
        from .billing_services import record_invoice_payment

        invoice = self.make_invoice()
        charge = EncounterCharge.objects.get(encounter=self.encounter)
        charge.description = "Attempted edit"
        with self.assertRaises(ValidationError):
            charge.save()
        payment = record_invoice_payment(
            invoice=invoice, amount=Decimal("50.00"),
            payment_method="Cash", actor=self.staff,
        )
        payment.reference = "Changed receipt"
        with self.assertRaises(ValidationError):
            payment.save()
        with self.assertRaises(ValidationError):
            payment.delete()

    def test_billing_pages_and_payment_post(self):
        from .billing_services import create_invoice_from_encounter

        self.add_charge(quantity=2)
        invoice = create_invoice_from_encounter(
            encounter=self.encounter, actor=self.staff
        )
        self.assertEqual(self.client.get(reverse("billing_dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("billing_catalog")).status_code, 200)
        self.assertEqual(self.client.get(reverse("billing_encounter_list")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("encounter_billing", args=[self.encounter.pk])).status_code,
            200,
        )
        response = self.client.post(
            reverse("invoice_payment_add", args=[invoice.pk]),
            {"amount": "300.00", "payment_method": "Cash", "reference": "UI-RECEIPT"},
        )
        self.assertRedirects(response, reverse("invoice_detail", args=[invoice.pk]))
        invoice.refresh_from_db()
        self.assertTrue(invoice.is_paid)
        self.assertEqual(invoice.payments.count(), 1)

    def test_billing_role_can_work_charges_without_clinical_note_access(self):
        call_command("setup_hims_roles")
        billing = Group.objects.get(name="HIMS Billing")
        codenames = set(billing.permissions.values_list("codename", flat=True))
        self.assertIn("view_encountercharge", codenames)
        self.assertIn("add_encountercharge", codenames)
        self.assertIn("change_encountercharge", codenames)
        self.assertIn("add_invoice", codenames)
        self.assertIn("add_invoicepayment", codenames)
        self.assertNotIn("view_clinicalencounter", codenames)


class LaboratoryWorkflowTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        self.patient = Patient.objects.create(
            first_name="Laboratory", last_name="Patient"
        )
        self.department = Department.objects.create(name="Lab Test Department")
        self.doctor = Doctor.objects.create(
            first_name="Taylor", last_name="Ordering",
            department=self.department, specialization="General practice",
            phone="03000000000",
        )
        from django.utils import timezone
        self.encounter = ClinicalEncounter.objects.create(
            patient=self.patient, doctor=self.doctor,
            status=ClinicalEncounter.Status.SIGNED,
            signed_at=timezone.now(), authored_by=self.staff, signed_by=self.staff,
        )
        self.test_a = LabTestCatalog.objects.create(
            code="CBC-DEMO", name="Synthetic full blood count",
            specimen_type="EDTA blood", result_unit="x10^9/L",
            reference_range="Synthetic reference text",
        )
        self.test_b = LabTestCatalog.objects.create(
            code="GLU-DEMO", name="Synthetic glucose",
            specimen_type="Fluoride plasma", result_unit="mmol/L",
            reference_range="Synthetic reference text",
        )

    def create_order(self, tests=None):
        from .lab_services import create_lab_order

        return create_lab_order(
            patient=self.patient, ordering_doctor=self.doctor,
            encounter=self.encounter, tests=tests or [self.test_a, self.test_b],
            actor=self.staff, clinical_notes="Synthetic laboratory workflow test",
        )

    def test_lab_order_snapshots_active_tests_and_assigns_accessions(self):
        order = self.create_order()
        items = list(order.items.order_by("pk"))
        self.assertEqual(order.status, LabOrder.Status.ORDERED)
        self.assertEqual(len(items), 2)
        self.assertTrue(all(item.accession_number.startswith("LAB-") for item in items))
        self.assertEqual(items[0].specimen_type, self.test_a.specimen_type)
        self.assertEqual(items[0].reference_range_snapshot, self.test_a.reference_range)
        self.assertEqual(items[0].status, LabOrderItem.Status.ORDERED)
        self.assertTrue(AuditEvent.objects.filter(
            model_label="patients.laborder", object_pk=str(order.pk),
            actor=self.staff, action="create",
        ).exists())

    def test_lab_order_rejects_inactive_patient_or_inactive_test(self):
        from .lab_services import create_lab_order

        self.test_a.is_active = False
        self.test_a.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            create_lab_order(
                patient=self.patient, ordering_doctor=self.doctor,
                tests=[self.test_a], actor=self.staff,
            )
        self.test_a.is_active = True
        self.test_a.save(update_fields=("is_active",))
        self.patient.is_active = False
        self.patient.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            create_lab_order(
                patient=self.patient, ordering_doctor=self.doctor,
                tests=[self.test_a], actor=self.staff,
            )

    def test_sample_result_and_independent_verification_lifecycle(self):
        from .lab_services import (
            collect_lab_sample, enter_lab_result, start_lab_processing,
            verify_lab_result,
        )

        order = self.create_order(tests=[self.test_a])
        item = order.items.get()
        with self.assertRaises(ValidationError):
            enter_lab_result(
                item=item, result_value="Test value", actor=self.staff,
            )
        item = collect_lab_sample(item=item, actor=self.staff)
        self.assertEqual(item.status, LabOrderItem.Status.COLLECTED)
        item = start_lab_processing(item=item, actor=self.staff)
        self.assertEqual(item.status, LabOrderItem.Status.IN_PROGRESS)
        item = enter_lab_result(
            item=item, result_value="12.4", result_notes="Synthetic result entry",
            actor=self.staff,
        )
        self.assertEqual(item.status, LabOrderItem.Status.RESULTED)
        with self.assertRaises(ValidationError):
            verify_lab_result(item=item, actor=self.staff)
        verifier = get_user_model().objects.create_user(
            username="independent-lab-verifier", password="test-only-password",
        )
        item = verify_lab_result(item=item, actor=verifier)
        order.refresh_from_db()
        self.assertEqual(item.status, LabOrderItem.Status.VERIFIED)
        self.assertEqual(item.result_value, "12.4")
        self.assertEqual(item.resulted_by, self.staff)
        self.assertEqual(item.verified_by, verifier)
        self.assertIsNotNone(item.verified_at)
        self.assertEqual(order.status, LabOrder.Status.COMPLETED)

    def test_verified_results_are_immutable(self):
        from .lab_services import (
            collect_lab_sample, enter_lab_result, start_lab_processing,
            verify_lab_result,
        )

        item = self.create_order(tests=[self.test_a]).items.get()
        collect_lab_sample(item=item, actor=self.staff)
        start_lab_processing(item=item, actor=self.staff)
        enter_lab_result(item=item, result_value="Synthetic result", actor=self.staff)
        verifier = get_user_model().objects.create_user(
            username="lab-verifier-immutable", password="test-only-password",
        )
        item = verify_lab_result(item=item, actor=verifier)
        item.result_value = "Edited result"
        with self.assertRaises(ValidationError):
            item.save()
        with self.assertRaises(ValidationError):
            item.delete()

    def test_cancel_order_requires_reason_and_retains_items(self):
        from .lab_services import cancel_lab_order

        order = self.create_order()
        with self.assertRaises(ValidationError):
            cancel_lab_order(order=order, actor=self.staff, reason="")
        cancel_lab_order(
            order=order, actor=self.staff, reason="Synthetic duplicate order",
        )
        order.refresh_from_db()
        self.assertEqual(order.status, LabOrder.Status.CANCELLED)
        self.assertEqual(order.items.count(), 2)
        self.assertTrue(all(
            item.status == LabOrderItem.Status.CANCELLED for item in order.items.all()
        ))

    def test_order_cannot_be_cancelled_after_results_are_entered(self):
        from .lab_services import (
            cancel_lab_order, collect_lab_sample, enter_lab_result, start_lab_processing,
        )

        order = self.create_order(tests=[self.test_a])
        item = order.items.get()
        collect_lab_sample(item=item, actor=self.staff)
        start_lab_processing(item=item, actor=self.staff)
        enter_lab_result(item=item, result_value="Synthetic value", actor=self.staff)
        with self.assertRaises(ValidationError):
            cancel_lab_order(
                order=order, actor=self.staff, reason="Attempted cancellation",
            )
        order.refresh_from_db()
        self.assertEqual(order.status, LabOrder.Status.IN_PROGRESS)

    def test_lab_ui_order_creation_and_detail(self):
        order = self.create_order(tests=[self.test_a])
        self.assertEqual(self.client.get(reverse("lab_order_list")).status_code, 200)
        self.assertEqual(
            self.client.get(reverse("lab_order_detail", args=[order.pk])).status_code,
            200,
        )
        response = self.client.post(
            reverse("lab_order_add"),
            {
                "patient": self.patient.pk,
                "ordering_doctor": self.doctor.pk,
                "encounter": self.encounter.pk,
                "tests": [self.test_b.pk],
                "clinical_notes": "Synthetic browser order",
            },
        )
        second_order = LabOrder.objects.exclude(pk=order.pk).get()
        self.assertRedirects(
            response, reverse("lab_order_detail", args=[second_order.pk])
        )
        self.assertEqual(LabOrder.objects.count(), 2)

    def test_lab_role_can_verify_but_clinicians_only_view_results(self):
        call_command("setup_hims_roles")
        laboratory = Group.objects.get(name="HIMS Laboratory")
        lab_codes = set(laboratory.permissions.values_list("codename", flat=True))
        self.assertIn("view_laborder", lab_codes)
        self.assertIn("change_laborderitem", lab_codes)
        self.assertIn("verify_laborderitem", lab_codes)
        clinicians = Group.objects.get(name="HIMS Clinicians")
        clinician_codes = set(clinicians.permissions.values_list("codename", flat=True))
        self.assertIn("add_laborder", clinician_codes)
        self.assertIn("view_laborderitem", clinician_codes)
        self.assertNotIn("verify_laborderitem", clinician_codes)


    def test_clinician_sees_only_verified_results_in_workspace_and_admin(self):
        from .lab_services import (
            collect_lab_sample, enter_lab_result, start_lab_processing,
            verify_lab_result,
        )

        order = self.create_order(tests=[self.test_a])
        item = order.items.get()
        collect_lab_sample(item=item, actor=self.staff)
        start_lab_processing(item=item, actor=self.staff)
        enter_lab_result(
            item=item, result_value="HIDDEN-UNVERIFIED-RESULT",
            actor=self.staff,
        )
        reader = get_user_model().objects.create_user(
            username="clinician-lab-reader", password="test-only-password",
            is_staff=True,
        )
        reader_permissions = Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("view_patient", "view_laborder", "view_laborderitem"),
        )
        reader.user_permissions.add(*reader_permissions)
        self.client.force_login(reader)

        detail = self.client.get(reverse("lab_order_detail", args=[order.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertNotContains(detail, "HIDDEN-UNVERIFIED-RESULT")
        self.assertContains(detail, "awaiting independent verification")

        admin_list = self.client.get(reverse("admin:patients_laborderitem_changelist"))
        self.assertEqual(admin_list.status_code, 200)
        self.assertNotContains(admin_list, "HIDDEN-UNVERIFIED-RESULT")

        verifier = get_user_model().objects.create_user(
            username="clinician-lab-verifier", password="test-only-password",
        )
        verify_lab_result(item=item, actor=verifier)
        detail = self.client.get(reverse("lab_order_detail", args=[order.pk]))
        self.assertContains(detail, "HIDDEN-UNVERIFIED-RESULT")


    def test_lab_order_rejects_mixed_inactive_and_duplicate_test_selections(self):
        from .lab_services import create_lab_order

        self.test_b.is_active = False
        self.test_b.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            create_lab_order(
                patient=self.patient, ordering_doctor=self.doctor,
                tests=[self.test_a, self.test_b], actor=self.staff,
            )
        self.test_b.is_active = True
        self.test_b.save(update_fields=("is_active",))
        with self.assertRaises(ValidationError):
            create_lab_order(
                patient=self.patient, ordering_doctor=self.doctor,
                tests=[self.test_a, self.test_a], actor=self.staff,
            )
        self.assertEqual(LabOrder.objects.count(), 0)



class NursingObservationWorkflowTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        from .services import admit_patient

        self.patient = Patient.objects.create(
            first_name="Nursing", last_name="Synthetic Patient"
        )
        self.ward = Ward.objects.create(
            name="Nursing Test Ward",
            ward_type=Ward.WardType.GENERAL,
            capacity=2,
        )
        self.bed = Bed.objects.create(ward=self.ward, bed_number="N-01")
        self.admission = admit_patient(
            patient=self.patient,
            bed=self.bed,
            actor=self.staff,
            reason="Synthetic nursing workflow test",
        )

    def observation_data(self):
        return {
            "temperature_c": Decimal("36.8"),
            "heart_rate_bpm": 72,
            "respiratory_rate_bpm": 16,
            "systolic_bp_mmhg": 118,
            "diastolic_bp_mmhg": 76,
            "oxygen_saturation_percent": Decimal("98.00"),
            "pain_score": 2,
            "notes": "Synthetic observation entry.",
        }

    def test_service_records_attributed_observation_and_audit_event(self):
        from .nursing_services import record_nursing_observation

        observation = record_nursing_observation(
            admission=self.admission,
            actor=self.staff,
            cleaned_data=self.observation_data(),
        )
        self.assertEqual(observation.admission, self.admission)
        self.assertEqual(observation.recorded_by, self.staff)
        self.assertEqual(observation.heart_rate_bpm, 72)
        self.assertTrue(AuditEvent.objects.filter(
            actor=self.staff,
            action="create",
            model_label="patients.nursingobservation",
            object_pk=str(observation.pk),
        ).exists())

    def test_observation_rejects_missing_measurements_and_notes(self):
        observation = NursingObservation(
            admission=self.admission,
            recorded_by=self.staff,
        )
        with self.assertRaises(ValidationError):
            observation.full_clean()

    def test_blood_pressure_values_must_be_a_valid_pair(self):
        data = self.observation_data()
        data["diastolic_bp_mmhg"] = None
        observation = NursingObservation(
            admission=self.admission,
            recorded_by=self.staff,
            **data,
        )
        with self.assertRaises(ValidationError):
            observation.full_clean()

        data = self.observation_data()
        data["systolic_bp_mmhg"] = 70
        data["diastolic_bp_mmhg"] = 90
        observation = NursingObservation(
            admission=self.admission,
            recorded_by=self.staff,
            **data,
        )
        with self.assertRaises(ValidationError):
            observation.full_clean()

    def test_observation_is_immutable_through_model_save_and_delete(self):
        from .nursing_services import record_nursing_observation

        observation = record_nursing_observation(
            admission=self.admission,
            actor=self.staff,
            cleaned_data=self.observation_data(),
        )
        observation.notes = "Attempted overwrite."
        with self.assertRaises(ValidationError):
            observation.save()
        with self.assertRaises(ValidationError):
            observation.delete()
        observation.refresh_from_db()
        self.assertEqual(observation.notes, "Synthetic observation entry.")

    def test_web_nursing_station_and_observation_form(self):
        self.assertEqual(
            self.client.get(reverse("nursing_station")).status_code,
            200,
        )
        response = self.client.post(
            reverse("nursing_observation_add", args=[self.admission.pk]),
            {
                "temperature_c": "36.8",
                "heart_rate_bpm": "72",
                "respiratory_rate_bpm": "16",
                "systolic_bp_mmhg": "118",
                "diastolic_bp_mmhg": "76",
                "oxygen_saturation_percent": "98.00",
                "pain_score": "2",
                "notes": "Synthetic browser nursing note.",
            },
        )
        self.assertRedirects(
            response,
            reverse("admission_detail", args=[self.admission.pk]),
        )
        self.assertEqual(NursingObservation.objects.filter(
            admission=self.admission
        ).count(), 1)
        detail = self.client.get(
            reverse("admission_detail", args=[self.admission.pk])
        )
        self.assertContains(detail, "Synthetic browser nursing note.")
        self.assertContains(detail, "36.8")

    def test_api_create_list_and_disallow_update_delete(self):
        created = self.api_client.post(
            reverse("api-nursing-observation-list"),
            {
                "admission": self.admission.pk,
                "temperature_c": "36.7",
                "heart_rate_bpm": 70,
                "notes": "Synthetic API nursing observation.",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        observation_id = created.data["id"]
        self.assertEqual(created.data["recorded_by"], self.staff.pk)

        listed = self.api_client.get(
            reverse("api-nursing-observation-list"),
            {"admission": self.admission.pk},
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["count"], 1)

        updated = self.api_client.patch(
            reverse("api-nursing-observation-detail", args=[observation_id]),
            {"notes": "Attempt to overwrite"},
            format="json",
        )
        deleted = self.api_client.delete(
            reverse("api-nursing-observation-detail", args=[observation_id])
        )
        self.assertEqual(updated.status_code, 403)
        self.assertEqual(deleted.status_code, 405)

    def test_nursing_station_requires_admission_view_permission(self):
        reader = get_user_model().objects.create_user(
            username="nursing-without-admission-view",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("view_patient", "view_nursingobservation"),
        ))
        client = Client()
        client.force_login(reader)
        response = client.get(reverse("nursing_station"))
        self.assertEqual(response.status_code, 403)

    def test_admission_detail_hides_observations_without_nursing_view_permission(self):
        reader = get_user_model().objects.create_user(
            username="admission-reader-no-nursing",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("view_patient", "view_admission"),
        ))
        client = self.client_class()
        client.force_login(reader)
        response = client.get(reverse("admission_detail", args=[self.admission.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Nursing observations")

    def test_nursing_create_requires_admission_view_permission(self):
        reader = get_user_model().objects.create_user(
            username="nursing-creator-no-admission-view",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("view_patient", "add_nursingobservation"),
        ))
        client = APIClient()
        client.force_authenticate(reader)
        response = client.post(
            reverse("api-nursing-observation-list"),
            {
                "admission": self.admission.pk,
                "heart_rate_bpm": 72,
                "notes": "Synthetic permission test.",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)

    def test_discharged_admission_rejects_new_observation(self):
        from .services import discharge_admission
        from .nursing_services import record_nursing_observation

        discharge_admission(
            admission=self.admission,
            actor=self.staff,
            discharge_summary="Synthetic discharge",
        )
        with self.assertRaises(ValidationError):
            record_nursing_observation(
                admission=self.admission,
                actor=self.staff,
                cleaned_data=self.observation_data(),
            )
