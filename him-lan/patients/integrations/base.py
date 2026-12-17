"""Typed provider contracts for future integrations.

No adapter is enabled by default. Implementations must be configured explicitly,
reviewed and tested against an actual provider sandbox before use.
"""
from typing import Any, Protocol


class IntegrationNotConfigured(RuntimeError):
    """Raised when a provider has not been deliberately configured."""


class HealthRegistryProvider(Protocol):
    def verify_identity(self, identity: dict[str, Any]) -> dict[str, Any]:
        """Verify identity only through an approved registry and consent flow."""


class LaboratoryProvider(Protocol):
    def submit_order(self, order: dict[str, Any]) -> dict[str, Any]:
        """Submit a laboratory request to a contracted provider."""


class ImagingProvider(Protocol):
    def find_studies(self, patient_reference: str) -> list[dict[str, Any]]:
        """Return study references from an authorized PACS/DICOM service."""


class MessagingProvider(Protocol):
    def send_consent_based_reminder(self, recipient: str, message: str) -> str:
        """Send a reminder only after consent and provider verification."""


class PharmacyInventoryProvider(Protocol):
    def get_stock_summary(self, item_code: str) -> dict[str, Any]:
        """Read inventory status only; this contract does not prescribe or dispense."""


class OperatingRoomResourceProvider(Protocol):
    def check_resource_availability(
        self, resource_id: str, start_at: str, end_at: str
    ) -> dict[str, Any]:
        """Check an operational resource calendar; does not schedule a procedure."""


class AmbulanceDispatchProvider(Protocol):
    def request_dispatch(self, request: dict[str, Any]) -> dict[str, Any]:
        """Request dispatch through an authorized provider; never a live default."""


class StaffRosterProvider(Protocol):
    def get_roster(self, department_code: str, date: str) -> list[dict[str, Any]]:
        """Read an authorized staff roster from an HR provider."""


class InsuranceAuthorizationProvider(Protocol):
    def submit_pre_authorization(self, request: dict[str, Any]) -> dict[str, Any]:
        """Submit pre-authorization through a payer interface after privacy review."""


class ClaimsExchangeProvider(Protocol):
    def export_claim(self, claim: dict[str, Any]) -> str:
        """Export a claim to an approved payer clearinghouse."""


def require_provider(provider: Any, integration_name: str) -> Any:
    """Fail closed rather than pretending an unconfigured integration succeeded."""
    if provider is None:
        raise IntegrationNotConfigured(
            f"{integration_name} integration is not configured. No external request was sent."
        )
    return provider
