# Integration boundaries

These interfaces are contracts for future adapters, not integrations. No registry, laboratory, imaging/PACS, messaging, telemedicine, or other provider is connected.

Implement an adapter only after:
1. Selecting and reviewing an actual provider contract and supported environment.
2. Configuring secrets outside Git using a secret manager or protected environment variables.
3. Defining consent, authentication, authorization, data-minimization, audit and error-handling behavior.
4. Adding provider contract tests using synthetic data and a sandbox endpoint.
5. Having the workflow reviewed by the responsible clinical, privacy and security stakeholders.

Use `require_provider(provider, name)` to fail closed when a provider is absent. Do not silently return mock successes or label a local stub as a live integration.
