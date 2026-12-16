"""Poll a payment until it settles.

    export PROXYHAT_API_KEY=...
    python examples/check_payment.py <payment-id>

Without an id, prints your recent payments instead.
"""

import sys
import time

from proxyhat import ProxyHat

FINAL = {"completed", "failed", "expired", "refunded", "disputed"}


def main() -> None:
    with ProxyHat() as client:
        if len(sys.argv) < 2:
            for p in client.payments.list()[:10]:
                # Money fields arrive as strings ("$12.50"); amount_traffic is GB from the plan.
                print(f"{p.id}  {p.status:10} {p.total_price or '':>10}  {p.created_at}")
            return

        payment_id = sys.argv[1]
        for _ in range(60):
            status = client.payments.check(payment_id)
            print(f"{status.gate}: {status.status}")
            if status.status in FINAL:
                break
            time.sleep(10)

        if status.status == "completed" and status.traffic:
            print("credited:", status.traffic)
        details = client.payments.get(payment_id)
        print(f"plan {details.plan_name}, ${details.amount_usd}, tx {details.tx_hash or '-'}")


if __name__ == "__main__":
    main()
