"""Hosting on Scaleway (Paris): build the web server image, push it, apply the infrastructure, check it is live.

    python ops/hosting.py bootstrap                         # once: the bucket that keeps OpenTofu's state
    python ops/hosting.py build --env dev --src DIR --out D # NO key: build DIR's code + data, smoke test, save to D
    python ops/hosting.py deploy --env dev --image D        # key: load D, push, apply, check, go back if it fails
    python ops/hosting.py plan --env production             # what OpenTofu would change, with the image now live
    python ops/hosting.py secret --env production --name DATABASE_URL    # a generated secret, for other jobs
    python ops/hosting.py ready                             # exit 0 when the Scaleway key is present

The infrastructure is infra/scaleway (one stack, one state file per environment). Secrets are never in this
repository: GitHub holds only the Scaleway key (SCW_ACCESS_KEY, SCW_SECRET_KEY, SCW_DEFAULT_PROJECT_ID); everything
else is in Scaleway Secret Manager under /sertius/<env>/, or made by OpenTofu. Plain per-environment settings
(address, DNS) are in infra/scaleway/environments.json. See ops/HOSTING.md.

Building and deploying are two commands on purpose: `build` runs the code being deployed (its Dockerfile, and
the image itself for the smoke test) and is run where the Scaleway key is not; `deploy` never builds or runs the
image, it only loads, pushes and applies.
"""
import argparse, base64, hashlib, json, os, pathlib, re, secrets, shutil, subprocess, sys, tempfile, time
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
RESERVED = {"SX_ENV", "SX_PUBLIC_URL", "SX_SECRET", "SX_VERSION", "SX_DEV_LOGIN", "SX_SITE_PUBLIC", "DATABASE_URL",
            "SX_SCHEMA_DATABASE_URL", "SX_DB_APP_USER", "SX_INIT_SCHEMA"}
# Files the server serves (server/app.py), and what of data/ it never serves.
SITE_FILES = ("index.html", "compliance.html")    # at least these; the Dockerfile's "COPY ... ./" line adds the rest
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

    def prune_images(self, env, keep=KEEP_IMAGES, live_tag=None, keep_tags=()):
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
                if t.get("name") == live_tag or t.get("name") in keep_tags:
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
            "db_public_cidrs": [str(c) for c in (e.get("db_public_cidrs") or [])],
            "settings": {k: str(v) for k, v in (e.get("settings") or {}).items()}, "rvvb_job": bool(e.get("rvvb_job"))}


LABEL = re.compile(r"[0-9a-f]{10}-[0-9a-f]{12}")
SHA = re.compile(r"[0-9a-f]{40}")


def head(src):
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=src, capture_output=True, text=True).stdout.strip()


def content_hash(ctx):
    """Fingerprint of everything that goes into the image (paths and bytes), independent of times and order."""
    h, ctx = hashlib.sha256(), pathlib.Path(ctx)
    for f in sorted(p for p in ctx.rglob("*") if p.is_file()):
        rel = f.relative_to(ctx).as_posix().encode()
        h.update(len(rel).to_bytes(4, "big") + rel)
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def version_label(sha, ctx):
    """<commit>-<content>: the commit says which code, the content part changes with every change to what is
    served (code, pages or data), and only then. Two builds of the same content get the same label."""
    return "%s-%s" % ((sha or "0" * 10)[:10], content_hash(ctx)[:12])


def site_files(src):
    """The single files at the top of the repository that the image takes: what src's own Dockerfile copies to
    ./ (so a page added there comes along without a change here), and SITE_FILES."""
    names = list(SITE_FILES)
    dockerfile = pathlib.Path(src) / "server" / "Dockerfile"
    for line in (dockerfile.read_text("utf-8").splitlines() if dockerfile.exists() else ()):
        parts = line.split()
        if len(parts) >= 3 and parts[0] == "COPY" and parts[-1] == "./":
            names += [n for n in parts[1:-1] if not n.startswith("-")]
    out = []
    for n in names:
        if n not in out:
            if "/" in n or n.startswith(".") or not re.fullmatch(r"[A-Za-z0-9._-]+", n):
                raise Stop("server/Dockerfile copies %r to ./; only plain top-level files are taken." % n)
            out.append(n)
    return out


