"""Hosting on Scaleway (Paris): build the web server image, push it, apply the infrastructure, check it is live.

    python ops/hosting.py bootstrap                         # once: the bucket that keeps OpenTofu's state
    python ops/hosting.py deploy --env dev --src DIR        # build DIR's code + data, push, apply, wait until live
    python ops/hosting.py plan --env production             # what OpenTofu would change, with the image now live
    python ops/hosting.py secret --env production --name DATABASE_URL    # a generated secret, for other jobs
    python ops/hosting.py ready                             # exit 0 when the Scaleway key is present

The infrastructure is infra/scaleway (one stack, one state file per environment). Secrets are never in this
repository: GitHub holds only the Scaleway key (SCW_ACCESS_KEY, SCW_SECRET_KEY, SCW_DEFAULT_PROJECT_ID); everything
else is in Scaleway Secret Manager under /sertius/<env>/, or made by OpenTofu. Plain per-environment settings
(address, DNS) are in infra/scaleway/environments.json. See ops/HOSTING.md.
"""
import argparse, base64, json, os, pathlib, re, secrets, shutil, subprocess, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
INFRA = ROOT / "infra" / "scaleway"
REGION = "fr-par"
API = "https://api.scaleway.com"
REGISTRY = "rg.fr-par.scw.cloud"
S3 = "https://s3.fr-par.scw.cloud"
ENVS = ("dev", "staging", "production")
KEEP_IMAGES = 15

# Settings that OpenTofu sets itself; a secret of the same name in Secret Manager would be ambiguous.
RESERVED = {"SX_ENV", "SX_PUBLIC_URL", "SX_SECRET", "SX_VERSION", "SX_DEV_LOGIN", "SX_SITE_PUBLIC", "DATABASE_URL"}
# Files the server serves (server/app.py), and what of data/ it never serves.
SITE_FILES = ("index.html", "compliance.html")
SITE_DIRS = ("flags", "data")
DATA_SKIP = ("text",)            # full texts of publications: read by the pipeline, never by the site

BANNER = {"dev": ("#6d28d9", "DEV"), "staging": ("#c2410c", "STAGING")}
BANNER_HTML = ('<div role="note" style="background:%s;color:#fff;font:600 11.5px/20px Inter,system-ui,sans-serif;'
               'letter-spacing:.06em;text-align:center;width:100%%;height:20px;overflow:hidden">%s %s &middot; '
               'NOT PRODUCTION</div>')


class Stop(Exception):
    """A plain reason to stop, printed as the last line."""


def log(msg):
    print(msg, flush=True)


# ---- Scaleway API ----------------------------------------------------------------------------------------------

