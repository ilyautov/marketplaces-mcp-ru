"""Transport selection: stdio by default, Streamable HTTP only when asked.

Test startup with a stand-in and HTTP initialization with the real SDK
in process. Neither test opens a port.
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from mcp.server.fastmcp import FastMCP

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import transport  # noqa: E402


class FakeMCP:
    def __init__(self, host="127.0.0.1", port=8000):
        from mcp.server.transport_security import TransportSecuritySettings

        # What FastMCP builds for its default loopback host.
        sec = TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
        )
        self.settings = SimpleNamespace(host=host, port=port, transport_security=sec)
        self.calls: list[dict] = []

    def run(self, **kwargs):
        self.calls.append(kwargs)


def test_default_is_stdio():
    assert transport.transport_from_env({}) == "stdio"
    m = FakeMCP()
    transport.run(m, env={})
    assert m.calls == [{}]  # plain mcp.run(), stdio


@pytest.mark.parametrize("value", ["http", "HTTP", "streamable-http", "streamable_http"])
def test_http_aliases(value):
    assert transport.transport_from_env({"MCP_TRANSPORT": value}) == "http"


def test_unknown_transport_is_rejected():
    with pytest.raises(ValueError, match="MCP_TRANSPORT"):
        transport.transport_from_env({"MCP_TRANSPORT": "sse"})


def test_http_runs_streamable_http_on_loopback_and_keeps_guard():
    m = FakeMCP()
    transport.run(m, env={"MCP_TRANSPORT": "http", "MCP_HTTP_PORT": "9010"})
    assert m.calls == [{"transport": "streamable-http"}]
    assert (m.settings.host, m.settings.port) == ("127.0.0.1", 9010)
    # loopback keeps the SDK's localhost allowlist
    assert m.settings.transport_security is not None
    assert m.settings.transport_security.enable_dns_rebinding_protection


@pytest.mark.parametrize("origins", ["", "https://app.example.com"])
def test_http_on_any_interface_requires_explicit_hosts(origins):
    m = FakeMCP()
    with pytest.raises(ValueError, match="MCP_HTTP_ALLOWED_HOSTS"):
        transport.run(m, env={"MCP_TRANSPORT": "http", "MCP_HTTP_HOST": "0.0.0.0",
                              "MCP_HTTP_ALLOWED_ORIGINS": origins})
    assert not m.calls


def test_http_allowed_hosts_enables_guard_with_operator_list():
    m = FakeMCP()
    transport.run(m, env={
        "MCP_TRANSPORT": "http", "MCP_HTTP_HOST": "0.0.0.0",
        "MCP_HTTP_ALLOWED_HOSTS": "mcp.example.com:*, 10.0.0.5:8000",
    })
    sec = m.settings.transport_security
    assert sec is not None and sec.enable_dns_rebinding_protection
    assert sec.allowed_hosts == ["mcp.example.com:*", "10.0.0.5:8000"]


@pytest.mark.parametrize("origins, origin, host, expected", [
    ("", None, "mcp.example.com", 200),
    ("", "https://app.example.com", "mcp.example.com", 403),
    ("https://other.example.com, https://app.example.com, ", "https://app.example.com",
     "mcp.example.com", 200),
    ("https://app.example.com", "https://other.example.com", "mcp.example.com", 403),
    ("https://app.example.com", "https://app.example.com", "other.example.com", 421),
])
def test_initialize_behind_proxy(origins, origin, host, expected):
    mcp = FastMCP("test", json_response=True)
    transport.configure_http(mcp, env={
        "MCP_HTTP_HOST": "0.0.0.0",
        "MCP_HTTP_ALLOWED_HOSTS": "mcp.example.com",
        "MCP_HTTP_ALLOWED_ORIGINS": origins,
    })
    headers = {"Host": host, "Accept": "application/json, text/event-stream"}
    if origin:
        headers["Origin"] = origin
    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "test", "version": "1"}},
    }

    async def initialize():
        app = mcp.streamable_http_app()
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
                return await client.post(f"https://{host}/mcp", headers=headers, json=payload)

    response = asyncio.run(initialize())
    assert response.status_code == expected
    if expected == 200:
        assert response.json()["result"]["serverInfo"]["name"] == "test"


def test_explicit_origins_on_loopback_keep_sdk_hosts():
    mcp = FastMCP("test")
    hosts = list(mcp.settings.transport_security.allowed_hosts)
    transport.configure_http(mcp, env={"MCP_HTTP_ALLOWED_ORIGINS": "https://app.example.com"})
    assert mcp.settings.transport_security.allowed_hosts == hosts
    assert mcp.settings.transport_security.allowed_origins == ["https://app.example.com"]


@pytest.mark.parametrize("port", ["0", "70000", "abc"])
def test_bad_port_is_rejected(port):
    with pytest.raises(ValueError):
        transport.configure_http(FakeMCP(), env={"MCP_HTTP_PORT": port})
