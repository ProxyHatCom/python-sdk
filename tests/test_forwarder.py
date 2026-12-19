"""Local forwarder tests against fake upstream proxies on 127.0.0.1 — no network, no real gateway."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import os
import signal
import socket
import struct
import time
import warnings

import pytest

from proxyhat import forwarder
from proxyhat.forwarder import (
    LocalForwarder,
    acquire_local_proxy,
    local_forwarder_enabled,
    release_local_proxy,
)

USER, PASSWORD = "user-country-us", "s3cret:pw"
AUTH = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()


class Origin:
    """Echo server: what the tunnel's far end receives comes back upper-cased."""

    async def __aenter__(self) -> Origin:
        self.server = await asyncio.start_server(self._on, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc: object) -> None:
        self.server.close()

    async def _on(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        with contextlib.suppress(Exception):
            while data := await r.read(65536):
                w.write(data.upper())
                await w.drain()
        w.close()


class HttpUpstream:
    """A gateway stand-in: HTTP CONNECT and plain HTTP with Basic proxy auth."""

    def __init__(self, status: bytes = b"200 Connection established") -> None:
        self.status = status
        self.heads: list[bytes] = []

    async def __aenter__(self) -> HttpUpstream:
        self.server = await asyncio.start_server(self._on, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc: object) -> None:
        self.server.close()

    async def _on(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        head = await r.readuntil(b"\r\n\r\n")
        self.heads.append(head)
        line = head.split(b"\r\n", 1)[0]
        if not line.startswith(b"CONNECT "):
            # Plain HTTP: answer once, then close (the forwarder asked for Connection: close).
            w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nplain")
            await w.drain()
            w.close()
            return
        if self.status[:3] != b"200":
            w.write(b"HTTP/1.1 " + self.status + b"\r\nContent-Length: 4\r\n\r\nnope")
            await w.drain()
            w.close()
            return
        host, _, port = line.split(b" ")[1].decode().rpartition(":")
        ur, uw = await asyncio.open_connection(host.strip("[]"), int(port))
        w.write(b"HTTP/1.1 " + self.status + b"\r\n\r\n")
        await w.drain()
        await asyncio.gather(_relay(r, uw), _relay(ur, w))


class Socks5Upstream:
    """RFC 1928 server with username/password auth (RFC 1929), or none when ``auth=False``."""

    def __init__(self, auth: bool = True) -> None:
        self.auth = auth
        self.seen: list[tuple[str, str, int]] = []  # (user:pass, host, port)

    async def __aenter__(self) -> Socks5Upstream:
        self.server = await asyncio.start_server(self._on, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc: object) -> None:
        self.server.close()

    async def _on(self, r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        _, n = await r.readexactly(2)
        methods = await r.readexactly(n)
        creds = ""
        if self.auth:
            if 2 not in methods:
                w.write(b"\x05\xff")
                w.close()
                return
            w.write(b"\x05\x02")
            await r.readexactly(1)
            user = (await r.readexactly((await r.readexactly(1))[0])).decode()
            pw = (await r.readexactly((await r.readexactly(1))[0])).decode()
            creds = f"{user}:{pw}"
            ok = creds == f"{USER}:{PASSWORD}"
            w.write(b"\x01" + (b"\x00" if ok else b"\x01"))
            if not ok:
                w.close()
                return
        else:
            w.write(b"\x05\x00")
        _, _, _, atyp = await r.readexactly(4)
        if atyp == 3:
            host = (await r.readexactly((await r.readexactly(1))[0])).decode()
        else:
            host = socket.inet_ntop(
                socket.AF_INET if atyp == 1 else socket.AF_INET6, await r.readexactly(4 if atyp == 1 else 16)
            )
        (port,) = struct.unpack("!H", await r.readexactly(2))
        self.seen.append((creds, host, port))
        target = "127.0.0.1" if host == "origin.test" else host
        ur, uw = await asyncio.open_connection(target, port)
        w.write(b"\x05\x00\x00\x01" + socket.inet_aton("0.0.0.0") + b"\x00\x00")
        await w.drain()
        await asyncio.gather(_relay(r, uw), _relay(ur, w))


async def _relay(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    with contextlib.suppress(Exception):
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
        w.write_eof()


async def _connect_via(fwd: LocalForwarder, authority: str) -> tuple[bytes, asyncio.StreamReader, asyncio.StreamWriter]:
    r, w = await asyncio.open_connection("127.0.0.1", fwd.port)
    w.write(f"CONNECT {authority} HTTP/1.1\r\nHost: {authority}\r\n\r\n".encode())
    await w.drain()
    head = await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 5)
    return head, r, w


async def test_connect_through_http_gateway_adds_credentials():
    async with Origin() as origin, HttpUpstream() as up:
        with LocalForwarder(f"http://127.0.0.1:{up.port}", USER, PASSWORD) as fwd:
            assert fwd.server == f"http://127.0.0.1:{fwd.port}"
            head, r, w = await _connect_via(fwd, f"127.0.0.1:{origin.port}")
            assert head.startswith(b"HTTP/1.1 200")
            w.write(b"hello")
            await w.drain()
            assert await asyncio.wait_for(r.readexactly(5), 5) == b"HELLO"
            w.close()
        assert f"Proxy-Authorization: {AUTH}".encode() in up.heads[0]
        assert up.heads[0].startswith(f"CONNECT 127.0.0.1:{origin.port} HTTP/1.1".encode())


async def test_scheme_less_server_and_credentials_in_url():
    async with Origin() as origin, HttpUpstream() as up:
        server = f"user-country-us:s3cret%3Apw@127.0.0.1:{up.port}"
        with LocalForwarder(server) as fwd:
            head, _, w = await _connect_via(fwd, f"127.0.0.1:{origin.port}")
            w.close()
        assert head.startswith(b"HTTP/1.1 200")
        assert f"Proxy-Authorization: {AUTH}".encode() in up.heads[0]


async def test_no_username_sends_no_proxy_authorization():
    async with Origin() as origin, HttpUpstream() as up:
        with LocalForwarder(f"http://127.0.0.1:{up.port}") as fwd:
            head, _, w = await _connect_via(fwd, f"127.0.0.1:{origin.port}")
            w.close()
        assert head.startswith(b"HTTP/1.1 200")
        assert b"proxy-authorization" not in up.heads[0].lower()


@pytest.mark.parametrize(
    "status", [b"402 Payment Required", b"407 Proxy Authentication Required", b"503 Service Unavailable"]
)
async def test_gateway_refusal_status_reaches_the_browser(status):
    async with HttpUpstream(status) as up:
        with LocalForwarder(f"http://127.0.0.1:{up.port}", USER, PASSWORD) as fwd:
            head, _, w = await _connect_via(fwd, "example.com:443")
            w.close()
    assert head.split(b"\r\n", 1)[0] == b"HTTP/1.1 " + status
    assert b"Content-Length: 0" in head


async def test_unreachable_gateway_answers_502():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dead = s.getsockname()[1]
    with LocalForwarder(f"http://127.0.0.1:{dead}", USER, PASSWORD) as fwd:
        head, _, w = await _connect_via(fwd, "example.com:443")
        w.close()
    assert head.startswith(b"HTTP/1.1 502")


@pytest.mark.parametrize("scheme", ["socks5", "socks5h"])
async def test_connect_through_socks5_gateway(scheme):
    async with Origin() as origin, Socks5Upstream() as up:
        with LocalForwarder(f"{scheme}://127.0.0.1:{up.port}", USER, PASSWORD) as fwd:
            head, r, w = await _connect_via(fwd, f"origin.test:{origin.port}")
            assert head.startswith(b"HTTP/1.1 200")
            w.write(b"abc")
            await w.drain()
            assert await asyncio.wait_for(r.readexactly(3), 5) == b"ABC"
            w.close()
            head, _, w = await _connect_via(fwd, f"127.0.0.1:{origin.port}")
            w.close()
    assert up.seen == [
        (f"{USER}:{PASSWORD}", "origin.test", origin.port),
        (f"{USER}:{PASSWORD}", "127.0.0.1", origin.port),
    ]


async def test_socks5_wrong_password_answers_407():
    async with Socks5Upstream() as up:
        with LocalForwarder(f"socks5://127.0.0.1:{up.port}", USER, "wrong") as fwd:
            head, _, w = await _connect_via(fwd, "example.com:443")
            w.close()
    assert head.startswith(b"HTTP/1.1 407")


async def test_socks5_without_auth():
    async with Origin() as origin, Socks5Upstream(auth=False) as up:
        with LocalForwarder(f"socks5://127.0.0.1:{up.port}") as fwd:
            head, _, w = await _connect_via(fwd, f"origin.test:{origin.port}")
            w.close()
    assert head.startswith(b"HTTP/1.1 200")


async def test_plain_http_through_http_gateway():
    async with HttpUpstream() as up:
        with LocalForwarder(f"http://127.0.0.1:{up.port}", USER, PASSWORD) as fwd:
            r, w = await asyncio.open_connection("127.0.0.1", fwd.port)
            w.write(
                b"GET http://example.com/a?b=1 HTTP/1.1\r\nHost: example.com\r\n"
                b"Proxy-Authorization: Basic bm9wZQ==\r\nProxy-Connection: keep-alive\r\nX-Keep: 1\r\n\r\n"
            )
            await w.drain()
            response = await asyncio.wait_for(r.read(), 5)
            w.close()
    assert response.endswith(b"plain")
    head = up.heads[0]
    assert head.startswith(b"GET http://example.com/a?b=1 HTTP/1.1\r\n")
    assert head.count(b"Proxy-Authorization") == 1 and f"Proxy-Authorization: {AUTH}".encode() in head
    assert b"Proxy-Connection" not in head and b"X-Keep: 1" in head and b"Connection: close" in head


async def test_plain_http_through_socks5_uses_origin_form():
    received: list[bytes] = []

    async def origin_http(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        received.append(await r.readuntil(b"\r\n\r\n"))
        w.write(b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")
        await w.drain()
        w.close()

    origin = await asyncio.start_server(origin_http, "127.0.0.1", 0)
    port = origin.sockets[0].getsockname()[1]
    try:
        async with Socks5Upstream() as up:
            with LocalForwarder(f"socks5://127.0.0.1:{up.port}", USER, PASSWORD) as fwd:
                r, w = await asyncio.open_connection("127.0.0.1", fwd.port)
                w.write(f"GET http://origin.test:{port}/x?y HTTP/1.1\r\nHost: origin.test\r\n\r\n".encode())
                await w.drain()
                response = await asyncio.wait_for(r.read(), 5)
                w.close()
    finally:
        origin.close()
    assert response.startswith(b"HTTP/1.1 204")
    assert received[0].startswith(b"GET /x?y HTTP/1.1\r\n")


async def test_plain_https_url_is_rejected():
    async with HttpUpstream() as up:
        with LocalForwarder(f"http://127.0.0.1:{up.port}", USER, PASSWORD) as fwd:
            r, w = await asyncio.open_connection("127.0.0.1", fwd.port)
            w.write(b"GET https://example.com/ HTTP/1.1\r\nHost: example.com\r\n\r\n")
            await w.drain()
            response = await asyncio.wait_for(r.read(), 5)
            w.close()
    assert response.startswith(b"HTTP/1.1 400")
    assert up.heads == []


async def _plain_get_via(reply: bytes) -> bytes:
    """Send one plain-HTTP GET through a forwarder whose gateway answers ``reply`` and closes."""

    async def gateway(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        await r.readuntil(b"\r\n\r\n")
        w.write(reply)
        await w.drain()
        w.close()

    server = await asyncio.start_server(gateway, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        with LocalForwarder(f"http://127.0.0.1:{port}", USER, PASSWORD) as fwd:
            r, w = await asyncio.open_connection("127.0.0.1", fwd.port)
            w.write(b"GET http://example.com/ HTTP/1.1\r\nHost: example.com\r\n\r\n")
            await w.drain()
            response = await asyncio.wait_for(r.read(), 5)
            w.close()
    finally:
        server.close()
    return response


async def test_plain_response_tells_the_browser_the_connection_closes():
    response = await _plain_get_via(
        b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: keep-alive\r\nKeep-Alive: timeout=5\r\n\r\nok"
    )
    assert response == b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"


async def test_interim_responses_pass_and_the_final_one_closes():
    response = await _plain_get_via(
        b"HTTP/1.1 103 Early Hints\r\nLink: </a.css>; rel=preload\r\n\r\n"
        b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: keep-alive\r\n\r\nok"
    )
    assert response == (
        b"HTTP/1.1 103 Early Hints\r\nLink: </a.css>; rel=preload\r\n\r\n"
        b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok"
    )


async def test_large_response_head_is_forwarded():
    cookies = b"".join(b"Set-Cookie: c%d=%s\r\n" % (i, b"x" * 1000) for i in range(100))  # ~100 KB
    response = await _plain_get_via(b"HTTP/1.1 200 OK\r\n" + cookies + b"Content-Length: 2\r\n\r\nok")
    assert response.startswith(b"HTTP/1.1 200 OK\r\n" + cookies) and response.endswith(b"\r\n\r\nok")


async def test_slow_reader_gets_the_whole_plain_response():
    payload = bytes(range(256)) * (16 * 1024)  # 4 MiB
    head = f"HTTP/1.1 200 OK\r\nContent-Length: {len(payload)}\r\n\r\n".encode()

    async def gateway(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
        await r.readuntil(b"\r\n\r\n")
        w.write(head + payload)
        await w.drain()
        w.close()

    server = await asyncio.start_server(gateway, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        with LocalForwarder(f"http://127.0.0.1:{port}", USER, PASSWORD) as fwd:
            # Small kernel buffers (accepted sockets inherit the listener's), so the end of
            # the response waits in the forwarder's own write buffer when the upstream closes.
            fwd._server.sockets[0].setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)  # type: ignore[union-attr]
            sock = socket.socket()
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
            sock.setblocking(False)
            await asyncio.get_running_loop().sock_connect(sock, ("127.0.0.1", fwd.port))
            r, w = await asyncio.open_connection(sock=sock, limit=4096)
            w.write(b"GET http://example.com/big HTTP/1.1\r\nHost: example.com\r\n\r\n")
            await w.drain()
            await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 5)
            got = bytearray()
            while chunk := await asyncio.wait_for(r.read(16384), 10):
                got += chunk
                await asyncio.sleep(0.001)
            w.close()
    finally:
        server.close()
    assert len(got) == len(payload) and got == payload


@pytest.mark.skipif(not hasattr(os, "fork"), reason="needs fork()")
async def test_fork_child_does_not_keep_the_parents_sockets_open():
    async with Origin() as origin, HttpUpstream() as up:
        fwd = LocalForwarder(f"http://127.0.0.1:{up.port}", USER, PASSWORD)
        _, r, w = await _connect_via(fwd, f"127.0.0.1:{origin.port}")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)  # "multi-threaded, use of fork()"
            pid = os.fork()
        if pid == 0:  # the child only waits; its copies of the sockets must not matter
            time.sleep(30)
            os._exit(0)
        try:
            await asyncio.get_running_loop().run_in_executor(None, fwd.close)
            assert await asyncio.wait_for(r.read(), 3) == b""  # FIN reached the client
            with pytest.raises(OSError):
                await asyncio.open_connection("127.0.0.1", fwd.port)
        finally:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
            w.close()


async def test_close_drops_open_tunnels_and_stops_listening():
    async with Origin() as origin, HttpUpstream() as up:
        fwd = LocalForwarder(f"http://127.0.0.1:{up.port}", USER, PASSWORD)
        _, r, w = await _connect_via(fwd, f"127.0.0.1:{origin.port}")
        await asyncio.get_running_loop().run_in_executor(None, fwd.close)
        assert fwd.closed
        assert await asyncio.wait_for(r.read(), 5) == b""
        w.close()
        with pytest.raises(OSError):
            await asyncio.open_connection("127.0.0.1", fwd.port)
        fwd.close()  # a second close is a no-op


async def test_async_context_manager():
    async with Origin() as origin, HttpUpstream() as up:
        async with LocalForwarder(f"http://127.0.0.1:{up.port}", USER, PASSWORD) as fwd:
            head, _, w = await _connect_via(fwd, f"127.0.0.1:{origin.port}")
            w.close()
        assert fwd.closed
    assert head.startswith(b"HTTP/1.1 200")


def test_forwarders_share_one_thread():
    a = LocalForwarder("http://127.0.0.1:1", USER, PASSWORD)
    b = LocalForwarder("socks5://127.0.0.1:1", USER, PASSWORD)
    try:
        assert a._runtime is b._runtime and a.port != b.port
    finally:
        a.close()
        b.close()


def test_acquire_reuses_and_release_counts_references():
    one = acquire_local_proxy("http://127.0.0.1:1", USER, PASSWORD)
    two = acquire_local_proxy("127.0.0.1:1", USER, PASSWORD)
    other = acquire_local_proxy("http://127.0.0.1:1", "user-country-de", PASSWORD)
    try:
        assert one == two and one != other
        port = int(one.rsplit(":", 1)[1])
        release_local_proxy(one)
        socket.create_connection(("127.0.0.1", port), 2).close()  # still one reference
        release_local_proxy(two)
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", port), 2)
        release_local_proxy(two)  # unknown now: ignored
        again = acquire_local_proxy("http://127.0.0.1:1", USER, PASSWORD)  # a fresh forwarder
        socket.create_connection(("127.0.0.1", int(again.rsplit(":", 1)[1])), 2).close()
        release_local_proxy(again)
    finally:
        release_local_proxy(other)


@pytest.mark.parametrize(
    ("value", "enabled"),
    [(None, True), ("", True), ("1", True), ("0", False), ("false", False), (" OFF ", False), ("no", False)],
)
def test_local_forwarder_enabled(monkeypatch, value, enabled):
    if value is None:
        monkeypatch.delenv("PROXYHAT_LOCAL_FORWARDER", raising=False)
    else:
        monkeypatch.setenv("PROXYHAT_LOCAL_FORWARDER", value)
    assert local_forwarder_enabled() is enabled


@pytest.mark.parametrize(
    ("server", "expected"),
    [
        ("gate.proxyhat.com:8080", ("http", "gate.proxyhat.com", 8080)),
        ("http://gate.proxyhat.com", ("http", "gate.proxyhat.com", 8080)),
        ("socks5://gate.proxyhat.com", ("socks5", "gate.proxyhat.com", 1080)),
        ("socks5h://gate.proxyhat.com:1080", ("socks5", "gate.proxyhat.com", 1080)),
        ("HTTP://Gate.ProxyHat.com:8443", ("http", "gate.proxyhat.com", 8443)),
    ],
)
def test_upstream_parse(server, expected):
    up = forwarder._Upstream.parse(server, None, None)
    assert (up.scheme, up.host, up.port) == expected


@pytest.mark.parametrize("server", ["https://gate.proxyhat.com:8443", "ftp://x", "http://"])
def test_upstream_parse_rejects(server):
    with pytest.raises(ValueError):
        LocalForwarder(server, USER, PASSWORD)


def test_explicit_credentials_win_over_url():
    up = forwarder._Upstream.parse("http://a:b@gate.proxyhat.com:8080", USER, PASSWORD)
    assert (up.username, up.password) == (USER, PASSWORD)
