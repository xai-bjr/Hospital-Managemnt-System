from django.contrib import admin, messages

from .models import (
    Admission, AdmissionTransfer, Appointment, AuditEvent, Bed, BillingCatalogItem, BloodProductUnit, BloodProductRequest, BloodProductAllocation, BloodBankEvent,
    ClinicalEncounter, ClinicalEncounterAddendum, ClinicQueueEntry, Department, Doctor, EncounterCharge, NursingObservation,
    Invoice, InvoiceItem, InvoicePayment, LabOrder, LabOrderItem, LabTestCatalog,
    FacilityBranch, StaffFacilityScope, ImagingOrder, ImagingReport, EmergencyTriageAssessment, ICUFlowSheetEntry, OperatingTheatre, SurgicalCase, SurgicalCaseEvent, EmergencyVisit, Medication, MedicationAdministration, MedicationBatch, MedicationPrescription,
    MedicationPrescriptionItem, MedicationStockMovement,
    Patient, Referral, ReferralEvent, StockMovement, SupplyItem,
    SupplyLot, VitalSign, Ward,
)


@admin.action(description="Deactivate selected patients and release their beds")
def deactivate_patients(modeladmin, request, queryset):
    count = 0
    skipped_active_admissions = 0
    for patient in queryset.filter(is_active=True).iterator():
        if Admission.objects.filter(
            patient=patient, status=Admission.Status.ADMITTED
        ).exists():
            skipped_active_admissions += 1
            continue
        patient.is_active = False
        patient.assigned_bed = None
        patient.save(update_fields=("is_active", "assigned_bed"))
        count += 1
    modeladmin.message_user(
        request,
        f"{count} patient record(s) deactivated; "
        f"{skipped_active_admissions} active admission(s) skipped. "
        "Discharge active admissions before deactivation.",
        messages.WARNING if skipped_active_admissions else messages.SUCCESS,
    )


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    can_delete = False
    readonly_fields = ("description", "cost")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("name", "head_doctor")
    search_fields = ("name", "head_doctor")
    ordering = ("name",)


@admin.register(Ward)
class WardAdmin(admin.ModelAdmin):
    list_display = ("name", "ward_type", "branch", "department", "capacity", "bed_count")
    list_filter = ("branch", "department", "ward_type")
    search_fields = ("name", "branch__name", "department__name")
    list_select_related = ("branch", "department")

    @admin.display(description="Configured beds")
    def bed_count(self, obj):
        return obj.beds.count()


@admin.register(Bed)
class BedAdmin(admin.ModelAdmin):
    list_display = ("bed_number", "ward", "occupancy")
    list_filter = ("ward", "is_occupied")
    search_fields = ("bed_number", "ward__name")
    readonly_fields = ("is_occupied",)

    @admin.display(boolean=True, description="Occupied")
    def occupancy(self, obj):
        return obj.is_occupied


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = ("first_name", "last_name", "specialization", "department", "is_available")
    list_filter = ("department", "is_available", "specialization")
    search_fields = ("first_name", "last_name", "specialization", "phone")


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = (
        "health_id", "first_name", "last_name", "gender",
        "assigned_bed", "is_active", "admission_date",
    )
    list_filter = ("is_active", "gender", "blood_group")
    search_fields = ("health_id", "first_name", "last_name", "contact_number")
    readonly_fields = ("health_id", "admission_date", "assigned_bed")
    exclude = ("scan_file_3d",)
    actions = (deactivate_patients,)
    list_select_related = ("assigned_bed",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(VitalSign)
class VitalSignAdmin(admin.ModelAdmin):
    list_display = ("patient", "recorded_at", "blood_pressure", "heart_rate", "temperature")
    list_filter = ("recorded_at",)
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    list_select_related = ("patient",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("appointment_date", "duration_minutes", "patient", "doctor", "status")
    list_filter = ("status", "appointment_date", "doctor__department")
    search_fields = (
        "patient__health_id", "patient__first_name", "patient__last_name",
        "doctor__first_name", "doctor__last_name",
    )
    list_select_related = ("patient", "doctor")
    date_hierarchy = "appointment_date"

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "date_issued", "total_amount", "is_paid", "payment_method")
    list_filter = ("is_paid", "payment_method", "date_issued")
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    list_select_related = ("patient",)
    inlines = (InvoiceItemInline,)
    readonly_fields = ("patient", "encounter", "currency_code", "date_issued", "is_paid", "payment_method")
    date_hierarchy = "date_issued"


    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor", "action", "model_label", "object_pk", "request_path")
    list_filter = ("action", "model_label", "created_at")
    search_fields = ("actor__username", "model_label", "object_pk", "request_path")
    list_select_related = ("actor",)
    readonly_fields = (
        "actor", "action", "model_label", "object_pk",
        "request_path", "created_at", "metadata",
    )
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


admin.site.site_header = "Hospital Information System — Staff Administration"
admin.site.site_title = "HIMS Administration"
admin.site.index_title = "Manage prototype records"


@admin.register(Admission)
class AdmissionAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "ward", "bed", "status", "admitted_at", "discharged_at")
    list_filter = ("status", "ward", "admitted_at")
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    list_select_related = ("patient", "ward", "bed", "attending_doctor")
    readonly_fields = tuple(field.name for field in Admission._meta.fields)
    date_hierarchy = "admitted_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AdmissionTransfer)
