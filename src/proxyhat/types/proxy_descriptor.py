from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProxyDescriptor:
    """Server-built connection descriptor (``POST /v1/proxy-descriptors``)."""

    provider_id: str
    sub_user_uuid: str
    protocol: str
    filter: str
    host: str
    port: int
    username: str
    password: str = field(repr=False)
    url: str = field(repr=False)
    host_http: str | None = None
    host_socks5: str | None = None
    ttl_effective_seconds: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)
    connection_id: str | None = None
    connection_expires_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyDescriptor:
        return cls(
            provider_id=data.get("provider_id", ""),
            sub_user_uuid=data.get("sub_user_uuid", ""),
            protocol=data.get("protocol", ""),
            filter=data.get("filter", ""),
            host=data.get("host", ""),
            port=int(data.get("port") or 0),
            username=data.get("username", ""),
            password=data.get("password", ""),
            url=data.get("url", ""),
            host_http=data.get("host_http"),
            host_socks5=data.get("host_socks5"),
            ttl_effective_seconds=data.get("ttl_effective_seconds"),
            connection_id=data.get("connection_id"),
            connection_expires_at=data.get("connection_expires_at"),
            raw=data,
        )
