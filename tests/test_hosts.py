"""Which names the server answers to: the rules (hosts.py), the server's answers in-process, and a real `wikismith
serve` for what only uvicorn does (forwarded headers) and for the command line."""

from __future__ import annotations

import http.client
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from wikismith.hosts import Hosts, PublicUrl, check_trusted_proxies, hostname, parse_public_urls
from wikismith.httpserve import http_app
from wikismith.server import build_server
from wikismith.vault import Vault

TOKEN = "t" * 40
BEARER = {"authorization": f"Bearer {TOKEN}"}
SETTING = "WIKISMITH_PUBLIC_URL"
INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
}
ACCEPT = {"accept": "application/json, text/event-stream"}


# ---- the rules ----


@pytest.mark.parametrize(
    ("header", "name"),
    [
        ("wiki.example.com", "wiki.example.com"),
        ("Wiki.Example.COM:8765", "wiki.example.com"),
        ("wiki.example.com.:443", "wiki.example.com"),
        ("10.0.0.5:8765", "10.0.0.5"),
        ("[::1]:8765", "::1"),
        ("[fe80::1]", "fe80::1"),
        ("", None),
        ("wiki.example.com:http", None),
        ("user@wiki.example.com", None),
        ("wiki.example.com/path", None),
        ("wiki.example.com?x", None),
        (":8765", None),
    ],
)
def test_hostname(header: str, name: str | None) -> None:
    assert hostname(header) == name


def test_parse_public_urls() -> None:
    urls = parse_public_urls("https://Wiki.Example.com, http://nas.local:8765/  https://wiki.example.com", SETTING)
    assert urls == (PublicUrl("https", "wiki.example.com", None), PublicUrl("http", "nas.local", 8765))
    assert [str(u) for u in urls] == ["https://wiki.example.com", "http://nas.local:8765"]
    assert parse_public_urls(["https://a.example", "https://b.example,https://c.example"], SETTING) == (
        PublicUrl("https", "a.example", None),
        PublicUrl("https", "b.example", None),
        PublicUrl("https", "c.example", None),
    )
    assert str(parse_public_urls("https://[fd00::5]:8765", SETTING)[0]) == "https://[fd00::5]:8765"
    assert parse_public_urls("", SETTING) == ()
    assert parse_public_urls(" , ", SETTING) == ()


@pytest.mark.parametrize(
    ("value", "problem"),
    [
        ("wiki.example.com", "isn't a URL"),
        ("ftp://wiki.example.com", "isn't a URL"),
        ("https://", "isn't a URL"),
        ("https://wiki.example.com:port", "isn't a URL"),
        ("https://me@wiki.example.com", "isn't a URL"),
        ("https://wiki.example.com/?x=1", "isn't a URL"),
        ("https://wiki.example.com/#x", "isn't a URL"),
        ("https://example.com/todo", "has a path"),
    ],
)
def test_bad_public_urls(value: str, problem: str) -> None:
    with pytest.raises(ValueError, match=f"{SETTING}: .*{problem}"):
        parse_public_urls(value, SETTING)


def test_names() -> None:
    hosts = Hosts(parse_public_urls("https://wiki.example.com, http://nas.local:8765", SETTING), SETTING)
    for name in ("wiki.example.com", "nas.local", "localhost", "127.0.0.1", "10.0.0.5", "::1", "fe80::1"):
        assert hosts.host_ok(name), name
    for name in (None, "", "evil.example", "example.com", "sub.wiki.example.com", "localhost.evil.example"):
        assert not hosts.host_ok(name), name
    assert hosts.is_https_name("wiki.example.com:8765") and hosts.is_https_name("WIKI.example.com")
    assert not hosts.is_https_name("nas.local:8765") and not hosts.is_https_name("10.0.0.5")


def test_origins() -> None:
    hosts = Hosts(parse_public_urls("https://wiki.example.com", SETTING), SETTING)
    # the web app itself: same name as the request, whatever it is
    assert hosts.origin_ok("http://10.0.0.5:8765", "10.0.0.5")
    assert hosts.origin_ok("https://wiki.example.com:8765", "wiki.example.com")
    # a known name, also when a proxy sends another Host (nginx sends its upstream's by default)
    assert hosts.origin_ok("https://wiki.example.com", "127.0.0.1")
    # pages on this machine (an MCP inspector, say)
    assert hosts.origin_ok("http://localhost:6274", "10.0.0.5")
    # anything else
    assert not hosts.origin_ok("https://evil.example", "wiki.example.com")
    assert not hosts.origin_ok("http://10.0.0.6:8765", "10.0.0.5")  # another machine, even by its address
    assert not hosts.origin_ok("null", "10.0.0.5")
    assert not hosts.origin_ok("file://", "10.0.0.5")
    assert not hosts.origin_ok("chrome-extension://abc", "10.0.0.5")
    assert not hosts.origin_ok("https://[bad", "10.0.0.5")