class AdmissionTransferAdmin(admin.ModelAdmin):
    list_display = ("admission", "from_ward", "from_bed", "to_ward", "to_bed", "occurred_at")
    list_filter = ("from_ward", "to_ward", "occurred_at")
    search_fields = ("admission__patient__health_id", "reason")
    readonly_fields = tuple(field.name for field in AdmissionTransfer._meta.fields)
    date_hierarchy = "occurred_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SupplyItem)
class SupplyItemAdmin(admin.ModelAdmin):
    list_display = ("item_code", "name", "category", "unit_of_measure", "reorder_level", "is_active")
    list_filter = ("category", "is_active")
    search_fields = ("item_code", "name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(SupplyLot)
class SupplyLotAdmin(admin.ModelAdmin):
    list_display = ("item", "lot_code", "quantity_on_hand", "expiry_date", "storage_location")
    list_filter = ("expiry_date", "item__category")
    search_fields = ("item__item_code", "item__name", "lot_code")
    readonly_fields = ("quantity_on_hand", "received_at", "created_at", "updated_at")
    list_select_related = ("item",)


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    list_display = ("occurred_at", "lot", "movement_type", "quantity", "actor", "reference")
    list_filter = ("movement_type", "occurred_at")
    search_fields = ("lot__lot_code", "lot__item__item_code", "reference", "actor__username")
    readonly_fields = tuple(field.name for field in StockMovement._meta.fields)
    list_select_related = ("lot", "lot__item", "actor")
    date_hierarchy = "occurred_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ClinicQueueEntry)
class ClinicQueueEntryAdmin(admin.ModelAdmin):
    list_display = (
        "queue_date", "queue_number", "patient", "doctor", "status", "arrived_at",
    )
    list_filter = ("queue_date", "status", "doctor")
    search_fields = (
        "patient__health_id", "patient__first_name", "patient__last_name",
        "doctor__first_name", "doctor__last_name",
    )
    list_select_related = ("patient", "doctor", "appointment", "checked_in_by")
    readonly_fields = tuple(field.name for field in ClinicQueueEntry._meta.fields)
    date_hierarchy = "queue_date"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ClinicalEncounter)
class ClinicalEncounterAdmin(admin.ModelAdmin):
    list_display = (
        "id", "patient", "doctor", "status", "created_at", "signed_at", "signed_by",
    )
    list_filter = ("status", "doctor", "created_at")
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    list_select_related = ("patient", "doctor", "authored_by", "signed_by")
    readonly_fields = tuple(field.name for field in ClinicalEncounter._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BillingCatalogItem)
class BillingCatalogItemAdmin(admin.ModelAdmin):
    list_display = (
        "item_code", "name", "category", "default_price", "currency_code", "is_active",
    )
    list_filter = ("category", "is_active", "currency_code")
    search_fields = ("item_code", "name", "description")
    readonly_fields = ("created_at", "updated_at")


