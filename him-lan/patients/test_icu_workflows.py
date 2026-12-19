from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.utils import timezone

from .icu_services import record_icu_flowsheet_entry
from .models import Admission, Bed, ICUFlowSheetEntry, Patient, Ward


class ICUFlowSheetWorkflowTests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.staff = users.objects.create_user(
            username="icu-charting-staff", password="synthetic-test-password",
            is_staff=True,
        )
        self.patient = Patient.objects.create(
            first_name="Synthetic", last_name="ICU Patient",
        )
        self.icu_ward = Ward.objects.create(
            name="Synthetic ICU", ward_type=Ward.WardType.ICU, capacity=2,
        )
        self.general_ward = Ward.objects.create(
            name="Synthetic General", ward_type=Ward.WardType.GENERAL, capacity=2,
        )
        self.icu_bed = Bed.objects.create(ward=self.icu_ward, bed_number="ICU-01")
        self.general_bed = Bed.objects.create(ward=self.general_ward, bed_number="G-01")

    def make_admission(self, bed, status=Admission.Status.ADMITTED):
        fields = {
            "patient": self.patient,
            "ward": bed.ward,
            "bed": bed,
            "status": status,
        }
        if status == Admission.Status.DISCHARGED:
            fields["discharged_at"] = timezone.now()
        return Admission.objects.create(**fields)

    def make_entry(self, admission):
        return record_icu_flowsheet_entry(
            admission=admission,
            actor=self.staff,
            cleaned_data={
                "parameter": ICUFlowSheetEntry.Parameter.HEART_RATE,
                "numeric_value": "84.000",
                "text_value": "",
                "unit": "beats/min",
                "note": "Synthetic test observation; not a clinical instruction.",
            },
            request_path="/icu/test/",
        )

    def test_active_icu_admission_accepts_staff_entry(self):
        admission = self.make_admission(self.icu_bed)
        entry = self.make_entry(admission)
        self.assertEqual(entry.admission, admission)
        self.assertEqual(entry.recorded_by, self.staff)
        self.assertTrue(entry.pk)
        self.assertTrue(
            admission.icu_flowsheet_entries.filter(pk=entry.pk).exists()
        )

    def test_general_ward_admission_is_rejected(self):
        admission = self.make_admission(self.general_bed)
        with self.assertRaises(ValidationError):
            self.make_entry(admission)

    def test_discharged_admission_is_rejected(self):
        admission = self.make_admission(
            self.icu_bed, status=Admission.Status.DISCHARGED
        )
        with self.assertRaises(ValidationError):
            self.make_entry(admission)

    def test_entries_are_append_only(self):
        admission = self.make_admission(self.icu_bed)
        entry = self.make_entry(admission)
        entry.text_value = "Changed after creation"
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            entry.delete()

    def test_numeric_value_requires_a_unit(self):
        admission = self.make_admission(self.icu_bed)
        with self.assertRaises(ValidationError):
            record_icu_flowsheet_entry(
                admission=admission, actor=self.staff,
                cleaned_data={
                    "parameter": ICUFlowSheetEntry.Parameter.HEART_RATE,
                    "numeric_value": "84",
                    "text_value": "",
                    "unit": "",
                    "note": "",
                },
            )

    @override_settings(HIMS_ENFORCE_FACILITY_SCOPES=True)
    def test_staff_without_patient_scope_cannot_chart_record(self):
        admission = self.make_admission(self.icu_bed)
        with self.assertRaises(ValidationError):
            self.make_entry(admission)
