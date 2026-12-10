# Web server: sign-in, roles, management

The production and staging web server. It signs people in with Microsoft, Google or Apple, decides what each may do, serves the built site, and offers user and customer management. It runs anywhere a container runs; nothing in it depends on a particular host.

```
pip install -r server/requirements.txt
SX_ENV=development SX_SECRET=$(python -c "import secrets;print(secrets.token_urlsafe(48))") SX_DEV_LOGIN=1 \
  uvicorn server.app:app --reload          # http://localhost:8000, "Development sign-in" picks any role
python -m unittest server.test_server      # offline, against fake Microsoft, Google and Apple
SX_TEST_DATABASE_URL=postgresql://... python -m unittest server.test_server server.test_admin
docker build -f server/Dockerfile -t sertius-web .
```

Without `DATABASE_URL` the server keeps people and sessions in memory (development only; the management API needs PostgreSQL). With it, `db/schema.sql` must have been run on that database.

## Files

| File | What |
|---|---|
| `app.py` | The app: routes, security headers, the site files (only `index.html`, `compliance.html`, `data/`, `flags/`) |
| `auth.py` | Sign-in routes under `/auth`, sessions, `require_person`, `require_staff`, `require_permission` |
| `providers.py` | Microsoft, Google, Apple: OpenID Connect code flow, ID token checks |
| `roles.py` | The five roles and what each may do. The one place where rights are decided |
| `admin.py` | `/staff/api/...` people, organisations, sites, change log; `/api/me/profile` |
| `privacy.py` | Export and erasure of a person's data, daily retention clean-up, the two-superuser check |
| `emergency.py` | Command line for the host when nobody can manage the platform. Steps in `EMERGENCY.md` |
| `store.py` | People, identities, sessions, sign-in log in PostgreSQL (or memory for tests) |
| `texts.py` | Sign-in page texts in English, Dutch and French |
| `config.py` | Every setting, from the environment; refuses unsafe combinations at start |
| `spending.py`, `billing.py`, `billing.json` | `/staff/spending/`: what each platform costs, per month and this month so far. See `ops/SPENDING.md` |

## Who signs in how

| Who | How | Becomes |
|---|---|---|
| Sertius employee | Microsoft, as a member of Sertius' tenant (guests in that tenant do not count) | Added as `sertius` at first sign-in. Admin and superuser are given in the platform, not by Sertius' directory |
| Customer or site user | Microsoft, Google or Apple | Only if an admin added their e-mail address first. The first sign-in links that one account; after that it is recognised by the provider's own id, and the address alone links no other account |

A person with a Sertius role who signs in any other way is refused. Removing someone from Sertius' tenant ends their Sertius access at the next sign-in; withdrawing access in the platform ends it at once (open sessions included).

## Roles

| Role | May |
|---|---|
| superuser | everything below, plus deploy (promote a release) and manage admins and superusers |
| admin | manage users and customers (organisations, sites, the personalised switch); see what the platforms cost (`/staff/spending/`, ops/SPENDING.md); everything below |
| sertius | read everything, edit customer content (descriptions, profiles, topics, levels) |
| customer | general read; the organisation's personalisation and every site of it, if the organisation is personalised |
| site | general read; that one site's personalisation, if the organisation is personalised |

`person.legal_reviewer` adds the right to approve entries and editions, for Sertius roles. Rights are checked in code with `await require_permission(request, "<permission>")`; the list is in `roles.py`. Every change through the management API goes to `admin_event`, every sign-in attempt to `login_event`.

## Personal data and continuity

- **Records**: every sign-in attempt and sign-out (`login_event`), every management change, data export and erasure (`admin_event`).
- **Retention**: sign-in records 12 months, ended sessions and emergency links 90 days, removed daily by the server (`privacy_cleanup()` in `db/schema.sql`). The change log is kept: it is the record of who was given which access.
- **Access and erasure**: on the management page, "Download data" gives everything held on a person as JSON, "Erase" removes their personal data and access while keeping an anonymous record of what they approved. Signed-in users can download their own data at `/api/me/export`.
- **Two superusers**: the management page warns when fewer than two superusers can sign in. If nobody can manage the platform, follow `EMERGENCY.md`.

## Settings

See `.env.example`. Behind the host's load balancer, set `FORWARDED_ALLOW_IPS` to its address so client addresses in the sign-in log can be trusted. Each environment (staging, production) has its own values and its own registrations with Microsoft, Google and Apple, whose return addresses are `<SX_PUBLIC_URL>/auth/callback/microsoft`, `/google` and `/apple`. Secrets go in the host's secret store, never in this repository.

## Registering with the providers

**Microsoft** (Entra admin center, App registrations, in an Entra tenant we control, not Sertius'): multitenant and personal accounts; Web redirect URI as above; a client secret; token configuration: optional ID token claims `email`, `xms_edov` and `acct` (without `acct` nobody is recognised as a Sertius employee). Sertius' side: their tenant id (Entra admin center, Overview, "Tenant ID", also called directory id) and an admin's consent for the app in their tenant.

**Google** (Google Auth Platform in a Google Cloud project): OAuth client of type Web application, redirect URI as above, scopes `openid email profile`; publish the consent screen (External). This uses Google only as a sign-in provider; nothing is hosted there.

**Apple** (Apple Developer Program, paid): an App ID with Sign in with Apple, a Services ID (that is `SX_APPLE_CLIENT_ID`) with the domain and return URL, a key for Sign in with Apple (`.p8`, its key id) and the team id. Apple needs the domain to be reachable over https; it does not accept localhost.
