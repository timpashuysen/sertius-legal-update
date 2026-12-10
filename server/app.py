"""The web server: sign-in, the built site, and staff pages.

    uvicorn server.app:app --host 0.0.0.0 --port 8000

Settings come from the environment (server/README.md). The site files are served from a fixed list
(index.html, compliance.html, data/, flags/); nothing else in the repository is reachable.
"""
import asyncio
import contextlib
import logging
import mimetypes
import os

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.responses import JSONResponse, FileResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Mount, Route

from . import auth as auth_module
from .auth import Auth
from .config import Settings
from .store import MemoryStore, PgStore

SITE_FILES = {"index.html", "compliance.html"}
SITE_DIRS = ("data/", "flags/")


MAX_BODY = 256 * 1024


class BodyLimit:
    """Refuse request bodies over 256 KB before anything reads them."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        for k, v in scope.get("headers", []):
            if k == b"content-length" and (not v.isdigit() or int(v) > MAX_BODY):
                return await PlainTextResponse("request too large", status_code=413)(scope, receive, send)
        seen = 0

        async def limited():
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > MAX_BODY:
                    raise HTTPException(413, "request too large")
            return message

        await self.app(scope, limited, send)


class SecurityHeaders:
    def __init__(self, app, settings):
        self.app, self.s = app, settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                h = message.setdefault("headers", [])
                extra = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"same-origin"),
                    (b"x-frame-options", b"DENY"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"x-robots-tag", b"noindex, nofollow"),
                ]
                if self.s.secure:
                    extra.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                if scope["path"].startswith("/auth/"):
                    extra.append((b"content-security-policy",
                                  b"default-src 'none'; style-src 'unsafe-inline'; img-src 'self' data:; "
                                  b"form-action 'self'; frame-ancestors 'none'; base-uri 'none'"))
                if scope["path"].startswith("/staff/"):
                    extra.append((b"content-security-policy",
                                  b"default-src 'self'; script-src 'self'; "
                                  b"style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                                  b"font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; "
                                  b"form-action 'self'; frame-ancestors 'none'; base-uri 'none'"))
                h.extend(extra)
            await send(message)

        await self.app(scope, receive, send_with_headers)


def create_app(settings=None, store=None, http=None):
    s = (settings or Settings.from_env()).check()
    if store is None:
        store = PgStore(s.database_url) if s.database_url else MemoryStore()
    auth = Auth(s, store, http)
    auth_module.install(auth)
    site_root = os.path.realpath(s.site_dir)

    async def site(request):
        rel = request.path_params.get("path", "") or "index.html"
        parts = rel.split("/")
        if any(p in ("", ".", "..") or p.startswith(".") or "\\" in p for p in parts):
            raise HTTPException(404)
        full = os.path.realpath(os.path.join(site_root, rel))
        if not full.startswith(site_root + os.sep) or not os.path.isfile(full):
            raise HTTPException(404)
        rel = os.path.relpath(full, site_root).replace(os.sep, "/")   # judged after resolving links and dots
        if not (rel in SITE_FILES or rel.startswith(SITE_DIRS)):
            raise HTTPException(404)
        if not s.site_public:
            person = await auth.current(request)
            if not person:
                if rel.endswith(".html"):
                    return RedirectResponse("/auth/login?next=" + ("/" if rel == "index.html" else "/" + rel), 303)
                raise HTTPException(401)
        headers = {"Cache-Control": "no-cache" if rel.endswith(".html") else "private, max-age=300"}
        if not s.site_public:
            headers["Cache-Control"] = "private, no-cache"
        return FileResponse(full, headers=headers, media_type=mimetypes.guess_type(full)[0])

    async def health(request):
        # the build (commit and time) in a header, so a deploy can see when the new one is live
        return PlainTextResponse("ok", headers={"X-Sertius-Version": os.environ.get("SX_VERSION", "")})

    async def staff_home(request):
        await auth.require_staff(request)
        return RedirectResponse("/staff/admin/", 303)

    async def not_signed_in(request, exc):
        if exc.status_code == 401 and "text/html" in request.headers.get("accept", "") and request.method == "GET":
            return RedirectResponse("/auth/login?next=" + auth.safe_next(request.url.path), 303)
        return PlainTextResponse(exc.detail or "", status_code=exc.status_code)

    async def my_links(request):
        """The staff pages this person may open, for the footer. Empty for everyone else."""
        from .roles import staff_pages
        from .texts import STAFF_LINKS
        person = await auth.current(request)
        lang = request.query_params.get("lang")
        lang = lang if lang in STAFF_LINKS else auth.lang(request)
        words = STAFF_LINKS[lang]
        links = [{"key": k, "href": path, "label": words[k]} for k, path in staff_pages(person)]
        return JSONResponse({"label": words["label"] if links else "", "links": links},
                            headers={"Cache-Control": "private, no-store"})

    async def links_js(request):
        return FileResponse(os.path.join(os.path.dirname(__file__), "static", "stafflinks.js"),
                            media_type="text/javascript", headers={"Cache-Control": "no-cache"})

    async def ops_page(request):
        await auth.require_permission(request, "read_operations")
        path = os.path.join(site_root, "ops.html")
        if not os.path.isfile(path):
            raise HTTPException(404)
        return FileResponse(path, media_type="text/html", headers={"Cache-Control": "no-store"})

    from . import ops as ops_module   # the operations page's script and its health.json (read_operations)

    routes = auth.routes() + [Route("/healthz", health), Route("/staff/", staff_home),
                              Route("/api/me/links", my_links), Route("/staff/links.js", links_js),
                              Route("/staff/ops/", ops_page)] + ops_module.routes(site_root)
    if isinstance(store, PgStore):
        from .admin import Admin
        routes += Admin(store).routes()
    try:
        from . import release   # the promotion page, when present
        routes.append(Mount("/staff/release", routes=release.routes))
    except ImportError:
        pass
    from . import spending   # what the platforms cost: /staff/spending/ (superuser and admin)
    routes.append(Mount("/staff/spending", routes=spending.routes))
    routes += [Route("/", site), Route("/{path:path}", site)]

    @contextlib.asynccontextmanager
    async def lifespan(app):
        task = None
        if isinstance(store, PgStore):
            from . import privacy

            async def daily():
                while True:
                    try:
                        result = await asyncio.to_thread(privacy.cleanup, store.pool)
                        logging.getLogger("sertius").info("privacy cleanup %s", result)
                    except Exception:   # a failed cleanup must not stop the server; the next day retries
                        logging.getLogger("sertius").exception("privacy cleanup failed")
                    await asyncio.sleep(86400)
            task = asyncio.create_task(daily())
        yield
        if task:
            task.cancel()

    app = Starlette(routes=routes, lifespan=lifespan, middleware=[Middleware(SecurityHeaders, settings=s), Middleware(BodyLimit)],
                    exception_handlers={HTTPException: not_signed_in})
    app.state.settings, app.state.auth, app.state.store = s, auth, store
    return app


def __getattr__(name):
    # `uvicorn server.app:app` builds the app on first use, so importing this module has no side effects
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
