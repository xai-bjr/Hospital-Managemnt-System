from typing import Any, Protocol


class IntegrationNotConfigured(RuntimeError):
    """Raised when a provider has not been deliberately configured."""


class HealthRegistryProvider(Protocol):
    def verify_identity(self, identity: dict[str, Any]) -> dict[str, Any]:
        """Ask a configured registry to verify identity; requires consent and review."""


class LaboratoryProvider(Protocol):
    def submit_order(self, order: dict[str, Any]) -> dict[str, Any]:
        """Submit a laboratory order to a configured provider."""


class ImagingProvider(Protocol):
    def find_studies(self, patient_reference: str) -> list[dict[str, Any]]:
        """Return imaging-study references from a configured PACS/DICOM provider."""


class MessagingProvider(Protocol):
    def send_consent_based_reminder(self, recipient: str, message: str) -> str:
        """Send a reminder only after consent and provider verification."""


def require_provider(provider: Any, integration_name: str) -> Any:
    if provider is None:
        raise IntegrationNotConfigured(
            f"{integration_name} integration is not configured. No external request was sent."
        )
    return provider
