from decimal import Decimal
from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import OperationalError, connection
from django.db.models import Count, Q, Sum
from django.http import HttpResponseNotAllowed, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date

from .clinic_forms import (
    ClinicCheckInForm, ClinicalEncounterForm, ClinicalEncounterAddendumForm,
)
from .billing_forms import EncounterChargeForm, InvoicePaymentForm, VoidChargeForm
from .billing_services import (
    add_encounter_charge, create_invoice_from_encounter,
    record_invoice_payment, void_encounter_charge,
)
from .lab_forms import LabCancellationForm, LabOrderForm, LabResultForm
from .lab_services import (
    cancel_lab_order, collect_lab_sample, create_lab_order,
    enter_lab_result, start_lab_processing, verify_lab_result,
)
from .clinic_services import (
    check_in_patient, create_encounter_addendum, save_encounter_draft,
    sign_clinical_encounter, transition_queue_entry,
)

from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset
from .forms import (
    AdmissionForm, AppointmentForm, BedTransferForm, DischargeForm, NursingObservationForm,
    PatientForm, ReferralActionForm, ReferralForm, StockMovementForm, SupplyItemForm,
    SupplyLotForm,
)
from .models import (
    Admission, Appointment, AuditEvent, Bed, BillingCatalogItem, ClinicalEncounter,
    ClinicQueueEntry, Doctor, EncounterCharge, Invoice, LabOrder, LabOrderItem,
    EmergencyVisit, ImagingOrder, NursingObservation, Patient, Referral, StockMovement, SupplyItem, SupplyLot, SurgicalCase,
)
from .services import (
    admit_patient, discharge_admission, record_stock_movement, transfer_admission,
)
from .nursing_services import record_nursing_observation
from .referral_services import create_referral, transition_referral
from .appointment_services import save_appointment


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
        filter_patient_linked_queryset(
            request.user, Invoice.objects.filter(is_paid=True)
        ).aggregate(
            total=Sum("items__cost")
        )["total"]
        or Decimal("0.00")
    )
    context = {
        "total_patients": filter_patient_linked_queryset(
            request.user, Patient.objects.filter(is_active=True)
        ).count(),
        "active_admissions": filter_patient_linked_queryset(
            request.user, Admission.objects.filter(status=Admission.Status.ADMITTED)
        ).count(),
        "active_doctors": Doctor.objects.filter(is_available=True).count(),
        "pending_appointments": filter_patient_linked_queryset(
            request.user, Appointment.objects.filter(status=Appointment.Status.SCHEDULED)
        ).count(),
        # The template only renders invoice totals for users with view_invoice.
        "total_revenue": total_revenue,
        "bed_occupancy_rate": round(bed_occupancy_rate, 1),
        "occupied_beds": occupied_beds,
        "available_beds": available_beds,
        "recent_patients": filter_patient_linked_queryset(
            request.user, Patient.objects.filter(is_active=True)
        ).select_related("assigned_bed")[:5],
        "waiting_queue_today": (
            filter_patient_linked_queryset(
                request.user,
                ClinicQueueEntry.objects.filter(
                    queue_date=timezone.localdate(),
                    status=ClinicQueueEntry.Status.WAITING,
                ),
            ).count()
            if request.user.has_perm("patients.view_clinicqueueentry") else None
        ),
    }
    return render(request, "patients/dashboard.html", context)


def about(request):
    return render(request, "patients/about.html")


@staff_permission_required("patients.view_patient")
def patient_list(request):
    record_view_event(request, "patients.patient", "list")
    query = request.GET.get("q", "").strip()
    patients = filter_patient_linked_queryset(request.user, Patient.objects.filter(is_active=True))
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


