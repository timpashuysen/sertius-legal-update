"""Settings, all from the environment. Staging and production differ only here.

Nothing secret is ever in the repository. See server/README.md for every variable.
"""
import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


def _flag(name, default=False):
    v = os.environ.get(name)
    if v is None or v == "":
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    env: str = "development"                 # development | staging | production
    public_url: str = "http://localhost:8000"
    secret: bytes = b""                       # HMAC key for the short-lived sign-in cookie
    database_url: str = ""
    site_dir: str = "."
    site_public: bool = False                 # may the digest be read without signing in? never in staging
    session_hours: int = 168                  # a customer session lasts a week
    staff_session_hours: int = 12             # a staff session lasts a working day
    staff_tenant_id: str = ""                 # Sertius' Microsoft tenant id: staff sign in from there
    staff_group_id: str = ""                  # optional: only members of this Entra group count as employees
    microsoft_tenant: str = "common"          # common: work, school and personal accounts
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""
    apple_client_id: str = ""                 # the Services ID
    apple_team_id: str = ""
    apple_key_id: str = ""
    apple_private_key: str = ""               # contents of the .p8 file
    dev_login: bool = False                   # fake sign-in for local work; refused outside development
    trust_proxy: bool = False                 # take the client address from X-Forwarded-For
    superusers: tuple = ()                    # e-mail addresses made superuser at their Sertius sign-in

    @property
    def secure(self):
        return urlsplit(self.public_url).scheme == "https"

    @property
    def origin(self):
        u = urlsplit(self.public_url)
        return f"{u.scheme}://{u.netloc}"

    def providers(self):
        out = []
        if self.microsoft_client_id and self.microsoft_client_secret:
            out.append("microsoft")
        if self.google_client_id and self.google_client_secret:
            out.append("google")
        if self.apple_client_id and self.apple_team_id and self.apple_key_id and self.apple_private_key:
            out.append("apple")
        return out

    def check(self):
        """Refuse to start with settings that would be unsafe."""
        problems = []
        if self.env not in ("development", "staging", "production"):
            problems.append("SX_ENV must be development, staging or production")
        if len(self.secret) < 32:
            problems.append("SX_SECRET must be at least 32 characters")
        if self.env != "development":
            if not self.secure:
                problems.append("SX_PUBLIC_URL must be https outside development")
            if self.dev_login:
                problems.append("SX_DEV_LOGIN is only allowed in development")
            if not self.database_url:
                problems.append("DATABASE_URL is required outside development")
        if self.env == "staging" and self.site_public:
            problems.append("staging is never public: unset SX_SITE_PUBLIC")
        if self.dev_login and urlsplit(self.public_url).hostname not in ("localhost", "127.0.0.1"):
            problems.append("SX_DEV_LOGIN only works on localhost")
        if "microsoft" in self.providers() and not self.staff_tenant_id and self.env != "development":
            problems.append("SX_STAFF_TENANT_ID is required when Microsoft sign-in is on")
        if problems:
            raise SystemExit("Settings refused:\n- " + "\n- ".join(problems))
        return self

    @classmethod
    def from_env(cls):
        e = os.environ.get
        return cls(
            env=e("SX_ENV", "development"),
            public_url=e("SX_PUBLIC_URL", "http://localhost:8000").rstrip("/"),
            secret=(e("SX_SECRET") or "").encode(),
            database_url=e("DATABASE_URL", ""),
            site_dir=e("SX_SITE_DIR", os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            site_public=_flag("SX_SITE_PUBLIC"),
            session_hours=int(e("SX_SESSION_HOURS", "168")),
            staff_session_hours=int(e("SX_STAFF_SESSION_HOURS", "12")),
            staff_tenant_id=(e("SX_STAFF_TENANT_ID") or "").lower(),
            staff_group_id=(e("SX_STAFF_GROUP_ID") or "").lower(),
            microsoft_tenant=e("SX_MICROSOFT_TENANT", "common"),
            microsoft_client_id=e("SX_MICROSOFT_CLIENT_ID", ""),
            microsoft_client_secret=e("SX_MICROSOFT_CLIENT_SECRET", ""),
            google_client_id=e("SX_GOOGLE_CLIENT_ID", ""),
            google_client_secret=e("SX_GOOGLE_CLIENT_SECRET", ""),
            apple_client_id=e("SX_APPLE_CLIENT_ID", ""),
            apple_team_id=e("SX_APPLE_TEAM_ID", ""),
            apple_key_id=e("SX_APPLE_KEY_ID", ""),
            apple_private_key=(e("SX_APPLE_PRIVATE_KEY") or "").replace("\\n", "\n"),
            dev_login=_flag("SX_DEV_LOGIN"),
            trust_proxy=_flag("SX_TRUST_PROXY"),
            superusers=tuple(a.strip().lower() for a in (e("SX_SUPERUSERS") or "").split(",") if a.strip()),
        )
