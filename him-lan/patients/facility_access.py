"""Facility/department patient visibility helpers and audited scope changes."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .middleware import audit_context, current_audit_context
from .models import Patient, StaffFacilityScope


def facility_scope_enforced():
    return bool(getattr(settings, "HIMS_ENFORCE_FACILITY_SCOPES", False))


def patient_queryset_for_user(user, queryset=None):
    queryset = queryset if queryset is not None else Patient.objects.all()
    if not facility_scope_enforced():
        return queryset
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return queryset.none()
    if user.is_superuser:
        return queryset
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return queryset
    visible = Q(pk__in=[])
    for scope in scopes.select_related("branch", "department"):
        if scope.is_global:
            return queryset
        if not scope.branch_id:
            continue
        if scope.department_id:
            visible |= Q(branch_id=scope.branch_id, department_id=scope.department_id)
        else:
            visible |= Q(branch_id=scope.branch_id)
    return queryset.filter(visible).distinct()


def user_can_access_patient(user, patient):
    if not facility_scope_enforced():
        return True
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return True
    if not patient.branch_id:
        return False
    return scopes.filter(
        Q(department__isnull=True, branch_id=patient.branch_id)
        | Q(branch_id=patient.branch_id, department_id=patient.department_id)
    ).exists()



def facility_branch_queryset_for_user(user, queryset=None):
    """Return active branches a staff member may assign or administer."""
    from .models import FacilityBranch

    queryset = queryset if queryset is not None else FacilityBranch.objects.filter(is_active=True)
    if not facility_scope_enforced():
        return queryset
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return queryset.none()
    if user.is_superuser:
        return queryset
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return queryset
    branch_ids = scopes.filter(branch__is_active=True).values("branch_id")
    return queryset.filter(pk__in=branch_ids)


def facility_department_queryset_for_user(user, branch_id=None, queryset=None):
    """Return departments within branches or department scopes granted to staff."""
    from .models import Department

    queryset = queryset if queryset is not None else Department.objects.all()
    if branch_id:
        queryset = queryset.filter(branch_id=branch_id)
    if not facility_scope_enforced():
        return queryset
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return queryset.none()
    if user.is_superuser:
        return queryset
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return queryset
    allowed = Q(pk__in=[])
    for scope in scopes.select_related("branch", "department"):
        if scope.is_global:
            return queryset
        if not scope.branch_id:
            continue
        if scope.department_id:
            allowed |= Q(pk=scope.department_id, branch_id=scope.branch_id)
        else:
            allowed |= Q(branch_id=scope.branch_id)
    return queryset.filter(allowed).distinct()



def theatre_queryset_for_user(user, queryset=None):
    """Return operating theatres assigned to branches/departments visible to staff."""
    from .models import OperatingTheatre

    queryset = queryset if queryset is not None else OperatingTheatre.objects.filter(is_active=True)
    if not facility_scope_enforced():
        return queryset
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return queryset.none()
    if user.is_superuser:
        return queryset
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return queryset
    allowed = Q(pk__in=[])
    for scope in scopes.select_related("branch", "department"):
        if scope.branch_id and scope.department_id:
            allowed |= Q(branch_id=scope.branch_id, department_id=scope.department_id)
        elif scope.branch_id:
            allowed |= Q(branch_id=scope.branch_id)
    return queryset.filter(allowed).distinct()


def user_can_access_theatre(user, theatre):
    if not facility_scope_enforced():
        return True
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    if not theatre.branch_id:
        return False
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    return scopes.filter(is_global=True).exists() or scopes.filter(
        Q(branch_id=theatre.branch_id, department__isnull=True)
        | Q(branch_id=theatre.branch_id, department_id=theatre.department_id)
    ).exists()


def doctor_queryset_for_user(user, queryset=None):
    """Restrict clinician choices to departments inside the staff scope."""
    from .models import Doctor

    queryset = queryset if queryset is not None else Doctor.objects.all()
    if not facility_scope_enforced():
        return queryset
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return queryset.none()
    if user.is_superuser:
        return queryset
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return queryset
    allowed = Q(pk__in=[])
    for scope in scopes.select_related("branch", "department"):
        if scope.branch_id and scope.department_id:
            allowed |= Q(department_id=scope.department_id)
        elif scope.branch_id:
            allowed |= Q(department__branch_id=scope.branch_id)
    return queryset.filter(allowed).distinct()


def user_can_access_doctor(user, doctor):
    if not facility_scope_enforced():
        return True
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    if not doctor.department_id or not doctor.department.branch_id:
        return False
    return doctor_queryset_for_user(user).filter(pk=doctor.pk).exists()


def user_can_assign_patient_scope(user, branch, department=None):
    """Check whether a user may register a patient in the selected branch/department."""
    if not facility_scope_enforced():
        return True
    if not branch or not branch.is_active:
        return False
    if department and department.branch_id != branch.pk:
        return False
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return False
    if user.is_superuser:
        return True
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return True
    return scopes.filter(
        Q(department__isnull=True, branch_id=branch.pk)
        | Q(branch_id=branch.pk, department_id=department.pk if department else None)
    ).exists()


def _audit_actor(actor):
    current_actor, request_path = current_audit_context()
    if current_actor is None and actor is not None:
        return audit_context(actor.pk, request_path)
    return audit_context(current_actor, request_path)


# Relation paths used to resolve the owning patient for every patient-linked
# resource. Unknown models fail closed whenever facility scopes are enforced.
PATIENT_RELATION_LOOKUPS = {
    "patient": None,
    "appointment": "patient",
    "vitalsign": "patient",
    "invoice": "patient",
    "admission": "patient",
    "admissiontransfer": "admission__patient",
    "clinicqueueentry": "patient",
    "clinicalencounter": "patient",
    "laborder": "patient",
    "laborderitem": "order__patient",
    "encountercharge": "encounter__patient",
    "invoicepayment": "invoice__patient",
    "nursingobservation": "admission__patient",
    "referral": "patient",
    "referralevent": "referral__patient",
    "medicationprescription": "patient",
    "medicationprescriptionitem": "prescription__patient",
    "medicationadministration": "prescription_item__prescription__patient",
    "imagingorder": "patient",
    "imagingreport": "order__patient",
    "emergencyvisit": "patient",
    "emergencytriageassessment": "visit__patient",
    "icuflowsheetentry": "admission__patient",
    "surgicalcase": "patient",
    "surgicalcaseevent": "surgical_case__patient",
    "bloodproductrequest": "patient",
    "bloodproductallocation": "request__patient",
    "bloodbankevent": "",
    "bloodproductunit": "",
    "clinicalencounteraddendum": "encounter__patient",
    "medicationstockmovement": "",
    "patientportalaccount": "patient",
    "portalappointmentrequest": "account__patient",
    # Facility/department and catalogue records are not patient-owned; module
    # permissions continue to govern them.
    "department": "",
    "ward": "",
    "bed": "",
    "billingcatalogitem": "",
    "invoiceitem": "",
    "doctor": "",
    "facilitybranch": "",
    "stafffacilityscope": "",
    "medication": "",
    "medicationbatch": "",
    "labtestcatalog": "",
    "supplyitem": "",
    "supplylot": "",
    "stockmovement": "",
    "supplymovement": "",
}



def facility_resource_queryset_for_user(
    user, queryset, *, branch_lookup="branch_id", department_lookup="department_id"
):
    """Filter non-patient resources through branch/department grants."""
    if not facility_scope_enforced():
        return queryset
    if not getattr(user, "is_authenticated", False) or not user.is_staff:
        return queryset.none()
    if user.is_superuser:
        return queryset
    scopes = StaffFacilityScope.objects.filter(user=user, is_active=True)
    if scopes.filter(is_global=True).exists():
        return queryset
    allowed = Q(pk__in=[])
    for scope in scopes.select_related("branch", "department"):
        if not scope.branch_id:
            continue
        if scope.department_id:
            allowed |= Q(**{
                branch_lookup: scope.branch_id,
                department_lookup: scope.department_id,
            })
        else:
            allowed |= Q(**{branch_lookup: scope.branch_id})
    return queryset.filter(allowed).distinct()


def user_can_access_ward(user, ward):
    return facility_resource_queryset_for_user(
        user, type(ward).objects.filter(pk=ward.pk)
    ).exists()


def filter_patient_linked_queryset(user, queryset):
    """Filter any mapped patient-linked queryset by the user's active scopes."""
    if not facility_scope_enforced():
        return queryset
    model_name = queryset.model._meta.model_name
    resource_lookups = {
        "ward": ("branch_id", "department_id"),
        "bed": ("ward__branch_id", "ward__department_id"),
        "doctor": ("department__branch_id", "department_id"),
        "bloodproductunit": ("branch_id", "department_id"),
    }
    if model_name in resource_lookups:
        branch_lookup, department_lookup = resource_lookups[model_name]
        return facility_resource_queryset_for_user(
            user, queryset,
            branch_lookup=branch_lookup,
            department_lookup=department_lookup,
        )
    if model_name not in PATIENT_RELATION_LOOKUPS:
        # Do not accidentally expose an unmapped patient-linked resource.
        return queryset.none()
    patient_ids = patient_queryset_for_user(user).values("pk")
    lookup = PATIENT_RELATION_LOOKUPS[model_name]
    if lookup == "":
        return queryset
    if lookup is None:
        return queryset.filter(pk__in=patient_ids)
    return queryset.filter(**{f"{lookup}__in": patient_ids})


