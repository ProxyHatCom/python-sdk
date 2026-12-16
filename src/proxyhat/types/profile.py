from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Preferences:
    """``GET/PUT /profile/preferences``: ``data`` is the full response
    (``preferences``, ``supported_languages``, ``common_timezones``)."""

    data: dict[str, Any] = field(repr=False)

    @property
    def raw(self) -> dict[str, Any]:
        return self.data

    @property
    def preferences(self) -> dict[str, Any]:
        value = self.data.get("preferences")
        return value if isinstance(value, dict) else self.data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Preferences:
        return cls(data=data)


@dataclass
class APIKey:
    """An API key. ``plain_text_token`` is only present right after create/regenerate."""

    id: int | str
    name: str | None
    plain_text_token: str | None = field(default=None, repr=False)
    created_at: str | None = None
    last_used_at: str | None = None
    expires_at: str | None = None
    abilities: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> APIKey:
        return cls(
            id=data.get("id", ""),
            name=data.get("name"),
            plain_text_token=data.get("plain_text_token"),
            created_at=data.get("created_at"),
            last_used_at=data.get("last_used_at"),
            expires_at=data.get("expires_at"),
            abilities=list(data.get("abilities") or []),
            raw=data,
        )
