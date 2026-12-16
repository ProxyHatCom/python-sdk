from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RegisterResponse:
    message: str
    access_token: str = field(repr=False)
    token_type: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RegisterResponse:
        return cls(
            message=data.get("message", ""),
            access_token=data.get("accessToken", ""),
            token_type=data.get("tokenType", ""),
            raw=data,
        )


@dataclass
class LoginResponse:
    access_token: str = field(repr=False)
    token_type: str
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LoginResponse:
        return cls(
            access_token=data.get("accessToken", ""),
            token_type=data.get("tokenType", ""),
            raw=data,
        )


@dataclass
class TrafficInfo:
    """Account traffic balance. All ``*_bytes`` values are bytes (1 GB = 10**9)."""

    regular_bytes: int
    subscription_bytes: int
    total_bytes: int
    used_bytes: int
    regular_human: str
    subscription_human: str
    total_human: str
    subscription: Any = None
    subscription_starts_at: str | None = None
    subscription_expires_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrafficInfo:
        return cls(
            regular_bytes=int(data.get("regular_bytes") or 0),
            subscription_bytes=int(data.get("subscription_bytes") or 0),
            total_bytes=int(data.get("total_bytes") or 0),
            used_bytes=int(data.get("used_bytes") or 0),
            regular_human=data.get("regular_human", ""),
            subscription_human=data.get("subscription_human", ""),
            total_human=data.get("total_human", ""),
            subscription=data.get("subscription"),
            subscription_starts_at=data.get("subscription_starts_at"),
            subscription_expires_at=data.get("subscription_expires_at"),
            raw=data,
        )


@dataclass
class User:
    uuid: str
    name: str | None
    email: str
    traffic: TrafficInfo
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> User:
        return cls(
            uuid=data.get("uuid", ""),
            name=data.get("name"),
            email=data.get("email", ""),
            traffic=TrafficInfo.from_dict(data.get("traffic") or {}),
            raw=data,
        )
