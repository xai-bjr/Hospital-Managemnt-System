"""Staff web views for pharmacy catalogue, prescriptions and eMAR entries."""
from datetime import timedelta

from django.utils import timezone

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Sum
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset
from .models import (
    AuditEvent, Medication, MedicationBatch,
    MedicationPrescription, MedicationPrescriptionItem, MedicationStockMovement,
)
from .pharmacy_forms import (
    AllergyReviewForm, MedicationAdministrationForm, MedicationBatchForm,
    MedicationDispenseForm, MedicationForm, MedicationPrescriptionForm,
    MedicationPrescriptionItemForm, PharmacyStockMovementForm,
    PrescriptionCancelForm,
)
from .pharmacy_services import (
    add_prescription_item, cancel_medication_prescription,
    create_medication_prescription, dispense_prescription_item,
    record_medication_administration, record_pharmacy_stock_movement,
    sign_medication_prescription,
)


def _audit(request, label, object_pk=""):
    AuditEvent.objects.create(
        actor=request.user, action="view", model_label=label,
        object_pk=str(object_pk), request_path=request.path[:255], metadata={},
    )


def _add_errors(form, exc):
    if hasattr(exc, "message_dict"):
        for field, errors in exc.message_dict.items():
            for error in errors:
                form.add_error(field if field in form.fields else None, error)
    else:
        form.add_error(None, exc)


@staff_permission_required("patients.view_medication")
def pharmacy_dashboard(request):
    _audit(request, "patients.medication", "pharmacy")
    medicines = list(
        Medication.objects.filter(is_active=True).annotate(
            on_hand=Sum("batches__quantity_on_hand")
        ).order_by("generic_name", "strength")
    )
    low_stock = []
    for medicine in medicines:
        medicine.on_hand = medicine.on_hand or 0
        if medicine.on_hand <= 0:
            low_stock.append(medicine)
    today = timezone.localdate()
    expiring_batches = MedicationBatch.objects.filter(
        medication__is_active=True,
        quantity_on_hand__gt=0,
        expiry_date__isnull=False,
        expiry_date__lte=today + timedelta(days=60),
    ).select_related("medication").order_by("expiry_date")[:50]
    movements = MedicationStockMovement.objects.select_related(
        "batch", "batch__medication", "actor", "prescription_item"
    )[:25]
    return render(request, "patients/pharmacy_dashboard.html", {
        "medicines": medicines,
        "low_stock": low_stock,
        "expiring_batches": expiring_batches,
        "movements": movements,
        "today": today,
        "can_add_medicine": request.user.has_perm("patients.add_medication"),
        "can_add_batch": request.user.has_perm("patients.add_medicationbatch"),
        "can_record_stock": request.user.has_perm("patients.add_medicationstockmovement"),
    })


@staff_permission_required("patients.add_medication")
def medication_add(request):
    form = MedicationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Medication catalogue entry saved. Create a batch and record a stock receipt.")
        return redirect("pharmacy_dashboard")
    return render(request, "patients/pharmacy_form.html", {
        "form": form, "page_title": "Add medication catalogue entry", "submit_label": "Save medicine",
    })


@staff_permission_required("patients.add_medicationbatch")
def medication_batch_add(request):
    form = MedicationBatchForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        batch = form.save(commit=False)
        batch.quantity_on_hand = 0
        batch.save()
        messages.success(request, "Medication batch created with zero stock. Record a receipt to increase its balance.")
        return redirect("pharmacy_dashboard")
    return render(request, "patients/pharmacy_form.html", {
        "form": form, "page_title": "Add medication batch", "submit_label": "Create batch",
    })


