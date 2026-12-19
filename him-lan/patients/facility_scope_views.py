"""Staff tools for managing branch and department access grants."""
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render

from .decorators import staff_permission_required
from .facility_access import grant_staff_facility_scope, revoke_staff_facility_scope
from .facility_scope_forms import (
    FacilityBranchForm, FacilityScopeRevocationForm, StaffFacilityScopeForm,
)
from .models import FacilityBranch, Patient, StaffFacilityScope


@staff_permission_required("patients.view_facilitybranch")
def facility_scope_dashboard(request):
    if not request.user.has_perm("patients.view_stafffacilityscope"):
        raise PermissionDenied
    branches = FacilityBranch.objects.prefetch_related("departments").order_by("name")
    scopes = StaffFacilityScope.objects.select_related(
        "user", "branch", "department", "granted_by", "revoked_by"
    ).order_by("user__username", "branch__name", "department__name")
    return render(request, "patients/facility_scope_dashboard.html", {
        "branches": branches,
        "scopes": scopes,
        "unassigned_patients": Patient.objects.filter(branch__isnull=True).count(),
    })


@staff_permission_required("patients.manage_facilitybranch")
def facility_branch_add(request):
    form = FacilityBranchForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        branch = form.save()
        messages.success(request, f"Branch {branch.code} created.")
        return redirect("facility_scope_dashboard")
    return render(request, "patients/facility_scope_form.html", {
        "form": form, "page_title": "Add facility branch", "submit_label": "Create branch",
    })


@staff_permission_required("patients.manage_stafffacilityscope")
def facility_scope_add(request):
    form = StaffFacilityScopeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            scope = grant_staff_facility_scope(
                user=data["user"], actor=request.user,
                branch=data.get("branch"), department=data.get("department"),
                is_global=data["scope_type"] == "global",
            )
        except ValidationError as exc:
            if hasattr(exc, "message_dict"):
                for field, errors in exc.message_dict.items():
                    for error in errors:
                        form.add_error(field if field in form.fields else None, error)
            else:
                form.add_error(None, exc)
        else:
            messages.success(request, f"Access scope granted: {scope}.")
            return redirect("facility_scope_dashboard")
    return render(request, "patients/facility_scope_form.html", {
        "form": form, "page_title": "Grant staff facility access", "submit_label": "Grant access",
    })


@staff_permission_required("patients.manage_stafffacilityscope")
def facility_scope_revoke(request, pk):
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    scope = get_object_or_404(StaffFacilityScope, pk=pk)
    form = FacilityScopeRevocationForm(request.POST)
    if form.is_valid():
        try:
            revoke_staff_facility_scope(
                scope=scope, actor=request.user, reason=form.cleaned_data["reason"]
            )
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
        else:
            messages.success(request, "Facility access scope revoked.")
    else:
        messages.error(request, "A revocation reason is required.")
    return redirect("facility_scope_dashboard")
