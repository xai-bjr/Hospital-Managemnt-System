"""Emergency department board and manual clinical triage recording."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset
from .emergency_forms import EmergencyTransitionForm, EmergencyTriageForm, EmergencyVisitForm
from .emergency_services import (
    create_emergency_visit, record_emergency_triage, transition_emergency_visit,
)
from .models import AuditEvent, EmergencyVisit


def _audit(request, model_label, object_pk):
    AuditEvent.objects.create(
        actor=request.user, action="view", model_label=model_label,
        object_pk=str(object_pk), request_path=request.path[:255], metadata={},
    )


@staff_permission_required("patients.view_emergencyvisit", require_patient_view=True)
def emergency_board(request):
    visits = filter_patient_linked_queryset(
        request.user,
        EmergencyVisit.objects.select_related(
            "patient", "assigned_doctor"
        ).prefetch_related("triage_assessments").order_by("status", "arrival_at"),
    )
    status = request.GET.get("status", "").strip()
    if status in EmergencyVisit.Status.values:
        visits = visits.filter(status=status)
    else:
        status = ""
    q = request.GET.get("q", "").strip()
    if q:
        visits = visits.filter(visit_number__icontains=q) | visits.filter(
            patient__health_id__icontains=q
        )
    page = Paginator(visits, 30).get_page(request.GET.get("page"))
    _audit(request, "patients.emergencyvisit", "board")
    return render(request, "patients/emergency_board.html", {
        "visits": page.object_list,
        "page_obj": page,
        "status": status,
        "status_choices": EmergencyVisit.Status.choices,
        "query": q,
        "can_add": request.user.has_perm("patients.add_emergencyvisit"),
    })


@staff_permission_required("patients.add_emergencyvisit", require_patient_view=True)
def emergency_visit_add(request):
    form = EmergencyVisitForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            visit = create_emergency_visit(
                patient=form.cleaned_data["patient"],
                arrival_mode=form.cleaned_data["arrival_mode"],
                presenting_complaint=form.cleaned_data["presenting_complaint"],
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
            messages.success(request, f"Emergency visit {visit.visit_number} created.")
            return redirect("emergency_visit_detail", pk=visit.pk)
    return render(request, "patients/emergency_form.html", {
        "form": form, "page_title": "Register emergency arrival", "submit_label": "Register arrival",
    })


@staff_permission_required("patients.view_emergencyvisit", require_patient_view=True)
def emergency_visit_detail(request, pk):
    visit = get_object_or_404(
        filter_patient_linked_queryset(
            request.user,
            EmergencyVisit.objects.select_related(
                "patient", "assigned_doctor", "admission", "created_by", "closed_by"
            ).prefetch_related("triage_assessments__assessed_by"),
        ),
        pk=pk,
    )
    _audit(request, "patients.emergencyvisit", visit.pk)
    terminal = visit.status in {
        EmergencyVisit.Status.ADMITTED, EmergencyVisit.Status.DISCHARGED,
        EmergencyVisit.Status.TRANSFERRED, EmergencyVisit.Status.LEFT_WITHOUT_BEING_SEEN,
    }
    return render(request, "patients/emergency_visit_detail.html", {
        "visit": visit,
        "triage_form": EmergencyTriageForm(),
        "transition_form": EmergencyTransitionForm(patient=visit.patient, user=request.user),
        "can_triage": (
            not terminal and request.user.has_perm("patients.add_emergencytriageassessment")
        ),
        "can_transition": (
            not terminal and request.user.has_perm("patients.transition_emergencyvisit")
        ),
    })


@staff_permission_required("patients.add_emergencytriageassessment", require_patient_view=True)
def emergency_triage_add(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    visit = get_object_or_404(filter_patient_linked_queryset(request.user, EmergencyVisit.objects.all()), pk=pk)
    form = EmergencyTriageForm(request.POST)
    if form.is_valid():
        try:
            record_emergency_triage(
                visit=visit, actor=request.user, cleaned_data=form.cleaned_data
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Triage assessment recorded. The category was entered by staff, not calculated.")
    else:
        messages.error(request, "Check the triage details and observation values.")
    return redirect("emergency_visit_detail", pk=pk)


@staff_permission_required("patients.transition_emergencyvisit", require_patient_view=True)
def emergency_visit_transition(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    visit = get_object_or_404(EmergencyVisit, pk=pk)
    form = EmergencyTransitionForm(request.POST, patient=visit.patient)
    if form.is_valid():
        try:
            transition_emergency_visit(
                visit=visit,
                actor=request.user,
                target_status=form.cleaned_data["target_status"],
                disposition_note=form.cleaned_data.get("disposition_note", ""),
                assigned_doctor=form.cleaned_data.get("assigned_doctor"),
                admission=form.cleaned_data.get("admission"),
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, f"Emergency visit status updated to {form.cleaned_data['target_status']}.")
    else:
        messages.error(request, "Check the selected status and required fields.")
    return redirect("emergency_visit_detail", pk=pk)
