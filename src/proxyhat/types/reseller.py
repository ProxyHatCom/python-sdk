"""Reseller API models (``/v1/reseller/*``). Money is USD as decimal numbers."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ResellerAccount:
    id: str
    name: str
    status: str
    api_enabled: bool
    discount_pct: float
    balance_usd: float
    low_balance_threshold_usd: float | None
    webhook_url: str | None
    webhook_configured: bool
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResellerAccount:
        return cls(
            id=str(data.get("id", "")),
            name=data.get("name", ""),
            status=data.get("status", ""),
            api_enabled=bool(data.get("api_enabled", False)),
            discount_pct=float(data.get("discount_pct") or 0),
            balance_usd=float(data.get("balance_usd") or 0),
            low_balance_threshold_usd=data.get("low_balance_threshold_usd"),
            webhook_url=data.get("webhook_url"),
            webhook_configured=bool(data.get("webhook_configured", False)),
            raw=data,
        )


@dataclass
class ResellerPlan:
    """A catalog entry (ISP proxy plan) at your reseller price."""

    id: str
    country_code: str
    isp_name: str | None
    category: str | None
    days: int
    price: float
    currency: str
    available: bool
    traffic_limit: int | None = None
    protocols: list[str] = field(default_factory=list)
    compare_at: float | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResellerPlan:
        return cls(
            id=str(data.get("id", "")),
            country_code=data.get("country_code", ""),
            isp_name=data.get("isp_name"),
            category=data.get("category"),
            days=int(data.get("days") or 0),
            price=float(data.get("price") or 0),
            currency=data.get("currency", "USD"),
            available=bool(data.get("available", False)),
            traffic_limit=data.get("traffic_limit"),
            protocols=list(data.get("protocols") or []),
            compare_at=data.get("compare_at"),
            raw=data,
        )


@dataclass
class ResellerProxy:
    id: str
    ip: str | None
    port: int | None
    login: str | None
    password: str | None = field(repr=False)
    http_url: str | None = field(repr=False)
    socks5_url: str | None = field(repr=False)
    country_code: str | None
    status: str
    expires_at: str | None
    auto_renew: bool
    isp_name: str | None = None
    category: str | None = None
    protocols: list[str] = field(default_factory=list)
    renewal_mode: str | None = None
    external_ref: str | None = None
    notes: str | None = None
    order_id: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResellerProxy:
        return cls(
            id=str(data.get("id", "")),
            ip=data.get("ip"),
            port=data.get("port"),
            login=data.get("login"),
            password=data.get("password"),
            http_url=data.get("http_url"),
            socks5_url=data.get("socks5_url"),
            country_code=data.get("country_code"),
            status=data.get("status", ""),
            expires_at=data.get("expires_at"),
            auto_renew=bool(data.get("auto_renew", False)),
            isp_name=data.get("isp_name"),
            category=data.get("category"),
            protocols=list(data.get("protocols") or []),
            renewal_mode=data.get("renewal_mode"),
            external_ref=data.get("external_ref"),
            notes=data.get("notes"),
            order_id=data.get("order_id"),
            raw=data,
        )


@dataclass
class ResellerOrder:
    """An order. ``status``: pending, provisioning, fulfilled, failed, refunded.

    ``proxies`` fills in once the order is fulfilled; ``eta_hours`` hints how long
    provisioning takes.
    """

    id: str
    kind: str
    status: str
    quantity: int
    unit_price_usd: float
    total_usd: float
    plan: dict[str, Any] = field(default_factory=dict)
    external_ref: str | None = None
    balance_after_usd: float | None = None
    eta_hours: int | None = None
    error: str | None = None
    proxies: list[ResellerProxy] = field(default_factory=list)
    created_at: str | None = None
    queued_at: str | None = None
    fulfilled_at: str | None = None
    refunded_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResellerOrder:
        return cls(
            id=str(data.get("id", "")),
            kind=data.get("kind", ""),
            status=data.get("status", ""),
            quantity=int(data.get("quantity") or 0),
            unit_price_usd=float(data.get("unit_price_usd") or 0),
            total_usd=float(data.get("total_usd") or 0),
            plan=data.get("plan") or {},
            external_ref=data.get("external_ref"),
            balance_after_usd=data.get("balance_after_usd"),
            eta_hours=data.get("eta_hours"),
            error=data.get("error"),
            proxies=[ResellerProxy.from_dict(p) for p in data.get("proxies") or [] if isinstance(p, dict)],
            created_at=data.get("created_at"),
            queued_at=data.get("queued_at"),
            fulfilled_at=data.get("fulfilled_at"),
            refunded_at=data.get("refunded_at"),
            raw=data,
        )


@dataclass
class ResellerTopUp:
    """A balance top-up invoice. Pay ``pay_amount_crypto`` to ``pay_address`` or open ``payment_url``."""

    id: str
    status: str
    amount_usd: float
    gateway: str | None = None
    invoice_id: str | None = None
    pay_address: str | None = None
    pay_amount_crypto: str | float | None = None
    chain: str | None = None
    ticker: str | None = None
    payment_url: str | None = None
    expires_at: str | None = None
    completed_at: str | None = None
    created_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResellerTopUp:
        return cls(
            id=str(data.get("id", "")),
            status=data.get("status", ""),
            amount_usd=float(data.get("amount_usd") or 0),
            gateway=data.get("gateway"),
            invoice_id=data.get("invoice_id"),
            pay_address=data.get("pay_address"),
            pay_amount_crypto=data.get("pay_amount_crypto"),
            chain=data.get("chain"),
            ticker=data.get("ticker"),
            payment_url=data.get("payment_url"),
            expires_at=data.get("expires_at"),
            completed_at=data.get("completed_at"),
            created_at=data.get("created_at"),
            raw=data,
        )
