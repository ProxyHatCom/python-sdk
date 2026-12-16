from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProxyConnection:
    connection_id: str
    sub_user_uuid: str
    status: str
    expires_at: str
    name: str | None = None
    params: dict[str, Any] = field(default_factory=dict)
    created_at: str | None = None
    last_used_at: str | None = None
    revoked_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyConnection:
        return cls(
            connection_id=data.get("connection_id", ""),
            sub_user_uuid=data.get("sub_user_uuid", ""),
            status=data.get("status", ""),
            expires_at=data.get("expires_at", ""),
            name=data.get("name"),
            params=data.get("params") or {},
            created_at=data.get("created_at"),
            last_used_at=data.get("last_used_at"),
            revoked_at=data.get("revoked_at"),
            raw=data,
        )
