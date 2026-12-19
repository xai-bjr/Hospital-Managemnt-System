# Emergency department workflow

## Included in the development prototype

- Staff register an emergency arrival against an active patient record, with arrival mode and presenting complaint.
- Each visit has a generated local emergency visit number and an attributed creator.
- A trained staff member manually selects an acuity category and records a triage narrative and optional observations. The system does not calculate a triage score or suggest an acuity level.
- Re-triage creates a new append-only assessment; the earlier assessment remains retained.
- Queue states support arrival, triaged, waiting, in-treatment, admitted, discharged, transferred and left-without-being-seen workflows.
- Starting treatment requires an assigned available doctor. Admission requires an inpatient admission linked to the same patient. Closing a visit requires an attributed staff member, timestamp and disposition note.
- Emergency visit and triage histories are audited and read-only in Django Admin.

## Explicit exclusions

This is not an emergency medical decision-support system. It does not determine urgency, calculate ESI/Manchester or other triage scores, provide resuscitation guidance, issue medication orders, generate clinical alerts, activate ambulance or trauma teams, or link to monitors. Emergency and trauma care remains governed by trained clinicians and the hospital's approved protocols.

The prototype has no separate emergency observation bay bed board, resuscitation room management, stroke/trauma/cardiac pathways, ED medication and procedure administration, ambulance dispatch, or live emergency service integration.

Use synthetic data only. Before any clinical pilot, require emergency physician and nursing leadership review, clinical simulation, staffing and escalation policy approval, privacy/security review and applicable legal/regulatory approval.
