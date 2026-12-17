# Version 1 REST API

Base path: `/api/v1/`. Authentication uses Django session cookies. Requests made by a browser session must include a valid CSRF token for unsafe methods. Anonymous access is denied. Every action requires the corresponding Django model permission; a staff flag alone is insufficient.

| Endpoint | Methods | Required permission |
|---|---|---|
| `/api/v1/patients/` | GET, POST | `patients.view_patient`, `patients.add_patient` |
| `/api/v1/patients/{id}/` | GET, PUT, PATCH | `patients.view_patient`, `patients.change_patient` |
| `/api/v1/appointments/` | GET, POST | `patients.view_appointment`, `patients.add_appointment` |
| `/api/v1/appointments/{id}/` | GET, PUT, PATCH | `patients.view_appointment`, `patients.change_appointment` |

DELETE is intentionally disabled. Patient deactivation is an authorized workflow, not destructive deletion.

## Query parameters

List endpoints support `page`, `search`, and `ordering`. Pages contain 25 records. Patient search fields include health ID, first name, last name and contact number. Appointment search includes patient and doctor names/health ID.

## Examples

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
  "status": "Scheduled",
  "reason": "Administrative scheduling note"
}
```

The examples use illustrative identifiers only and do not represent real patient data.

## Security and limitations

- These API resources expose sensitive prototype records and are restricted by Django model permissions.
- There is no OAuth, API-key issuance, mobile patient API, tenant isolation, fine-grained object policy, or external identity provider.
- Session authentication requires CSRF protection for writes. Do not disable CSRF.
- No online payment resources or card data fields exist.
- The API has no OpenAPI schema endpoint yet. This Markdown contract must be updated with code changes.
- Do not connect production patient systems until security, privacy, interoperability and clinical reviews are complete.
