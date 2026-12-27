from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .models import (
    Appointment, ClinicalEncounter, ClinicalEncounterAddendum,
    ClinicQueueEntry, Department, Doctor, Patient,
)


WORKFLOW_PERMISSIONS = (
    "view_patient",
    "view_appointment",
    "view_clinicqueueentry",
    "add_clinicqueueentry",
    "change_clinicqueueentry",
    "view_clinicalencounter",
    "add_clinicalencounter",
    "change_clinicalencounter",
    "add_clinicalencounteraddendum",
)


class ClinicWorkflowApiTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.staff = user_model.objects.create_user(
            username="clinic-api-staff",
            password="test-only-password",
            is_staff=True,
        )
        permissions = Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=WORKFLOW_PERMISSIONS,
        )
        self.staff.user_permissions.add(*permissions)
        self.client = APIClient()
        self.client.force_authenticate(self.staff)

        self.patient = Patient.objects.create(
            first_name="API", last_name="Patient"
        )
        department = Department.objects.create(name="API Test Clinic")
        self.doctor = Doctor.objects.create(
            first_name="Taylor",
            last_name="Clinician",
            department=department,
            specialization="General practice",
            phone="03000000000",
            is_available=True,
        )

    def test_api_check_in_queue_and_signed_encounter_lifecycle(self):
        checked_in = self.client.post(
            reverse("api-clinic-queue-list"),
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "reason": "Synthetic API check-in",
            },
            format="json",
        )
        self.assertEqual(checked_in.status_code, 201, checked_in.data)
        entry_id = checked_in.data["id"]
        self.assertEqual(checked_in.data["queue_number"], 1)
        self.assertEqual(checked_in.data["status"], ClinicQueueEntry.Status.WAITING)

        called = self.client.post(
            reverse("api-clinic-queue-call", args=[entry_id]), {}, format="json"
        )
        self.assertEqual(called.status_code, 200, called.data)
        self.assertEqual(called.data["status"], ClinicQueueEntry.Status.CALLED)

        started = self.client.post(
            reverse("api-clinic-queue-start", args=[entry_id]), {}, format="json"
        )
        self.assertEqual(started.status_code, 200, started.data)
        self.assertEqual(
            started.data["status"], ClinicQueueEntry.Status.IN_CONSULTATION
        )
        encounter = ClinicalEncounter.objects.get(queue_entry_id=entry_id)

        saved = self.client.patch(
            reverse("api-clinical-encounter-detail", args=[encounter.pk]),
            {
                "chief_complaint": "Synthetic API complaint",
                "assessment": "Clinician-entered synthetic assessment",
                "plan": "Clinician-entered synthetic plan",
            },
            format="json",
        )
        self.assertEqual(saved.status_code, 200, saved.data)
        self.assertEqual(saved.data["status"], ClinicalEncounter.Status.DRAFT)

        signed = self.client.post(
            reverse("api-clinical-encounter-sign", args=[encounter.pk]),
            {},
            format="json",
        )
        self.assertEqual(signed.status_code, 200, signed.data)
        self.assertEqual(signed.data["status"], ClinicalEncounter.Status.SIGNED)
        self.assertEqual(signed.data["signed_by"], self.staff.pk)
        self.assertIsNotNone(signed.data["signed_at"])

        entry = ClinicQueueEntry.objects.get(pk=entry_id)
        self.assertEqual(entry.status, ClinicQueueEntry.Status.COMPLETED)
        self.assertIsNotNone(entry.completed_at)

        listed = self.client.get(
            reverse("api-clinic-queue-list"),
            {"date": timezone.localdate().isoformat(), "doctor": self.doctor.pk},
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["count"], 1)

    def test_invalid_queue_transition_returns_validation_error(self):
        checked_in = self.client.post(
            reverse("api-clinic-queue-list"),
            {"patient": self.patient.pk, "doctor": self.doctor.pk},
            format="json",
        )
        entry_id = checked_in.data["id"]
        completed = self.client.post(
            reverse("api-clinic-queue-start", args=[entry_id]), {}, format="json"
        )
        self.assertEqual(completed.status_code, 400)
        self.assertIn("detail", completed.data)

    def test_no_show_releases_the_scheduled_appointment_slot(self):
        appointment = Appointment.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            appointment_date=timezone.now(),
        )
        checked_in = self.client.post(
            reverse("api-clinic-queue-list"),
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "appointment": appointment.pk,
            },
            format="json",
        )
        self.assertEqual(checked_in.status_code, 201, checked_in.data)
        entry_id = checked_in.data["id"]

        response = self.client.post(
            reverse("api-clinic-queue-no-show", args=[entry_id]), {}, format="json"
        )
        self.assertEqual(response.status_code, 200, response.data)
        appointment.refresh_from_db()
        self.assertEqual(appointment.status, Appointment.Status.NO_SHOW)
        self.assertEqual(response.data["status"], ClinicQueueEntry.Status.NO_SHOW)

    def test_invalid_queue_date_filter_is_rejected(self):
        response = self.client.get(
            reverse("api-clinic-queue-list"), {"date": "not-a-date"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("date", response.data)

    def test_encounter_api_requires_patient_view_permission(self):
        user_model = get_user_model()
        reader = user_model.objects.create_user(
            username="encounter-only-reader",
            password="test-only-password",
            is_staff=True,
        )
        permission = Permission.objects.get(
            content_type__app_label="patients",
            codename="view_clinicalencounter",
        )
        reader.user_permissions.add(permission)
        client = APIClient()
        client.force_authenticate(reader)

        response = client.get(reverse("api-clinical-encounter-list"))
        self.assertEqual(response.status_code, 403)

    def test_patient_linked_apis_require_patient_view_permission(self):
        reader = get_user_model().objects.create_user(
            username="module-permission-only-reader",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("view_clinicqueueentry", "view_invoice"),
        ))
        client = APIClient()
        client.force_authenticate(reader)

        queue_response = client.get(reverse("api-clinic-queue-list"))
        invoice_response = client.get(reverse("api-invoice-list"))
        self.assertEqual(queue_response.status_code, 403)
        self.assertEqual(invoice_response.status_code, 403)

    def test_clinic_web_workspace_requires_patient_view_permission(self):
        reader = get_user_model().objects.create_user(
            username="clinic-workspace-only-reader",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(Permission.objects.get(
            content_type__app_label="patients",
            codename="view_clinicqueueentry",
        ))
        client = APIClient()
        client.force_login(reader)

        response = client.get(reverse("clinic_queue"))
        self.assertEqual(response.status_code, 403)

    def test_web_addendum_form_appends_to_signed_encounter(self):
        from django.test import Client

        encounter = ClinicalEncounter.objects.create(
            patient=self.patient,
            doctor=self.doctor,
            status=ClinicalEncounter.Status.SIGNED,
            chief_complaint="Synthetic original complaint",
            assessment="Original signed assessment",
            plan="Original signed plan",
            authored_by=self.staff,
            signed_by=self.staff,
            signed_at=timezone.now(),
        )
        web_client = Client()
        web_client.force_login(self.staff)

        page = web_client.get(
            reverse("encounter_addendum_add", args=[encounter.pk])
        )
        self.assertEqual(page.status_code, 200)

        posted = web_client.post(
            reverse("encounter_addendum_add", args=[encounter.pk]),
            {
                "reason": "Correction recorded after signature",
                "content": "The original note is unchanged; this is a separate addendum.",
            },
        )
        self.assertRedirects(
            posted,
            reverse("encounter_edit", args=[encounter.pk]),
        )

        encounter.refresh_from_db()
        self.assertEqual(encounter.assessment, "Original signed assessment")
        self.assertEqual(encounter.plan, "Original signed plan")
        addendum = ClinicalEncounterAddendum.objects.get(encounter=encounter)
        self.assertEqual(addendum.authored_by, self.staff)
        self.assertEqual(addendum.reason, "Correction recorded after signature")

        detail = web_client.get(reverse("encounter_edit", args=[encounter.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertContains(detail, "The original note is unchanged; this is a separate addendum.")

    def test_signed_encounter_addendum_is_separate_and_append_only(self):
        checked_in = self.client.post(
            reverse("api-clinic-queue-list"),
            {
                "patient": self.patient.pk,
                "doctor": self.doctor.pk,
                "reason": "Synthetic addendum visit",
            },
            format="json",
        )
        entry_id = checked_in.data["id"]
        self.client.post(
            reverse("api-clinic-queue-call", args=[entry_id]), {}, format="json"
        )
        started = self.client.post(
            reverse("api-clinic-queue-start", args=[entry_id]), {}, format="json"
        )
        encounter_id = started.data["encounter_id"]
        self.client.patch(
            reverse("api-clinical-encounter-detail", args=[encounter_id]),
            {
                "assessment": "Original signed assessment",
                "plan": "Original signed plan",
            },
            format="json",
        )
        signed = self.client.post(
            reverse("api-clinical-encounter-sign", args=[encounter_id]),
            {},
            format="json",
        )
        self.assertEqual(signed.status_code, 200, signed.data)

        created = self.client.post(
            reverse("api-clinical-encounter-addenda", args=[encounter_id]),
            {
                "reason": "Clarification recorded after signing",
                "content": "The clinician adds a separate synthetic clarification.",
            },
            format="json",
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(created.data["authored_by"], self.staff.pk)
        self.assertEqual(ClinicalEncounterAddendum.objects.filter(
            encounter_id=encounter_id
        ).count(), 1)

        listed = self.client.get(
            reverse("api-clinical-encounter-addenda", args=[encounter_id])
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)
        self.assertEqual(
            listed.data[0]["reason"],
            "Clarification recorded after signing",
        )

        encounter = ClinicalEncounter.objects.get(pk=encounter_id)
        self.assertEqual(encounter.assessment, "Original signed assessment")
        self.assertEqual(encounter.plan, "Original signed plan")
        addendum = ClinicalEncounterAddendum.objects.get(encounter=encounter)
        with self.assertRaises(ValidationError):
            addendum.save()
        with self.assertRaises(ValidationError):
            addendum.delete()

    def test_encounter_addendum_api_requires_patient_view_permission(self):
        reader = get_user_model().objects.create_user(
            username="addendum-only-reader",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=(
                "view_clinicalencounter",
                "add_clinicalencounteraddendum",
            ),
        ))
        client = APIClient()
        client.force_authenticate(reader)
        response = client.get(
            reverse("api-clinical-encounter-addenda", args=[1])
        )
        self.assertEqual(response.status_code, 403)

    def test_encounter_addendum_api_also_requires_encounter_view_permission(self):
        reader = get_user_model().objects.create_user(
            username="addendum-without-encounter-reader",
            password="test-only-password",
            is_staff=True,
        )
        reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=(
                "view_patient",
                "add_clinicalencounteraddendum",
            ),
        ))
        client = APIClient()
        client.force_authenticate(reader)
        response = client.get(
            reverse("api-clinical-encounter-addenda", args=[1])
        )
        self.assertEqual(response.status_code, 403)

    def test_draft_encounter_cannot_receive_an_addendum(self):
        checked_in = self.client.post(
            reverse("api-clinic-queue-list"),
            {"patient": self.patient.pk, "doctor": self.doctor.pk},
            format="json",
        )
        entry_id = checked_in.data["id"]
        self.client.post(
            reverse("api-clinic-queue-call", args=[entry_id]), {}, format="json"
        )
        started = self.client.post(
            reverse("api-clinic-queue-start", args=[entry_id]), {}, format="json"
        )
        encounter_id = started.data["encounter_id"]
        response = self.client.post(
            reverse("api-clinical-encounter-addenda", args=[encounter_id]),
            {"reason": "Not yet signed", "content": "Synthetic draft addendum"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ClinicalEncounterAddendum.objects.filter(
            encounter_id=encounter_id
        ).exists())

    def test_signed_encounter_cannot_be_edited_through_api(self):
        from .clinic_services import (
            check_in_patient,
            save_encounter_draft,
            sign_clinical_encounter,
            transition_queue_entry,
        )

        entry = check_in_patient(
            patient=self.patient, doctor=self.doctor, actor=self.staff
        )
        transition_queue_entry(
            queue_entry=entry,
            target_status=ClinicQueueEntry.Status.CALLED,
            actor=self.staff,
        )
        transition_queue_entry(
            queue_entry=entry,
            target_status=ClinicQueueEntry.Status.IN_CONSULTATION,
            actor=self.staff,
        )
        encounter = ClinicalEncounter.objects.get(queue_entry=entry)
        encounter = save_encounter_draft(
            encounter=encounter,
            actor=self.staff,
            cleaned_data={
                "assessment": "Synthetic assessment",
                "plan": "Synthetic plan",
            },
        )
        sign_clinical_encounter(encounter=encounter, actor=self.staff)

        response = self.client.patch(
            reverse("api-clinical-encounter-detail", args=[encounter.pk]),
            {"plan": "Attempt to alter signed note"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        encounter.refresh_from_db()
        self.assertEqual(encounter.plan, "Synthetic plan")