def build_context(src, env, out):
    """The files the image needs: server code, the site pages (with the stage banner) and the served data."""
    src, out = pathlib.Path(src), pathlib.Path(out)
    for top in ("server",) + SITE_DIRS:
        for f in (src / top).rglob("*") if (src / top).is_dir() else ():
            if f.is_symlink():
                raise Stop("%s is a link; the image takes real files only." % f.relative_to(src))
    (out / "db").mkdir(parents=True)
    shutil.copy2(src / "db" / "schema.sql", out / "db" / "schema.sql")
    (out / "pipeline").mkdir()
    if (src / "pipeline" / "rvvb_fetch.py").is_file():          # for the tribunal job (server/rvvb_job.py)
        shutil.copy2(src / "pipeline" / "rvvb_fetch.py", out / "pipeline" / "rvvb_fetch.py")
    shutil.copytree(src / "server", out / "server", ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".env"))
    for d in SITE_DIRS:
        if (src / d).is_dir():
            skip = DATA_SKIP if d == "data" else ()
            shutil.copytree(src / d, out / d, ignore=lambda path, names, skip=skip:
                            [n for n in names if pathlib.Path(path) == src / d and n in skip])
        else:
            (out / d).mkdir()
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=src, capture_output=True, text=True).stdout.strip()
    for name in site_files(src):
        if not name.endswith(".html"):
            shutil.copy2(src / name, out / name)
            continue
        h = (src / name).read_text("utf-8")
        if env in BANNER:
            colour, label = BANNER[env]
            h = h.replace("<head>", '<head>\n<meta name="robots" content="noindex,nofollow">', 1)
            h = re.sub(r"<title>", "<title>[%s] " % label, h, count=1)
            h = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + BANNER_HTML % (colour, label, sha), h, count=1)
        (out / name).write_text(h, "utf-8")
    (out / ".dockerignore").write_text("**/__pycache__\n", "utf-8")
    return out


def run(cmd, cwd=None, env=None, quiet=False, input=None, stdin=None):
    """Runs a command; raises Stop with its last lines when it fails. Secrets go by environment, never argv."""
    shown = " ".join(cmd[:4]) + (" ..." if len(cmd) > 4 else "")
    if not quiet:
        log("$ " + shown)
    if stdin is not None:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, stdin=stdin)
        p.stdout, p.stderr = p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    else:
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
         "db_public": s["db_public"], "db_public_cidrs": s["db_public_cidrs"], "default_url": default_url, "app_settings": s["settings"], "app_secrets": app,
         "rvvb_job": s["rvvb_job"]}
    if env == "production":
        # the release app, for the tribunal job; the deploy job passes them from GitHub (never on the command line)
        v["release_app_id"] = os.environ.get("RELEASE_APP_ID", "").strip()
        v["release_app_key"] = os.environ.get("RELEASE_APP_KEY", "")
        if s["rvvb_job"] and not (v["release_app_id"] and v["release_app_key"]):
            # loud, but not fatal: a rollback must never be blocked by this job's settings
            print("::error title=Tribunal job::rvvb_job is on but RELEASE_APP_ID or RELEASE_APP_KEY did not reach the "
                  "deploy; the job sertius-production-rvvb is not made (or is removed). See ops/HOSTING.md.", flush=True)
    v.update(extra)
    v["infra_hash"] = infra_hash(v)
    # TF_VAR_* in the environment, never on the command line where a process list would show them
    return {"TF_VAR_" + k: (json.dumps(val) if not isinstance(val, str) else val) for k, val in v.items()}


IMAGE_VARS = ("image", "version_label", "default_url", "infra_hash")


