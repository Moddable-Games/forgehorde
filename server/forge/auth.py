"""Who is calling, and may they?

Four ways in:
  - An agent key: `Authorization: Bearer forge_...` (REST and MCP), scoped.
  - The browser UI on this machine: opening / from 127.0.0.1 sets an
    HttpOnly cookie holding a token made fresh at each start; that session is
    the owner (every scope). Off when ui_owner_on_localhost is false, which
    any shared or remote install must set (then the UI asks for a key).
  - The server's own headless bake page (bake.py): a header made fresh at each start,
    accepted from this machine only, with read-outputs and run-tools.
  - Nothing else: no key, no access.

The caller is kept in a context variable so MCP tools can check scopes too.
"""
import contextvars
import secrets
from dataclasses import dataclass, field

from fastapi import HTTPException, Request

from . import keys
from .config import SETTINGS

UI_COOKIE = "forge_ui"
UI_TOKEN = secrets.token_urlsafe(32)
# The server's own headless bake page (bake.py), let in by a header made fresh at each start
BAKER_HEADER = "X-Forge-Baker"
BAKER_TOKEN = secrets.token_urlsafe(32)
LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@dataclass
class Caller:
    name: str
    scopes: set = field(default_factory=set)
    via: str = "rest"

    def require(self, scope):
        if scope not in self.scopes:
            raise HTTPException(403, f"this key lacks the '{scope}' scope")


current = contextvars.ContextVar("forge_caller", default=None)


def is_local(host):
    return host in LOOPBACK


def identify(headers, cookies, client_host):
    """Returns a Caller or None. Headers and cookies are plain dicts."""
    auth = headers.get("authorization", "")
    key = auth[7:].strip() if auth.lower().startswith("bearer ") else headers.get("x-forge-key", "")
    if key:
        found = keys.check(key)
        return Caller(found[0], found[1]) if found else None
    baker = headers.get(BAKER_HEADER.lower(), "")
    if baker and is_local(client_host) and secrets.compare_digest(baker, BAKER_TOKEN):
        return Caller("baker", {"read-outputs", "run-tools"}, "baker")
    if (SETTINGS["ui_owner_on_localhost"] and is_local(client_host)
            and secrets.compare_digest(cookies.get(UI_COOKIE, ""), UI_TOKEN)):
        return Caller("owner (ui)", set(keys.SCOPES), "ui")
    return None


def caller(request: Request) -> Caller:
    """FastAPI dependency: the caller, or 401."""
    c = identify({k.lower(): v for k, v in request.headers.items()}, request.cookies,
                 request.client.host if request.client else "")
    if not c:
        raise HTTPException(401, "send Authorization: Bearer <forge key>")
    request.state.caller = c
    current.set(c)
    return c


def scoped(scope):
    def dependency(request: Request) -> Caller:
        c = caller(request)
        c.require(scope)
        return c
    return dependency
