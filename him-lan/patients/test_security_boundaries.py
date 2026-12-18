from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import AuditEvent, Patient


class StaffFlagBoundaryTests(TestCase):
    def test_non_staff_user_with_patient_model_permission_is_denied(self):
        user = get_user_model().objects.create_user(
            username="ordinary-with-permission",
            password="test-only-password",
            is_staff=False,
        )
        permission = Permission.objects.get(
            content_type__app_label="patients",
            codename="view_patient",
        )
        user.user_permissions.add(permission)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("patient_list")).status_code, 403)

        api = APIClient()
        api.force_authenticate(user)
        self.assertEqual(api.get(reverse("api-patient-list")).status_code, 403)


class ApiAuditActorTests(TestCase):
    def test_api_created_patient_audit_event_captures_authenticated_actor(self):
        user = get_user_model().objects.create_user(
            username="api-creator",
            password="test-only-password",
            is_staff=True,
        )
        permissions = Permission.objects.filter(
            content_type__app_label="patients",
            codename__in=("add_patient", "view_patient"),
        )
        user.user_permissions.add(*permissions)
        api = APIClient()
        api.force_authenticate(user)

        response = api.post(
            reverse("api-patient-list"),
            {"first_name": "Dev", "last_name": "Patient"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        patient = Patient.objects.get(health_id=response.data["health_id"])
        self.assertTrue(AuditEvent.objects.filter(
            actor=user,
            action="create",
            model_label="patients.patient",
            object_pk=str(patient.pk),
        ).exists())
