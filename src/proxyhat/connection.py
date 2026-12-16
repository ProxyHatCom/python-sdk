"""ProxyHat gateway connection helpers (offline, no network).

The API manages your account; these helpers turn a sub-user's ``proxy_username`` /
``proxy_password`` into a proxy URL by appending targeting tokens to the username,
in the gateway's fixed order::

    <base>-country-<iso|any>[-region-<r>][-city-<c>][-isp-<i>][-type-mobile][-ipv4-true]
          [-sid-<hex>][-ttl-<dur>][-filter-<tier>][-norotate-true]

Defaults differ from the server-side builder on purpose and are documented here:

* **filter** — no ``-filter-`` token unless you pass one. ``POST /proxy-descriptors``
  adds ``filter-medium`` by default; this helper does not, so the gateway's own pool
  (unfiltered) is used. Pass ``filter="medium"`` to match the server.
* **protocol** — ``"http"`` (port 8080). ``"socks5"`` uses port 1080 and the
  ``socks5h://`` scheme so DNS is resolved by the proxy, not locally.

See https://docs.proxyhat.com/connecting for the grammar.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Iterable
from typing import TYPE_CHECKING, Literal
from urllib.parse import quote

if TYPE_CHECKING:
    from proxyhat.types.sub_user import SubUser

PROXYHAT_GATEWAY = "gate.proxyhat.com"
PROXYHAT_PORT_HTTP = 8080
PROXYHAT_PORT_SOCKS5 = 1080

ProxyProtocol = Literal["http", "socks5"]
SessionMode = Literal["rotating", "sticky", "norotate"]
ConnectionType = Literal["residential", "mobile"]

FILTER_TIERS = ("high", "high-speed-fast", "medium", "medium-speed-fast")
DEFAULT_STICKY_TTL = "30m"

_SID = re.compile(r"^[0-9a-fA-F]{8,32}$")
_TTL = re.compile(r"^(?=\d)(\d+h)?(\d+m)?(\d+s)?$")


def _slug(value: str) -> str:
    code = "_".join(value.strip().lower().split())
    if not re.fullmatch(r"[a-z0-9_]+", code):
        raise ValueError(f"Invalid targeting code {value!r}: use letters a-z, digits and underscores")
    return code


def _is_set(value: str | None) -> bool:
    """``None``, blank and the literal ``"any"`` all mean "no constraint"."""
    return bool(value and value.strip() and value.strip().lower() != "any")


def _filter_tier(value: str | None) -> str | None:
    if value is None:
        return None
    tier = value.strip().lower()
    if tier.startswith("filter-"):
        tier = tier[len("filter-") :]
    if tier in ("", "none"):
        return None
    if tier not in FILTER_TIERS:
        raise ValueError(f"filter must be one of {', '.join(FILTER_TIERS)} or 'none', got {value!r}")
    return tier


def _legacy_sticky(sticky: bool | str | None) -> str | None:
    """The 0.2 ``sticky=`` argument: ``True`` → default TTL, a string → that TTL."""
    if sticky is None or sticky is False:
        return None
    if sticky is True:
        return DEFAULT_STICKY_TTL
    raw = str(sticky).strip()
    return DEFAULT_STICKY_TTL if raw.lower() in ("", "true", "1", "yes", "on") else raw


def build_proxy_username(
    base: str,
    *,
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
    """Build a gateway username from a base ``proxy_username`` plus targeting tokens.

    ``mode``: ``"rotating"`` (default — new IP per request), ``"sticky"`` (same IP for
    ``ttl``, default ``"30m"``; a new IP from the same location if it goes offline) or
    ``"norotate"`` (same IP forever, no ``ttl``). Sticky and norotate need a session id:
    pass ``session_id`` (8–32 hex) to reuse one, otherwise a random one is made.
    Passing ``ttl`` or ``session_id`` without ``mode`` implies ``"sticky"``.

    ``sticky`` is the 0.2 argument, kept for compatibility: ``True`` or a TTL string.

    Raises :class:`ValueError` for a city without a region (the gateway cannot resolve
    it), an unknown filter, a malformed session id or TTL, or a TTL with ``norotate``.
    """
    if ttl is not None and not isinstance(ttl, str):
        raise ValueError("ttl must be a positive duration such as '30m'")
    legacy_ttl = _legacy_sticky(sticky)
    if legacy_ttl is not None:
        mode = mode or "sticky"
        ttl = ttl or legacy_ttl
    if mode is None:
        mode = "sticky" if (ttl or session_id) else "rotating"
    if mode not in ("rotating", "sticky", "norotate"):
        raise ValueError(f"mode must be 'rotating', 'sticky' or 'norotate', got {mode!r}")
    if connection_type not in (None, "residential", "mobile"):
        raise ValueError(f"connection_type must be 'residential' or 'mobile', got {connection_type!r}")
    if _is_set(city) and not _is_set(region):
        raise ValueError("A city filter requires a region: pass region= together with city=.")

    parts = [base.strip(), "country", _slug(country) if _is_set(country) else "any"]
    if _is_set(region):
        parts += ["region", _slug(region)]  # type: ignore[arg-type]
    if _is_set(city):
        parts += ["city", _slug(city)]  # type: ignore[arg-type]
    if _is_set(isp):
        parts += ["isp", _slug(isp)]  # type: ignore[arg-type]
    if connection_type == "mobile":
        parts += ["type", "mobile"]
    if ipv4_only:
        parts += ["ipv4", "true"]

    if mode == "rotating":
        if ttl or session_id:
            raise ValueError("ttl and session_id only apply to mode='sticky' or 'norotate'.")
    else:
        sid = session_id if session_id is not None else secrets.token_hex(8)
        if not _SID.match(sid):
            raise ValueError(f"session_id must be 8-32 hex characters, got {sid!r}")
        parts += ["sid", sid.lower()]
        if mode == "sticky":
            dur = (ttl or DEFAULT_STICKY_TTL).strip().lower()
            if not _TTL.fullmatch(dur) or not re.search("[1-9]", dur):
                raise ValueError(f"ttl must be positive and look like '30m', '12h' or '1h30m', got {ttl!r}")
            parts += ["ttl", dur]
        elif ttl:
            raise ValueError("mode='norotate' takes no ttl: the IP is kept until you change session_id.")

    tier = _filter_tier(filter)
    if tier:
        parts += ["filter", tier]
    if mode == "norotate":
        parts += ["norotate", "true"]
    return "-".join(parts)


def build_connection_url(
    *,
    username: str,
    password: str,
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
    """Build a full proxy URL for the gateway, e.g.
    ``http://<user>-country-us:<pass>@gate.proxyhat.com:8080`` or
    ``socks5h://<user>-country-us:<pass>@gate.proxyhat.com:1080``.

    Targeting arguments are those of :func:`build_proxy_username`.
    """
    if protocol not in ("http", "socks5"):
        raise ValueError(f"protocol must be 'http' or 'socks5', got {protocol!r}")
    user = build_proxy_username(
        username,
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
    scheme, port = ("socks5h", PROXYHAT_PORT_SOCKS5) if protocol == "socks5" else ("http", PROXYHAT_PORT_HTTP)
    return f"{scheme}://{quote(user, safe='')}:{quote(password, safe='')}@{PROXYHAT_GATEWAY}:{port}"


def unusable_reason(sub_user: SubUser) -> str | None:
    """Why the gateway would refuse this sub-user, or ``None`` if it can carry traffic.

    Usable = active lifecycle, not suspended, not still provisioning, has a gateway username and password,
    and either unlimited or ``0 <= used < limit`` (a limited sub-user with
    ``traffic_limit == 0`` is cut off, not unlimited).
    """
    status = (sub_user.lifecycle_status or "").lower()
    if sub_user.suspended_at or status == "suspended":
        return "is suspended"
    if status != "active":
        return f'has lifecycle_status "{sub_user.lifecycle_status or "unknown"}" (needs "active")'
    if sub_user.provisioning:
        return "is still being provisioned at the gateway"
    if not (sub_user.proxy_username or "").strip():
        return "has no proxy username in the API response"
    if not sub_user.proxy_password:
        return "has no proxy password in the API response"
    if sub_user.is_traffic_limited:
        if sub_user.traffic_limit <= 0:
            return "is cut off (traffic_limit is 0)"
        if sub_user.used_traffic >= sub_user.traffic_limit:
            return "has used all of its traffic_limit"
    return None


def pick_sub_user(users: Iterable[SubUser], want: str | None = None) -> SubUser:
    """The sub-user ``connection_url`` should use: ``want`` (uuid or name), else the first usable one.

    An explicitly chosen sub-user is checked too: if it cannot carry traffic (see
    :func:`unusable_reason`) a :class:`ValueError` says why, instead of a URL the gateway refuses.
    """
    users = list(users)
    want = want.strip() if want else None
    if want:
        chosen = next((s for s in users if s.uuid == want or s.name == want), None)
        if chosen is None:
            raise ValueError(f'No sub-user matched "{want}" (by uuid or name).')
        reason = unusable_reason(chosen)
        if reason:
            raise ValueError(f'Sub-user "{want}" {reason}; it cannot be used for a connection.')
        return chosen
    for s in users:
        if unusable_reason(s) is None:
            return s
    raise ValueError(
        "No usable sub-user found (all suspended, provisioning, cut off or out of traffic). "
        "Create one with sub_users.create(traffic_limit=proxyhat.gb(1), ...), raise a limit, or pass sub_user=."
    )
