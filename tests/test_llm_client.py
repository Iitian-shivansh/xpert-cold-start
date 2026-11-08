"""coldstart/llm_client.py against a local fake OpenAI-compatible server. No network, no key."""
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from coldstart import config, llm_client
from coldstart.llm_client import Client, DeadlineReached, LLMError, StopCalls


class Fake:
    """Scripted replies: each entry is (status, body_dict, headers) or a callable(body) -> that tuple."""

    def __init__(self):
        self.script = []
        self.bodies = []
        self.trickle_s = 0
        self.models = {"data": [{"id": "m:free", "supported_parameters": ["response_format", "seed", "temperature"]}]}
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, status, body, headers=None):
                raw = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self._send(200, fake.models)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.bodies.append(body)
                if fake.trickle_s:              # keep-alive bytes, one every 0.1 s: no socket read times out
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    try:
                        for _ in range(int(fake.trickle_s * 10)):
                            self.wfile.write(b" ")
                            self.wfile.flush()
                            time.sleep(0.1)
                        self.wfile.write(json.dumps(ok("{}")[1]).encode())
                    except OSError:
                        pass
                    return
                step = fake.script.pop(0) if fake.script else ok("{}")
                if callable(step):
                    step = step(body)
                self._send(*step)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d/v1" % self.srv.server_address[1]

    def close(self):
        self.srv.shutdown()


def ok(content, cost=None):
    usage = {"prompt_tokens": 100, "completion_tokens": 20}
    if cost is not None:
        usage["cost"] = cost
    return (200, {"choices": [{"message": {"content": content}, "finish_reason": "stop"}], "usage": usage}, {})


class Base(unittest.TestCase):
    def setUp(self):
        self.fake = Fake()
        self.tmp = tempfile.mkdtemp()
        self._saved = (llm_client.CACHE_DIR, config.LLM_BACKOFF_BASE_S, config.LLM_MAX_BACKOFF_S)
        llm_client.CACHE_DIR = Path(self.tmp) / "cache"
        config.LLM_BACKOFF_BASE_S = 0.01
        config.LLM_MAX_BACKOFF_S = 0.5
        self.usage = os.path.join(self.tmp, "usage.jsonl")

    def tearDown(self):
        self.fake.close()
        llm_client.CACHE_DIR, config.LLM_BACKOFF_BASE_S, config.LLM_MAX_BACKOFF_S = self._saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    def client(self, model="m:free", **kw):
        return Client(self.fake.base, "sk-test", model, usage_path=self.usage, **kw)

    def usage_rows(self):
        if not os.path.exists(self.usage):
            return []
        return [json.loads(l) for l in open(self.usage, encoding="utf-8")]


class Retries(Base):
    def test_429_with_retry_after_backs_off_then_succeeds(self):
        self.fake.script = [(429, {"error": {"message": "Rate limit exceeded: limit_rpm"}}, {"Retry-After": "0"}),
                            ok('{"a": 1}', cost=0.0)]
        r = self.client().chat([{"role": "user", "content": "x"}], check=json.loads)
        self.assertEqual(r.parsed, {"a": 1})
        self.assertEqual(r.attempts, 2)
        s = self.client  # noqa
        rows = self.usage_rows()
        self.assertEqual(len(rows), 1)                 # only the real reply is logged
        self.assertEqual(rows[0]["prompt_tokens"], 100)
        self.assertEqual(rows[0]["cost"], 0.0)

    def test_daily_quota_429_stops_all_calls(self):
        self.fake.script = [(429, {"error": {"message": "Rate limit exceeded: free-models-per-day"}}, {})]
        c = self.client()
        with self.assertRaises(StopCalls):
            c.chat([{"role": "user", "content": "x"}])
        n = len(self.fake.bodies)
        with self.assertRaises(StopCalls):
            c.chat([{"role": "user", "content": "y"}])
        self.assertEqual(len(self.fake.bodies), n)       # no request after the stop

    def test_5xx_and_error_in_body_are_retried(self):
        self.fake.script = [(502, {"error": {"message": "bad gateway"}}, {}),
                            (200, {"error": {"code": 500, "message": "provider error"}}, {}),
                            ok("{}")]
        r = self.client().chat([{"role": "user", "content": "x"}])
        self.assertEqual(r.attempts, 3)

    def test_gives_up_after_max_attempts(self):
        self.fake.script = [(503, {"error": {"message": "down"}}, {})] * 10
        with self.assertRaises(LLMError):
            self.client().chat([{"role": "user", "content": "x"}])
        self.assertEqual(len(self.fake.bodies), config.LLM_MAX_ATTEMPTS)

    def test_401_stops(self):
        self.fake.script = [(401, {"error": {"message": "no auth"}}, {})]
        with self.assertRaises(StopCalls):
            self.client().chat([{"role": "user", "content": "x"}])

    def test_unusable_reply_is_retried_once_then_given_up(self):
        self.fake.script = [ok("not json"), ok("still not json"), ok('{"fine": true}')]
        with self.assertRaises(LLMError):
            self.client().chat([{"role": "user", "content": "x"}], check=json.loads)
        self.assertEqual(len(self.fake.bodies), config.LLM_MAX_BAD_REPLIES)


