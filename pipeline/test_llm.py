"""Offline tests for the Claude client: routes, Bedrock request, signing and cost estimates."""
import datetime, io, json, os, pathlib, sys, unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import llm

REPLY = {"content": [{"type": "text", "text": "OK"}], "usage": {"input_tokens": 1000000, "output_tokens": 100000}}


class Signing(unittest.TestCase):
    def test_aws_get_vanilla_vector(self):
        # AWS Signature Version 4 test suite, "get-vanilla"
        h = llm.sigv4("GET", "https://example.amazonaws.com/", {}, b"", "AKIDEXAMPLE",
                      "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY", "us-east-1", "service",
                      datetime.datetime(2015, 8, 30, 12, 36, 0))
        self.assertEqual(h["authorization"], "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/"
                         "aws4_request, SignedHeaders=host;x-amz-date, Signature="
                         "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31")

    def test_session_token_is_signed(self):
        h = llm.sigv4("POST", "https://bedrock-runtime.eu-central-1.amazonaws.com/model/x/invoke", {"content-type": "application/json"},
                      b"{}", "AK", "SK", "eu-central-1", "bedrock", datetime.datetime(2026, 12, 10), token="TOK")
        self.assertEqual(h["x-amz-security-token"], "TOK")
        self.assertIn("SignedHeaders=content-type;host;x-amz-date;x-amz-security-token,", h["authorization"])


class Routes(unittest.TestCase):
    def env(self, **kw):
        keys = ("LLM_ROUTE", "BEDROCK_REGION", "ANTHROPIC_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY",
                "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK", "ANTHROPIC_WORKSPACE_ID")
        base = {k: "" for k in keys}
        base.update(kw)
        return mock.patch.dict(os.environ, base)

    def test_default_is_anthropic(self):
        with self.env(ANTHROPIC_API_KEY="k"):
            self.assertEqual(llm.route(), "anthropic")
            self.assertTrue(llm.configured())
            self.assertEqual(llm.Client(1).report()["route"], "anthropic")

    def test_unknown_route_refused(self):
        with self.env(LLM_ROUTE="bedrock-us"):
            with self.assertRaises(ValueError):
                llm.route()

    def test_bedrock_needs_aws_credentials_not_anthropic_key(self):
        with self.env(LLM_ROUTE="bedrock-eu", ANTHROPIC_API_KEY="k"):
            self.assertFalse(llm.configured())
            self.assertFalse(llm.Client(1).available())
        with self.env(LLM_ROUTE="bedrock-eu", AWS_ACCESS_KEY_ID="a", AWS_SECRET_ACCESS_KEY="s"):
            self.assertTrue(llm.Client(1).available())
        with self.env(LLM_ROUTE="bedrock-eu", AWS_BEARER_TOKEN_BEDROCK="b"):
            self.assertTrue(llm.configured())

    def test_bedrock_region_must_be_eu(self):
        with self.env(LLM_ROUTE="bedrock-eu", BEDROCK_REGION="us-east-1"):
            with self.assertRaises(ValueError):
                llm.Client(1)

    def test_bedrock_request(self):
        seen = {}

        def urlopen(req, timeout):
            seen.update(url=req.full_url, headers={k.lower(): v for k, v in req.header_items()}, body=json.loads(req.data))
            return io.BytesIO(json.dumps(REPLY).encode())
        with self.env(LLM_ROUTE="bedrock-eu", BEDROCK_REGION="eu-west-3", AWS_ACCESS_KEY_ID="AK", AWS_SECRET_ACCESS_KEY="SK"), \
                mock.patch("urllib.request.urlopen", urlopen):
            c = llm.Client(10)
            self.assertEqual(c.ask("claude-sonnet-5-5", "sys", "hello", max_tokens=50), "OK")
        self.assertEqual(seen["url"], "https://bedrock-runtime.eu-west-3.amazonaws.com/model/eu.anthropic.claude-sonnet-5-5/invoke")
        self.assertEqual(seen["body"], {"anthropic_version": "bedrock-2023-05-31", "max_tokens": 50, "system": "sys",
                                        "messages": [{"role": "user", "content": "hello"}]})
        self.assertTrue(seen["headers"]["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AK/"))
        self.assertIn("/eu-west-3/bedrock/aws4_request", seen["headers"]["authorization"])
        self.assertNotIn("x-api-key", seen["headers"])
        # 1M in at $2 + 0.1M out at $10 = $3, plus 10 % for the EU profile
        self.assertAlmostEqual(c.report()["usd"], 3.30)
        self.assertEqual(c.report()["route"], "bedrock-eu")

    def test_bedrock_bearer_key(self):
        seen = {}

        def urlopen(req, timeout):
            seen.update({k.lower(): v for k, v in req.header_items()})
            return io.BytesIO(json.dumps(REPLY).encode())
        with self.env(LLM_ROUTE="bedrock-eu", AWS_BEARER_TOKEN_BEDROCK="BK"), mock.patch("urllib.request.urlopen", urlopen):
            llm.Client(10).ask("claude-haiku-5-5", "s", "u")
        self.assertEqual(seen["authorization"], "Bearer BK")

    def test_anthropic_request_unchanged(self):
        seen = {}

        def urlopen(req, timeout):
            seen.update(url=req.full_url, headers={k.lower(): v for k, v in req.header_items()}, body=json.loads(req.data))
            return io.BytesIO(json.dumps(REPLY).encode())
        with self.env(ANTHROPIC_API_KEY="KEY"), mock.patch("urllib.request.urlopen", urlopen):
            c = llm.Client(10)
            c.ask("claude-sonnet-5-5", "s", "u")
        self.assertEqual(seen["url"], llm.API)
        self.assertEqual(seen["headers"]["x-api-key"], "KEY")
        self.assertEqual(seen["body"]["model"], "claude-sonnet-5-5")
        self.assertAlmostEqual(c.report()["usd"], 3.00)


class Cost(unittest.TestCase):
    def test_prices(self):
        self.assertAlmostEqual(llm.cost("claude-haiku-5-5", 100000, 1000), 0.0105)
        self.assertAlmostEqual(llm.cost("claude-haiku-5-5", 200000, 1000), 0.1025)   # long-prompt tier
        self.assertAlmostEqual(llm.cost("claude-opus-5-5", 1000000, 0), 4.0)
        self.assertAlmostEqual(llm.cost("claude-opus-5-5", 1000000, 0, "bedrock-eu"), 4.4)
        self.assertAlmostEqual(llm.cost("some-new-model", 1000000, 0), 4.0)          # never under-counted

    def test_cap_counts_bedrock_premium(self):
        c = llm.Client(3.2, transport=lambda p: REPLY, via="bedrock-eu")
        c.ask("claude-sonnet-5-5", "s", "u")      # $3.30 > cap
        with self.assertRaises(llm.CapReached):
            c.ask("claude-sonnet-5-5", "s", "u")


if __name__ == "__main__":
    unittest.main()
