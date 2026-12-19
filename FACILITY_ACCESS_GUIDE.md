# Branch and department access controls

## Scope model

- A facility branch is an independently identified hospital/site.
- A department belongs to one branch.
- An active patient can be assigned to one branch and optionally one department within that branch.
- Staff may receive an explicit global scope, branch-wide scope, or department-specific scope.
- Global access is exceptional. It must be explicitly granted.
- Granting and revoking scopes is attributed to a staff account. Revoked grants remain in history; later re-approval creates a new active grant.

## Enforcement state

Strict enforcement is opt-in using `HIMS_ENFORCE_FACILITY_SCOPES=true`. It is deliberately disabled by default because existing records are not automatically assigned to branches. With enforcement enabled, patients without a branch are not visible to non-global staff. Unknown patient-linked API models fail closed.

## Rollout procedure

1. Define the hospital's branch and department hierarchy with operational owners.
2. Assign every active patient to the correct branch and, where appropriate, department. Do not guess assignments from old records.
3. Grant all active staff an explicit, least-privilege scope. Global access requires documented approval.
4. Run `python manage.py audit_facility_scope_readiness` in the deployment environment. Resolve all reported blockers.
5. Review access to browser detail routes, every API viewset, background jobs, exports, reports, admin screens and integration endpoints. The prototype must not be treated as independently validated row-level security.
6. Conduct negative access tests for every role and branch. Obtain privacy, security and department-owner sign-off.
7. Enable strict mode in a staging environment first, compare access outcomes, test backup/restore and rollback, then approve a controlled production change.

The readiness command checks data and account scope coverage; it does not certify that every application path or external integration enforces authorization. Keep the flag disabled until the full access-control review has passed.

## Limitations

The development prototype does not yet model branch-specific pharmacy stores, beds, laboratory analyzers, imaging devices, billing entities, insurer contracts or external hospital identities. Global catalogue records may still be shared across branches. Background jobs and all export paths require separate review. Use synthetic data only until independent validation is complete.
