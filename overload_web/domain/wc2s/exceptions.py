"""Exceptions raised within WorldCat2Sierra app."""


class BaseDomainError(Exception):
    """Base exception for all errors."""


class WorldcatQueryError(BaseDomainError):
    """Error raised when bookops-worldcat raises an error."""