@admin.register(EncounterCharge)
class EncounterChargeAdmin(admin.ModelAdmin):
    list_display = (
        "id", "encounter", "description", "quantity", "line_total",
        "currency_code", "status", "created_at",
    )
    list_filter = ("status", "currency_code", "created_at")
    search_fields = (
        "encounter__patient__health_id", "encounter__patient__first_name",
        "encounter__patient__last_name", "description", "billing_item__item_code",
    )
    list_select_related = ("encounter", "billing_item", "invoice", "created_by")
    readonly_fields = tuple(field.name for field in EncounterCharge._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InvoicePayment)
class InvoicePaymentAdmin(admin.ModelAdmin):
    list_display = (
        "id", "invoice", "amount", "payment_method", "reference",
        "received_by", "received_at",
    )
    list_filter = ("payment_method", "received_at")
    search_fields = (
        "invoice__patient__health_id", "invoice__patient__first_name",
        "invoice__patient__last_name", "reference",
    )
    list_select_related = ("invoice", "received_by")
    readonly_fields = tuple(field.name for field in InvoicePayment._meta.fields)
    date_hierarchy = "received_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LabTestCatalog)
class LabTestCatalogAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "specimen_type", "result_unit", "is_active")
    list_filter = ("is_active", "specimen_type")
    search_fields = ("code", "name", "specimen_type")


@admin.register(LabOrder)
class LabOrderAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "ordering_doctor", "status", "ordered_at", "ordered_by")
    list_filter = ("status", "ordered_at")
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    list_select_related = ("patient", "ordering_doctor", "encounter", "ordered_by")
    readonly_fields = tuple(field.name for field in LabOrder._meta.fields)
    date_hierarchy = "ordered_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LabOrderItem)
class LabOrderItemAdmin(admin.ModelAdmin):
    list_display = (
        "accession_number", "order", "test", "specimen_type", "status",
        "collected_at", "resulted_at", "verified_at",
    )
    list_filter = ("status", "test", "created_at")
    search_fields = (
        "accession_number", "order__patient__health_id",
        "order__patient__first_name", "order__patient__last_name", "test__name",
    )
    list_select_related = ("order", "order__patient", "test", "collected_by", "resulted_by", "verified_by")
    readonly_fields = tuple(field.name for field in LabOrderItem._meta.fields)
    date_hierarchy = "created_at"

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if not request.user.has_perm("patients.change_laborderitem"):
            queryset = queryset.exclude(status=LabOrderItem.Status.RESULTED)
        return queryset

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ClinicalEncounterAddendum)
class ClinicalEncounterAddendumAdmin(admin.ModelAdmin):
    list_display = ("id", "encounter", "reason", "authored_by", "created_at")
    list_filter = ("created_at",)
    search_fields = (
        "encounter__patient__health_id",
        "encounter__patient__first_name",
        "encounter__patient__last_name",
        "reason",
        "content",
        "authored_by__username",
    )
    list_select_related = ("encounter", "encounter__patient", "authored_by")
    readonly_fields = tuple(
        field.name for field in ClinicalEncounterAddendum._meta.fields
    )
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(NursingObservation)
class NursingObservationAdmin(admin.ModelAdmin):
    list_display = (
        "id", "admission", "recorded_at", "heart_rate_bpm",
        "temperature_c", "oxygen_saturation_percent", "recorded_by",
    )
    list_filter = ("recorded_at", "admission__ward")
    search_fields = (
        "admission__patient__health_id",
        "admission__patient__first_name",
        "admission__patient__last_name",
        "recorded_by__username",
    )
    list_select_related = ("admission", "admission__patient", "recorded_by")
    readonly_fields = tuple(field.name for field in NursingObservation._meta.fields)
    date_hierarchy = "recorded_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Referral)
class ReferralAdmin(admin.ModelAdmin):
    list_display = (
        "id", "patient", "destination_specialty", "destination_facility",
        "referring_doctor", "status", "created_at",
    )
    list_filter = ("status", "destination_specialty", "created_at")
    search_fields = (
        "patient__health_id", "patient__first_name", "patient__last_name",
        "destination_specialty", "destination_facility", "referral_reason",
        "external_reference",
    )
    list_select_related = (
        "patient", "referring_doctor", "referred_to_doctor", "created_by",
    )
    readonly_fields = tuple(field.name for field in Referral._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ReferralEvent)