@staff_permission_required("patients.add_medicationstockmovement")
def medication_stock_movement_add(request):
    form = PharmacyStockMovementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            record_pharmacy_stock_movement(
                batch=form.cleaned_data["batch"],
                movement_type=form.cleaned_data["movement_type"],
                quantity=form.cleaned_data["quantity"],
                reference=form.cleaned_data["reference"],
                notes=form.cleaned_data["notes"],
                actor=request.user,
            )
        except ValidationError as exc:
            _add_errors(form, exc)
        else:
            messages.success(request, "Pharmacy stock ledger updated.")
            return redirect("pharmacy_dashboard")
    return render(request, "patients/pharmacy_form.html", {
        "form": form, "page_title": "Record pharmacy stock movement", "submit_label": "Record movement",
    })


@staff_permission_required("patients.view_medicationprescription", require_patient_view=True)
def medication_prescription_list(request):
    prescriptions = MedicationPrescription.objects.select_related(
        "patient", "prescriber", "created_by", "signed_by"
    )
    selected_status = request.GET.get("status", "").strip()
    if selected_status in MedicationPrescription.Status.values:
        prescriptions = prescriptions.filter(status=selected_status)
    _audit(request, "patients.medicationprescription", "list")
    page_obj = Paginator(prescriptions, 25).get_page(request.GET.get("page"))
    return render(request, "patients/medication_prescription_list.html", {
        "page_obj": page_obj,
        "prescriptions": page_obj.object_list,
        "selected_status": selected_status,
        "status_choices": MedicationPrescription.Status.choices,
        "can_add": request.user.has_perm("patients.add_medicationprescription"),
    })


@staff_permission_required("patients.add_medicationprescription", require_patient_view=True)
def medication_prescription_add(request):
    form = MedicationPrescriptionForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            prescription = create_medication_prescription(
                patient=form.cleaned_data["patient"],
                encounter=form.cleaned_data.get("encounter"),
                prescriber=form.cleaned_data["prescriber"],
                actor=request.user,
            )
        except ValidationError as exc:
            _add_errors(form, exc)
        else:
            messages.success(request, "Prescription draft created. Add its medication items before signing.")
            return redirect("medication_prescription_detail", pk=prescription.pk)
    return render(request, "patients/pharmacy_form.html", {
        "form": form, "page_title": "Create prescription draft", "submit_label": "Create draft",
    })


@staff_permission_required("patients.view_medicationprescription", require_patient_view=True)
def medication_prescription_detail(request, pk):
    prescription = get_object_or_404(filter_patient_linked_queryset(request.user, MedicationPrescription.objects.select_related(
            "patient", "encounter", "prescriber", "created_by", "signed_by",
            "allergy_reviewed_by", "cancelled_by",
        ).prefetch_related(
            "items__medication", "items__dispense_movements__batch",
            "items__administrations__recorded_by",
        )),
        pk=pk,
    )
    _audit(request, "patients.medicationprescription", prescription.pk)
    return render(request, "patients/medication_prescription_detail.html", {
        "prescription": prescription,
        "items": prescription.items.all(),
        "can_add_item": (
            prescription.status == MedicationPrescription.Status.DRAFT
            and request.user.has_perm("patients.add_medicationprescriptionitem")
        ),
        "can_sign": (
            prescription.status == MedicationPrescription.Status.DRAFT
            and request.user.has_perm("patients.sign_medicationprescription")
        ),
        "can_cancel": (
            prescription.status != MedicationPrescription.Status.CANCELLED
            and request.user.has_perm("patients.cancel_medicationprescription")
        ),
        "can_dispense": request.user.has_perm("patients.add_medicationstockmovement"),
        "can_administer": request.user.has_perm("patients.add_medicationadministration"),
    })


