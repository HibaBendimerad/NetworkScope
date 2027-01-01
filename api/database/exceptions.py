
"""
Custom exceptions for NetworkScope database operations.
"""


class ValidationError(Exception):
    """Raised when input data violates the graph model."""


class NotFoundError(Exception):
    """Raised when a requested node or relationship does not exist."""


class ConflictError(Exception):
    """Raised when an operation violates a uniqueness or integrity constraint."""


class DatabaseError(Exception):
    """Raised when an unexpected database operation fails."""
