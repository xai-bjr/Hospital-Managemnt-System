# Inpatient nursing station and observations

## Staff screens

- `/nursing/` lists currently active inpatient admissions.
- The admission detail page shows its chronological nursing observation history.
- `/admissions/<id>/observations/add/` records a new observation for an active admission.

The nursing station and admission detail are staff-only. Access requires patient-record permission and the appropriate admission/nursing observation permissions.

## Recording an observation

An authorised staff member may enter the measured temperature (°C), heart rate (beats/minute), respiratory rate (breaths/minute), systolic and diastolic blood pressure (mmHg), oxygen saturation (%), patient-reported pain score (0–10), and a free-text note.

The authenticated staff account is stored as the recorder. The server stores the timestamp. Observations must belong to an active admission. Basic data-entry bounds and paired blood-pressure values are validated; these are not clinical reference ranges and do not determine whether a reading is safe, normal or abnormal.

## Corrections and record history

Observations are immutable through the application. Staff cannot edit or delete an observation through the interface, REST API or Django Admin. A correction must be entered as a new observation and explained in its note. Create events are written to the application's audit-event table.

This is application-level immutability and auditing, not cryptographic or tamper-proof legal record storage. Direct database administrators can still alter underlying data; production systems require independent controls and formal governance.

## Roles

The provisioned `HIMS Nursing` group includes:
- Patient view permission.
- Admission view permission.
- Nursing observation view and add permissions.

The administrator must assign the group to an active staff account. The application does not automatically create nurse accounts. Department-, ward-, branch- and patient-level row restrictions are not implemented yet.

## REST API

`GET /api/v1/nursing-observations/?admission=<id>` lists entries for an admission.

`GET /api/v1/nursing-observations/<id>/` retrieves one entry.

`POST /api/v1/nursing-observations/` creates an entry. Use the same field names as the web form. The API does not expose update or delete actions.

API access requires patient view, admission view, and the model permission for the operation. Creation also requires `add_nursingobservation`.

## Explicit boundaries

This module does not include nursing task assignment, medication administration (eMAR), medication prescribing, fluid-balance charts, ICU flowsheets, clinical reference-range interpretation, risk scores, automated alerts, device integrations or treatment recommendations. It must not be used as a clinical care workflow until qualified nursing/clinical, security, privacy and regulatory validation is complete.

Use synthetic data only. Do not enter real patient information.
