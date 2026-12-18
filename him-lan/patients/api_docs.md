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
