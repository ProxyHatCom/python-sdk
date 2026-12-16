"""Transport rules: headers, retries, Retry-After, 2xx body decoding, path escaping."""

import httpx
import pytest

import proxyhat
from proxyhat import (
    APIConnectionError,
    APIError,
    InvalidResponseError,
    ProxyHat,
    RateLimitError,
)
from tests.conftest import BASE_URL

SUB_USER = {"uuid": "u1", "proxy_username": "user-1", "lifecycle_status": "active"}


def test_headers_bearer_and_user_agent(client, mock_api):
    route = mock_api.get("/profile/preferences").respond(200, json={"success": True, "payload": {}})
    client.profile.get_preferences()
    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer ph_test_key"
    assert request.headers["user-agent"] == f"proxyhat-python/{proxyhat.__version__}"
    assert request.headers["accept"] == "application/json"


def test_api_key_from_env(monkeypatch, mock_api):
    monkeypatch.setenv("PROXYHAT_API_KEY", "ph_env_key")
    route = mock_api.get("/profile/preferences").respond(200, json={"success": True, "payload": {}})
    with ProxyHat(base_url=BASE_URL) as c:
        c.profile.get_preferences()
    assert route.calls.last.request.headers["authorization"] == "Bearer ph_env_key"


def test_get_503_is_retried(client, mock_api, sleeps):
    route = mock_api.get("/sub-users").mock(side_effect=[httpx.Response(503), httpx.Response(200, json=[SUB_USER])])
    users = client.sub_users.list()
    assert [u.uuid for u in users] == ["u1"]
    assert route.call_count == 2
    assert len(sleeps.calls) == 1


def test_post_5xx_is_not_retried(client, mock_api, sleeps):
    route = mock_api.post("/payments").respond(503, json={"message": "down"})
    with pytest.raises(APIError) as exc:
        client.payments.create(gate="card", type="regular", plan_id="p1")
    assert exc.value.status_code == 503
    assert route.call_count == 1
    assert sleeps.calls == []


def test_post_connection_error_is_not_retried(client, mock_api, sleeps):
    route = mock_api.post("/sub-users").mock(side_effect=httpx.ConnectError("boom"))
    with pytest.raises(APIConnectionError):
        client.sub_users.create(traffic_limit=proxyhat.gb(1), proxy_password="Abc123def")
    assert route.call_count == 1
    assert sleeps.calls == []


def test_get_connection_error_is_retried(client, mock_api, sleeps):
    route = mock_api.get("/sub-users").mock(
        side_effect=[httpx.ConnectError("boom"), httpx.Response(200, json=[SUB_USER])]
    )
    assert len(client.sub_users.list()) == 1
    assert route.call_count == 2


def test_connection_backoff_over_cap_raises_at_once(mock_api, sleeps):
    route = mock_api.get("/sub-users").mock(side_effect=httpx.ConnectError("boom"))
    with ProxyHat(api_key="ph_test_key", max_retry_wait=0.1) as client, pytest.raises(APIConnectionError):
        client.sub_users.list()
    assert route.call_count == 1
    assert sleeps.calls == []


async def test_async_connection_backoff_over_cap_raises_at_once(mock_api, async_sleeps):
    route = mock_api.get("/sub-users").mock(side_effect=httpx.ConnectError("boom"))
    async with proxyhat.AsyncProxyHat(api_key="ph_test_key", max_retry_wait=0.1) as client:
        with pytest.raises(APIConnectionError):
            await client.sub_users.list()
    assert route.call_count == 1
    assert async_sleeps.calls == []


def test_429_on_post_is_retried_with_retry_after(client, mock_api, sleeps):
    route = mock_api.post("/payments").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "3"}, json={"message": "slow down"}),
            httpx.Response(200, json={"success": True, "payment_id": "p", "checkout_url": "https://x"}),
        ]
    )
    result = client.payments.create(gate="card", type="regular", plan_id="p1")
    assert result.payment_id == "p"
    assert route.call_count == 2
    assert sleeps.calls == [3.0]


def test_retry_after_over_cap_raises_at_once(client, mock_api, sleeps):
    route = mock_api.get("/sub-users").respond(429, headers={"Retry-After": "120"}, json={"message": "later"})
    with pytest.raises(RateLimitError) as exc:
        client.sub_users.list()
    assert exc.value.retry_after == 120
    assert route.call_count == 1
    assert sleeps.calls == []


def test_retries_give_up_after_max(client, mock_api, sleeps):
    route = mock_api.get("/sub-users").respond(503)
    with pytest.raises(APIError):
        client.sub_users.list()
    assert route.call_count == 3  # 1 + DEFAULT_MAX_RETRIES (2)
    assert len(sleeps.calls) == 2


