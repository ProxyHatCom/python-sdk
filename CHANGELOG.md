# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.0] - 2026-12-19

### Added

- `proxyhat.forwarder`: a local proxy on `127.0.0.1` with no password that adds the gateway credentials.
  Point Chromium at it instead of giving the browser library your proxy password: Playwright and CDP
  `Fetch.authRequired` auth hang on Google and YouTube (microsoft/playwright#40194), a forwarder does not.
  `LocalForwarder` for your own code, `acquire_local_proxy` / `release_local_proxy` (one forwarder per login,
  reference-counted) for integrations, and `local_forwarder_enabled()` for the `PROXYHAT_LOCAL_FORWARDER=0`
  opt-out. HTTP and SOCKS5 gateways, standard library only.

## [0.4.0] - 2026-12-16

### Added

- Proxy descriptors return `connection_id` and `connection_expires_at` and accept a saved `connection_id`.
- `client.connections.list`, `get` and `revoke` manage saved connections.
- `client.proxy_tests.create` tests a saved connection or descriptor target with an optional budget
  and idempotency key. `client.proxy_tests.get` reads the result by operation ID.
- `GoneError` for HTTP 410 when a saved connection has expired or been revoked.

## [0.3.0] - 2026-12-16

This release lines the SDK up with the real `api.proxyhat.com/v1`. Several 0.2 methods called paths that do
not exist, or sent bodies the server rejects. Fixing them meant breaking changes, which are marked **Breaking**
below.

### Added

- `profile.create_api_key` and `profile.regenerate_api_key` accept `current_password` and `twofa_code`.
  Keys with the `reseller` ability require the password and, when 2FA is enabled, the code.
- `proxyhat.gb(n)` plus the `GB` / `MB` constants. Traffic is an integer number of **bytes**, with 1 GB = 10^9.
- `client.isp_proxies`: `list`, `history`, `get`, `update_notes`, `test`.
- `client.isp_store`: `catalog`, `tariff_request`.
- `client.isp_subscriptions.cancel`.
- `client.subscription`: `cancel`, `billing_portal`.
- `client.plans`: `regular_options`, `subscription_plans(period)`, `get_regular`, `get_subscription`,
  `isp(id, renew_proxy_id=)`, `pricing_regular`, `pricing_subscriptions(period)`.
- `client.payments.create` takes every field the server accepts: `gate`, `type`, `plan_id`,
  `cryptocurrency_code`, `quantity`, `auto_renew`, `use_credit`, `renew_proxy_id`, `coupon_code`,
  `attribution`, `device_id`. Also added `payments.geo`; `payments.cryptocurrencies` takes an optional `gate`.
- `client.proxy_descriptors.create` takes the full field set.
- `client.reseller`: `account`, `apply`, plus these sub-resources:
  - `catalog`: list, get
  - `ledger`: list
  - `topups`: create, list, get
  - `orders`: quote, create, list, get
  - `proxies`: list, get, update, renew, test
  - `webhook`: get, update, deliveries, rotate_secret

  Order creation and renewal send an `Idempotency-Key` automatically; you can also pass your own.
- `client.tools`: `ip_info`, `proxy_check`. `client.geo`: `facts`, `summary`.
- `client.sub_users.get(uuid)` (`GET /sub-users/{uuid}`) and `sub_users.list(uuid=)`.
- Connection helper:
  - New tokens `isp`, `connection_type` (`type-mobile`), `ipv4_only`, `mode` (`rotating` / `sticky` /
    `norotate`) and `session_id`.
  - A city without a region now raises `ValueError` instead of building a username the gateway rejects.
  - `connection_url(sub_user=…)` checks that the chosen sub-user can actually be used.
- For requests without `twofa_code`, 429 retries honour `Retry-After` on any method.
  502/503/504 and connection errors are
  retried only on GET/PUT/DELETE. The default is `max_retries=2` (`0` turns retries off), and
  `max_retry_wait=60` caps the wait.
- New errors: `BadRequestError` (400), `PaymentRequiredError` (402), `ConflictError` (409),
  `APIConnectionError` and `InvalidResponseError`. Errors expose `code` (e.g. `TRAFFIC_PURCHASE_BLOCKED`,
  `insufficient_balance`), `errors`, `retry_after` and `requires_2fa`.
- `api_key` falls back to the `PROXYHAT_API_KEY` environment variable.
- `ListResult` (a list that also carries the response `meta`) and `Page` (paginated reseller lists).
- `examples/`, `AGENTS.md`, and a contract test that checks every SDK call against the API route list.

### Changed

- The SDK requires `httpx>=0.28` for `socks5h://` proxies and `httpx.Client(proxy=...)`.
- **Breaking:** traffic values (`traffic_limit`, usage fields) are integers in bytes. Strings such as `"5GB"`
  raise `TypeError` before any request is sent. Use `proxyhat.gb(5)`.
- **Breaking:** `sub_users.create` now requires `proxy_password` and `traffic_limit`. The server treats a
  missing limit as 0, which means the sub-user is cut off. `is_traffic_limited` was removed.
- **Breaking:** `sub_users.update` / `delete` send the uuid in both the path and the body, as the server
  requires. `delete` and `bulk_delete` accept `twofa_code`.
- **Breaking:** `sub_users.bulk_move_to_group(ids, sub_user_group_id)`. The second argument was renamed from
  `group_id`, and the body field is now `sub_user_group_id`.
- **Breaking:** `BulkDeleteResponse` fields (`requested`, `deleted`, `skipped`, `not_found`, `failed`) are now
  lists of uuids instead of counts.
- **Breaking:** analytics methods are `POST` and take an integer `period`: 1 = 24h, 2 = 7d, 3 = 30d,
  4 = 90d. They also take `user`, `agent`, `timezone` and `limit`. The string periods and
  `start_date` / `end_date` are gone.
- **Breaking:** location filters are `country_code`, `region_code` and `city_code`, replacing the old
  `country__code`-style kwargs.
- **Breaking:** `payments.create` no longer defaults `gate` to `"crypto"` and no longer requires
  `cryptocurrency_code`. `payments.list` returns `Payment` objects; their money fields are the server's
  strings with thousands separators (for example, `"$1,234.56"`) and `amount_traffic` is in GB.
  `payments.get` returns `PaymentDetails` and `payments.check` returns `PaymentStatus`.
- **Breaking:** `PermissionError` was renamed to `ForbiddenError`, because the old name shadowed the
  builtin. `proxyhat.PermissionError` still works for now but emits a `DeprecationWarning`.
- **Breaking:** `coupons.redeem(code)` takes the code positionally. `profile.update_preferences` takes
  explicit keyword arguments (`language`, `timezone`, `timezone_auto_detect`, `notifications`) instead of
  `**kwargs`. `profile.create_api_key` also accepts `abilities` and `current_password`.
- **Breaking:** Python 3.9 is no longer supported. CI tests 3.10–3.13.
- A 2xx response whose body is not valid JSON now raises `InvalidResponseError` instead of returning `{}`.
- Path parameters are URL-escaped.
- `plans.list_regular` / `list_subscriptions` are kept as deprecated aliases of `regular_options` /
  `subscription_plans`.
- The connection helper still adds no `filter-*` token unless you pass `filter=`, so the gateway default
  applies. Default protocol stays `http` (port 8080); `socks5` uses `socks5h://` (port 1080).
- Releases are published to PyPI by the `publish` job in `ci.yml`, and only from a `v*` tag that matches the
  package version and sits on `main`.

### Removed — never worked against api.proxyhat.com

- `client.two_factor.*`: `status`, `enable`, `confirm`, `disable`, `qr_code`, `recovery_codes`,
  `disable_by_recovery`, `change_password`.
- `client.email.*`: `request_change`, `confirm_change`, `cancel_change`, `resend_verification`.
- Social login: `auth.supported_providers`, `auth.social_accounts`, `auth.disconnect_social`,
  `auth.oauth_redirect`.

These endpoints are not part of the public API, so every call failed.

### Fixed

- Requests containing `twofa_code` are never retried, even after a 429 or a connection error.
- Model representations hide access tokens, API key secrets, proxy passwords and proxy URLs.
- `isp_proxies.test()` raises `APIError` with code `proxy_expired` when the server reports expiry over HTTP 200.
- The offline username builder rejects invalid country, region, city and ISP codes and zero-length TTLs.
- Missing location country codes and country availability now parse as `None`.
- `sub_users.get` called a path that does not exist. It now calls `GET /sub-users/{uuid}`.
- `sub_users.reset_usage` now calls `/sub-users/reset-usage`; it used to call `/sub-users/reset/usage`.
- `sub_users.update` / `delete` were rejected by the server because the body carried no uuid.
- Analytics requests used `GET` and string periods, which the server rejects.
- `payments.create` could not create card or subscription payments.
- Groups and presets `get` now list the items and filter them, because the API has no single-item endpoint
  for them.
- Responses are parsed correctly whether they come as `{success, payload}` / `{success, data}` envelopes, flat
  objects or bare arrays.
- The `User-Agent` is `proxyhat-python/<version>`.
- The reseller purchase example requires a saved `ORDER_KEY` so reruns after a timeout can avoid duplicate charges.
- `sub_users.create()` rejects `traffic_limit=None`. Updates still omit it.
- `connection_url()` skips sub-users with missing or blank proxy usernames and rejects explicit selection.
- Both clients raise immediately when connection backoff exceeds `max_retry_wait`.
- Analytics, location, cryptocurrency, login, registration and preferences models expose the original JSON in `.raw`.

## [0.2.2] - 2026-07-14

### Changed

- README: added a "recommended proxies" callout (tested end-to-end with ProxyHat).

## [0.2.1] - 2026-07-14

### Fixed

- `User-Agent` header now derives from the installed package version (`proxyhat-python/0.2.1`) instead of a hardcoded `0.1.0` string, so it can no longer drift.

## [0.2.0] - 2026-07-13

### Added

- **Proxy connection helpers** — turn an API key or sub-user credentials into a ready proxy URL:
  - `client.connection_url(...)` (sync + async) — picks an active sub-user and builds the gateway URL
  - `build_connection_url()` / `build_proxy_username()` — offline gateway URL/username builder
  - `client.proxy_descriptors.create()` — server-built connection descriptor (`POST /v1/proxy-descriptors`)
- `SubUser.proxy_password` and `SubUser.suspended_at` fields

## [0.1.0] - 2026-02-13

### Added

- Initial release of the ProxyHat Python SDK
- Sync (`ProxyHat`) and async (`AsyncProxyHat`) clients
- Full coverage of ProxyHat API v1 endpoints
- Typed responses using dataclasses
- Comprehensive error handling with typed exceptions
- Pagination support for location endpoints
