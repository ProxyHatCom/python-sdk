import sys

import httpx
import pytest

from examples import reseller_order
from proxyhat import APIConnectionError


@pytest.mark.parametrize("key", [None, "", "  "])
def test_purchase_requires_order_key(monkeypatch, mock_api, key):
    monkeypatch.delenv("ORDER_KEY", raising=False)
    if key is not None:
        monkeypatch.setenv("ORDER_KEY", key)
    with pytest.raises(SystemExit, match="ORDER_KEY"):
        reseller_order.main()
    assert not mock_api.calls


def test_purchase_reuses_order_key_after_timeout(monkeypatch, mock_api):
    monkeypatch.setenv("PROXYHAT_API_KEY", "ph_test_key")
    monkeypatch.setenv("ORDER_KEY", "purchase-42")
    monkeypatch.setattr(sys, "argv", ["reseller_order.py", "us", "2"])
    mock_api.get("/reseller/account").respond(200, json={"success": True, "payload": {}})
    plan = {"id": "p1", "country_code": "US", "available": True}
    mock_api.get("/reseller/catalog").respond(200, json={"success": True, "payload": [plan]})
    mock_api.post("/reseller/orders/quote").respond(200, json={"success": True, "payload": {}})
    order = {"success": True, "payload": {"id": "o1", "status": "fulfilled"}}
    route = mock_api.post("/reseller/orders").mock(
        side_effect=[httpx.ReadTimeout("response lost"), httpx.Response(201, json=order)]
    )
    with pytest.raises(APIConnectionError):
        reseller_order.main()
    reseller_order.main()
    assert [call.request.headers["Idempotency-Key"] for call in route.calls] == ["purchase-42", "purchase-42"]
