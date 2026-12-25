"""Tests for the main entry point in server module."""

import os
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from inspect import signature
from unittest.mock import patch

import pytest
import requests
from mcp_nixos.server import env_bool, main, mcp
from mcp_nixos.utils import HTTP


class TestMainModule:
    """Test the main entry point."""

    @patch("mcp_nixos.server.mcp")
    def test_main_execution(self, mock_mcp):
        mock_mcp.run.return_value = None
        main()
        mock_mcp.run.assert_called_once()

    def test_mcp_exists(self):
        assert mcp is not None


class TestServerImport:
    """Test server module imports."""

    def test_required_attributes(self):
        from mcp_nixos import server

        # Core MCP components
        assert hasattr(server, "mcp")
        assert hasattr(server, "main")

        # MCP tools
        assert hasattr(server, "nix")
        assert hasattr(server, "nix_versions")

        # Helper functions
        assert hasattr(server, "error")
        assert hasattr(server, "es_query")
        assert hasattr(server, "parse_html_options")
        assert hasattr(server, "get_channels")

    def test_main_signature(self):
        sig = signature(main)
        assert len(sig.parameters) == 0
        assert callable(main)


@pytest.mark.unit
class TestEnvBool:
    """Test the env_bool helper function."""

    def test_default_when_unset(self):
        with patch.dict(os.environ, {}, clear=True):
            assert env_bool("MCP_NIXOS_MISSING") is False

    def test_default_true_when_unset(self):
        with patch.dict(os.environ, {}, clear=True):
            assert env_bool("MCP_NIXOS_MISSING", default=True) is True

    @pytest.mark.parametrize("value", ["1", "true", "True", "yes", "y", "on", " true "])
    def test_true_values(self, value):
        with patch.dict(os.environ, {"MCP_TEST": value}):
            assert env_bool("MCP_TEST") is True

    @pytest.mark.parametrize("value", ["0", "false", "no", "n", "off", ""])
    def test_false_values(self, value):
        with patch.dict(os.environ, {"MCP_TEST": value}):
            assert env_bool("MCP_TEST") is False

    @pytest.mark.parametrize("value", ["treu", "2", "nah"])
    def test_invalid_value_raises(self, value):
        with patch.dict(os.environ, {"MCP_TEST": value}):
            with pytest.raises(ValueError, match="must be a boolean"):
                env_bool("MCP_TEST")


@pytest.mark.unit
class TestMainTransport:
    """Test transport selection in main()."""

    @patch("mcp_nixos.server.mcp")
    @patch.dict(os.environ, {}, clear=False)
    def test_stdio_default(self, mock_mcp):
        # Remove transport env var if present
        os.environ.pop("MCP_NIXOS_TRANSPORT", None)
        mock_mcp.run.return_value = None
        main()
        mock_mcp.run.assert_called_once_with()

    @patch("mcp_nixos.server.mcp")
    @patch.dict(os.environ, {"MCP_NIXOS_TRANSPORT": "stdio"})
    def test_stdio_explicit(self, mock_mcp):
        mock_mcp.run.return_value = None
        main()
        mock_mcp.run.assert_called_once_with()

    @patch("mcp_nixos.server.mcp")
    @patch.dict(os.environ, {"MCP_NIXOS_TRANSPORT": "http"})
    def test_http_defaults(self, mock_mcp):
        # Remove optional env vars
        os.environ.pop("MCP_NIXOS_HOST", None)
        os.environ.pop("MCP_NIXOS_PORT", None)
        os.environ.pop("MCP_NIXOS_PATH", None)
        os.environ.pop("MCP_NIXOS_STATELESS_HTTP", None)
        mock_mcp.run.return_value = None
        main()
        mock_mcp.run.assert_called_once_with(
            transport="http", host="127.0.0.1", port=8000, path="/mcp", stateless_http=False
        )

    @patch("mcp_nixos.server.mcp")
    @patch.dict(
        os.environ,
        {
            "MCP_NIXOS_TRANSPORT": "http",
            "MCP_NIXOS_HOST": "0.0.0.0",
            "MCP_NIXOS_PORT": "9090",
            "MCP_NIXOS_PATH": "/api/mcp",
        },
    )
    def test_http_custom(self, mock_mcp):
        os.environ.pop("MCP_NIXOS_STATELESS_HTTP", None)
        mock_mcp.run.return_value = None
        main()
        mock_mcp.run.assert_called_once_with(
            transport="http", host="0.0.0.0", port=9090, path="/api/mcp", stateless_http=False
        )

    @patch("mcp_nixos.server.mcp")
    @patch.dict(os.environ, {"MCP_NIXOS_TRANSPORT": "http", "MCP_NIXOS_STATELESS_HTTP": "1"})
    def test_http_stateless(self, mock_mcp):
        os.environ.pop("MCP_NIXOS_HOST", None)
        os.environ.pop("MCP_NIXOS_PORT", None)
        os.environ.pop("MCP_NIXOS_PATH", None)
        mock_mcp.run.return_value = None
        main()
        mock_mcp.run.assert_called_once_with(
            transport="http", host="127.0.0.1", port=8000, path="/mcp", stateless_http=True
        )

    @patch.dict(os.environ, {"MCP_NIXOS_TRANSPORT": "grpc"})
    def test_invalid_transport_exits(self):
        with pytest.raises(SystemExit, match="1"):
            main()

    @patch.dict(os.environ, {"MCP_NIXOS_TRANSPORT": "http", "MCP_NIXOS_PORT": "abc"})
    def test_invalid_port_exits(self):
        with pytest.raises(SystemExit, match="1"):
            main()

    @pytest.mark.parametrize("port", ["0", "99999"])
    def test_port_out_of_range_exits(self, port):
        with patch.dict(os.environ, {"MCP_NIXOS_TRANSPORT": "http", "MCP_NIXOS_PORT": port}):
            with pytest.raises(SystemExit, match="1"):
                main()

    @pytest.mark.parametrize("path", ["", "no-slash", "//double"])
    def test_invalid_path_exits(self, path):
        with patch.dict(os.environ, {"MCP_NIXOS_TRANSPORT": "http", "MCP_NIXOS_PATH": path}):
            with pytest.raises(SystemExit, match="1"):
                main()


@contextmanager
def _local_server(respond):
    """Serve GET and POST with `respond(handler, request_number)`; yield the URL and the requests seen."""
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
