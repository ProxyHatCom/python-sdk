import pytest

import proxyhat
from proxyhat import build_connection_url, build_proxy_username
from proxyhat.connection import pick_sub_user
from proxyhat.types import SubUser

# --- units ---


def test_gb_is_decimal():
    assert proxyhat.gb(1) == 1_000_000_000
    assert proxyhat.gb(0.5) == 500_000_000
    assert proxyhat.GB == 10**9 and proxyhat.MB == 10**6


@pytest.mark.parametrize("bad", ["5GB", None, True])
def test_gb_rejects_non_numbers(bad):
    with pytest.raises(TypeError):
        proxyhat.gb(bad)


def test_gb_rejects_negative():
    with pytest.raises(ValueError):
        proxyhat.gb(-1)


def test_traffic_limit_string_fails_before_the_request(client):
    with pytest.raises(TypeError, match="byte count"):
        client.sub_users.create(traffic_limit="5GB", proxy_password="Abc123def")


# --- username grammar ---


def test_plain_username_has_country_any_and_no_filter():
    # -country- is always emitted (gateway grammar); no -filter- is added: the gateway default applies.
    assert build_proxy_username("user-1") == "user-1-country-any"


def test_full_grammar_order():
    name = build_proxy_username(
        "u",
        country="us",
        region="california",
        city="los_angeles",
        isp="att",
        connection_type="mobile",
        ipv4_only=True,
        session_id="abcdef12",
        ttl="30m",
        filter="high",
    )
    assert name == (
        "u-country-us-region-california-city-los_angeles-isp-att-type-mobile-ipv4-true-sid-abcdef12-ttl-30m-filter-high"
    )


def test_city_without_region_is_an_error():
    with pytest.raises(ValueError, match="region"):
        build_proxy_username("u", country="us", city="dallas")


def test_any_means_unset():
    assert build_proxy_username("u", country="any") == "u-country-any"
    assert build_proxy_username("u", country="any", region="any") == "u-country-any"


def test_bad_filter_and_sid_and_ttl():
    with pytest.raises(ValueError):
        build_proxy_username("u", filter="ultra")
    with pytest.raises(ValueError):
        build_proxy_username("u", session_id="xyz")
    with pytest.raises(ValueError):
        build_proxy_username("u", ttl="soon")


def test_socks5_uses_socks5h_and_1080():
    url = build_connection_url(username="u", password="p@ss", protocol="socks5", country="de")
    assert url == "socks5h://u-country-de:p%40ss@gate.proxyhat.com:1080"


def test_http_default_port():
    assert build_connection_url(username="u", password="p") == "http://u-country-any:p@gate.proxyhat.com:8080"


# --- sub-user choice ---


def _sub(**kw):
    data = {
        "uuid": "u1",
        "name": "main",
        "proxy_username": "user-1",
        "proxy_password": "pw",
        "lifecycle_status": "active",
        "is_traffic_limited": False,
        "used_traffic": 0,
        "traffic_limit": 0,
    }
    data.update(kw)
    return SubUser.from_dict(data)


def test_pick_first_usable():
    users = [_sub(uuid="a", suspended_at="2026-01-01"), _sub(uuid="b", provisioning=True), _sub(uuid="c")]
    assert pick_sub_user(users).uuid == "c"


@pytest.mark.parametrize("username", [None, "", "   "])
def test_missing_username_is_unusable(username):
    users = [_sub(proxy_username=username), _sub(uuid="u2")]
    assert pick_sub_user(users).uuid == "u2"
    with pytest.raises(ValueError, match="proxy username"):
        pick_sub_user(users, "u1")


def test_limited_with_zero_limit_is_cut_off():
    with pytest.raises(ValueError, match="No usable"):
        pick_sub_user([_sub(is_traffic_limited=True, traffic_limit=0)])


@pytest.mark.parametrize(
    "kw,reason",
    [
        ({"suspended_at": "2026-01-01"}, "suspended"),
        ({"lifecycle_status": "deleting"}, "deleting"),
        ({"provisioning": True}, "provisioned"),
        ({"is_traffic_limited": True, "traffic_limit": 0}, "cut off"),
        ({"is_traffic_limited": True, "traffic_limit": 10, "used_traffic": 10}, "used all"),
        ({"proxy_password": None}, "password"),
    ],
)
def test_explicit_choice_is_validated(kw, reason):
    with pytest.raises(ValueError, match=reason):
        pick_sub_user([_sub(**kw)], "u1")


def test_explicit_choice_by_name_ok():
    assert pick_sub_user([_sub(is_traffic_limited=True, traffic_limit=10, used_traffic=3)], "main").uuid == "u1"


def test_explicit_choice_unknown():
    with pytest.raises(ValueError, match="No sub-user matched"):
        pick_sub_user([_sub()], "nope")


def test_connection_url_from_client(client, mock_api):
    mock_api.get("/sub-users").respond(200, json=[_sub().raw])
    url = client.connection_url(protocol="socks5", country="us", region="texas", city="dallas")
    assert url == "socks5h://user-1-country-us-region-texas-city-dallas:pw@gate.proxyhat.com:1080"


@pytest.mark.parametrize(
    "target", [{"country": "us-isp-x"}, {"region": "a/b"}, {"region": "ca", "city": "new-york"}, {"isp": "ü"}]
)
def test_invalid_targeting_codes(target):
    with pytest.raises(ValueError, match="targeting code"):
        build_proxy_username("u", **target)


def test_spaces_in_targeting_codes_become_underscores():
    assert "-city-new_york" in build_proxy_username("u", country="us", region="ny", city=" New York ")


@pytest.mark.parametrize("ttl", ["0s", "0h00m0s", "0", 0])
def test_zero_ttl(ttl):
    with pytest.raises(ValueError, match="ttl"):
        build_proxy_username("u", ttl=ttl)


def test_httpx_accepts_socks5h_url():
    import httpx

    url = build_connection_url(username="u", password="p", protocol="socks5")
    assert httpx.Proxy(url).url.scheme == "socks5h"
