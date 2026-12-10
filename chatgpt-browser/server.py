"""Authenticated, short-lived Chromium sessions for the private ChatGPT app."""

import asyncio
import base64
import hmac
import ipaddress
import logging
import os
import re
import secrets
import socket
import time
from contextlib import suppress
from dataclasses import dataclass
from urllib.parse import urlsplit

from aiohttp import web

from desktop import DesktopRelay
from playwright.async_api import Browser, BrowserContext, Page, async_playwright

LOG = logging.getLogger("agent-browser")
SESSION_TTL = 300
MAX_SESSIONS = 2
HOSTNAME = re.compile(r"[a-z0-9.-]+\.[a-z][a-z0-9-]*", re.ASCII)
PRIVATE_SUFFIXES = {"localhost", "local", "internal", "test", "invalid", "onion", "arpa"}


def public_host(host: str) -> bool:
    return bool(HOSTNAME.fullmatch(host) and host.rsplit(".", 1)[-1] not in PRIVATE_SUFFIXES)


def public_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        return (
            len(url) <= 2048 and parsed.scheme == "https"
            and public_host(parsed.hostname or "") and parsed.port in (None, 443)
            and parsed.username is None and parsed.password is None
        )
    except (TypeError, ValueError):
        return False


async def relay(reader, writer):
    while chunk := await reader.read(65536):
        writer.write(chunk)
        await writer.drain()


