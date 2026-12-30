"""Domain exceptions for NOVAOS core engine."""

from __future__ import annotations


class NovaOSError(Exception):
    """Base error for all NOVAOS domain exceptions."""


class InvalidTransitionError(NovaOSError):
    """Raised when a task or external action attempts a forbidden status transition."""


class EvidenceRequiredError(NovaOSError):
    """Raised when attempting to complete a task without durable evidence."""


class LeaseError(NovaOSError):
    """Raised when a worker attempts to mutate a task whose lease it does not own."""


class ApprovalError(NovaOSError):
    """Raised for invalid, expired, mismatched, or forbidden approval operations."""


class LedgerError(NovaOSError):
    """Raised for invalid external action ledger operations."""


class SuppressedTargetError(LedgerError):
    """Raised when an external action targets a suppressed recipient."""


class UnknownActionRetryError(LedgerError):
    """Raised when attempting to auto-retry an external action in UNKNOWN state."""


class AuthenticationError(NovaOSError):
    """Raised when authentication fails or a session is invalid."""


class AuthorizationError(NovaOSError):
    """Raised when a user lacks permission for an action."""


class RateLimitError(NovaOSError):
    """Raised when a login or API rate limit is exceeded."""


class BackupError(NovaOSError):
    """Raised when backup or restore verification fails."""
