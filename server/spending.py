"""Spending page on the app server: what is spent on each platform, per month and this month so far.

Mounted by server/app.py at /staff/spending. The figures come from server/billing.py (see ops/SPENDING.md).

    GET  /            the page (server/static/spending.html), never cached
    GET  /spending.js its script (no inline scripts under the server's Content-Security-Policy)
    GET  /data        the figures as JSON; ?refresh=1 reads the platforms again if the figures are older
                      than 15 minutes

Who may see it: the permission "read_spending" (server/roles.py: superuser and admin). The page itself holds
no figures; /data answers 401/403 to anyone else. The page is not part of the public site, and the figures
are never written to disk or to the repository: they live in this process's memory only.

The figures are read again at most every `cache_minutes` (server/billing.json, default 180): AWS charges
0.01 dollar per Cost Explorer request, and the billing interfaces only change a few times a day anyway.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from . import billing

try:
    from server.auth import require_permission
except ImportError:  # the auth module is not deployed: refuse everything rather than run unguarded
    require_permission = None

log = logging.getLogger("sertius.spending")

HERE = Path(__file__).resolve().parent
PAGE = HERE / "static" / "spending.html"
SCRIPT = HERE / "static" / "spending.js"
MIN_REFRESH = 15 * 60



class Cache:
    def __init__(self):
        self.data, self.at, self.lock = None, 0.0, asyncio.Lock()

    def clear(self):
        self.data, self.at = None, 0.0


_cache = Cache()
_collect = None          # tests replace this with a function (env) -> data
_clock = time.time


def _max_age():
    try:
        return max(MIN_REFRESH, int(billing.load_config().get("cache_minutes", 180)) * 60)
    except (OSError, ValueError, TypeError):
        return 180 * 60


async def figures(refresh=False):
    """The cached figures, read again when they are older than the cache time (or 15 minutes on refresh)."""
    async with _cache.lock:
        age = _clock() - _cache.at
        if _cache.data is None or age > _max_age() or (refresh and age > MIN_REFRESH):
            fn = _collect or (lambda: billing.collect(env=os.environ, log=log.warning))
            _cache.data = await asyncio.to_thread(fn)
            _cache.at = _clock()
            log.info("spending figures read")
        return _cache.data


NO_STORE = {"Cache-Control": "no-store"}


async def page(request: Request) -> Response:
    # Refused like the footer link hides it; the figures come from /data, which checks again.
    if require_permission is not None:
        await require_permission(request, "read_spending")
    return HTMLResponse(PAGE.read_text(encoding="utf-8"), headers=NO_STORE)


async def script(request: Request) -> Response:
    return Response(SCRIPT.read_text(encoding="utf-8"), media_type="application/javascript", headers=NO_STORE)


async def data(request: Request) -> Response:
    if require_permission is None:
        return JSONResponse({"error": "Sign-in is not available on this server."}, status_code=503, headers=NO_STORE)
    await require_permission(request, "read_spending")     # raises 401/403 itself
    d = await figures(refresh=request.query_params.get("refresh") == "1")
    return JSONResponse(d, headers=NO_STORE)


routes = [
    Route("/", page, methods=["GET"]),
    Route("/spending.js", script, methods=["GET"]),
    Route("/data", data, methods=["GET"]),
]
