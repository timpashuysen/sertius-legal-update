"""Offline tests of sign-in, sessions and site access, against fake Microsoft, Google and Apple servers.

    python -m unittest server.test_server             # in memory
    SX_TEST_DATABASE_URL=postgresql://... python -m unittest server.test_server   # also against PostgreSQL

The PostgreSQL run loads db/schema.sql into the given database and removes its own rows afterwards.
"""
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from starlette.testclient import TestClient

from server.app import create_app
from server.config import Settings
from server.store import MemoryStore

STAFF_TID = "11111111-2222-3333-4444-555555555555"
OTHER_TID = "99999999-8888-7777-6666-555555555555"
URL = "https://testserver"

ISSUERS = {
    "google": lambda c: "https://accounts.google.com",
    "apple": lambda c: "https://appleid.apple.com",
    "microsoft": lambda c: f"https://login.microsoftonline.com/{c.get('tid')}/v2.0",
}
AUD = {"google": "g-client", "apple": "com.sertius.web", "microsoft": "ms-client"}


class FakeIdP:
    """Answers the providers' key and token addresses. Tokens are minted when the code is exchanged."""

    def __init__(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.kid = "k1"
        self.codes = {}
        self.token_requests = []
        self.down = False
        self.key_issuer = None

    def jwks(self):
        jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        jwk.update(kid=self.kid, use="sig", alg="RS256")
        if self.key_issuer:
            jwk["issuer"] = self.key_issuer
        return {"keys": [jwk]}

    def mint(self, claims, key=None, kid=None, alg="RS256"):
        return jwt.encode(claims, key or self.key, algorithm=alg, headers={"kid": kid or self.kid})

    def handler(self, request):
        if self.down:
            raise httpx.ConnectError("down")
        url = str(request.url)
        if url.endswith(("/keys", "/certs")):
            return httpx.Response(200, json=self.jwks())
        if request.method == "POST" and "token" in url:
            form = parse_qs(request.content.decode())
            self.token_requests.append((url, form))
            code = form["code"][0]
            if code not in self.codes:
                return httpx.Response(400, json={"error": "invalid_grant"})
            token = self.codes.pop(code)
            return httpx.Response(200, json={"id_token": token, "access_token": "x", "token_type": "Bearer"})
        return httpx.Response(404)


def apple_key_pem():
    k = ec.generate_private_key(ec.SECP256R1())
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                           serialization.NoEncryption()).decode()


def settings(site_dir, **kw):
    base = dict(
        env="production", public_url=URL, secret=b"s" * 40, database_url="postgresql://unused", site_dir=site_dir,
        staff_tenant_id=STAFF_TID, microsoft_client_id="ms-client", microsoft_client_secret="ms-secret",
        google_client_id="g-client", google_client_secret="g-secret",
        apple_client_id="com.sertius.web", apple_team_id="TEAM123456", apple_key_id="KEY1234567",
        apple_private_key=APPLE_PEM,
    )
    base.update(kw)
    return Settings(**base)


APPLE_PEM = apple_key_pem()


