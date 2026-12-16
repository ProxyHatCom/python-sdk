import pytest

from proxyhat.types import (
    ISP,
    City,
    Country,
    Cryptocurrency,
    DomainBreakdownItem,
    DomainBreakdownResponse,
    LoginResponse,
    Preferences,
    Region,
    RegisterResponse,
    ResellerProxy,
    SubUser,
    TimeSeriesResponse,
    TotalResponse,
    Zipcode,
)


@pytest.mark.parametrize(
    "model",
    [
        TimeSeriesResponse,
        TotalResponse,
        DomainBreakdownItem,
        DomainBreakdownResponse,
        Country,
        Region,
        City,
        ISP,
        Zipcode,
        Cryptocurrency,
        LoginResponse,
        RegisterResponse,
        Preferences,
    ],
)
def test_raw_preserves_unknown_fields_outside_repr(model):
    data = {"extra": "server-only"}
    obj = model.from_dict(data)
    assert obj.raw is data
    assert "server-only" not in repr(obj)


@pytest.mark.parametrize("model", [Region, City, ISP, Zipcode])
def test_optional_country_code(model):
    assert model(code="a", name="A").country_code is None
    assert model.from_dict({}).country_code is None
    assert model.from_dict({"country_code": "us"}).country_code == "us"


def test_optional_country_availability():
    assert Country.from_dict({}).availability is None
    assert Country.from_dict({"availability": "high"}).availability == "high"


@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (LoginResponse, ["accessToken"]),
        (RegisterResponse, ["accessToken"]),
        (ResellerProxy, ["password", "http_url", "socks5_url"]),
        (SubUser, ["proxy_password"]),
    ],
)
def test_repr_omits_secrets(model, fields):
    obj = model.from_dict(dict.fromkeys(fields, "secret"))
    assert "secret" not in repr(obj)
