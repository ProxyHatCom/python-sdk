"""Reseller API (``/v1/reseller/*``): buy ISP proxies from your prepaid USD balance and resell them.

Apply once with :meth:`ResellerResource.apply`; every other call answers 403 until the
application is approved and API access is on. Lists are paginated (``page``/``per_page``,
max 200) and come back as :class:`~proxyhat.Page`.

Orders and renewals spend money, so they carry an ``Idempotency-Key`` header. The SDK makes
one per call (and reuses it across its own retries); pass ``idempotency_key=`` yourself to
make a retry from *your* code safe as well — the server replays the first result for a
repeated key instead of charging twice.
"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from proxyhat._resource import (
    AsyncResource,
    ListResult,
    Page,
    Req,
    SyncResource,
    compact,
    seg,
    to_dict,
    to_list,
    to_model,
    to_page,
)
from proxyhat.types.reseller import ResellerAccount, ResellerOrder, ResellerPlan, ResellerProxy, ResellerTopUp

if TYPE_CHECKING:
    from proxyhat.async_client import AsyncProxyHat
    from proxyhat.client import ProxyHat

LEDGER_TYPES = ("deposit", "purchase", "renewal", "refund", "adjustment")


def _row(item: dict[str, Any]) -> dict[str, Any]:
    return item


def _paging(page: int | None, per_page: int | None, **filters: Any) -> dict[str, Any]:
    return compact(page=page, per_page=per_page, **filters)


def _idempotency(key: str | None) -> dict[str, str]:
    return {"Idempotency-Key": key or str(uuid.uuid4())}


class ResellerCatalogResource(SyncResource):
    def list(self) -> ListResult[ResellerPlan]:
        """Plans on sale at your price; ``meta`` has ``max_buy_qty`` and ``balance_usd``."""
        return self._send(Req("GET", "/reseller/catalog", to_list(ResellerPlan.from_dict)))

    def get(self, plan_id: str) -> ResellerPlan:
        return self._send(Req("GET", f"/reseller/catalog/{seg(plan_id)}", to_model(ResellerPlan.from_dict)))


class ResellerLedgerResource(SyncResource):
    def list(
        self,
        *,
        type: str | None = None,
        from_: str | None = None,
        to: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> Page[dict[str, Any]]:
        """Balance movements, newest first. ``type`` is one of :data:`LEDGER_TYPES`; dates are ISO strings."""
        params = _paging(page, per_page, type=type, to=to, **compact(**{"from": from_}))
        return self._send(Req("GET", "/reseller/ledger", to_page(_row), params=params))


class ResellerTopUpsResource(SyncResource):
    def create(self, amount_usd: float, *, cryptocurrency_code: str | None = None) -> ResellerTopUp:
        """Open a crypto invoice; pay ``checkout_url`` and the balance is credited when it settles."""
        body = compact(amount_usd=amount_usd, cryptocurrency_code=cryptocurrency_code)
        return self._send(Req("POST", "/reseller/topups", to_model(ResellerTopUp.from_dict), json=body))

    def list(
        self, *, status: str | None = None, page: int | None = None, per_page: int | None = None
    ) -> Page[ResellerTopUp]:
        params = _paging(page, per_page, status=status)
        return self._send(Req("GET", "/reseller/topups", to_page(ResellerTopUp.from_dict), params=params))

    def get(self, id: str) -> ResellerTopUp:
        return self._send(Req("GET", f"/reseller/topups/{seg(id)}", to_model(ResellerTopUp.from_dict)))


class ResellerOrdersResource(SyncResource):
    def quote(self, plan_id: str, *, quantity: int = 1) -> dict[str, Any]:
        """Price an order without buying (unit/total price, your balance, whether it is affordable)."""
        body = {"plan_id": plan_id, "quantity": quantity}
        return self._send(Req("POST", "/reseller/orders/quote", to_dict, json=body))

    def create(
        self,
        plan_id: str,
        *,
        quantity: int = 1,
        external_ref: str | None = None,
        auto_renew: bool | None = None,
        idempotency_key: str | None = None,
    ) -> ResellerOrder:
        """Buy ``quantity`` proxies of ``plan_id``, charged to your balance (402 if it is short)."""
        body = compact(plan_id=plan_id, quantity=quantity, external_ref=external_ref, auto_renew=auto_renew)
        req = Req(
            "POST",
            "/reseller/orders",
            to_model(ResellerOrder.from_dict),
            json=body,
            headers=_idempotency(idempotency_key),
        )
        return self._send(req)

    def list(
        self,
        *,
        status: str | None = None,
        external_ref: str | None = None,
        from_: str | None = None,
        to: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> Page[ResellerOrder]:
        params = _paging(page, per_page, status=status, external_ref=external_ref, to=to, **compact(**{"from": from_}))
        return self._send(Req("GET", "/reseller/orders", to_page(ResellerOrder.from_dict), params=params))

    def get(self, id: str) -> ResellerOrder:
        return self._send(Req("GET", f"/reseller/orders/{seg(id)}", to_model(ResellerOrder.from_dict)))


class ResellerProxiesResource(SyncResource):
    def list(
        self,
        *,
        external_ref: str | None = None,
        country: str | None = None,
        status: str | None = None,
        expiring_within_days: int | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> Page[ResellerProxy]:
        """``status`` is ``"active"`` or ``"expired"``; ``country`` is ISO-2."""
        params = _paging(
            page,
            per_page,
            external_ref=external_ref,
            country=country,
            status=status,
            expiring_within_days=expiring_within_days,
        )
        return self._send(Req("GET", "/reseller/proxies", to_page(ResellerProxy.from_dict), params=params))

    def get(self, id: str) -> ResellerProxy:
        return self._send(Req("GET", f"/reseller/proxies/{seg(id)}", to_model(ResellerProxy.from_dict)))

    def update(
        self,
        id: str,
        *,
        notes: str | None = None,
        external_ref: str | None = None,
        auto_renew: bool | None = None,
    ) -> ResellerProxy:
        body = compact(notes=notes, external_ref=external_ref, auto_renew=auto_renew)
        return self._send(Req("PATCH", f"/reseller/proxies/{seg(id)}", to_model(ResellerProxy.from_dict), json=body))

    def renew(self, id: str, *, idempotency_key: str | None = None) -> ResellerOrder:
        """Extend the proxy by one plan period, charged to your balance. Returns the renewal order."""
        req = Req(
            "POST",
            f"/reseller/proxies/{seg(id)}/renew",
            to_model(ResellerOrder.from_dict),
            headers=_idempotency(idempotency_key),
        )
        return self._send(req)

    def test(self, id: str) -> dict[str, Any]:
        """Live check of each protocol (``protocols_ok`` / ``protocols_total``)."""
        return self._send(Req("POST", f"/reseller/proxies/{seg(id)}/test", to_dict))


class ResellerWebhookResource(SyncResource):
    def get(self) -> dict[str, Any]:
        return self._send(Req("GET", "/reseller/webhook", to_dict))

    def update(self, url: str) -> dict[str, Any]:
        """Set the https:// URL that receives order/proxy/top-up events."""
        return self._send(Req("PUT", "/reseller/webhook", to_dict, json={"url": url}))

    def deliveries(self, *, page: int | None = None, per_page: int | None = None) -> Page[dict[str, Any]]:
        return self._send(Req("GET", "/reseller/webhook/deliveries", to_page(_row), params=_paging(page, per_page)))

    def rotate_secret(self) -> dict[str, Any]:
        """New signing secret: ``{"secret", "configured"}``. It is shown once — store it now."""
        return self._send(Req("POST", "/reseller/webhook/rotate-secret", to_dict))


