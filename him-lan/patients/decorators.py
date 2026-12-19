from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def staff_permission_required(permission, require_patient_view=False):
    """Require an active signed-in staff user and a specific Django permission."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required(login_url="login")
        def wrapped(request, *args, **kwargs):
            user = request.user
            if (not user.is_active or not user.is_staff or not user.has_perm(permission)
                or (require_patient_view and not user.has_perm("patients.view_patient"))):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator
