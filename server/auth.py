"""Sign-in: routes under /auth, sessions, and the checks other pages use.

    person = await require_person(request)   # anyone signed in, else 401
    person = await require_staff(request)    # Sertius staff only, else 401 / 403

Who may sign in:
- Sertius staff: with Microsoft, from Sertius' own tenant (SX_STAFF_TENANT_ID). A staff member who is
  not yet in the person table is added with role 'sertius'. Sertius roles (superuser, admin, sertius)
  only count with that sign-in; someone with such a role is refused on any other way in.
  SX_SUPERUSERS (e-mail addresses) makes those people superuser at their next Sertius sign-in, so the
  first superuser needs no database work. Rights per role: server/roles.py.
- Customers: with Microsoft, Google or Apple, only when Sertius has added them to the person table
  (invitation). The first sign-in links the account to the person through a verified e-mail address;
  after that the account is recognised by the provider's own id, whatever its e-mail address becomes.

Sessions live in the database; the browser holds only a random token (the database keeps its hash).
"""
import base64
import hashlib
import hmac
import ipaddress
import json
import secrets
import time
from datetime import timedelta
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode

import httpx
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from . import roles
from .providers import SignInError, build, pkce_pair
from .store import now
from .texts import LANGS, T, PROVIDER_LABEL

SIGNIN_MAX_AGE = 600


