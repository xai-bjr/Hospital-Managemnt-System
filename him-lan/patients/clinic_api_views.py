from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from django.utils.dateparse import parse_date
from .facility_access import FacilityScopedQuerysetMixin
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied, ValidationError
from rest_framework.response import Response

from .api_permissions import HIMSModelPermissions
from .clinic_api_serializers import (
    ClinicQueueCheckInSerializer, ClinicQueueEntrySerializer,
    ClinicalEncounterAddendumInputSerializer, ClinicalEncounterAddendumSerializer,
    ClinicalEncounterSerializer,
)
from .clinic_services import (
    create_encounter_addendum, save_encounter_draft,
    sign_clinical_encounter, transition_queue_entry,
)
from .models import AuditEvent, ClinicalEncounter, ClinicQueueEntry


class ClinicQueueViewSet(FacilityScopedQuerysetMixin, viewsets.ModelViewSet):
    permission_classes = (HIMSModelPermissions,)
    queryset = ClinicQueueEntry.objects.select_related(
        'patient', 'doctor', 'appointment', 'checked_in_by'
    ).all()
    serializer_class = ClinicQueueEntrySerializer
    http_method_names = ['get', 'post', 'head', 'options']
    search_fields = (
        'patient__health_id', 'patient__first_name', 'patient__last_name',
        'doctor__first_name', 'doctor__last_name',
    )
    ordering_fields = ('queue_date', 'queue_number', 'status')
    ordering = ('queue_date', 'doctor__last_name', 'queue_number')

    def get_queryset(self):
        if not self.request.user.has_perm('patients.view_patient'):
            raise PermissionDenied('Patient-record access permission is required.')
        queryset = super().get_queryset()
        if self.action == 'list':
            raw_date = self.request.query_params.get('date')
            selected_date = parse_date(raw_date) if raw_date else timezone.localdate()
            if selected_date is None:
                raise ValidationError({'date': 'Use YYYY-MM-DD for the queue date.'})
            queryset = queryset.filter(queue_date=selected_date)
            doctor_id = self.request.query_params.get('doctor')
            if doctor_id and doctor_id.isdigit():
                queryset = queryset.filter(doctor_id=int(doctor_id))
        return queryset

    def get_serializer_class(self):
        if self.action == 'create':
            return ClinicQueueCheckInSerializer
        return ClinicQueueEntrySerializer

    def _record_access(self, action, entry=None):
        AuditEvent.objects.create(
            actor=self.request.user, action=action,
            model_label='patients.clinicqueueentry',
            object_pk=str(entry.pk if entry else 'list'),
            request_path=self.request.path[:255], metadata={'source': 'api'},
        )

    def list(self, request, *args, **kwargs):
        self._record_access('view')
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        entry = self.get_object()
        self._record_access('view', entry)
        return Response(self.get_serializer(entry).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry = serializer.save()
        return Response(ClinicQueueEntrySerializer(entry, context=self.get_serializer_context()).data, status=201)

    def _transition(self, request, target_status):
        entry = self.get_object()
        try:
            entry = transition_queue_entry(
                queue_entry=entry, target_status=target_status, actor=request.user
            )
        except DjangoValidationError as exc:
            detail = getattr(exc, 'message_dict', {'detail': exc.messages})
            raise ValidationError(detail) from exc
        return Response(ClinicQueueEntrySerializer(entry, context=self.get_serializer_context()).data)

    @action(detail=True, methods=('post',))
    def call(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.CALLED)

    @action(detail=True, methods=('post',))
    def start(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.IN_CONSULTATION)

    @action(detail=True, methods=('post',))
    def cancel(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.CANCELLED)

    @action(detail=True, methods=('post',))
    def no_show(self, request, pk=None):
        return self._transition(request, ClinicQueueEntry.Status.NO_SHOW)


class ClinicalEncounterViewSet(FacilityScopedQuerysetMixin, viewsets.ModelViewSet):
    permission_classes = (HIMSModelPermissions,)
    queryset = ClinicalEncounter.objects.select_related(
        'patient', 'doctor', 'queue_entry', 'appointment', 'authored_by', 'signed_by'
    ).all()
    serializer_class = ClinicalEncounterSerializer
    http_method_names = ['get', 'patch', 'post', 'head', 'options']

    def get_queryset(self):
        if not self.request.user.has_perm('patients.view_patient'):
            raise PermissionDenied('Patient-record access permission is required.')
        return super().get_queryset()
    search_fields = ('patient__health_id', 'patient__first_name', 'patient__last_name', 'doctor__last_name')
    ordering_fields = ('created_at', 'status', 'signed_at')
    ordering = ('-created_at',)

    def _record_access(self, action, encounter=None):
        AuditEvent.objects.create(
            actor=self.request.user, action=action,
            model_label='patients.clinicalencounter',
            object_pk=str(encounter.pk if encounter else 'list'),
            request_path=self.request.path[:255], metadata={'source': 'api'},
        )

    def list(self, request, *args, **kwargs):
        self._record_access('view')
        return super().list(request, *args, **kwargs)

    def retrieve(self, request, *args, **kwargs):
        encounter = self.get_object()
        self._record_access('view', encounter)
        return Response(self.get_serializer(encounter).data)

    def create(self, request, *args, **kwargs):
        raise MethodNotAllowed('POST', detail='Encounters are created when a queue ticket enters consultation.')

    def perform_update(self, serializer):
        try:
            encounter = save_encounter_draft(
                encounter=serializer.instance, actor=self.request.user,
                cleaned_data=serializer.validated_data,
            )
        except DjangoValidationError as exc:
            detail = getattr(exc, 'message_dict', {'detail': exc.messages})
            raise ValidationError(detail) from exc
        serializer.instance = encounter

    @action(detail=True, methods=('post',))
    def sign(self, request, pk=None):
        encounter = self.get_object()
        try:
            encounter = sign_clinical_encounter(encounter=encounter, actor=request.user)
        except DjangoValidationError as exc:
            detail = getattr(exc, 'message_dict', {'detail': exc.messages})
            raise ValidationError(detail) from exc
        return Response(ClinicalEncounterSerializer(encounter, context=self.get_serializer_context()).data)

    @action(detail=True, methods=("get", "post"))
    def addenda(self, request, pk=None):
        encounter = self.get_object()
        if request.method == "POST":
            input_serializer = ClinicalEncounterAddendumInputSerializer(data=request.data)
            input_serializer.is_valid(raise_exception=True)
            try:
                addendum = create_encounter_addendum(
                    encounter=encounter,
                    reason=input_serializer.validated_data["reason"],
                    content=input_serializer.validated_data["content"],
                    actor=request.user,
                )
            except DjangoValidationError as exc:
                detail = getattr(exc, "message_dict", {"detail": exc.messages})
                raise ValidationError(detail) from exc
            return Response(
                ClinicalEncounterAddendumSerializer(addendum).data,
                status=201,
            )

        self._record_access("view", encounter)
        addenda = encounter.addenda.select_related("authored_by").order_by(
            "created_at", "pk"
        )
        return Response(ClinicalEncounterAddendumSerializer(addenda, many=True).data)