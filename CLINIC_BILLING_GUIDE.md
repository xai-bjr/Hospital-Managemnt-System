# Clinic billing workspace

## Purpose and boundary

This is a staff-operated clinic billing foundation for encounter-linked services. It is not a tax-certified accounting product, insurer claims platform or online payment gateway.

## Service catalogue

Administrators manage catalogue items in Django Admin. Each item has a unique code, name, category, default price, currency and active flag. A staff user can charge only active items. The charge stores a snapshot of description, unit price, quantity and currency; later catalogue edits do not rewrite existing charges.

## Encounter charges

The billing workspace is available at `/billing/encounters/`. It shows patient and encounter identifiers, doctor and charge totals, without exposing clinical note content. Open an encounter's billing page to add an active catalogue service.

Each charge stores the staff member who created it. An unbilled charge may be voided with an explanatory reason; voided charges are retained. Charges cannot be deleted through the model workflow. An invoice generation operation includes all posted charges and excludes voided charges.

## Invoice generation

An invoice is generated from a single encounter. Only one invoice can be linked to each encounter. Invoice lines are copied from charge snapshots into invoice items, and the source charges become Invoiced and immutable through the workflow. The invoice retains the charge currency and does not recalculate the catalogue prices later.

An invoice with charges in more than one currency is rejected. The default currency for new catalogue items and invoices is PKR; the currency code is stored explicitly.

## Payments and receipts

Authorised billing staff can record partial or full settlement using one of the supported methods: cash at counter, card at counter, cheque or insurer settlement. Each receipt stores its amount, method, optional reference, timestamp and receiving staff member. Partial receipts reduce the outstanding balance. The invoice is marked paid only when the full balance is settled. Overpayments, zero/negative amounts and unsupported methods are rejected.

Payment receipts are read-only and cannot be edited or deleted through the model/admin workflow. Never enter card numbers, CVV, PINs, online wallet credentials or bank login details.

Older invoices may already have been marked paid using the previous prototype flag without receipt records. Such legacy invoices are treated as settled; the new payment workflow will not collect further payments against them.

## Permissions

| Role | Billing access |
|---|---|
| HIMS Administrators | Catalogue management, charges, invoices and receipt viewing/recording |
| HIMS Billing | Catalogue view, encounter charge creation/voiding, invoice generation and payment receipts |
| HIMS Clinicians | No billing access by default |
| HIMS Front Desk | No billing access by default |

The HIMS Billing role is not granted clinical encounter view permission. The billing encounter list displays administrative identifiers only. The current system still lacks branch-, department- and patient-level row scoping.

## Currently not implemented

- Taxes, discounts, packages, tariff effective dates and multi-currency conversion.
- Refunds, credit notes, payment reversals, cash-drawer reconciliation and a general ledger.
- Insurance eligibility, pre-authorisation, claim submission, remittance and denial processing.
- Online payments, card-on-file, wallet processing or payment-gateway integration.
- Consolidation of inpatient, pharmacy, laboratory or radiology charges.

## Safety

Use synthetic records only. Do not deploy for real patient billing until privacy, financial-control, security and regulatory reviews are complete.