class Capabilities(Base):
    def test_json_and_seed_sent_when_listed(self):
        self.fake.script = [ok("{}")]
        self.client().chat([{"role": "user", "content": "x"}])
        b = self.fake.bodies[0]
        self.assertEqual(b["response_format"], {"type": "json_object"})
        self.assertEqual(b["seed"], config.LLM_SEED)
        self.assertEqual(b["temperature"], 0)

    def test_not_sent_when_model_does_not_list_them(self):
        self.fake.models = {"data": [{"id": "m:free", "supported_parameters": ["temperature"]}]}
        self.fake.script = [ok("{}")]
        self.client().chat([{"role": "user", "content": "x"}])
        self.assertNotIn("response_format", self.fake.bodies[0])
        self.assertNotIn("seed", self.fake.bodies[0])

    def test_400_on_response_format_retries_without_it_and_remembers(self):
        self.fake.script = [(400, {"error": {"message": "response_format json_object is not supported"}}, {}),
                            ok("{}"), ok("{}")]
        c = self.client()
        c.chat([{"role": "user", "content": "x"}])
        c.chat([{"role": "user", "content": "y"}])
        self.assertIn("response_format", self.fake.bodies[0])
        self.assertNotIn("response_format", self.fake.bodies[1])
        self.assertNotIn("response_format", self.fake.bodies[2])

    def test_400_on_reasoning_retries_without_it_and_remembers(self):
        self.fake.script = [(400, {"error": {"message": "Unrecognized parameter: reasoning"}}, {}), ok("{}"), ok("{}")]
        c = self.client(reasoning={"enabled": False})
        c.openrouter = True                     # reasoning is an OpenRouter-only field
        c.chat([{"role": "user", "content": "x"}])
        c.chat([{"role": "user", "content": "y"}])
        self.assertIn("reasoning", self.fake.bodies[0])
        self.assertNotIn("reasoning", self.fake.bodies[1])
        self.assertNotIn("reasoning", self.fake.bodies[2])
        self.assertIsNone(c.reasoning)

    def test_other_400_is_an_error(self):
        self.fake.script = [(400, {"error": {"message": "context length exceeded"}}, {})]
        with self.assertRaises(LLMError):
            self.client().chat([{"role": "user", "content": "x"}])
        self.assertEqual(len(self.fake.bodies), 1)

    def test_openrouter_only_fields_not_sent_elsewhere(self):
        self.fake.script = [ok("{}")]
        self.client().chat([{"role": "user", "content": "x"}])
        self.assertNotIn("usage", self.fake.bodies[0])


