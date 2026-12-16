"""Building blocks for resources: request specs, response unwrapping, list/page containers.

The API answers in three shapes and resources must not guess:

* envelope — ``{"success", "payload", "errors", "description"}`` (most CRUD);
* flat JSON — ``{"labels", "data"}``, ``{"success", "payment_id", ...}`` (analytics, payments);
* bare arrays — ``GET /profile/api-keys``, plans.

:func:`unwrap` takes the payload out of an envelope and leaves anything else alone.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Generic, TypeVar
from urllib.parse import quote

if TYPE_CHECKING:
    import httpx

    from proxyhat.async_client import AsyncProxyHat
    from proxyhat.client import ProxyHat

T = TypeVar("T")


def seg(value: Any) -> str:
    """One URL path segment from a caller-supplied id: percent-encoded, ``/`` included.

    Keeps an id like ``"../api-keys/1"`` from reaching a different endpoint.
    """
    text = str(value)
    if text in ("", ".", ".."):
        raise ValueError(f"Invalid id for a URL path: {value!r}")
    return quote(text, safe="")


def is_envelope(body: Any) -> bool:
    return isinstance(body, dict) and "success" in body and "payload" in body


def unwrap(body: Any) -> Any:
    """Return the envelope ``payload``, or the body itself when it is not an envelope."""
    return body["payload"] if is_envelope(body) else body


def compact(**fields: Any) -> dict[str, Any]:
    """A JSON body without the arguments the caller left as ``None``."""
    return {k: v for k, v in fields.items() if v is not None}


class ListResult(list, Generic[T]):  # type: ignore[type-arg]
    """A list that also carries the response ``meta`` (e.g. traffic totals, sales flags)."""

    meta: dict[str, Any]

    def __init__(self, items: Iterable[T] = (), meta: dict[str, Any] | None = None) -> None:
        super().__init__(items)
        self.meta = meta or {}


@dataclass
class Page(Generic[T]):
    """One page of a paginated reseller list. Ask for the next with ``page=page.current_page + 1``."""

    data: list[T]
    current_page: int
    last_page: int
    per_page: int
    total: int
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def has_more(self) -> bool:
        return self.current_page < self.last_page

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self.data)

    def __len__(self) -> int:
        return len(self.data)


def to_list(cast: Callable[[dict[str, Any]], T]) -> Callable[[Any], ListResult[T]]:
    def parse(body: Any) -> ListResult[T]:
        items = unwrap(body)
        if isinstance(items, dict) and isinstance(items.get("data"), list):
            items = items["data"]
        meta = body.get("meta") if isinstance(body, dict) else None
        if not isinstance(items, list):
            items = []
        return ListResult([cast(i) for i in items if isinstance(i, dict)], meta if isinstance(meta, dict) else None)

    return parse


def to_page(cast: Callable[[dict[str, Any]], T]) -> Callable[[Any], Page[T]]:
    def parse(body: Any) -> Page[T]:
        page = unwrap(body)
        if not isinstance(page, dict):
            page = {}
        items = page.get("data") or []
        return Page(
            data=[cast(i) for i in items if isinstance(i, dict)],
            current_page=int(page.get("current_page") or 1),
            last_page=int(page.get("last_page") or 1),
            per_page=int(page.get("per_page") or len(items)),
            total=int(page.get("total") or len(items)),
            raw=page,
        )

    return parse


def to_model(cast: Callable[[dict[str, Any]], T]) -> Callable[[Any], T]:
    def parse(body: Any) -> T:
        data = unwrap(body)
        return cast(data if isinstance(data, dict) else {})

    return parse


def to_dict(body: Any) -> Any:
    """Unwrapped payload as plain JSON (dict, list or ``None``)."""
    return unwrap(body)


def to_raw(body: Any) -> Any:
    """The decoded body exactly as sent (flat responses such as payments/analytics)."""
    return body


def to_none(body: Any) -> None:
    return None


@dataclass
class Req(Generic[T]):
    method: str
    path: str
    cast: Callable[[Any], T] = to_dict  # type: ignore[assignment]
    json: dict[str, Any] | None = None
    params: dict[str, Any] | None = None
    headers: dict[str, str] | None = None


class SyncResource:
    def __init__(self, client: ProxyHat) -> None:
        self._client = client

    def _send(self, req: Req[T]) -> T:
        body = self._client.request(req.method, req.path, json=req.json, params=req.params, headers=req.headers)
        return req.cast(body)

    def _send_raw(self, method: str, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        return self._client.request_raw(method, path, params=params)


class AsyncResource:
    def __init__(self, client: AsyncProxyHat) -> None:
        self._client = client

    async def _send(self, req: Req[T]) -> T:
        body = await self._client.request(req.method, req.path, json=req.json, params=req.params, headers=req.headers)
        return req.cast(body)

    async def _send_raw(self, method: str, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        return await self._client.request_raw(method, path, params=params)
