from rest_framework.permissions import DjangoModelPermissions


PATIENT_LINKED_MODELS = {
    "patient", "appointment", "vitalsign", "invoice", "admission",
    "admissiontransfer", "clinicqueueentry", "clinicalencounter",
    "clinicalencounteraddendum", "laborder", "laborderitem",
    "encountercharge", "invoicepayment", "nursingobservation",
    "referral", "referralevent", "medicationprescription",
    "medicationprescriptionitem", "medicationadministration",
    "imagingorder", "imagingreport", "patientportalaccount",
    "portalappointmentrequest", "emergencyvisit",
    "emergencytriageassessment", "icuflowsheetentry",
    "surgicalcase", "surgicalcaseevent",
    "bloodproductrequest", "bloodproductallocation",
}


class HIMSModelPermissions(DjangoModelPermissions):
    """Require active staff and explicit model permissions, including custom actions."""

    perms_map = {
        "GET": ["%(app_label)s.view_%(model_name)s"],
        "OPTIONS": ["%(app_label)s.view_%(model_name)s"],
        "HEAD": ["%(app_label)s.view_%(model_name)s"],
        "POST": ["%(app_label)s.add_%(model_name)s"],
        "PUT": ["%(app_label)s.change_%(model_name)s"],
        "PATCH": ["%(app_label)s.change_%(model_name)s"],
        "DELETE": [],
    }

    def get_required_permissions(self, method, model_cls):
        action = getattr(self, "_view_action", None)
        if action == "addenda" and method == "POST":
            return [
                f"{model_cls._meta.app_label}.view_clinicalencounter",
                f"{model_cls._meta.app_label}.add_clinicalencounteraddendum",
            ]
        if action in {"discharge", "transfer", "call", "start", "cancel", "no_show", "sign", "transition"}:
            method = "PATCH"
        return super().get_required_permissions(method, model_cls)

    def has_permission(self, request, view):
        self._view_action = getattr(view, "action", None)
        user = request.user
        if not (
            user
            and user.is_authenticated
            and user.is_active
            and user.is_staff
        ):
            return False

        queryset = getattr(view, "queryset", None)
        model = getattr(queryset, "model", None)
        if (
            model
            and model._meta.model_name in PATIENT_LINKED_MODELS
            and not user.has_perm("patients.view_patient")
        ):
            return False
        return super().has_permission(request, view)
