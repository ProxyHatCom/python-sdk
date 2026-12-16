from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PaymentCreateResponse:
    """``POST /payments`` success.

    Usually ``payment_id`` + ``checkout_url`` (open it to pay). ``checkout_url``
    is ``None`` when credit covered the whole amount. A subscription downgrade
    returns ``downgrade_scheduled=True`` and ``applies_at`` instead of a payment.
    """

    success: bool
    payment_id: str | None = None
    checkout_url: str | None = None
    amount_usd: float | None = None
    credit_applied_usd: float | None = None
    downgrade_scheduled: bool = False
    applies_at: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PaymentCreateResponse:
        return cls(
            success=bool(data.get("success", False)),
            payment_id=data.get("payment_id"),
            checkout_url=data.get("checkout_url"),
            amount_usd=data.get("amount_usd"),
            credit_applied_usd=data.get("credit_applied_usd"),
            downgrade_scheduled=bool(data.get("downgrade_scheduled", False)),
            applies_at=data.get("applies_at"),
            raw=data,
        )


@dataclass
class Payment:
    """One row of ``GET /payments``.

    Money fields are display strings as the API sends them, e.g. ``"$12.50"``.
    ``total_price`` = ``amount_charged`` (cash) + ``credit_applied`` (store credit).
    ``amount_traffic`` is the plan size in **GB** from the plan snapshot (not bytes);
    ``None`` for orders without one (ISP, some subscriptions).
    """

    id: str
    invoice_id: str | None
    status: str
    payment_type: str | None
    product_type: str | None
    purchase_category: str | None
    amount_charged: str | None
    total_price: str | None
    amount_traffic: float | None
    credit_applied: str | None
    created_at: str | None
    download_url: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Payment:
        return cls(
            id=str(data.get("id", "")),
            invoice_id=data.get("invoice_id"),
            status=data.get("status", ""),
            payment_type=data.get("payment_type"),
            product_type=data.get("product_type"),
            purchase_category=data.get("purchase_category"),
            amount_charged=data.get("amount_charged"),
            total_price=data.get("total_price"),
            amount_traffic=data.get("amount_traffic"),
            credit_applied=data.get("credit_applied"),
            created_at=data.get("created_at"),
            download_url=data.get("download_url"),
            raw=data,
        )


@dataclass
class PaymentDetails:
    """``GET /payments/{id}``: what the pay page needs for one payment.

    The fields present depend on the gate. ``gate`` is ``card``, ``payhot``, ``sbp`` or
    ``crypto`` (both crypto rails report ``"crypto"`` here; ``check()`` reports the real one).
    Crypto adds ``pay_address``, ``crypto_amount``, ``crypto`` (coin info) and ``tx_hash``;
    SBP adds ``amount_rub``. ``amount_usd`` and ``credit_applied_usd`` are numbers.
    """

    gate: str
    status: str
    product_type: str | None = None
    plan_name: str | None = None
    amount_usd: float | None = None
    credit_applied_usd: float | None = None
    checkout_url: str | None = None
    expires_at: str | None = None
    completed_at: str | None = None
    is_first_paid: bool = False
    pay_address: str | None = None
    crypto_amount: Any = None
    crypto: dict[str, Any] | None = None
    tx_hash: str | None = None
    amount_rub: Any = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def is_completed(self) -> bool:
        return self.status == "completed"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PaymentDetails:
        return cls(
            gate=data.get("gate", ""),
            status=data.get("status", ""),
            product_type=data.get("product_type"),
            plan_name=data.get("plan_name"),
            amount_usd=data.get("amount_usd"),
            credit_applied_usd=data.get("credit_applied_usd"),
            checkout_url=data.get("checkout_url"),
            expires_at=data.get("expires_at"),
            completed_at=data.get("completed_at"),
            is_first_paid=bool(data.get("is_first_paid", False)),
            pay_address=data.get("pay_address"),
            crypto_amount=data.get("crypto_amount"),
            crypto=data.get("crypto"),
            tx_hash=data.get("tx_hash") or None,
            amount_rub=data.get("amount_rub"),
            raw=data,
        )


@dataclass
class PaymentStatus:
    """``GET /payments/{id}/check``.

    ``gate`` is the real rail: ``card``, ``payhot``, ``crypto``, ``crypto_setype`` or ``sbp``.
    ``status`` is one of ``created``, ``completed``, ``failed``, ``expired``,
    ``refunded``, ``disputed``. On ``completed`` the account balance is in ``traffic``
    (``*_bytes`` keys are bytes) and ``is_first_paid`` is set. ``tx_hash`` is ``None``
    when the API sends an empty string.
    """

    status: str
    gate: str | None = None
    product_type: str | None = None
    traffic: dict[str, Any] | None = None
    tx_hash: str | None = None
    is_first_paid: bool | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def is_completed(self) -> bool:
        return self.status == "completed"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PaymentStatus:
        return cls(
            status=data.get("status", ""),
            gate=data.get("gate"),
            product_type=data.get("product_type"),
            traffic=data.get("traffic"),
            tx_hash=data.get("tx_hash") or None,
            is_first_paid=data.get("is_first_paid"),
            raw=data,
        )


@dataclass
class Cryptocurrency:
    code: str
    currency: str
    network: str
    icon: str | None = None
    label: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Cryptocurrency:
        return cls(
            code=data.get("code", ""),
            currency=data.get("currency", ""),
            network=data.get("network", ""),
            icon=data.get("icon"),
            label=data.get("label"),
            raw=data,
        )
