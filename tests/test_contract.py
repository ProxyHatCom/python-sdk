"""Contract test: every SDK method hits a real route, and every in-scope route has an SDK method.

``fixtures/api-routes.json`` is the backend's public route list (``routes/api.php``, paths
without ``/v1``). Each call below runs against a mock that records the request; the test
asserts method + path match the route the call claims, for the sync and the async client.
Refresh the fixture when the API grows, then add the new method here.
"""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

import httpx
import pytest
import respx

import proxyhat
from proxyhat import AsyncProxyHat, ProxyHat

BASE_URL = "https://api.proxyhat.com/v1"
ROUTES = json.loads((Path(__file__).parent / "fixtures" / "api-routes.json").read_text())["routes"]

# Routes the SDK deliberately does not wrap, with the reason.
SKIPPED = {
    "GET /locations": "landing-page geo catalogue, not an account API",
    "GET /locations/{country}/cities": "landing-page geo catalogue",
    "GET /locations/{country}/isps": "landing-page geo catalogue",
    "GET /locations/{country}/regions": "landing-page geo catalogue",
    "GET /tools/ai-crawler-index": "public landing widget",
    "POST /partner/plan-grants": "partner-only integration, out of scope",
}

PLAN = "11111111-1111-4111-8111-111111111111"
SUB = "22222222-2222-4222-8222-222222222222"

