"""Exceptions raised within app."""


class BaseDomainError(Exception):
    """Base exception for all errors."""


class DuplicateBarcodeError(BaseDomainError):
    """Error raised when duplicate barcodes are found in an incoming file."""


class GoogleSheetsReportError(BaseDomainError):
    """Error raised when unable to write report to Google Sheet."""


class RecordNotFoundError(BaseDomainError):
    """Error raised when object not found in DB."""

    def __init__(self, resource_type: str, resource_id: str) -> None:
        """Initialize a `RecordNotFoundError` instance.

        Args:
            resource_type: type of object not found
            resource_id: ID for resource not found

        """
        self.resource_type = resource_type
        self.resource_id = resource_id
        super().__init__(f"{resource_type} {resource_id} not found.")


class SierraClientError(BaseDomainError):
    """Error raised from bookops-nypl-platform or bookops-bpl-solr errors."""


class WorldcatQueryError(BaseDomainError):
    """Error raised when bookops-worldcat raises an error."""
