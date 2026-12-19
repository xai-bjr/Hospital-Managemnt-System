# HIMS capability catalogue

Every numbered item below has an explicit status. “Partially implemented” describes only the narrow prototype capability stated; it does not mean the complete workflow is finished. “Planned” means not implemented. “Intentionally excluded” means the project will not build it. Naming a technology or regulation does not imply a live integration, certification or compliance.

## Status summary

**Partially implemented:** 1, 4 (interface only), 7, 8, 11, 17, 23, 35 (resource interface only), 41 (dispatch interface only), 43 (manual order/result workflow; no live analyzer interface), 44 (manual specimen accession and collection), 47 (interface only), 53 (general supplies batches/expiry only; no pharmacy FEFO), 55 (low-stock indicator only), 63, 66 (interface only), 75 (roster interface only), 84 (interface only), 91, 93, 98 and 100 (local SQLite backup tooling only). **Intentionally excluded:** 90. All remaining items are **planned and not implemented**. The README explains each prototype boundary.

## A. Patient registration and front desk (1–10)

1. **Unique Health ID (UHID) generation:** **Status: Partially implemented — local unique IDs and a basic duplicate check using name, date of birth and contact number when supplied; not a national or cross-hospital identity service.** Permanent, duplicate-checked patient identifiers across visits.
2. **Digital kiosk check-in:** **Status: Planned — not implemented.** QR or biometric self-check-in to reduce front-desk queues.
3. **Biometric and facial recognition:** **Status: Planned — not implemented.** Patient verification with consent, privacy safeguards, and appropriate controls.
4. **ABDM / National Health ID integration:** **Status: Partially implemented — a provider Protocol exists as an integration boundary; no national registry provider is configured or connected.** Connect to national health registries and digital health lockers where supported.
5. **Emergency / MLC fast-track:** **Status: Planned — not implemented.** Rapid registration for trauma and medico-legal cases.
6. **Dynamic token and queue management:** **Status: Planned — not implemented.** Real-time OPD queue displays and announcements.
7. **Appointment scheduling engine:** **Status: Partially implemented — staff scheduling with configurable 5–240 minute slot durations, per-doctor overlap prevention and transactional scheduling on the doctor record; recurring availability calendars, buffer rules, branch capacity and external booking are not implemented.** Multi-doctor, multi-location slot booking with buffer times.
8. **Walk-in versus scheduled balancing:** **Status: Partially implemented — a staff check-in form accepts walk-ins and same-day scheduled appointments, allocates per-doctor daily queue numbers, and provides call/start/cancel/no-show states. Automated slot balancing, queue display boards, branch rules and multi-location capacity planning are not implemented. Queue actions are also available through the versioned REST API; cancellation/no-show releases a still-scheduled appointment slot.** Fit walk-ins into schedules while protecting booked appointments.
9. **Visitor pass and gate management:** **Status: Planned — not implemented.** Visitor badges linked to inpatient rooms with visiting-hour controls.
10. **Patient feedback and NPS kiosks:** **Status: Planned — not implemented.** Post-visit surveys routed to quality management.

## B. Outpatient department and clinical care (11–22)

11. **Specialty-specific EMR templates:** **Status: Partially implemented — the outpatient workflow provides a general clinician-authored encounter note with draft/sign lifecycle, review fields, assessment, plan and follow-up. Specialty-specific templates, terminology catalogues, amendments/addenda and clinical validation are not implemented.** Configurable charting for cardiology, pediatrics, oncology, orthopedics, and other specialties.
12. **Voice-to-text clinical dictation:** **Status: Planned — not implemented.** Convert clinician dictation into structured SOAP notes with review before saving.
13. **ICD-10 / SNOMED CT coding:** **Status: Planned — not implemented.** Diagnosis terminology search and coding support.
14. **Clinical decision support:** **Status: Planned — not implemented.** Reviewed alerts for interactions, allergies, and abnormal vital signs.
15. **E-prescribing:** **Status: Partially implemented — local clinician-entered prescription drafts, human-attested allergy/history review, staff signature, FEFO pharmacy dispensing and attributed administration records exist. No drug knowledge base, interaction/allergy/dose checking, validated eMAR, controlled-drug compliance or external pharmacy connection is included.** Send prescriptions to pharmacy systems through approved integrations.
16. **Growth charts and immunization trackers:** **Status: Planned — not implemented.** Pediatric percentile charts and vaccine reminders.
17. **Vital-sign auto-capture:** **Status: Partially implemented — staff can manually enter vital-sign records in Django Admin; no device capture or clinical interpretation is provided.** Import measurements from supported medical devices.
18. **Referral management:** **Status: Partially implemented — clinician-authored referral records linked to patients and optionally to signed encounters; destination specialty/facility, referring and referred clinicians, reason and summary; transactional Draft → Sent → Accepted → Completed hand-off with cancellation from Draft/Sent/Accepted, required cancellation explanation, immutable attributed event history, staff interface, REST API and patient-chart section. Does not determine clinical need, urgency or destination, transmit referrals externally, reconcile external acknowledgements or enforce branch-level access.** Track internal referrals and external specialists.
19. **Telemedicine and video consultations:** **Status: Planned — not implemented.** Secure remote consultations with appropriate clinical workflows.
20. **Chronic disease management plans:** **Status: Planned — not implemented.** Longitudinal care pathways for chronic conditions.
21. **Medical certificate and fitness generator:** **Status: Planned — not implemented.** Standardized, authorized certificate templates.
22. **Clinical photography and wound tracking:** **Status: Planned — not implemented.** Store consented images in the patient's clinical timeline.