class Base(unittest.TestCase):
    def make_store(self):
        return MemoryStore()

    def add_person(self, email, role="customer"):
        return self.store.add_person(email, role)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        for name, body in {"index.html": "<h1>digest</h1>", "compliance.html": "<h1>log</h1>",
                           "CLAUDE.md": "secret notes", "data/status.json": "{}", "flags/eu.svg": "<svg/>"}.items():
            os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
            with open(os.path.join(d, name), "w") as f:
                f.write(body)
        os.makedirs(os.path.join(d, ".git"), exist_ok=True)
        with open(os.path.join(d, ".git", "config"), "w") as f:
            f.write("[core]")
        self.idp = FakeIdP()
        self.store = self.make_store()
        self.app = self.build()
        self.client = TestClient(self.app, base_url=URL, follow_redirects=False)

    def build(self, **kw):
        http = httpx.AsyncClient(transport=httpx.MockTransport(self.idp.handler))
        return create_app(settings(self.tmp.name, **kw), self.store, http)

    def tearDown(self):
        self.tmp.cleanup()

    # -- driving a sign-in
    def begin(self, provider, next_path="/"):
        r = self.client.get(f"/auth/start/{provider}", params={"next": next_path})
        self.assertEqual(r.status_code, 303)
        q = parse_qs(urlsplit(r.headers["location"]).query)
        return q["state"][0], q["nonce"][0], q

    def claims(self, provider, nonce, **kw):
        now = int(time.time())
        c = {"aud": AUD[provider], "iat": now, "exp": now + 600, "nonce": nonce, "sub": "sub-" + provider}
        if provider == "microsoft":
            c["acct"] = 0   # a member of the tenant; tests of guests set it
        c.update(kw)
        c.setdefault("iss", ISSUERS[provider](c))
        return {k: v for k, v in c.items() if v is not None}

    def finish(self, provider, state, token, user=None, client=None):
        client = client or self.client
        code = "code-" + str(len(self.idp.codes)) + str(time.time())
        self.idp.codes[code] = token
        if provider == "apple":
            data = {"code": code, "state": state}
            if user:
                data["user"] = user
            return client.post(f"/auth/callback/{provider}", data=data)
        return client.get(f"/auth/callback/{provider}", params={"code": code, "state": state})

    def sign_in(self, provider, next_path="/", user=None, **claims):
        state, nonce, _ = self.begin(provider, next_path)
        return self.finish(provider, state, self.idp.mint(self.claims(provider, nonce, **claims)), user)

    def me(self):
        return self.client.get("/auth/me").json()