async def connect_public(reader, writer):
    """Resolve each HTTPS tunnel and connect to the validated IP, without a second DNS lookup."""
    upstream = None
    try:
        async with asyncio.timeout(8):
            header = await reader.readuntil(b"\r\n\r\n")
            first_line = header.split(b"\r\n", 1)[0].decode("ascii")
            method, authority, version = first_line.split(" ")
            host, _, port = authority.lower().rpartition(":")
            if method != "CONNECT" or port != "443" or not public_host(host):
                raise ValueError("Unsupported destination")
            addresses = await asyncio.get_running_loop().getaddrinfo(
                host, 443, type=socket.SOCK_STREAM,
            )
            if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
                raise ValueError("Destination must resolve to public IPs")
            for _, _, _, _, address in addresses:
                try:
                    async with asyncio.timeout(2):
                        upstream_reader, upstream = await asyncio.open_connection(address[0], 443)
                    break
                except (OSError, TimeoutError):
                    continue
            if upstream is None:
                raise OSError("Connection failed")
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            await writer.drain()
        tasks = [asyncio.create_task(relay(reader, upstream)), asyncio.create_task(relay(upstream_reader, writer))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED, timeout=SESSION_TTL)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    except (OSError, ValueError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
        if upstream is None:
            with suppress(OSError):
                writer.write(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                await writer.drain()
    finally:
        writer.close()
        if upstream is not None:
            upstream.close()


@dataclass
class Session:
    owner: str
    context: BrowserContext
    page: Page
    expires: float


class BrowserService:
    def __init__(self, key: str):
        self.key = "Bearer " + key
        self.desktop = DesktopRelay()
        self.sessions: dict[str, Session] = {}
        self.lock = asyncio.Lock()
        self.browser: Browser | None = None

    async def lifecycle(self, app):
        proxy = await asyncio.start_server(connect_public, "127.0.0.1", 0, limit=8192)
        self.proxy_url = f"http://127.0.0.1:{proxy.sockets[0].getsockname()[1]}"
        async with proxy, async_playwright() as self.playwright:
            sweeper = asyncio.create_task(self.sweep())
            try:
                yield
            finally:
                sweeper.cancel()
                await asyncio.gather(sweeper, return_exceptions=True)
                if self.browser:
                    await self.browser.close()

    async def drop(self, session_id):
        session = self.sessions.pop(session_id)
        with suppress(Exception):
            await session.context.close()

    async def sweep(self):
        while True:
            await asyncio.sleep(20)
            self.desktop.prune()
            async with self.lock:
                for session_id, session in list(self.sessions.items()):
                    if session.expires < time.monotonic():
                        await self.drop(session_id)
                if not self.sessions and self.browser:
                    await self.browser.close()
                    self.browser = None

    async def new_session(self, owner):
        if len(self.sessions) >= MAX_SESSIONS:
            raise ValueError("Browser is busy. Close a session or try again in a few minutes.")
        if self.browser is None or not self.browser.is_connected():
            self.sessions.clear()
            self.browser = await self.playwright.chromium.launch(
                executable_path=os.getenv("CHROME_PATH"),
                proxy={"server": self.proxy_url, "bypass": "<-loopback>"},
                args=["--disable-quic"],
                timeout=12_000,
            )
        context = await self.browser.new_context(viewport={"width": 960, "height": 640},
                                                 accept_downloads=False, service_workers="block")

        async def route_request(route):
            if public_url(route.request.url):
                await route.continue_()
            else:
                await route.abort()

        async def block_websocket(route):
            await route.close()

        try:
            await context.route("**/*", route_request)
            await context.route_web_socket("**/*", block_websocket)
            page = await context.new_page()
            page.set_default_timeout(4_000)
        except Exception:
            await context.close()
            raise
        session_id = secrets.token_urlsafe(24)
        session = Session(owner, context, page, time.monotonic() + SESSION_TTL)
        self.sessions[session_id] = session
        return session_id, session

    async def request(self, request):
        authorization = request.headers.get("authorization", "")
        owner = request.headers.get("x-agent-browser-owner", "")
        if not hmac.compare_digest(authorization.encode(), self.key.encode()) or not owner or len(owner) > 128:
            raise web.HTTPUnauthorized()
        try:
            data = await request.clone(client_max_size=16_384).json()
            if not isinstance(data, dict):
                raise ValueError("Expected a browser command object.")
            session_id = data.get("session_id")
            if data.get("action") in ("pair_chrome", "chrome_status") or (
                isinstance(session_id, str) and session_id.startswith("chrome_")
            ):
                return web.json_response(await self.desktop.agent_action(owner, data))
            async with asyncio.timeout(22):
                async with self.lock:
                    result = await self.run(owner, data)
            return web.json_response(result)
        except (ValueError, KeyError, TypeError) as error:
            return web.json_response({"error": str(error)}, status=400)
        except TimeoutError:
            return web.json_response({"error": "Browser operation timed out."}, status=504)
        except Exception as error:
            LOG.warning("Browser operation failed: %s", type(error).__name__)
            return web.json_response({"error": "Browser operation failed. Check the page or use a fresh session."}, status=502)

    async def run(self, owner, data):
        action = data["action"]
        session_id = data.get("session_id")
        fresh = not session_id
        if action == "navigate" and not public_url(data.get("url")):
            raise ValueError("Enter a public HTTPS URL.")
        if fresh:
            if action != "navigate":
                raise ValueError("Call navigate first to get a session ID.")
            session_id, session = await self.new_session(owner)
        else:
            session = self.sessions.get(session_id)
            if not session or session.owner != owner or session.expires < time.monotonic():
                raise ValueError("Session expired or unavailable. Start again with navigate.")
        if action == "close":
            await self.drop(session_id)
            return {"closed": True}
        try:
            result = await self.perform(action, session.page, data)
        except (Exception, asyncio.CancelledError):
            if fresh:
                await self.drop(session_id)
            raise
        session.expires = time.monotonic() + SESSION_TTL
        return {"session_id": session_id, "url": session.page.url, **result}

    async def perform(self, action, page, data):
        if action == "navigate":
            await page.goto(data["url"], wait_until="domcontentloaded", timeout=13_000)
            return {"title": await page.title()}
        if action == "screenshot":
            image = await page.screenshot(type="jpeg", quality=75, timeout=5_000)
            return {"image": base64.b64encode(image).decode("ascii")}
        if action == "get_elements":
            return {"elements": await page.locator(
                'a[href], button, input:not([type=hidden]), textarea, select, [role=button], [contenteditable=true]'
            ).evaluate_all("""elements => elements
                .filter(element => element.checkVisibility() && !element.disabled)
                .slice(0, 50)
                .map(element => {
                    const rect = element.getBoundingClientRect();
                    return {
                        label: (element.getAttribute('aria-label') || element.labels?.[0]?.innerText ||
                            element.getAttribute('placeholder') || element.innerText || element.title || '').trim().slice(0, 180),
                        type: element.getAttribute('type') || element.tagName.toLowerCase(),
                        x: Math.round(rect.x + rect.width / 2), y: Math.round(rect.y + rect.height / 2)
                    };
                })""")}
        if action == "scroll":
            delta = data["delta"]
            if type(delta) is not int or not -1800 <= delta <= 1800:
                raise ValueError("Scroll delta must be an integer between -1800 and 1800.")
            return {"scroll_y": await page.evaluate("delta => { window.scrollBy(0, delta); return window.scrollY; }", delta)}
        if action not in ("click", "type"):
            raise ValueError("Unknown browser operation.")
        x, y = data["x"], data["y"]
        if type(x) is not int or type(y) is not int or not (0 <= x < 960 and 0 <= y < 640):
            raise ValueError("Coordinates must be within the 960 × 640 viewport.")
        if action == "click":
            await page.mouse.click(x, y)
            return {"clicked": True}
        text = data["text"]
        if not isinstance(text, str) or len(text) > 2000:
            raise ValueError("Text must be at most 2,000 characters.")
        editable = await page.evaluate("""([x, y]) => {
            const element = document.elementFromPoint(x, y);
            return element && (element.matches('textarea:not([readonly]), input:not([type=password]):not([readonly])')
                || element.isContentEditable);
        }""", [x, y])
        if not editable:
            raise ValueError("Select a visible text field.")
        await page.mouse.click(x, y)
        await page.keyboard.insert_text(text)
        if data.get("submit") is True:
            await page.keyboard.press("Enter")
        return {"typed": True, "submitted": data.get("submit") is True}


async def health(request):
    return web.json_response({"ok": True})


if __name__ == "__main__":
    server = BrowserService(os.environ["AGENT_BROWSER_KEY"])
    app = web.Application(client_max_size=780_000)
    app.cleanup_ctx.append(server.lifecycle)
    app.router.add_get("/healthz", health)
    app.router.add_post("/action", server.request)
    server.desktop.add_routes(app)
    web.run_app(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), access_log=None)
