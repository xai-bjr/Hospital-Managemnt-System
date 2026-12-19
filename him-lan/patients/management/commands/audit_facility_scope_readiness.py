from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db.models import F

from patients.models import Department, Patient


class Command(BaseCommand):
    help = "Report whether facility/department access controls are ready to enforce."

    def handle(self, *args, **options):
        user_model = get_user_model()
        active_patient_count = Patient.objects.filter(is_active=True).count()
        unassigned_patients = Patient.objects.filter(
            is_active=True, branch__isnull=True
        ).count()
        unassigned_departments = Department.objects.filter(
            branch__isnull=True
        ).count()
        mismatched_assignments = Patient.objects.filter(
            department__isnull=False
        ).exclude(department__branch_id=F("branch_id")).count()
        unscoped_staff = user_model.objects.filter(
            is_staff=True, is_active=True, is_superuser=False
        ).exclude(hims_facility_scopes__is_active=True).distinct().count()
        active_branches = __import__(
            "patients.models", fromlist=["FacilityBranch"]
        ).FacilityBranch.objects.filter(is_active=True).count()

        self.stdout.write(f"Active patient records: {active_patient_count}")
        self.stdout.write(f"Active patients without a branch: {unassigned_patients}")
        self.stdout.write(f"Departments without a branch: {unassigned_departments}")
        self.stdout.write(f"Patient/department branch mismatches: {mismatched_assignments}")
        self.stdout.write(f"Active staff without an active scope: {unscoped_staff}")
        self.stdout.write(f"Active branches: {active_branches}")

        blockers = (
            unassigned_patients + unassigned_departments
            + mismatched_assignments + unscoped_staff
        )
        if blockers:
            self.stderr.write(
                self.style.ERROR(
                    "NOT READY: resolve all reported blockers and complete a human access review before enabling enforcement."
                )
            )
            return
        self.stdout.write(
            self.style.SUCCESS(
                "Data checks passed. This is not permission to enable enforcement: obtain departmental owner approval and verify API/browser coverage first."
            )
        )
