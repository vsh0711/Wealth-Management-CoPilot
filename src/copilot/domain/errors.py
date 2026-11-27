"""Errors raised by the domain core."""


class DomainError(Exception):
    """Base class, so callers can catch every domain failure."""


class DataError(DomainError, ValueError):
    """A record is malformed, inconsistent or conflicts with another."""


class NotFoundError(DomainError, LookupError):
    """The requested record does not exist."""


class MissingInputError(DomainError, ValueError):
    """A calculation needs a value that the data does not supply."""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
