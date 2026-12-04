"""Local-only request guards for the capstone demonstration.

These are safeguards for an API bound to 127.0.0.1, not authentication:

* Host check: requests must name a local host (localhost, 127.0.0.1 or ::1, any port). A web page that rebinds its
  own domain name to 127.0.0.1 (DNS rebinding) sends its own domain as Host and is refused.
* Origin check on state-changing requests (POST, the AI Copilot): a browser request from a page that is not one of
  the configured frontend origins is refused before it reaches Gemini. CORS alone does not do this; it only stops the
  page from reading the response after the request has run.

Requests without an Origin header (curl, scripts, the MCP server's own process, tests) are accepted: they cannot come
from a web page, and anything that can send them already runs on this machine. Before any deployment beyond
localhost, real authentication (for example an API key or OAuth in front of /api/ai/*) is mandatory; see README.
"""

from __future__ import annotations

import json
from typing import Any

from . import config

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _host_name(host: str) -> str:
    """Host header without its port; IPv6 literals keep their brackets stripped ("[::1]:8000" -> "::1")."""
    host = host.strip().lower()
    if host.startswith("["):
        return host[1:host.find("]")] if "]" in host else host
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


class LocalOnlyMiddleware:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def _refuse(self, send: Any, status: int, detail: str) -> None:
        body = json.dumps({"detail": detail}).encode()
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {key.decode("latin-1").lower(): value.decode("latin-1") for key, value in scope.get("headers") or []}
        if _host_name(headers.get("host", "")) not in config.ALLOWED_HOSTS:
            await self._refuse(send, 400, "This API only answers requests addressed to localhost.")
            return
        if scope.get("method", "GET").upper() not in SAFE_METHODS:
            origin = headers.get("origin")
            cross_site = headers.get("sec-fetch-site") == "cross-site"
            if (origin is not None and origin not in config.CORS_ORIGINS) or (origin is None and cross_site):
                await self._refuse(send, 403, "Requests from other web pages are not accepted.")
                return
        await self.app(scope, receive, send)