def infra_hash(v, infra=None):
    """Fingerprint of what OpenTofu is given besides the image: the files in infra/scaleway (this environment's
    entry of environments.json, not the others) and every input value, secrets included (hashed, never shown).
    Kept in the state as output infra_hash, so a release that changes only the infrastructure or a setting is
    applied even when the image is unchanged."""
    h, infra = hashlib.sha256(), pathlib.Path(infra or INFRA)
    for f in sorted(infra.iterdir()):
        if f.is_file() and f.suffix in (".tf", ".json", ".hcl") and f.name != "environments.json":
            h.update(f.name.encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    rest = {k: val for k, val in v.items() if k not in IMAGE_VARS}
    h.update(json.dumps(rest, sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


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
        """Whether the state holds this resource. A new environment has no state at all yet: then False."""
        p = subprocess.run(["tofu", "-chdir=" + self.dir, "state", "list"], capture_output=True, text=True,
                           env=tofu_env({"TF_DATA_DIR": self.data}))
        if p.returncode != 0:
            if "No state file was found" in (p.stderr + p.stdout):
                return False
            raise Stop("tofu state list failed: %s" % (p.stderr or p.stdout).strip()[-800:])
        return address in p.stdout.split()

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
    s3.put_bucket_acl(Bucket=bucket, ACL="private")
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})
    # the state holds secrets (database passwords, the release app's key): old versions go after 30 days
    try:
        s3.put_bucket_lifecycle_configuration(Bucket=bucket, LifecycleConfiguration={"Rules": [{
            "ID": "old-state-versions", "Status": "Enabled", "Filter": {"Prefix": ""},
            "NoncurrentVersionExpiration": {"NoncurrentDays": 30}}]})
    except Exception as e:      # never block a deploy on this
        log("old state versions are kept (lifecycle rule refused: %s)" % str(e)[:120])
    log("state bucket %s ready (private, versioned)" % bucket)


CODE = ("server", "index.html", "compliance.html", "release.html", "release.js", "ops.html", "ops.js", "flags")


def superseded(repo, sha, branch):
    """True when the branch's code (not its data) is no longer what commit sha had: a rollback or a newer
    promotion happened meanwhile, and applying this build would undo it. Reads git objects only."""
    subprocess.run(["git", "fetch", "-q", "origin", branch], cwd=repo, capture_output=True)
    def trees(ref):
        return [subprocess.run(["git", "rev-parse", "--verify", "-q", "%s:%s" % (ref, p)], cwd=repo, capture_output=True, text=True).stdout.strip()
                for p in CODE]
    if not subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], cwd=repo, capture_output=True).returncode == 0:
        log("commit %s is not known here; cannot tell whether %s moved on, deploying" % (sha[:10], branch))
        return False
    return trees(sha) != trees("origin/" + branch)


# ---- build: no key here ----------------------------------------------------------------------------------------

def local_tag(label):
    return "sertius-web:" + label