class SignIn(Base):
    def test_invited_customer_with_google(self):
        self.add_person("anna@client.be")
        r = self.sign_in("google", "/compliance.html", email="Anna@client.be", email_verified=True)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], "/compliance.html")
        cookie = r.headers["set-cookie"]
        self.assertIn("__Host-sx_session=", cookie)
        for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"):
            self.assertIn(flag.lower(), cookie.lower())
        me = self.me()
        self.assertTrue(me["signed_in"])
        self.assertEqual(me["email"], "anna@client.be")
        self.assertFalse(me["is_staff"])
        self.assertEqual(self.client.get("/compliance.html").status_code, 200)

    def test_pkce_and_secret_sent_to_google(self):
        self.add_person("anna@client.be")
        state, nonce, q = self.begin("google")
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(q["redirect_uri"], [URL + "/auth/callback/google"])
        self.finish("google", state, self.idp.mint(self.claims("google", nonce, email="anna@client.be", email_verified=True)))
        _, form = self.idp.token_requests[-1]
        self.assertIn("code_verifier", form)
        self.assertEqual(form["client_secret"], ["g-secret"])

    def test_not_invited(self):
        r = self.sign_in("google", email="stranger@gmail.com", email_verified=True)
        self.assertEqual(r.status_code, 403)
        self.assertIn("stranger@gmail.com", r.text)
        self.assertFalse(self.me()["signed_in"])

    def test_unverified_google_email_does_not_link(self):
        self.add_person("anna@client.be")
        r = self.sign_in("google", email="anna@client.be", email_verified=False)
        self.assertEqual(r.status_code, 400)
        self.assertFalse(self.me()["signed_in"])

    def test_identity_survives_email_change(self):
        self.add_person("anna@client.be")
        self.sign_in("google", email="anna@client.be", email_verified=True)
        self.client.cookies.clear()
        r = self.sign_in("google", email="anna.new@gmail.com", email_verified=False)
        self.assertEqual(r.status_code, 303)
        self.assertEqual(self.me()["email"], "anna@client.be")

    def test_staff_from_sertius_tenant(self):
        r = self.sign_in("microsoft", "/staff/", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-000000000001",
                         email=None, preferred_username="jan@sertius.be", name="Jan Peeters")
        self.assertEqual(r.status_code, 303)
        me = self.me()
        self.assertTrue(me["is_staff"])
        self.assertEqual(me["role"], "sertius")
        self.assertIn("edit_content", me["permissions"])
        self.assertNotIn("manage_users", me["permissions"])
        self.assertEqual(me["first_name"], "Jan")
        r = self.client.get("/staff/")
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], "/staff/admin/")

    def test_guest_in_sertius_tenant_is_not_staff(self):
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-00000000000a",
                         email="contractor@gmail.com", acct=1)
        self.assertEqual(r.status_code, 400)
        self.assertIsNone(self.store.person_by_email("contractor@gmail.com"))
        self.client.cookies.clear()
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-00000000000b",
                         email="guest@client.be", idp="https://sts.windows.net/" + OTHER_TID + "/")
        self.assertEqual(r.status_code, 400)
        self.client.cookies.clear()
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-00000000000c",
                         email="noacct@sertius.be", acct=None)
        self.assertEqual(r.status_code, 400)   # without the acct claim nobody counts as a member

    def test_guest_cannot_use_sertius_role(self):
        self.add_person("jan@sertius.be", role="sertius")
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-00000000000d",
                         email="jan@sertius.be", acct=1, xms_edov=True)
        self.assertEqual(r.status_code, 400)
        self.assertFalse(self.me()["signed_in"])

    def test_invitation_links_only_one_account(self):
        self.add_person("alice@acme.be")
        self.assertEqual(self.sign_in("google", email="alice@acme.be", email_verified=True, sub="g-1").status_code, 303)
        self.client.cookies.clear()
        r = self.sign_in("google", email="alice@acme.be", email_verified=True, sub="g-2-old-account")
        self.assertEqual(r.status_code, 403)
        self.assertIn("already linked", r.text)
        self.client.cookies.clear()
        self.assertEqual(self.sign_in("google", email="alice@acme.be", email_verified=True, sub="g-1").status_code, 303)

    def test_staff_session_is_short(self):
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-000000000001", email="jan@sertius.be")
        self.assertIn("max-age=43200", r.headers["set-cookie"].lower())

    def test_customer_on_microsoft_needs_verified_domain(self):
        self.add_person("piet@client.be")
        r = self.sign_in("microsoft", tid=OTHER_TID, oid="bbbbbbbb-0000-0000-0000-000000000002", email="piet@client.be")
        self.assertEqual(r.status_code, 400)  # no xms_edov: the address may not be theirs
        self.client.cookies.clear()
        r = self.sign_in("microsoft", tid=OTHER_TID, oid="bbbbbbbb-0000-0000-0000-000000000002",
                         email="piet@client.be", xms_edov=True)
        self.assertEqual(r.status_code, 303)
        me = self.me()
        self.assertTrue(me["signed_in"])
        self.assertFalse(me["is_staff"])
        self.assertEqual(self.client.get("/staff/").status_code, 403)

    def test_other_tenant_with_sertius_address_is_not_staff(self):
        # someone sets up their own tenant and puts a sertius.be address on an account
        r = self.sign_in("microsoft", tid=OTHER_TID, oid="cccccccc-0000-0000-0000-000000000003",
                         email="boss@sertius.be", xms_edov=False)
        self.assertEqual(r.status_code, 400)
        self.assertIsNone(self.store.person_by_email("boss@sertius.be"))

    def test_sertius_role_through_google_is_refused(self):
        self.add_person("legal@sertius.be", role="admin")
        r = self.sign_in("google", email="legal@sertius.be", email_verified=True)
        self.assertEqual(r.status_code, 403)
        self.assertIn("Microsoft", r.text)
        self.assertFalse(self.me()["signed_in"])

    def test_superuser_bootstrap(self):
        self.app = self.build(superusers=("tim@sertius.be",))
        self.client = TestClient(self.app, base_url=URL, follow_redirects=False)
        self.sign_in("microsoft", tid=STAFF_TID, oid="eeeeeeee-0000-0000-0000-000000000005", email="Tim@sertius.be")
        me = self.me()
        self.assertEqual(me["role"], "superuser")
        self.assertIn("deploy", me["permissions"])

    def test_superuser_list_ignored_outside_tenant(self):
        self.app = self.build(superusers=("tim@client.be",))
        self.client = TestClient(self.app, base_url=URL, follow_redirects=False)
        self.add_person("tim@client.be")
        self.sign_in("google", email="tim@client.be", email_verified=True)
        self.assertEqual(self.me()["role"], "customer")

    def test_staff_tenant_but_customer_role_is_not_staff(self):
        self.add_person("trainee@sertius.be", role="customer")
        self.sign_in("microsoft", tid=STAFF_TID, oid="dddddddd-0000-0000-0000-000000000004", email="trainee@sertius.be")
        self.assertFalse(self.me()["is_staff"])

    def test_microsoft_key_issuer_must_match(self):
        self.idp.key_issuer = "https://login.microsoftonline.com/{tenantid}/v2.0"
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-000000000001", email="jan@sertius.be")
        self.assertEqual(r.status_code, 303)
        self.client.cookies.clear()
        self.idp.key_issuer = f"https://login.microsoftonline.com/{OTHER_TID}/v2.0"
        self.app = self.build()   # fresh key cache
        self.client = TestClient(self.app, base_url=URL, follow_redirects=False)
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-000000000001", email="jan@sertius.be")
        self.assertEqual(r.status_code, 400)

    def test_microsoft_issuer_must_match_tenant(self):
        r = self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-000000000001",
                         email="jan@sertius.be", iss=f"https://login.microsoftonline.com/{OTHER_TID}/v2.0")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(self.me()["signed_in"])

    def test_apple_form_post_with_name(self):
        self.add_person("marie@client.be")
        state, nonce, q = self.begin("apple")
        self.assertEqual(q["response_mode"], ["form_post"])
        self.assertNotIn("code_challenge", q)
        start_cookie = [h for h in self.client.cookies.jar if h.name == "__Host-sx_signin"]
        self.assertTrue(start_cookie)
        tok = self.idp.mint(self.claims("apple", nonce, email="marie@client.be", email_verified="true"))
        r = self.finish("apple", state, tok, user=json.dumps({"name": {"firstName": "Marie", "lastName": "Dubois"}}))
        self.assertEqual(r.status_code, 303)
        me = self.me()
        self.assertEqual((me["first_name"], me["last_name"]), ("Marie", "Dubois"))
        _, form = self.idp.token_requests[-1]
        secret = form["client_secret"][0]
        h = jwt.get_unverified_header(secret)
        self.assertEqual((h["alg"], h["kid"]), ("ES256", "KEY1234567"))
        c = jwt.decode(secret, options={"verify_signature": False}, audience="https://appleid.apple.com")
        self.assertEqual((c["iss"], c["sub"]), ("TEAM123456", "com.sertius.web"))

    def test_apple_start_cookie_is_cross_site(self):
        r = self.client.get("/auth/start/apple")
        self.assertIn("samesite=none", r.headers["set-cookie"].lower())
        r = self.client.get("/auth/start/google")
        self.assertIn("samesite=lax", r.headers["set-cookie"].lower())

    def test_apple_private_relay_not_invited(self):
        self.add_person("marie@client.be")
        r = self.sign_in("apple", email="x7k2@privaterelay.appleid.com", email_verified="true", is_private_email="true")
        self.assertEqual(r.status_code, 403)


