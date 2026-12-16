"""Traffic units. The API counts traffic in bytes, decimal: 1 GB = 10**9 bytes."""

from __future__ import annotations

GB = 10**9
MB = 10**6


def gb(n: float) -> int:
    """Bytes in ``n`` gigabytes (decimal, 1 GB = 10**9). ``gb(5) == 5_000_000_000``."""
    if isinstance(n, bool) or not isinstance(n, (int, float)):
        raise TypeError(f"gb() takes a number, got {n!r}")
    if n < 0:
        raise ValueError("gb() takes a non-negative number")
    return int(round(n * GB))


def as_bytes(name: str, value: int | None) -> int | None:
    """Check a traffic argument is a byte count, so ``"5GB"`` fails here and not as a 422."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} is a byte count (int), got {value!r}; use proxyhat.gb(5) for 5 GB")
    if value < 0:
        raise ValueError(f"{name} must be >= 0")
    return value