# (route, call). ``c`` is a ProxyHat or AsyncProxyHat; async calls return coroutines.
CALLS = [
    ("POST /auth/login", lambda c: c.auth.login(email="a@b.c", password="Secret123")),
    ("POST /auth/logout", lambda c: c.auth.logout()),
    ("POST /auth/register", lambda c: c.auth.register(email="a@b.c", password="Secret123")),
    ("GET /auth/user", lambda c: c.auth.user()),
    ("POST /coupon/apply", lambda c: c.coupons.apply("SAVE10")),
    ("POST /coupon/redeem", lambda c: c.coupons.redeem("GIFT")),
    ("POST /coupon/validate", lambda c: c.coupons.validate("SAVE10")),
    ("POST /traffic", lambda c: c.analytics.traffic(period=2)),
    ("POST /traffic/period-total", lambda c: c.analytics.traffic_total(period=2)),
    ("POST /requests", lambda c: c.analytics.requests(period=3)),
    ("POST /requests/period-total", lambda c: c.analytics.requests_total(period=4)),
    ("POST /domain-breakdown", lambda c: c.analytics.domain_breakdown(period=1, limit=50)),
    ("GET /geo/facts", lambda c: c.geo.facts("US")),
    ("GET /geo/facts/summary", lambda c: c.geo.summary()),
    ("GET /isp-proxies", lambda c: c.isp_proxies.list()),
    ("GET /isp-proxies/history", lambda c: c.isp_proxies.history()),
    ("GET /isp-proxies/{id}", lambda c: c.isp_proxies.get("p1")),
    ("PATCH /isp-proxies/{id}", lambda c: c.isp_proxies.update_notes("p1", "office")),
    ("POST /isp-proxies/{id}/test", lambda c: c.isp_proxies.test("p1")),
    ("GET /isp-store/catalog", lambda c: c.isp_store.catalog()),
    ("POST /isp-store/tariff-request", lambda c: c.isp_store.tariff_request(PLAN)),
    ("POST /isp-subscriptions/{id}/cancel", lambda c: c.isp_subscriptions.cancel("s1")),
    ("GET /locations/countries", lambda c: c.locations.countries(name="ger")),
    ("GET /locations/regions", lambda c: c.locations.regions(country_code="US")),
    ("GET /locations/cities", lambda c: c.locations.cities(region_code="CA")),
    ("GET /locations/isps", lambda c: c.locations.isps(country_code="US")),
    ("GET /locations/zipcodes", lambda c: c.locations.zipcodes(country_code="US")),
    ("GET /payments", lambda c: c.payments.list()),
    ("POST /payments", lambda c: c.payments.create(gate="card", type="regular", plan_id=PLAN)),
    ("GET /payments/cryptocurrencies", lambda c: c.payments.cryptocurrencies(gate="crypto")),
    ("GET /payments/geo", lambda c: c.payments.geo()),
    ("GET /payments/{payment}", lambda c: c.payments.get("pay1")),
    ("GET /payments/{payment}/check", lambda c: c.payments.check("pay1")),
    ("GET /payments/{payment}/invoice", lambda c: c.payments.invoice("pay1")),
    ("GET /plans/isp/{id}", lambda c: c.plans.isp(PLAN)),
    ("GET /plans/regular/{name}", lambda c: c.plans.get_regular("10gb")),
    ("GET /plans/subscription/{name}", lambda c: c.plans.get_subscription("starter")),
    ("GET /pricing/regular", lambda c: c.plans.pricing_regular()),
    ("GET /pricing/subscriptions", lambda c: c.plans.pricing_subscriptions(period="annual")),
    ("GET /regular-options", lambda c: c.plans.regular_options()),
    ("GET /regular-options", lambda c: c.plans.list_regular()),
    ("GET /subscription-plans", lambda c: c.plans.subscription_plans(period="monthly")),
    ("GET /subscription-plans", lambda c: c.plans.list_subscriptions()),
    ("GET /profile/api-keys", lambda c: c.profile.list_api_keys()),
    ("POST /profile/api-keys", lambda c: c.profile.create_api_key(name="ci", current_password="x")),
    ("DELETE /profile/api-keys/{id}", lambda c: c.profile.delete_api_key(7)),
    ("POST /profile/api-keys/{id}/regenerate", lambda c: c.profile.regenerate_api_key(7)),
    ("GET /profile/preferences", lambda c: c.profile.get_preferences()),
    ("PUT /profile/preferences", lambda c: c.profile.update_preferences(language="en")),
    ("GET /connections", lambda c: c.connections.list()),
    ("GET /connections/{id}", lambda c: c.connections.get(SUB)),
    ("DELETE /connections/{id}", lambda c: c.connections.revoke(SUB)),
    ("POST /proxy-tests", lambda c: c.proxy_tests.create(connection_id=SUB)),
    ("GET /proxy-tests/{id}", lambda c: c.proxy_tests.get(SUB)),
    ("POST /proxy-descriptors", lambda c: c.proxy_descriptors.create(sub_user_uuid=SUB, country="us")),
    ("GET /proxy-presets", lambda c: c.proxy_presets.list()),
    ("GET /proxy-presets", lambda c: c.proxy_presets.get("1")),
    ("POST /proxy-presets", lambda c: c.proxy_presets.create(name="x", data={"form": {}, "location": {}})),
    ("PUT /proxy-presets/{proxy_preset}", lambda c: c.proxy_presets.update("1", name="y")),
    ("DELETE /proxy-presets/{proxy_preset}", lambda c: c.proxy_presets.delete("1")),
    ("GET /sub-user-groups", lambda c: c.sub_user_groups.list()),
    ("GET /sub-user-groups", lambda c: c.sub_user_groups.get("1")),
    ("POST /sub-user-groups", lambda c: c.sub_user_groups.create(name="team")),
    ("PUT /sub-user-groups/{sub_user_group}", lambda c: c.sub_user_groups.update("1", name="t2")),
    ("DELETE /sub-user-groups/{sub_user_group}", lambda c: c.sub_user_groups.delete("1")),
    ("GET /sub-users", lambda c: c.sub_users.list()),
    ("GET /sub-users/{sub_user}", lambda c: c.sub_users.get(SUB)),
    ("POST /sub-users", lambda c: c.sub_users.create(proxy_password="Abc123def", traffic_limit=proxyhat.gb(1))),
    ("PUT /sub-users/{sub_user}", lambda c: c.sub_users.update(SUB, name="n")),
    ("DELETE /sub-users/{sub_user}", lambda c: c.sub_users.delete(SUB)),
    ("POST /sub-users/reset-usage", lambda c: c.sub_users.reset_usage([SUB])),
    ("POST /sub-users/bulk-delete", lambda c: c.sub_users.bulk_delete([SUB])),
    ("POST /sub-users/bulk-move-to-group", lambda c: c.sub_users.bulk_move_to_group([SUB], "1")),
    ("POST /subscription/cancel", lambda c: c.subscription.cancel()),
    ("POST /subscription/billing-portal", lambda c: c.subscription.billing_portal()),
    ("GET /tools/ip-info", lambda c: c.tools.ip_info("8.8.8.8")),
    ("POST /tools/proxy-check", lambda c: c.tools.proxy_check(["1.2.3.4:8080"])),
    ("POST /reseller/apply", lambda c: c.reseller.apply("Acme")),
    ("GET /reseller/account", lambda c: c.reseller.account()),
    ("GET /reseller/catalog", lambda c: c.reseller.catalog.list()),
    ("GET /reseller/catalog/{plan}", lambda c: c.reseller.catalog.get(PLAN)),
    ("GET /reseller/ledger", lambda c: c.reseller.ledger.list(type="deposit")),
    ("POST /reseller/topups", lambda c: c.reseller.topups.create(50)),
    ("GET /reseller/topups", lambda c: c.reseller.topups.list()),
    ("GET /reseller/topups/{topup}", lambda c: c.reseller.topups.get("t1")),
    ("POST /reseller/orders/quote", lambda c: c.reseller.orders.quote(PLAN, quantity=2)),
    ("POST /reseller/orders", lambda c: c.reseller.orders.create(PLAN)),
    ("GET /reseller/orders", lambda c: c.reseller.orders.list(status="completed")),
    ("GET /reseller/orders/{order}", lambda c: c.reseller.orders.get("o1")),
    ("GET /reseller/proxies", lambda c: c.reseller.proxies.list(country="US")),
    ("GET /reseller/proxies/{proxy}", lambda c: c.reseller.proxies.get("x1")),
    ("PATCH /reseller/proxies/{proxy}", lambda c: c.reseller.proxies.update("x1", notes="n")),
    ("POST /reseller/proxies/{proxy}/renew", lambda c: c.reseller.proxies.renew("x1")),
    ("POST /reseller/proxies/{proxy}/test", lambda c: c.reseller.proxies.test("x1")),
    ("GET /reseller/webhook", lambda c: c.reseller.webhook.get()),
    ("PUT /reseller/webhook", lambda c: c.reseller.webhook.update("https://example.com/hook")),
    ("GET /reseller/webhook/deliveries", lambda c: c.reseller.webhook.deliveries()),
    ("POST /reseller/webhook/rotate-secret", lambda c: c.reseller.webhook.rotate_secret()),
]

