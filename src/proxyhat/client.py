from __future__ import annotations

import time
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
from proxyhat.resources.analytics import AnalyticsResource
from proxyhat.resources.auth import AuthResource
from proxyhat.resources.connections import ConnectionsResource
from proxyhat.resources.coupons import CouponsResource
from proxyhat.resources.geo import GeoResource
from proxyhat.resources.isp_proxies import IspProxiesResource
from proxyhat.resources.isp_store import IspStoreResource
from proxyhat.resources.isp_subscriptions import IspSubscriptionsResource
from proxyhat.resources.locations import LocationsResource
from proxyhat.resources.payments import PaymentsResource
from proxyhat.resources.plans import PlansResource
from proxyhat.resources.profile import ProfileResource
from proxyhat.resources.proxy_descriptors import ProxyDescriptorsResource
from proxyhat.resources.proxy_presets import ProxyPresetsResource
from proxyhat.resources.proxy_tests import ProxyTestsResource
from proxyhat.resources.reseller import ResellerResource
from proxyhat.resources.sub_user_groups import SubUserGroupsResource
from proxyhat.resources.sub_users import SubUsersResource
from proxyhat.resources.subscription import SubscriptionResource
from proxyhat.resources.tools import ToolsResource


class ProxyHat:
    """Synchronous client for the ProxyHat API (``https://api.proxyhat.com/v1``).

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
        http_client: httpx.Client | None = None,
    ) -> None:
        self._config = ClientConfig(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            max_retries=max_retries,
            max_retry_wait=max_retry_wait,
        )
        self._owns_http = http_client is None
        self._http = http_client or httpx.Client(timeout=self._config.timeout)

        self.auth = AuthResource(self)
        self.sub_users = SubUsersResource(self)
        self.sub_user_groups = SubUserGroupsResource(self)
        self.locations = LocationsResource(self)
        self.analytics = AnalyticsResource(self)
        self.proxy_presets = ProxyPresetsResource(self)
        self.proxy_descriptors = ProxyDescriptorsResource(self)
        self.connections = ConnectionsResource(self)
        self.proxy_tests = ProxyTestsResource(self)
        self.profile = ProfileResource(self)
        self.coupons = CouponsResource(self)
        self.plans = PlansResource(self)
        self.payments = PaymentsResource(self)
        self.subscription = SubscriptionResource(self)
        self.isp_proxies = IspProxiesResource(self)
        self.isp_store = IspStoreResource(self)
        self.isp_subscriptions = IspSubscriptionsResource(self)
        self.tools = ToolsResource(self)
        self.geo = GeoResource(self)
        self.reseller = ResellerResource(self)

    @staticmethod
    def _sleep(seconds: float) -> None:
        time.sleep(seconds)

    def connection_url(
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
        chosen = pick_sub_user(self.sub_users.list(), sub_user)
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

    def _execute(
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
                response = self._http.request(
                    method, url, json=json, params=query, headers=all_headers, timeout=self._config.timeout
                )
            except httpx.DecodingError as exc:
                raise APIConnectionError(f"Could not decode the response from {url}: {exc}") from exc
            except httpx.TransportError as exc:
                wait = self._config.connection_retry_wait(method, attempt, json)
                if wait is None:
                    raise APIConnectionError(f"Could not reach {url}: {exc}") from exc
                self._sleep(wait)
                attempt += 1
                continue
            if response.status_code < 400:
                return response
            error = make_error(response.status_code, parse_body(response), response.headers)
            wait = self._config.retry_wait(method, attempt, error, json)
            if wait is None:
                raise error
            self._sleep(wait)
            attempt += 1

    def request(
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
        return parse_success_body(self._execute(method, path, json=json, params=params, headers=headers))

    def request_raw(self, method: str, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        """Like :meth:`request` but returns the ``httpx.Response`` (binary downloads such as invoices)."""
        return self._execute(method, path, params=params)

    def close(self) -> None:
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> ProxyHat:
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()
