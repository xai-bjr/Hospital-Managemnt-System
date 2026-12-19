from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from .facility_access import (
    grant_staff_facility_scope, patient_queryset_for_user,
    revoke_staff_facility_scope, user_can_access_patient,
    filter_patient_linked_queryset,
)
from .models import Bed, Department, Doctor, FacilityBranch, Patient, Ward


@override_settings(HIMS_ENFORCE_FACILITY_SCOPES=True)
class FacilityScopeTests(TestCase):
    def setUp(self):
        users = get_user_model()
        self.admin = users.objects.create_user(
            username="scope-admin", password="synthetic-password", is_staff=True
        )
        self.staff = users.objects.create_user(
            username="branch-staff", password="synthetic-password", is_staff=True
        )
        self.branch_a = FacilityBranch.objects.create(code="A", name="Branch A")
        self.branch_b = FacilityBranch.objects.create(code="B", name="Branch B")
        self.dept_a1 = Department.objects.create(name="Medicine", branch=self.branch_a)
        self.dept_a2 = Department.objects.create(name="Surgery", branch=self.branch_a)
        self.patient_a1 = Patient.objects.create(
            first_name="Synthetic", last_name="A1", branch=self.branch_a, department=self.dept_a1
        )
        self.patient_a2 = Patient.objects.create(
            first_name="Synthetic", last_name="A2", branch=self.branch_a, department=self.dept_a2
        )
        self.patient_b = Patient.objects.create(
            first_name="Synthetic", last_name="B", branch=self.branch_b
        )
        self.unassigned = Patient.objects.create(
            first_name="Synthetic", last_name="Unassigned"
        )

    def ids(self, user):
        return set(patient_queryset_for_user(user).values_list("pk", flat=True))

    def test_no_scope_fails_closed(self):
        self.assertEqual(self.ids(self.staff), set())
        self.assertFalse(user_can_access_patient(self.staff, self.patient_a1))

    def test_branch_scope_includes_all_departments_in_that_branch_only(self):
        grant_staff_facility_scope(
            user=self.staff, actor=self.admin, branch=self.branch_a
        )
        self.assertEqual(self.ids(self.staff), {self.patient_a1.pk, self.patient_a2.pk})
        self.assertFalse(user_can_access_patient(self.staff, self.patient_b))
        self.assertFalse(user_can_access_patient(self.staff, self.unassigned))

    def test_department_scope_is_limited_to_one_department(self):
        grant_staff_facility_scope(
            user=self.staff, actor=self.admin,
            branch=self.branch_a, department=self.dept_a1,
        )
        self.assertEqual(self.ids(self.staff), {self.patient_a1.pk})
        self.assertTrue(user_can_access_patient(self.staff, self.patient_a1))
        self.assertFalse(user_can_access_patient(self.staff, self.patient_a2))

    def test_global_scope_is_explicit_and_separate(self):
        grant_staff_facility_scope(
            user=self.staff, actor=self.admin, is_global=True
        )
        self.assertEqual(
            self.ids(self.staff),
            {self.patient_a1.pk, self.patient_a2.pk, self.patient_b.pk, self.unassigned.pk},
        )

    def test_mismatched_department_is_rejected(self):
        with self.assertRaises(ValidationError):
            grant_staff_facility_scope(
                user=self.staff, actor=self.admin,
                branch=self.branch_b, department=self.dept_a1,
            )

    def test_revocation_removes_access_and_records_actor(self):
        scope = grant_staff_facility_scope(
            user=self.staff, actor=self.admin, branch=self.branch_a
        )
        revoked = revoke_staff_facility_scope(
            scope=scope, actor=self.admin, reason="Synthetic role change"
        )
        self.assertFalse(revoked.is_active)
        self.assertEqual(revoked.revoked_by, self.admin)
        self.assertEqual(self.ids(self.staff), set())


    def test_revoked_scope_is_preserved_and_can_be_reapproved(self):
        first = grant_staff_facility_scope(
            user=self.staff, actor=self.admin, branch=self.branch_a
        )
        revoke_staff_facility_scope(
            scope=first, actor=self.admin, reason="Synthetic revocation"
        )
        second = grant_staff_facility_scope(
            user=self.staff, actor=self.admin, branch=self.branch_a
        )
        self.assertNotEqual(first.pk, second.pk)
        self.assertFalse(first.is_active)
        self.assertTrue(second.is_active)
        self.assertEqual(self.ids(self.staff), {self.patient_a1.pk, self.patient_a2.pk})

    def test_ward_bed_and_doctor_resources_follow_department_scopes(self):
        ward_a1 = Ward.objects.create(
            name="Branch A Medicine Ward", ward_type=Ward.WardType.GENERAL,
            capacity=2, branch=self.branch_a, department=self.dept_a1,
        )
        ward_a2 = Ward.objects.create(
            name="Branch A Surgery Ward", ward_type=Ward.WardType.GENERAL,
            capacity=2, branch=self.branch_a, department=self.dept_a2,
        )
        ward_b = Ward.objects.create(
            name="Branch B Ward", ward_type=Ward.WardType.GENERAL,
            capacity=2, branch=self.branch_b,
        )
        bed_a1 = Bed.objects.create(ward=ward_a1, bed_number="A1-01")
        bed_a2 = Bed.objects.create(ward=ward_a2, bed_number="A2-01")
        bed_b = Bed.objects.create(ward=ward_b, bed_number="B-01")
        doctor_a1 = Doctor.objects.create(
            first_name="A", last_name="Medicine", department=self.dept_a1,
            specialization="Medicine", phone="0000000011",
        )
        doctor_a2 = Doctor.objects.create(
            first_name="B", last_name="Surgery", department=self.dept_a2,
            specialization="Surgery", phone="0000000012",
        )
        grant_staff_facility_scope(
            user=self.staff, actor=self.admin,
            branch=self.branch_a, department=self.dept_a1,
        )
        visible_wards = set(filter_patient_linked_queryset(
            self.staff, Ward.objects.all()
        ).values_list("pk", flat=True))
        visible_beds = set(filter_patient_linked_queryset(
            self.staff, Bed.objects.all()
        ).values_list("pk", flat=True))
        visible_doctors = set(filter_patient_linked_queryset(
            self.staff, Doctor.objects.all()
        ).values_list("pk", flat=True))
        self.assertEqual(visible_wards, {ward_a1.pk})
        self.assertEqual(visible_beds, {bed_a1.pk})
        self.assertEqual(visible_doctors, {doctor_a1.pk})
        self.assertNotIn(ward_a2.pk, visible_wards)
        self.assertNotIn(ward_b.pk, visible_wards)
        self.assertNotIn(bed_a2.pk, visible_beds)
        self.assertNotIn(bed_b.pk, visible_beds)
        self.assertNotIn(doctor_a2.pk, visible_doctors)