## C. Inpatient department and ward management (23–34)

23. **Interactive bed and ward map:** **Status: Partially implemented — dashboard occupancy counters and bed assignment tracking are present; the ADT workflow now reserves/releases beds and records transfers, but there is no interactive ward map or cleaning/reservation state model.** View occupied, vacant, reserved, and cleaning-pending beds.
24. **Admission, discharge, and transfer (ADT):** **Status: Partially implemented — staff UI and REST API support admission to an available bed, transfer with history, and discharge with bed release; database constraints prevent duplicate active admissions and the migration converts legacy active bed assignments. This is an administrative prototype, not a clinically validated ADT system.** Coordinate admissions and patient transfers.
25. **Nursing station dashboard:** **Status: Partially implemented — active-admission nursing station and staff-entered immutable observation records for temperature, pulse, respiratory rate, blood pressure, oxygen saturation, pain score and notes; entries are timestamped, attributed, audited, displayed on admission detail and exposed through create/list API endpoints. Medication tasks, eMAR, fluid balance, ICU flowsheets, alerts and clinical interpretation are not implemented.** Organize medication, observations, and fluid-balance tasks.
26. **Electronic medication administration record (eMAR):** **Status: Planned — not implemented.** Support medication checks, including the five rights.
27. **ICU and critical-care flowsheets:** **Status: Planned — not implemented.** Record high-frequency observations and device data.
28. **Dietary and kitchen management:** **Status: Planned — not implemented.** Coordinate meal orders with prescribed diets.
29. **Housekeeping and bed-turnaround alerts:** **Status: Planned — not implemented.** Notify cleaning teams when beds need attention.
30. **Inpatient progress notes and rounds:** **Status: Planned — not implemented.** Support bedside access to clinician notes.
31. **Consent form signing:** **Status: Planned — not implemented.** Capture and retain procedure consent using approved workflows.
32. **Automated discharge summary:** **Status: Planned — not implemented.** Compile reviewed admission, procedure, result, and medication details.
33. **Mortuary management:** **Status: Planned — not implemented.** Track deceased-patient records and legal release documentation.
34. **Attendant and caregiver tracking:** **Status: Planned — not implemented.** Maintain emergency contacts and authorized decision-makers.

## D. Operating theater and emergency (35–42)

35. **Operating theater scheduling:** **Status: Partially implemented — Operating-room resource provider contract only; no scheduling or procedure workflow.** Coordinate rooms, teams, equipment, and procedure times.
36. **WHO surgical safety checklist:** **Status: Planned — not implemented.** Record Sign-In, Time-Out, and Sign-Out confirmations.
37. **Anesthesia information management:** **Status: Planned — not implemented.** Document intraoperative observations, medications, and airway management.
38. **Surgical implant and consumable tracking:** **Status: Planned — not implemented.** Link traceable items to procedures and patient records.
39. **Central sterile supply department (CSSD):** **Status: Planned — not implemented.** Track sterilization cycles, loads, and instrument expiry.
40. **Emergency triage:** **Status: Planned — not implemented.** Record color-coded urgency using a clinically approved triage workflow.
41. **Ambulance dispatch:** **Status: Partially implemented — Ambulance dispatch provider contract only; no dispatcher or live emergency service is connected.** Coordinate ambulances and pre-hospital handover information.
42. **Code Blue and rapid-response alerts:** **Status: Planned — not implemented.** Notify designated teams of emergency events.

## E. Diagnostics: laboratory and radiology (43–52)

