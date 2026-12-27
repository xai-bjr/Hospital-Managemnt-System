# Pharmacy, prescribing and medication administration workflow

## Implemented in this prototype

- A separate medication catalogue and expiry-dated pharmacy batches, distinct from general supplies.
- Stock receipts and reasoned in/out adjustments create attributed stock-ledger entries. Batch balances and transaction history are read-only in Django Admin.
- Prescription drafts are authored against an active patient by a named doctor. Optional encounter links must belong to that patient.
- Draft items capture prescriber-entered medication, dose text, route, frequency, duration, quantity and instructions. The application does not calculate a dose.
- A prescription cannot be signed until it contains at least one item and a clinician records an allergy/history review note. Signature and review are attributed to a staff account.
- Only signed prescriptions can be dispensed. Dispensing selects unexpired, dated batches in first-expiry-first-out order, locks batches in a transaction, checks available quantity and creates stock ledger records.
- Medication administration entries record given, refused, withheld or omitted events. Non-given events require a reason. Given events record dose, route, time, staff member and stock units consumed.
- Stock movements and administration records are append-only in the application.

## Deliberate safety boundaries and gaps

This is not a validated e-prescribing or eMAR product. It has no drug knowledge base and does not check allergies, interactions, duplicate therapy, contraindications, pregnancy, renal/hepatic adjustment, dose ranges, infusion rates, pediatric calculations, controlled-drug rules or antimicrobial stewardship. The allergy note is a human attestation, not an automated check. Do not rely on this prototype to choose a medicine or dose.

Medication administration currently records a staff-entered event against an already-signed prescription. It does not schedule doses, calculate due times, connect barcode scanners, verify patient wristbands, or integrate with smart pumps or dispensing cabinets.

FEFO only considers batches with an explicit expiry date that is today or later. Undated stock is not auto-selected. Returns, recalls, quarantine, cold-chain monitoring, controlled substances, ward sub-stores, purchase orders, supplier reconciliation and multi-branch pharmacy separation remain outstanding.

## Verification before any real use

Use synthetic data only. Before any clinical pilot, require independent pharmacist and clinical-informatics review, medication-safety hazard analysis, workflow simulation, security/privacy review, legal and regulatory review, and an approved drug terminology/interaction data source. Reconcile stock behavior with real pharmacy operating procedures. Production deployment also requires branch/department authorization, MFA, protected backup and recovery, monitoring and independent penetration testing.
