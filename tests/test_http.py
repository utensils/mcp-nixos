"""Tests for the shared stateless HTTP session and retry policy."""

import socket
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pytest
import requests
from mcp_nixos.utils import _ERROR_BODY_DRAIN_LIMIT, HTTP
from requests.adapters import HTTPAdapter
from urllib3.util import connection as urllib3_connection


@contextmanager
def _local_server(respond):
    """Serve GET and POST with ``respond(handler, request_number)``; yield the URL and requests seen."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            seen.append(self.command)
            respond(self, len(seen))

        do_POST = do_GET

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/", seen
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.unit
def test_http_session_pool_and_retry_configuration():
    """Adapter covers all distinct origins and uses explicit retry bounds."""
    adapter = HTTP.get_adapter("https://search.nixos.org")
    assert isinstance(adapter, HTTPAdapter)
    assert adapter._pool_connections >= 16
    retry = adapter.max_retries
    assert retry.total == 2
    assert retry.connect == 0
    assert retry.read == 1
    assert retry.other == 0
    assert retry.allowed_methods == frozenset({"GET", "HEAD", "POST"})
    assert retry.status_forcelist == (502, 503, 504)


@pytest.mark.unit
@pytest.mark.parametrize("method", ["GET", "POST"])
def test_http_session_retries(method):
    """A 503 is retried at once, whatever Retry-After asks for."""

    def respond(handler, number):
        handler.send_response(503 if number == 1 else 200)
        handler.send_header("Retry-After", "30")
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    with _local_server(respond) as (url, seen):
        started = time.monotonic()
        assert HTTP.request(method, url, timeout=5).status_code == 200
        assert time.monotonic() - started < 10
    assert seen == [method, method]


@pytest.mark.unit
def test_http_session_returns_the_last_server_error():
    """When every attempt fails, callers still get the response for raise_for_status()."""

    def respond(handler, _number):
        handler.send_response(503)
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    with _local_server(respond) as (url, seen):
        with pytest.raises(requests.HTTPError):
            HTTP.get(url, timeout=5).raise_for_status()
    assert len(seen) == 3


@pytest.mark.unit
def test_http_session_no_retry_when_an_error_stalls():
    """A 503 that stops halfway through its body is one request and stays a Timeout."""
    done = threading.Event()

    def respond(handler, _number):
        handler.send_response(503)
        handler.send_header("Content-Length", "10")
        handler.end_headers()
        handler.wfile.write(b"half")
        done.wait(10)

    with _local_server(respond) as (url, seen):
        try:
            with pytest.raises(requests.Timeout):
                HTTP.get(url, timeout=0.3)
        finally:
            done.set()
    assert len(seen) == 1


@pytest.mark.unit
def test_http_session_retries_a_cut_off_error():
    """A 503 whose connection closes halfway through its body is still retried."""

    def respond(handler, number):
        handler.send_response(503 if number == 1 else 200)
        handler.send_header("Content-Length", "10" if number == 1 else "0")
        handler.end_headers()
        if number == 1:
            handler.wfile.write(b"half")

    with _local_server(respond) as (url, seen):
        assert HTTP.get(url, timeout=5).status_code == 200
    assert len(seen) == 2


@pytest.mark.unit
def test_http_session_no_read_retry():
    """A slow answer is one request and stays a Timeout."""
    done = threading.Event()
    with _local_server(lambda _handler, _number: done.wait(10)) as (url, seen):
        try:
            with pytest.raises(requests.Timeout):
                HTTP.get(url, timeout=0.3)
        finally:
            done.set()
    assert len(seen) == 1


@pytest.mark.unit
def test_http_session_does_not_store_or_replay_cookies():
    """Set-Cookie headers are rejected so the shared session stays stateless and thread-safe."""
    cookies_seen: list[str | None] = []

    def respond(handler, number):
        cookies_seen.append(handler.headers.get("Cookie"))
        handler.send_response(200)
        if number == 1:
            handler.send_header("Set-Cookie", "session=secret; Path=/")
        handler.send_header("Content-Length", "0")
        handler.end_headers()

    with _local_server(respond) as (url, _seen):
        assert HTTP.get(url, timeout=5).status_code == 200
        assert HTTP.get(url, timeout=5).status_code == 200

    assert cookies_seen == [None, None]
    assert len(HTTP.cookies) == 0


@pytest.mark.unit
def test_http_session_no_retry_on_connection_refused():
    """connect=0 makes exactly one connection attempt on unreachable endpoints."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        unused_port = probe.getsockname()[1]

        attempts = 0
        real_create_connection = urllib3_connection.create_connection

        def counting_create_connection(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            return real_create_connection(*args, **kwargs)

        with patch.object(urllib3_connection, "create_connection", side_effect=counting_create_connection):
            with pytest.raises(requests.ConnectionError):
                HTTP.get(f"http://127.0.0.1:{unused_port}/", timeout=2)

    assert attempts == 1


@pytest.mark.unit
def test_http_session_caps_error_body_drain():
    """An oversized 503 body aborts draining at the cap and retries on a fresh socket."""
    total_size = _ERROR_BODY_DRAIN_LIMIT * 20
    bytes_sent = 0
    done = threading.Event()

    def respond(handler, number):
        nonlocal bytes_sent
        if number == 1:
            handler.send_response(503)
            handler.send_header("Content-Length", str(total_size))
            handler.end_headers()
            chunk = b"x" * 65_536
            try:
                while bytes_sent < total_size and not done.is_set():
                    handler.wfile.write(chunk)
                    handler.wfile.flush()
                    bytes_sent += len(chunk)
            except OSError:
                pass
        else:
            handler.send_response(200)
            handler.send_header("Content-Length", "2")
            handler.end_headers()
            handler.wfile.write(b"ok")

    with _local_server(respond) as (url, seen):
        try:
            resp = HTTP.get(url, timeout=5)
            assert resp.status_code == 200
            assert resp.text == "ok"
        finally:
            done.set()

    assert seen == ["GET", "GET"]
    assert bytes_sent < total_size


@pytest.mark.unit
def test_http_session_retries_stale_keepalive_disconnect():
    """A pooled keep-alive socket closed by the peer (RemoteDisconnected) is retried once."""
    connections = 0
    errors: list[Exception] = []

    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("127.0.0.1", 0))
    server.listen(4)
    port = server.getsockname()[1]

    def _read_request(conn: socket.socket) -> bytes:
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(4096)
            if not chunk:
                break
            data += chunk
        return data

    def serve() -> None:
        nonlocal connections
        try:
            server.settimeout(5)
            # First connection: serve 200 with keep-alive, then drop when reused.
            conn1, _ = server.accept()
            connections += 1
            with conn1:
                conn1.settimeout(5)
                _read_request(conn1)
                conn1.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: keep-alive\r\n\r\nok")
                # Wait for the full second request on the pooled socket, then close cleanly (FIN) without replying.
                _read_request(conn1)

            # Second connection (transparent retry): serve 200.
            conn2, _ = server.accept()
            connections += 1
            with conn2:
                conn2.settimeout(5)
                _read_request(conn2)
                conn2.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\nConnection: close\r\n\r\nfixed")
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{port}/"
        first = HTTP.get(url, timeout=5)
        assert first.status_code == 200
        assert first.text == "ok"

        second = HTTP.get(url, timeout=5)
        assert second.status_code == 200
        assert second.text == "fixed"
    finally:
        thread.join(timeout=5)
        server.close()

    assert not errors
    assert connections == 2
