"""ProxyHat Python SDK — official client for the ProxyHat residential proxy API.

Traffic is counted in bytes, decimal: ``proxyhat.gb(5) == 5_000_000_000``.
"""

from __future__ import annotations

from typing import Any

from proxyhat._base_client import __version__
from proxyhat._resource import ListResult, Page
from proxyhat.async_client import AsyncProxyHat
from proxyhat.client import ProxyHat
from proxyhat.connection import (
    FILTER_TIERS,
    PROXYHAT_GATEWAY,
    PROXYHAT_PORT_HTTP,
    PROXYHAT_PORT_SOCKS5,
    build_connection_url,
    build_proxy_username,
)
from proxyhat.errors import (
    APIConnectionError,
    APIError,
    AuthenticationError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    GoneError,
    InvalidResponseError,
    NotFoundError,
    PaymentRequiredError,
    ProxyHatError,
    RateLimitError,
    ValidationError,
)
from proxyhat.units import GB, MB, gb

__all__ = [
    "FILTER_TIERS",
    "GB",
    "MB",
    "PROXYHAT_GATEWAY",
    "PROXYHAT_PORT_HTTP",
    "PROXYHAT_PORT_SOCKS5",
    "APIConnectionError",
    "APIError",
    "InvalidResponseError",
    "AsyncProxyHat",
    "AuthenticationError",
    "BadRequestError",
    "ConflictError",
    "ForbiddenError",
    "GoneError",
    "ListResult",
    "NotFoundError",
    "Page",
    "PaymentRequiredError",
    "ProxyHat",
    "ProxyHatError",
    "RateLimitError",
    "ValidationError",
    "__version__",
    "build_connection_url",
    "build_proxy_username",
    "gb",
]


def __getattr__(name: str) -> Any:
    # ``PermissionError`` shadowed the builtin and was renamed in 0.3.0.
    if name == "PermissionError":
        import warnings

        warnings.warn("proxyhat.PermissionError is deprecated; use ForbiddenError", DeprecationWarning, stacklevel=2)
        return ForbiddenError
    raise AttributeError(f"module 'proxyhat' has no attribute {name!r}")