class Scaleway:
    def __init__(self, secret_key=None, project_id=None, opener=None):
        self.key = secret_key or os.environ.get("SCW_SECRET_KEY", "")
        self.project = project_id or os.environ.get("SCW_DEFAULT_PROJECT_ID", "")
        self.opener = opener or urllib.request.urlopen

    def call(self, method, path, query=None, body=None):
        url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method,
                                     headers={"X-Auth-Token": self.key, "Content-Type": "application/json"})
        try:
            with self.opener(req, timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace")
            raise Stop("Scaleway answered %s to %s %s: %s" % (e.code, method, path, detail)) from None
        return json.loads(raw) if raw else {}

    def paged(self, path, key, query):
        out, page = [], 1
        while True:
            got = self.call("GET", path, dict(query, page=page, page_size=100)).get(key) or []
            out += got
            if len(got) < 100:
                return out
            page += 1

    def app_secrets(self, env):
        """Every secret under /sertius/<env> (not deeper), latest version, by name."""
        base = "/secret-manager/v1beta1/regions/%s/secrets" % REGION
        found = {}
        for s in self.paged(base, "secrets", {"project_id": self.project, "path": "/sertius/" + env}):
            if s.get("path") != "/sertius/" + env or not s.get("version_count"):
                continue
            v = self.call("GET", "%s/%s/versions/latest_enabled/access" % (base, s["id"]))
            found[s["name"]] = base64.b64decode(v.get("data") or b"").decode("utf-8")
            mask(found[s["name"]])
        return found

    def generated_secret(self, env, name):
        base = "/secret-manager/v1beta1/regions/%s/secrets" % REGION
        path = "/sertius/%s/generated" % env
        hits = [s for s in self.paged(base, "secrets", {"project_id": self.project, "path": path, "name": name})
                if s.get("path") == path and s.get("name") == name]
        if not hits:
            raise Stop("No secret %s for %s yet: deploy %s once first (DATABASE_URL also needs db_public in "
                       "infra/scaleway/environments.json)." % (name, env, env))
        v = self.call("GET", "%s/%s/versions/latest_enabled/access" % (base, hits[0]["id"]))
        return base64.b64decode(v.get("data") or b"").decode("utf-8")

    def prune_images(self, env, keep=KEEP_IMAGES, live_tag=None):
        """Deletes all but the newest `keep` tags of the web image (never the one live)."""
        base = "/registry/v1/regions/%s" % REGION
        ns = [n for n in self.paged(base + "/namespaces", "namespaces", {"project_id": self.project, "name": "sertius-" + env})
              if n.get("name") == "sertius-" + env]
        if not ns:
            return 0
        images = [i for i in self.paged(base + "/images", "images", {"namespace_id": ns[0]["id"], "name": "web"})
                  if i.get("name") == "web"]
        gone = 0
        for img in images:
            tags = self.paged("%s/images/%s/tags" % (base, img["id"]), "tags", {"order_by": "created_at_desc"})
            tags.sort(key=lambda t: t.get("created_at") or "", reverse=True)
            for t in tags[keep:]:
                if t.get("name") == live_tag:
                    continue
                self.call("DELETE", "%s/tags/%s" % (base, t["id"]))
                gone += 1
        return gone


def mask(value):
    """In a GitHub run: hide this value wherever it would appear in the log from now on."""
    if os.environ.get("GITHUB_ACTIONS"):
        for line in str(value).splitlines():
            if line.strip():
                print("::add-mask::" + line, flush=True)


def secrets_for_server(found):
    """Splits what Secret Manager holds into the server's secrets and settings for the stack."""
    app, extra, ignored = {}, {}, []
    for name, value in sorted(found.items()):
        if name == "ALERT_EMAIL":
            extra["alert_email"] = value.strip()
        elif re.fullmatch(r"SX_[A-Z0-9_]+", name) and name not in RESERVED:
            app[name] = value
        else:
            ignored.append(name)
    return app, extra, ignored


# ---- Environments, image ---------------------------------------------------------------------------------------

def environments():
    return json.loads((INFRA / "environments.json").read_text("utf-8"))


def env_settings(env):
    e = environments().get(env) or {}
    return {"hostname": e.get("hostname") or "", "dns_ready": bool(e.get("dns_ready")), "db_public": bool(e.get("db_public")),
            "settings": {k: str(v) for k, v in (e.get("settings") or {}).items()}}


def version_label(src):
    sha = subprocess.run(["git", "rev-parse", "--short=10", "HEAD"], cwd=src, capture_output=True, text=True).stdout.strip()
    return "%s-%s" % (sha or "unknown", time.strftime("%Y%m%d%H%M%S", time.gmtime()))


def build_context(src, env, out):
    """The files the image needs: server code, the site pages (with the stage banner) and the served data."""
    src, out = pathlib.Path(src), pathlib.Path(out)
    for top in ("server",) + SITE_DIRS:
        for f in (src / top).rglob("*") if (src / top).is_dir() else ():
            if f.is_symlink():
                raise Stop("%s is a link; the image takes real files only." % f.relative_to(src))
    (out / "db").mkdir(parents=True)
    shutil.copy2(src / "db" / "schema.sql", out / "db" / "schema.sql")
    shutil.copytree(src / "server", out / "server", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env"))
    for d in SITE_DIRS:
        if (src / d).is_dir():
            skip = DATA_SKIP if d == "data" else ()
            shutil.copytree(src / d, out / d, ignore=lambda path, names, skip=skip:
                            [n for n in names if pathlib.Path(path) == src / d and n in skip])
        else:
            (out / d).mkdir()
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=src, capture_output=True, text=True).stdout.strip()
    for name in SITE_FILES:
        h = (src / name).read_text("utf-8")
        if env in BANNER:
            colour, label = BANNER[env]
            h = h.replace("<head>", '<head>\n<meta name="robots" content="noindex,nofollow">', 1)
            h = re.sub(r"<title>", "<title>[%s] " % label, h, count=1)
            h = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + BANNER_HTML % (colour, label, sha), h, count=1)
        (out / name).write_text(h, "utf-8")
    (out / ".dockerignore").write_text("**/__pycache__\n", "utf-8")
    return out


