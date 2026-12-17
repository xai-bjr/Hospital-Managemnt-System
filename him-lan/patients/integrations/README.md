# Integration boundaries

The module defines typed provider contracts for future health-registry, laboratory, imaging/PACS, messaging, pharmacy-inventory, operating-room resource, ambulance-dispatch, staff-roster and insurance/claims adapters.

**No external provider is connected.** The contracts are not live workflows, do not submit clinical orders, do not dispatch an ambulance and do not authorize insurance claims.

Implement an adapter only after:
1. Selecting and reviewing an actual provider contract and supported environment.
2. Configuring secrets outside Git using a secret manager or protected environment variables.
3. Defining consent, authentication, authorization, data-minimization, audit, retries and error handling.
4. Adding provider contract tests against a real sandbox with synthetic data.
5. Having the workflow reviewed by responsible clinical, privacy, security and legal stakeholders.

Use `require_provider(provider, name)` to fail closed when a provider is absent. Do not silently return mock successes or describe a local stub as a live integration.