43. **Analyzer interfacing:** **Status: Partially implemented — manual laboratory test ordering, specimen tracking, result entry and independent verification are available; the laboratory provider Protocol remains an integration boundary only. No analyzer, external laboratory or result-import connection is configured.** Exchange diagnostic orders and results with supported laboratory instruments.
44. **Barcode sample tracking:** **Status: Partially implemented — each manually ordered test receives a unique accession number and records specimen type, collection actor/time and processing status. Barcode printing/scanning, tube labels and disposal workflow are not implemented.** Track specimens from collection through processing and disposal.
45. **Critical-value alerts:** **Status: Planned — not implemented.** Notify responsible clinicians of configured critical results.
46. **Delta-check validation:** **Status: Planned — not implemented.** Flag significant changes against a patient's historical values.
47. **PACS and DICOM viewer:** **Status: Partially implemented — local manual imaging orders, accession tracking, staff-entered reporting and independent report verification are implemented; no DICOM viewer, image store, modality worklist, image transfer or PACS provider is connected.** View supported medical images through an authorized imaging workflow.
48. **Radiology voice reporting:** **Status: Planned — not implemented.** Manual report entry and second-person verification are available, but voice capture, transcription and structured specialty templates are not implemented. Provide reporting templates and reviewed speech-to-text support.
49. **Outsourced laboratory integration:** **Status: Planned — not implemented.** Track tests sent to external reference laboratories.
50. **Microbiology and culture sensitivity:** **Status: Planned — not implemented.** Record organism growth and antimicrobial susceptibility.
51. **Blood bank management:** **Status: Planned — not implemented.** Track donors, compatibility, components, and transfusion reactions.
52. **Home sample collection:** **Status: Planned — not implemented.** Schedule and route mobile phlebotomy collection visits.

## F. Pharmacy and inventory supply chain (53–62)

53. **FEFO stock logic:** **Status: Partially implemented — separate medication catalogue, expiry-dated pharmacy batches, attributed stock ledger, signed prescription workflow and transactional FEFO dispensing are implemented. Undated stock is not automatically dispensed. Recall, quarantine, ward sub-stores, supplier reconciliation and controlled-drug workflows remain outstanding.** Prefer batches that expire first when dispensing eligible inventory.
54. **Controlled-substance vault:** **Status: Planned — not implemented.** Require authorization and retain auditable controlled-drug records.
55. **Reorder-level triggers:** **Status: Partially implemented — the general-supplies page flags items at or below a configured threshold; automated alerts, purchasing and replenishment workflows are not implemented.** Generate purchasing alerts when stock reaches a configured threshold.
56. **Generic and brand substitute lookup:** **Status: Planned — not implemented.** Present approved alternatives for clinician or pharmacist review.
57. **Unit-dose and ward sub-store tracking:** **Status: Planned — not implemented.** Track pharmacy stock by ward and care area.
58. **Vendor management and purchase orders:** **Status: Planned — not implemented.** Compare suppliers and reconcile orders, receipts, and invoices.
59. **Biomedical equipment maintenance:** **Status: Planned — not implemented.** Schedule maintenance, calibration, and breakdown tracking.
60. **Linen and laundry management:** **Status: Planned — not implemented.** Track clean and soiled linen inventory.
61. **Retail pharmacy point of sale:** **Status: Planned — not implemented.** Record pharmacy sales through a staffed counter.
62. **Drug recall management:** **Status: Planned — not implemented.** Identify affected inventory and potentially impacted dispensing records.

## G. Billing, revenue cycle, and insurance (63–74)

63. **Unified episode billing:** **Status: Partially implemented — an active service catalogue, encounter-linked charge lines with price snapshots, reasoned voiding before invoice generation, one invoice per encounter, and staff-recorded partial/full payment receipts are implemented. Tax calculation, credit notes/refunds, insurer claim processing, inpatient/pharmacy/diagnostic consolidation and accounting reconciliation are not implemented.** Combine eligible OPD, ER, inpatient, pharmacy, and diagnostic charges into an itemized account.
64. **Tariff and package engine:** **Status: Planned — not implemented.** Configure prices by service class and fixed procedure packages.
65. **Interim bill estimates:** **Status: Planned — not implemented.** Show staff-reviewed running estimates for admitted patients.
66. **Insurance pre-authorization:** **Status: Partially implemented — Insurance pre-authorization provider contract only; no payer or claims processing is connected.** Track supporting documents and insurer authorization status.
67. **Claim completeness checks:** **Status: Planned — not implemented.** Flag missing codes or documentation before staff submit claims.
68. **EDI 837 / 835 claims:** **Status: Planned — not implemented.** Exchange supported electronic claims and remittance data.
69. **Denial and resubmission management:** **Status: Planned — not implemented.** Record rejected claims, reasons, appeals, and resubmissions.
70. **Co-pay and deductible calculator:** **Status: Planned — not implemented.** Estimate patient and insurer responsibility from verified policy rules.
71. **Clinician payout and revenue share:** **Status: Planned — not implemented.** Calculate approved professional fee allocations.
72. **Advance deposits and refunds:** **Status: Planned — not implemented.** Track deposits, adjustments, and refunds through reviewed accounting workflows.
73. **Multi-currency and tax compliance:** **Status: Planned — not implemented.** Configure applicable tax rules and invoice formats.
74. **General ledger and ERP integration:** **Status: Planned — not implemented.** Export reconciled revenue and accounting data to supported systems.

