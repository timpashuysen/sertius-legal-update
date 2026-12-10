"""Sign-in providers: Microsoft, Google and Apple, through OpenID Connect (authorization code flow).

Each provider: build the address to send the browser to, exchange the returned code for tokens,
check the ID token (signature from the provider's published keys, issuer, audience, expiry, nonce),
and turn its claims into an Identity.

Who a person is: the provider plus the provider's stable id for them, never their e-mail address.
Microsoft's stable id is tenant id + object id, as Microsoft prescribes for multi-tenant apps; the
e-mail address in a Microsoft token is not guaranteed to be verified, so it may only be used to link
a first sign-in to an invited person when the token says the e-mail domain is verified (xms_edov).
"""
import base64
import hashlib
import json
import re
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
import jwt

GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
CONSUMER_TENANT = "9188040d-6c67-4c5b-b112-36a304b66dad"   # personal Microsoft accounts


class SignInError(Exception):
    """A sign-in that must be refused. `code` picks the message shown to the person."""

    def __init__(self, code, detail=""):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass
class Identity:
    provider: str
    subject: str                 # stable id at the provider; for Microsoft "tid:oid"
    email: str = ""
    email_verified: bool = False  # safe to use for linking to an invited person
    first_name: str = ""
    last_name: str = ""
    tenant_id: str = ""          # Microsoft only
    staff_tenant: bool = False   # signed in from Sertius' own Microsoft tenant


def pkce_pair():
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def _true(v):
    return v is True or v == 1 or (isinstance(v, str) and v.lower() == "true")


class Keys:
    """The provider's published signing keys, cached; fetched again when an unknown key id appears."""

    def __init__(self, url):
        self.url = url
        self.keys = {}
        self.fetched = 0.0

    async def get(self, kid, http):
        if kid not in self.keys or time.time() - self.fetched > 86400:
            if time.time() - self.fetched > 60 or not self.keys:
                r = await http.get(self.url, timeout=10)
                r.raise_for_status()
                found = {}
                for k in r.json().get("keys", []):
                    if k.get("kid") and k.get("kty") == "RSA" and k.get("use", "sig") == "sig":
                        key = jwt.PyJWK(k, algorithm="RS256")
                        key.issuer = k.get("issuer")          # Microsoft: the issuer this key may sign for
                        found[k["kid"]] = key
                self.keys, self.fetched = found, time.time()
        if kid not in self.keys:
            raise SignInError("token", "unknown signing key")
        return self.keys[kid]


class Provider:
    name = ""
    authorize_url = ""
    token_url = ""
    jwks_url = ""
    scope = "openid email profile"
    pkce = True
    form_post = False

    def __init__(self, settings):
        self.s = settings
        self.keys = Keys(self.jwks_url)

    # -- configuration per provider
    @property
    def client_id(self):
        raise NotImplementedError

    def client_secret(self):
        raise NotImplementedError

    def check_issuer(self, claims, key=None):
        raise NotImplementedError

    def identity(self, claims, user_form=None):
        raise NotImplementedError

    def extra_params(self):
        return {}

    # -- the flow
    def redirect_uri(self):
        return f"{self.s.public_url}/auth/callback/{self.name}"

    def authorize(self, state, nonce, challenge):
        p = {
            "client_id": self.client_id,
            "response_type": "code",
            "redirect_uri": self.redirect_uri(),
            "scope": self.scope,
            "state": state,
            "nonce": nonce,
        }
        if self.pkce:
            p.update(code_challenge=challenge, code_challenge_method="S256")
        if self.form_post:
            p["response_mode"] = "form_post"
        p.update(self.extra_params())
        return self.authorize_url + "?" + urlencode(p)

    async def exchange(self, code, verifier, http):
        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri(),
            "client_id": self.client_id,
            "client_secret": self.client_secret(),
        }
        if self.pkce:
            data["code_verifier"] = verifier
        r = await http.post(self.token_url, data=data, headers={"Accept": "application/json"}, timeout=15)
        if r.status_code != 200:
            raise SignInError("provider", f"token endpoint answered {r.status_code}")
        tok = r.json()
        if not tok.get("id_token"):
            raise SignInError("provider", "no id_token in the answer")
        return tok

    async def verify(self, id_token, nonce, http):
        try:
            header = jwt.get_unverified_header(id_token)
        except jwt.PyJWTError as e:
            raise SignInError("token", f"unreadable: {e}")
        if header.get("alg") != "RS256":
            raise SignInError("token", f"algorithm {header.get('alg')!r} not accepted")
        key = await self.keys.get(header.get("kid"), http)
        try:
            claims = jwt.decode(
                id_token, key.key, algorithms=["RS256"], audience=self.client_id, leeway=60,
                options={"require": ["exp", "iat", "iss", "aud", "sub"], "verify_iss": False},
            )
        except jwt.PyJWTError as e:
            raise SignInError("token", str(e))
        self.check_issuer(claims, key)
        got = claims.get("nonce")
        if not isinstance(got, str) or not secrets.compare_digest(got, nonce):
            raise SignInError("token", "nonce does not match")
        return claims

    async def sign_in(self, code, verifier, nonce, http, user_form=None):
        tok = await self.exchange(code, verifier, http)
        claims = await self.verify(tok["id_token"], nonce, http)
        return self.identity(claims, user_form)


