"""Build a proxy URL for one of your sub-users and fetch a page through it.

    export PROXYHAT_API_KEY=...
    python examples/proxy_url_and_fetch.py            # any country, rotating IP
    python examples/proxy_url_and_fetch.py de         # exit in Germany

SOCKS5 needs ``pip install "httpx[socks]"``; the URL is ``socks5h://`` so DNS is
resolved at the proxy.
"""

import sys
from urllib.parse import urlsplit

import httpx

from proxyhat import ProxyHat, build_connection_url


def main() -> None:
    country = sys.argv[1] if len(sys.argv) > 1 else None

    with ProxyHat() as client:
        # Picks the first usable sub-user (active, not cut off, traffic left).
        # Name one with sub_user="name-or-uuid"; an unusable choice raises ValueError.
        url = client.connection_url(country=country, mode="sticky", ttl="10m")

    # Print it without the password.
    u = urlsplit(url)
    print(f"proxy: {u.scheme}://{u.username}:***@{u.hostname}:{u.port}")

    with httpx.Client(proxy=url, timeout=30) as http:
        for _ in range(2):  # sticky: both requests leave from the same IP
            print(http.get("https://ipinfo.io/json").json())

    # The same URL offline, from credentials you already have (no API call):
    offline = build_connection_url(
        username="user-abc", password="secret", protocol="socks5", country="us", region="texas", city="dallas"
    )
    print("offline example:", offline.replace(":secret@", ":***@"))


if __name__ == "__main__":
    main()