class ResellerResource(SyncResource):
    def __init__(self, client: ProxyHat) -> None:
        super().__init__(client)
        self.catalog = ResellerCatalogResource(client)
        self.ledger = ResellerLedgerResource(client)
        self.topups = ResellerTopUpsResource(client)
        self.orders = ResellerOrdersResource(client)
        self.proxies = ResellerProxiesResource(client)
        self.webhook = ResellerWebhookResource(client)

    def apply(self, name: str, *, website: str | None = None, expected_volume: str | None = None) -> dict[str, Any]:
        """Apply for a reseller account (works with any API key; repeat calls return the application on file)."""
        body = compact(name=name, website=website, expected_volume=expected_volume)
        return self._send(Req("POST", "/reseller/apply", to_dict, json=body))

    def account(self) -> ResellerAccount:
        """Status, discount and balance; ``api_enabled`` must be true for the other calls."""
        return self._send(Req("GET", "/reseller/account", to_model(ResellerAccount.from_dict)))


# --- async twins: generated by scripts/gen_async.py, do not edit below ---


class AsyncResellerCatalogResource(AsyncResource):
    async def list(self) -> ListResult[ResellerPlan]:
        """Plans on sale at your price; ``meta`` has ``max_buy_qty`` and ``balance_usd``."""
        return await self._send(Req("GET", "/reseller/catalog", to_list(ResellerPlan.from_dict)))

    async def get(self, plan_id: str) -> ResellerPlan:
        return await self._send(Req("GET", f"/reseller/catalog/{seg(plan_id)}", to_model(ResellerPlan.from_dict)))


