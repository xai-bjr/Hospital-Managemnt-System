from decimal import Decimal

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import OperationalError, connection
from django.db.models import Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .forms import AppointmentForm, PatientForm
from .models import Appointment, AuditEvent, Bed, Doctor, Invoice, Patient


def health_live(request):
    return JsonResponse({"status": "alive"})


def health_ready(request):
    try:
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except OperationalError:
        return JsonResponse(
            {"status": "not_ready", "database": "unavailable"},
            status=503,
        )
    return JsonResponse({"status": "ready", "database": "ok"})


def record_view_event(request, model_label, object_pk=""):
    AuditEvent.objects.create(
        actor=request.user,
        action="view",
        model_label=model_label,
        object_pk=str(object_pk),
        request_path=request.path[:255],
        metadata={},
    )


@staff_permission_required("patients.view_patient")
def dashboard(request):
    record_view_event(request, "patients.dashboard")
    total_beds = Bed.objects.count()
    occupied_beds = Bed.objects.filter(is_occupied=True).count()
    available_beds = total_beds - occupied_beds
    bed_occupancy_rate = (occupied_beds / total_beds * 100) if total_beds else 0
    total_revenue = (
        Invoice.objects.filter(is_paid=True).aggregate(
            total=Sum("items__cost")
        )["total"]
        or Decimal("0.00")
    )
    context = {
        "total_patients": Patient.objects.filter(is_active=True).count(),
        "active_doctors": Doctor.objects.filter(is_available=True).count(),
        "pending_appointments": Appointment.objects.filter(
            status=Appointment.Status.SCHEDULED
        ).count(),
        # The template only renders invoice totals for users with view_invoice.
        "total_revenue": total_revenue,
        "bed_occupancy_rate": round(bed_occupancy_rate, 1),
        "occupied_beds": occupied_beds,
        "available_beds": available_beds,
        "recent_patients": Patient.objects.filter(is_active=True).select_related(
            "assigned_bed"
        )[:5],
    }
    return render(request, "patients/dashboard.html", context)


def about(request):
    return render(request, "patients/about.html")


@staff_permission_required("patients.view_patient")
def patient_list(request):
    record_view_event(request, "patients.patient", "list")
    query = request.GET.get("q", "").strip()
    patients = Patient.objects.filter(is_active=True)
    if query:
        patients = patients.filter(
            Q(health_id__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(contact_number__icontains=query)
        )
    page_obj = Paginator(patients.select_related("assigned_bed"), 25).get_page(
        request.GET.get("page")
    )
    return render(
        request,
        "patients/patient_list.html",
        {"page_obj": page_obj, "patients": page_obj.object_list, "query": query},
    )


@staff_permission_required("patients.add_patient")
def patient_add(request):
    form = PatientForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        patient = form.save()
        messages.success(request, f"Patient registered with health ID {patient.health_id}.")
        return redirect("patient_list")
    return render(request, "patients/patient_form.html", {"form": form})


@staff_permission_required("patients.change_patient")
def patient_edit(request, pk):
    patient = get_object_or_404(Patient, pk=pk, is_active=True)
    record_view_event(request, "patients.patient", patient.pk)
    form = PatientForm(request.POST or None, instance=patient)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Patient record updated.")
        return redirect("patient_list")
    return render(
        request,
        "patients/patient_form.html",
        {"form": form, "patient": patient},
    )


@staff_permission_required("patients.deactivate_patient")
def patient_delete(request, pk):
    patient = get_object_or_404(Patient, pk=pk, is_active=True)
    record_view_event(request, "patients.patient", patient.pk)
    if request.method == "POST":
        patient.is_active = False
        patient.assigned_bed = None
        patient.save(update_fields=("is_active", "assigned_bed"))
        messages.success(
            request,
            "Patient record deactivated. Historical appointments, vital signs, and invoices were retained.",
        )
        return redirect("patient_list")
    return render(request, "patients/patient_confirm_delete.html", {"object": patient})


@staff_permission_required("patients.view_appointment")
def appointment_list(request):
    record_view_event(request, "patients.appointment", "list")
    query = request.GET.get("q", "").strip()
    appointments = Appointment.objects.select_related("patient", "doctor")
    if query:
        appointments = appointments.filter(
            Q(patient__health_id__icontains=query)
            | Q(patient__first_name__icontains=query)
            | Q(patient__last_name__icontains=query)
            | Q(doctor__first_name__icontains=query)
            | Q(doctor__last_name__icontains=query)
        )
    page_obj = Paginator(appointments, 25).get_page(request.GET.get("page"))
    return render(
        request,
        "patients/appointment_list.html",
        {"page_obj": page_obj, "appointments": page_obj.object_list, "query": query},
    )


@staff_permission_required("patients.add_appointment")
def appointment_add(request):
    form = AppointmentForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Appointment saved.")
        return redirect("appointment_list")
    return render(request, "patients/appointment_form.html", {"form": form})


@staff_permission_required("patients.change_appointment")
def appointment_edit(request, pk):
    appointment = get_object_or_404(Appointment, pk=pk)
    record_view_event(request, "patients.appointment", appointment.pk)
    form = AppointmentForm(request.POST or None, instance=appointment)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Appointment updated.")
        return redirect("appointment_list")
    return render(
        request,
        "patients/appointment_form.html",
        {"form": form, "appointment": appointment},
    )