def test_trusted_proxies() -> None:
    assert check_trusted_proxies("127.0.0.1", "S") == ["127.0.0.1"]
    assert check_trusted_proxies("172.16.0.0/12, ::1 10.0.0.1", "S") == ["172.16.0.0/12", "::1", "10.0.0.1"]
    assert check_trusted_proxies("*", "S") == ["*"]
    with pytest.raises(ValueError, match="'caddy' isn't an IP address"):
        check_trusted_proxies("caddy", "S")
    with pytest.raises(ValueError, match="S is empty"):
        check_trusted_proxies(" , ", "S")


# ---- the server's answers, in-process ----


@pytest.fixture
def app_for(vault: Vault) -> Callable[..., TestClient]:
    def make(base_url: str, public: str = "", token: str | None = TOKEN) -> TestClient:
        app = http_app(build_server(vault, warm=False), token, parse_public_urls(public, SETTING))
        return TestClient(app, base_url=base_url)  # type: ignore[arg-type]

    return make


def test_unknown_names_are_refused_everywhere(app_for: Callable[..., TestClient]) -> None:
    with app_for("http://evil.example:8765") as c:
        r = c.get("/healthz")
        assert r.status_code == 421
        error = r.json()["error"]
        assert "WIKISMITH_PUBLIC_URL" in error and "https://evil.example" in error
        assert "pass on the Host the browser sent" in error
        assert c.post("/mcp", json=INIT, headers={**ACCEPT, **BEARER}).status_code == 421


def test_known_names(app_for: Callable[..., TestClient]) -> None:
    for base in ("http://127.0.0.1:8765", "http://localhost:8765", "http://[::1]:8765", "http://192.168.1.5:8765"):
        with app_for(base) as c:
            assert c.get("/healthz").status_code == 200, base
            assert c.post("/mcp", json=INIT, headers={**ACCEPT, **BEARER}).status_code == 200, base
    with app_for("https://wiki.example.com:8765", public="https://wiki.example.com:8765") as c:
        assert c.get("/healthz").status_code == 200
        r = c.post("/mcp", json=INIT, headers={**ACCEPT, **BEARER})
        assert r.status_code == 200 and "mcpedia" in r.text  # the SDK's own check (loopback names only) is off
    with app_for("http://nas.local:8765") as c:
        assert c.get("/healthz").status_code == 421  # a name in your network's DNS must be listed too


def test_no_auth_server_is_safe_from_rebinding(app_for: Callable[..., TestClient]) -> None:
    """A page on evil.example that points its name at 127.0.0.1 reaches the server with Host: evil.example."""
    with app_for("http://evil.example:8765", token=None) as c:
        assert c.post("/mcp", json=INIT, headers=ACCEPT).status_code == 421
    with app_for("http://127.0.0.1:8765", token=None) as c:
        assert c.post("/mcp", json=INIT, headers=ACCEPT).status_code == 200


@pytest.mark.parametrize(
    "header", ["x-forwarded-for", "X-Forwarded-Proto", "forwarded", "x-forwarded-host", "x-real-ip"]
)
def test_no_auth_server_refuses_proxied_requests(app_for: Callable[..., TestClient], header: str) -> None:
    """Behind a proxy that sends its requests to 127.0.0.1, the name check can't tell; the proxy's headers can."""
    with app_for("http://127.0.0.1:8765", token=None) as c:
        r = c.post("/mcp", json=INIT, headers={**ACCEPT, header: "203.0.113.5"})
        assert r.status_code == 403 and "--no-auth" in r.json()["error"]
        assert c.get("/healthz", headers={header: "203.0.113.5"}).status_code == 403  # every path
        assert c.post("/mcp", json=INIT, headers=ACCEPT).status_code == 200  # from this machine, without a proxy
    with app_for("http://127.0.0.1:8765") as c:  # with a token, proxies are fine
        assert c.post("/mcp", json=INIT, headers={**ACCEPT, **BEARER, header: "203.0.113.5"}).status_code == 200


def test_origins_of_pages(app_for: Callable[..., TestClient]) -> None:
    with app_for("http://192.168.1.5:8765") as c:
        same = {**ACCEPT, **BEARER, "origin": "http://192.168.1.5:8765"}
        assert c.post("/mcp", json=INIT, headers=same).status_code == 200
        r = c.post("/mcp", json=INIT, headers={**ACCEPT, **BEARER, "origin": "https://evil.example"})
        assert r.status_code == 403 and "evil.example" in r.json()["error"]
        assert c.post("/mcp", json=INIT, headers={**ACCEPT, **BEARER, "origin": "null"}).status_code == 403
        assert c.post("/mcp", json=INIT, headers={**ACCEPT, **BEARER}).status_code == 200  # no Origin: not a page