class Auth:
    def __init__(self, settings, store, http=None):
        self.s = settings
        self.store = store
        self.providers = build(settings)
        self.http = http or httpx.AsyncClient()
        prefix = "__Host-" if settings.secure else ""
        self.session_cookie = prefix + "sx_session"
        self.signin_cookie = prefix + "sx_signin"

    # ------------------------------------------------------------------ small helpers
    def _sign(self, data):
        body = base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode()
        mac = base64.urlsafe_b64encode(hmac.new(self.s.secret, body.encode(), hashlib.sha256).digest()).decode()
        return body + "." + mac

    def _unsign(self, value):
        try:
            body, mac = value.split(".", 1)
            good = base64.urlsafe_b64encode(hmac.new(self.s.secret, body.encode(), hashlib.sha256).digest()).decode()
            if not hmac.compare_digest(mac, good):
                return None
            return json.loads(base64.urlsafe_b64decode(body))
        except (ValueError, AttributeError):
            return None

    @staticmethod
    def _hash(token):
        return hashlib.sha256(token.encode()).digest()

    @staticmethod
    def safe_next(value):
        """Only paths on this site: no other host, no scheme, no backslash tricks."""
        if not isinstance(value, str) or not value.startswith("/") or value.startswith("//") or "\\" in value:
            return "/"
        if any(ord(c) < 32 for c in value) or value.startswith("/auth/"):
            return "/"
        return value[:1000]

    def _ip(self, request):
        # behind a proxy, uvicorn's --proxy-headers (trusting only that proxy) has already set request.client
        ip = request.client.host if request.client else None
        try:
            return str(ipaddress.ip_address(ip)) if ip else None
        except ValueError:
            return None

    def lang(self, request):
        q = request.query_params.get("lang")
        if q in LANGS:
            return q
        for part in request.headers.get("accept-language", "").split(","):
            code = part.split(";")[0].strip()[:2].lower()
            if code in LANGS:
                return code
        return "en"

    def _set_cookie(self, resp, name, value, max_age, samesite="lax"):
        resp.set_cookie(name, value, max_age=max_age, path="/", secure=self.s.secure, httponly=True, samesite=samesite)

    def _clear_cookie(self, resp, name, samesite="lax"):
        resp.delete_cookie(name, path="/", secure=self.s.secure, httponly=True, samesite=samesite)

    def same_origin(self, request):
        origin = request.headers.get("origin")
        if origin:
            return origin == self.s.origin
        ref = request.headers.get("referer", "")
        return ref == self.s.origin or ref.startswith(self.s.origin + "/")

    # ------------------------------------------------------------------ who is signed in
    async def current(self, request):
        if "sx_person" in request.scope:
            return request.scope["sx_person"]
        token = request.cookies.get(self.session_cookie)
        person = None
        if token and 20 <= len(token) <= 100:
            person = await run_in_threadpool(self.store.get_session, self._hash(token))
            if person:
                person["effective_role"] = roles.effective_role(person)
                person["is_staff"] = person["effective_role"] in roles.STAFF
                person["permissions"] = sorted(roles.permissions(person))
        request.scope["sx_person"] = person
        return person

    async def require_person(self, request):
        if request.method not in ("GET", "HEAD", "OPTIONS") and not self.same_origin(request):
            raise HTTPException(403, "cross-site request refused")
        person = await self.current(request)
        if not person:
            raise HTTPException(401, "sign in first")
        return person

    async def require_staff(self, request):
        person = await self.require_person(request)
        if not person["is_staff"]:
            raise HTTPException(403, "for Sertius staff only")
        return person

    async def require_permission(self, request, permission):
        person = await self.require_person(request)
        if permission not in person["permissions"]:
            raise HTTPException(403, f"not allowed: {permission}")
        return person

    # ------------------------------------------------------------------ deciding who someone is
    def resolve(self, ident):
        """Find (or for staff, create) the person behind a checked identity. Raises SignInError."""
        st = self.store
        person = st.person_by_identity(ident.provider, ident.subject)
        if person is None:
            if ident.email and ident.email_verified:
                person = st.person_by_email(ident.email)
                # An invitation links one account, once. After that a verified address alone is not enough:
                # it may be an old account on a recycled address. Sertius' own tenant is the exception.
                if person is not None and not ident.staff_tenant and st.has_identity(person["id"]):
                    raise SignInError("already_linked", ident.email)
                if person is None and ident.staff_tenant:
                    person = st.create_person(ident.email, ident.first_name, ident.last_name, "sertius")
                if person is not None:
                    st.link_identity(ident.provider, ident.subject, person["id"], ident.email, ident.tenant_id)
            if person is None:
                raise SignInError("unverified" if ident.email and not ident.email_verified else "not_invited",
                                  ident.email)
        else:
            st.touch_identity(ident.provider, ident.subject)
        if person.get("sign_in_revoked_at"):
            raise SignInError("revoked", person["email"])
        if person["role"] in roles.STAFF and not ident.staff_tenant:
            raise SignInError("staff_use_microsoft", person["email"])
        if ident.staff_tenant and person["email"].lower() in self.s.superusers and person["role"] != "superuser":
            st.set_role(person["id"], "superuser")
            person["role"] = "superuser"
        if (ident.first_name or ident.last_name) and not (person["first_name"] or person["last_name"]):
            st.fill_name(person["id"], ident.first_name, ident.last_name)
        return person

    async def start_session(self, request, person, provider, staff_tenant, next_path):
        staff = bool(staff_tenant) and person["role"] in roles.STAFF
        hours = self.s.staff_session_hours if staff else self.s.session_hours
        token = secrets.token_urlsafe(32)
        old = request.cookies.get(self.session_cookie)
        if old and 20 <= len(old) <= 100:
            await run_in_threadpool(self.store.end_session, self._hash(old))
        await run_in_threadpool(self.store.create_session, self._hash(token), person["id"], provider, staff,
                                now() + timedelta(hours=hours), request.headers.get("user-agent"))
        resp = RedirectResponse(self.safe_next(next_path), status_code=303)
        self._set_cookie(resp, self.session_cookie, token, hours * 3600)
        return resp

    # ------------------------------------------------------------------ pages and endpoints
    def login_page(self, request, error="", email="", status=200):
        lang = self.lang(request)
        t = T[lang]
        nxt = self.safe_next(request.query_params.get("next", "/"))
        buttons = []
        for name in self.providers:
            href = f"/auth/start/{name}?" + urlencode({"next": nxt})
            buttons.append(f'<a class="prov {name}" href="{escape(href)}">{ICONS[name]}<span>{escape(t["continue"].format(PROVIDER_LABEL[name]))}</span></a>')
        if self.s.dev_login:
            buttons.append(f'<a class="prov dev" href="/auth/dev?{escape(urlencode({"next": nxt}))}"><span>Development sign-in</span></a>')
        if not buttons:
            buttons.append(f'<p class="note">{escape(t["none"])}</p>')
        msg = ""
        if error:
            text = t["errors"].get(error, t["errors"]["failed"])
            msg = f'<p class="msg{" ok" if error == "signed_out" else ""}" role="alert">{escape(text.format(email=email or "—"))}</p>'
        langs = " ".join(
            f'<a href="?{escape(urlencode({"lang": l, "next": nxt}))}"{" aria-current=true" if l == lang else ""}>{l.upper()}</a>'
            for l in LANGS)
        banner = f'<div class="staging">{escape(t["staging"])}</div>' if self.s.env == "staging" else ""
        html = PAGE.format(lang=lang, title=escape(t["title"]), banner=banner, langs=langs, lead=escape(t["lead"]),
                           msg=msg, buttons="\n".join(buttons), staff=escape(t["staff"]), apple=escape(t["apple"]),
                           privacy=escape(t["privacy"]))
        return HTMLResponse(html, status_code=status, headers={"Cache-Control": "no-store"})

    async def login(self, request):
        if request.query_params.get("signed_out"):
            return self.login_page(request, "signed_out")
        return self.login_page(request)

    async def start(self, request):
        name = request.path_params["provider"]
        prov = self.providers.get(name)
        if not prov:
            return self.login_page(request, "failed", status=404)
        state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        verifier, challenge = pkce_pair()
        data = {"p": name, "s": state, "n": nonce, "v": verifier, "x": int(time.time()) + SIGNIN_MAX_AGE,
                "next": self.safe_next(request.query_params.get("next", "/")), "l": self.lang(request)}
        resp = RedirectResponse(prov.authorize(state, nonce, challenge), status_code=303)
        # Apple posts the answer back from its own site, so that cookie must travel on a cross-site POST
        same = "none" if (prov.form_post and self.s.secure) else "lax"
        self._set_cookie(resp, self.signin_cookie, self._sign(data), SIGNIN_MAX_AGE, samesite=same)
        resp.headers["Cache-Control"] = "no-store"
        return resp

    async def callback(self, request):
        name = request.path_params["provider"]
        prov = self.providers.get(name)
        if not prov:
            return self.login_page(request, "failed", status=404)
        if request.method == "POST":
            if not prov.form_post:
                return self.login_page(request, "failed", status=405)
            form = await request.form()
            params = {k: form.get(k) for k in ("code", "state", "error", "user")}
        else:
            if prov.form_post:
                return self.login_page(request, "failed", status=405)
            params = {k: request.query_params.get(k) for k in ("code", "state", "error")}
        same = "none" if (prov.form_post and self.s.secure) else "lax"
        data = self._unsign(request.cookies.get(self.signin_cookie, ""))
        ip = self._ip(request)

        def fail(code, detail="", email=""):
            self.store.log(name, code, None, email, detail, ip)
            resp = self.login_page(request, code, email, status=400 if code not in ("not_invited", "revoked", "staff_use_microsoft", "already_linked") else 403)
            self._clear_cookie(resp, self.signin_cookie, same)
            return resp

        if params.get("error"):
            return await run_in_threadpool(fail, "cancelled", str(params["error"])[:100])
        if not data or data.get("p") != name or int(data.get("x", 0)) < time.time():
            return await run_in_threadpool(fail, "expired", "no or stale sign-in cookie")
        if not params.get("state") or not hmac.compare_digest(str(params["state"]), data["s"]):
            return await run_in_threadpool(fail, "expired", "state does not match")
        if not params.get("code"):
            return await run_in_threadpool(fail, "failed", "no code")
        request.scope["query_string"] = urlencode({"lang": data.get("l", "en")}).encode()  # show errors in their language
        try:
            ident = await prov.sign_in(str(params["code"]), data["v"], data["n"], self.http, params.get("user"))
            person = await run_in_threadpool(self.resolve, ident)
        except SignInError as e:
            code = e.code if e.code in ("not_invited", "unverified", "revoked", "staff_use_microsoft", "already_linked") else "failed"
            return await run_in_threadpool(fail, code, e.detail, getattr(e, "detail", "") if code != "failed" else "")
        except httpx.HTTPError as e:
            return await run_in_threadpool(fail, "failed", f"network: {e.__class__.__name__}")
        await run_in_threadpool(self.store.log, name, "ok", person["id"], ident.email,
                                "staff" if ident.staff_tenant else "", ip)
        resp = await self.start_session(request, person, name, ident.staff_tenant, data.get("next", "/"))
        self._clear_cookie(resp, self.signin_cookie, same)
        return resp

    async def me(self, request):
        p = await self.current(request)
        if not p:
            return JSONResponse({"signed_in": False, "providers": list(self.providers)},
                                headers={"Cache-Control": "no-store"})
        return JSONResponse({"signed_in": True, "id": p["id"], "email": p["email"], "first_name": p["first_name"],
                             "last_name": p["last_name"], "role": p["effective_role"], "is_staff": p["is_staff"],
                             "permissions": p["permissions"], "organisation_id": p["organisation_id"],
                             "site_id": p["site_id"], "provider": p["provider"]}, headers={"Cache-Control": "no-store"})

    async def logout(self, request):
        if request.method == "GET":
            t = T[self.lang(request)]
            html = PAGE_LOGOUT.format(lang=self.lang(request), title=escape(t["signout"]), button=escape(t["signout"]))
            return HTMLResponse(html, headers={"Cache-Control": "no-store"})
        if not self.same_origin(request):
            raise HTTPException(403, "cross-site request refused")
        person = await self.current(request)
        token = request.cookies.get(self.session_cookie)
        if token and 20 <= len(token) <= 100:
            await run_in_threadpool(self.store.end_session, self._hash(token))
        if person:
            await run_in_threadpool(self.store.log, person["provider"], "signed_out", person["id"], person["email"],
                                    "", self._ip(request))
        resp = RedirectResponse("/auth/login?signed_out=1", status_code=303)
        self._clear_cookie(resp, self.session_cookie)
        return resp

    async def dev(self, request):
        """Local only (refused by the settings check elsewhere): sign in as any e-mail address."""
        if not self.s.dev_login or self.s.env != "development" or self._ip(request) not in ("127.0.0.1", "::1"):
            raise HTTPException(404)
        if request.method == "GET":
            nxt = escape(self.safe_next(request.query_params.get("next", "/")))
            return HTMLResponse(PAGE_DEV.format(next=nxt))
        if not self.same_origin(request):
            raise HTTPException(403, "cross-site request refused")
        form = await request.form()
        email = str(form.get("email", "")).strip()
        role = str(form.get("role", "customer"))
        if "@" not in email or role not in roles.ROLES or role == "site":
            return HTMLResponse("e-mail address and a role (not site) needed", status_code=400)
        staff = role in roles.STAFF
        person = await run_in_threadpool(self.store.create_person, email, "", "", role)
        if person["role"] != role:
            await run_in_threadpool(self.store.set_role, person["id"], role)
            person["role"] = role
        await run_in_threadpool(self.store.log, "dev", "ok", person["id"], email, "development sign-in", self._ip(request))
        return await self.start_session(request, person, "dev", staff, str(form.get("next", "/")))

    async def emergency(self, request):
        """A one-time link made on the host (server/EMERGENCY.md) for a superuser when normal sign-in is out.
        GET only shows a button, so a mail scanner that opens the link does not spend it."""
        token = request.path_params["token"]
        if not (20 <= len(token) <= 100):
            raise HTTPException(404)
        if request.method == "GET":
            return HTMLResponse(PAGE_EMERGENCY, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        if not self.same_origin(request):
            raise HTTPException(403, "cross-site request refused")
        row = await run_in_threadpool(self.store.use_emergency_link, self._hash(token))
        ip = self._ip(request)
        if not row:
            await run_in_threadpool(self.store.log, "emergency", "failed", None, None, "unknown, used or expired link", ip)
            raise HTTPException(404, "this link is unknown, used or expired")
        person_id, reason = row
        person = await run_in_threadpool(self.store.person_by_id, person_id)
        if not person or person["role"] != "superuser" or person.get("sign_in_revoked_at"):
            await run_in_threadpool(self.store.log, "emergency", "revoked", person_id, None, "not an active superuser", ip)
            raise HTTPException(403, "only an active superuser can use an emergency link")
        await run_in_threadpool(self.store.log, "emergency", "ok", person_id, person["email"], reason, ip)
        await run_in_threadpool(self.store.emergency_event, person_id, reason)
        token_new = secrets.token_urlsafe(32)
        await run_in_threadpool(self.store.create_session, self._hash(token_new), person_id, "emergency", True,
                                now() + timedelta(hours=1), request.headers.get("user-agent"))
        resp = RedirectResponse("/staff/", status_code=303)
        self._set_cookie(resp, self.session_cookie, token_new, 3600)
        return resp

    def routes(self):
        return [
            Route("/auth/emergency/{token}", self.emergency, methods=["GET", "POST"]),
            Route("/auth/login", self.login),
            Route("/auth/start/{provider}", self.start),
            Route("/auth/callback/{provider}", self.callback, methods=["GET", "POST"]),
            Route("/auth/me", self.me),
            Route("/auth/logout", self.logout, methods=["GET", "POST"]),
            Route("/auth/dev", self.dev, methods=["GET", "POST"]),
        ]


# The running app sets this, so other modules can do `from server.auth import require_staff`.
_auth = None


def install(auth):
    global _auth
    _auth = auth


async def require_person(request):
    return await _auth.require_person(request)


async def require_staff(request):
    return await _auth.require_staff(request)


async def require_permission(request, permission):
    """e.g. `await require_permission(request, "deploy")`; permissions are listed in server/roles.py."""
    return await _auth.require_permission(request, permission)


ICONS = {
    "microsoft": '<svg width="18" height="18" viewBox="0 0 21 21" aria-hidden="true"><rect x="1" y="1" width="9" height="9" fill="#f25022"/><rect x="11" y="1" width="9" height="9" fill="#7fba00"/><rect x="1" y="11" width="9" height="9" fill="#00a4ef"/><rect x="11" y="11" width="9" height="9" fill="#ffb900"/></svg>',
    "google": '<svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.3l7.9 6.1C12.4 13.6 17.7 9.5 24 9.5z"/><path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 6.9l7.4 5.7c4.3-4 6.9-9.9 6.9-17.1z"/><path fill="#FBBC05" d="M10.5 28.6c-.5-1.4-.8-3-.8-4.6s.3-3.2.8-4.6l-7.9-6.1C.9 16.6 0 20.2 0 24s.9 7.4 2.6 10.7l7.9-6.1z"/><path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.4-5.7c-2.1 1.4-4.8 2.3-8.5 2.3-6.3 0-11.6-4.2-13.5-9.9l-7.9 6.1C6.6 42.6 14.6 48 24 48z"/></svg>',
    "apple": '<svg width="16" height="18" viewBox="0 0 17 20" aria-hidden="true"><path fill="currentColor" d="M14.1 10.6c0-2.6 2.1-3.8 2.2-3.9-1.2-1.8-3.1-2-3.7-2-1.6-.2-3.1.9-3.9.9-.8 0-2-.9-3.4-.9C3.6 4.8 2 5.8 1 7.3c-1.9 3.3-.5 8.2 1.4 10.9.9 1.3 2 2.8 3.4 2.7 1.4-.1 1.9-.9 3.5-.9s2.1.9 3.5.9c1.5 0 2.4-1.3 3.300-2.700 1-1.5 1.5-3 1.5-3.1-.1 0-2.9-1.1-3-4.5zM11.500 3c.7-.9 1.200-2.100 1.100-3.300-1 0-2.300.7-3 1.600-.7.8-1.300 2-1.100 3.200 1.100.1 2.300-.6 3-1.500z"/></svg>',
}

STYLE = """
:root{--leaf:#2fac66;--leaf-deep:#1f7f4a;--sky:#93d4ee;--sky-20:#e9f6fb;--sand:#fdd491;--ink:#1e1e1e;--text:#333;--muted:#6b6f6c;--line:#e3e6e4;--font:"Inter","Helvetica Neue",Arial,sans-serif}
*{box-sizing:border-box}html,body{margin:0}
body{background:var(--sky-20);color:var(--text);font-family:var(--font);font-size:15px;line-height:1.55;-webkit-font-smoothing:antialiased;min-height:100vh}
.staging{background:var(--sand);color:var(--ink);font-size:13px;padding:8px 20px;text-align:center;font-weight:600}
header{background:var(--ink);color:#fff}
header .in{max-width:1180px;margin:0 auto;padding:18px 20px;display:flex;align-items:baseline;gap:12px}
header b{font-weight:600;font-size:22px}header span{font-weight:300;font-size:16px;color:var(--sky)}
header nav{margin-left:auto;display:flex;gap:4px}
header nav a{color:#fff;text-decoration:none;font-size:13px;padding:4px 10px;border-radius:100px}
header nav a[aria-current]{background:var(--leaf)}
main{max-width:440px;margin:56px auto;padding:0 20px}
.card{background:#fff;border:1px solid var(--line);border-radius:16px;padding:32px 28px}
h1{color:var(--ink);font-weight:300;font-size:30px;margin:0 0 8px}
p{margin:0 0 18px}.lead{font-weight:300}
.prov{display:flex;align-items:center;gap:12px;justify-content:center;width:100%;margin:0 0 10px;padding:11px 18px;border:1px solid var(--ink);border-radius:100px;background:#fff;color:var(--ink);text-decoration:none;font-weight:500}
.prov:hover{background:#f5f5f5}.prov.apple{background:#000;color:#fff;border-color:#000}.prov.apple:hover{background:#222}
.prov:focus-visible,button:focus-visible,a:focus-visible{outline:2px solid var(--leaf);outline-offset:2px}
.msg{background:#fdecea;border:1px solid #f3c2bd;color:#7a1d14;border-radius:10px;padding:10px 14px;font-size:14px}
.msg.ok{background:#e9f6ee;border-color:#bfe3cc;color:#1f5e37}
.note{font-size:13px;color:var(--muted);margin:16px 0 0}
.note+.note{margin-top:8px}
button{font:inherit;border:0;background:var(--leaf);color:#fff;padding:10px 22px;border-radius:100px;cursor:pointer}
"""

# Sertius' nine-dot symbol as page icon; the block is written by site/icon.py (data: links, no braces).
ICON = (Path(__file__).resolve().parent / "static" / "icon.html").read_text(encoding="utf-8").strip()

PAGE = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>{title} · Sertius Legal Update</title>
""" + ICON + """<style>""" + STYLE.replace("{", "{{").replace("}", "}}") + """</style></head>
<body>{banner}<header><div class="in"><b>Sertius</b><span>Legal Update</span><nav aria-label="Language">{langs}</nav></div></header>
<main><div class="card"><h1>{title}</h1><p class="lead">{lead}</p>{msg}
{buttons}
<p class="note">{staff}</p><p class="note">{apple}</p><p class="note">{privacy}</p></div></main></body></html>"""

PAGE_LOGOUT = """<!DOCTYPE html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>{title}</title>""" + ICON + """<style>""" + STYLE.replace("{", "{{").replace("}", "}}") + """</style></head>
<body><header><div class="in"><b>Sertius</b><span>Legal Update</span></div></header>
<main><div class="card"><h1>{title}</h1><form method="post" action="/auth/logout"><button type="submit">{button}</button></form></div></main></body></html>"""

PAGE_EMERGENCY = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex">
<title>Emergency sign-in</title>""" + ICON + """<style>""" + STYLE + """</style></head>
<body><header><div class="in"><b>Sertius</b><span>Legal Update</span></div></header><main><div class="card">
<h1>Emergency sign-in</h1><p>This link works once and gives one hour of superuser access. It is recorded.</p>
<form method="post"><button type="submit">Sign in</button></form></div></main></body></html>"""

PAGE_DEV = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Development sign-in</title>""" + ICON + """</head>
<body style="font-family:sans-serif;max-width:420px;margin:60px auto"><h1>Development sign-in</h1>
<p>Only on a local development server.</p>
<form method="post"><input type="hidden" name="next" value="{next}">
<p><label>E-mail <input name="email" type="email" required></label></p>
<p><label>Role <select name="role"><option>superuser</option><option>admin</option><option>sertius</option>
<option selected>customer</option></select></label></p><button>Sign in</button></form></body></html>"""