@staff_permission_required("patients.view_patient")
def patient_detail(request, pk):
    patient = get_object_or_404(filter_patient_linked_queryset(request.user, Patient.objects.select_related("assigned_bed__ward")),
        pk=pk,
    )
    record_view_event(request, "patients.patient", patient.pk)
    context = {"patient": patient}

    if request.user.has_perm("patients.view_appointment"):
        context["appointments"] = patient.appointments.select_related(
            "doctor"
        ).order_by("-appointment_date")[:20]
        record_view_event(request, "patients.appointment", patient.pk)

    if request.user.has_perm("patients.view_vitalsign"):
        context["vital_signs"] = patient.vital_signs.order_by("-recorded_at")[:20]
        record_view_event(request, "patients.vitalsign", patient.pk)

    if request.user.has_perm("patients.view_admission"):
        context["admissions"] = patient.admissions.select_related(
            "ward", "bed", "attending_doctor"
        ).order_by("-admitted_at")[:20]
        record_view_event(request, "patients.admission", patient.pk)

    if request.user.has_perm("patients.view_clinicalencounter"):
        context["encounters"] = ClinicalEncounter.objects.filter(
            patient=patient
        ).select_related(
            "doctor", "authored_by", "signed_by"
        ).order_by("-created_at")[:20]
        record_view_event(request, "patients.clinicalencounter", patient.pk)

    if request.user.has_perm("patients.view_emergencyvisit"):
        context["emergency_visits"] = EmergencyVisit.objects.filter(
            patient=patient
        ).prefetch_related("triage_assessments").order_by("-arrival_at")[:20]
        record_view_event(request, "patients.emergencyvisit", patient.pk)

    if request.user.has_perm("patients.view_imagingorder"):
        context["imaging_orders"] = ImagingOrder.objects.filter(
            patient=patient
        ).select_related("ordering_doctor").order_by("-requested_at")[:20]
        record_view_event(request, "patients.imagingorder", patient.pk)

    if request.user.has_perm("patients.view_laborder"):
        context["lab_orders"] = LabOrder.objects.filter(
            patient=patient
        ).select_related("ordered_by", "ordering_doctor").prefetch_related(
            "items__test"
        ).order_by("-ordered_at")[:20]
        record_view_event(request, "patients.laborder", patient.pk)

    if request.user.has_perm("patients.view_invoice"):
        context["invoices"] = Invoice.objects.filter(
            patient=patient
        ).prefetch_related("items", "payments").order_by("-date_issued")[:20]
        record_view_event(request, "patients.invoice", patient.pk)

    if request.user.has_perm("patients.view_referral"):
        context["referrals"] = patient.referrals.select_related(
            "referring_doctor", "referred_to_doctor", "encounter"
        ).order_by("-created_at")[:20]
        record_view_event(request, "patients.referral", patient.pk)

    if (
        request.user.has_perm("patients.view_nursingobservation")
        and request.user.has_perm("patients.view_admission")
    ):
        context["nursing_observations"] = NursingObservation.objects.filter(
            admission__patient=patient
        ).select_related(
            "admission", "admission__ward", "admission__bed", "recorded_by"
        ).order_by("-recorded_at")[:30]
        record_view_event(request, "patients.nursingobservation", patient.pk)

    if request.user.has_perm("patients.view_surgicalcase"):
        context["surgical_cases"] = SurgicalCase.objects.filter(
            patient=patient
        ).select_related("theatre", "surgeon", "anaesthetist").order_by("-planned_start")[:30]
        record_view_event(request, "patients.surgicalcase", patient.pk)

    if request.user.has_perm("patients.view_bloodproductrequest"):
        context["blood_product_requests"] = BloodProductRequest.objects.filter(
            patient=patient
        ).prefetch_related("allocations__unit").order_by("-requested_at")[:20]
        record_view_event(request, "patients.bloodproductrequest", patient.pk)

    return render(request, "patients/patient_detail.html", context)


@staff_permission_required("patients.add_patient", require_patient_view=True)
def patient_add(request):
    form = PatientForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        patient = form.save()
        messages.success(request, f"Patient registered with health ID {patient.health_id}.")
        return redirect("patient_list")
    return render(request, "patients/patient_form.html", {"form": form})


@staff_permission_required("patients.change_patient", require_patient_view=True)
def patient_edit(request, pk):
    patient = get_object_or_404(filter_patient_linked_queryset(request.user, Patient.objects.all()), pk=pk, is_active=True)
    record_view_event(request, "patients.patient", patient.pk)
    form = PatientForm(request.POST or None, instance=patient, user=request.user)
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
    patient = get_object_or_404(filter_patient_linked_queryset(request.user, Patient.objects.all()), pk=pk, is_active=True)
    record_view_event(request, "patients.patient", patient.pk)
    if request.method == "POST":
        if Admission.objects.filter(
            patient=patient, status=Admission.Status.ADMITTED
        ).exists():
            messages.error(
                request,
                "Discharge the active admission before deactivating this patient record.",
            )
            return redirect("admission_list")
        patient.is_active = False
        patient.assigned_bed = None
        patient.save(update_fields=("is_active", "assigned_bed"))
        messages.success(
            request,
            "Patient record deactivated. Historical appointments, vital signs, and invoices were retained.",
        )
        return redirect("patient_list")
    return render(request, "patients/patient_confirm_delete.html", {"object": patient})


@staff_permission_required("patients.view_appointment", require_patient_view=True)
def appointment_list(request):
    record_view_event(request, "patients.appointment", "list")
    query = request.GET.get("q", "").strip()
    appointments = filter_patient_linked_queryset(request.user, Appointment.objects.select_related("patient", "doctor"))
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


@staff_permission_required("patients.add_appointment", require_patient_view=True)
def appointment_add(request):
    form = AppointmentForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            save_appointment(appointment=form.save(commit=False))
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, "Appointment saved.")
            return redirect("appointment_list")
    return render(request, "patients/appointment_form.html", {"form": form})


