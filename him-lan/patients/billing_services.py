from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import (
    AuditEvent, BillingCatalogItem, ClinicalEncounter, EncounterCharge,
    Invoice, InvoiceItem, InvoicePayment,
)


def _audit(actor, action, label, object_pk, metadata=None):
    AuditEvent.objects.create(
        actor=actor, action=action, model_label=label, object_pk=str(object_pk),
        metadata=metadata or {},
    )


@transaction.atomic
def add_encounter_charge(*, encounter, billing_item, quantity, actor):
    """Create a charge using a snapshot of the active catalogue price."""
    encounter = ClinicalEncounter.objects.select_for_update().get(pk=encounter.pk)
    billing_item = BillingCatalogItem.objects.select_for_update().get(pk=billing_item.pk)
    if not billing_item.is_active:
        raise ValidationError({'billing_item': 'Inactive catalogue items cannot be charged.'})
    if Invoice.objects.filter(encounter=encounter).exists():
        raise ValidationError('An invoice already exists for this encounter; add a reviewed adjustment instead.')
    try:
        quantity = int(quantity)
    except (TypeError, ValueError) as exc:
        raise ValidationError({'quantity': 'Enter a whole-number quantity.'}) from exc
    if quantity < 1:
        raise ValidationError({'quantity': 'Quantity must be at least one.'})
    charge = EncounterCharge(
        encounter=encounter, billing_item=billing_item,
        description=billing_item.name[:200], quantity=quantity,
        unit_price=billing_item.default_price,
        currency_code=billing_item.currency_code, created_by=actor,
    )
    charge.full_clean()
    charge.save()
    _audit(actor, 'create', 'patients.encountercharge', charge.pk, {
        'encounter_id': encounter.pk, 'quantity': quantity,
        'line_total': str(charge.line_total), 'currency': charge.currency_code,
    })
    return charge


@transaction.atomic
def void_encounter_charge(*, charge, reason, actor):
    """Void an unbilled charge with an explanatory, attributed reason."""
    charge = EncounterCharge.objects.select_for_update().get(pk=charge.pk)
    reason = (reason or '').strip()
    if not reason:
        raise ValidationError({'reason': 'A reason is required to void a charge.'})
    if charge.status != EncounterCharge.Status.POSTED or charge.invoice_id:
        raise ValidationError('Only posted, unbilled charges can be voided.')
    charge.status = EncounterCharge.Status.VOIDED
    charge.void_reason = reason[:500]
    charge.voided_at = timezone.now()
    charge.voided_by = actor
    charge.full_clean()
    charge.save(update_fields=('status', 'void_reason', 'voided_at', 'voided_by'))
    _audit(actor, 'update', 'patients.encountercharge', charge.pk, {
        'status': charge.status, 'reason': charge.void_reason,
    })
    return charge


@transaction.atomic
def create_invoice_from_encounter(*, encounter, actor):
    """Generate a single invoice snapshot from posted encounter charges."""
    encounter = ClinicalEncounter.objects.select_for_update().get(pk=encounter.pk)
    if Invoice.objects.filter(encounter=encounter).exists():
        raise ValidationError('An invoice has already been generated for this encounter.')
    charges = list(
        EncounterCharge.objects.select_for_update().filter(
            encounter=encounter, status=EncounterCharge.Status.POSTED,
        ).order_by('created_at', 'pk')
    )
    if not charges:
        raise ValidationError('There are no posted charges to invoice.')
    currencies = {charge.currency_code for charge in charges}
    if len(currencies) != 1:
        raise ValidationError('An invoice cannot combine charges in different currencies.')
    currency_code = currencies.pop()
    invoice = Invoice(
        patient=encounter.patient, encounter=encounter,
        currency_code=currency_code,
    )
    invoice.full_clean()
    invoice.save()
    for charge in charges:
        item = InvoiceItem(
            invoice=invoice, description=charge.description, cost=charge.line_total,
        )
        item.full_clean()
        item.save()
        charge.status = EncounterCharge.Status.INVOICED
        charge.invoice = invoice
        charge.full_clean()
        charge.save(update_fields=('status', 'invoice'))
    _audit(actor, 'create', 'patients.invoice', invoice.pk, {
        'encounter_id': encounter.pk, 'total': str(invoice.total_amount()),
        'currency': currency_code,
    })
    return invoice


@transaction.atomic
def record_invoice_payment(*, invoice, amount, payment_method, reference='', actor):
    """Record a partial or full in-person/insurer payment without overpayment."""
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    try:
        amount = Decimal(str(amount))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError({'amount': 'Enter a valid payment amount.'}) from exc
    if not amount.is_finite() or amount <= Decimal('0.00'):
        raise ValidationError({'amount': 'Payment amount must be greater than zero.'})
    if amount != amount.quantize(Decimal('0.01')):
        raise ValidationError({'amount': 'Payment amount cannot have more than two decimal places.'})
    allowed_methods = {value for value, _label in Invoice.PAYMENT_METHOD_CHOICES}
    if payment_method not in allowed_methods:
        raise ValidationError({'payment_method': 'Select a supported staff-recorded settlement method.'})
    if invoice.is_paid and not invoice.payments.exists():
        raise ValidationError('This legacy invoice has already been marked as paid.')
    total = invoice.total_amount().quantize(Decimal('0.01'))
    paid = invoice.payments.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    balance = (total - paid).quantize(Decimal('0.01'))
    if balance <= Decimal('0.00'):
        raise ValidationError('This invoice has no outstanding balance.')
    if amount > balance:
        raise ValidationError({'amount': f'Payment exceeds the outstanding balance of {balance} {invoice.currency_code}.'})
    payment = InvoicePayment(
        invoice=invoice, amount=amount, payment_method=payment_method,
        reference=(reference or '').strip()[:100], received_by=actor,
    )
    payment.full_clean()
    payment.save()
    is_paid = (paid + amount).quantize(Decimal('0.01')) == total
    invoice.is_paid = is_paid
    invoice.payment_method = payment_method if is_paid else ''
    invoice.save(update_fields=('is_paid', 'payment_method'))
    _audit(actor, 'create', 'patients.invoicepayment', payment.pk, {
        'invoice_id': invoice.pk, 'amount': str(amount),
        'currency': invoice.currency_code, 'payment_method': payment_method,
    })
    return payment