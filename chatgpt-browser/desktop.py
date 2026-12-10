"""Relay one approved desktop Chrome tab to its authenticated MCP owner."""

import asyncio
import hmac
import re
import secrets
import time
from dataclasses import dataclass, field

from aiohttp import web

PAIR_TTL = 300
IDLE_TTL = 300
ACTION_TIMEOUT = 12
MAX_PAIRINGS = 8
DESKTOP_ACTIONS = {"navigate", "get_elements", "click", "type", "scroll", "screenshot", "chrome_read"}


@dataclass
class Command:
    id: str
    payload: dict
    result: asyncio.Future
    expires: float
    claimed: bool = False


@dataclass
class Pairing:
    owner: str
    code: str | None
    expires: float
    token: str | None = None
    pending: Command | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)


class DesktopRelay:
    def __init__(self):
        self.sessions: dict[str, Pairing] = {}

    def drop(self, session_id: str):
        pairing = self.sessions.pop(session_id, None)
        if pairing:
            if pairing.pending and not pairing.pending.result.done():
                pairing.pending.result.set_result({"error": "Desktop Chrome disconnected."})
            pairing.changed.set()

    def prune(self):
        now = time.monotonic()
        for session_id, pairing in list(self.sessions.items()):
            if pairing.expires <= now:
                self.drop(session_id)

    async def agent_action(self, owner: str, data: dict):
        self.prune()
        action = data["action"]
        if action == "pair_chrome":
            if len(self.sessions) >= MAX_PAIRINGS:
                raise ValueError("Desktop pairing capacity is full. Try again shortly.")
            session_id = "chrome_" + secrets.token_urlsafe(24)
            code = secrets.token_hex(8).upper()
            self.sessions[session_id] = Pairing(owner, code, time.monotonic() + PAIR_TTL)
            return {"session_id": session_id, "pairing_code": code, "expires_in_seconds": PAIR_TTL,
                    "state": "waiting_for_chrome"}

        session_id = data.get("session_id")
        pairing = self.sessions.get(session_id)
        if not pairing or pairing.owner != owner:
            raise ValueError("Desktop Chrome session expired or unavailable.")
        if action == "chrome_status":
            state = "shared" if pairing.token else "waiting_for_chrome"
            return {"session_id": session_id, "state": state}
        if action == "close":
            self.drop(session_id)
            return {"closed": True}
        if action not in DESKTOP_ACTIONS:
            raise ValueError("Unknown desktop Chrome command.")
        if not pairing.token:
            raise ValueError("Pair and share a tab in the Chrome extension first.")
        if pairing.pending:
            raise ValueError("A browser command is already running for this tab.")

        command = Command(secrets.token_urlsafe(16), data, asyncio.get_running_loop().create_future(),
                          time.monotonic() + ACTION_TIMEOUT)
        pairing.pending = command
        pairing.changed.set()
        try:
            try:
                result = await asyncio.wait_for(command.result, ACTION_TIMEOUT)
            except TimeoutError as error:
                raise ValueError("Chrome did not confirm the command. Inspect the tab before retrying.") from error
            if "error" in result:
                raise ValueError(result["error"])
            pairing.expires = time.monotonic() + IDLE_TTL
            return {**result, "session_id": session_id}
        finally:
            pairing.pending = None
            pairing.changed.set()

    async def claim(self, request):
        self.prune()
        data = await request.json()
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        code = data.get("code")
        if not isinstance(code, str) or not re.fullmatch(r"[A-F0-9]{16}", code):
            raise web.HTTPBadRequest()
        for session_id, pairing in self.sessions.items():
            if pairing.code and hmac.compare_digest(pairing.code, code):
                pairing.code = None
                pairing.token = secrets.token_urlsafe(32)
                pairing.expires = time.monotonic() + IDLE_TTL
                return web.json_response({"session_id": session_id, "device_token": pairing.token})
        raise web.HTTPUnauthorized()

    def device_session(self, request):
        self.prune()
        session_id = request.headers.get("x-agent-browser-session")
        pairing = self.sessions.get(session_id)
        expected = ("Bearer " + pairing.token).encode() if pairing and pairing.token else b""
        supplied = request.headers.get("authorization", "").encode()
        if not expected or not hmac.compare_digest(supplied, expected):
            raise web.HTTPUnauthorized()
        return session_id, pairing

    async def poll(self, request):
        session_id, pairing = self.device_session(request)
        try:
            async with asyncio.timeout(14):
                while self.sessions.get(session_id) is pairing:
                    command = pairing.pending
                    if command and not command.claimed and command.expires > time.monotonic():
                        command.claimed = True
                        return web.json_response({
                            "command_id": command.id, "data": command.payload,
                            "remaining_ms": int((command.expires - time.monotonic()) * 1000),
                        })
                    pairing.changed.clear()
                    await pairing.changed.wait()
        except TimeoutError:
            return web.json_response({"idle": True})
        raise web.HTTPUnauthorized()

    async def complete(self, request):
        _, pairing = self.device_session(request)
        if request.content_length and request.content_length > 780_000:
            raise web.HTTPRequestEntityTooLarge(max_size=780_000, actual_size=request.content_length)
        data = await request.json()
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        command = pairing.pending
        result = data.get("result")
        if (not command or not command.claimed or command.result.done()
                or data.get("command_id") != command.id or not isinstance(result, dict)):
            raise web.HTTPConflict()
        command.result.set_result(result)
        return web.json_response({"accepted": True})

    async def disconnect(self, request):
        session_id, _ = self.device_session(request)
        self.drop(session_id)
        return web.json_response({"closed": True})

    def add_routes(self, app):
        app.router.add_post("/desktop/claim", self.claim)
        app.router.add_post("/desktop/poll", self.poll)
        app.router.add_post("/desktop/complete", self.complete)
        app.router.add_post("/desktop/disconnect", self.disconnect)
