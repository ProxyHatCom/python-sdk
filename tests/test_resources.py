"""Request bodies and response mapping for the resources with traps."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import proxyhat

ROOT = Path(__file__).resolve().parent.parent


def _body(route):
    return json.loads(route.calls.last.request.content)


def test_none_traffic_limit_is_only_allowed_on_update(client, mock_api):
    with pytest.raises(TypeError, match="traffic_limit"):
        client.sub_users.create(traffic_limit=None, proxy_password="Abc123def")
    assert not mock_api.calls
    route = mock_api.put("/sub-users/u1").respond(200, json={"success": True, "payload": {"uuid": "u1"}})
    client.sub_users.update("u1", traffic_limit=None, name="main")
    assert _body(route) == {"uuid": "u1", "name": "main"}


def test_sub_user_create_sends_bytes(client, mock_api):
    route = mock_api.post("/sub-users").respond(200, json={"success": True, "payload": {"uuid": "u1"}})
    client.sub_users.create(traffic_limit=proxyhat.gb(5), proxy_password="Abc123def", name="scraper")
    assert _body(route) == {"traffic_limit": 5_000_000_000, "proxy_password": "Abc123def", "name": "scraper"}


def test_sub_user_update_and_delete_send_uuid_in_path_and_body(client, mock_api):
    put = mock_api.put("/sub-users/u1").respond(200, json={"success": True, "payload": {"uuid": "u1"}})
    delete = mock_api.delete("/sub-users/u1").respond(200, json={"success": True})
    client.sub_users.update("u1", traffic_limit=0)
    client.sub_users.delete("u1", twofa_code="123456")
    assert _body(put) == {"uuid": "u1", "traffic_limit": 0}
    assert _body(delete) == {"uuid": "u1", "twofa_code": "123456"}


def test_sub_user_get(client, mock_api):
    mock_api.get("/sub-users/u1").respond(
        200, json={"success": True, "payload": {"uuid": "u1", "traffic_limit": 7, "is_traffic_limited": True}}
    )
    sub = client.sub_users.get("u1")
    assert sub.traffic_limit == 7 and sub.remaining_traffic == 7


def test_analytics_is_post_with_int_period(client, mock_api):
    route = mock_api.post("/traffic/period-total").respond(200, json={"total": 10, "previous": 5})
    total = client.analytics.traffic_total(period=2, user="u1", agent="key:7")
    assert _body(route) == {"period": 2, "user": "u1", "agent": "key:7"}
    assert total.total == 10


@pytest.mark.parametrize("bad", [0, 5, "7d"])
def test_analytics_period_validated(client, bad):
    with pytest.raises((ValueError, TypeError)):
        client.analytics.traffic(period=bad)


def test_payments_crypto_needs_coin(client):
    with pytest.raises(ValueError, match="cryptocurrency_code"):
        client.payments.create(gate="crypto", type="regular", plan_id="p1")


def test_payments_list_keeps_money_strings(client, mock_api):
    row = {
        "id": "p1",
        "status": "completed",
        "total_price": "$1,234.56",
        "amount_charged": "$1,232.06",
        "credit_applied": "$2.50",
        "amount_traffic": 5,
    }
    mock_api.get("/payments").respond(200, json={"success": True, "data": [row]})
    (payment,) = client.payments.list()
    assert payment.total_price == "$1,234.56" and payment.amount_traffic == 5


def test_payment_details_and_check(client, mock_api):
    mock_api.get("/payments/p1").respond(
        200,
        json={"success": True, "data": {"gate": "crypto", "status": "created", "pay_address": "T1", "tx_hash": ""}},
    )
    mock_api.get("/payments/p1/check").respond(
        200,
        json={
            "success": True,
            "data": {"gate": "crypto_setype", "status": "completed", "tx_hash": "0xab", "is_first_paid": True},
        },
    )
    details = client.payments.get("p1")
    assert details.pay_address == "T1" and details.tx_hash is None and not details.is_completed
    status = client.payments.check("p1")
    assert status.is_completed and status.gate == "crypto_setype" and status.is_first_paid is True


def test_descriptor_city_needs_region(client):
    with pytest.raises(ValueError, match="region"):
        client.proxy_descriptors.create(sub_user_uuid="u1", country="us", city="dallas")


def test_tools_proxy_check_joins_list(client, mock_api):
    route = mock_api.post("/tools/proxy-check").respond(200, json={"success": True, "data": []})
    client.tools.proxy_check(["1.2.3.4:80", "5.6.7.8:1080"], cf_turnstile_token="t")
    assert _body(route) == {"proxies": "1.2.3.4:80\n5.6.7.8:1080", "cf_turnstile_token": "t"}


def test_locations_use_double_underscore_params(client, mock_api):
    route = mock_api.get("/locations/cities").respond(200, json={"success": True, "data": []})
    client.locations.cities(country_code="US", region_code="CA", limit=5)
    params = dict(route.calls.last.request.url.params)
    assert params == {"country__code": "US", "region__code": "CA", "limit": "5"}


def test_gen_async_is_up_to_date():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "gen_async.py"), "--check"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_api_key_credentials(client, mock_api):
    payload = {"id": 7, "plain_text_token": "secret"}
    create = mock_api.post("/profile/api-keys").respond(200, json=payload)
    regenerate = mock_api.post("/profile/api-keys/7/regenerate").respond(200, json=payload)
    credentials = {"current_password": "password", "twofa_code": "012345"}
    key = client.profile.create_api_key(abilities=["reseller"], **credentials)
    assert _body(create) == {"abilities": ["reseller"], **credentials}
    assert key.plain_text_token == "secret" and "secret" not in repr(key)
    client.profile.regenerate_api_key(key.id, **credentials)
    assert _body(regenerate) == credentials


def test_api_key_omits_unused_credentials(client, mock_api):
    create = mock_api.post("/profile/api-keys").respond(200, json={"id": 7})
    regenerate = mock_api.post("/profile/api-keys/7/regenerate").respond(200, json={"id": 7})
    client.profile.create_api_key(name="ci")
    assert _body(create) == {"name": "ci"}
    client.profile.regenerate_api_key(7, current_password="password")
    assert _body(regenerate) == {"current_password": "password"}


def test_descriptor_sticky_session(client, mock_api):
    payload = {"password": "secret", "url": "socks5h://user:secret@host:1080"}
    route = mock_api.post("/proxy-descriptors").respond(200, json={"success": True, "payload": payload})
    descriptor = client.proxy_descriptors.create(sub_user_uuid="u1", mode="sticky", ttl="30m", filter="filter-high")
    assert _body(route)["session"] == {"mode": "sticky", "ttl": "30m"}
    assert _body(route)["filter"] == "filter-high"
    assert descriptor.url == payload["url"] and "secret" not in repr(descriptor)


def test_expired_isp_proxy(client, mock_api):
    body = {"success": False, "payload": None, "error_code": "proxy_expired"}
    mock_api.post("/isp-proxies/p1/test").respond(200, json=body)
    with pytest.raises(proxyhat.APIError) as exc:
        client.isp_proxies.test("p1")
    assert exc.value.code == "proxy_expired"
    assert exc.value.status_code == 200 and exc.value.body == body


def test_isp_proxy_test_success(client, mock_api):
    body = {"success": True, "payload": {"latency": 42}}
    mock_api.post("/isp-proxies/p1/test").respond(200, json=body)
    assert client.isp_proxies.test("p1") == body["payload"]


def test_topup_payment_url(client, mock_api):
    payload = {"payment_url": "https://example.com/invoice"}
    mock_api.post("/reseller/topups").respond(200, json={"success": True, "payload": payload})
    assert client.reseller.topups.create(10).payment_url == payload["payment_url"]
