"""Exceptions raised by the ProxyHat SDK.

Every HTTP error is a :class:`ProxyHatError` subclass carrying the parsed
response, so callers can branch on stable machine fields instead of messages:

* ``status_code`` — HTTP status.
* ``code`` — a machine code when the API sends one: the top-level ``code`` of
  ``POST /payments`` / ``/subscription/*`` errors (``"CARD_CAP_EXCEEDED"``), the
  ``reason`` of coupon errors, or the single code value of reseller errors
  (``errors.balance == "insufficient_balance"`` → ``"insufficient_balance"``).
* ``errors`` — field errors (``{"field": ["msg", ...]}``) or the reseller code map.
* ``payload`` — the envelope ``payload`` of the error (e.g. ``{"required", "balance"}``
  on a reseller 402), or ``None``.
* ``requires_2fa`` — ``True`` on a 403 that can be retried with ``twofa_code=``.
* ``body`` — the full decoded JSON body.
"""

from __future__ import annotations

import warnings
from typing import Any


class ProxyHatError(Exception):
    """Base exception for all ProxyHat SDK errors."""

    message: str
    status_code: int | None
    errors: Any
    code: str | None
    payload: Any
    body: Any
    requires_2fa: bool
    headers: dict[str, str]

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        errors: Any = None,
        *,
        code: str | None = None,
        payload: Any = None,
        body: Any = None,
        requires_2fa: bool = False,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.errors = errors
        self.code = code
        self.payload = payload
        self.body = body
        self.requires_2fa = requires_2fa
        self.headers = dict(headers or {})
        super().__init__(message)

    def __repr__(self) -> str:
        return f"{type(self).__name__}(status_code={self.status_code!r}, code={self.code!r}, message={self.message!r})"


class APIConnectionError(ProxyHatError):
    """The request never got an HTTP response (DNS, connect, TLS, timeout)."""

    def __init__(self, message: str = "Connection error") -> None:
        super().__init__(message, status_code=None)


class BadRequestError(ProxyHatError):
    """400 Bad Request (e.g. a coupon that cannot be applied)."""


class AuthenticationError(ProxyHatError):
    """401 — missing, invalid or revoked API key."""


class PaymentRequiredError(ProxyHatError):
    """402 — not enough balance (reseller orders/renewals; ``code == "insufficient_balance"``)."""


class ForbiddenError(ProxyHatError):
    """403 — the key may not do this.

    Check ``requires_2fa``: when ``True`` the account has 2FA enabled and the same
    call succeeds when repeated with ``twofa_code="123456"``.
    """


class NotFoundError(ProxyHatError):
    """404 Not Found."""


class ConflictError(ProxyHatError):
    """409 — e.g. ``out_of_stock``, ``not_renewable`` or ``idempotency_conflict``."""


class GoneError(ProxyHatError):
    """410 — the saved connection has expired or been revoked."""


class ValidationError(ProxyHatError):
    """422 — invalid input or a business rule refused the call. See ``errors`` and ``code``."""


class RateLimitError(ProxyHatError):
    """429 — too many requests. ``retry_after`` is in seconds when the server sent one."""

    retry_after: float | None

    def __init__(self, message: str = "Rate limited", status_code: int | None = 429, errors: Any = None, **kwargs: Any):
        self.retry_after = kwargs.pop("retry_after", None)
        super().__init__(message, status_code, errors, **kwargs)


class APIError(ProxyHatError):
    """Any other HTTP error (5xx and unexpected statuses)."""


class InvalidResponseError(ProxyHatError):
    """A 2xx response whose body is not valid JSON (e.g. an HTML page from a proxy in between).

    The request may have taken effect: do not blindly repeat a ``POST``. ``body`` holds the
    first 500 characters of the raw text.
    """


def __getattr__(name: str) -> Any:
    # ``PermissionError`` shadowed the builtin and was renamed in 0.3.0.
    if name == "PermissionError":
        warnings.warn(
            "proxyhat.errors.PermissionError is deprecated; use ForbiddenError",
            DeprecationWarning,
            stacklevel=2,
        )
        return ForbiddenError
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