@staff_permission_required("patients.add_medicationprescriptionitem", require_patient_view=True)
def medication_prescription_item_add(request, pk):
    prescription = get_object_or_404(filter_patient_linked_queryset(request.user, MedicationPrescription.objects.all()), pk=pk)
    form = MedicationPrescriptionItemForm(request.POST or None)
    if prescription.status != MedicationPrescription.Status.DRAFT:
        messages.error(request, "Medication items cannot be added after signing.")
        return redirect("medication_prescription_detail", pk=pk)
    if request.method == "POST" and form.is_valid():
        try:
            add_prescription_item(
                prescription=prescription,
                medication=form.cleaned_data.pop("medication"),
                cleaned_data=form.cleaned_data,
            )
        except ValidationError as exc:
            _add_errors(form, exc)
        else:
            messages.success(request, "Medication item added to the draft.")
            return redirect("medication_prescription_detail", pk=pk)
    return render(request, "patients/pharmacy_form.html", {
        "form": form, "page_title": f"Add item to prescription #{pk}", "submit_label": "Add item",
    })


@staff_permission_required("patients.sign_medicationprescription", require_patient_view=True)
def medication_prescription_sign(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    prescription = get_object_or_404(filter_patient_linked_queryset(request.user, MedicationPrescription.objects.all()), pk=pk)
    form = AllergyReviewForm(request.POST)
    if form.is_valid():
        try:
            sign_medication_prescription(
                prescription=prescription,
                actor=request.user,
                allergy_review_note=form.cleaned_data["allergy_review_note"],
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Prescription signed. Pharmacy dispensing is now enabled.")
            return redirect("medication_prescription_detail", pk=pk)
    messages.error(request, "The prescription was not signed. Review the allergy note and required items.")
    return redirect("medication_prescription_detail", pk=pk)


@staff_permission_required("patients.cancel_medicationprescription", require_patient_view=True)
def medication_prescription_cancel(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    prescription = get_object_or_404(filter_patient_linked_queryset(request.user, MedicationPrescription.objects.all()), pk=pk)
    form = PrescriptionCancelForm(request.POST)
    if form.is_valid():
        try:
            cancel_medication_prescription(
                prescription=prescription,
                actor=request.user,
                reason=form.cleaned_data["reason"],
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Prescription cancelled with a recorded reason.")
    else:
        messages.error(request, "A reason is required to cancel the prescription.")
    return redirect("medication_prescription_detail", pk=pk)


@staff_permission_required("patients.add_medicationstockmovement", require_patient_view=True)
def medication_item_dispense(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    item = get_object_or_404(filter_patient_linked_queryset(request.user, MedicationPrescriptionItem.objects.select_related("prescription")), pk=pk
    )
    form = MedicationDispenseForm(request.POST)
    if form.is_valid():
        try:
            movements = dispense_prescription_item(
                prescription_item=item, actor=request.user,
                quantity=form.cleaned_data["quantity"],
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(
                request,
                f"Dispensed {sum(m.quantity for m in movements)} stock unit(s) using expiry-first batch selection.",
            )
    else:
        messages.error(request, "Enter a valid whole-number dispense quantity.")
    return redirect("medication_prescription_detail", pk=item.prescription_id)


@staff_permission_required("patients.add_medicationadministration", require_patient_view=True)
def medication_administration_add(request, pk):
    item = get_object_or_404(filter_patient_linked_queryset(request.user, MedicationPrescriptionItem.objects.select_related("prescription", "medication", "prescription__patient")),
        pk=pk,
    )
    form = MedicationAdministrationForm(
        request.POST or None, prescription_item=item
    )
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            record = record_medication_administration(
                prescription_item=item,
                actor=request.user,
                status=data["status"],
                dose_administered=data.get("dose_administered", ""),
                route=data.get("route", ""),
                units_administered=data.get("units_administered") or 0,
                reason=data.get("reason", ""),
                admission=data.get("admission"),
                scheduled_for=data.get("scheduled_for"),
            )
        except ValidationError as exc:
            _add_errors(form, exc)
        else:
            messages.success(request, f"Medication administration event #{record.pk} recorded.")
            return redirect("medication_prescription_detail", pk=item.prescription_id)
    return render(request, "patients/pharmacy_form.html", {
        "form": form,
        "page_title": f"Record administration for {item.medication}",
        "submit_label": "Record administration",
    })
