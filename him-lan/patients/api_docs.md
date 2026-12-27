# Version 1 REST API

Base path: `/api/v1/`. Authentication uses Django staff sessions. Browser requests that modify data must include a valid CSRF token. Anonymous users and non-staff users are denied. Each resource requires the corresponding Django model permission; `is_staff` alone is not sufficient.

## Resources

| Resource | Methods | Permission |
|---|---|---|
| `patients/` | GET, POST | `view_patient`, `add_patient` |
| `patients/{id}/` | GET, PUT, PATCH | `view_patient`, `change_patient` |
| `appointments/` | GET, POST | `view_appointment`, `add_appointment` |
| `appointments/{id}/` | GET, PUT, PATCH | `view_appointment`, `change_appointment` |
| `admissions/` | GET, POST | `view_admission`, `add_admission` |
| `admissions/{id}/` | GET | `view_admission` |
| `admissions/{id}/transfer/` | POST | `change_admission` |
| `admissions/{id}/discharge/` | POST | `change_admission` |
| `vital-signs/` | GET, POST, PUT, PATCH | `view_vitalsign`, `add_vitalsign`, `change_vitalsign` |
| `departments/`, `doctors/`, `wards/`, `beds/` | GET | corresponding `view_...` permission |
| `invoices/` | GET | `view_invoice` |
| `clinic-queue/` | GET, POST | `view_clinicqueueentry`, `add_clinicqueueentry` |
| `clinic-queue/{id}/call/`, `start/`, `cancel/`, `no-show/` | POST | `change_clinicqueueentry` |
| `clinical-encounters/` | GET | `view_clinicalencounter` |
| `clinical-encounters/{id}/` | GET, PATCH | `view_clinicalencounter` / `change_clinicalencounter`, plus `view_patient` |
| `clinical-encounters/{id}/sign/` | POST | `change_clinicalencounter` plus `view_patient` |

DELETE is disabled for every resource. Admission records are changed only through transfer and discharge actions; clients cannot directly change admission status, ward or bed. Invoices and facility reference resources are read-only through this API.

## List behavior

List endpoints support:
- `page`: page number; default page size is 25.
- `search`: resource-specific search fields.
- `ordering`: resource-specific ordering fields.

The API returns standard Django REST Framework paginated responses. Ordering fields are explicitly allow-listed per viewset. No arbitrary field lookup is exposed.

## Admission lifecycle

Create an admission:

```http
POST /api/v1/admissions/
Content-Type: application/json
X-CSRFToken: <csrf-token>
Cookie: sessionid=<staff-session>; csrftoken=<csrf-token>

{
  "patient": 12,
  "bed": 4,
  "attending_doctor": 3,
  "reason": "Synthetic administrative test record"
}
```

Transfer an active admission to another available bed:

```http
POST /api/v1/admissions/25/transfer/
Content-Type: application/json

{
  "bed": 7,
  "reason": "Synthetic transfer record"
}
```

Discharge an active admission:

```http
POST /api/v1/admissions/25/discharge/
Content-Type: application/json

{
  "discharge_summary": "Synthetic administrative closure"
}
```

The admission service locks the patient/admission/bed rows inside database transactions, prevents an active patient from having two admissions, prevents an active bed from being assigned twice, updates the legacy patient bed pointer, and retains transfer/discharge history. Database constraints provide an additional consistency boundary. On SQLite, row-level locking is not available; production configuration therefore requires PostgreSQL.

## Existing endpoints example

```http
GET /api/v1/patients/?search=HIM-ABCD1234&page=1
Accept: application/json
Cookie: sessionid=<staff-session>
```

```http
POST /api/v1/appointments/
Content-Type: application/json
X-CSRFToken: <csrf-token>
Cookie: sessionid=<staff-session>; csrftoken=<csrf-token>

{
  "patient": 12,
  "doctor": 4,
  "appointment_date": "2027-02-01T10:30:00+05:00",
  "duration_minutes": 30,
  "status": "Scheduled",
  "reason": "Administrative scheduling note"
}
```

All identifiers above are fictional examples. Do not use real patient information in this prototype.

## Security and limitations

- The API is session-authenticated. OAuth2, service-account credentials, token lifecycle, API gateway integration and patient-facing access are not implemented.
- Model permissions are not row-, department-, facility-, branch-, tenant- or patient-level policies. A permitted user may see all records in that model's queryset.
- There is no OpenAPI schema endpoint or formal external API conformance test suite yet.
- Audit events cover selected request/model operations but are not cryptographically immutable or complete.
- External hospital systems, laboratories, imaging systems, pharmacies, insurers and messaging providers are not connected.
- Payment endpoints and online/card data do not exist. The project records only staff-entered counter/insurer settlement in the existing billing prototype.

This API is for synthetic development data only. It is not approved for clinical or production use.

## Outpatient clinic queue and encounters

The daily queue is grouped by doctor and the local HIMS timezone (Asia/Karachi by default). The clinic queue and encounter APIs also require `view_patient` so users cannot access queue or encounter records without patient-record access. The list endpoint defaults to the current local date; pass date=YYYY-MM-DD to query another day and optionally doctor=<id> to filter one doctor.

Check in a walk-in patient or a same-day scheduled appointment:

```http
POST /api/v1/clinic-queue/
Content-Type: application/json
X-CSRFToken: <csrf-token>
Cookie: sessionid=<staff-session>; csrftoken=<csrf-token>

{
  "patient": 12,
  "doctor": 3,
  "reason": "Synthetic walk-in visit"
}
```

For scheduled appointments, also include an appointment ID. The service verifies that the appointment belongs to the selected patient and doctor, is still scheduled, is booked for the local queue date, and has not already been checked in. Queue numbers are assigned sequentially per doctor per local date. A unique database constraint protects token uniqueness.

