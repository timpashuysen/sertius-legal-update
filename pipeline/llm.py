"""Minimal client for Claude (standard library only), with a spending cap per run.

Two routes, chosen by the environment variable LLM_ROUTE (a repository variable on GitHub):

    anthropic  (default)  Anthropic's own API. Key in ANTHROPIC_API_KEY, optional ANTHROPIC_WORKSPACE_ID.
                          Processing is global; Anthropic offers no EU data residency on this route.
    bedrock-eu            Claude on Amazon Bedrock through the EU inference profiles (eu.anthropic.*):
                          requests are processed only in EU regions. Region in BEDROCK_REGION (default
                          eu-central-1, Frankfurt). Credentials: AWS_ACCESS_KEY_ID + AWS_SECRET_ACCESS_KEY
                          (optional AWS_SESSION_TOKEN), or a Bedrock API key in AWS_BEARER_TOKEN_BEDROCK.

There is deliberately no automatic fall-back from bedrock-eu to the global API: that would send text out
of the EU without anyone deciding it. Switching back is setting LLM_ROUTE to anthropic.

Callers use the same model names on both routes (MODELS, "claude-sonnet-5-5"); the client maps them to
Bedrock's ids. Prices are US dollars per million tokens from Anthropic's price list (checked 10 December
2026); Bedrock's EU profiles cost 10 % more. They are used only to keep a running estimate and to stop
before the cap. Change them when the price list changes.
"""
import datetime, hashlib, hmac, json, os, time, urllib.error, urllib.parse, urllib.request

API = "https://api.anthropic.com/v1/messages"
MODELS = {"small": "claude-haiku-5-5", "writer": "claude-sonnet-5-5"}
# (input, output); Haiku 5.5 has a second tier for prompts over 100,000 input tokens
PRICE = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00), "claude-opus-5-5": (4.00, 20.00)}
PRICE_LONG = {"claude-haiku-5-5": (100000, 0.50, 2.50)}
UNKNOWN_PRICE = (4.00, 20.00)  # the dearest model: an unknown name never under-counts
ROUTES = ("anthropic", "bedrock-eu")
BEDROCK_PREMIUM = 1.10
BEDROCK_PREFIX = "eu.anthropic."
BEDROCK_VERSION = "bedrock-2023-05-31"


class CapReached(Exception):
    pass


def route():
    r = (os.environ.get("LLM_ROUTE") or "anthropic").strip().lower()
    if r not in ROUTES:
        raise ValueError("LLM_ROUTE must be one of %s, not %r" % (", ".join(ROUTES), r))
    return r


def configured():
    """True when the chosen route has credentials. For callers that skip work without them."""
    if route() == "bedrock-eu":
        return bool(os.environ.get("AWS_BEARER_TOKEN_BEDROCK") or
                    (os.environ.get("AWS_ACCESS_KEY_ID") and os.environ.get("AWS_SECRET_ACCESS_KEY")))
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def cost(model, input_tokens, output_tokens, via="anthropic"):
    pi, po = PRICE.get(model, UNKNOWN_PRICE)
    if model in PRICE_LONG and input_tokens > PRICE_LONG[model][0]:
        pi, po = PRICE_LONG[model][1:]
    usd = (input_tokens * pi + output_tokens * po) / 1e6
    return usd * BEDROCK_PREMIUM if via == "bedrock-eu" else usd


def bedrock_model(model):
    return model if model.startswith(("eu.", "anthropic.")) else BEDROCK_PREFIX + model


def sigv4(method, url, headers, body, key_id, secret, region, service, when, token=None):
    """AWS Signature Version 4 headers for one request (headers: lower-case names)."""
    u = urllib.parse.urlsplit(url)
    amz = when.strftime("%Y%m%dT%H%M%SZ")
    day = amz[:8]
    h = dict(headers, host=u.netloc, **{"x-amz-date": amz})
    if token:
        h["x-amz-security-token"] = token
    names = sorted(h)
    canonical_uri = "/".join(urllib.parse.quote(s, safe="-_.~") for s in (u.path or "/").split("/")) or "/"
    query = "&".join("%s=%s" % (urllib.parse.quote(k, safe="-_.~"), urllib.parse.quote(v, safe="-_.~"))
                     for k, v in sorted(urllib.parse.parse_qsl(u.query, keep_blank_values=True)))
    canonical = "\n".join([method, canonical_uri, query,
                           "".join("%s:%s\n" % (n, " ".join(str(h[n]).split())) for n in names),
                           ";".join(names), hashlib.sha256(body).hexdigest()])
    scope = "%s/%s/%s/aws4_request" % (day, region, service)
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    k = ("AWS4" + secret).encode()
    for part in (day, region, service, "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    h["authorization"] = "AWS4-HMAC-SHA256 Credential=%s/%s, SignedHeaders=%s, Signature=%s" % (
        key_id, scope, ";".join(names), sig)
    return h


