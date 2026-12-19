"""Facility/department patient visibility helpers and audited scope changes."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .middleware import audit_context, current_audit_context
from .models import FacilityBranch, Patient, StaffFacilityScope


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


def _audit_actor(actor):
    current_actor, request_path = current_audit_context()
    if current_actor is None and actor is not None:
        return audit_context(actor.pk, request_path)
    return audit_context(current_actor, request_path)


@transaction.atomic
def grant_staff_facility_scope(*, user, actor, branch=None, department=None, is_global=False):
    if not actor.is_staff:
        raise ValidationError("Only staff can grant facility access.")
    if not user.is_staff or not user.is_active:
        raise ValidationError("Facility access can only be granted to active staff accounts.")
    if is_global:
        if branch or department:
            raise ValidationError("A global scope cannot also specify a branch or department.")
        scope, created = StaffFacilityScope.objects.get_or_create(
            user=user, is_global=True,
            defaults={"granted_by": actor, "branch": None, "department": None},
        )
    else:
        if branch is None:
            raise ValidationError({"branch": "Select a branch."})
        if department and department.branch_id != branch.pk:
            raise ValidationError({"department": "Choose a department from the selected branch."})
        existing = StaffFacilityScope.objects.filter(user=user, is_global=False, branch=branch)
        if department is None:
            existing = existing.filter(department__isnull=True)
        else:
            existing = existing.filter(department=department)
        scope = existing.first()
        created = scope is None
        if scope is None:
            scope = StaffFacilityScope(
                user=user, branch=branch, department=department,
                is_global=False, granted_by=actor,
            )
        elif not scope.is_active:
            raise ValidationError("This exact scope was previously revoked; create a new access grant after review.")
    if created:
        scope.full_clean()
        with _audit_actor(actor):
            scope.save()
    return scope


@transaction.atomic
def revoke_staff_facility_scope(*, scope, actor, reason):
    scope = StaffFacilityScope.objects.select_for_update().get(pk=scope.pk)
    if not actor.is_staff:
        raise ValidationError("Only staff can revoke facility access.")
    if not scope.is_active:
        raise ValidationError("This facility scope is already revoked.")
    if not reason or not reason.strip():
        raise ValidationError({"reason": "A revocation reason is required."})
    scope.is_active = False
    scope.revoked_by = actor
    scope.revoked_at = timezone.now()
    scope.revocation_reason = reason.strip()
    scope.full_clean()
    with _audit_actor(actor):
        scope.save(update_fields=("is_active", "revoked_by", "revoked_at", "revocation_reason"))
    return scope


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
    "patientportalaccount": "patient",
    "portalappointmentrequest": "account__patient",
}


def filter_patient_linked_queryset(user, queryset):
    """Filter any mapped patient-linked queryset by the user's active scopes."""
    if not facility_scope_enforced():
        return queryset
    model_name = queryset.model._meta.model_name
    if model_name not in PATIENT_RELATION_LOOKUPS:
        # Do not accidentally expose an unmapped patient-linked resource.
        return queryset.none()
    patient_ids = patient_queryset_for_user(user).values("pk")
    lookup = PATIENT_RELATION_LOOKUPS[model_name]
    if lookup is None:
        return queryset.filter(pk__in=patient_ids)
    return queryset.filter(**{f"{lookup}__in": patient_ids})


def patient_from_linked_object(obj):
    """Resolve the owning Patient object from a mapped model instance."""
    model_name = obj._meta.model_name
    if model_name not in PATIENT_RELATION_LOOKUPS:
        return None
    lookup = PATIENT_RELATION_LOOKUPS[model_name]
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
    if patient is None:
        return False
    return user_can_access_patient(user, patient)


class FacilityScopedQuerysetMixin:
    """Apply facility/department restrictions to DRF viewset querysets."""

    def get_queryset(self):
        queryset = super().get_queryset()
        return filter_patient_linked_queryset(self.request.user, queryset)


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
