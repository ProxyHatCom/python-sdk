"""Create a sub-user that may spend at most N GB of your traffic balance.

    export PROXYHAT_API_KEY=...
    python examples/create_capped_sub_user.py team-a 5

Traffic is counted in bytes (1 GB = 10**9); ``proxyhat.gb()`` does the conversion.
A ``traffic_limit`` of 0 does not mean unlimited: it cuts the sub-user off.
"""

import secrets
import string
import sys

import proxyhat
from proxyhat import ForbiddenError, ProxyHat, ValidationError


def random_password(length: int = 20) -> str:
    # The API accepts 9-40 letters and digits.
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def main() -> None:
    name = sys.argv[1] if len(sys.argv) > 1 else "example-sub-user"
    cap_gb = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0

    with ProxyHat() as client:
        kwargs = {"name": name, "proxy_password": random_password(), "traffic_limit": proxyhat.gb(cap_gb)}
        try:
            user = client.sub_users.create(**kwargs)
        except ForbiddenError as e:
            if not e.requires_2fa:
                raise
            # The account has 2FA on: the same call goes through with the current code.
            user = client.sub_users.create(**kwargs, twofa_code=input("2FA code: ").strip())
        except ValidationError as e:
            sys.exit(f"Rejected: {e.message} {e.errors or ''}")

        print(f"created {user.uuid}")
        print(f"  username: {user.proxy_username}")
        print(f"  cap:      {user.traffic_limit / proxyhat.GB:g} GB ({user.traffic_limit} bytes)")


if __name__ == "__main__":
    main()