# ---- a real server: forwarded headers and the command line ----


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wikismith() -> str:
    return str(Path(sys.executable).with_name("wikismith"))


@pytest.fixture
def serve(vault: Vault, tmp_path: Path) -> Iterator[Callable[..., tuple[int, Path]]]:
    """Start `wikismith serve --transport http` on the test vault (keyword search only, no model), with extra
    arguments and environment; returns its port and its log file."""
    procs: list[subprocess.Popen[bytes]] = []

    def start(*args: str, **env: str) -> tuple[int, Path]:
        full = {**os.environ, "WIKISMITH_TOKEN": TOKEN, "WIKISMITH_CACHE_DIR": str(tmp_path / "cache"), **env}
        port = _free_port()
        log = tmp_path / f"serve-{port}.log"
        cmd = [_wikismith(), "serve", "--vault", str(vault.root), "--transport", "http", "--port", str(port), *args]
        with log.open("wb") as out:
            proc = subprocess.Popen(cmd, env=full, stdout=out, stderr=subprocess.STDOUT)
        procs.append(proc)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return port, log
            except OSError:
                time.sleep(0.1)
        raise RuntimeError(f"the server didn't start:\n{log.read_text()}")

    yield start
    for proc in procs:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=10)


def _get(port: int, path: str, headers: dict[str, str]) -> int:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", path, headers=headers)
    response = conn.getresponse()
    response.read()
    return response.status


def test_forwarded_for_counts_only_from_trusted_proxies(serve: Callable[..., tuple[int, Path]]) -> None:
    """The access log shows the client a trusted proxy names, else the proxy itself."""

    def logged_client(started: tuple[int, Path]) -> str:
        port, log = started
        assert _get(port, "/healthz", {"x-forwarded-for": "203.0.113.5"}) == 200
        for _ in range(50):
            if "/healthz" in (text := log.read_text()):
                return "203.0.113.5" if "203.0.113.5" in text else "proxy"
            time.sleep(0.1)
        raise AssertionError(f"no access log line:\n{log.read_text()}")

    assert logged_client(serve()) == "203.0.113.5"  # the default trusts 127.0.0.1, where this request comes from
    assert logged_client(serve("--trusted-proxies", "10.9.9.9")) == "proxy"
    assert logged_client(serve(WIKISMITH_TRUSTED_PROXIES="127.0.0.0/8")) == "203.0.113.5"


def test_public_url_from_the_command_line_and_the_environment(serve: Callable[..., tuple[int, Path]]) -> None:
    named = {"host": "wiki.example.com:8765"}
    port, _ = serve()
    assert _get(port, "/healthz", named) == 421
    port, _ = serve("--public-url", "https://wiki.example.com", "--public-url", "http://nas.local")
    assert _get(port, "/healthz", named) == 200
    assert _get(port, "/healthz", {"host": "nas.local"}) == 200
    port, _ = serve(WIKISMITH_PUBLIC_URL="https://other.example, https://wiki.example.com")
    assert _get(port, "/healthz", named) == 200
    # the command line replaces the environment, it doesn't add to it
    port, _ = serve("--public-url", "https://other.example", WIKISMITH_PUBLIC_URL="https://wiki.example.com")
    assert _get(port, "/healthz", named) == 421


@pytest.mark.parametrize(
    ("args", "env", "message"),
    [
        (["--public-url", "wiki.example.com"], {}, "WIKISMITH_PUBLIC_URL: 'wiki.example.com' isn't a URL"),
        ([], {"WIKISMITH_PUBLIC_URL": "https://example.com/wiki"}, "has a path"),
        (["--trusted-proxies", "caddy"], {}, "WIKISMITH_TRUSTED_PROXIES: 'caddy' isn't an IP address"),
        (
            ["--no-auth", "--public-url", "https://wiki.example.com"],
            {"WIKISMITH_TOKEN": ""},
            "--no-auth doesn't go with WIKISMITH_PUBLIC_URL",
        ),
    ],
)
def test_bad_settings_stop_the_server(vault: Vault, args: list[str], env: dict[str, str], message: str) -> None:
    full = {**os.environ, "WIKISMITH_TOKEN": TOKEN, **env}
    cmd = [_wikismith(), "serve", "--vault", str(vault.root), "--transport", "http", "--port", "0", *args]
    r = subprocess.run(cmd, env=full, capture_output=True, text=True)
    assert r.returncode == 2
    assert message in r.stderr