class Microsoft(Provider):
    name = "microsoft"

    def __init__(self, settings):
        t = settings.microsoft_tenant or "common"
        self.authorize_url = f"https://login.microsoftonline.com/{t}/oauth2/v2.0/authorize"
        self.token_url = f"https://login.microsoftonline.com/{t}/oauth2/v2.0/token"
        self.jwks_url = f"https://login.microsoftonline.com/{t}/discovery/v2.0/keys"
        super().__init__(settings)

    @property
    def client_id(self):
        return self.s.microsoft_client_id

    def client_secret(self):
        return self.s.microsoft_client_secret

    def extra_params(self):
        return {"prompt": "select_account"}

    def check_issuer(self, claims, key=None):
        tid = str(claims.get("tid", "")).lower()
        if not GUID.match(tid):
            raise SignInError("token", "no tenant id")
        if claims.get("iss") != f"https://login.microsoftonline.com/{tid}/v2.0":
            raise SignInError("token", "issuer does not match the tenant")
        key_issuer = getattr(key, "issuer", None)
        if key_issuer and key_issuer.replace("{tenantid}", tid) != claims["iss"]:
            raise SignInError("token", "key not valid for this issuer")
        fixed = (self.s.microsoft_tenant or "common").lower()
        if fixed not in ("common", "organizations", "consumers") and tid != fixed:
            raise SignInError("token", "tenant not allowed")

    def identity(self, claims, user_form=None):
        tid = claims["tid"].lower()
        oid = str(claims.get("oid", "")).lower()
        if not GUID.match(oid):
            raise SignInError("token", "no object id")
        email = (claims.get("email") or "").strip()
        # Members of Sertius' tenant only: a guest (acct 1, or a token whose idp is another issuer) signs in
        # through Sertius' tenant too, with Sertius' tid. acct is an optional claim of our app registration.
        member = str(claims.get("acct", "")) == "0" and claims.get("idp", claims["iss"]) == claims["iss"]
        staff = bool(self.s.staff_tenant_id) and tid == self.s.staff_tenant_id and member
        if not email and staff:
            email = (claims.get("preferred_username") or "").strip()
        first, last = claims.get("given_name") or "", claims.get("family_name") or ""
        if not (first or last) and claims.get("name"):
            first, _, last = claims["name"].partition(" ")
        return Identity(
            provider=self.name, subject=f"{tid}:{oid}", email=email,
            # inside Sertius' own tenant the addresses are Sertius' to give out
            email_verified=bool(email) and (staff or (_true(claims.get("xms_edov")) and member)),
            first_name=first, last_name=last, tenant_id=tid, staff_tenant=staff,
        )


class Google(Provider):
    name = "google"
    authorize_url = "https://accounts.google.com/o/oauth2/v2/auth"
    token_url = "https://oauth2.googleapis.com/token"
    jwks_url = "https://www.googleapis.com/oauth2/v3/certs"

    @property
    def client_id(self):
        return self.s.google_client_id

    def client_secret(self):
        return self.s.google_client_secret

    def extra_params(self):
        return {"prompt": "select_account"}

    def check_issuer(self, claims, key=None):
        if claims.get("iss") not in ("https://accounts.google.com", "accounts.google.com"):
            raise SignInError("token", "issuer is not Google")

    def identity(self, claims, user_form=None):
        email = (claims.get("email") or "").strip()
        return Identity(
            provider=self.name, subject=str(claims["sub"]), email=email,
            email_verified=bool(email) and _true(claims.get("email_verified")),
            first_name=claims.get("given_name") or "", last_name=claims.get("family_name") or "",
        )


class Apple(Provider):
    """Sign in with Apple. Apple posts the answer back (form_post) when name and e-mail are asked,
    signs the client secret per request with the team's key, and sends the name only once."""
    name = "apple"
    authorize_url = "https://appleid.apple.com/auth/authorize"
    token_url = "https://appleid.apple.com/auth/token"
    jwks_url = "https://appleid.apple.com/auth/keys"
    scope = "name email"
    pkce = False          # Apple does not document PKCE for web sign-in; the client secret and nonce protect the code
    form_post = True

    @property
    def client_id(self):
        return self.s.apple_client_id

    def client_secret(self):
        now = int(time.time())
        return jwt.encode(
            {"iss": self.s.apple_team_id, "iat": now, "exp": now + 300,
             "aud": "https://appleid.apple.com", "sub": self.s.apple_client_id},
            self.s.apple_private_key, algorithm="ES256", headers={"kid": self.s.apple_key_id},
        )

    def check_issuer(self, claims, key=None):
        if claims.get("iss") != "https://appleid.apple.com":
            raise SignInError("token", "issuer is not Apple")

    def identity(self, claims, user_form=None):
        email = (claims.get("email") or "").strip()
        first = last = ""
        if user_form:
            try:
                n = json.loads(user_form).get("name") or {}
                first, last = str(n.get("firstName") or "")[:100], str(n.get("lastName") or "")[:100]
            except (ValueError, AttributeError):
                pass
        return Identity(
            provider=self.name, subject=str(claims["sub"]), email=email,
            email_verified=bool(email) and _true(claims.get("email_verified")),
            first_name=first, last_name=last,
        )


def build(settings):
    classes = {"microsoft": Microsoft, "google": Google, "apple": Apple}
    return {n: classes[n](settings) for n in settings.providers()}
