"""Manual blood-bank inventory and two-person attestation workflows."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .blood_bank_access import blood_unit_queryset_for_user
from .blood_bank_forms import (
    BloodCrossmatchForm, BloodProductIssueForm, BloodProductRequestForm,
    BloodProductUnitForm, BloodUnitReservationForm, BloodUnitScreeningForm,
)
from .blood_bank_services import (
    create_blood_product_request, create_blood_product_unit,
    issue_blood_product_unit, record_blood_crossmatch,
    record_blood_unit_screening, reserve_blood_product_unit,
)
from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset
from .models import (
    AuditEvent, BloodBankEvent, BloodProductAllocation,
    BloodProductRequest, BloodProductUnit,
)


def _audit(request, model_label, object_pk):
    AuditEvent.objects.create(
        actor=request.user, action="view", model_label=model_label,
        object_pk=str(object_pk), request_path=request.path[:255],
        metadata={"source": "blood-bank"},
    )


def _add_errors(form, exc):
    if hasattr(exc, "message_dict"):
        for field, errors in exc.message_dict.items():
            for error in errors:
                form.add_error(field if field in form.fields else None, error)
    else:
        form.add_error(None, exc)


@staff_permission_required("patients.view_bloodproductunit")
def blood_bank_inventory(request):
    units = blood_unit_queryset_for_user(
        request.user, BloodProductUnit.objects.select_related("branch", "department")
    )
    status = request.GET.get("status", "").strip()
    if status in BloodProductUnit.Status.values:
        units = units.filter(status=status)
    else:
        status = ""
    _audit(request, "patients.bloodproductunit", "inventory")
    return render(request, "patients/blood_bank_inventory.html", {
        "units": units.order_by("expires_at", "unit_number")[:200],
        "status_choices": BloodProductUnit.Status.choices,
        "status": status,
        "can_add": request.user.has_perm("patients.add_bloodproductunit"),
    })


@staff_permission_required("patients.add_bloodproductunit")
def blood_bank_unit_add(request):
    form = BloodProductUnitForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            unit = create_blood_product_unit(
                cleaned_data=form.cleaned_data, actor=request.user,
                request_path=request.path,
            )
        except ValidationError as exc:
            _add_errors(form, exc)
        else:
            messages.success(request, f"Unit {unit.unit_number} registered in quarantine.")
            return redirect("blood_bank_inventory")
    return render(request, "patients/blood_bank_form.html", {
        "form": form, "title": "Register blood component", "submit": "Register in quarantine",
    })


@staff_permission_required("patients.change_bloodproductunit")
def blood_bank_unit_screening(request, pk):
    unit = get_object_or_404(
        blood_unit_queryset_for_user(request.user, BloodProductUnit.objects.select_related("branch", "department")),
        pk=pk,
    )
    if request.method == "POST":
        form = BloodUnitScreeningForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                record_blood_unit_screening(
                    unit=unit, actor=request.user,
                    verifier=form.cleaned_data["verifier"],
                    screening_status=form.cleaned_data["screening_status"],
                    note=form.cleaned_data["note"],
                    request_path=request.path,
                )
            except ValidationError as exc:
                _add_errors(form, exc)
            else:
                messages.success(request, "Two-person screening attestation recorded.")
                return redirect("blood_bank_inventory")
    else:
        form = BloodUnitScreeningForm(user=request.user)
    return render(request, "patients/blood_bank_screening.html", {"unit": unit, "form": form})


@staff_permission_required("patients.view_bloodproductrequest", require_patient_view=True)
def blood_bank_request_list(request):
    requests = filter_patient_linked_queryset(
        request.user,
        BloodProductRequest.objects.select_related("patient", "requested_by", "created_by").prefetch_related("allocations"),
    )
    _audit(request, "patients.bloodproductrequest", "list")
    return render(request, "patients/blood_bank_requests.html", {
        "requests": requests.order_by("-requested_at", "-pk")[:200],
        "can_add": request.user.has_perm("patients.add_bloodproductrequest"),
    })


@staff_permission_required("patients.add_bloodproductrequest", require_patient_view=True)
def blood_bank_request_add(request):
    form = BloodProductRequestForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            blood_request = create_blood_product_request(
                cleaned_data=form.cleaned_data, actor=request.user,
                request_path=request.path,
            )
        except ValidationError as exc:
            _add_errors(form, exc)
        else:
            messages.success(request, f"Blood-component request #{blood_request.pk} created.")
            return redirect("blood_bank_request_detail", pk=blood_request.pk)
    return render(request, "patients/blood_bank_form.html", {
        "form": form, "title": "Create blood-component request", "submit": "Create request",
    })


@staff_permission_required("patients.view_bloodproductrequest", require_patient_view=True)
def blood_bank_request_detail(request, pk):
    blood_request = get_object_or_404(
        filter_patient_linked_queryset(
            request.user,
            BloodProductRequest.objects.select_related("patient", "requested_by", "created_by"),
        ),
        pk=pk,
    )
    allocations = blood_request.allocations.select_related(
        "unit", "crossmatch_performed_by", "crossmatch_verified_by",
        "issued_by", "issue_checked_by",
    ).order_by("-created_at")
    events = BloodBankEvent.objects.filter(
        request=blood_request
    ).select_related("actor", "second_person").order_by("occurred_at", "pk")
    reservation_form = None
    if request.user.has_perm("patients.add_bloodproductallocation") and blood_request.status in {
        BloodProductRequest.Status.REQUESTED, BloodProductRequest.Status.PARTIAL,
    }:
        reservation_form = BloodUnitReservationForm(
            blood_request=blood_request, user=request.user,
        )
    _audit(request, "patients.bloodproductrequest", blood_request.pk)
    return render(request, "patients/blood_bank_request_detail.html", {
        "blood_request": blood_request,
        "allocations": allocations,
        "events": events,
        "reservation_form": reservation_form,
        "can_reserve": reservation_form is not None,
    })


@staff_permission_required("patients.add_bloodproductallocation", require_patient_view=True)
def blood_bank_reserve_unit(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    blood_request = get_object_or_404(
        filter_patient_linked_queryset(request.user, BloodProductRequest.objects.select_related("patient")),
        pk=pk,
    )
    form = BloodUnitReservationForm(request.POST, blood_request=blood_request, user=request.user)
    if form.is_valid():
        try:
            reserve_blood_product_unit(
                blood_request=blood_request, unit=form.cleaned_data["unit"],
                actor=request.user, request_path=request.path,
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Blood unit reserved; compatibility has not been determined.")
    else:
        messages.error(request, "Select a valid available unit for this request.")
    return redirect("blood_bank_request_detail", pk=pk)


@staff_permission_required("patients.change_bloodproductallocation", require_patient_view=True)
def blood_bank_crossmatch(request, pk):
    allocation = get_object_or_404(
        filter_patient_linked_queryset(
            request.user,
            BloodProductAllocation.objects.select_related("request__patient", "unit"),
        ),
        pk=pk,
    )
    if request.method == "POST":
        form = BloodCrossmatchForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                record_blood_crossmatch(
                    allocation=allocation, actor=request.user,
                    verifier=form.cleaned_data["verifier"],
                    sample_reference=form.cleaned_data["sample_reference"],
                    compatibility_result=form.cleaned_data["compatibility_result"],
                    note=form.cleaned_data["note"], request_path=request.path,
                )
            except ValidationError as exc:
                _add_errors(form, exc)
            else:
                messages.success(request, "Staff-recorded crossmatch attestation saved.")
                return redirect("blood_bank_request_detail", pk=allocation.request_id)
    else:
        form = BloodCrossmatchForm(user=request.user)
    return render(request, "patients/blood_bank_allocation_form.html", {
        "form": form, "allocation": allocation, "title": "Record crossmatch attestation",
        "submit": "Save crossmatch record",
    })


@staff_permission_required("patients.change_bloodproductallocation", require_patient_view=True)
def blood_bank_issue(request, pk):
    allocation = get_object_or_404(
        filter_patient_linked_queryset(
            request.user,
            BloodProductAllocation.objects.select_related("request__patient", "unit"),
        ),
        pk=pk,
    )
    if request.method == "POST":
        form = BloodProductIssueForm(request.POST, user=request.user)
        if form.is_valid():
            try:
                issue_blood_product_unit(
                    allocation=allocation, actor=request.user,
                    issue_checker=form.cleaned_data["issue_checker"],
                    patient_identity_confirmed=form.cleaned_data["patient_identity_confirmed"],
                    unit_identity_confirmed=form.cleaned_data["unit_identity_confirmed"],
                    note=form.cleaned_data["note"], request_path=request.path,
                )
            except ValidationError as exc:
                _add_errors(form, exc)
            else:
                messages.success(request, "Unit issue recorded with two-person identity verification.")
                return redirect("blood_bank_request_detail", pk=allocation.request_id)
    else:
        form = BloodProductIssueForm(user=request.user)
    return render(request, "patients/blood_bank_allocation_form.html", {
        "form": form, "allocation": allocation, "title": "Verify and issue blood component",
        "submit": "Record verified issue",
    })