@staff_permission_required("patients.change_appointment", require_patient_view=True)
def appointment_edit(request, pk):
    appointment = get_object_or_404(filter_patient_linked_queryset(request.user, Appointment.objects.all()), pk=pk)
    record_view_event(request, "patients.appointment", appointment.pk)
    form = AppointmentForm(request.POST or None, instance=appointment, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            save_appointment(appointment=form.save(commit=False))
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, "Appointment updated.")
            return redirect("appointment_list")
    return render(
        request,
        "patients/appointment_form.html",
        {"form": form, "appointment": appointment},
    )


@staff_permission_required("patients.view_admission", require_patient_view=True)
def admission_list(request):
    record_view_event(request, "patients.admission", "list")
    selected_status = request.GET.get("status", Admission.Status.ADMITTED)
    admissions = filter_patient_linked_queryset(request.user, Admission.objects.select_related(
        "patient", "ward", "bed", "attending_doctor"
    ))
    valid_statuses = {choice[0] for choice in Admission.Status.choices}
    if selected_status in valid_statuses:
        admissions = admissions.filter(status=selected_status)
    else:
        selected_status = ""
    return render(request, "patients/admission_list.html", {
        "admissions": admissions[:100],
        "selected_status": selected_status,
        "status_choices": Admission.Status.choices,
    })


