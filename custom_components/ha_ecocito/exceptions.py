"""Errors raised by the Ecocito API client."""


class EcocitoError(Exception):
    """Base error for the Ecocito API client."""


class EcocitoConnectionError(EcocitoError):
    """The portal could not be reached or answered unexpectedly."""


class EcocitoAuthError(EcocitoError):
    """The portal rejected the credentials or the session expired."""
