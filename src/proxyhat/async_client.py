from __future__ import annotations

import asyncio
from typing import Any

import httpx

from proxyhat._base_client import (
    DEFAULT_BASE_URL,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MAX_RETRY_WAIT,
    DEFAULT_TIMEOUT,
    ClientConfig,
    clean_params,
    make_error,
    parse_body,
    parse_success_body,
)
from proxyhat.connection import ConnectionType, ProxyProtocol, SessionMode, build_connection_url, pick_sub_user
from proxyhat.errors import APIConnectionError
from proxyhat.resources.analytics import AsyncAnalyticsResource
from proxyhat.resources.auth import AsyncAuthResource
from proxyhat.resources.connections import AsyncConnectionsResource
from proxyhat.resources.coupons import AsyncCouponsResource
from proxyhat.resources.geo import AsyncGeoResource
from proxyhat.resources.isp_proxies import AsyncIspProxiesResource
from proxyhat.resources.isp_store import AsyncIspStoreResource
from proxyhat.resources.isp_subscriptions import AsyncIspSubscriptionsResource
from proxyhat.resources.locations import AsyncLocationsResource
from proxyhat.resources.payments import AsyncPaymentsResource
from proxyhat.resources.plans import AsyncPlansResource
from proxyhat.resources.profile import AsyncProfileResource
from proxyhat.resources.proxy_descriptors import AsyncProxyDescriptorsResource
from proxyhat.resources.proxy_presets import AsyncProxyPresetsResource
from proxyhat.resources.proxy_tests import AsyncProxyTestsResource
from proxyhat.resources.reseller import AsyncResellerResource
from proxyhat.resources.sub_user_groups import AsyncSubUserGroupsResource
from proxyhat.resources.sub_users import AsyncSubUsersResource
from proxyhat.resources.subscription import AsyncSubscriptionResource
from proxyhat.resources.tools import AsyncToolsResource


class AsyncProxyHat:
    """Asynchronous client for the ProxyHat API (``https://api.proxyhat.com/v1``).

    ``api_key`` falls back to the ``PROXYHAT_API_KEY`` environment variable.
    Rate-limited (429) calls are retried on any method, honouring ``Retry-After``;
    502/503/504 and connection errors are retried only for GET/PUT/DELETE, never POST.
    ``max_retries=0`` turns retries off.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        *,
        max_retries: int = DEFAULT_MAX_RETRIES,
        max_retry_wait: float = DEFAULT_MAX_RETRY_WAIT,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._config = ClientConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_wait=max_retry_wait,
        )
        self._owns_http = http_client is None
        self._http = http_client or httpx.AsyncClient(timeout=self._config.timeout)

        self.auth = AsyncAuthResource(self)
        self.sub_users = AsyncSubUsersResource(self)
        self.sub_user_groups = AsyncSubUserGroupsResource(self)
        self.locations = AsyncLocationsResource(self)
        self.analytics = AsyncAnalyticsResource(self)
        self.proxy_presets = AsyncProxyPresetsResource(self)
        self.proxy_descriptors = AsyncProxyDescriptorsResource(self)
        self.connections = AsyncConnectionsResource(self)
        self.proxy_tests = AsyncProxyTestsResource(self)
        self.profile = AsyncProfileResource(self)
        self.coupons = AsyncCouponsResource(self)
        self.plans = AsyncPlansResource(self)
        self.payments = AsyncPaymentsResource(self)
        self.subscription = AsyncSubscriptionResource(self)
        self.isp_proxies = AsyncIspProxiesResource(self)
        self.isp_store = AsyncIspStoreResource(self)
        self.isp_subscriptions = AsyncIspSubscriptionsResource(self)
        self.tools = AsyncToolsResource(self)
        self.geo = AsyncGeoResource(self)
        self.reseller = AsyncResellerResource(self)

    @staticmethod
    async def _sleep(seconds: float) -> None:
        await asyncio.sleep(seconds)

    async def connection_url(
        self,
        *,
        sub_user: str | None = None,
        protocol: ProxyProtocol = "http",
        country: str | None = None,
        region: str | None = None,
        city: str | None = None,
        isp: str | None = None,
        connection_type: ConnectionType | None = None,
        ipv4_only: bool = False,
        mode: SessionMode | None = None,
        ttl: str | None = None,
        session_id: str | None = None,
        filter: str | None = None,
        sticky: bool | str | None = None,
    ) -> str:
        """A ready-to-use proxy URL for one of your sub-users (one API call, then offline).

        Uses ``sub_user`` (uuid or name) or the first sub-user that is not suspended and has
        traffic left. Targeting arguments are those of :func:`proxyhat.build_proxy_username`.
        """
        chosen = pick_sub_user(await self.sub_users.list(), sub_user)
        return build_connection_url(
            username=chosen.proxy_username,
            password=chosen.proxy_password or "",
            protocol=protocol,
            country=country,
            region=region,
            city=city,
            isp=isp,
            connection_type=connection_type,
            ipv4_only=ipv4_only,
            mode=mode,
            ttl=ttl,
            session_id=session_id,
            filter=filter,
            sticky=sticky,
        )

    async def _execute(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        method = method.upper()
        url = self._config.build_url(path)
        all_headers = {**self._config.headers, **(headers or {})}
        query = clean_params(params)
        attempt = 0
        while True:
            try:
                response = await self._http.request(
                    method, url, json=json, params=query, headers=all_headers, timeout=self._config.timeout
                )
            except httpx.DecodingError as exc:
                raise APIConnectionError(f"Could not decode the response from {url}: {exc}") from exc
            except httpx.TransportError as exc:
                wait = self._config.connection_retry_wait(method, attempt, json)
                if wait is None:
                    raise APIConnectionError(f"Could not reach {url}: {exc}") from exc
                await self._sleep(wait)
                attempt += 1
                continue
            if response.status_code < 400:
                return response
            error = make_error(response.status_code, parse_body(response), response.headers)
            wait = self._config.retry_wait(method, attempt, error, json)
            if wait is None:
                raise error
            await self._sleep(wait)
            attempt += 1

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """Send a request to ``path`` (relative to ``base_url``) and return the decoded JSON body.

        Raises a :class:`~proxyhat.ProxyHatError` subclass for 4xx/5xx after retries.
        """
        return parse_success_body(await self._execute(method, path, json=json, params=params, headers=headers))

    async def request_raw(self, method: str, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        """Like :meth:`request` but returns the ``httpx.Response`` (binary downloads such as invoices)."""
        return await self._execute(method, path, params=params)

    async def close(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    async def __aenter__(self) -> AsyncProxyHat:
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()