**Payment policy for this project:** The intended workflow is staff-recorded settlement after an in-person payment at the hospital counter (cash, card terminal, or cheque) or recording insurer settlement. Online payment gateways, UPI/wallets, card-on-file, and EMI are not implemented or part of the current scope.

## H. Human resources and hospital operations (75–82)

75. **Doctor roster and on-call scheduling:** **Status: Partially implemented — Staff roster provider contract only; no shift or on-call scheduling is implemented.** Manage shifts, leave, and on-call coverage.
76. **Attendance and shift payroll:** **Status: Planned — not implemented.** Calculate attendance, overtime, and shift allowances.
77. **Credentialing and license expiry alerts:** **Status: Planned — not implemented.** Track staff credentials and renewal dates.
78. **Asset and facility management:** **Status: Planned — not implemented.** Inventory facilities equipment and maintenance requests.
79. **Biomedical waste management:** **Status: Planned — not implemented.** Record waste segregation and disposal for compliance workflows.
80. **Training and CME tracking:** **Status: Planned — not implemented.** Record mandatory training and certification completion.
81. **Incident and adverse-event reporting:** **Status: Planned — not implemented.** Capture safety reports with appropriate confidentiality.
82. **Multi-branch governance:** **Status: Planned — not implemented.** Coordinate shared administration across multiple facilities.

## I. Patient engagement and CRM (83–90)

83. **Patient mobile application:** **Status: Planned — not implemented.** Provide booking, consultation, records, and service access through approved apps.
84. **Messaging journeys:** **Status: Partially implemented — a messaging provider Protocol exists; no reminder provider, consent workflow or messages are enabled.** Send appointment and care reminders using consented, supported messaging channels.
85. **Family profile linking:** **Status: Planned — not implemented.** Let authorized caregivers manage dependents' care with consent and access controls.
86. **Wellness packages:** **Status: Planned — not implemented.** Manage preventive screening plans and subscriptions.
87. **Patient education library:** **Status: Planned — not implemented.** Share reviewed condition-specific guidance.
88. **CRM and lead management:** **Status: Planned — not implemented.** Track inquiries through outreach and appointment conversion.
89. **Loyalty and membership programs:** **Status: Planned — not implemented.** Manage membership benefits for eligible services.
90. **Patient-facing online payments:** **Status: Intentionally excluded — online payment processing is outside project scope; only staff-recorded in-person or insurer settlement is allowed.** Explicitly **not implemented**; this project's payment direction is in-person settlement recorded by authorized staff.

## J. Security, compliance, interoperability, and AI (91–100)

91. **Granular role-based access control:** **Status: Partially implemented — Django model permissions and provisioned staff groups; no row-, department-, organization- or branch-level access rules.** Restrict patient data by staff role and operational need.
92. **Emergency “break-the-glass” access:** **Status: Planned — not implemented.** Provide justified, time-limited emergency access with review.
93. **Tamper-evident audit trails:** **Status: Partially implemented — application-level audit records for selected reads and writes, with read-only admin display; not tamper-proof and not comprehensive.** Record access and changes to sensitive records.
94. **HL7 v2 / FHIR R4 interoperability:** **Status: Planned — not implemented.** Exchange data with validated external systems.
95. **Encryption and data masking:** **Status: Planned — not implemented.** Protect sensitive information in transit, at rest, and in analytics.
96. **Predictive bed occupancy and readmission analytics:** **Status: Planned — not implemented.** Forecast operational demand for human review.
97. **Appointment no-show prediction:** **Status: Planned — not implemented.** Identify appointments that may need additional reminders.
98. **Executive KPI dashboards:** **Status: Partially implemented — basic administrative counters on the dashboard; not an executive KPI or operational analytics suite.** Report operational metrics such as length of stay and operating-room utilization.
99. **Offline-first edge synchronization:** **Status: Planned — not implemented.** Maintain safe, reconciled operations during network outages.
100. **Backup and disaster recovery:** **Status: Partially implemented — local SQLite backup/restore scripts and documentation; not encrypted, scheduled, off-site or disaster-recovery tested.** Test secure backups and recovery objectives.

101. **Patient portal:** **Status: Partially implemented — a staff-verified one-patient/one-login web portal, limited appointment display and appointment requests reviewed by staff; no self-registration, clinical chart/results access, patient API/mobile app, messaging, online payments, MFA or independent identity-proofing integration.** Secure self-service patient access.