class TokenChecks(Base):
    def setUp(self):
        super().setUp()
        self.add_person("anna@client.be")

    def attempt(self, mutate=None, key=None, kid=None, alg="RS256", **claims):
        state, nonce, _ = self.begin("google")
        c = self.claims("google", nonce, email="anna@client.be", email_verified=True, **claims)
        if mutate:
            mutate(c)
        return self.finish("google", state, self.idp.mint(c, key=key, kid=kid, alg=alg))

    def refused(self, r):
        self.assertEqual(r.status_code, 400, r.text[:200])
        self.assertFalse(self.me()["signed_in"])

    def test_good_token_passes(self):
        self.assertEqual(self.attempt().status_code, 303)

    def test_wrong_nonce(self):
        self.refused(self.attempt(mutate=lambda c: c.update(nonce="something-else")))

    def test_missing_nonce(self):
        self.refused(self.attempt(mutate=lambda c: c.pop("nonce")))

    def test_wrong_audience(self):
        self.refused(self.attempt(aud="someone-elses-app"))

    def test_wrong_issuer(self):
        self.refused(self.attempt(iss="https://evil.example"))

    def test_expired(self):
        self.refused(self.attempt(exp=int(time.time()) - 3600, iat=int(time.time()) - 7200))

    def test_foreign_key(self):
        other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.refused(self.attempt(key=other))

    def test_unknown_kid(self):
        self.refused(self.attempt(kid="nope"))

    def test_hs256_with_public_key_refused(self):
        self.refused(self.attempt(key="g-secret-padded-to-32-bytes-long!!", alg="HS256"))

    def test_state_mismatch(self):
        state, nonce, _ = self.begin("google")
        tok = self.idp.mint(self.claims("google", nonce, email="anna@client.be", email_verified=True))
        self.refused(self.finish("google", "forged-state", tok))

    def test_no_start_cookie(self):
        state, nonce, _ = self.begin("google")
        tok = self.idp.mint(self.claims("google", nonce, email="anna@client.be", email_verified=True))
        self.client.cookies.clear()
        self.refused(self.finish("google", state, tok))

    def test_start_cookie_for_other_provider(self):
        state, nonce, _ = self.begin("microsoft")
        tok = self.idp.mint(self.claims("google", nonce, email="anna@client.be", email_verified=True))
        self.refused(self.finish("google", state, tok))

    def test_tampered_start_cookie(self):
        self.begin("google")
        value = self.client.cookies.get("__Host-sx_signin")
        body, mac = value.split(".")
        data = json.loads(__import__("base64").urlsafe_b64decode(body))
        data["next"] = "https://evil.example"
        forged = __import__("base64").urlsafe_b64encode(json.dumps(data).encode()).decode() + "." + mac
        self.client.cookies.clear()
        self.client.cookies.set("__Host-sx_signin", forged, domain="testserver.local", path="/")
        state = data["s"]
        tok = self.idp.mint(self.claims("google", data["n"], email="anna@client.be", email_verified=True))
        self.refused(self.finish("google", state, tok))

    def test_provider_error(self):
        self.begin("google")
        r = self.client.get("/auth/callback/google", params={"error": "access_denied", "state": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("cancelled", r.text.lower())

    def test_provider_down(self):
        state, nonce, _ = self.begin("google")
        self.idp.down = True
        r = self.finish("google", state, "x")
        self.assertEqual(r.status_code, 400)

    def test_code_used_twice(self):
        state, nonce, _ = self.begin("google")
        self.idp.codes["once"] = self.idp.mint(self.claims("google", nonce, email="anna@client.be", email_verified=True))
        r1 = self.client.get("/auth/callback/google", params={"code": "once", "state": state})
        self.assertEqual(r1.status_code, 303)
        r2 = self.client.get("/auth/callback/google", params={"code": "once", "state": state})
        self.assertEqual(r2.status_code, 400)  # the start cookie is gone after the first use

    def test_get_callback_refused_for_apple_and_post_for_google(self):
        self.assertEqual(self.client.get("/auth/callback/apple", params={"code": "c", "state": "s"}).status_code, 405)
        self.assertEqual(self.client.post("/auth/callback/google", data={"code": "c", "state": "s"}).status_code, 405)


class Sessions(Base):
    def signed_in_customer(self):
        p = self.add_person("anna@client.be")
        self.sign_in("google", email="anna@client.be", email_verified=True)
        return p

    def test_logout_needs_same_origin(self):
        self.signed_in_customer()
        r = self.client.post("/auth/logout", headers={"origin": "https://evil.example"})
        self.assertEqual(r.status_code, 403)
        self.assertTrue(self.me()["signed_in"])
        r = self.client.post("/auth/logout", headers={"origin": URL})
        self.assertEqual(r.status_code, 303)
        self.assertFalse(self.me()["signed_in"])

    def test_logout_ends_session_on_server(self):
        self.signed_in_customer()
        token = self.client.cookies.get("__Host-sx_session")
        other = TestClient(self.app, base_url=URL, follow_redirects=False)
        other.cookies.set("__Host-sx_session", token, domain="testserver.local", path="/")
        self.assertTrue(other.get("/auth/me").json()["signed_in"])  # the copied cookie works ...
        self.client.post("/auth/logout", headers={"origin": URL})
        self.assertFalse(other.get("/auth/me").json()["signed_in"])  # ... until the session is ended

    def test_revoked_person_loses_session(self):
        p = self.signed_in_customer()
        self.revoke(p["id"])
        self.assertFalse(self.me()["signed_in"])
        self.client.cookies.clear()
        r = self.sign_in("google", email="anna@client.be", email_verified=True)
        self.assertEqual(r.status_code, 403)

    def revoke(self, pid):
        self.store.people[pid]["sign_in_revoked_at"] = datetime.now(timezone.utc)

    def test_session_rotates_on_new_sign_in(self):
        self.signed_in_customer()
        first = self.client.cookies.get("__Host-sx_session")
        self.sign_in("google", email="anna@client.be", email_verified=True)
        second = self.client.cookies.get("__Host-sx_session")
        self.assertNotEqual(first, second)
        other = TestClient(self.app, base_url=URL, follow_redirects=False)
        other.cookies.set("__Host-sx_session", first, domain="testserver.local", path="/")
        self.assertFalse(other.get("/auth/me").json()["signed_in"])

    def test_garbage_cookie(self):
        self.client.cookies.set("__Host-sx_session", "x" * 50, domain="testserver.local", path="/")
        self.assertFalse(self.me()["signed_in"])

    def test_staff_post_needs_same_origin(self):
        self.sign_in("microsoft", tid=STAFF_TID, oid="aaaaaaaa-0000-0000-0000-000000000001", email="jan@sertius.be")
        from server.auth import require_staff
        from starlette.routing import Route
        from starlette.responses import PlainTextResponse

        async def act(request):
            await require_staff(request)
            return PlainTextResponse("done")
        self.app.router.routes.insert(0, Route("/staff/act", act, methods=["POST"]))
        self.assertEqual(self.client.post("/staff/act", headers={"origin": "https://evil.example"}).status_code, 403)
        self.assertEqual(self.client.post("/staff/act").status_code, 403)  # no Origin, no Referer
        self.assertEqual(self.client.post("/staff/act", headers={"origin": URL}).text, "done")


class Site(Base):
    def test_private_site_redirects_html_and_refuses_data(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers["location"], "/auth/login?next=/")
        self.assertEqual(self.client.get("/compliance.html").headers["location"], "/auth/login?next=/compliance.html")
        self.assertEqual(self.client.get("/data/status.json").status_code, 401)

    def test_only_site_files_are_served(self):
        self.add_person("anna@client.be")
        self.sign_in("google", email="anna@client.be", email_verified=True)
        self.assertEqual(self.client.get("/").text, "<h1>digest</h1>")
        self.assertEqual(self.client.get("/data/status.json").status_code, 200)
        self.assertEqual(self.client.get("/flags/eu.svg").status_code, 200)
        for bad in ("/CLAUDE.md", "/.git/config", "/data/../CLAUDE.md", "/data/%2e%2e/CLAUDE.md",
                    "/server/config.py", "/data/missing.json", "/data/.hidden", "/data//status.json", "/data/%5c..%5cCLAUDE.md"):
            self.assertEqual(self.client.get(bad).status_code, 404, bad)

    def test_public_site_option(self):
        self.client = TestClient(self.build(site_public=True), base_url=URL, follow_redirects=False)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/staff/").status_code, 401)

    def test_unauthenticated_staff_page_redirects_browsers(self):
        r = self.client.get("/staff/", headers={"accept": "text/html"})
        self.assertEqual(r.status_code, 303)
        self.assertTrue(r.headers["location"].startswith("/auth/login?next=/staff/"))

    def test_security_headers(self):
        r = self.client.get("/auth/login")
        for h in ("strict-transport-security", "x-content-type-options", "x-frame-options", "content-security-policy"):
            self.assertIn(h, r.headers)
        self.assertEqual(r.headers["cache-control"], "no-store")

    def test_login_page_languages_and_buttons(self):
        for lang, word in (("en", "Continue with Google"), ("nl", "Doorgaan met Google"), ("fr", "Continuer avec Google")):
            r = self.client.get("/auth/login", params={"lang": lang})
            self.assertIn(word, r.text)
            self.assertIn(f'lang="{lang}"', r.text)
        r = self.client.get("/auth/login", headers={"accept-language": "fr-BE,fr;q=0.9"})
        self.assertIn("Se connecter", r.text)

    def test_only_configured_providers_shown(self):
        self.client = TestClient(self.build(apple_client_id="", google_client_id=""), base_url=URL, follow_redirects=False)
        r = self.client.get("/auth/login")
        self.assertIn("Microsoft", r.text)
        self.assertNotIn("/auth/start/google", r.text)
        self.assertEqual(self.client.get("/auth/start/google").status_code, 404)

    def test_next_cannot_leave_the_site(self):
        from server.auth import Auth
        for bad in ("https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)",
                    "/auth/logout", "\n/x", ""):
            self.assertEqual(Auth.safe_next(bad), "/", bad)
        self.assertEqual(Auth.safe_next("/compliance.html?x=1#y"), "/compliance.html?x=1#y")

    def test_body_limit(self):
        r = self.client.post("/auth/callback/apple", content=b"x" * (300 * 1024),
                             headers={"content-type": "application/x-www-form-urlencoded"})
        self.assertEqual(r.status_code, 413)

    def test_login_page_escapes(self):
        r = self.client.get("/auth/login", params={"next": '/"><script>alert(1)</script>'})
        self.assertNotIn("<script>alert", r.text)


class Roles(unittest.TestCase):
    def p(self, role, staff=True, **kw):
        d = {"id": 1, "role": role, "staff_session": staff, "organisation_id": None, "site_id": None,
             "personalised": False, "legal_reviewer": False}
        d.update(kw)
        return d

    def test_matrix(self):
        from server.roles import permissions
        expect = {
            "superuser": {"read_general", "read_all_customers", "edit_content", "manage_customers", "manage_users",
                          "manage_admins", "deploy", "read_spending", "read_operations", "view_release"},
            "admin": {"read_general", "read_all_customers", "edit_content", "manage_customers", "manage_users",
                      "read_spending", "read_operations", "view_release"},
            "sertius": {"read_general", "read_all_customers", "edit_content", "view_release"},
            "customer": {"read_general"},
            "site": {"read_general"},
        }
        for role, perms in expect.items():
            self.assertEqual(permissions(self.p(role)), perms, role)

    def test_sertius_roles_need_sertius_sign_in(self):
        from server.roles import permissions
        self.assertEqual(permissions(self.p("superuser", staff=False)), set())

    def test_personalisation_only_when_organisation_has_it(self):
        from server.roles import can
        self.assertFalse(can(self.p("customer", organisation_id=5, personalised=False), "read_personalisation"))
        self.assertTrue(can(self.p("customer", organisation_id=5, personalised=True), "read_personalisation"))
        self.assertTrue(can(self.p("site", organisation_id=5, site_id=9, personalised=True), "read_personalisation"))
        self.assertFalse(can(self.p("customer", personalised=True), "read_personalisation"))

    def test_scope(self):
        from server.roles import can_see_organisation, can_see_site
        cust = self.p("customer", organisation_id=5)
        site = self.p("site", organisation_id=5, site_id=9)
        self.assertTrue(can_see_organisation(cust, 5))
        self.assertFalse(can_see_organisation(cust, 6))
        self.assertFalse(can_see_organisation(site, 5))
        self.assertTrue(can_see_site(cust, 10, 5))
        self.assertFalse(can_see_site(cust, 11, 6))
        self.assertTrue(can_see_site(site, 9, 5))
        self.assertFalse(can_see_site(site, 10, 5))
        self.assertTrue(can_see_site(self.p("sertius"), 11, 6))

    def test_who_may_assign_and_manage(self):
        from server.roles import can_assign, can_manage_person
        su, ad, se = self.p("superuser", id=1), self.p("admin", id=2), self.p("sertius", id=3)
        self.assertTrue(can_assign(su, "admin"))
        self.assertFalse(can_assign(ad, "admin"))
        self.assertFalse(can_assign(ad, "superuser"))
        self.assertTrue(can_assign(ad, "sertius"))
        self.assertTrue(can_assign(ad, "site"))
        self.assertFalse(can_assign(se, "customer"))
        self.assertFalse(can_manage_person(ad, {"id": 9, "role": "admin"}))
        self.assertTrue(can_manage_person(ad, {"id": 9, "role": "customer"}))
        self.assertFalse(can_manage_person(ad, {"id": 2, "role": "admin"}))
        self.assertTrue(can_manage_person(su, {"id": 9, "role": "admin"}))


class Settings_(unittest.TestCase):
    def test_refusals(self):
        ok = dict(env="production", public_url=URL, secret=b"s" * 40, database_url="postgresql://x")
        Settings(**ok).check()
        for bad in (dict(secret=b"short"), dict(public_url="http://example.be"), dict(env="prod"),
                    dict(dev_login=True), dict(database_url=""), dict(env="staging", site_public=True),
                    dict(microsoft_client_id="a", microsoft_client_secret="b")):
            with self.assertRaises(SystemExit, msg=str(bad)):
                Settings(**{**ok, **bad}).check()
        with self.assertRaises(SystemExit):
            Settings(env="development", public_url="http://example.be", secret=b"s" * 40, dev_login=True).check()
        with self.assertRaises(SystemExit):
            Settings(env="", public_url="http://localhost:8000", secret=b"s" * 40).check()
        Settings(env="development", public_url="http://localhost:8000", secret=b"s" * 40, dev_login=True).check()


class DevLogin(unittest.TestCase):
    def test_dev_login_local_only(self):
        with tempfile.TemporaryDirectory() as d:
            s = Settings(env="development", public_url="http://localhost:8000", secret=b"s" * 40, dev_login=True, site_dir=d)
            app = create_app(s, MemoryStore())
            remote = TestClient(app, base_url="http://localhost:8000", client=("203.0.113.5", 5000))
            self.assertEqual(remote.post("/auth/dev", data={"email": "x@y.be", "role": "superuser"},
                                         headers={"origin": "http://localhost:8000"}).status_code, 404)
            c = TestClient(app, base_url="http://localhost:8000", follow_redirects=False, client=("127.0.0.1", 5000))
            self.assertIn("Development sign-in", c.get("/auth/login").text)
            r = c.post("/auth/dev", data={"email": "dev@sertius.be", "role": "admin", "next": "/staff/"},
                       headers={"origin": "http://localhost:8000"})
            self.assertEqual(r.status_code, 303)
            me = c.get("/auth/me").json()
            self.assertTrue(me["is_staff"])
            self.assertEqual(me["role"], "admin")
            s2 = Settings(env="development", public_url="http://localhost:8000", secret=b"s" * 40, site_dir=d)
            c2 = TestClient(create_app(s2, MemoryStore()), base_url="http://localhost:8000")
            self.assertEqual(c2.get("/auth/dev").status_code, 404)


# ---------------------------------------------------------------- the same tests against PostgreSQL
PG = os.environ.get("SX_TEST_DATABASE_URL")


class PgMixin:
    created = []

    @classmethod
    def setUpClass(cls):
        import psycopg
        with psycopg.connect(PG, autocommit=True) as con:
            con.execute(open(os.path.join(os.path.dirname(__file__), "..", "db", "schema.sql")).read())

    def make_store(self):
        from server.store import PgStore
        self.pg_store = PgStore(PG)
        return self.pg_store

    def add_person(self, email, role="customer"):
        p = self.store.create_person(email, "", "", role)
        self.store._run("update person set role = %s where id = %s", (role, p["id"]))
        return self.store.person_by_email(email)

    def revoke(self, pid):
        self.store._run("update person set sign_in_revoked_at = now() where id = %s", (pid,))

    def tearDown(self):
        self.store._run("delete from login_event where email like '%%@client.be' or email like '%%@sertius.be' "
                        "or email like '%%@gmail.com' or email like '%%appleid.com'")
        self.store._run("delete from person where email like '%%@client.be' or email like '%%@sertius.be'")
        self.store.pool.close()
        super().tearDown()


if PG:
    class PgSignIn(PgMixin, SignIn):
        pass

    class PgTokenChecks(PgMixin, TokenChecks):
        pass

    class PgSessions(PgMixin, Sessions):
        pass

    class PgSite(PgMixin, Site):
        pass


if __name__ == "__main__":
    unittest.main()