class Client:
    def __init__(self, cap_usd, key=None, transport=None, via=None):
        self.via = via or route()
        self.key = key if key is not None else os.environ.get("ANTHROPIC_API_KEY", "")
        self.region = os.environ.get("BEDROCK_REGION") or "eu-central-1"
        if self.via == "bedrock-eu" and not self.region.startswith("eu-"):
            raise ValueError("BEDROCK_REGION must be an EU region, not %r" % self.region)
        self.cap, self.spent, self.calls, self.tokens = cap_usd, 0.0, 0, [0, 0]
        self.transport = transport or (self._bedrock if self.via == "bedrock-eu" else self._post)
        self.timeout = 180

    def available(self):
        if self.transport not in (self._post, self._bedrock):
            return True
        return configured() if self.via == "bedrock-eu" else bool(self.key)

    def _send(self, req):
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req(), timeout=self.timeout) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 529) and attempt < 3:
                    time.sleep(8 * (attempt + 1))
                    continue
                raise RuntimeError("API error %d: %s" % (e.code, e.read()[:900].decode("utf-8", "replace")))

    def _post(self, payload):
        data = json.dumps(payload).encode()
        headers = {"x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json",
                   **({"anthropic-workspace-id": os.environ["ANTHROPIC_WORKSPACE_ID"]} if os.environ.get("ANTHROPIC_WORKSPACE_ID") else {})}
        return self._send(lambda: urllib.request.Request(API, data=data, method="POST", headers=headers))

    def _bedrock(self, payload):
        payload = dict(payload)
        model = bedrock_model(payload.pop("model"))
        payload["anthropic_version"] = BEDROCK_VERSION
        data = json.dumps(payload).encode()
        url = "https://bedrock-runtime.%s.amazonaws.com/model/%s/invoke" % (self.region, urllib.parse.quote(model, safe=""))
        base = {"content-type": "application/json", "accept": "application/json"}

        def req():  # signed afresh for every attempt: a signature is only valid for a few minutes
            bearer = os.environ.get("AWS_BEARER_TOKEN_BEDROCK")
            if bearer:
                h = dict(base, authorization="Bearer " + bearer)
            else:
                h = sigv4("POST", url, base, data, os.environ.get("AWS_ACCESS_KEY_ID", ""),
                          os.environ.get("AWS_SECRET_ACCESS_KEY", ""), self.region, "bedrock",
                          datetime.datetime.now(datetime.timezone.utc), os.environ.get("AWS_SESSION_TOKEN"))
                h.pop("host", None)  # urllib sets it
            return urllib.request.Request(url, data=data, method="POST", headers=h)
        return self._send(req)

    def ask(self, model, system, user, max_tokens=2000, output_config=None):
        """output_config: optional, e.g. {"effort": "high", "format": {"type": "json_schema", "schema": {...}}}
        for a reply that is guaranteed to be one JSON object of that shape."""
        if self.spent >= self.cap:
            raise CapReached("spending cap of $%.2f reached" % self.cap)
        payload = {"model": model, "max_tokens": max_tokens, "system": system,
                   "messages": [{"role": "user", "content": user}]}
        if output_config:
            payload["output_config"] = output_config
        out = self.transport(payload)
        self.last_stop = out.get("stop_reason")
        u = out.get("usage", {})
        i = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
        o = u.get("output_tokens", 0)
        self.spent += cost(model, i, o, self.via)
        self.calls += 1
        self.tokens[0] += i
        self.tokens[1] += o
        return "".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text")

    def report(self):
        return {"calls": self.calls, "input_tokens": self.tokens[0], "output_tokens": self.tokens[1],
                "usd": round(self.spent, 4), "route": self.via}


def json_block(text):
    """The first JSON array or object in a model reply."""
    start = min((i for i in (text.find("["), text.find("{")) if i >= 0), default=-1)
    if start < 0:
        raise ValueError("no JSON in reply")
    return json.JSONDecoder().raw_decode(text[start:])[0]


if __name__ == "__main__":
    # python pipeline/llm.py: one short call per model on the configured route, to prove credentials and access
    c = Client(cap_usd=0.05)
    print("route %s%s, credentials %s" % (c.via, " (%s)" % c.region if c.via == "bedrock-eu" else "",
                                           "present" if c.available() else "MISSING"))
    for m in ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"):
        try:
            print("%-18s %s" % (m, c.ask(m, "Answer with one word.", "Say OK.", max_tokens=5).strip() or "(empty)"))
        except Exception as e:  # noqa: BLE001
            print("%-18s FAILED %s" % (m, str(e)[:300]))
    print(c.report())
