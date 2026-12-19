from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from patients import views
from patients.api_views import (
    AdmissionViewSet, AppointmentViewSet, BedViewSet, DepartmentViewSet,
    DoctorViewSet, InvoiceViewSet, PatientViewSet, VitalSignViewSet, WardViewSet,
)
from patients.auth_forms import PatientPortalAuthenticationForm, StaffAuthenticationForm
from patients.clinic_api_views import ClinicQueueViewSet, ClinicalEncounterViewSet
from patients.nursing_api_views import NursingObservationViewSet
from patients.referral_api_views import ReferralViewSet

api_router = DefaultRouter()
api_router.register("patients", PatientViewSet, basename="api-patient")
api_router.register("appointments", AppointmentViewSet, basename="api-appointment")
api_router.register("admissions", AdmissionViewSet, basename="api-admission")
api_router.register("vital-signs", VitalSignViewSet, basename="api-vital-sign")
api_router.register("departments", DepartmentViewSet, basename="api-department")
api_router.register("doctors", DoctorViewSet, basename="api-doctor")
api_router.register("wards", WardViewSet, basename="api-ward")
api_router.register("beds", BedViewSet, basename="api-bed")
api_router.register("invoices", InvoiceViewSet, basename="api-invoice")
api_router.register("clinic-queue", ClinicQueueViewSet, basename="api-clinic-queue")
api_router.register("clinical-encounters", ClinicalEncounterViewSet, basename="api-clinical-encounter")
api_router.register("nursing-observations", NursingObservationViewSet, basename="api-nursing-observation")
api_router.register("referrals", ReferralViewSet, basename="api-referral")

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(
            template_name="registration/login.html",
            authentication_form=StaffAuthenticationForm,
        ),
        name="login",
    ),
    path(
        "accounts/portal-login/",
        auth_views.LoginView.as_view(
            template_name="registration/portal_login.html",
            authentication_form=PatientPortalAuthenticationForm,
            next_page="patient_portal_dashboard",
        ),
        name="portal_login",
    ),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("health/live/", views.health_live, name="health_live"),
    path("health/ready/", views.health_ready, name="health_ready"),
    path("api/v1/", include(api_router.urls)),
    path("", include("patients.urls")),
]
