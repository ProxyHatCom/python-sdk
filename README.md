# ProxyHat Python SDK

Official Python client for the [ProxyHat](https://proxyhat.com) API (`https://api.proxyhat.com/v1`):
sub-users, traffic analytics, locations, plans and payments, ISP proxies, the Reseller API, and a
helper that turns your credentials into a ready proxy URL for `gate.proxyhat.com`.

Sync (`ProxyHat`) and async (`AsyncProxyHat`) clients with the same methods, typed results,
automatic retries for safe requests.

## Install

```bash
pip install proxyhat
```

Python 3.10+. The only dependency is [httpx](https://www.python-httpx.org/) 0.28 or later.

## Authentication

Create an API key in the dashboard (**Settings → API keys**). Every request sends it as
`Authorization: Bearer <key>`.

```python
from proxyhat import ProxyHat

client = ProxyHat(api_key="ph_...")  # or set PROXYHAT_API_KEY and call ProxyHat()
```

Keep the key out of your code: `ProxyHat()` with no argument reads the `PROXYHAT_API_KEY`
environment variable.

## Quick start

```python
import httpx
import proxyhat
from proxyhat import ProxyHat

with ProxyHat() as client:
    # Your sub-users and the account traffic totals.
    users = client.sub_users.list()
    for u in users:
        print(u.name, u.proxy_username, u.used_traffic, "/", u.traffic_limit, "bytes")

    # A sub-user capped at 5 GB of traffic.
    user = client.sub_users.create(
        name="scraper-1",
        proxy_password="Str0ngPassw0rd",
        traffic_limit=proxyhat.gb(5),
    )

    # A ready proxy URL for that sub-user, exiting in Germany.
    url = client.connection_url(sub_user=user.uuid, country="de")

with httpx.Client(proxy=url) as http:
    print(http.get("https://ipinfo.io/json").json())
```

Async is the same with `await`:

```python
import asyncio
from proxyhat import AsyncProxyHat

async def main():
    async with AsyncProxyHat() as client:
        users = await client.sub_users.list()
        print(len(users))

asyncio.run(main())
```

## Traffic units: bytes

The API counts traffic as an **integer number of bytes**, decimal: **1 GB = 10^9 bytes**.
`traffic_limit`, `used_traffic` and analytics totals are all bytes. Use the helpers instead of
writing zeros by hand:

```python
import proxyhat

proxyhat.gb(5)      # 5_000_000_000
proxyhat.gb(0.5)    # 500_000_000
proxyhat.GB, proxyhat.MB  # 10**9, 10**6
```

Passing a string instead of an integer raises `TypeError` before any request is sent.

`sub_users.create()` requires an integer `traffic_limit`. Passing `None` raises `TypeError` on
creation and leaves the limit unchanged on update.

`traffic_limit=0` does **not** mean "unlimited": it cuts the sub-user off (every proxy request is
refused). Give each sub-user the share of your balance it may spend.

Two exceptions come from the API itself and are left as they are: plan objects carry `gb` as a
float of gigabytes, and `Payment.amount_traffic` in `payments.list()` is gigabytes from the plan.

## Errors

Every API error raises a subclass of `proxyhat.ProxyHatError`:

| Status | Exception |
|---|---|
| 400 | `BadRequestError` |
| 401 | `AuthenticationError` — missing or revoked key |
| 402 | `PaymentRequiredError` — e.g. reseller balance too low |
| 403 | `ForbiddenError` — check `e.requires_2fa` |
| 404 | `NotFoundError` |
| 409 | `ConflictError` — e.g. reseller plan out of stock or an idempotency key reused with different input |
| 410 | `GoneError` — saved connection expired or revoked |
| 422 | `ValidationError` — check `e.errors` / `e.code` |
| 429 | `RateLimitError` — `e.retry_after` in seconds |
| 5xx | `APIError` |
| network | `APIConnectionError` |
| 2xx with a body that is not JSON | `InvalidResponseError` |

Every error carries `status_code`, `message`, `errors` (field → messages for a 422), `code` (a
machine-readable code when the API sends one, such as `TRAFFIC_PURCHASE_BLOCKED` from
`POST /payments`, or `insufficient_balance` / `out_of_stock` from the Reseller API), `payload`,
`body` and `headers`.

```python
import proxyhat
from proxyhat import ProxyHat, ValidationError, ForbiddenError

client = ProxyHat()
try:
    client.sub_users.delete("6f1c...")
except ForbiddenError as e:
    if e.requires_2fa:
        # The account has 2FA on: repeat the same call with the current code.
        client.sub_users.delete("6f1c...", twofa_code="123456")
    else:
        raise
except ValidationError as e:
    print(e.code, e.errors)
```

`InvalidResponseError` means the server answered 2xx but the body was not JSON (for example an
HTML page from a proxy in between). The request may have taken effect, so do not blindly repeat a
`POST` — check its result first (`sub_users.list()`, `payments.check(...)`, `reseller.orders.list(...)`).

0.2 called the 403 class `PermissionError`. That name still works but warns; switch to
`ForbiddenError`.

## Retries and timeouts

```python
client = ProxyHat(timeout=30.0, max_retries=2, max_retry_wait=60.0)
```

Requests containing `twofa_code` are never retried because a one-time code can only be used once.
For other requests, the following rules apply.

- **429** is retried on any method, waiting `Retry-After` seconds. If the server asks for more
  than `max_retry_wait` (60 s by default), the SDK does not sleep: it raises `RateLimitError` at
  once with `e.retry_after` set, so you can schedule the retry yourself.
- **502 / 503 / 504 and connection errors** are retried only on `GET`, `PUT` and `DELETE`, with
  exponential backoff. If the delay exceeds `max_retry_wait`, the SDK raises the error immediately.
- **`POST` and `PATCH` are never retried on a 5xx or a dropped connection**: the request may have
  gone through, and repeating it could buy twice. Reseller `orders.create()` and
  `proxies.renew()` send an `Idempotency-Key` (generated per call, or your own
  `idempotency_key=`), so retrying them after a 429 is safe.
- `max_retries=2` by default; `max_retries=0` turns retries off.

Every request sends `User-Agent: proxyhat-python/<version>`.

## Connection helper

`client.connection_url()` picks one of your sub-users (or the one you name) and builds the gateway
URL with targeting encoded into the username:

```python
url = client.connection_url()                                   # first usable sub-user, any country
url = client.connection_url(sub_user="scraper-1", country="us") # by name or uuid
url = client.connection_url(
    protocol="socks5", country="us", region="california", city="los_angeles",
    mode="sticky", ttl="30m",
)
# socks5h://<username>-country-us-region-california-city-los_angeles-sid-<hex>-ttl-30m:<password>@gate.proxyhat.com:1080
```

Offline, from credentials you already have:

```python
from proxyhat import build_connection_url, build_proxy_username

build_proxy_username("user-abc", country="de", connection_type="mobile")
# 'user-abc-country-de-type-mobile'

build_connection_url(username="user-abc", password="secret", country="gb", mode="norotate")
# 'http://user-abc-country-gb-sid-<hex>-norotate-true:secret@gate.proxyhat.com:8080'
```

- Gateway: `gate.proxyhat.com`, HTTP port **8080**, SOCKS5 port **1080**
  (`proxyhat.PROXYHAT_GATEWAY`, `PROXYHAT_PORT_HTTP`, `PROXYHAT_PORT_SOCKS5`).
- `protocol="http"` is the default. `protocol="socks5"` produces a `socks5h://` URL, so DNS is
  resolved at the proxy (no DNS leak). httpx needs `pip install "httpx[socks]"` for SOCKS.
- Targeting: `country`, `region`, `city`, `isp`, `connection_type="mobile"`, `ipv4_only=True`.
  Use letters A–Z, digits and underscores for country, region, city and ISP codes (spaces become underscores, so `"New York"` is `new_york`).
  The username always carries `-country-<code>`, `any` when you pass none.
- **A city needs its region**: `city=` without `region=` raises `ValueError` (the gateway cannot
  resolve it). Find codes with `client.locations.regions(country_code="us")` and
  `client.locations.cities(country_code="us", region_code="california")`.
- Sessions: `mode="rotating"` (default, new IP per request), `"sticky"` (same IP for `ttl`, default
  `30m`) or `"norotate"` (same IP until you change `session_id`). Pass `session_id` (8–32 hex) to
  reuse a session. Otherwise a random one is made. Sticky TTLs must be positive.
- `filter`: `high`, `high-speed-fast`, `medium` or `medium-speed-fast`. **The SDK adds no
  `filter-*` token unless you pass one**, so the gateway default applies; the SDK never changes
  your traffic quality behind your back.
- With `sub_user=`, the SDK raises `ValueError` if the chosen sub-user is suspended, cut off,
  exhausted, still provisioning, or missing a proxy username or password. Without `sub_user=`,
  the SDK skips unusable accounts and takes the first usable one.
- The server can build the same thing for you: `client.proxy_descriptors.create(...)` (below).

### Browsers: the local forwarder

Chromium hangs on Google and YouTube when the browser library answers the proxy's login request
itself: Playwright's `proxy={"server", "username", "password"}`, nodriver, or any CDP
`Fetch.authRequired` handler. These sites send an HTTP/2 `ACCEPT_CH` frame. Chromium restarts the
request, and the restarted request waits forever ([microsoft/playwright#40194](https://github.com/microsoft/playwright/issues/40194),
closed upstream as not planned). Other sites work, so the hang is easy to miss.

`proxyhat.forwarder` runs a proxy on `127.0.0.1` with no password that adds your gateway
credentials on the way out. The browser never sees a login request, so it never hangs:

```python
from playwright.sync_api import sync_playwright
from proxyhat.forwarder import LocalForwarder

url = client.connection_url(country="us")  # or build_connection_url(...)
with LocalForwarder(url) as fwd, sync_playwright() as p:
    browser = p.chromium.launch(proxy={"server": fwd.server})  # http://127.0.0.1:<port>
    page = browser.new_page()
    page.goto("https://www.google.com/")
```

- `LocalForwarder(server, username=None, password=None)` takes the gateway URL with credentials, or
  the server and credentials apart. HTTP (`:8080`) and SOCKS5 (`socks5://`/`socks5h://`, `:1080`)
  gateways both work; the browser always talks plain HTTP proxy to the forwarder.
- It starts at once and runs on one background thread shared by all forwarders in the process, so
  it keeps serving the browser while your code is busy. `close()` (or leaving the `with` /
  `async with` block) stops it and drops its open connections.
- `acquire_local_proxy(server, username, password)` returns the forwarder URL for a login and
  reuses one forwarder per login; `release_local_proxy(url)` drops one reference and stops it at
  zero. Integrations such as `crawl4ai-proxyhat` use these.
- On HTTPS, gateway refusals reach the browser as the same status (`402` out of traffic, `407` wrong
  password), with no body.
- **No password on the forwarder**: while it runs, any process on this machine can send traffic
  through it, billed to you. Don't run it on a shared host or a shared CI runner.
- **It listens on `127.0.0.1` only**: a browser on another machine or in another container can't
  reach it. Integrations skip the forwarder when `PROXYHAT_LOCAL_FORWARDER=0`
  (`proxyhat.forwarder.local_forwarder_enabled()` reads it).
- Puppeteer's `page.authenticate`, selenium-proxyhat's extension, proxy-chain and HTTP clients
  such as httpx and requests are not affected and need no forwarder.

## Resources

All examples use `client = ProxyHat()`. List methods return a `ListResult` — a plain `list` with
an extra `.meta` dict (traffic totals, sale flags). Reseller lists return a `Page`
(`.data`, `.current_page`, `.last_page`, `.total`, `.has_more`). Each typed model keeps its
original JSON object in `.raw`, including fields the SDK does not recognize.

### Sub-users — `client.sub_users`

```python
users = client.sub_users.list()                 # meta: account traffic totals
user = client.sub_users.get("6f1c...")          # by uuid
user = client.sub_users.create(
    proxy_password="Str0ngPassw0rd",            # 9–40 letters and digits
    traffic_limit=proxyhat.gb(10),              # bytes; 0 = cut off
    name="team-a", notes="EU scraping", sub_user_group_id=None,
)
client.sub_users.update(user.uuid, traffic_limit=proxyhat.gb(20), name="team-a-eu")
client.sub_users.reset_usage([user.uuid])
client.sub_users.bulk_move_to_group([user.uuid], sub_user_group_id="grp-uuid")  # None = ungroup
client.sub_users.bulk_delete([user.uuid])
client.sub_users.delete(user.uuid)              # unused cap goes back to your balance
```

`create`, `update`, `delete` and `bulk_delete` accept `twofa_code=` for accounts with 2FA.

### Sub-user groups — `client.sub_user_groups`

```python
groups = client.sub_user_groups.list()
g = client.sub_user_groups.create(name="EU", description="European scrapers")
g = client.sub_user_groups.get(g.id)            # list + filter: the API has no single-group route
client.sub_user_groups.update(g.id, name="Europe")
client.sub_user_groups.delete(g.id)
```

### Proxy presets — `client.proxy_presets`

```python
presets = client.proxy_presets.list()
p = client.proxy_presets.create(name="US mobile", data={"country": "us", "connection_type": "mobile"})
p = client.proxy_presets.get(p.id)              # list + filter
client.proxy_presets.update(p.id, name="US mobile sticky")
client.proxy_presets.delete(p.id)
```

### Proxy descriptors — `client.proxy_descriptors`

The server builds the connection for a sub-user (URL, host, port, username, password):

```python
d = client.proxy_descriptors.create(
    sub_user_uuid=user.uuid, protocol="socks5",
    country="us", region="texas", city="dallas",
    connection_type="mobile", ipv4_only=True,
    mode="sticky", ttl="30m", filter="filter-high",
)
print(d.url)
```

For sticky sessions, use `ttl="30m"`, `ttl="12h"` or `ttl_seconds` (60–86400).
The descriptor accepts `filter-high`, `filter-high-speed-fast`, `filter-medium` (default),
`filter-medium-speed-fast` and `none`.

### Saved connections and proxy tests

Each descriptor includes a `connection_id` and `connection_expires_at`. Reuse the ID with
`client.proxy_descriptors.create(connection_id=...)` or test it through the gateway.
Pass the protocol again for SOCKS5. The default is HTTP.

```python
result = client.proxy_tests.create(
    connection_id=d.connection_id, protocol=d.protocol,
    mode="summary", budget={"max_attempts": 1},
)
if result.observed:
    print(result.observed.ip, result.observed.country, result.timing.latency_ms)
elif result.error:
    print(result.error.message)
```

Tests use the sub-user's traffic. Summary mode can reuse a successful result from the last
10 minutes. To retry the same request, pass the same `idempotency_key` each time. You can also
pass descriptor fields directly to `proxy_tests.create`. Use `session_mode` for the session
and `mode` for the test. Read results for 90 days with `client.proxy_tests.get(result.operation_id)`.

`client.connections.list()` returns up to 100 active connections. Use `status="all"` to include
expired and revoked ones. `client.connections.get(id)` reads one and `client.connections.revoke(id)`
disables reuse of its ID. Existing proxy URLs keep working.

### Analytics — `client.analytics`

All analytics calls are `POST` with an integer `period`: `1` = 24 hours, `2` = 7 days,
`3` = 30 days, `4` = 90 days.

```python
t = client.analytics.traffic(period=2)                     # time series, bytes
total = client.analytics.traffic_total(period=3)           # .total and .previous
r = client.analytics.requests(period=1, user="6f1c...")    # one sub-user
client.analytics.requests_total(period=1)
top = client.analytics.domain_breakdown(period=2, limit=50, timezone="Europe/Berlin")
```

Every call also accepts `timezone=` and `agent=`. Use `agent=` to filter by connection scope
(`"you"`, `"client:<uuid>"` or `"key:<id>"`).

### Locations — `client.locations`

```python
client.locations.countries(connection_type="mobile")
client.locations.regions(country_code="us")
client.locations.cities(country_code="us", region_code="california", name="los")
client.locations.isps(country_code="de")
client.locations.zipcodes(country_code="us", city_code="new_york", limit=100)
```

All take `name`, `code`, `connection_type`, `availability`, `limit` (≤ 500) and `offset`.

### Plans and prices — `client.plans`

```python
client.plans.regular_options()                 # traffic packs at your prices; .gb is float GB
client.plans.subscription_plans(period="monthly")
client.plans.get_regular("starter")
client.plans.get_subscription("pro")
client.plans.isp("plan-id", renew_proxy_id=None)
client.plans.pricing_regular()                 # public list prices
client.plans.pricing_subscriptions(period="annual")
```

### Payments — `client.payments`

```python
checkout = client.payments.create(gate="card", type="regular", plan_id="starter")
print(checkout.checkout_url)                   # send the customer here

client.payments.create(
    gate="crypto", cryptocurrency_code="usdt_tron",    # crypto needs a coin
    type="isp", plan_id="isp-plan-id", quantity=2, auto_renew=True,
    use_credit=True, coupon_code="SPRING",
)

status = client.payments.check(checkout.payment_id)   # created / completed / failed / expired / ...
if status.status == "completed":
    print(status.traffic)                              # bytes credited
details = client.payments.get(checkout.payment_id)    # PaymentDetails; fields depend on the gate
history = client.payments.list()                      # money fields are strings like "$12.50"
client.payments.cryptocurrencies(gate="crypto")
client.payments.geo()                                 # country, offered methods, discounts
pdf = client.payments.invoice(checkout.payment_id).content
```

`gate`: `card`, `payhot`, `crypto`, `crypto_setype`, `sbp`. `type`: `regular`, `subscription`,
`isp`. A refusal comes as a `ValidationError` with `e.code` set.

### Subscription — `client.subscription`

```python
client.subscription.billing_portal()           # {"portal_url": ...} to manage the card
client.subscription.cancel()                   # {"access_until": ...}: traffic stays until then
```

### ISP proxies — `client.isp_proxies`, `client.isp_store`, `client.isp_subscriptions`

```python
proxies = client.isp_proxies.list()
p = client.isp_proxies.get("proxy-id")
client.isp_proxies.update_notes("proxy-id", "checkout bot")
client.isp_proxies.test("proxy-id")
client.isp_proxies.history()

client.isp_store.catalog()
client.isp_store.tariff_request("plan-id")
client.isp_subscriptions.cancel("subscription-id")
```

Buy ISP proxies with `payments.create(type="isp", ...)`.

### Reseller API — `client.reseller`

For partners who resell ProxyHat ISP proxies from a prepaid balance.

```python
import os

client.reseller.apply("Acme Proxies", website="https://acme.example", expected_volume="100/mo")
acct = client.reseller.account()               # balance_usd, discount_pct, ...

plans = client.reseller.catalog.list()
plan = client.reseller.catalog.get(plans[0].id)
quote = client.reseller.orders.quote(plan.id, quantity=5)

order_key = os.environ["ORDER_KEY"].strip()
if not order_key:
    raise ValueError("ORDER_KEY must be nonblank")
order = client.reseller.orders.create(plan.id, quantity=5, external_ref="cust-42", idempotency_key=order_key)
order = client.reseller.orders.get(order.id)   # status: pending → provisioning → fulfilled
page = client.reseller.orders.list(status="fulfilled", page=1, per_page=50)

px = client.reseller.proxies.list(external_ref="cust-42", expiring_within_days=7)
client.reseller.proxies.update(px.data[0].id, notes="renew monthly", auto_renew=True)
client.reseller.proxies.renew(px.data[0].id)
client.reseller.proxies.test(px.data[0].id)

client.reseller.topups.create(100.0, cryptocurrency_code="usdt_tron")
client.reseller.topups.list(status="completed")
client.reseller.ledger.list(type="purchase", from_="2026-12-01", to="2026-12-31")

client.reseller.webhook.update("https://acme.example/hooks/proxyhat")
client.reseller.webhook.get()
client.reseller.webhook.deliveries()
client.reseller.webhook.rotate_secret()
```

Save a unique key for each purchase before running [the reseller example](examples/reseller_order.py)
and set `ORDER_KEY` to that value. A timeout can hide a successful charge. Rerun with the same
key and arguments to avoid buying twice. Use a fresh key for a new purchase.

For both `orders.create()` and `proxies.renew()`, pass the same `idempotency_key=` when repeating
a call. The SDK generates a fresh key per call if you omit it. A low balance raises
`PaymentRequiredError`, a sold-out plan `ConflictError`.

### Account — `client.auth`, `client.profile`, `client.coupons`

```python
me = client.auth.user()
client.profile.get_preferences()
client.profile.update_preferences(language="en", timezone="UTC")
keys = client.profile.list_api_keys()
new = client.profile.create_api_key(name="ci")    # new.plain_text_token is shown once
client.profile.regenerate_api_key(new.id)
client.profile.delete_api_key(new.id)

client.coupons.validate("SPRING", plan_id="starter")
client.coupons.redeem("FREE-1GB")
```

When creating or regenerating a key with the `reseller` ability, pass `current_password=`.
If 2FA is enabled, also pass `twofa_code=`.

`auth.login()` / `auth.register()` exist for completeness; with an API key you do not need them.

### Tools and geo facts — `client.tools`, `client.geo`

```python
client.tools.ip_info("8.8.8.8")                    # your own IP when omitted
client.tools.proxy_check(["http://user:pass@1.2.3.4:8080"])
client.geo.summary()
client.geo.facts("us")
```

`proxy_check` may require a Cloudflare Turnstile token (`cf_turnstile_token=`) when the server has
bot protection switched on.

## Raw requests

For an endpoint the SDK does not wrap yet:

```python
data = client.request("GET", "/some/endpoint", params={"a": 1})
resp = client.request_raw("GET", "/payments/<id>/invoice", params={"format": "html"})
```

Paths are relative to `base_url` (`https://api.proxyhat.com/v1`); the same retry rules apply.

## Examples

Runnable scripts in [`examples/`](examples/): list sub-users, create a capped sub-user, build a
proxy URL and fetch through it, check a payment, place a reseller order.

## Development

```bash
pip install -e ".[dev]"
ruff check src tests scripts examples && ruff format --check src tests scripts examples
python scripts/gen_async.py --check
pytest -q
```

See [AGENTS.md](AGENTS.md) before changing the SDK.

## License

MIT