class AsyncResellerLedgerResource(AsyncResource):
    async def list(
        self,
        *,
        type: str | None = None,
        from_: str | None = None,
        to: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> Page[dict[str, Any]]:
        """Balance movements, newest first. ``type`` is one of :data:`LEDGER_TYPES`; dates are ISO strings."""
        params = _paging(page, per_page, type=type, to=to, **compact(**{"from": from_}))
        return await self._send(Req("GET", "/reseller/ledger", to_page(_row), params=params))


class AsyncResellerTopUpsResource(AsyncResource):
    async def create(self, amount_usd: float, *, cryptocurrency_code: str | None = None) -> ResellerTopUp:
        """Open a crypto invoice; pay ``checkout_url`` and the balance is credited when it settles."""
        body = compact(amount_usd=amount_usd, cryptocurrency_code=cryptocurrency_code)
        return await self._send(Req("POST", "/reseller/topups", to_model(ResellerTopUp.from_dict), json=body))

    async def list(
        self, *, status: str | None = None, page: int | None = None, per_page: int | None = None
    ) -> Page[ResellerTopUp]:
        params = _paging(page, per_page, status=status)
        return await self._send(Req("GET", "/reseller/topups", to_page(ResellerTopUp.from_dict), params=params))

    async def get(self, id: str) -> ResellerTopUp:
        return await self._send(Req("GET", f"/reseller/topups/{seg(id)}", to_model(ResellerTopUp.from_dict)))


class AsyncResellerOrdersResource(AsyncResource):
    async def quote(self, plan_id: str, *, quantity: int = 1) -> dict[str, Any]:
        """Price an order without buying (unit/total price, your balance, whether it is affordable)."""
        body = {"plan_id": plan_id, "quantity": quantity}
        return await self._send(Req("POST", "/reseller/orders/quote", to_dict, json=body))

    async def create(
        self,
        plan_id: str,
        *,
        quantity: int = 1,
        external_ref: str | None = None,
        auto_renew: bool | None = None,
        idempotency_key: str | None = None,
    ) -> ResellerOrder:
        """Buy ``quantity`` proxies of ``plan_id``, charged to your balance (402 if it is short)."""
        body = compact(plan_id=plan_id, quantity=quantity, external_ref=external_ref, auto_renew=auto_renew)
        req = Req(
            "POST",
            "/reseller/orders",
            to_model(ResellerOrder.from_dict),
            json=body,
            headers=_idempotency(idempotency_key),
        )
        return await self._send(req)

    async def list(
        self,
        *,
        status: str | None = None,
        external_ref: str | None = None,
        from_: str | None = None,
        to: str | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> Page[ResellerOrder]:
        params = _paging(page, per_page, status=status, external_ref=external_ref, to=to, **compact(**{"from": from_}))
        return await self._send(Req("GET", "/reseller/orders", to_page(ResellerOrder.from_dict), params=params))

    async def get(self, id: str) -> ResellerOrder:
        return await self._send(Req("GET", f"/reseller/orders/{seg(id)}", to_model(ResellerOrder.from_dict)))


class AsyncResellerProxiesResource(AsyncResource):
    async def list(
        self,
        *,
        external_ref: str | None = None,
        country: str | None = None,
        status: str | None = None,
        expiring_within_days: int | None = None,
        page: int | None = None,
        per_page: int | None = None,
    ) -> Page[ResellerProxy]:
        """``status`` is ``"active"`` or ``"expired"``; ``country`` is ISO-2."""
        params = _paging(
            page,
            per_page,
            external_ref=external_ref,
            country=country,
            status=status,
            expiring_within_days=expiring_within_days,
        )
        return await self._send(Req("GET", "/reseller/proxies", to_page(ResellerProxy.from_dict), params=params))

    async def get(self, id: str) -> ResellerProxy:
        return await self._send(Req("GET", f"/reseller/proxies/{seg(id)}", to_model(ResellerProxy.from_dict)))

    async def update(
        self,
        id: str,
        *,
        notes: str | None = None,
        external_ref: str | None = None,
        auto_renew: bool | None = None,
    ) -> ResellerProxy:
        body = compact(notes=notes, external_ref=external_ref, auto_renew=auto_renew)
        return await self._send(
            Req("PATCH", f"/reseller/proxies/{seg(id)}", to_model(ResellerProxy.from_dict), json=body)
        )

    async def renew(self, id: str, *, idempotency_key: str | None = None) -> ResellerOrder:
        """Extend the proxy by one plan period, charged to your balance. Returns the renewal order."""
        req = Req(
            "POST",
            f"/reseller/proxies/{seg(id)}/renew",
            to_model(ResellerOrder.from_dict),
            headers=_idempotency(idempotency_key),
        )
        return await self._send(req)

    async def test(self, id: str) -> dict[str, Any]:
        """Live check of each protocol (``protocols_ok`` / ``protocols_total``)."""
        return await self._send(Req("POST", f"/reseller/proxies/{seg(id)}/test", to_dict))


class AsyncResellerWebhookResource(AsyncResource):
    async def get(self) -> dict[str, Any]:
        return await self._send(Req("GET", "/reseller/webhook", to_dict))

    async def update(self, url: str) -> dict[str, Any]:
        """Set the https:// URL that receives order/proxy/top-up events."""
        return await self._send(Req("PUT", "/reseller/webhook", to_dict, json={"url": url}))

    async def deliveries(self, *, page: int | None = None, per_page: int | None = None) -> Page[dict[str, Any]]:
        return await self._send(
            Req("GET", "/reseller/webhook/deliveries", to_page(_row), params=_paging(page, per_page))
        )

    async def rotate_secret(self) -> dict[str, Any]:
        """New signing secret: ``{"secret", "configured"}``. It is shown once — store it now."""
        return await self._send(Req("POST", "/reseller/webhook/rotate-secret", to_dict))


class AsyncResellerResource(AsyncResource):
    def __init__(self, client: AsyncProxyHat) -> None:
        super().__init__(client)
        self.catalog = AsyncResellerCatalogResource(client)
        self.ledger = AsyncResellerLedgerResource(client)
        self.topups = AsyncResellerTopUpsResource(client)
        self.orders = AsyncResellerOrdersResource(client)
        self.proxies = AsyncResellerProxiesResource(client)
        self.webhook = AsyncResellerWebhookResource(client)

    async def apply(
        self, name: str, *, website: str | None = None, expected_volume: str | None = None
    ) -> dict[str, Any]:
        """Apply for a reseller account (works with any API key; repeat calls return the application on file)."""
        body = compact(name=name, website=website, expected_volume=expected_volume)
        return await self._send(Req("POST", "/reseller/apply", to_dict, json=body))

    async def account(self) -> ResellerAccount:
        """Status, discount and balance; ``api_enabled`` must be true for the other calls."""
        return await self._send(Req("GET", "/reseller/account", to_model(ResellerAccount.from_dict)))
