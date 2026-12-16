from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProxyTestTarget:
    protocol: str
    host: str
    sub_user_uuid: str
    connection_type: str
    filter: str
    port: int | None = None
    location: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyTestTarget:
        return cls(
            protocol=data.get("protocol", ""),
            host=data.get("host", ""),
            sub_user_uuid=data.get("sub_user_uuid", ""),
            connection_type=data.get("connection_type", ""),
            filter=data.get("filter", ""),
            port=data.get("port"),
            location=data.get("location") or {},
            raw=data,
        )


@dataclass
class ProxyTestObserved:
    ip: str | None = None
    family: str | None = None
    country: str | None = None
    country_name: str | None = None
    city: str | None = None
    geo_source: str | None = None
    country_match: str | None = None
    family_match: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyTestObserved:
        return cls(
            ip=data.get("ip"),
            family=data.get("family"),
            country=data.get("country"),
            country_name=data.get("country_name"),
            city=data.get("city"),
            geo_source=data.get("geo_source"),
            country_match=data.get("country_match"),
            family_match=data.get("family_match"),
            raw=data,
        )


@dataclass
class ProxyTestSession:
    mode: str
    id: str | None = None
    ttl_effective_seconds: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyTestSession:
        return cls(
            mode=data.get("mode", ""),
            id=data.get("id"),
            ttl_effective_seconds=data.get("ttl_effective_seconds"),
            raw=data,
        )


@dataclass
class ProxyTestTiming:
    started_at: str | None = None
    finished_at: str | None = None
    latency_ms: int | None = None
    attempts: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyTestTiming:
        return cls(
            started_at=data.get("started_at"),
            finished_at=data.get("finished_at"),
            latency_ms=data.get("latency_ms"),
            attempts=data.get("attempts"),
            raw=data,
        )


@dataclass
class ProxyTestUsage:
    max_payload_bytes: int | None = None
    estimated_bytes: int | None = None
    billable_bytes: int | None = None
    accounting_status: str | None = None
    note: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyTestUsage:
        return cls(
            max_payload_bytes=data.get("max_payload_bytes"),
            estimated_bytes=data.get("estimated_bytes"),
            billable_bytes=data.get("billable_bytes"),
            accounting_status=data.get("accounting_status"),
            note=data.get("note"),
            raw=data,
        )


@dataclass
class ProxyTestError:
    code: str
    message: str
    detail: str | None = None
    http_status: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyTestError:
        return cls(
            code=data.get("code", ""),
            message=data.get("message", ""),
            detail=data.get("detail"),
            http_status=data.get("http_status"),
            raw=data,
        )


@dataclass
class ProxyTestOperation:
    operation_id: str
    type: str
    status: str
    connection_id: str | None = None
    created_at: str | None = None
    target: ProxyTestTarget | None = None
    observed: ProxyTestObserved | None = None
    session: ProxyTestSession | None = None
    timing: ProxyTestTiming | None = None
    usage: ProxyTestUsage | None = None
    error: ProxyTestError | None = None
    cached: bool = False
    replayed: bool = False
    age_seconds: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyTestOperation:
        return cls(
            operation_id=data.get("operation_id", ""),
            type=data.get("type", ""),
            status=data.get("status", ""),
            connection_id=data.get("connection_id"),
            created_at=data.get("created_at"),
            target=ProxyTestTarget.from_dict(data["target"]) if data.get("target") is not None else None,
            observed=ProxyTestObserved.from_dict(data["observed"]) if data.get("observed") is not None else None,
            session=ProxyTestSession.from_dict(data["session"]) if data.get("session") is not None else None,
            timing=ProxyTestTiming.from_dict(data["timing"]) if data.get("timing") is not None else None,
            usage=ProxyTestUsage.from_dict(data["usage"]) if data.get("usage") is not None else None,
            error=ProxyTestError.from_dict(data["error"]) if data.get("error") is not None else None,
            cached=data.get("cached", False),
            replayed=data.get("replayed", False),
            age_seconds=data.get("age_seconds"),
            raw=data,
        )