# A body every cast can digest; list+filter lookups (groups, presets) find id "1".
GENERIC = {"success": True, "payload": [{"id": "1", "name": "x"}], "errors": None, "description": ""}


def _key(route: dict) -> str:
    return f"{route['method']} {route['path']}"


def _pattern(path: str) -> re.Pattern[str]:
    return re.compile("^" + re.sub(r"\\\{[^}]+\\\}", "[^/]+", re.escape(path)) + "$")


ROUTE_KEYS = {_key(r) for r in ROUTES}


def _recorded(router: respx.Router) -> tuple[str, str]:
    assert router.calls, "the method sent no request"
    request = router.calls.last.request
    return request.method, request.url.path.removeprefix("/v1")


def _assert_matches(route: str, method: str, path: str) -> None:
    want_method, want_path = route.split(" ", 1)
    assert method == want_method, f"{route}: sent {method} {path}"
    assert _pattern(want_path).match(path), f"{route}: sent {method} {path}"


def test_fixture_is_the_public_route_list():
    assert len(ROUTES) == 103
    assert all(not r["path"].startswith("/v1") for r in ROUTES)


def test_every_call_names_a_real_route():
    unknown = sorted({route for route, _ in CALLS} - ROUTE_KEYS)
    assert not unknown, f"calls reference routes that do not exist: {unknown}"


def test_every_route_is_covered_or_skipped_on_purpose():
    covered = {route for route, _ in CALLS}
    actions = {}
    for r in ROUTES:
        actions.setdefault(r["action"], set()).add(_key(r))
    missing = []
    for key in sorted(ROUTE_KEYS - covered - set(SKIPPED)):
        # PATCH twins of a PUT route share the handler; the SDK sends PUT.
        twins = actions[next(r["action"] for r in ROUTES if _key(r) == key)]
        if key.startswith("PATCH ") and any(t in covered for t in twins if t != key):
            continue
        missing.append(key)
    assert not missing, f"routes with no SDK method: {missing}"
    assert set(SKIPPED) <= ROUTE_KEYS, "SKIPPED lists a route that no longer exists"


@pytest.mark.parametrize(("route", "call"), CALLS, ids=[f"{r}#{i}" for i, (r, _) in enumerate(CALLS)])
def test_sync_call_hits_its_route(route, call, sleeps):
    with respx.mock(base_url=BASE_URL) as router:
        router.route().mock(return_value=httpx.Response(200, json=GENERIC))
        with ProxyHat(api_key="ph_test", base_url=BASE_URL) as client:
            call(client)
        _assert_matches(route, *_recorded(router))


@pytest.mark.parametrize(("route", "call"), CALLS, ids=[f"{r}#{i}" for i, (r, _) in enumerate(CALLS)])
async def test_async_call_hits_its_route(route, call, async_sleeps):
    with respx.mock(base_url=BASE_URL) as router:
        router.route().mock(return_value=httpx.Response(200, json=GENERIC))
        async with AsyncProxyHat(api_key="ph_test", base_url=BASE_URL) as client:
            result = call(client)
            assert inspect.isawaitable(result), f"{route}: async method is not awaitable"
            await result
        _assert_matches(route, *_recorded(router))


def _public_methods(obj, prefix=""):
    for name in dir(obj):
        if name.startswith("_"):
            continue
        attr = getattr(obj, name)
        if inspect.ismethod(attr):
            yield f"{prefix}{name}"
        elif type(attr).__name__.endswith("Resource"):
            yield from _public_methods(attr, f"{prefix}{name}.")


def test_every_public_method_is_in_the_contract():
    client = ProxyHat(api_key="ph_test", base_url=BASE_URL)
    resources = [n for n in dir(client) if type(getattr(client, n)).__name__.endswith("Resource")]
    methods = {m for n in resources for m in _public_methods(getattr(client, n), f"{n}.")}
    src = inspect.getsource(inspect.getmodule(test_every_public_method_is_in_the_contract))
    untested = sorted(m for m in methods if f"c.{m}(" not in src)
    assert not untested, f"add these to CALLS: {untested}"


def test_async_client_has_the_same_surface():
    sync = ProxyHat(api_key="ph_test", base_url=BASE_URL)
    aio = AsyncProxyHat(api_key="ph_test", base_url=BASE_URL)
    resources = [n for n in dir(sync) if type(getattr(sync, n)).__name__.endswith("Resource")]
    for name in resources:
        assert set(_public_methods(getattr(sync, name))) == set(_public_methods(getattr(aio, name))), name
