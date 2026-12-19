"""Manual radiology workflows. No PACS or DICOM provider is connected."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset
from .models import AuditEvent, ImagingOrder, ImagingReport
from .radiology_forms import (
    ImagingCancellationForm, ImagingOrderForm, ImagingReportForm, ImagingScheduleForm,
)
from .radiology_services import (
    cancel_imaging_order, create_imaging_order, create_imaging_report_draft,
    mark_imaging_performed, schedule_imaging_order, start_imaging_order,
    submit_imaging_report, update_imaging_report_draft, verify_imaging_report,
)


def _audit(request, label, pk=""):
    AuditEvent.objects.create(
        actor=request.user, action="view", model_label=label,
        object_pk=str(pk), request_path=request.path[:255], metadata={},
    )


def _show_errors(form, exc):
    if hasattr(exc, "message_dict"):
        for field, errors in exc.message_dict.items():
            for error in errors:
                form.add_error(field if field in form.fields else None, error)
    else:
        form.add_error(None, exc)


@staff_permission_required("patients.view_imagingorder", require_patient_view=True)
def imaging_order_list(request):
    orders = filter_patient_linked_queryset(
        request.user,
        ImagingOrder.objects.select_related(
            "patient", "ordering_doctor", "requested_by", "performed_by"
        ).order_by("-requested_at", "-pk"),
    )
    status = request.GET.get("status", "").strip()
    if status in ImagingOrder.Status.values:
        orders = orders.filter(status=status)
    else:
        status = ""
    query = request.GET.get("q", "").strip()
    if query:
        orders = orders.filter(patient__health_id__icontains=query) | orders.filter(
            accession_number__icontains=query
        )
    _audit(request, "patients.imagingorder", "list")
    page = Paginator(orders, 25).get_page(request.GET.get("page"))
    return render(request, "patients/radiology_order_list.html", {
        "orders": page.object_list,
        "page_obj": page,
        "status": status,
        "status_choices": ImagingOrder.Status.choices,
        "query": query,
        "can_add": request.user.has_perm("patients.add_imagingorder"),
    })


@staff_permission_required("patients.add_imagingorder", require_patient_view=True)
def imaging_order_add(request):
    form = ImagingOrderForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            order = create_imaging_order(
                patient=form.cleaned_data["patient"],
                ordering_doctor=form.cleaned_data["ordering_doctor"],
                encounter=form.cleaned_data.get("encounter"),
                actor=request.user,
                modality=form.cleaned_data["modality"],
                body_site=form.cleaned_data["body_site"],
                procedure_name=form.cleaned_data["procedure_name"],
                clinical_indication=form.cleaned_data["clinical_indication"],
                priority=form.cleaned_data["priority"],
            )
        except ValidationError as exc:
            _show_errors(form, exc)
        else:
            messages.success(request, f"Imaging order {order.accession_number} created.")
            return redirect("imaging_order_detail", pk=order.pk)
    return render(request, "patients/radiology_form.html", {
        "form": form,
        "page_title": "Create imaging order",
        "submit_label": "Create order",
    })


@staff_permission_required("patients.view_imagingorder", require_patient_view=True)
def imaging_order_detail(request, pk):
    order = get_object_or_404(
        filter_patient_linked_queryset(
            request.user,
            ImagingOrder.objects.select_related(
                "patient", "encounter", "ordering_doctor", "requested_by",
                "scheduled_by", "started_by", "performed_by", "cancelled_by",
            ),
        ),
        pk=pk,
    )
    _audit(request, "patients.imagingorder", order.pk)
    can_view_report = request.user.has_perm("patients.view_imagingreport")
    report = getattr(order, "report", None) if can_view_report else None
    return render(request, "patients/radiology_order_detail.html", {
        "order": order,
        "report": report,
        "can_schedule": (
            order.status == ImagingOrder.Status.ORDERED
            and request.user.has_perm("patients.change_imagingorder")
        ),
        "can_start": (
            order.status == ImagingOrder.Status.SCHEDULED
            and request.user.has_perm("patients.change_imagingorder")
        ),
        "can_perform": (
            order.status == ImagingOrder.Status.IN_PROGRESS
            and request.user.has_perm("patients.change_imagingorder")
        ),
        "can_cancel": (
            order.status in {ImagingOrder.Status.ORDERED, ImagingOrder.Status.SCHEDULED}
            and request.user.has_perm("patients.cancel_imagingorder")
        ),
        "can_create_report": (
            order.status == ImagingOrder.Status.PERFORMED
            and not hasattr(order, "report")
            and request.user.has_perm("patients.add_imagingreport")
        ),
        "can_edit_report": (
            report is not None
            and report.status == ImagingReport.Status.DRAFT
            and request.user.has_perm("patients.change_imagingreport")
        ),
        "can_submit_report": (
            report is not None
            and report.status == ImagingReport.Status.DRAFT
            and request.user.has_perm("patients.change_imagingreport")
        ),
        "can_verify_report": (
            report is not None
            and report.status == ImagingReport.Status.SUBMITTED
            and request.user.has_perm("patients.verify_imagingreport")
        ),
    })


@staff_permission_required("patients.change_imagingorder", require_patient_view=True)
def imaging_order_action(request, pk, action):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    order = get_object_or_404(filter_patient_linked_queryset(request.user, ImagingOrder.objects.all()), pk=pk)
    try:
        if action == "schedule":
            form = ImagingScheduleForm(request.POST)
            if not form.is_valid():
                messages.error(request, "Enter a valid future examination time.")
                return redirect("imaging_order_detail", pk=pk)
            order = schedule_imaging_order(
                order=order, actor=request.user,
                scheduled_for=form.cleaned_data["scheduled_for"],
            )
        elif action == "start":
            order = start_imaging_order(order=order, actor=request.user)
        elif action == "performed":
            order = mark_imaging_performed(order=order, actor=request.user)
        elif action == "cancel":
            if not request.user.has_perm("patients.cancel_imagingorder"):
                raise PermissionDenied
            form = ImagingCancellationForm(request.POST)
            if not form.is_valid():
                messages.error(request, "Enter a cancellation reason.")
                return redirect("imaging_order_detail", pk=pk)
            order = cancel_imaging_order(
                order=order, actor=request.user, reason=form.cleaned_data["reason"]
            )
        else:
            messages.error(request, "Unknown imaging action.")
            return redirect("imaging_order_detail", pk=pk)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, f"{order.accession_number}: {order.status}.")
    return redirect("imaging_order_detail", pk=pk)


@staff_permission_required("patients.add_imagingreport", require_patient_view=True)
def imaging_report_add(request, pk):
    order = get_object_or_404(ImagingOrder, pk=pk)
    form = ImagingReportForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            create_imaging_report_draft(
                order=order, actor=request.user, cleaned_data=form.cleaned_data,
            )
        except ValidationError as exc:
            _show_errors(form, exc)
        else:
            messages.success(request, "Report draft created. Submit it for independent verification when ready.")
            return redirect("imaging_order_detail", pk=order.pk)
    return render(request, "patients/radiology_form.html", {
        "form": form,
        "page_title": f"Draft report · {order.accession_number}",
        "submit_label": "Save report draft",
    })


@staff_permission_required("patients.change_imagingreport", require_patient_view=True)
def imaging_report_edit(request, pk):
    report = get_object_or_404(filter_patient_linked_queryset(request.user, ImagingReport.objects.select_related("order")), pk=pk)
    if report.status != ImagingReport.Status.DRAFT:
        messages.error(request, "Submitted or verified reports cannot be edited.")
        return redirect("imaging_order_detail", pk=report.order_id)
    form = ImagingReportForm(request.POST or None, initial={
        "technique": report.technique,
        "findings": report.findings,
        "impression": report.impression,
        "recommendations": report.recommendations,
    })
    if request.method == "POST" and form.is_valid():
        try:
            update_imaging_report_draft(
                report=report, actor=request.user, cleaned_data=form.cleaned_data,
            )
        except ValidationError as exc:
            _show_errors(form, exc)
        else:
            messages.success(request, "Imaging report draft updated.")
            return redirect("imaging_order_detail", pk=report.order_id)
    return render(request, "patients/radiology_form.html", {
        "form": form,
        "page_title": f"Edit report draft · {report.order.accession_number}",
        "submit_label": "Save draft",
    })


@staff_permission_required("patients.change_imagingreport", require_patient_view=True)
def imaging_report_submit(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    report = get_object_or_404(filter_patient_linked_queryset(request.user, ImagingReport.objects.all()), pk=pk)
    try:
        submit_imaging_report(report=report, actor=request.user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, "Report submitted and locked pending independent verification.")
    return redirect("imaging_order_detail", pk=report.order_id)


@staff_permission_required("patients.verify_imagingreport", require_patient_view=True)
def imaging_report_verify(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    report = get_object_or_404(ImagingReport, pk=pk)
    try:
        verify_imaging_report(report=report, actor=request.user)
    except ValidationError as exc:
        messages.error(request, "; ".join(exc.messages))
    else:
        messages.success(request, "Imaging report independently verified and order completed.")
    return redirect("imaging_order_detail", pk=report.order_id)
