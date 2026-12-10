"""Release page on the app server: promote dev to staging or staging to production, or roll back, without
opening GitHub.

Mounted by server/app.py at /staff/release. The contract is ops/RELEASE.md; the page is release.html.

    GET  /             the release page (release.html from the repository root), never cached
    GET  /release.js   its script (no inline scripts under the server's Content-Security-Policy)
    GET  /state        {"builds": {"dev": dev/build.json, "staging": staging/build.json},
                        "releases": ops/releases.json}, read from main through the GitHub API so it is
                       current (Pages can lag by minutes). A missing build is null; a missing log is
                       {"releases": [], "staging": []}
    GET  /run-status   ?workflow=promote|rollback: the latest 5 runs of that workflow
    POST /promote      {"from": "dev"|"staging" (default "staging"), "sha", "note"}: starts promote.yml
    POST /rollback     {"release", "note"}: starts rollback.yml

Who may do what. Every route except the page needs a signed-in staff member (server.auth.require_staff,
which also answers 401/403 itself and checks the Origin on POST). Reading is open to any staff member;
promote and rollback need the permission "deploy" (server.auth.require_permission, granted to the
superuser role only, and only when signed in the way that gives Sertius rights). The name in the release
history ("by") is always taken from the session, never from the request.

What is checked before starting a workflow. A promotion must name exactly the commit in the current
build.json of the stage it promotes from (dev/build.json or staging/build.json), and that build must have
passed; otherwise 409 with the reason. A rollback
must name an existing release that is not the newest. A note is at most 500 characters. The workflows
check again on their side.

How the server talks to GitHub. As a GitHub App installed on the repository (permissions: Actions read
and write, Contents read). Environment:

    SX_GITHUB_APP_ID    the App's id
    SX_GITHUB_APP_KEY   the App's private key: the PEM text itself, or a file path starting with "/"
    SX_GITHUB_REPO      owner/name, default timpashuysen/sertius-legal-update

Without the first two, every route except the page answers 503 and says which setting is missing. The
installation token is kept in memory and renewed five minutes before it expires. When GitHub fails or
cannot be reached the answer is 502 with a short message.

Every promote and rollback attempt is logged (who, what, result) on the logger "sertius.release".
"""

from __future__ import annotations

import functools
import json
import logging
import os
import re
import time
from datetime import datetime
from pathlib import Path

import httpx
import jwt
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

try:
    from server.auth import require_staff, require_permission
except ImportError:  # the auth module is not deployed: refuse everything rather than run unguarded
    require_staff = require_permission = None

log = logging.getLogger("sertius.release")

API = "https://api.github.com"
DEFAULT_REPO = "timpashuysen/sertius-legal-update"
WORKFLOWS = {"promote": "promote.yml", "rollback": "rollback.yml"}
PAGE = Path(__file__).resolve().parent.parent / "release.html"
SCRIPT = PAGE.with_name("release.js")
NOTE_MAX = 500
TIMEOUT = httpx.Timeout(15.0, connect=5.0)
RENEW_BEFORE = 300  # seconds before expiry at which a cached installation token is replaced

SHA_RE = re.compile(r"[0-9a-fA-F]{40}")
RELEASE_RE = re.compile(r"release-[0-9]+")
STAGES = ("dev", "staging")  # the stages that can be promoted: dev -> staging, staging -> production
NEXT = {"dev": "staging", "staging": "production"}


# ---------------------------------------------------------------- errors