class ReferralEventAdmin(admin.ModelAdmin):
    list_display = ("referral", "event_type", "actor", "created_at")
    list_filter = ("event_type", "created_at")
    search_fields = (
        "referral__patient__health_id",
        "referral__destination_specialty",
        "notes",
        "actor__username",
    )
    list_select_related = ("referral", "referral__patient", "actor")
    readonly_fields = tuple(field.name for field in ReferralEvent._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Medication)
class MedicationAdmin(admin.ModelAdmin):
    list_display = ("medication_code", "generic_name", "strength", "dosage_form", "is_active")
    list_filter = ("is_active", "dosage_form")
    search_fields = ("medication_code", "generic_name", "brand_name", "strength")


class PharmacyReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MedicationBatch)
class MedicationBatchAdmin(PharmacyReadOnlyAdmin):
    list_display = ("medication", "lot_code", "expiry_date", "quantity_on_hand", "storage_location")
    list_filter = ("medication", "expiry_date")
    search_fields = ("medication__generic_name", "lot_code")
    readonly_fields = tuple(field.name for field in MedicationBatch._meta.fields)


@admin.register(MedicationPrescription)
class MedicationPrescriptionAdmin(PharmacyReadOnlyAdmin):
    list_display = ("id", "patient", "prescriber", "status", "created_at", "signed_at")
    list_filter = ("status", "created_at")
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    readonly_fields = tuple(field.name for field in MedicationPrescription._meta.fields)


@admin.register(MedicationPrescriptionItem)
class MedicationPrescriptionItemAdmin(PharmacyReadOnlyAdmin):
    list_display = ("prescription", "medication", "dose_text", "frequency_text", "quantity")
    search_fields = ("medication__generic_name", "prescription__patient__health_id")
    readonly_fields = tuple(field.name for field in MedicationPrescriptionItem._meta.fields)


@admin.register(MedicationStockMovement)
class MedicationStockMovementAdmin(PharmacyReadOnlyAdmin):
    list_display = ("occurred_at", "batch", "movement_type", "quantity", "prescription_item", "actor")
    list_filter = ("movement_type", "occurred_at")
    search_fields = ("batch__lot_code", "reference", "actor__username")
    readonly_fields = tuple(field.name for field in MedicationStockMovement._meta.fields)


@admin.register(MedicationAdministration)
class MedicationAdministrationAdmin(PharmacyReadOnlyAdmin):
    list_display = ("administered_at", "prescription_item", "status", "recorded_by", "admission")
    list_filter = ("status", "administered_at")
    search_fields = ("prescription_item__prescription__patient__health_id", "recorded_by__username")
    readonly_fields = tuple(field.name for field in MedicationAdministration._meta.fields)


class ImagingReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ImagingOrder)
class ImagingOrderAdmin(ImagingReadOnlyAdmin):
    list_display = (
        "accession_number", "patient", "modality", "procedure_name",
        "priority", "status", "requested_at",
    )
    list_filter = ("modality", "priority", "status", "requested_at")
    search_fields = ("accession_number", "patient__health_id", "procedure_name", "body_site")
    list_select_related = ("patient", "ordering_doctor", "requested_by")
    readonly_fields = tuple(field.name for field in ImagingOrder._meta.fields)


@admin.register(ImagingReport)
class ImagingReportAdmin(ImagingReadOnlyAdmin):
    list_display = ("order", "status", "authored_by", "submitted_by", "verified_by", "authored_at")
    list_filter = ("status", "authored_at")
    search_fields = ("order__accession_number", "order__patient__health_id")
    list_select_related = ("order", "authored_by", "submitted_by", "verified_by")
    readonly_fields = tuple(field.name for field in ImagingReport._meta.fields)


@admin.register(FacilityBranch)
class FacilityBranchAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("code", "name", "address")


