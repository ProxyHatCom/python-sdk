"""Reseller API: quote and buy ISP proxies from your prepaid balance.

    export PROXYHAT_API_KEY=...       # a key of an approved reseller account
    export ORDER_KEY=...              # a unique key saved for this purchase
    python examples/reseller_order.py us 2 customer-42

A timeout can hide a successful purchase. Rerun with the same ORDER_KEY and arguments
to avoid paying twice. Use a new key only for a new purchase.
"""

import os
import sys
import time

from proxyhat import ConflictError, PaymentRequiredError, ProxyHat


def main() -> None:
    key = os.environ.get("ORDER_KEY", "").strip()
    if not key:
        sys.exit("Set ORDER_KEY to a unique purchase key and reuse it on retries.")

    country = (sys.argv[1] if len(sys.argv) > 1 else "us").upper()
    quantity = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    external_ref = sys.argv[3] if len(sys.argv) > 3 else None

    with ProxyHat() as client:
        account = client.reseller.account()
        print(f"balance ${account.balance_usd:.2f}, discount {account.discount_pct}%")

        plans = [p for p in client.reseller.catalog.list() if p.available and p.country_code.upper() == country]
        if not plans:
            sys.exit(f"No plan on sale for {country}")
        plan = min(plans, key=lambda p: p.price)
        quote = client.reseller.orders.quote(plan.id, quantity=quantity)
        print(f"{plan.id}: {quantity} x {plan.days} days, quote {quote}")

        try:
            order = client.reseller.orders.create(
                plan.id, quantity=quantity, external_ref=external_ref, idempotency_key=key
            )
        except PaymentRequiredError as e:
            sys.exit(f"Balance too low: {e.payload}")
        except ConflictError:
            sys.exit("Plan sold out, pick another")

        while order.status in ("pending", "provisioning"):
            time.sleep(15)
            order = client.reseller.orders.get(order.id)
        print(f"order {order.id}: {order.status}")
        for px in order.proxies:
            print(f"  {px.ip}:{px.port}  expires {px.expires_at}")


if __name__ == "__main__":
    main()
