# Patient portal prototype

## Current behavior

- Staff create a patient portal account by linking a pre-existing, active, non-staff Django login to one active patient record.
- The linking form requires a staff identity-verification method, a written staff attestation, and an explicit consent confirmation. The prototype stores no identity-document number or image.
- A portal login is separate from the staff login route. Public self-registration is disabled.
- A patient login maps to exactly one patient. The dashboard queries that patient only; portal URLs do not accept a patient ID.
- Patients can see a limited list of their appointments and their own appointment requests. They can submit a future appointment request and cancel a request while it is still awaiting staff review.
- A request is not an appointment. Staff accept or decline the request. Acceptance creates a normal appointment using existing doctor availability and overlap checks. If scheduling fails, no accepted appointment is recorded.
- Staff review actions and portal reads are audited.

## Important boundaries

The portal does not expose the clinical patient chart, diagnoses, medication, laboratory or radiology results, invoices, insurance documents, referrals, nursing notes, or file attachments. It does not provide family/proxy access, online payments, secure messaging, mobile application APIs, MFA, identity-provider integration, automated password delivery or password reset workflows.

A staff attestation in this prototype is not a validated identity-proofing process. A real deployment must define and approve identity checks, guardian/proxy authority, consent and revocation, account recovery, MFA, privacy notices, retention, breach response and local legal/regulatory requirements. Use only synthetic data in this prototype.
