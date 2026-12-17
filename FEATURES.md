# HIMS capability catalogue

The requested feature catalogue below describes the intended product direction. **These are roadmap items unless explicitly listed as implemented in the README's “What this repository does today” section.** Naming a technology or regulation here does not mean that this prototype supports, integrates with, or complies with it.

## A. Patient registration and front desk (1–10)

1. **Unique Health ID (UHID) generation:** Permanent, duplicate-checked patient identifiers across visits.
2. **Digital kiosk check-in:** QR or biometric self-check-in to reduce front-desk queues.
3. **Biometric and facial recognition:** Patient verification with consent, privacy safeguards, and appropriate controls.
4. **ABDM / National Health ID integration:** Connect to national health registries and digital health lockers where supported.
5. **Emergency / MLC fast-track:** Rapid registration for trauma and medico-legal cases.
6. **Dynamic token and queue management:** Real-time OPD queue displays and announcements.
7. **Appointment scheduling engine:** Multi-doctor, multi-location slot booking with buffer times.
8. **Walk-in versus scheduled balancing:** Fit walk-ins into schedules while protecting booked appointments.
9. **Visitor pass and gate management:** Visitor badges linked to inpatient rooms with visiting-hour controls.
10. **Patient feedback and NPS kiosks:** Post-visit surveys routed to quality management.

## B. Outpatient department and clinical care (11–22)

11. **Specialty-specific EMR templates:** Configurable charting for cardiology, pediatrics, oncology, orthopedics, and other specialties.
12. **Voice-to-text clinical dictation:** Convert clinician dictation into structured SOAP notes with review before saving.
13. **ICD-10 / SNOMED CT coding:** Diagnosis terminology search and coding support.
14. **Clinical decision support:** Reviewed alerts for interactions, allergies, and abnormal vital signs.
15. **E-prescribing:** Send prescriptions to pharmacy systems through approved integrations.
16. **Growth charts and immunization trackers:** Pediatric percentile charts and vaccine reminders.
17. **Vital-sign auto-capture:** Import measurements from supported medical devices.
18. **Referral management:** Track internal referrals and external specialists.
19. **Telemedicine and video consultations:** Secure remote consultations with appropriate clinical workflows.
20. **Chronic disease management plans:** Longitudinal care pathways for chronic conditions.
21. **Medical certificate and fitness generator:** Standardized, authorized certificate templates.
22. **Clinical photography and wound tracking:** Store consented images in the patient's clinical timeline.

## C. Inpatient department and ward management (23–34)

23. **Interactive bed and ward map:** View occupied, vacant, reserved, and cleaning-pending beds.
24. **Admission, discharge, and transfer (ADT):** Coordinate admissions and patient transfers.
25. **Nursing station dashboard:** Organize medication, observations, and fluid-balance tasks.
26. **Electronic medication administration record (eMAR):** Support medication checks, including the five rights.
27. **ICU and critical-care flowsheets:** Record high-frequency observations and device data.
28. **Dietary and kitchen management:** Coordinate meal orders with prescribed diets.
29. **Housekeeping and bed-turnaround alerts:** Notify cleaning teams when beds need attention.
30. **Inpatient progress notes and rounds:** Support bedside access to clinician notes.
31. **Consent form signing:** Capture and retain procedure consent using approved workflows.
32. **Automated discharge summary:** Compile reviewed admission, procedure, result, and medication details.
33. **Mortuary management:** Track deceased-patient records and legal release documentation.
34. **Attendant and caregiver tracking:** Maintain emergency contacts and authorized decision-makers.

## D. Operating theater and emergency (35–42)

35. **Operating theater scheduling:** Coordinate rooms, teams, equipment, and procedure times.
36. **WHO surgical safety checklist:** Record Sign-In, Time-Out, and Sign-Out confirmations.
37. **Anesthesia information management:** Document intraoperative observations, medications, and airway management.
38. **Surgical implant and consumable tracking:** Link traceable items to procedures and patient records.
39. **Central sterile supply department (CSSD):** Track sterilization cycles, loads, and instrument expiry.
40. **Emergency triage:** Record color-coded urgency using a clinically approved triage workflow.
41. **Ambulance dispatch:** Coordinate ambulances and pre-hospital handover information.
42. **Code Blue and rapid-response alerts:** Notify designated teams of emergency events.

## E. Diagnostics: laboratory and radiology (43–52)

43. **Analyzer interfacing:** Exchange diagnostic orders and results with supported laboratory instruments.
44. **Barcode sample tracking:** Track specimens from collection through processing and disposal.
45. **Critical-value alerts:** Notify responsible clinicians of configured critical results.
46. **Delta-check validation:** Flag significant changes against a patient's historical values.
47. **PACS and DICOM viewer:** View supported medical images through an authorized imaging workflow.
48. **Radiology voice reporting:** Provide reporting templates and reviewed speech-to-text support.
49. **Outsourced laboratory integration:** Track tests sent to external reference laboratories.
50. **Microbiology and culture sensitivity:** Record organism growth and antimicrobial susceptibility.
51. **Blood bank management:** Track donors, compatibility, components, and transfusion reactions.
52. **Home sample collection:** Schedule and route mobile phlebotomy collection visits.