class Refused(Exception):
    """A request this module turns down. Becomes a JSON answer {"error": message}."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def _endpoint(fn):
    """Turn Refused into a JSON answer. HTTPException from require_staff passes through untouched."""
    @functools.wraps(fn)
    async def wrapper(request: Request) -> Response:
        try:
            return await fn(request)
        except Refused as e:
            return JSONResponse({"error": e.message}, status_code=e.status, headers={"Cache-Control": "no-store"})
    return wrapper


# ---------------------------------------------------------------- authorization

async def _staff(request: Request) -> dict:
    if require_staff is None:
        raise Refused(503, "Sign-in is not available on this server (server.auth is missing).")
    return await require_staff(request)


async def _deployer(request: Request) -> dict:
    """Only someone with the permission "deploy" (superuser) may promote or roll back. server.auth decides;
    it raises 401/403 itself, which passes through untouched."""
    if require_permission is None:
        raise Refused(503, "Sign-in is not available on this server (server.auth is missing).")
    return await require_permission(request, "deploy")


def _by(person: dict) -> str:
    name = " ".join(p for p in (person.get("first_name"), person.get("last_name")) if p).strip()
    email = (person.get("email") or "").strip()
    # only the name: the release history is published with the site while the repository is public
    return name or (email.split("@")[0] if email else "") or "person %s" % (person.get("id") or "unknown")


# ---------------------------------------------------------------- GitHub

class GitHubError(Exception):
    pass


_transport: httpx.AsyncBaseTransport | None = None  # tests put an httpx.MockTransport here
_app: "GitHubApp | None" = None


def use_transport(transport: httpx.AsyncBaseTransport | None) -> None:
    """For tests: send all GitHub traffic through this transport, and forget cached tokens."""
    global _transport, _app
    _transport = transport
    _app = None


def _config() -> tuple[str, str, str]:
    app_id = os.environ.get("SX_GITHUB_APP_ID", "").strip()
    key = os.environ.get("SX_GITHUB_APP_KEY", "").strip()
    repo = os.environ.get("SX_GITHUB_REPO", "").strip() or DEFAULT_REPO
    missing = [n for n, v in (("SX_GITHUB_APP_ID", app_id), ("SX_GITHUB_APP_KEY", key)) if not v]
    if missing:
        raise Refused(503, "Releases are not configured on this server: " + " and ".join(missing)
                      + (" is" if len(missing) == 1 else " are") + " not set.")
    if key.startswith("/"):
        try:
            key = Path(key).read_text()
        except OSError:
            raise Refused(503, "Releases are not configured on this server: the key file in SX_GITHUB_APP_KEY cannot be read.")
    elif "\\n" in key and "\n" not in key:
        key = key.replace("\\n", "\n")  # PEM pasted into a one-line variable
    return app_id, key, repo


def _github() -> "GitHubApp":
    global _app
    app_id, key, repo = _config()
    if _app is None or (_app.app_id, _app.key, _app.repo) != (app_id, key, repo):
        _app = GitHubApp(app_id, key, repo)
    return _app


class GitHubApp:
    """Calls the GitHub API as an installation of a GitHub App on one repository."""

    def __init__(self, app_id: str, key: str, repo: str, clock=time.time):
        self.app_id, self.key, self.repo, self.clock = app_id, key, repo, clock
        self._installation: int | None = None
        self._token: str | None = None
        self._token_until = 0.0

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=API, timeout=TIMEOUT, transport=_transport,
                                 headers={"Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28",
                                          "User-Agent": "sertius-release"})

    def _app_jwt(self) -> str:
        now = int(self.clock())
        try:
            return jwt.encode({"iat": now - 60, "exp": now + 540, "iss": str(self.app_id)}, self.key, algorithm="RS256")
        except Exception as e:  # a malformed key shows up here
            raise Refused(503, "Releases are not configured on this server: SX_GITHUB_APP_KEY is not a valid private key.") from e

    async def _send(self, client: httpx.AsyncClient, method: str, url: str, **kw) -> httpx.Response:
        try:
            return await client.request(method, url, **kw)
        except httpx.HTTPError as e:
            raise GitHubError(f"GitHub could not be reached ({type(e).__name__}).") from e

    async def token(self, client: httpx.AsyncClient) -> str:
        if self._token and self.clock() < self._token_until:
            return self._token
        auth = {"Authorization": "Bearer " + self._app_jwt()}
        if self._installation is None:
            r = await self._send(client, "GET", f"/repos/{self.repo}/installation", headers=auth)
            _check(r, "finding the GitHub App installation")
            self._installation = r.json()["id"]
        r = await self._send(client, "POST", f"/app/installations/{self._installation}/access_tokens", headers=auth)
        if r.status_code == 404:
            self._installation = None  # app reinstalled: look it up again next time
        _check(r, "getting a GitHub App token")
        body = r.json()
        expires = datetime.fromisoformat(body["expires_at"].replace("Z", "+00:00")).timestamp()
        self._token, self._token_until = body["token"], expires - RENEW_BEFORE
        return self._token

    async def call(self, method: str, path: str, *, raw: bool = False, **kw) -> httpx.Response:
        """One API call with the installation token. Answers are returned as they are; see _check."""
        async with self._client() as client:
            headers = {"Authorization": "Bearer " + await self.token(client)}
            if raw:
                headers["Accept"] = "application/vnd.github.raw+json"
            r = await self._send(client, method, path.replace("{repo}", self.repo), headers=headers, **kw)
            if r.status_code == 401:
                self._token = None  # revoked or expired early: mint a new one next time
            return r

    async def file_json(self, path: str):
        """A JSON file on main, or None when it does not exist."""
        r = await self.call("GET", f"/repos/{{repo}}/contents/{path}", raw=True, params={"ref": "main"})
        if r.status_code == 404:
            return None
        _check(r, f"reading {path}")
        try:
            return json.loads(r.content)
        except ValueError as e:
            raise GitHubError(f"{path} on main is not valid JSON.") from e


def _check(r: httpx.Response, what: str) -> None:
    if r.is_success:
        return
    try:
        msg = (r.json() or {}).get("message") or ""
    except ValueError:
        msg = ""
    raise GitHubError(f"GitHub refused {what} ({r.status_code}{': ' + msg[:200] if msg else ''}).")


async def _gh(coro_fn, *args, **kw):
    try:
        return await coro_fn(*args, **kw)
    except GitHubError as e:
        raise Refused(502, str(e)) from e


async def _build(gh: GitHubApp, stage: str) -> dict | None:
    build = await _gh(gh.file_json, f"{stage}/build.json")
    return build if isinstance(build, dict) else None


async def _releases(gh: GitHubApp) -> dict:
    releases = await _gh(gh.file_json, "ops/releases.json")
    if not isinstance(releases, dict):
        releases = {}
    for key in ("releases", "staging"):
        if not isinstance(releases.get(key), list):
            releases[key] = []
    return releases


async def _state(gh: GitHubApp) -> dict:
    builds = {stage: await _build(gh, stage) for stage in STAGES}
    return {"builds": builds, "releases": await _releases(gh)}


async def _dispatch(gh: GitHubApp, kind: str, inputs: dict) -> None:
    r = await _gh(gh.call, "POST", f"/repos/{{repo}}/actions/workflows/{WORKFLOWS[kind]}/dispatches",
                  json={"ref": "main", "inputs": inputs})
    try:
        _check(r, f"starting {WORKFLOWS[kind]}")
    except GitHubError as e:
        raise Refused(502, str(e)) from e


# ---------------------------------------------------------------- input

async def _body(request: Request) -> dict:
    try:
        body = await request.json()
    except ValueError:
        raise Refused(400, "The request body is not valid JSON.")
    if not isinstance(body, dict):
        raise Refused(400, "The request body must be a JSON object.")
    return body


def _note(body: dict) -> str:
    note = body.get("note")
    if note is None:
        return ""
    if not isinstance(note, str):
        raise Refused(400, "The note must be text.")
    note = note.strip()
    if len(note) > NOTE_MAX:
        raise Refused(400, f"The note is longer than {NOTE_MAX} characters.")
    return note


# ---------------------------------------------------------------- routes

async def page(request: Request) -> Response:
    # On the app server the page is for staff only (permission view_release, like the footer link);
    # the copy on the static site asks /auth/me who is signed in.
    if require_permission is not None:
        await require_permission(request, "view_release")
    try:
        html = PAGE.read_text(encoding="utf-8")
    except OSError:
        return Response("release.html is missing on this server.", status_code=404, media_type="text/plain")
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


async def script(request: Request) -> Response:
    # separate file: the server's Content-Security-Policy allows no inline scripts
    try:
        js = SCRIPT.read_text(encoding="utf-8")
    except OSError:
        return Response("release.js is missing on this server.", status_code=404, media_type="text/plain")
    return Response(js, media_type="application/javascript", headers={"Cache-Control": "no-store"})


@_endpoint
async def state(request: Request) -> Response:
    await _staff(request)
    gh = _github()
    return JSONResponse(await _state(gh), headers={"Cache-Control": "no-store"})


@_endpoint
async def run_status(request: Request) -> Response:
    await _staff(request)
    kind = request.query_params.get("workflow", "")
    if kind not in WORKFLOWS:
        raise Refused(400, "workflow must be promote or rollback.")
    gh = _github()
    r = await _gh(gh.call, "GET", f"/repos/{{repo}}/actions/workflows/{WORKFLOWS[kind]}/runs", params={"per_page": 5})
    try:
        _check(r, f"listing runs of {WORKFLOWS[kind]}")
    except GitHubError as e:
        raise Refused(502, str(e)) from e
    keep = ("id", "status", "conclusion", "html_url", "created_at")
    runs = [{k: run.get(k) for k in keep} for run in (r.json().get("workflow_runs") or [])[:5]]
    return JSONResponse({"runs": runs}, headers={"Cache-Control": "no-store"})


@_endpoint
async def promote(request: Request) -> Response:
    person = await _deployer(request)
    who = _by(person)
    try:
        body = await _body(request)
        source = body.get("from", "staging")
        if source not in STAGES:
            raise Refused(400, "from must be dev or staging.")
        sha = body.get("sha")
        if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
            raise Refused(400, "sha must be a full 40-character commit id.")
        sha = sha.lower()
        note = _note(body)
        gh = _github()
        build = await _build(gh, source)
        if not build or not build.get("sha"):
            raise Refused(409, f"There is no {source} build to promote.")
        if str(build["sha"]).lower() != sha:
            raise Refused(409, f"{source.capitalize()} has changed since this page was loaded. Reload the page and review the new changes.")
        if build.get("passed") is not True:
            raise Refused(409, f"The checks on {source} did not pass for this commit, so it cannot be promoted.")
        await _dispatch(gh, "promote", {"from": source, "sha": sha, "by": who, "note": note})
    except Refused as e:
        log.warning("promote refused: by=%s status=%s reason=%s", who, e.status, e.message)
        raise
    log.info("promote started: by=%s from=%s to=%s sha=%s note=%r", who, source, NEXT[source], sha, note)
    return JSONResponse({"started": True}, status_code=202)


@_endpoint
async def rollback(request: Request) -> Response:
    person = await _deployer(request)
    who = _by(person)
    try:
        body = await _body(request)
        release = body.get("release")
        if not isinstance(release, str) or not RELEASE_RE.fullmatch(release):
            raise Refused(400, "release must look like release-3.")
        note = _note(body)
        gh = _github()
        releases = (await _releases(gh))["releases"]
        ids = [r.get("id") for r in releases if isinstance(r, dict)]
        if release not in ids:
            raise Refused(409, f"{release} is not in the release history.")
        if ids[0] == release:
            raise Refused(409, f"{release} is the current release; there is nothing to roll back to.")
        await _dispatch(gh, "rollback", {"release": release, "by": who, "note": note})
    except Refused as e:
        log.warning("rollback refused: by=%s status=%s reason=%s", who, e.status, e.message)
        raise
    log.info("rollback started: by=%s release=%s note=%r", who, release, note)
    return JSONResponse({"started": True}, status_code=202)


routes = [
    Route("/", page, methods=["GET"]),
    Route("/release.js", script, methods=["GET"]),
    Route("/state", state, methods=["GET"]),
    Route("/run-status", run_status, methods=["GET"]),
    Route("/promote", promote, methods=["POST"]),
    Route("/rollback", rollback, methods=["POST"]),
]
