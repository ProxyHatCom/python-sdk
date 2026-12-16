import warnings

import pytest

import proxyhat
from proxyhat import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    PaymentRequiredError,
    ProxyHatError,
    ValidationError,
)


def test_401(client, mock_api):
    mock_api.get("/profile/preferences").respond(401, json={"message": "Unauthenticated."})
    with pytest.raises(AuthenticationError) as exc:
        client.profile.get_preferences()
    assert exc.value.message == "Unauthenticated."


def test_422_laravel_shape(client, mock_api):
    mock_api.post("/sub-user-groups").respond(
        422, json={"message": "The name field is required.", "errors": {"name": ["The name field is required."]}}
    )
    with pytest.raises(ValidationError) as exc:
        client.sub_user_groups.create(name="")
    assert exc.value.errors == {"name": ["The name field is required."]}
    assert exc.value.code is None


def test_422_envelope_shape_with_code(client, mock_api):
    mock_api.post("/payments").respond(
        422,
        json={"success": False, "code": "TRAFFIC_PURCHASE_BLOCKED", "message": "Purchases are paused"},
    )
    with pytest.raises(ValidationError) as exc:
        client.payments.create(gate="card", type="regular", plan_id="p1")
    assert exc.value.code == "TRAFFIC_PURCHASE_BLOCKED"
    assert exc.value.message == "Purchases are paused"


def test_403_requires_2fa(client, mock_api):
    mock_api.delete("/sub-users/u1").respond(403, json={"message": "2FA code required", "requires_2fa": True})
    with pytest.raises(ForbiddenError) as exc:
        client.sub_users.delete("u1")
    assert exc.value.requires_2fa is True


def test_reseller_code_value_and_payload(client, mock_api):
    mock_api.post("/reseller/orders").respond(
        402,
        json={
            "success": False,
            "message": "Insufficient balance",
            "errors": {"balance": "insufficient_balance"},
            "payload": {"required": "10.00", "balance": "2.00"},
        },
    )
    with pytest.raises(PaymentRequiredError) as exc:
        client.reseller.orders.create("plan-1")
    assert exc.value.code == "insufficient_balance"
    assert exc.value.payload == {"required": "10.00", "balance": "2.00"}


def test_409_conflict(client, mock_api):
    mock_api.post("/reseller/orders").respond(409, json={"errors": {"plan": "out_of_stock"}})
    with pytest.raises(ConflictError) as exc:
        client.reseller.orders.create("plan-1")
    assert exc.value.code == "out_of_stock"


def test_group_get_not_found(client, mock_api):
    mock_api.get("/sub-user-groups").respond(200, json={"success": True, "payload": [{"id": 1, "name": "a"}]})
    assert client.sub_user_groups.get(1).name == "a"
    with pytest.raises(NotFoundError):
        client.sub_user_groups.get(2)


def test_all_errors_share_base():
    for cls in (AuthenticationError, ForbiddenError, ValidationError, proxyhat.RateLimitError):
        assert issubclass(cls, ProxyHatError)


def test_permission_error_alias_warns():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        alias = proxyhat.PermissionError
        from proxyhat import errors

        alias2 = errors.PermissionError
    assert alias is ForbiddenError and alias2 is ForbiddenError
    assert any(issubclass(w.category, DeprecationWarning) for w in caught)
    with pytest.warns(DeprecationWarning):
        assert proxyhat.PermissionError is not PermissionError  # the builtin is untouched
