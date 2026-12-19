# Clinic front desk and OPD workflow

## Staff interface

- /clinic/queue/ displays the daily doctor-specific queue and status counters.
- /clinic/check-in/ registers a walk-in or checks in a same-day booked appointment.
- /patients/<id>/encounters/ displays the patient's encounter history for staff with encounter view permission.
- /encounters/<id>/ edits a draft note or displays a signed encounter read-only.

## Daily queue behavior

Each doctor receives a separate, sequential queue-number sequence for the local calendar date. The application locks the doctor row during allocation on databases that support row-level locks and enforces a unique database constraint over doctor, date and queue number. PostgreSQL is required for production concurrency; SQLite is for local testing.

Check-in rejects inactive patients and unavailable doctors. An optional appointment must belong to the selected patient and doctor, remain scheduled, be for the same local date, and not have a previous queue ticket.

Allowed state changes:

- Waiting → Called, Cancelled or No-show.
- Called → In consultation, Cancelled or No-show.
- In consultation → Completed only after a linked encounter is signed.

Every state transition is transactional and audited. A cancellation or no-show updates a linked still-scheduled appointment to its corresponding terminal state. Signing a linked encounter marks its appointment completed.

## Encounter documentation

The consultation start creates one draft encounter for the queue ticket. The clinician can record the chief complaint, history of present illness, medical history review, examination, assessment, plan and follow-up instructions/date. Assessment and plan are required to sign.

Signing records the user and timestamp, changes the encounter to Signed, and completes the queue ticket. The signed record is read-only through the staff UI and REST API; the model blocks ordinary saves after signature. An authorised clinician with patient and encounter view access plus the addendum permission can append a separate, reasoned, attributed addendum. The addendum does not overwrite the signed note and is immutable through the application.

## Permissions

| Role | Queue | Encounters |
|---|---|---|
| HIMS Administrators | View, check in and manage | View, create-by-workflow and edit drafts |
| HIMS Front Desk | View, check in and manage queue states | No clinical-note access by default |
| HIMS Clinicians | View and progress queue | View, edit drafts, sign and append separate addenda |

Roles are permission groups only. An administrator must deliberately assign each staff account to the appropriate group. The current system does not enforce branch-, department-, patient- or clinician-level row restrictions.

## REST API

See him-lan/patients/api_docs.md for the queue and encounter endpoints, permissions and request examples.

## Current boundaries

- No automatic triage or treatment recommendations.
- No prescription, pharmacy dispensing, medication administration, laboratory or radiology workflow is included in this OPD release.
- No live queue display board, specialty-specific templates, or multi-branch clinic scheduling. Addenda are separate application-level append-only records, not tamper-proof legal audit storage.
- Synthetic data only. Do not enter real patient information or use this software to deliver care.