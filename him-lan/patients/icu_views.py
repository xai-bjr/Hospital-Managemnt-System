"""Staff views for the critical-care flowsheet workspace."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .facility_access import filter_patient_linked_queryset
from .icu_forms import ICUFlowSheetForm
from .icu_services import record_icu_flowsheet_entry
from .models import Admission, AuditEvent, Ward


def _audit(request, model_label, object_pk):
    AuditEvent.objects.create(
        actor=request.user, action="view", model_label=model_label,
        object_pk=str(object_pk), request_path=request.path[:255],
        metadata={"source": "icu-workspace"},
    )


def _visible_icu_admissions(user):
    return filter_patient_linked_queryset(
        user,
        Admission.objects.filter(
            status=Admission.Status.ADMITTED,
            ward__ward_type=Ward.WardType.ICU,
        ).select_related("patient", "ward", "bed", "attending_doctor"),
    )


@staff_permission_required("patients.view_icuflowsheetentry", require_patient_view=True)
def icu_station(request):
    if not request.user.has_perm("patients.view_admission"):
        raise PermissionDenied
    admissions = _visible_icu_admissions(request.user).order_by(
        "ward__name", "bed__bed_number"
    )
    _audit(request, "patients.icuflowsheetentry", "station")
    return render(request, "patients/icu_station.html", {"admissions": admissions})


@staff_permission_required("patients.view_icuflowsheetentry", require_patient_view=True)
def icu_admission_detail(request, pk):
    if not request.user.has_perm("patients.view_admission"):
        raise PermissionDenied
    admission = get_object_or_404(_visible_icu_admissions(request.user), pk=pk)
    entries = admission.icu_flowsheet_entries.select_related("recorded_by").order_by(
        "-recorded_at", "-pk"
    )
    page = Paginator(entries, 50).get_page(request.GET.get("page"))
    _audit(request, "patients.icuflowsheetentry", f"admission:{admission.pk}")
    return render(request, "patients/icu_admission_detail.html", {
        "admission": admission, "entries": page.object_list,
        "page_obj": page, "can_add": request.user.has_perm("patients.add_icuflowsheetentry"),
    })


@staff_permission_required("patients.add_icuflowsheetentry", require_patient_view=True)
def icu_flowsheet_add(request, pk):
    if not request.user.has_perm("patients.view_admission"):
        raise PermissionDenied
    admission = get_object_or_404(_visible_icu_admissions(request.user), pk=pk)
    form = ICUFlowSheetForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            entry = record_icu_flowsheet_entry(
                admission=admission, actor=request.user,
                cleaned_data=form.cleaned_data, request_path=request.path,
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"ICU flowsheet entry #{entry.pk} recorded.")
            return redirect("icu_admission_detail", pk=admission.pk)
    return render(request, "patients/icu_form.html", {"form": form, "admission": admission})
