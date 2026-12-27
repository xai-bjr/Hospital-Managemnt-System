# Manual radiology workflow

## Included in the development prototype

- Staff create an imaging order linked to an active patient and a named available ordering doctor. An optional encounter must be signed and belong to the same patient and doctor.
- The order captures modality, body site, procedure, clinical indication and a manually assigned priority field. Priority is an administrative value only; no clinical triage logic is calculated.
- Each order receives a local unique accession identifier. It is not a vendor PACS accession and is not transmitted externally.
- Staff record the workflow: Ordered → Scheduled → In progress → Performed. Scheduling, starting and completion are attributed to a staff account and timestamp. Eligible cancellation requires a reason.
- After a study is marked performed, an authorized radiology user can create and revise a report draft.
- The author submits the report; it is locked pending verification. A different authorized staff member must independently verify it. Only then does the order reach Reported.
- Radiology order entries appear in the patient chart only for staff with the imaging-order permission. Report content requires a separate imaging-report permission.

## Explicit exclusions

This is not a radiology information system or PACS. It has no DICOM image storage, DICOMweb, modality worklist, image transfer, image viewer, image annotations, voice reporting, structured radiology terminology, AI interpretation, critical-result escalation or external hospital/provider integration. No actual image is stored in this module.

The prototype does not recommend imaging, choose protocols, determine urgency, interpret findings or provide a diagnosis. Those decisions remain with qualified clinical staff under approved local procedures. Report corrections after submission/final verification are not yet implemented; reports are locked rather than silently overwritten.

Use synthetic data only. Before any real clinical use, require radiology, clinical-informatics, privacy, security and legal review; agree modality safety and reporting procedures; validate identity/access, downtime, result escalation, data retention, audit and vendor interoperability with relevant providers.
