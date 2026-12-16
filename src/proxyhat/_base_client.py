"""Transport pieces shared by the sync and async clients.

Kept free of I/O so both clients apply the exact same rules: headers, how an
error response becomes an exception, and when a request may be retried.
"""

from __future__ import annotations

import os
import random
from email.utils import parsedate_to_datetime
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from proxyhat.errors import (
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

DEFAULT_BASE_URL = "https://api.proxyhat.com/v1"
DEFAULT_TIMEOUT = 30.0
DEFAULT_MAX_RETRIES = 2
# A Retry-After longer than this is not slept through; the RateLimitError is raised instead.
DEFAULT_MAX_RETRY_WAIT = 60.0
API_KEY_ENV = "PROXYHAT_API_KEY"

try:
    __version__ = version("proxyhat")
except PackageNotFoundError:  # pragma: no cover - running from a source tree without install
    __version__ = "0.0.0"

USER_AGENT = f"proxyhat-python/{__version__}"

# Retried on 502/503/504 and on connection errors. POST and PATCH are not:
# a POST that timed out may already have created a payment, an order or a sub-user.
IDEMPOTENT_METHODS = frozenset({"GET", "HEAD", "PUT", "DELETE"})
RETRYABLE_STATUSES = frozenset({502, 503, 504})

_ERROR_CLASSES: dict[int, type[ProxyHatError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    402: PaymentRequiredError,
    403: ForbiddenError,
    404: NotFoundError,
    409: ConflictError,
    410: GoneError,
    422: ValidationError,
    429: RateLimitError,
}


def build_headers(api_key: str | None) -> dict[str, str]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def resolve_api_key(api_key: str | None) -> str | None:
    return api_key if api_key is not None else os.environ.get(API_KEY_ENV) or None


def clean_params(params: dict[str, Any] | None) -> dict[str, Any] | None:
    """Drop ``None`` values and render booleans the way Laravel reads them."""
    if not params:
        return None
    out: dict[str, Any] = {}
    for key, value in params.items():
        if value is None:
            continue
        out[key] = int(value) if isinstance(value, bool) else value
    return out


def parse_body(response: Any) -> Any:
    """Decode a JSON body; ``None`` for empty or non-JSON responses (e.g. 204)."""
    if not response.content:
        return None
    if "json" not in response.headers.get("content-type", ""):
        return None
    try:
        return response.json()
    except ValueError:
        return None


def parse_success_body(response: Any) -> Any:
    """Decode a 2xx body strictly: ``None`` only when it is empty; anything that is not
    valid JSON raises :class:`InvalidResponseError` instead of passing for an empty result."""
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError as exc:
        text = response.text[:500]
        ctype = response.headers.get("content-type", "") or "no content-type"
        raise InvalidResponseError(
            f"HTTP {response.status_code} response is not valid JSON ({ctype})",
            status_code=response.status_code,
            body=text,
            headers=dict(response.headers),
        ) from exc


def parse_retry_after(value: str | None) -> float | None:
    """Seconds from a ``Retry-After`` header (delta-seconds or HTTP-date)."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        from datetime import datetime, timezone

        when = parsedate_to_datetime(value)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, IndexError):
        return None


def _error_code(body: dict[str, Any]) -> str | None:
    code = body.get("code") or body.get("error_code") or body.get("reason")
    if isinstance(code, str) and code:
        return code
    # Reseller errors put the code as the value: {"errors": {"plan": "out_of_stock"}}.
    errors = body.get("errors")
    if isinstance(errors, dict):
        for value in errors.values():
            if isinstance(value, str) and value and " " not in value:
                return value
    return None


def _error_message(body: dict[str, Any], status_code: int) -> str:
    for key in ("message", "description", "error"):
        value = body.get(key)
        if isinstance(value, str) and value:
            return value
    errors = body.get("errors")
    if isinstance(errors, list) and errors and isinstance(errors[0], str):
        return errors[0]
    return f"HTTP {status_code}"


def make_error(status_code: int, body: Any, headers: Any) -> ProxyHatError:
    data = body if isinstance(body, dict) else {}
    header_map = {k.lower(): v for k, v in headers.items()} if hasattr(headers, "items") else {}
    kwargs: dict[str, Any] = {
        "code": _error_code(data),
        "payload": data.get("payload"),
        "body": body,
        "requires_2fa": bool(data.get("requires_2fa")),
        "headers": header_map,
    }
    message = _error_message(data, status_code)
    cls = _ERROR_CLASSES.get(status_code, APIError)
    if cls is RateLimitError:
        kwargs["retry_after"] = parse_retry_after(header_map.get("retry-after"))
    return cls(message, status_code, data.get("errors"), **kwargs)


def _has_twofa_code(body: Any) -> bool:
    # A one-time code may already have been consumed, even if the connection dropped.
    if isinstance(body, dict):
        return "twofa_code" in body or any(_has_twofa_code(value) for value in body.values())
    if isinstance(body, (list, tuple)):
        return any(_has_twofa_code(value) for value in body)
    return False


def is_twofa_lockout(error: ProxyHatError) -> bool:
    """A 429 for too many wrong 2FA codes: retrying only extends the lockout."""
    return isinstance(error.errors, dict) and "twofa_code" in error.errors


def retry_delay(attempt: int, retry_after: float | None) -> float:
    """Seconds to wait before retry number ``attempt`` (0-based)."""
    if retry_after is not None:
        return retry_after
    base = min(8.0, 0.5 * (2**attempt))
    return base + random.uniform(0, base / 4)


def should_retry_status(method: str, status_code: int) -> bool:
    if status_code == 429:
        return True
    return status_code in RETRYABLE_STATUSES and method.upper() in IDEMPOTENT_METHODS


def should_retry_connection_error(method: str) -> bool:
    return method.upper() in IDEMPOTENT_METHODS


class ClientConfig:
    """Options shared by :class:`~proxyhat.ProxyHat` and :class:`~proxyhat.AsyncProxyHat`."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_retry_wait: float = DEFAULT_MAX_RETRY_WAIT,
    ) -> None:
        if max_retries < 0:
            raise ValueError("max_retries must be >= 0")
        self.api_key = resolve_api_key(api_key)
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max_retries
        self.max_retry_wait = max_retry_wait

    @property
    def headers(self) -> dict[str, str]:
        return build_headers(self.api_key)

    def build_url(self, path: str) -> str:
        if not path.startswith("/"):
            path = "/" + path
        return f"{self.base_url}{path}"

    def retry_wait(self, method: str, attempt: int, error: ProxyHatError, body: Any = None) -> float | None:
        """Seconds to sleep before retrying ``error``, or ``None`` to raise it now."""
        if attempt >= self.max_retries or error.status_code is None or _has_twofa_code(body):
            return None
        if not should_retry_status(method, error.status_code):
            return None
        retry_after = getattr(error, "retry_after", None)
        if error.status_code == 429 and is_twofa_lockout(error):
            return None
        wait = retry_delay(attempt, retry_after)
        if wait > self.max_retry_wait:
            return None
        return wait

    def connection_retry_wait(self, method: str, attempt: int, body: Any = None) -> float | None:
        if attempt >= self.max_retries or not should_retry_connection_error(method) or _has_twofa_code(body):
            return None
        wait = retry_delay(attempt, None)
        if wait > self.max_retry_wait:
            return None
        return wait