@staff_permission_required("patients.add_admission", require_patient_view=True)
def admission_add(request):
    form = AdmissionForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            admission = admit_patient(
                patient=form.cleaned_data["patient"],
                bed=form.cleaned_data["bed"],
                attending_doctor=form.cleaned_data.get("attending_doctor"),
                reason=form.cleaned_data.get("reason", ""),
                actor=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Admission #{admission.pk} created.")
            return redirect("admission_detail", pk=admission.pk)
    return render(request, "patients/admission_form.html", {"form": form})


@staff_permission_required("patients.view_admission", require_patient_view=True)
def admission_detail(request, pk):
    admission_queryset = filter_patient_linked_queryset(request.user, Admission.objects.select_related(
        "patient", "ward", "bed", "attending_doctor", "admitted_by", "discharged_by"
    ).prefetch_related("transfers"))
    if request.user.has_perm("patients.view_nursingobservation"):
        admission_queryset = admission_queryset.prefetch_related("nursing_observations")
    admission = get_object_or_404(admission_queryset, pk=pk)
    record_view_event(request, "patients.admission", admission.pk)
    return render(request, "patients/admission_detail.html", {
        "admission": admission,
        "transfers": admission.transfers.select_related(
            "from_ward", "from_bed", "to_ward", "to_bed", "performed_by"
        ),
        "observations": admission.nursing_observations.select_related("recorded_by"),
        "can_record_observation": (
            admission.status == Admission.Status.ADMITTED
            and request.user.has_perm("patients.add_nursingobservation")
        ),
    })


@staff_permission_required("patients.view_nursingobservation", require_patient_view=True)
def nursing_station(request):
    if not request.user.has_perm("patients.view_admission"):
        raise PermissionDenied
    admissions = filter_patient_linked_queryset(request.user, Admission.objects.filter(
        status=Admission.Status.ADMITTED
    )).select_related(
        "patient", "ward", "bed", "attending_doctor"
    ).prefetch_related("nursing_observations")
    record_view_event(request, "patients.nursingobservation", "station")
    return render(request, "patients/nursing_station.html", {
        "admissions": admissions,
    })


@staff_permission_required("patients.add_nursingobservation", require_patient_view=True)
def nursing_observation_add(request, pk):
    if not request.user.has_perm("patients.view_admission"):
        raise PermissionDenied
    admission = get_object_or_404(filter_patient_linked_queryset(request.user, Admission.objects.select_related("patient", "ward", "bed")),
        pk=pk,
    )
    if admission.status != Admission.Status.ADMITTED:
        messages.error(request, "Observations can only be recorded for an active admission.")
        return redirect("admission_detail", pk=admission.pk)

    form = NursingObservationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            observation = record_nursing_observation(
                admission=admission,
                actor=request.user,
                cleaned_data=form.cleaned_data,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Nursing observation #{observation.pk} recorded.")
            return redirect("admission_detail", pk=admission.pk)

    return render(request, "patients/nursing_observation_form.html", {
        "admission": admission,
        "form": form,
    })


@staff_permission_required("patients.change_admission", require_patient_view=True)
def admission_discharge(request, pk):
    admission = get_object_or_404(filter_patient_linked_queryset(request.user, Admission.objects.all()), pk=pk)
    form = DischargeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            discharge_admission(
                admission=admission,
                actor=request.user,
                discharge_summary=form.cleaned_data.get("discharge_summary", ""),
            )
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Admission discharged and bed released.")
            return redirect("admission_detail", pk=admission.pk)
    return render(request, "patients/admission_action_form.html", {
        "form": form, "admission": admission, "action_title": "Discharge admission",
        "submit_label": "Confirm discharge",
    })


@staff_permission_required("patients.change_admission", require_patient_view=True)
def admission_transfer(request, pk):
    admission = get_object_or_404(filter_patient_linked_queryset(request.user, Admission.objects.all()), pk=pk)
    form = BedTransferForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            transfer_admission(
                admission=admission,
                new_bed=form.cleaned_data["bed"],
                reason=form.cleaned_data["reason"],
                actor=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, "Patient transferred and previous bed released.")
            return redirect("admission_detail", pk=admission.pk)
    return render(request, "patients/admission_action_form.html", {
        "form": form, "admission": admission, "action_title": "Transfer admission",
        "submit_label": "Confirm transfer",
    })



@staff_permission_required("patients.view_supplyitem")
def inventory_list(request):
    record_view_event(request, "patients.supplyitem", "inventory")
    items = list(
        SupplyItem.objects.filter(is_active=True).annotate(
            on_hand=Sum("lots__quantity_on_hand")
        ).order_by("name")
    )
    low_stock_items = []
    for item in items:
        item.on_hand = item.on_hand or 0
        item.is_low_stock = item.reorder_level > 0 and item.on_hand <= item.reorder_level
        if item.is_low_stock:
            low_stock_items.append(item)

    today = timezone.localdate()
    expiring_lots = SupplyLot.objects.filter(
        item__is_active=True,
        quantity_on_hand__gt=0,
        expiry_date__isnull=False,
        expiry_date__lte=today + timedelta(days=30),
    ).select_related("item").order_by("expiry_date")[:50]
    recent_movements = StockMovement.objects.select_related(
        "lot", "lot__item", "actor"
    )[:25]
    return render(request, "patients/inventory_list.html", {
        "items": items,
        "low_stock_items": low_stock_items,
        "expiring_lots": expiring_lots,
        "recent_movements": recent_movements,
        "today": today,
    })


@staff_permission_required("patients.add_supplyitem")
def supply_item_add(request):
    form = SupplyItemForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Supply item created. Add a lot before recording stock.")
        return redirect("inventory_list")
    return render(request, "patients/inventory_form.html", {
        "form": form, "page_title": "Add supply item", "submit_label": "Create item",
    })


@staff_permission_required("patients.add_supplylot")
def supply_lot_add(request):
    form = SupplyLotForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Supply lot created with zero stock. Record a receipt to increase stock.")
        return redirect("inventory_list")
    return render(request, "patients/inventory_form.html", {
        "form": form, "page_title": "Add supply lot", "submit_label": "Create lot",
    })


@staff_permission_required("patients.add_stockmovement")
def stock_movement_add(request):
    form = StockMovementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            record_stock_movement(
                lot=form.cleaned_data["lot"],
                movement_type=form.cleaned_data["movement_type"],
                quantity=form.cleaned_data["quantity"],
                reference=form.cleaned_data["reference"],
                notes=form.cleaned_data["notes"],
                actor=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, "Stock movement recorded and inventory balance updated.")
            return redirect("inventory_list")
    return render(request, "patients/inventory_form.html", {
        "form": form, "page_title": "Record stock movement",
        "submit_label": "Record movement",
    })




@staff_permission_required("patients.view_clinicqueueentry", require_patient_view=True)
def clinic_queue(request):
    """Display the selected daily outpatient queue, optionally for one doctor."""
    selected_date = parse_date(request.GET.get("date", "")) or timezone.localdate()
    entries = filter_patient_linked_queryset(request.user, ClinicQueueEntry.objects.filter(queue_date=selected_date).select_related(
        "patient", "doctor", "appointment", "checked_in_by"
    ))
    doctor_id = request.GET.get("doctor", "").strip()
    if doctor_id.isdigit():
        entries = entries.filter(doctor_id=int(doctor_id))
    record_view_event(request, "patients.clinicqueueentry", selected_date.isoformat())
    return render(request, "patients/clinic_queue.html", {
        "entries": entries,
        "selected_date": selected_date,
        "doctors": Doctor.objects.filter(is_available=True).order_by("last_name", "first_name"),
        "selected_doctor": doctor_id,
        "waiting_count": entries.filter(status=ClinicQueueEntry.Status.WAITING).count(),
        "called_count": entries.filter(status=ClinicQueueEntry.Status.CALLED).count(),
        "consulting_count": entries.filter(status=ClinicQueueEntry.Status.IN_CONSULTATION).count(),
    })


@staff_permission_required("patients.add_clinicqueueentry", require_patient_view=True)
def clinic_check_in(request):
    form = ClinicCheckInForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            entry = check_in_patient(
                patient=form.cleaned_data["patient"],
                doctor=form.cleaned_data["doctor"],
                appointment=form.cleaned_data.get("appointment"),
                reason=form.cleaned_data.get("reason", ""),
                actor=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(
                request,
                f"Checked in {entry.patient}. Queue number {entry.queue_number} for Dr. {entry.doctor.last_name}.",
            )
            return redirect("clinic_queue")
    return render(request, "patients/clinic_checkin_form.html", {"form": form})


@staff_permission_required("patients.change_clinicqueueentry", require_patient_view=True)
def clinic_queue_action(request, pk, action):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    entry = get_object_or_404(filter_patient_linked_queryset(request.user, ClinicQueueEntry.objects.all()), pk=pk)
    actions = {
        "call": ClinicQueueEntry.Status.CALLED,
        "start": ClinicQueueEntry.Status.IN_CONSULTATION,
        "cancel": ClinicQueueEntry.Status.CANCELLED,
        "no-show": ClinicQueueEntry.Status.NO_SHOW,
    }
    target_status = actions.get(action)
    if target_status is None:
        return JsonResponse({"detail": "Unknown queue action."}, status=404)
    try:
        entry = transition_queue_entry(
            queue_entry=entry, target_status=target_status, actor=request.user
        )
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
        return redirect("clinic_queue")
    if target_status == ClinicQueueEntry.Status.IN_CONSULTATION:
        encounter = get_object_or_404(filter_patient_linked_queryset(request.user, ClinicalEncounter.objects.all()), queue_entry=entry)
        return redirect("encounter_edit", pk=encounter.pk)
    messages.success(request, f"Queue ticket {entry.queue_number}: {entry.status}.")
    return redirect("clinic_queue")


@staff_permission_required("patients.view_clinicalencounter", require_patient_view=True)
def patient_encounters(request, patient_pk):
    patient = get_object_or_404(filter_patient_linked_queryset(request.user, Patient.objects.all()), pk=patient_pk)
    record_view_event(request, "patients.clinicalencounter", f"patient:{patient.pk}")
    encounters = patient.clinical_encounters.select_related(
        "doctor", "authored_by", "signed_by"
    )
    return render(request, "patients/patient_encounters.html", {
        "patient": patient, "encounters": encounters,
    })


@staff_permission_required("patients.change_clinicalencounter", require_patient_view=True)
def encounter_edit(request, pk):
    encounter = get_object_or_404(filter_patient_linked_queryset(request.user, ClinicalEncounter.objects.select_related(
            "patient", "doctor", "queue_entry", "authored_by", "signed_by"
        )),
        pk=pk,
    )
    record_view_event(request, "patients.clinicalencounter", encounter.pk)
    read_only = encounter.status == ClinicalEncounter.Status.SIGNED
    form = ClinicalEncounterForm(
        request.POST if request.method == "POST" and not read_only else None,
        instance=encounter,
    )
    if request.method == "POST" and not read_only and form.is_valid():
        try:
            encounter = save_encounter_draft(
                encounter=encounter,
                actor=request.user,
                cleaned_data=form.cleaned_data,
            )
            if request.POST.get("intent") == "sign":
                encounter = sign_clinical_encounter(
                    encounter=encounter, actor=request.user
                )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            if encounter.status == ClinicalEncounter.Status.SIGNED:
                messages.success(request, "Encounter signed and queue ticket completed.")
                return redirect("clinic_queue")
            messages.success(request, "Encounter draft saved.")
            return redirect("encounter_edit", pk=encounter.pk)
    return render(request, "patients/encounter_form.html", {
        "encounter": encounter,
        "form": form,
        "read_only": read_only,
        "addenda": encounter.addenda.select_related("authored_by").all(),
        "can_add_addendum": request.user.has_perm(
            "patients.add_clinicalencounteraddendum"
        ),
    })


@staff_permission_required("patients.add_clinicalencounteraddendum", require_patient_view=True)
def encounter_addendum_add(request, pk):
    if not request.user.has_perm("patients.view_clinicalencounter"):
        raise PermissionDenied
    encounter = get_object_or_404(filter_patient_linked_queryset(request.user, ClinicalEncounter.objects.select_related("patient", "doctor")),
        pk=pk,
    )
    if encounter.status != ClinicalEncounter.Status.SIGNED:
        messages.error(request, "Addenda are available only after the encounter is signed.")
        return redirect("encounter_edit", pk=encounter.pk)

    form = ClinicalEncounterAddendumForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            create_encounter_addendum(
                encounter=encounter,
                reason=form.cleaned_data["reason"],
                content=form.cleaned_data["content"],
                actor=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, "A new immutable addendum was appended to the signed encounter.")
            return redirect("encounter_edit", pk=encounter.pk)

    return render(request, "patients/encounter_addendum_form.html", {
        "encounter": encounter,
        "form": form,
    })


@staff_permission_required("patients.view_encountercharge", require_patient_view=True)
def encounter_billing(request, pk):
    """Billing-only view of service lines; it does not expose clinical note content."""
    if not request.user.has_perm("patients.view_patient"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    encounter = get_object_or_404(filter_patient_linked_queryset(request.user, ClinicalEncounter.objects.select_related("patient", "doctor")), pk=pk
    )
    record_view_event(request, "patients.encountercharge", f"encounter:{encounter.pk}")
    charges = list(encounter.charges.select_related("billing_item", "invoice", "created_by"))
    invoice = Invoice.objects.filter(encounter=encounter).first()
    charge_totals = {}
    for charge in charges:
        if charge.status != EncounterCharge.Status.VOIDED:
            charge_totals[charge.currency_code] = (
                charge_totals.get(charge.currency_code, Decimal("0.00"))
                + charge.line_total
            )
    form = EncounterChargeForm()
    return render(request, "patients/encounter_billing.html", {
        "encounter": encounter,
        "charges": charges,
        "charge_totals": charge_totals,
        "invoice": invoice,
        "form": form,
        "can_add_charge": request.user.has_perm("patients.add_encountercharge") and invoice is None,
        "can_void_charge": request.user.has_perm("patients.change_encountercharge") and invoice is None,
        "can_generate_invoice": request.user.has_perm("patients.add_invoice") and invoice is None,
    })


@staff_permission_required("patients.add_encountercharge", require_patient_view=True)
def encounter_charge_add(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    encounter = get_object_or_404(filter_patient_linked_queryset(request.user, ClinicalEncounter.objects.all()), pk=pk)
    form = EncounterChargeForm(request.POST)
    if form.is_valid():
        try:
            add_encounter_charge(
                encounter=encounter,
                billing_item=form.cleaned_data["billing_item"],
                quantity=form.cleaned_data["quantity"],
                actor=request.user,
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Encounter charge added using the current catalogue price.")
    else:
        messages.error(request, "Please correct the service and quantity fields.")
    return redirect("encounter_billing", pk=pk)


@staff_permission_required("patients.change_encountercharge", require_patient_view=True)
def encounter_charge_void(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    charge = get_object_or_404(filter_patient_linked_queryset(request.user, EncounterCharge.objects.all()), pk=pk)
    form = VoidChargeForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a reason before voiding this charge.")
        return redirect("encounter_billing", pk=charge.encounter_id)
    try:
        void_encounter_charge(
            charge=charge, reason=form.cleaned_data["reason"], actor=request.user
        )
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, "Unbilled encounter charge voided with an audit reason.")
    return redirect("encounter_billing", pk=charge.encounter_id)


@staff_permission_required("patients.add_invoice", require_patient_view=True)
def encounter_invoice_generate(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    encounter = get_object_or_404(filter_patient_linked_queryset(request.user, ClinicalEncounter.objects.all()), pk=pk)
    try:
        invoice = create_invoice_from_encounter(encounter=encounter, actor=request.user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
        return redirect("encounter_billing", pk=pk)
    messages.success(request, f"Invoice #{invoice.pk} generated.")
    return redirect("invoice_detail", pk=invoice.pk)


@staff_permission_required("patients.view_referral", require_patient_view=True)
def referral_list(request):
    record_view_event(request, "patients.referral", "list")
    query = request.GET.get("q", "").strip()
    selected_status = request.GET.get("status", "").strip()
    referrals = filter_patient_linked_queryset(
        request.user,
        Referral.objects.select_related(
            "patient", "referring_doctor", "referred_to_doctor", "encounter"
        ),
    )
    if query:
        referrals = referrals.filter(
            Q(patient__health_id__icontains=query)
            | Q(patient__first_name__icontains=query)
            | Q(patient__last_name__icontains=query)
            | Q(destination_specialty__icontains=query)
            | Q(destination_facility__icontains=query)
            | Q(referral_reason__icontains=query)
        )
    if selected_status in Referral.Status.values:
        referrals = referrals.filter(status=selected_status)
    page_obj = Paginator(referrals, 25).get_page(request.GET.get("page"))
    return render(request, "patients/referral_list.html", {
        "page_obj": page_obj,
        "referrals": page_obj.object_list,
        "query": query,
        "selected_status": selected_status,
        "status_choices": Referral.Status.choices,
    })


@staff_permission_required("patients.add_referral", require_patient_view=True)
def referral_add(request):
    form = ReferralForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            referral = create_referral(
                cleaned_data=form.cleaned_data,
                actor=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Referral #{referral.pk} created as a draft.")
            return redirect("referral_detail", pk=referral.pk)
    return render(request, "patients/referral_form.html", {"form": form})


@staff_permission_required("patients.view_referral", require_patient_view=True)
def referral_detail(request, pk):
    referral = get_object_or_404(filter_patient_linked_queryset(request.user, Referral.objects.select_related(
            "patient", "encounter", "referring_doctor", "referred_to_doctor",
            "created_by", "updated_by",
        ).prefetch_related("events__actor")),
        pk=pk,
    )
    record_view_event(request, "patients.referral", referral.pk)
    return render(request, "patients/referral_detail.html", {
        "referral": referral,
        "events": referral.events.select_related("actor").all(),
        "can_change": request.user.has_perm("patients.change_referral"),
    })


@staff_permission_required("patients.change_referral", require_patient_view=True)
def referral_action(request, pk, action):
    if request.method not in {"GET", "POST"}:
        return HttpResponseNotAllowed(["GET", "POST"])
    referral = get_object_or_404(filter_patient_linked_queryset(request.user, Referral.objects.all()), pk=pk)
    status_by_action = {
        "send": Referral.Status.SENT,
        "accept": Referral.Status.ACCEPTED,
        "complete": Referral.Status.COMPLETED,
        "cancel": Referral.Status.CANCELLED,
    }
    target_status = status_by_action.get(action)
    if target_status is None:
        messages.error(request, "Unknown referral action.")
        return redirect("referral_detail", pk=referral.pk)

    form = ReferralActionForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            transition_referral(
                referral=referral,
                target_status=target_status,
                actor=request.user,
                notes=form.cleaned_data["notes"],
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Referral #{referral.pk} updated to {target_status}.")
            return redirect("referral_detail", pk=referral.pk)

    return render(request, "patients/referral_action_form.html", {
        "referral": referral,
        "form": form,
        "action": action,
        "target_status": target_status,
    })


@staff_permission_required("patients.view_invoice", require_patient_view=True)
def billing_dashboard(request):
    record_view_event(request, "patients.invoice", "list")
    invoices = filter_patient_linked_queryset(request.user, Invoice.objects.select_related("patient", "encounter")).order_by(
        "-date_issued", "-pk"
    )[:100]
    return render(request, "patients/billing_dashboard.html", {
        "invoices": invoices,
        "catalogue_count": BillingCatalogItem.objects.filter(is_active=True).count()
        if request.user.has_perm("patients.view_billingcatalogitem") else None,
    })


@staff_permission_required("patients.view_encountercharge")
def billing_encounter_list(request):
    if not request.user.has_perm("patients.view_patient"):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    encounters = filter_patient_linked_queryset(
        request.user,
        ClinicalEncounter.objects.select_related("patient", "doctor")
    ).annotate(charge_count=Count("charges")).order_by("-created_at")[:100]
    record_view_event(request, "patients.encountercharge", "encounter-list")
    return render(request, "patients/billing_encounter_list.html", {
        "encounters": encounters,
    })


@staff_permission_required("patients.view_billingcatalogitem")
def billing_catalog(request):
    items = BillingCatalogItem.objects.filter(is_active=True).order_by("category", "name")
    record_view_event(request, "patients.billingcatalogitem", "list")
    return render(request, "patients/billing_catalog.html", {"items": items})


@staff_permission_required("patients.view_invoice", require_patient_view=True)
def invoice_detail(request, pk):
    invoice = get_object_or_404(filter_patient_linked_queryset(request.user, Invoice.objects.select_related("patient", "encounter")), pk=pk
    )
    record_view_event(request, "patients.invoice", invoice.pk)
    payments = invoice.payments.select_related("received_by").order_by("-received_at")
    form = InvoicePaymentForm()
    return render(request, "patients/invoice_detail.html", {
        "invoice": invoice,
        "payments": payments,
        "payment_form": form,
        "can_record_payment": request.user.has_perm("patients.add_invoicepayment"),
        "paid_amount": invoice.paid_amount(),
        "balance_due": invoice.balance_due(),
    })


@staff_permission_required("patients.add_invoicepayment", require_patient_view=True)
def invoice_payment_add(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    invoice = get_object_or_404(filter_patient_linked_queryset(request.user, Invoice.objects.all()), pk=pk)
    form = InvoicePaymentForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a valid amount and select a settlement method.")
        return redirect("invoice_detail", pk=pk)
    try:
        payment = record_invoice_payment(
            invoice=invoice,
            amount=form.cleaned_data["amount"],
            payment_method=form.cleaned_data["payment_method"],
            reference=form.cleaned_data["reference"],
            actor=request.user,
        )
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(
            request,
            f"Receipt #{payment.pk} recorded for {payment.amount} {invoice.currency_code}.",
        )
    return redirect("invoice_detail", pk=pk)


@staff_permission_required("patients.view_laborder", require_patient_view=True)
def lab_order_list(request):
    record_view_event(request, "patients.laborder", "list")
    orders = filter_patient_linked_queryset(
        request.user,
        LabOrder.objects.select_related(
            "patient", "ordering_doctor", "encounter", "ordered_by"
        ).prefetch_related("items__test"),
    ).order_by("-ordered_at", "-pk")
    query = request.GET.get("q", "").strip()
    if query:
        orders = orders.filter(
            Q(patient__health_id__icontains=query)
            | Q(patient__first_name__icontains=query)
            | Q(patient__last_name__icontains=query)
            | Q(items__accession_number__icontains=query)
            | Q(items__test__name__icontains=query)
        ).distinct()
    page_obj = Paginator(orders, 25).get_page(request.GET.get("page"))
    return render(request, "patients/lab_order_list.html", {
        "orders": page_obj.object_list, "page_obj": page_obj, "query": query,
    })


@staff_permission_required("patients.add_laborder", require_patient_view=True)
def lab_order_add(request):
    form = LabOrderForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            order = create_lab_order(
                patient=form.cleaned_data["patient"],
                ordering_doctor=form.cleaned_data["ordering_doctor"],
                encounter=form.cleaned_data.get("encounter"),
                tests=form.cleaned_data["tests"],
                clinical_notes=form.cleaned_data["clinical_notes"],
                actor=request.user,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Laboratory order #{order.pk} created with {order.items.count()} test(s).")
            return redirect("lab_order_detail", pk=order.pk)
    return render(request, "patients/lab_order_form.html", {"form": form})


@staff_permission_required("patients.view_laborder", require_patient_view=True)
def lab_order_detail(request, pk):
    order = get_object_or_404(filter_patient_linked_queryset(request.user, LabOrder.objects.select_related("patient", "ordering_doctor", "encounter", "ordered_by")),
        pk=pk,
    )
    record_view_event(request, "patients.laborder", order.pk)
    can_view_results = request.user.has_perm("patients.view_laborderitem")
    items = order.items.select_related(
        "test", "collected_by", "resulted_by", "verified_by"
    ).order_by("created_at", "pk")
    return render(request, "patients/lab_order_detail.html", {
        "order": order,
        "items": items,
        "can_view_results": can_view_results,
        "can_view_unverified_results": request.user.has_perm("patients.change_laborderitem"),
        "can_manage_samples": request.user.has_perm("patients.change_laborderitem"),
        "can_verify_results": request.user.has_perm("patients.verify_laborderitem"),
        "can_cancel_order": request.user.has_perm("patients.cancel_laborder"),
        "result_form": LabResultForm(),
        "cancel_form": LabCancellationForm(),
    })


@staff_permission_required("patients.change_laborderitem", require_patient_view=True)
def lab_item_action(request, pk, action):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    item = get_object_or_404(filter_patient_linked_queryset(request.user, LabOrderItem.objects.select_related("order")), pk=pk)
    try:
        if action == "collect":
            item = collect_lab_sample(item=item, actor=request.user)
        elif action == "start":
            item = start_lab_processing(item=item, actor=request.user)
        elif action == "verify":
            if not request.user.has_perm("patients.verify_laborderitem"):
                from django.core.exceptions import PermissionDenied
                raise PermissionDenied
            item = verify_lab_result(item=item, actor=request.user)
        else:
            return JsonResponse({"detail": "Unknown laboratory action."}, status=404)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"{item.accession_number}: {item.status}.")
    return redirect("lab_order_detail", pk=item.order_id)


@staff_permission_required("patients.change_laborderitem", require_patient_view=True)
def lab_result_add(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    item = get_object_or_404(filter_patient_linked_queryset(request.user, LabOrderItem.objects.select_related("order")), pk=pk)
    form = LabResultForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a laboratory result before saving.")
        return redirect("lab_order_detail", pk=item.order_id)
    try:
        enter_lab_result(
            item=item,
            result_value=form.cleaned_data["result_value"],
            result_notes=form.cleaned_data["result_notes"],
            actor=request.user,
        )
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"Result entered for {item.accession_number}; it is awaiting independent verification.")
    return redirect("lab_order_detail", pk=item.order_id)


@staff_permission_required("patients.cancel_laborder", require_patient_view=True)
def lab_order_cancel(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    order = get_object_or_404(filter_patient_linked_queryset(request.user, LabOrder.objects.all()), pk=pk)
    form = LabCancellationForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Enter a cancellation reason.")
        return redirect("lab_order_detail", pk=pk)
    try:
        cancel_lab_order(
            order=order, actor=request.user, reason=form.cleaned_data["reason"]
        )
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"Laboratory order #{order.pk} cancelled.")
    return redirect("lab_order_detail", pk=pk)
