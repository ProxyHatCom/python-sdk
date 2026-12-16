from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SubUser:
    """A proxy sub-user. Traffic values are bytes (1 GB = 10**9).

    ``traffic_limit`` is the hard cap; ``0`` with ``is_traffic_limited`` means the
    sub-user is cut off, not unlimited.
    """

    uuid: str
    proxy_username: str
    is_default_user: bool
    is_traffic_limited: bool
    used_traffic: int
    traffic_limit: int
    lifecycle_status: str
    name: str | None
    notes: str | None
    sub_user_group_id: str | None
    created_at: str
    # Gateway password: present on list/get, masked for suspended/deleting sub-users.
    proxy_password: str | None = field(default=None, repr=False)
    # ISO timestamp when the sub-user was suspended (traffic overage), else None.
    suspended_at: str | None = None
    # Usage from analytics up to yesterday (bytes); only on list().
    stats_used_traffic: int | None = None
    # True while the provider has not registered the sub-user yet.
    provisioning: bool = False
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SubUser:
        return cls(
            uuid=data.get("uuid", ""),
            proxy_username=data.get("proxy_username", ""),
            is_default_user=bool(data.get("is_default_user", False)),
            is_traffic_limited=bool(data.get("is_traffic_limited", False)),
            used_traffic=int(data.get("used_traffic") or 0),
            traffic_limit=int(data.get("traffic_limit") or 0),
            lifecycle_status=data.get("lifecycle_status", ""),
            name=data.get("name"),
            notes=data.get("notes"),
            sub_user_group_id=data.get("sub_user_group_id"),
            created_at=data.get("created_at", ""),
            proxy_password=data.get("proxy_password"),
            suspended_at=data.get("suspended_at"),
            stats_used_traffic=data.get("stats_used_traffic"),
            provisioning=bool(data.get("provisioning", False)),
            raw=data,
        )

    @property
    def remaining_traffic(self) -> int | None:
        """Bytes left before the cap, or ``None`` when the sub-user has no cap."""
        if not self.is_traffic_limited:
            return None
        return max(0, self.traffic_limit - self.used_traffic)


@dataclass
class BulkDeleteResponse:
    """Result of ``sub_users.bulk_delete``: uuids per outcome, plus counts."""

    requested: list[str]
    deleted: list[str]
    skipped: list[str]
    not_found: list[str]
    failed: list[str]
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BulkDeleteResponse:
        def ids(key: str) -> list[str]:
            value = data.get(key)
            return list(value) if isinstance(value, list) else []

        return cls(
            requested=ids("requested"),
            deleted=ids("deleted"),
            skipped=ids("skipped"),
            not_found=ids("not_found"),
            failed=ids("failed"),
            raw=data,
        )
