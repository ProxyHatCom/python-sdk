"""A local proxy without a password that forwards to the ProxyHat gateway with auth.

Why: when a browser automation library answers the proxy's 407 itself (Playwright's
``proxy={"server", "username", "password"}``, nodriver or other CDP ``Fetch.authRequired``
handlers), Chromium restarts a request when an HTTP/2 server sends an ACCEPT_CH frame
(Google, YouTube), and the restarted request is parked forever: navigation hangs until it
times out (microsoft/playwright#40194, closed upstream as not planned). A browser pointed at
a proxy that needs no auth never meets a 407, so the hang cannot happen.

A forwarder listens on ``127.0.0.1`` without auth and adds the gateway credentials on the
way out. All forwarders of a process share one event loop in a daemon thread, so they keep
working while your own event loop is busy and need no running loop to start.

The forwarder has no password: while it runs, any process on this machine can send traffic
through it, billed to your account. It listens on 127.0.0.1 only, so a browser on another
machine or in another container cannot reach it — set ``PROXYHAT_LOCAL_FORWARDER=0`` there.

```python
from proxyhat.forwarder import LocalForwarder

with LocalForwarder("http://gate.proxyhat.com:8080", "user-country-us", "password") as fwd:
    browser = playwright.chromium.launch(proxy={"server": fwd.server})
```
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import ipaddress
import os
import struct
import threading
import weakref
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

__all__ = [
    "LocalForwarder",
    "acquire_local_proxy",
    "local_forwarder_enabled",
    "release_local_proxy",
]

_CONNECT_TIMEOUT = 30.0
_UPSTREAM_LIMIT = 256 * 1024  # response heads up to Chromium's own limit
_FLUSH_TIMEOUT = 30.0  # to hand the last buffered bytes to a slow reader
_HOP_BY_HOP = {b"proxy-authorization", b"proxy-connection", b"connection", b"keep-alive"}


def _response(status: bytes) -> bytes:
    return b"HTTP/1.1 " + status + b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"


def local_forwarder_enabled() -> bool:
    """False when ``PROXYHAT_LOCAL_FORWARDER`` is ``0``, ``false``, ``no`` or ``off``.

    Integrations check this before routing a browser through a local forwarder, so a
    browser that cannot reach this machine's 127.0.0.1 can still use the gateway directly.
    """
    return os.environ.get("PROXYHAT_LOCAL_FORWARDER", "").strip().lower() not in ("0", "false", "no", "off")


@dataclass(frozen=True)
class _Upstream:
    scheme: str  # "http" or "socks5"
    host: str
    port: int
    username: str
    password: str

    @classmethod
    def parse(cls, server: str, username: str | None, password: str | None) -> _Upstream:
        url = urlsplit(server if "://" in server else f"http://{server}")
        scheme = url.scheme.lower()
        if scheme == "socks5h":
            scheme = "socks5"
        if scheme not in ("http", "socks5") or not url.hostname:
            raise ValueError(f"unsupported proxy server {server!r}: use http:// or socks5://")
        user = username if username is not None else unquote(url.username or "")
        pw = password if password is not None else unquote(url.password or "")
        port = url.port or (1080 if scheme == "socks5" else 8080)
        return cls(scheme, url.hostname, port, user, pw)

    def basic_auth(self) -> bytes:
        if not self.username:
            return b""
        token = base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
        return f"Proxy-Authorization: Basic {token}\r\n".encode()


class _UpstreamRefusedError(Exception):
    def __init__(self, response: bytes) -> None:
        super().__init__("upstream refused")
        self.response = response


class _Runtime:
    """One event loop in a daemon thread, shared by every forwarder of the process."""

    _lock = threading.Lock()
    _current: _Runtime | None = None

    def __init__(self) -> None:
        self.pid = os.getpid()
        self.loop = asyncio.new_event_loop()
        thread = threading.Thread(target=self.loop.run_forever, name="proxyhat-forwarder", daemon=True)
        thread.start()

    @classmethod
    def get(cls) -> _Runtime:
        with cls._lock:
            if cls._current is None:
                cls._current = cls()
            return cls._current

    @classmethod
    def _forget(cls) -> None:
        # After fork() the child has the loop object but not its thread.
        cls._lock = threading.Lock()
        cls._current = None

    def run(self, coro, timeout: float | None = None):  # type: ignore[no-untyped-def]
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    def start_server(self, coro, timeout: float):  # type: ignore[no-untyped-def]
        """Like :meth:`run`, but a server that starts after the caller gave up is closed."""
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        try:
            return fut.result(timeout)
        except BaseException:
            # No cancel(): it can lose a server that is created but not yet handed over.
            loop = self.loop

            def _discard(f) -> None:  # type: ignore[no-untyped-def]
                if not f.cancelled() and f.exception() is None:
                    loop.call_soon_threadsafe(f.result().close)

            fut.add_done_callback(_discard)
            raise


class LocalForwarder:
    """A forwarder on ``127.0.0.1``; give ``server`` to the browser instead of the gateway.

    ``server`` is the gateway (``http://gate.proxyhat.com:8080`` or ``socks5://…:1080``;
    credentials may sit in the URL instead of the arguments). Starts at once; ``close()``
    stops it and drops its open connections. Usable as a sync or async context manager.
    """

    def __init__(self, server: str, username: str | None = None, password: str | None = None) -> None:
        self._up = _Upstream.parse(server, username, password)
        self._runtime = _Runtime.get()
        self._tasks: set[asyncio.Task[None]] = set()
        self._writers: set[asyncio.StreamWriter] = set()
        self._closing = False
        self._server: asyncio.base_events.Server | None = self._runtime.start_server(self._start(), 10)
        self.port: int = self._server.sockets[0].getsockname()[1]
        _live.add(self)

    @property
    def server(self) -> str:
        """``http://127.0.0.1:<port>`` — the proxy server for the browser, with no credentials."""
        return f"http://127.0.0.1:{self.port}"

    @property
    def closed(self) -> bool:
        return self._server is None

    def close(self) -> None:
        if self._server is None:
            return
        server, self._server = self._server, None
        if self._runtime.pid != os.getpid():
            return  # a fork() child: the loop thread stayed in the parent
        with contextlib.suppress(Exception):
            self._runtime.run(self._stop(server), 10)

    def _drop_inherited_sockets(self) -> None:
        # In a fork() child: the sockets are copies of the parent's. Point each descriptor
        # at /dev/null, so the parent's close() reaches the peer (FIN, port released) while
        # the child lives, and a later close of the stale socket objects hits nothing.
        server, self._server = self._server, None
        if server is None:
            return
        socks = list(server.sockets)
        for w in list(self._writers):
            with contextlib.suppress(Exception):
                socks.append(w.transport.get_extra_info("socket"))
        null = os.open(os.devnull, os.O_RDWR)
        try:
            for sock in socks:
                with contextlib.suppress(Exception):
                    if sock is not None and sock.fileno() >= 0:
                        os.dup2(null, sock.fileno(), inheritable=False)
        finally:
            os.close(null)

    def __enter__(self) -> LocalForwarder:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    async def __aenter__(self) -> LocalForwarder:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await asyncio.get_running_loop().run_in_executor(None, self.close)

    # -- inside the forwarder loop ---------------------------------------------

    async def _start(self) -> asyncio.base_events.Server:
        return await asyncio.start_server(self._on_client, "127.0.0.1", 0)

    async def _stop(self, server: asyncio.base_events.Server) -> None:
        self._closing = True  # a connection accepted but not yet handled is dropped on start
        server.close()
        for w in list(self._writers):
            w.transport.abort()
        for t in list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        with contextlib.suppress(Exception):
            await asyncio.wait_for(server.wait_closed(), 5)

    async def _on_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self._closing:
            writer.transport.abort()
            return
        task = asyncio.current_task()
        if task is not None:
            self._tasks.add(task)
        self._writers.add(writer)
        up_writer: asyncio.StreamWriter | None = None
        try:
            head = await _read_head(reader)
            if head is None:
                return
            method, target, header_lines = _split_head(head)
            if method == b"CONNECT":
                host, port = _host_port(target.decode("latin-1"), 443)
                up_reader, up_writer = await self._open_tunnel(host, port)
                self._writers.add(up_writer)
                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await writer.drain()
                await asyncio.gather(_pipe(reader, up_writer), _pipe(up_reader, writer))
            else:
                up_reader, up_writer = await self._forward_plain(method, target, header_lines)
                self._writers.add(up_writer)
                # The request body streams up while the response comes back; the upstream
                # closes after one response (Connection: close), which ends the exchange.
                upload = asyncio.ensure_future(_pipe(reader, up_writer))
                try:
                    await _relay_closing_head(up_reader, writer)
                    await _pipe(up_reader, writer)
                finally:
                    upload.cancel()
        except _UpstreamRefusedError as e:
            await _answer(writer, e.response)
        except (OSError, asyncio.IncompleteReadError, asyncio.TimeoutError, ValueError):
            await _answer(writer, _response(b"502 Bad Gateway"))
        finally:
            writers = [w for w in (writer, up_writer) if w is not None]
            try:
                # close() sends what is still buffered (drain() leaves up to the high-water
                # mark queued); abort() would throw the end of a response away.
                for w in writers:
                    w.close()
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(
                        asyncio.gather(*(w.wait_closed() for w in writers), return_exceptions=True),
                        _FLUSH_TIMEOUT,
                    )
            finally:
                for w in writers:
                    self._writers.discard(w)
                    w.transport.abort()
                if task is not None:
                    self._tasks.discard(task)

    async def _open_tunnel(self, host: str, port: int) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        up = self._up
        r, w = await _dial(up)
        try:
            if up.scheme == "socks5":
                await asyncio.wait_for(_socks5_connect(r, w, up, host, port), _CONNECT_TIMEOUT)
                return r, w
            authority = f"[{host}]:{port}" if ":" in host else f"{host}:{port}"
            w.write(f"CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n".encode() + up.basic_auth() + b"\r\n")
            await w.drain()
            head = await asyncio.wait_for(_read_head(r), _CONNECT_TIMEOUT)
            if head is None:
                raise _UpstreamRefusedError(_response(b"502 Bad Gateway"))
            status_line = head.split(b"\r\n", 1)[0]
            parts = status_line.split(b" ", 2)
            if len(parts) < 2 or parts[1] != b"200":
                # Pass the gateway's answer (402, 407, 503, ...) on, without its body.
                status = b" ".join(parts[1:]) if len(parts) >= 2 else b"502 Bad Gateway"
                raise _UpstreamRefusedError(_response(status))
            return r, w
        except BaseException:
            w.transport.abort()
            raise

    async def _forward_plain(
        self, method: bytes, target: bytes, header_lines: list[bytes]
    ) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        url = urlsplit(target.decode("latin-1"))
        if url.scheme.lower() != "http" or not url.hostname:
            raise _UpstreamRefusedError(_response(b"400 Bad Request"))
        kept = [h for h in header_lines if h.split(b":", 1)[0].strip().lower() not in _HOP_BY_HOP]
        # One request per connection: the gateway authenticates each plain-HTTP request.
        tail = b"".join(h + b"\r\n" for h in kept) + b"Connection: close\r\n\r\n"
        up = self._up
        if up.scheme == "socks5":
            r, w = await self._open_tunnel(url.hostname, url.port or 80)
            path = (url.path or "/") + (f"?{url.query}" if url.query else "")
            w.write(method + b" " + path.encode("latin-1") + b" HTTP/1.1\r\n" + tail)
        else:
            r, w = await _dial(up)
            w.write(method + b" " + target + b" HTTP/1.1\r\n" + up.basic_auth() + tail)
        await w.drain()
        return r, w


