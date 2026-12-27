"""Staff workspace for theatre scheduling and peri-operative coordination."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset, theatre_queryset_for_user
from .models import AuditEvent, OperatingTheatre, SurgicalCase
from .theatre_forms import (
    OperatingTheatreForm, SurgicalCaseForm, SurgicalChecklistForm,
    SurgicalTransitionForm,
)
from .theatre_services import (
    create_operating_theatre, create_surgical_case,
    record_surgical_checklist, transition_surgical_case,
)


def _audit(request, model_label, object_pk):
    AuditEvent.objects.create(
        actor=request.user,
        action="view",
        model_label=model_label,
        object_pk=str(object_pk),
        request_path=request.path[:255],
        metadata={"source": "operating-theatre"},
    )


def _visible_cases(user):
    theatres = theatre_queryset_for_user(user, OperatingTheatre.objects.filter(is_active=True))
    return filter_patient_linked_queryset(
        user,
        SurgicalCase.objects.select_related(
            "patient", "theatre", "surgeon", "anaesthetist", "created_by"
        ).filter(theatre__in=theatres),
    )


@staff_permission_required("patients.view_surgicalcase", require_patient_view=True)
def theatre_board(request):
    cases = _visible_cases(request.user)
    status = request.GET.get("status", "").strip()
    if status in SurgicalCase.Status.values:
        cases = cases.filter(status=status)
    else:
        status = ""
    selected_theatre = request.GET.get("theatre", "").strip()
    if selected_theatre.isdigit():
        cases = cases.filter(theatre_id=int(selected_theatre))
    theatres = theatre_queryset_for_user(
        request.user, OperatingTheatre.objects.filter(is_active=True)
    )
    _audit(request, "patients.surgicalcase", "board")
    return render(request, "patients/theatre_board.html", {
        "cases": cases.order_by("planned_start", "theatre__name")[:150],
        "theatres": theatres,
        "status_choices": SurgicalCase.Status.choices,
        "status": status,
        "selected_theatre": selected_theatre,
        "can_add": request.user.has_perm("patients.add_surgicalcase"),
    })


@staff_permission_required("patients.manage_operatingtheatre")
def operating_theatre_add(request):
    form = OperatingTheatreForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            theatre = create_operating_theatre(
                cleaned_data=form.cleaned_data, actor=request.user
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Theatre {theatre.name} created.")
            return redirect("theatre_board")
    return render(request, "patients/theatre_resource_form.html", {"form": form})


@staff_permission_required("patients.add_surgicalcase", require_patient_view=True)
def surgical_case_add(request):
    form = SurgicalCaseForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            case = create_surgical_case(
                cleaned_data=form.cleaned_data,
                actor=request.user,
                request_path=request.path,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Surgical case #{case.pk} scheduled.")
            return redirect("surgical_case_detail", pk=case.pk)
    return render(request, "patients/theatre_case_form.html", {"form": form})


@staff_permission_required("patients.view_surgicalcase", require_patient_view=True)
def surgical_case_detail(request, pk):
    case = get_object_or_404(
        _visible_cases(request.user).prefetch_related("events__actor"),
        pk=pk,
    )
    _audit(request, "patients.surgicalcase", case.pk)
    checklist_form = (
        SurgicalChecklistForm()
        if case.status in {SurgicalCase.Status.PLANNED, SurgicalCase.Status.PREPARATION}
        and request.user.has_perm("patients.change_surgicalcase")
        else None
    )
    transition_form = None
    if request.user.has_perm("patients.change_surgicalcase"):
        candidate = SurgicalTransitionForm(surgical_case=case)
        if candidate.fields["target_status"].choices:
            transition_form = candidate
    return render(request, "patients/theatre_case_detail.html", {
        "case": case,
        "events": case.events.all(),
        "checklist_rows": (
            ("Patient identity", case.patient_identity_confirmed),
            ("Consent review", case.consent_record_reviewed),
            ("Procedure and site", case.procedure_and_site_confirmed),
            ("Anaesthesia review", case.anaesthesia_review_recorded),
            ("Blood plan review", case.blood_plan_reviewed),
        ),
        "checklist_form": checklist_form,
        "transition_form": transition_form,
    })


@staff_permission_required("patients.change_surgicalcase", require_patient_view=True)
def surgical_case_checklist(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    case = get_object_or_404(_visible_cases(request.user), pk=pk)
    form = SurgicalChecklistForm(request.POST)
    if form.is_valid():
        try:
            record_surgical_checklist(
                surgical_case=case, actor=request.user,
                cleaned_data=form.cleaned_data, request_path=request.path,
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Pre-operative checklist saved with staff attribution.")
    else:
        messages.error(request, "Review the checklist fields.")
    return redirect("surgical_case_detail", pk=pk)


@staff_permission_required("patients.change_surgicalcase", require_patient_view=True)
def surgical_case_transition(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    case = get_object_or_404(_visible_cases(request.user), pk=pk)
    form = SurgicalTransitionForm(request.POST, surgical_case=case)
    if form.is_valid():
        try:
            transition_surgical_case(
                surgical_case=case, actor=request.user,
                target_status=form.cleaned_data["target_status"],
                note=form.cleaned_data.get("note", ""),
                request_path=request.path,
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Surgical case status updated.")
    else:
        messages.error(request, "Select a valid next status and complete its required note.")
    return redirect("surgical_case_detail", pk=pk)