def patient_from_linked_object(obj):
    """Resolve the owning Patient object from a mapped model instance."""
    model_name = obj._meta.model_name
    if model_name not in PATIENT_RELATION_LOOKUPS:
        return None
    lookup = PATIENT_RELATION_LOOKUPS[model_name]
    if lookup == "":
        return None
    if lookup is None:
        return obj
    current = obj
    for part in lookup.split("__"):
        current = getattr(current, part, None)
        if current is None:
            return None
    return current


def user_can_access_linked_object(user, obj):
    if not facility_scope_enforced():
        return True
    patient = patient_from_linked_object(obj)
    if obj._meta.model_name in PATIENT_RELATION_LOOKUPS and PATIENT_RELATION_LOOKUPS[obj._meta.model_name] == "":
        return True
    if patient is None:
        return False
    return user_can_access_patient(user, patient)


class FacilityScopedQuerysetMixin:
    """Apply facility/department restrictions to DRF reads and writes."""

    def get_queryset(self):
        queryset = super().get_queryset()
        return filter_patient_linked_queryset(self.request.user, queryset)

    def _check_saved_object_scope(self, obj):
        if not user_can_access_linked_object(self.request.user, obj):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied(
                "The selected patient is outside your assigned facility or department scope."
            )

    def perform_create(self, serializer):
        with transaction.atomic():
            instance = serializer.save()
            self._check_saved_object_scope(instance)

    def perform_update(self, serializer):
        with transaction.atomic():
            instance = serializer.save()
            self._check_saved_object_scope(instance)