@admin.register(StaffFacilityScope)
class StaffFacilityScopeAdmin(admin.ModelAdmin):
    list_display = ("user", "branch", "department", "is_global", "is_active", "granted_by", "granted_at")
    list_filter = ("is_global", "is_active", "branch", "department")
    search_fields = ("user__username", "branch__name", "department__name")
    readonly_fields = tuple(field.name for field in StaffFacilityScope._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class EmergencyWorkflowReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(EmergencyVisit)
class EmergencyVisitAdmin(EmergencyWorkflowReadOnlyAdmin):
    list_display = ("visit_number", "patient", "arrival_at", "arrival_mode", "status", "assigned_doctor")
    list_filter = ("status", "arrival_mode", "arrival_at")
    search_fields = ("visit_number", "patient__health_id", "patient__first_name", "patient__last_name")
    list_select_related = ("patient", "assigned_doctor", "created_by")
    readonly_fields = tuple(field.name for field in EmergencyVisit._meta.fields)


@admin.register(EmergencyTriageAssessment)
class EmergencyTriageAssessmentAdmin(EmergencyWorkflowReadOnlyAdmin):
    list_display = ("visit", "acuity", "assessed_at", "assessed_by")
    list_filter = ("acuity", "assessed_at")
    search_fields = ("visit__visit_number", "visit__patient__health_id")
    list_select_related = ("visit", "assessed_by")
    readonly_fields = tuple(field.name for field in EmergencyTriageAssessment._meta.fields)


@admin.register(ICUFlowSheetEntry)
class ICUFlowSheetEntryAdmin(admin.ModelAdmin):
    list_display = (
        "admission", "parameter", "numeric_value", "text_value",
        "unit", "recorded_at", "recorded_by",
    )
    list_filter = ("parameter", "recorded_at", "admission__ward")
    search_fields = (
        "admission__patient__health_id",
        "admission__patient__first_name",
        "admission__patient__last_name",
        "recorded_by__username",
    )
    list_select_related = ("admission", "admission__patient", "recorded_by")
    readonly_fields = tuple(field.name for field in ICUFlowSheetEntry._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OperatingTheatre)
class OperatingTheatreAdmin(admin.ModelAdmin):
    list_display = ("name", "branch", "department", "location", "is_active")
    list_filter = ("branch", "department", "is_active")
    search_fields = ("name", "branch__name", "department__name")
    readonly_fields = tuple(field.name for field in OperatingTheatre._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SurgicalCase)
class SurgicalCaseAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "theatre", "planned_start", "surgeon", "status")
    list_filter = ("status", "theatre", "planned_start")
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name", "procedure_name")
    list_select_related = ("patient", "theatre", "surgeon", "anaesthetist")
    readonly_fields = tuple(field.name for field in SurgicalCase._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SurgicalCaseEvent)
class SurgicalCaseEventAdmin(admin.ModelAdmin):
    list_display = ("surgical_case", "from_status", "to_status", "actor", "occurred_at")
    list_filter = ("to_status", "occurred_at")
    list_select_related = ("surgical_case", "actor")
    readonly_fields = tuple(field.name for field in SurgicalCaseEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BloodProductUnit)
class BloodProductUnitAdmin(admin.ModelAdmin):
    list_display = ("unit_number", "component", "branch", "status", "screening_status", "expires_at")
    list_filter = ("component", "status", "screening_status", "branch", "expires_at")
    search_fields = ("unit_number", "branch__name", "storage_location")
    list_select_related = ("branch", "department", "screened_by", "screening_verified_by")
    readonly_fields = tuple(field.name for field in BloodProductUnit._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BloodProductRequest)
class BloodProductRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "component", "units_requested", "status", "requested_at")
    list_filter = ("component", "status", "requested_at")
    search_fields = ("patient__health_id", "patient__first_name", "patient__last_name")
    list_select_related = ("patient", "requested_by", "created_by")
    readonly_fields = tuple(field.name for field in BloodProductRequest._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BloodProductAllocation)
class BloodProductAllocationAdmin(admin.ModelAdmin):
    list_display = ("request", "unit", "status", "compatibility_result", "issued_at")
    list_filter = ("status", "compatibility_result", "created_at")
    list_select_related = ("request", "request__patient", "unit")
    readonly_fields = tuple(field.name for field in BloodProductAllocation._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BloodBankEvent)
class BloodBankEventAdmin(admin.ModelAdmin):
    list_display = ("event_type", "unit", "request", "allocation", "actor", "second_person", "occurred_at")
    list_filter = ("event_type", "occurred_at")
    list_select_related = ("unit", "request", "allocation", "actor", "second_person")
    readonly_fields = tuple(field.name for field in BloodBankEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
