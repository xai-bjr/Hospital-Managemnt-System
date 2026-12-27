# Referral coordination workflow

## Purpose

This module records referrals authored by a clinician and tracks the administrative hand-off. It is not a referral decision-support tool. It does not decide whether a patient should be referred, select a destination, determine clinical urgency or transmit a referral to an external provider.

## Staff workflow

- Open **Referrals** from the staff navigation at `/referrals/`.
- Create a referral draft for an active patient.
- Select an optional signed outpatient encounter, the referring clinician, and optionally a known receiving clinician.
- Enter the destination specialty/service, facility (if known), the clinician's reason, supporting summary and any external reference.
- Open the referral to review its history.
- Use the hand-off action appropriate to the current status.

## Status transitions

| Current status | Allowed next status |
|---|---|
| Draft | Sent or Cancelled |
| Sent | Accepted or Cancelled |
| Accepted | Completed or Cancelled |
| Completed | Final; no further transition |
| Cancelled | Final; no further transition |

A cancellation requires a reason. The service locks the referral row during a transition, validates the requested state, writes timestamps and creates a separate event with the acting user and notes. Invalid or repeated transitions are rejected.

## Referral fields

- **Patient:** active patient record to which the referral belongs.
- **Source encounter:** optional signed encounter for the same patient.
- **Referring clinician:** staff-selected clinician recorded as the source.
- **Receiving clinician:** optional known internal clinician.
- **Destination specialty / facility:** destination information entered by staff.
- **Reason and clinical summary:** clinician-entered text; the system does not generate advice.
- **External reference:** optional reference entered by staff; no external system is contacted.

## Event history and auditing

Every referral creation and status transition creates an attributed event. Event records are immutable through the application and displayed chronologically. Referral creation and transitions also create application-level audit events.

This is not cryptographic or tamper-proof legal record storage. Database administrators can alter the underlying database. Production healthcare records require independent controls, formal retention policy and external review.

## Permissions and roles

Referral reads require both `view_patient` and `view_referral`. Creation additionally requires `add_referral`. Status transitions additionally require `change_referral`.

The provisioned roles include:
- **HIMS Clinicians:** read, create and progress referral records.
- **HIMS Front Desk:** view referral records for coordination.
- **HIMS Administrators:** administrative access.

The administrator must assign groups deliberately. This module does not implement branch, department or row-level patient restrictions.

## REST API

- `GET /api/v1/referrals/` — list; supports optional `patient=<id>` and `status=<status>` filters.
- `GET /api/v1/referrals/<id>/` — retrieve referral and event history.
- `POST /api/v1/referrals/` — create a draft.
- `POST /api/v1/referrals/<id>/transition/` — move to an allowed status.

A referral creation payload accepts `patient`, optional `encounter`, `referring_doctor`, optional `referred_to_doctor`, `destination_specialty`, optional `destination_facility`, `referral_reason`, optional `clinical_summary` and optional `external_reference`.

A transition payload accepts `status` and optional `notes`. The `notes` field is mandatory for cancellation.

## Explicit boundaries

No external referral transmission, provider directory synchronization, appointment booking at the receiving facility, referral authorization, payer eligibility, clinical urgency scoring, destination recommendations or automatic clinical summary generation is implemented.

Use synthetic data only. Do not enter real patient information or rely on this prototype for clinical referral decisions.