def run(cmd, cwd=None, env=None, quiet=False, input=None):
    """Runs a command; raises Stop with its last lines when it fails. Secrets go by environment, never argv."""
    shown = " ".join(cmd[:4]) + (" ..." if len(cmd) > 4 else "")
    if not quiet:
        log("$ " + shown)
    p = subprocess.run(cmd, cwd=cwd, env=env, text=True, capture_output=True, input=input)
    if not quiet and p.stdout.strip():
        log(p.stdout.rstrip()[-4000:])
    if p.returncode != 0:
        raise Stop("%s failed: %s" % (shown, (p.stderr or p.stdout).strip()[-1500:]))
    return p.stdout


def smoke_test(image, label):
    """Starts the image locally the way it starts in Scaleway (minus the database) and asks /healthz."""
    name = "sx-smoke-%d" % os.getpid()
    env = dict(os.environ, SX_SECRET=secrets.token_urlsafe(48))
    run(["docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1:18080:8000",
         "-e", "SX_ENV=development", "-e", "SX_PUBLIC_URL=http://localhost:18080", "-e", "SX_SECRET",
         "-e", "SX_VERSION=" + label, image], env=env, quiet=True)
    try:
        version = wait_live("http://127.0.0.1:18080", label, wait=60)
        log("image starts and answers /healthz (%s)" % version)
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True)


def wait_live(base, label, wait=300, opener=None, sleep=time.sleep):
    """Waits until base/healthz answers with the expected version. Returns it, or raises Stop."""
    opener = opener or urllib.request.urlopen
    end, last = time.time() + wait, "no answer"
    while True:
        try:
            req = urllib.request.Request(base.rstrip("/") + "/healthz?t=%d" % time.time(), headers={"Cache-Control": "no-cache"})
            with opener(req, timeout=15) as r:
                got = r.headers.get("X-Sertius-Version", "")
                if r.status == 200 and got == label:
                    return got
                last = "answers, but runs %s" % (got or "an unknown version")
        except Exception as e:  # noqa: BLE001
            last = str(e)[:200]
        if time.time() > end:
            raise Stop("%s did not come up with %s within %d s (%s)." % (base, label, wait, last))
        sleep(10)


# ---- OpenTofu --------------------------------------------------------------------------------------------------

def state_bucket():
    b = os.environ.get("SCW_STATE_BUCKET")
    if b:
        return b
    project = os.environ.get("SCW_DEFAULT_PROJECT_ID", "")
    if not project:
        raise Stop("SCW_DEFAULT_PROJECT_ID is not set.")
    return "sertius-state-" + project.replace("-", "")[:12].lower()


def tofu_env(extra=None):
    e = dict(os.environ)
    e.update(AWS_ACCESS_KEY_ID=os.environ.get("SCW_ACCESS_KEY", ""), AWS_SECRET_ACCESS_KEY=os.environ.get("SCW_SECRET_KEY", ""),
             TF_IN_AUTOMATION="1", TF_INPUT="0")
    e.update(extra or {})
    return e


def tofu_vars(env, image, label, app, extra, default_url):
    s = env_settings(env)
    v = {"env": env, "image": image, "version_label": label, "hostname": s["hostname"], "dns_ready": s["dns_ready"],
         "db_public": s["db_public"], "default_url": default_url, "app_settings": s["settings"], "app_secrets": app}
    v.update(extra)
    # TF_VAR_* in the environment, never on the command line where a process list would show them
    return {"TF_VAR_" + k: (json.dumps(val) if not isinstance(val, str) else val) for k, val in v.items()}