async def _dial(up: _Upstream) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
    connect = asyncio.open_connection(up.host, up.port, limit=_UPSTREAM_LIMIT)
    return await asyncio.wait_for(connect, _CONNECT_TIMEOUT)


async def _answer(writer: asyncio.StreamWriter, response: bytes) -> None:
    with contextlib.suppress(Exception):
        if not writer.is_closing():
            writer.write(response)
            await asyncio.wait_for(writer.drain(), 5)


async def _read_head(reader: asyncio.StreamReader) -> bytes | None:
    try:
        return await reader.readuntil(b"\r\n\r\n")
    except asyncio.IncompleteReadError as e:
        if not e.partial:
            return None
        raise
    except asyncio.LimitOverrunError:
        raise ValueError("request head too large") from None


async def _relay_closing_head(up_reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Pass interim (1xx) heads through, then the final head with ``Connection: close``.

    The browser must not send a second request on this connection: it would go upstream as
    raw bytes, without auth, to a connection that is already closing.
    """
    while True:
        head = await _read_head(up_reader)
        if head is None:
            raise _UpstreamRefusedError(_response(b"502 Bad Gateway"))
        lines = head[:-4].split(b"\r\n")
        status = lines[0].split(b" ", 2)
        code = status[1] if len(status) > 1 else b""
        if code == b"101" or not code.startswith(b"1"):
            break
        writer.write(head)  # 100 Continue, 103 Early Hints: the final response follows
    if code == b"101":
        writer.write(head)  # switching protocols: the connection is no longer HTTP
        return
    kept = [ln for ln in lines[1:] if ln and ln.split(b":", 1)[0].strip().lower() not in _HOP_BY_HOP]
    writer.write(b"\r\n".join([lines[0], *kept, b"Connection: close"]) + b"\r\n\r\n")


def _split_head(head: bytes) -> tuple[bytes, bytes, list[bytes]]:
    lines = head[:-4].split(b"\r\n")
    parts = lines[0].split(b" ")
    if len(parts) != 3:
        raise ValueError("bad request line")
    return parts[0].upper(), parts[1], [ln for ln in lines[1:] if ln]


def _host_port(authority: str, default: int) -> tuple[str, int]:
    if authority.startswith("["):
        host, _, rest = authority[1:].partition("]")
        return host, int(rest[1:]) if rest.startswith(":") else default
    host, sep, port = authority.rpartition(":")
    if not sep:
        return authority, default
    return host, int(port)


async def _socks5_connect(
    r: asyncio.StreamReader, w: asyncio.StreamWriter, up: _Upstream, host: str, port: int
) -> None:
    w.write(b"\x05\x01" + (b"\x02" if up.username else b"\x00"))
    await w.drain()
    ver, method = await r.readexactly(2)
    if ver != 5 or method not in (0, 2):
        raise _UpstreamRefusedError(_response(b"407 Proxy Authentication Required"))
    if method == 2:
        u, p = up.username.encode(), up.password.encode()
        if len(u) > 255 or len(p) > 255:
            raise ValueError("SOCKS5 username and password are limited to 255 bytes")
        w.write(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
        await w.drain()
        _, status = await r.readexactly(2)
        if status != 0:
            raise _UpstreamRefusedError(_response(b"407 Proxy Authentication Required"))
    try:
        ip = ipaddress.ip_address(host)
        addr = (b"\x01" if ip.version == 4 else b"\x04") + ip.packed
    except ValueError:
        name = host.encode("idna")
        addr = b"\x03" + bytes([len(name)]) + name
    w.write(b"\x05\x01\x00" + addr + struct.pack("!H", port))
    await w.drain()
    _, rep, _, atyp = await r.readexactly(4)
    if rep != 0:
        raise _UpstreamRefusedError(_response(b"502 Bad Gateway"))
    skip = {1: 4, 4: 16}.get(atyp)
    if skip is None:
        skip = (await r.readexactly(1))[0]
    await r.readexactly(skip + 2)


async def _pipe(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
    try:
        while data := await src.read(65536):
            dst.write(data)
            await dst.drain()
        if dst.can_write_eof():
            dst.write_eof()
    except (OSError, RuntimeError):
        # One side broke: drop the other too, or its reader would wait forever.
        dst.transport.abort()


# -- shared forwarders, for integrations that hand out proxy settings ------------

_shared_lock = threading.Lock()
_live: weakref.WeakSet[LocalForwarder] = weakref.WeakSet()
_shared: dict[_Upstream, tuple[LocalForwarder, int]] = {}


def acquire_local_proxy(server: str, username: str | None = None, password: str | None = None) -> str:
    """Return ``http://127.0.0.1:<port>`` of a forwarder to this gateway login.

    The same login gets the same forwarder; each call adds a reference, and
    :func:`release_local_proxy` drops one and stops the forwarder at zero. A forwarder
    nobody releases runs until the process exits.
    """
    key = _Upstream.parse(server, username, password)
    with _shared_lock:
        fwd, refs = _shared.get(key, (None, 0))
        if fwd is None or fwd.closed:
            fwd, refs = LocalForwarder(server, username, password), 0
        _shared[key] = (fwd, refs + 1)
        return fwd.server


def release_local_proxy(local_server: str) -> None:
    """Drop one reference taken by :func:`acquire_local_proxy`; unknown servers are ignored."""
    with _shared_lock:
        for key, (fwd, refs) in list(_shared.items()):
            if fwd.server == local_server:
                if refs > 1:
                    _shared[key] = (fwd, refs - 1)
                    return
                del _shared[key]
                break
        else:
            return
    fwd.close()


def _after_fork_in_child() -> None:
    global _shared_lock
    for fwd in list(_live):
        with contextlib.suppress(Exception):
            fwd._drop_inherited_sockets()
    _live.clear()
    _Runtime._forget()
    _shared_lock = threading.Lock()
    _shared.clear()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork_in_child)
