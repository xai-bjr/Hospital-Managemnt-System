from django.db.models import Q

from .facility_access import facility_scope_enforced
from .models import BloodProductUnit, StaffFacilityScope


def blood_unit_queryset_for_user(user, queryset=None):
    queryset = queryset if queryset is not None else BloodProductUnit.objects.all()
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