class Tofu:
    def __init__(self, env, workdir=None):
        self.env, self.dir = env, str(workdir or INFRA)
        self.data = tempfile.mkdtemp(prefix="tofu-%s-" % env)      # .terraform per environment, outside the repo

    def __call__(self, *args, extra=None, quiet=False):
        return run(["tofu", "-chdir=" + self.dir, *args], env=tofu_env(dict(extra or {}, TF_DATA_DIR=self.data)), quiet=quiet)

    def init(self):
        self("init", "-reconfigure", "-backend-config=bucket=" + state_bucket(),
             "-backend-config=key=%s.tfstate" % self.env, quiet=True)

    def has(self, address):
        out = run(["tofu", "-chdir=" + self.dir, "state", "list"], env=tofu_env({"TF_DATA_DIR": self.data}), quiet=True)
        return address in out.split()

    def output(self, name):
        p = subprocess.run(["tofu", "-chdir=" + self.dir, "output", "-raw", name], capture_output=True, text=True,
                           env=tofu_env({"TF_DATA_DIR": self.data}))
        return p.stdout.strip() if p.returncode == 0 else ""


# ---- Commands --------------------------------------------------------------------------------------------------

def need_key():
    missing = [k for k in ("SCW_ACCESS_KEY", "SCW_SECRET_KEY", "SCW_DEFAULT_PROJECT_ID") if not os.environ.get(k)]
    if missing:
        raise Stop("Not set: %s. See ops/HOSTING.md, 'What Tim does once'." % ", ".join(missing))


def bootstrap():
    """The state bucket: private, versioned, in Paris. Idempotent."""
    need_key()
    import boto3
    s3 = boto3.client("s3", endpoint_url=S3, region_name=REGION, aws_access_key_id=os.environ["SCW_ACCESS_KEY"],
                      aws_secret_access_key=os.environ["SCW_SECRET_KEY"])
    bucket = state_bucket()
    names = [b["Name"] for b in s3.list_buckets().get("Buckets", [])]
    if bucket not in names:
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": REGION})
        log("made bucket " + bucket)
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    log("state bucket %s ready (private, versioned)" % bucket)


CODE = ("server", "index.html", "compliance.html", "flags")


def superseded(src, branch):
    """True when the branch's code (not its data) is no longer what src was built from: a rollback or a newer
    promotion happened meanwhile, and applying this build would undo it."""
    subprocess.run(["git", "fetch", "-q", "origin", branch], cwd=src, capture_output=True)
    def trees(ref):
        return [subprocess.run(["git", "rev-parse", "--verify", "-q", "%s:%s" % (ref, p)], cwd=src, capture_output=True, text=True).stdout.strip()
                for p in CODE]
    return trees("HEAD") != trees("origin/" + branch)


def deploy(env, src, label=None, api=None, branch=None, skip_if_live=False):
    need_key()
    api = api or Scaleway()
    label = label or version_label(src)
    if skip_if_live:
        bootstrap()
        live = Tofu(env)
        live.init()
        if live.output("version_label").split("-")[0] == label.split("-")[0]:
            log("%s already runs commit %s; nothing to do." % (env, label.split("-")[0]))
            write_outputs(url=live.output("public_url") or live.output("container_url"), label=live.output("version_label"))
            return None
    image = "%s/sertius-%s/web:%s" % (REGISTRY, env, label)

    found = api.app_secrets(env)
    app, extra, ignored = secrets_for_server(found)
    # counts only: nothing read from Secret Manager is written to the log, not even names
    log("%d secret settings for %s from Secret Manager" % (len(app), env))
    if ignored:
        log("%d entries in /sertius/%s ignored (not SX_ settings, or set by OpenTofu; see ops/HOSTING.md)" % (len(ignored), env))

    with tempfile.TemporaryDirectory() as ctx:
        build_context(src, env, ctx)
        run(["docker", "build", "--platform", "linux/amd64", "-f", "server/Dockerfile",
             "--build-arg", "SX_VERSION=" + label, "-t", image, "."], cwd=ctx, quiet=True)
    log("image built: " + image)
    smoke_test(image, label)

    bootstrap()
    tofu = Tofu(env)
    tofu.init()
    if not tofu.has("scaleway_registry_namespace.web"):
        log("first deploy of %s: making the image registry" % env)
        tofu("apply", "-auto-approve", "-lock-timeout=20m", "-target=scaleway_registry_namespace.web",
             extra=tofu_vars(env, image, label, app, extra, ""))
    run(["docker", "login", REGISTRY + "/sertius-" + env, "-u", "nologin", "--password-stdin"],
        input=os.environ["SCW_SECRET_KEY"], quiet=True)
    run(["docker", "push", image], quiet=True)
    log("image pushed")

    default_url = tofu.output("container_url")
    if branch and superseded(src, branch):
        log("%s has moved on since this build started; the newer deploy will follow. Nothing changed." % branch)
        write_outputs(url="", label="")
        return None
    tofu("apply", "-auto-approve", "-lock-timeout=20m", extra=tofu_vars(env, image, label, app, extra, default_url))
    if not default_url:
        # the first time the container's own address is only known after it exists: tell the server, once
        default_url = tofu.output("container_url")
        tofu("apply", "-auto-approve", "-lock-timeout=20m", extra=tofu_vars(env, image, label, app, extra, default_url))

    wait_live(default_url, label)
    public = tofu.output("public_url")
    s = env_settings(env)
    if s["hostname"] and s["dns_ready"]:
        wait_live(public, label)
    try:
        gone = api.prune_images(env, live_tag=label)
        if gone:
            log("removed %d old images" % gone)
    except Stop as e:
        log("old images not removed: %s" % e)
    log("%s runs %s at %s" % (env, label, public if (s["hostname"] and s["dns_ready"]) else default_url))
    write_outputs(url=public if (s["hostname"] and s["dns_ready"]) else default_url, label=label)
    return label


