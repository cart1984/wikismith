"""Serving mcpedia over Streamable HTTP, behind a Bearer token.

Every request, on every path, must be addressed to a name the server knows (see hosts.py): IP addresses, localhost,
and the names in WIKISMITH_PUBLIC_URL, the addresses a proxy in front or your network's DNS reaches it at.
"""

from __future__ import annotations

import hmac
import json
import weakref
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp, Receive, Scope, Send

from wikismith.hosts import HostCheck, Hosts, PublicUrl, proxy_header

LOOPBACK = ("127.0.0.1", "localhost", "::1")
MIN_TOKEN_LENGTH = 32
MCP_PATH = "/mcp"
HEALTH_PATH = "/healthz"
PUBLIC_URL_SETTING = "WIKISMITH_PUBLIC_URL"

Health = Callable[[], dict[str, str]]
# Each server's health report (`server.health`), registered by `build_server`.
HEALTH: weakref.WeakKeyDictionary[MCPServer, Health] = weakref.WeakKeyDictionary()


class BearerAuth:
    """Rejects HTTP requests without the right `Authorization: Bearer <token>`.

    `/healthz` stays open so container health checks work. It reports states only ("vault": "readable", "index":
    "ready"), never paths or content, and answers 503 when something is broken, so the container counts as
    unhealthy.

    Without a token (--no-auth), it refuses every request a proxy forwarded, `/healthz` included: such a server is for
    this machine only.
    """

    def __init__(self, app: ASGIApp, token: str | None, health: Health | None = None) -> None:
        self.app = app
        self.token = token.encode() if token else None
        self.health = health

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)  # lifespan events
            return
        if self.token is None and (header := proxy_header(scope)):
            message = (
                f"This server runs without a token (--no-auth), for this machine only, and doesn't answer through a "
                f"proxy (the request has {header}). Set WIKISMITH_TOKEN to put a proxy in front."
            )
            await _respond(send, 403, {"error": message})
            return
        if scope["path"] == HEALTH_PATH:
            state = self.health() if self.health else {"status": "ok"}
            await _respond(send, 200 if state.get("status") == "ok" else 503, state)
            return
        if self.token is not None and not self._authorized(scope):
            await _respond(send, 401, {"error": "unauthorized"}, {"www-authenticate": "Bearer"})
            return
        await self.app(scope, receive, send)

    def _authorized(self, scope: Scope) -> bool:
        assert self.token is not None
        for name, value in scope.get("headers", []):
            if name == b"authorization" and value[:7].lower() == b"bearer ":
                return hmac.compare_digest(value[7:].strip(), self.token)
        return False


async def _respond(send: Send, status: int, body: dict[str, Any], headers: dict[str, str] | None = None) -> None:
    payload = json.dumps(body).encode()
    raw_headers = [(b"content-type", b"application/json"), (b"content-length", str(len(payload)).encode())]
    raw_headers += [(k.encode(), v.encode()) for k, v in (headers or {}).items()]
    await send({"type": "http.response.start", "status": status, "headers": raw_headers})
    await send({"type": "http.response.body", "body": payload})


def check_token(host: str, token: str | None, allow_no_auth: bool, public_urls: tuple[PublicUrl, ...] = ()) -> None:
    if token is None:
        if host in LOOPBACK and allow_no_auth:
            if public_urls:
                raise ValueError(
                    f"--no-auth doesn't go with {PUBLIC_URL_SETTING}: a proxy in front would make the vault "
                    "reachable without a token. Set WIKISMITH_TOKEN."
                )
            return
        raise ValueError(
            "HTTP needs a token: set WIKISMITH_TOKEN (e.g. `openssl rand -hex 32`). Only on a loopback "
            "address can you go without one, with --no-auth."
        )
    if len(token) < MIN_TOKEN_LENGTH:
        raise ValueError(f"WIKISMITH_TOKEN is too short; use at least {MIN_TOKEN_LENGTH} characters.")


def http_app(server: MCPServer, token: str | None, public_urls: tuple[PublicUrl, ...] = ()) -> ASGIApp:
    """The name check first, then the token. The SDK's own Host/Origin check covers /mcp only, and only on a loopback
    address; HostCheck covers the whole server, so the SDK's is switched off."""
    mcp_app = server.streamable_http_app(
        streamable_http_path=MCP_PATH,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return HostCheck(BearerAuth(mcp_app, token, HEALTH.get(server)), Hosts(public_urls, PUBLIC_URL_SETTING))


def serve_http(
    server: MCPServer,
    host: str,
    port: int,
    token: str | None,
    public_urls: tuple[PublicUrl, ...] = (),
    trusted_proxies: list[str] | None = None,
) -> None:
    """`trusted_proxies`: the addresses whose X-Forwarded-For/-Proto headers are believed (default 127.0.0.1), so the
    log shows the real client."""
    import uvicorn

    uvicorn.run(
        http_app(server, token, public_urls),
        host=host,
        port=port,
        log_level="info",
        proxy_headers=True,
        forwarded_allow_ips=trusted_proxies or ["127.0.0.1"],
    )
