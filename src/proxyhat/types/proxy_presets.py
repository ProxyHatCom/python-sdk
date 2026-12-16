from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProxyPreset:
    id: str
    name: str
    data: dict[str, Any]
    created_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProxyPreset:
        return cls(
            id=data.get("id", ""),
            name=data.get("name", ""),
            data=data.get("data") or {},
            created_at=data.get("created_at"),
            raw=data,
        )
