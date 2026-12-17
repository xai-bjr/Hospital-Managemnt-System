from contextlib import contextmanager
from contextvars import ContextVar


_audit_context = ContextVar("hims_audit_context", default=(None, ""))


def current_audit_context():
    return _audit_context.get()


@contextmanager
def audit_context(actor_id, request_path=""):
    token = _audit_context.set((actor_id, request_path[:255]))
    try:
        yield
    finally:
        _audit_context.reset(token)


class AuditContextMiddleware:
    """Make the authenticated Django request actor available to model signals."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        actor_id = (
            request.user.pk
            if getattr(request, "user", None) is not None
            and request.user.is_authenticated
            else None
        )
        with audit_context(actor_id, request.path):
            return self.get_response(request)
