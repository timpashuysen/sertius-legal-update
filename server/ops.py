"""The operations page on the app server, next to GET /staff/ops/ (the page itself, in server/app.py).

    GET /staff/ops/ops.js       the page's script (no inline scripts under the server's Content-Security-Policy)
    GET /staff/ops/health.json  the traffic lights written by ops/health.py

Both need the permission "read_operations" (server/roles.py: superuser and admin). health.json comes from
SX_OPS_HEALTH: a file path (when the checks run next to the server) or an https URL; default the ops-state
branch of this repository, where .github/workflows/monitor.yml writes it. It is read at most once a minute
and never cached by the browser. See ops/OPS.md.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from .auth import require_permission

HEALTH_URL = "https://raw.githubusercontent.com/timpashuysen/sertius-legal-update/ops-state/health.json"
CACHE_SECONDS = 60
_cache = {"at": 0.0, "body": None, "src": None}


async def read_health(src, client=None):
    """Returns the parsed health.json, or None when it cannot be read."""
    if src.startswith("https://"):
        try:
            if client is None:
                async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0)) as c:
                    r = await c.get(src, headers={"User-Agent": "sertius-server"})
            else:
                r = await client.get(src, headers={"User-Agent": "sertius-server"})
        except httpx.HTTPError:
            return None
        if r.status_code != 200:
            return None
        try:
            body = r.json()
        except ValueError:
            return None
    else:
        try:
            body = json.loads(Path(src).read_text())
        except (OSError, ValueError):
            return None
    return body if isinstance(body, dict) and isinstance(body.get("lights"), list) else None


def routes(site_root, client=None):
    async def script(request):
        await require_permission(request, "read_operations")
        path = os.path.join(site_root, "ops.js")
        if not os.path.isfile(path):
            raise HTTPException(404)
        return FileResponse(path, media_type="text/javascript", headers={"Cache-Control": "no-store"})

    async def health(request):
        await require_permission(request, "read_operations")
        src = os.environ.get("SX_OPS_HEALTH") or HEALTH_URL
        now = time.monotonic()
        if _cache["src"] != src or _cache["body"] is None or now - _cache["at"] > CACHE_SECONDS:
            body = await read_health(src, client)
            if body is not None:
                _cache.update(at=now, body=body, src=src)
            elif _cache["src"] != src:
                _cache.update(at=0.0, body=None, src=src)
        if _cache["body"] is None:
            raise HTTPException(503, "the operations checks could not be read")
        return JSONResponse(_cache["body"], headers={"Cache-Control": "private, no-store"})

    return [Route("/staff/ops/ops.js", script), Route("/staff/ops/health.json", health)]