class CacheDeadlineGuards(Base):
    def test_cache_makes_rerun_free_and_skips_bad_replies(self):
        self.fake.script = [ok("bad"), ok('{"v": 2}')]
        c = self.client(cache=True)
        msgs = [{"role": "user", "content": "x"}]
        self.assertEqual(c.chat(msgs, check=json.loads).parsed, {"v": 2})
        n = len(self.fake.bodies)
        c2 = self.client(cache=True)
        r = c2.chat(msgs, check=json.loads)
        self.assertTrue(r.cached)
        self.assertEqual(r.parsed, {"v": 2})
        self.assertEqual(len(self.fake.bodies), n)
        self.assertEqual(c2.summary()["requests"], 0)
        self.assertEqual(c2.summary()["cached_prompt_tokens"], 100)

    def test_no_cache_by_default(self):
        self.fake.script = [ok("{}"), ok("{}")]
        msgs = [{"role": "user", "content": "x"}]
        self.client().chat(msgs)
        self.client().chat(msgs)
        self.assertEqual(len(self.fake.bodies), 2)

    def test_deadline_stops_before_calling(self):
        c = self.client(start=time.time() - config.LLM_DEADLINE_S - 1)
        with self.assertRaises(DeadlineReached):
            c.chat([{"role": "user", "content": "x"}])
        self.assertEqual(self.fake.bodies, [])

    def test_trickling_reply_is_cut_at_the_timeout(self):
        # urlopen's timeout is per socket read; a server sending keep-alive bytes must still be cut off
        self.fake.trickle_s = 4
        t0 = time.time()
        with self.assertRaises(TimeoutError):
            self.client()._request("/chat/completions", {"model": "m:free"}, timeout=1)
        self.assertLess(time.time() - t0, 2.0)

    def test_free_only_refuses_paid_ids(self):
        with self.assertRaises(LLMError):
            self.client(model="vendor/model", free_only=True)
        self.client(model="vendor/model:free", free_only=True)

    def test_from_env_none_without_vars_or_when_disabled(self):
        saved = {k: os.environ.pop(k, None) for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "COLDSTART_LLM")}
        try:
            self.assertIsNone(Client.from_env())
            os.environ.update(LLM_BASE_URL=self.fake.base, LLM_API_KEY="k", LLM_MODEL="m:free", COLDSTART_LLM="0")
            self.assertIsNone(Client.from_env())
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v

    def test_reasoning_comes_from_config_by_model_id(self):
        saved = (dict(config.LLM_REASONING_BY_MODEL), config.LLM_REASONING)
        try:
            config.LLM_REASONING_BY_MODEL.clear()
            config.LLM_REASONING_BY_MODEL["vendor/thinker"] = {"enabled": False}
            config.LLM_REASONING = {"effort": "low"}
            self.assertEqual(self.client(model="vendor/thinker:free").reasoning, {"enabled": False})
            self.assertEqual(self.client(model="vendor/thinker").reasoning, {"enabled": False})
            self.assertEqual(self.client(model="vendor/other").reasoning, {"effort": "low"})
            self.assertIsNone(self.client(model="vendor/thinker", reasoning=None).reasoning)
        finally:
            config.LLM_REASONING_BY_MODEL.clear()
            config.LLM_REASONING_BY_MODEL.update(saved[0])
            config.LLM_REASONING = saved[1]

    def test_scored_model_has_reasoning_without_env(self):
        # the scored run sets only LLM_*; the model we name must get its setting from config alone
        keys = ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "COLDSTART_LLM", "COLDSTART_LLM_REASONING", "COLDSTART_DEV")
        saved = {k: os.environ.pop(k, None) for k in keys}
        try:
            os.environ.update(LLM_BASE_URL=self.fake.base, LLM_API_KEY="k",
                              LLM_MODEL="nvidia/nemotron-3-ultra-550b-a55b")
            self.assertEqual(Client.from_env().reasoning, {"enabled": False})
            os.environ["COLDSTART_LLM_REASONING"] = '{"effort": "high"}'
            self.assertEqual(Client.from_env().reasoning, {"effort": "high"})
        finally:
            for k, v in saved.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v

    def test_map_keeps_input_order_and_returns_exceptions(self):
        c = self.client()

        def f(i):
            time.sleep(0.02 * (5 - i))
            if i == 2:
                raise ValueError("boom")
            return i
        res = c.map(f, range(5), workers=5)
        self.assertEqual([r if not isinstance(r, Exception) else "E" for r in res], [0, 1, "E", 3, 4])

    def test_unwritable_usage_file_keeps_the_reply(self):
        self.fake.script = [ok('{"a": 1}')]
        c = Client(self.fake.base, "sk-test", "m:free", usage_path=os.path.join(self.usage, "no", "such", "dir.jsonl"))
        self.assertEqual(c.chat([{"role": "user", "content": "x"}]).content, '{"a": 1}')

    def test_key_never_in_usage_or_cache(self):
        self.fake.script = [ok("{}")]
        c = self.client(cache=True)
        c.chat([{"role": "user", "content": "x"}])
        blob = open(self.usage, encoding="utf-8").read()
        for p in llm_client.CACHE_DIR.glob("*"):
            blob += p.read_text(encoding="utf-8")
        self.assertNotIn("sk-test", blob)


if __name__ == "__main__":
    unittest.main()