Queue actions:

- POST /api/v1/clinic-queue/{id}/call/
- POST /api/v1/clinic-queue/{id}/start/
- POST /api/v1/clinic-queue/{id}/cancel/
- POST /api/v1/clinic-queue/{id}/no-show/

The queue list defaults to the current Asia/Karachi local date; pass date=YYYY-MM-DD to select another day and optionally doctor=<id> to filter one doctor. A consultation start creates a draft encounter. Update its clinician-entered sections with PATCH /api/v1/clinical-encounters/{id}/. Sign with POST /api/v1/clinical-encounters/{id}/sign/. Signing requires non-empty assessment and plan fields, marks the linked scheduled appointment completed, and completes the linked queue ticket. A signed encounter cannot be edited through the service, UI or API.

A signed note is never edited in place. To append a separately attributed addendum, POST /api/v1/clinical-encounters/{id}/addenda/ with a required reason and content. GET on the same endpoint lists previously appended addenda. The POST requires `view_clinicalencounter`, `add_clinicalencounteraddendum` and patient-record access (`view_patient`); the encounter must already be signed. Addenda are immutable through the application and are recorded as separate audit events.

The queue lifecycle is deliberately constrained: Waiting → Called → In consultation → Completed. Waiting or Called tickets may instead become Cancelled or No-show. A queue ticket cannot be completed until its encounter is signed. Cancelling or marking a no-show updates a still-scheduled linked appointment so its doctor time slot is released.

This is a staff-operated administrative workflow, not a triage algorithm, clinical recommendation engine or real-time electronic health record. Row-level access restrictions, tamper-proof audit storage, and production clinical validation are not implemented. Addenda are append-only through the application, but this alone is not a tamper-proof legal record system.

## Inpatient nursing observations

The nursing station is available at `/nursing/` to staff with `view_patient`, `view_admission` and `view_nursingobservation`. Recording an observation requires `add_nursingobservation` as well. The HIMS Nursing role is provisioned for these permissions; administrators must assign the group deliberately.

- GET `/api/v1/nursing-observations/?admission=<id>` lists observations for an admission.
- GET `/api/v1/nursing-observations/<id>/` retrieves one observation.
- POST `/api/v1/nursing-observations/` creates an observation.

Example request:

```http
POST /api/v1/nursing-observations/
Content-Type: application/json
X-CSRFToken: <csrf-token>
Cookie: sessionid=<staff-session>; csrftoken=<csrf-token>

{
  "admission": 24,
  "temperature_c": "36.8",
  "heart_rate_bpm": 72,
  "respiratory_rate_bpm": 16,
  "systolic_bp_mmhg": 118,
  "diastolic_bp_mmhg": 76,
  "oxygen_saturation_percent": "98.00",
  "pain_score": 2,
  "notes": "Synthetic observation note"
}
```

The observation is attributed to the authenticated user and timestamped by the server. It must be linked to an active admission. Values are checked for basic input ranges and paired blood-pressure entries; these checks do not define clinical normal ranges or provide interpretation. Observations cannot be updated or deleted through the application or API. A correction is another attributed observation with an explanatory note. The endpoints require patient and admission view access; creation additionally requires `add_nursingobservation`. The API does not expose PATCH, PUT or DELETE.

This is a manual documentation workflow, not an electronic bedside device integration, nursing task manager, medication administration record, ICU flowsheet, clinical alert system or validated care process.


## Referral coordination

Referrals are clinician-authored coordination records. The application does not decide whether a referral is necessary, select a specialty or facility, assign clinical urgency, or transmit the referral to an external provider.

- GET `/api/v1/referrals/` lists referrals. Optional filters: `patient=<id>` and `status=Draft|Sent|Accepted|Completed|Cancelled`.
- GET `/api/v1/referrals/<id>/` retrieves a referral and its event history.
- POST `/api/v1/referrals/` creates a draft referral.
- POST `/api/v1/referrals/<id>/transition/` performs one allowed hand-off transition.

Example creation:

```http
POST /api/v1/referrals/
Content-Type: application/json
X-CSRFToken: <csrf-token>
Cookie: sessionid=<staff-session>; csrftoken=<csrf-token>

{
  "patient": 24,
  "encounter": 91,
  "referring_doctor": 7,
  "referred_to_doctor": 12,
  "destination_specialty": "Cardiology",
  "destination_facility": "Synthetic Specialist Centre",
  "referral_reason": "Clinician-entered reason",
  "clinical_summary": "Clinician-entered summary",
  "external_reference": "LOCAL-REF-001"
}
```

Example transition:

```http
POST /api/v1/referrals/15/transition/
Content-Type: application/json

{
  "status": "Sent",
  "notes": "Synthetic hand-off note"
}
```

Allowed transitions are Draft → Sent → Accepted → Completed. Draft, Sent and Accepted referrals may be cancelled; a reason is required. Completed and Cancelled are final states. Each transition records an event, actor and timestamp. The referral event history is application-immutable. The web interface at `/referrals/` provides the same workflow.

Access requires `view_patient` plus `view_referral` for reads, `add_referral` for creation, and `change_referral` for hand-off transitions. HIMS Clinicians can create and progress referrals; HIMS Front Desk can view them. Administrators must assign groups deliberately. No external provider connection, row/branch-level filtering, or production referral governance is implemented.


## Pharmacy workflow

Pharmacy is currently exposed through staff web screens only; no public or external pharmacy API is enabled. The stock ledger and staff workflow must not be interpreted as a connected pharmacy vendor integration or a validated clinical prescribing system. See the pharmacy workflow guide for limitations.