def write_outputs(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            for k, v in kv.items():
                f.write("%s=%s\n" % (k, v))


def stage_ready(stage, root=ROOT):
    """For a stage deploy after the checks: the commit the checks passed for, or None with a reason printed."""
    try:
        b = json.loads((pathlib.Path(root) / stage / "build.json").read_text("utf-8"))
    except (OSError, ValueError):
        log("%s: no build result yet" % stage)
        return None
    checks = b.get("checks") or {}
    if checks.get("pipeline") != "passed" or checks.get("site") != "passed":
        log("%s: pipeline or site checks did not pass for %s; not deployed" % (stage, b.get("short", "?")))
        return None
    return b.get("sha")


def plan(env, api=None):
    need_key()
    api = api or Scaleway()
    app, extra, _ = secrets_for_server(api.app_secrets(env))
    tofu = Tofu(env)
    tofu.init()
    image = tofu.output("image") or "%s/sertius-%s/web:none" % (REGISTRY, env)
    label = tofu.output("version_label")
    tofu("plan", "-lock=false", extra=tofu_vars(env, image, label, app, extra, tofu.output("container_url")))


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("command", choices=("bootstrap", "deploy", "plan", "secret", "ready", "stage-ready"))
    a.add_argument("--env", choices=ENVS)
    a.add_argument("--src", default=str(ROOT))
    a.add_argument("--name")
    a.add_argument("--skip-if-live", action="store_true", help="do nothing when this commit already runs")
    a.add_argument("--branch", help="the branch src was taken from; the deploy stands down if its code moved on")
    o = a.parse_args(argv)
    try:
        if o.command == "ready":
            need_key()
            log("Scaleway key present")
        elif o.command == "bootstrap":
            bootstrap()
        elif o.command == "secret":
            need_key()
            name = o.name or "DATABASE_URL"
            value = Scaleway().generated_secret(o.env or "production", name)
            if os.environ.get("GITHUB_ENV"):
                # in a workflow: masked in the log, handed to the next steps, never printed
                print("::add-mask::" + value)
                with open(os.environ["GITHUB_ENV"], "a") as f:
                    f.write("%s=%s\n" % (name, value))
                print("%s is set for the next steps" % name)
            else:
                print(value)
        elif o.command == "stage-ready":
            sha = stage_ready(o.env)
            write_outputs(sha=sha or "")
            if sha:
                log("%s: checks passed for %s" % (o.env, sha[:10]))
        elif not o.env:
            raise Stop("--env is required")
        elif o.command == "deploy":
            deploy(o.env, o.src, branch=o.branch, skip_if_live=o.skip_if_live)
        elif o.command == "plan":
            plan(o.env)
    except Stop as e:
        print(str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