## F. Pharmacy and inventory supply chain (53–62)

53. **FEFO stock logic:** Prefer batches that expire first when dispensing eligible inventory.
54. **Controlled-substance vault:** Require authorization and retain auditable controlled-drug records.
55. **Reorder-level triggers:** Generate purchasing alerts when stock reaches a configured threshold.
56. **Generic and brand substitute lookup:** Present approved alternatives for clinician or pharmacist review.
57. **Unit-dose and ward sub-store tracking:** Track pharmacy stock by ward and care area.
58. **Vendor management and purchase orders:** Compare suppliers and reconcile orders, receipts, and invoices.
59. **Biomedical equipment maintenance:** Schedule maintenance, calibration, and breakdown tracking.
60. **Linen and laundry management:** Track clean and soiled linen inventory.
61. **Retail pharmacy point of sale:** Record pharmacy sales through a staffed counter.
62. **Drug recall management:** Identify affected inventory and potentially impacted dispensing records.

## G. Billing, revenue cycle, and insurance (63–74)

63. **Unified episode billing:** Combine eligible OPD, ER, inpatient, pharmacy, and diagnostic charges into an itemized account.
64. **Tariff and package engine:** Configure prices by service class and fixed procedure packages.
65. **Interim bill estimates:** Show staff-reviewed running estimates for admitted patients.
66. **Insurance pre-authorization:** Track supporting documents and insurer authorization status.
67. **Claim completeness checks:** Flag missing codes or documentation before staff submit claims.
68. **EDI 837 / 835 claims:** Exchange supported electronic claims and remittance data.
69. **Denial and resubmission management:** Record rejected claims, reasons, appeals, and resubmissions.
70. **Co-pay and deductible calculator:** Estimate patient and insurer responsibility from verified policy rules.
71. **Clinician payout and revenue share:** Calculate approved professional fee allocations.
72. **Advance deposits and refunds:** Track deposits, adjustments, and refunds through reviewed accounting workflows.
73. **Multi-currency and tax compliance:** Configure applicable tax rules and invoice formats.
74. **General ledger and ERP integration:** Export reconciled revenue and accounting data to supported systems.

**Payment policy for this project:** The intended workflow is staff-recorded settlement after an in-person payment at the hospital counter (cash, card terminal, or cheque) or recording insurer settlement. Online payment gateways, UPI/wallets, card-on-file, and EMI are not implemented or part of the current scope.

## H. Human resources and hospital operations (75–82)

75. **Doctor roster and on-call scheduling:** Manage shifts, leave, and on-call coverage.
76. **Attendance and shift payroll:** Calculate attendance, overtime, and shift allowances.
77. **Credentialing and license expiry alerts:** Track staff credentials and renewal dates.
78. **Asset and facility management:** Inventory facilities equipment and maintenance requests.
79. **Biomedical waste management:** Record waste segregation and disposal for compliance workflows.
80. **Training and CME tracking:** Record mandatory training and certification completion.
81. **Incident and adverse-event reporting:** Capture safety reports with appropriate confidentiality.
82. **Multi-branch governance:** Coordinate shared administration across multiple facilities.

## I. Patient engagement and CRM (83–90)

83. **Patient mobile application:** Provide booking, consultation, records, and service access through approved apps.
84. **Messaging journeys:** Send appointment and care reminders using consented, supported messaging channels.
85. **Family profile linking:** Let authorized caregivers manage dependents' care with consent and access controls.
86. **Wellness packages:** Manage preventive screening plans and subscriptions.
87. **Patient education library:** Share reviewed condition-specific guidance.
88. **CRM and lead management:** Track inquiries through outreach and appointment conversion.
89. **Loyalty and membership programs:** Manage membership benefits for eligible services.
90. **Patient-facing online payments:** Explicitly **not implemented**; this project's payment direction is in-person settlement recorded by authorized staff.

## J. Security, compliance, interoperability, and AI (91–100)

91. **Granular role-based access control:** Restrict patient data by staff role and operational need.
92. **Emergency “break-the-glass” access:** Provide justified, time-limited emergency access with review.
93. **Tamper-evident audit trails:** Record access and changes to sensitive records.
94. **HL7 v2 / FHIR R4 interoperability:** Exchange data with validated external systems.
95. **Encryption and data masking:** Protect sensitive information in transit, at rest, and in analytics.
96. **Predictive bed occupancy and readmission analytics:** Forecast operational demand for human review.
97. **Appointment no-show prediction:** Identify appointments that may need additional reminders.
98. **Executive KPI dashboards:** Report operational metrics such as length of stay and operating-room utilization.
99. **Offline-first edge synchronization:** Maintain safe, reconciled operations during network outages.
100. **Backup and disaster recovery:** Test secure backups and recovery objectives.