def test_max_retries_zero_disables(mock_api, sleeps):
    route = mock_api.get("/sub-users").respond(503)
    with ProxyHat(api_key="k", base_url=BASE_URL, max_retries=0) as c, pytest.raises(APIError):
        c.sub_users.list()
    assert route.call_count == 1
    assert sleeps.calls == []


def test_twofa_lockout_429_is_not_retried(client, mock_api, sleeps):
    route = mock_api.delete("/sub-users/u1").respond(
        429, json={"message": "Too many attempts", "errors": {"twofa_code": ["Too many attempts"]}}
    )
    with pytest.raises(RateLimitError):
        client.sub_users.delete("u1", twofa_code="000000")
    assert route.call_count == 1


def test_reseller_idempotency_key_is_reused_across_retry(client, mock_api, sleeps):
    order = {"success": True, "payload": {"id": "o1", "status": "completed"}}
    route = mock_api.post("/reseller/orders").mock(
        side_effect=[httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(201, json=order)]
    )
    client.reseller.orders.create("plan-1", quantity=2)
    keys = [call.request.headers["idempotency-key"] for call in route.calls]
    assert len(keys) == 2 and keys[0] == keys[1] and keys[0]


def test_reseller_explicit_idempotency_key(client, mock_api):
    route = mock_api.post("/reseller/proxies/7/renew").respond(200, json={"success": True, "payload": {"id": "o"}})
    client.reseller.proxies.renew(7, idempotency_key="my-key")
    assert route.calls.last.request.headers["idempotency-key"] == "my-key"


@pytest.mark.parametrize(
    "body,ctype",
    [(b"<html>gateway</html>", "text/html"), (b'{"broken": ', "application/json")],
)
def test_invalid_2xx_body_raises(client, mock_api, body, ctype):
    mock_api.get("/sub-users").respond(200, content=body, headers={"content-type": ctype})
    with pytest.raises(InvalidResponseError) as exc:
        client.sub_users.list()
    assert exc.value.status_code == 200


def test_invalid_2xx_body_on_post_is_not_retried(client, mock_api, sleeps):
    route = mock_api.post("/payments").respond(200, content=b"oops", headers={"content-type": "text/plain"})
    with pytest.raises(InvalidResponseError):
        client.payments.create(gate="card", type="regular", plan_id="p1")
    assert route.call_count == 1


def test_empty_2xx_body_is_none(client, mock_api):
    mock_api.delete("/proxy-presets/5").respond(204)
    assert client.proxy_presets.delete(5) is None


def test_path_params_are_escaped(client, mock_api):
    other = mock_api.delete("/profile/api-keys/1").respond(200, json={"success": True})
    route = mock_api.get(url__regex=r".*/sub-users/[^/]+$").respond(200, json={"success": True, "payload": SUB_USER})
    client.sub_users.get("../profile/api-keys/1")
    assert not other.called
    assert route.calls.last.request.url.raw_path == b"/v1/sub-users/..%2Fprofile%2Fapi-keys%2F1"


@pytest.mark.parametrize("bad", ["", ".", ".."])
def test_dot_segments_rejected(client, bad):
    with pytest.raises(ValueError):
        client.sub_users.get(bad)


async def test_async_post_5xx_is_not_retried(async_client, mock_api, async_sleeps):
    route = mock_api.post("/payments").respond(502)
    with pytest.raises(APIError):
        await async_client.payments.create(gate="card", type="regular", plan_id="p1")
    assert route.call_count == 1
    assert async_sleeps.calls == []


async def test_async_get_503_is_retried(async_client, mock_api, async_sleeps):
    route = mock_api.get("/sub-users").mock(side_effect=[httpx.Response(504), httpx.Response(200, json=[SUB_USER])])
    assert len(await async_client.sub_users.list()) == 1
    assert route.call_count == 2
    assert len(async_sleeps.calls) == 1


async def test_async_invalid_body_raises(async_client, mock_api):
    mock_api.get("/sub-users").respond(200, content=b"<html>", headers={"content-type": "text/html"})
    with pytest.raises(InvalidResponseError):
        await async_client.sub_users.list()


@pytest.mark.parametrize(("status", "error"), [(429, RateLimitError), (503, APIError)])
def test_put_with_twofa_code_is_never_retried(client, mock_api, sleeps, status, error):
    route = mock_api.put("/sub-users/u1").respond(status, headers={"Retry-After": "0"})
    with pytest.raises(error):
        client.sub_users.update("u1", name="new", twofa_code="123456")
    assert route.call_count == 1
    assert sleeps.calls == []


async def test_twofa_code_is_not_replayed_on_connection_error(async_client, mock_api, async_sleeps):
    route = mock_api.put("/sub-users/u1").mock(side_effect=httpx.ConnectError("dropped"))
    with pytest.raises(APIConnectionError):
        await async_client.sub_users.update("u1", name="new", twofa_code="123456")
    assert route.call_count == 1
    assert async_sleeps.calls == []
