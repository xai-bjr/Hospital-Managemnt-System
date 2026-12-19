# Laboratory order and results workflow

## Scope

This release provides a manual laboratory workflow: a clinician places an order, a sample is collected and accessioned, laboratory staff enter a result, and a different authorised user verifies it. It does not connect to analyzers or external laboratories and does not interpret results.

## Test catalogue

Administrators define test code, name, specimen type, result unit, informational reference-range text, optional instructions and active status in Django Admin. Inactive catalogue entries cannot be used for new orders.

## Ordering

Clinicians with the HIMS Clinicians role can create an order at `/laboratory/orders/add/`. Each order is linked to one patient and ordering doctor, and may be linked to a signed clinical encounter. One or more active tests may be added. Each requested test receives a unique accession number and copies the specimen type, unit and reference-range text from the catalogue so later catalogue edits do not rewrite existing order items.

## Sample and result lifecycle

Each test item moves through this lifecycle:

- Ordered → Collected: laboratory staff record sample collection, actor and time.
- Collected → In progress: staff record that processing has begun.
- In progress → Resulted: an authorised staff member enters the result value and optional laboratory notes. This records the result author and time.
- Resulted → Verified: a different authorised staff member verifies the recorded result. The author cannot verify their own entry.

An order becomes Completed when every item is Verified or Cancelled and at least one item is Verified. An order with all items cancelled becomes Cancelled. Cancellation requires a reason and is blocked once any result has been entered. Verified items are immutable in the ordinary workflow.

## Permissions

| Role | Laboratory permissions |
|---|---|
| HIMS Administrators | Catalogue administration, orders, sample/result workflow and verification |
| HIMS Clinicians | Create orders and view order/result records |
| HIMS Laboratory | View orders, collect/process samples, enter results and independently verify results |

The role setup command creates and updates groups but does not assign users. Assign each staff account deliberately. This release does not implement branch-, department- or patient-level row restrictions.

## Important boundaries

- No barcode printing/scanning, sample tube labels, disposal tracking or cold-chain monitoring.
- No analyzer integration, external lab connection, automatic result import or result amendment/addendum workflow.
- No critical-value alerting, delta checks, automated reference-range interpretation, diagnosis or treatment recommendations.
- No HL7/FHIR exchange in this release.
- The API does not yet expose laboratory orders or results; the staff web interface is the implemented workflow.

## Safety

Use synthetic data only. Do not use this software to issue or interpret real clinical laboratory reports or make care decisions. Clinical governance, laboratory quality controls, privacy/security validation and applicable regulatory approval are required before any real use.