"""Saved proxy connections and one-shot tests."""

import json

import pytest

import proxyhat
from proxyhat.types import ProxyConnection, ProxyTestOperation

EXPIRES = "2027-01-15T12:00:00Z"
CONNECTION = {
    "connection_id": "c1",
    "sub_user_uuid": "u1",
    "params": {"connection_type": "mobile"},
    "status": "active",
    "expires_at": EXPIRES,
    "extra": "future field",
}
OPERATION = {"operation_id": "op1", "type": "proxy_test", "connection_id": "c1", "status": "running"}


def test_descriptor_from_connection(client, mock_api):
    payload = {"connection_id": "c1", "connection_expires_at": EXPIRES}
    route = mock_api.post("/proxy-descriptors").respond(200, json={"success": True, "payload": payload})
    descriptor = client.proxy_descriptors.create(connection_id="c1", protocol="socks5")
    assert json.loads(route.calls.last.request.content) == {"connection_id": "c1", "protocol": "socks5"}
    assert descriptor.connection_id == "c1"
    assert descriptor.connection_expires_at == EXPIRES


def test_connections(client, mock_api):
    route = mock_api.get("/connections").respond(200, json={"success": True, "payload": [CONNECTION]})
    mock_api.get("/connections/c1").respond(200, json={"success": True, "payload": CONNECTION})
    revoked = dict(CONNECTION, status="revoked", revoked_at="2026-12-16T12:00:00Z")
    mock_api.delete("/connections/c1").respond(200, json={"success": True, "payload": revoked})

    saved = client.connections.list(status="all")
    assert route.calls.last.request.url.params["status"] == "all"
    assert isinstance(saved, proxyhat.ListResult)
    assert isinstance(saved[0], ProxyConnection)
    assert saved[0].params["connection_type"] == "mobile"
    assert saved[0].raw == CONNECTION
    assert "future field" not in repr(saved[0])
    assert client.connections.get("c1") == saved[0]
    result = client.connections.revoke("c1")
    assert result.status == "revoked"
    assert result.revoked_at == revoked["revoked_at"]


def test_proxy_test_from_descriptor(client, mock_api):
    payload = dict(
        OPERATION,
        status="succeeded",
        target={"protocol": "http", "port": 8080, "location": {"country": "us"}},
        observed={"ip": "192.0.2.1", "country_match": "match", "extra": "future field"},
        session={"mode": "sticky", "ttl_effective_seconds": 600},
        timing={"latency_ms": 123, "attempts": 1},
        usage={"estimated_bytes": 2048, "billable_bytes": None},
        error=None,
        extra=True,
    )
    route = mock_api.post("/proxy-tests").respond(201, json={"success": True, "payload": payload})
    result = client.proxy_tests.create(
        sub_user_uuid="u1", country="us", connection_type="mobile", session_mode="sticky", ttl_seconds=600, mode="full"
    )
    assert json.loads(route.calls.last.request.content) == {
        "sub_user_uuid": "u1",
        "protocol": "http",
        "location": {"country": "us"},
        "connection_type": "mobile",
        "session": {"mode": "sticky", "ttl_seconds": 600},
        "mode": "full",
    }
    assert isinstance(result, ProxyTestOperation)
    assert result.target.location == {"country": "us"}
    assert result.observed.ip == "192.0.2.1"
    assert result.observed.raw["extra"] == "future field"
    assert result.session.ttl_effective_seconds == 600
    assert result.timing.latency_ms == 123
    assert result.usage.estimated_bytes == 2048
    assert result.usage.billable_bytes is None
    assert result.error is None
    assert result.raw == payload
    assert "future field" not in repr(result)


async def test_proxy_test_from_connection(async_client, mock_api):
    payload = dict(OPERATION, status="succeeded", cached=True, age_seconds=20)
    route = mock_api.post("/proxy-tests").respond(200, json={"success": True, "payload": payload})
    body = {
        "connection_id": "c1",
        "mode": "summary",
        "idempotency_key": "test-key",
        "budget": {"max_attempts": 2, "max_payload_bytes": 4096},
    }
    result = await async_client.proxy_tests.create(**body)
    assert json.loads(route.calls.last.request.content) == body
    assert result.cached and result.age_seconds == 20
    assert not result.replayed


def test_proxy_test_replay_and_read_back(client, mock_api):
    mock_api.post("/proxy-tests").respond(200, json={"success": True, "payload": dict(OPERATION, replayed=True)})
    result = client.proxy_tests.create(connection_id="c1", idempotency_key="test-key")
    assert result.replayed and result.timing is None
    failed = dict(OPERATION, status="failed", observed=None, error={"code": "timeout", "message": "No answer"})
    mock_api.get("/proxy-tests/op1").respond(200, json={"success": True, "payload": failed})
    result = client.proxy_tests.get(result.operation_id)
    assert result.observed is None
    assert result.error.code == "timeout"


@pytest.mark.parametrize(
    ("status", "code", "error"),
    [
        (409, "idempotency_conflict", proxyhat.ConflictError),
        (410, "connection_expired", proxyhat.GoneError),
        (410, "connection_revoked", proxyhat.GoneError),
    ],
)
def test_proxy_test_errors(client, mock_api, status, code, error):
    body = {"success": False, "payload": None, "code": code, "errors": ["Failed"], "description": "Failed"}
    mock_api.post("/proxy-tests").respond(status, json=body)
    with pytest.raises(error) as exc:
        client.proxy_tests.create(connection_id="c1", idempotency_key="test-key")
    assert exc.value.code == code


def test_invalid_proxy_targets_and_budget(client, mock_api):
    for create in (client.proxy_descriptors.create, client.proxy_tests.create):
        with pytest.raises(ValueError, match="connection_id"):
            create()
        with pytest.raises(ValueError, match="connection_id"):
            create(connection_id="c1", country="us")
    with pytest.raises(TypeError, match="max_payload_bytes"):
        client.proxy_tests.create(connection_id="c1", budget={"max_payload_bytes": 2048.5})
    assert not mock_api.calls