@transaction.atomic
def grant_staff_facility_scope(*, user, actor, branch=None, department=None, is_global=False):
    if not actor.is_staff or not actor.is_active:
        raise ValidationError("Only active staff can grant facility access.")
    if not user.is_staff or not user.is_active:
        raise ValidationError("Facility access can only be granted to active staff accounts.")
    if is_global:
        if branch or department:
            raise ValidationError("A global scope cannot also specify a branch or department.")
        scope = StaffFacilityScope.objects.filter(user=user, is_global=True).first()
        if scope and not scope.is_active:
            raise ValidationError("This global scope was previously revoked; request a new approval workflow.")
        if scope is None:
            scope = StaffFacilityScope(
                user=user, is_global=True, branch=None, department=None, granted_by=actor,
            )
    else:
        if branch is None:
            raise ValidationError({"branch": "Select a branch."})
        if not branch.is_active:
            raise ValidationError({"branch": "An inactive branch cannot be granted."})
        if department and department.branch_id != branch.pk:
            raise ValidationError({"department": "Choose a department from the selected branch."})
        existing = StaffFacilityScope.objects.filter(
            user=user, is_global=False, branch=branch, department=department
        ).first()
        if existing and not existing.is_active:
            raise ValidationError("This exact scope was previously revoked; create a new grant after review.")
        scope = existing or StaffFacilityScope(
            user=user, branch=branch, department=department,
            is_global=False, granted_by=actor,
        )
    if scope.pk is None:
        scope.full_clean()
        with _audit_actor(actor):
            scope.save()
    return scope