def build(env, src, out):
    """Builds the image from src (code and data), starts it once (smoke test) and saves it with a small
    build.json to the folder out. Needs Docker, no Scaleway key: this is where the deployed code runs first."""
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    sha = head(src)
    with tempfile.TemporaryDirectory() as ctx:
        build_context(src, env, ctx)
        label = version_label(sha, ctx)
        run(["docker", "build", "--platform", "linux/amd64", "-f", "server/Dockerfile",
             "--build-arg", "SX_VERSION=" + label, "-t", local_tag(label), "."], cwd=ctx, quiet=True)
    log("image built: " + local_tag(label))
    smoke_test(local_tag(label), label)
    with open(out / "image.tar.gz", "wb") as f:
        save = subprocess.Popen(["docker", "save", local_tag(label)], stdout=subprocess.PIPE)
        gz = subprocess.run(["gzip", "-1"], stdin=save.stdout, stdout=f)
        save.stdout.close()
        if save.wait() != 0 or gz.returncode != 0:
            raise Stop("docker save failed")
    (out / "build.json").write_text(json.dumps({"env": env, "label": label, "sha": sha}), "utf-8")
    write_outputs(label=label)
    log("saved for the deploy: %s (%d MB)" % (label, (out / "image.tar.gz").stat().st_size // 2**20))
    return label


def read_build(image_dir, env):
    """build.json from the build job, checked: it was written where the deployed code ran, so trust nothing in it
    beyond its shape."""
    try:
        b = json.loads((pathlib.Path(image_dir) / "build.json").read_text("utf-8"))
    except (OSError, ValueError):
        raise Stop("No build to deploy in %s." % image_dir) from None
    if b.get("env") != env or not LABEL.fullmatch(str(b.get("label"))) or not SHA.fullmatch(str(b.get("sha"))):
        raise Stop("The build in %s is not a build for %s." % (image_dir, env))
    return b["label"], b["sha"]


# ---- deploy: the key, never the image running ------------------------------------------------------------------

def content_part(label):
    return (label or "").rpartition("-")[2]


def site_answers(base, opener=None):
    """Production only: the home page and the compliance log answer (the server's pages, not only its health)."""
    opener = opener or urllib.request.urlopen
    for path in ("/", "/compliance.html"):
        try:
            with opener(urllib.request.Request(base.rstrip("/") + path, headers={"Cache-Control": "no-cache"}), timeout=20) as r:
                if r.status != 200 or b"<html" not in r.read(4096).lower():
                    raise Stop("%s%s does not answer with a page." % (base.rstrip("/"), path))
        except urllib.error.URLError as e:
            raise Stop("%s%s does not answer: %s" % (base.rstrip("/"), path, str(e)[:200])) from None


def deploy(env, image_dir, branch=None, skip_if_live=False, api=None, repo=ROOT):
    need_key()
    label, sha = read_build(image_dir, env)
    api = api or Scaleway()
    bootstrap()
    tofu = Tofu(env)
    tofu.init()
    prev_image, prev_label = tofu.output("image"), tofu.output("version_label")
    image = "%s/sertius-%s/web:%s" % (REGISTRY, env, label)

    found = api.app_secrets(env)
    app, extra, ignored = secrets_for_server(found)
    # counts only: nothing read from Secret Manager is written to the log, not even names
    log("%d secret settings for %s from Secret Manager" % (len(app), env))
    if ignored:
        log("%d entries in /sertius/%s ignored (not SX_ settings, or set by OpenTofu; see ops/HOSTING.md)" % (len(ignored), env))
    if skip_if_live and content_part(prev_label) == content_part(label):
        want = tofu_vars(env, image, label, app, extra, "")["TF_VAR_infra_hash"]
        if tofu.output("infra_hash") == want:
            log("%s already serves this content (%s) with these settings; nothing to do." % (env, prev_label))
            write_outputs(url=tofu.output("public_url") or tofu.output("container_url"), label=prev_label)
            return None
        log("%s serves this content already, but its infrastructure or settings changed: applying." % env)

    # load only: the image is not started here (that was the build job's smoke test, without the key)
    with open(pathlib.Path(image_dir) / "image.tar.gz", "rb") as f:
        run(["docker", "load"], quiet=True, input=None, stdin=f)
    run(["docker", "tag", local_tag(label), image], quiet=True)
    if not tofu.has("scaleway_registry_namespace.web"):
        log("first deploy of %s: making the image registry" % env)
        tofu("apply", "-auto-approve", "-lock-timeout=20m", "-target=scaleway_registry_namespace.web",
             extra=tofu_vars(env, image, label, app, extra, ""))
    run(["docker", "login", REGISTRY + "/sertius-" + env, "-u", "nologin", "--password-stdin"],
        input=os.environ["SCW_SECRET_KEY"], quiet=True)
    run(["docker", "push", image], quiet=True)
    log("image pushed")

    default_url = tofu.output("container_url")
    if branch and superseded(repo, sha, branch):
        log("%s has moved on since this build; the newer deploy will follow. Nothing changed." % branch)
        write_outputs(url="", label="")
        return None
    tofu("apply", "-auto-approve", "-lock-timeout=20m", extra=tofu_vars(env, image, label, app, extra, default_url))
    if not default_url:
        # the first time the container's own address is only known after it exists: tell the server, once
        default_url = tofu.output("container_url")
        tofu("apply", "-auto-approve", "-lock-timeout=20m", extra=tofu_vars(env, image, label, app, extra, default_url))

    s = env_settings(env)
    public = tofu.output("public_url") if (s["hostname"] and s["dns_ready"]) else default_url
    try:
        wait_live(default_url, label)
        if public != default_url:
            wait_live(public, label)
        if env == "production":
            site_answers(public)
    except Stop as e:
        if not prev_image or prev_image == image:
            raise
        # the previous image is still in the registry (prune keeps it): put it back, then report the failure
        log("%s failed its check (%s); putting %s back" % (env, e, prev_label))
        tofu("apply", "-auto-approve", "-lock-timeout=20m", extra=tofu_vars(env, prev_image, prev_label, app, extra, default_url))
        wait_live(default_url, prev_label)
        write_outputs(url=public, label=prev_label, reverted="yes")
        raise Stop("%s did not work and %s runs %s again. Reason: %s" % (label, env, prev_label, e)) from None
    try:
        gone = api.prune_images(env, live_tag=label, keep_tags={label, prev_label})
        if gone:
            log("removed %d old images" % gone)
    except Stop as e:
        log("old images not removed: %s" % e)
    log("%s runs %s at %s" % (env, label, public))
    write_outputs(url=public, label=label)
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
    a.add_argument("command", choices=("bootstrap", "build", "deploy", "plan", "secret", "ready", "stage-ready"))
    a.add_argument("--env", choices=ENVS)
    a.add_argument("--src", default=str(ROOT))
    a.add_argument("--name")
    a.add_argument("--out", help="build: folder for the saved image and build.json")
    a.add_argument("--image", help="deploy: the folder build wrote")
    a.add_argument("--skip-if-live", action="store_true", help="do nothing when this content already runs")
    a.add_argument("--branch", help="the branch the build came from; the deploy stands down if its code moved on")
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
        elif o.command == "build":
            if not o.out:
                raise Stop("--out is required")
            build(o.env, o.src, o.out)
        elif o.command == "deploy":
            need_key()
            if not o.image:
                raise Stop("--image is required")
            deploy(o.env, o.image, branch=o.branch, skip_if_live=o.skip_if_live)
        elif o.command == "plan":
            plan(o.env)
    except Stop as e:
        print(str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
