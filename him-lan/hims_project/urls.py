from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from patients.api_views import AppointmentViewSet, PatientViewSet
from patients.auth_forms import StaffAuthenticationForm
from patients import views

api_router = DefaultRouter()
api_router.register("patients", PatientViewSet, basename="api-patient")
api_router.register("appointments", AppointmentViewSet, basename="api-appointment")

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
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("health/live/", views.health_live, name="health_live"),
    path("health/ready/", views.health_ready, name="health_ready"),
    path("api/v1/", include(api_router.urls)),
    path("", include("patients.urls")),
]
