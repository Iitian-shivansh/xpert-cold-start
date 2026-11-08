"""LLM client: the starter llm.py's contract, plus what one unattended scored run needs.

    client = Client.from_env()               # None when LLM_* are unset or COLDSTART_LLM=0
    reply = client.chat(messages, max_tokens=4000, check=json.loads)
    results = client.map(fn, items)          # thread pool, results in input order
    print(client.summary())

Like llm.py it reads LLM_BASE_URL, LLM_API_KEY and LLM_MODEL, talks to <base>/chat/completions, and
appends one line per real call to usage.jsonl (model, prompt_tokens, completion_tokens, seconds), with
a few extra fields: cost (OpenRouter reports it per call), reasoning tokens, attempts, tag. It is not a
thin call into llm.chat because that returns only the text: it hides the HTTP status and headers a
429 needs, the cost, and the finish reason.

What it adds:
  - retries with exponential backoff on 429 / 5xx / timeouts / broken replies, honouring Retry-After
    and OpenRouter's X-RateLimit-Reset. A daily-quota 429 or a 402 stops all calls instead (retrying
    a used-up quota only burns time), and so do 401/403;
  - response_format json_object and seed, sent only when the model lists them on <base>/models, and
    dropped (remembered for the run) if the endpoint rejects them anyway; so is the reasoning setting (D15). Determinism never depends
    on seed: the organisers run the code once and many providers ignore it;
  - a deadline: no call starts after LLM_DEADLINE_S from the client's start, backoff sleeps never
    cross it, and callers get DeadlineReached so they can fall back;
  - a dev-only cache (.cache/llm/, gitignored) when COLDSTART_DEV=1. A re-run with the same prompt
    costs zero requests. Only replies that pass `check` are stored;
  - with COLDSTART_DEV=1 it refuses model ids that don't end in ":free", unless COLDSTART_ALLOW_PAID=1.
    The scored run doesn't set COLDSTART_DEV, so it neither caches nor restricts.

It never prints or logs the key, and sends nothing anywhere but LLM_BASE_URL.
"""
import argparse
import hashlib
import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from . import config

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache" / "llm"


class LLMError(Exception):
    pass


class StopCalls(LLMError):
    """No more calls this run: quota used up, no credit, bad key, or the deadline passed."""


class DeadlineReached(StopCalls):
    pass


@dataclass
class Reply:
    content: str
    parsed: object = None
    usage: dict = field(default_factory=dict)
    cost: Optional[float] = None
    cached: bool = False
    attempts: int = 0
    seconds: float = 0.0
    finish_reason: Optional[str] = None


def _log(msg):
    print("llm: " + msg, file=sys.stderr)


def env_flag(name):
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


_FROM_CONFIG = object()


def reasoning_for(model):
    """The reasoning setting config gives this model: its LLM_REASONING_BY_MODEL entry (id without the
    ':free' / ':variant' suffix), else LLM_REASONING."""
    base = (model or "").split(":", 1)[0]
    if base in config.LLM_REASONING_BY_MODEL:
        return config.LLM_REASONING_BY_MODEL[base]
    return config.LLM_REASONING


class Client:
    def __init__(self, base, key, model, *, start=None, cache=False, free_only=False, usage_path="usage.jsonl",
                 cache_only=False, reasoning=_FROM_CONFIG):
        self.base = base.rstrip("/")
        self._key = key
        self.model = model
        self.reasoning = reasoning_for(model) if reasoning is _FROM_CONFIG else reasoning
        self.start = time.time() if start is None else start
        self.deadline = self.start + config.LLM_DEADLINE_S
        self.cache = cache or cache_only
        self.cache_only = cache_only         # replay cached replies only; a miss raises instead of calling
        self.usage_path = usage_path
        self._usage_warned = False
        self.openrouter = "openrouter.ai" in self.base
        if free_only and not model.endswith(":free"):
            raise LLMError("dev run refuses the paid model %r: use a ':free' id, or set COLDSTART_ALLOW_PAID=1" % model)
        self._lock = threading.Lock()
        self._stop = None                    # reason string once calls must stop
        self._caps = None                    # {"json": bool, "seed": bool}
        self.totals = {"requests": 0, "ok": 0, "cache_hits": 0, "retries": 0, "rate_limited": 0, "errors": 0,
                       "prompt_tokens": 0, "completion_tokens": 0, "reasoning_tokens": 0, "cost": 0.0,
                       "cost_known": 0, "cached_prompt_tokens": 0, "cached_completion_tokens": 0,
                       "seconds_in_calls": 0.0}

    @classmethod
    def from_env(cls, start=None):
        if os.environ.get("COLDSTART_LLM", "1").strip() == "0":
            _log("disabled (COLDSTART_LLM=0)")
            return None
        base, key, model = (os.environ.get(k, "").strip() for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"))
        if not (base and key and model):
            _log("LLM_BASE_URL / LLM_API_KEY / LLM_MODEL not all set: no LLM calls")
            return None
        dev = env_flag("COLDSTART_DEV")
        reasoning = _FROM_CONFIG
        r = os.environ.get("COLDSTART_LLM_REASONING", "").strip()
        if r:
            try:
                reasoning = json.loads(r)
            except ValueError:
                _log("ignoring COLDSTART_LLM_REASONING: not JSON")
        c = cls(base, key, model, start=start, cache=dev,
                free_only=dev and not env_flag("COLDSTART_ALLOW_PAID"), reasoning=reasoning)
        _log("model %s, reasoning %s, %d workers, deadline %ds + %ds grace"
             % (model, json.dumps(c.reasoning), config.LLM_WORKERS, config.LLM_DEADLINE_S, config.LLM_DEADLINE_GRACE_S))
        return c

    # ------------------------------------------------------------------ http
    def _request(self, path, body=None, timeout=None):
        """One HTTP call that returns or raises within `timeout` seconds of wall-clock time.

        urlopen's timeout limits each socket read, not the whole call: a server that keeps sending
        keep-alive bytes holds it open indefinitely (S7 logged 286-338 s calls under a 240 s timeout).
        So the call runs on a daemon thread, and an overrun is abandoned there and reported as a timeout;
        a daemon thread can't keep the process alive at exit."""
        timeout = timeout or config.LLM_TIMEOUT_S
        box = {}

        def go():
            try:
                box["value"] = self._request_blocking(path, body, timeout)
            except BaseException as e:      # handed to the caller below
                box["error"] = e

        th = threading.Thread(target=go, name="llm-http", daemon=True)
        th.start()
        th.join(timeout)
        if th.is_alive():
            raise TimeoutError("no complete reply within %.0fs" % timeout)
        if "error" in box:
            raise box["error"]
        return box["value"]

    def _request_blocking(self, path, body, timeout):
        req = urllib.request.Request(
            self.base + path, data=None if body is None else json.dumps(body).encode("utf-8"),
            headers={"Authorization": "Bearer " + self._key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def capabilities(self):
        """Does the model list response_format / seed on <base>/models? Unknown -> try, and drop on a 400."""
        with self._lock:
            if self._caps is not None:
                return dict(self._caps)
        caps = {"json": True, "seed": True}
        cpath = CACHE_DIR / ("caps-%s.json" % _slug(self.model))
        try:
            if self.cache and cpath.exists():
                caps = json.loads(cpath.read_text(encoding="utf-8"))
            else:
                data = self._request("/models", timeout=30).get("data") or []
                m = next((x for x in data if x.get("id") == self.model), None)
                if m is not None and m.get("supported_parameters") is not None:
                    sp = set(m["supported_parameters"])
                    caps = {"json": "response_format" in sp, "seed": "seed" in sp}
                    if self.cache:
                        _write_atomic(cpath, json.dumps(caps))
        except Exception as e:      # an endpoint without /models is fine
            _log("could not read model capabilities (%s); will try json_object and seed" % type(e).__name__)
        with self._lock:
            if self._caps is None:
                self._caps = caps
            return dict(self._caps)

    def _drop_cap(self, name):
        with self._lock:
            if self._caps is None:
                self._caps = {"json": True, "seed": True}
            if self._caps.get(name):
                self._caps[name] = False
                _log("endpoint rejected %s; sending without it from now on" % name)
                return True
        return False

    def _drop_reasoning(self):
        """The endpoint rejected the reasoning field (a provider behind the paid id that doesn't take it): send
        without it from now on rather than fail every chunk. Possible empty replies are then caught by `check`."""
        with self._lock:
            if self.reasoning is None:
                return False
            self.reasoning = None
        _log("endpoint rejected the reasoning setting; sending without it from now on")
        return True

    # ------------------------------------------------------------------ cache
    def _cache_key(self, messages, max_tokens, temperature, json_mode):
        blob = json.dumps({"model": self.model, "messages": messages, "max_tokens": max_tokens,
                           "temperature": temperature, "json": json_mode,
                           "reasoning": self.reasoning}, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------ main call
    def stopped(self):
        return self._stop

    def stop(self, reason):
        with self._lock:
            if not self._stop:
                self._stop = reason
                _log("stopping all calls: " + reason)

    def chat(self, messages, *, max_tokens=None, temperature=0, json_mode=True, check=None, tag=""):
        """One chat completion. `check(content)` parses the reply and raises ValueError when it is unusable;
        such replies are retried and never cached. Raises StopCalls or LLMError when it gives up."""
        key = self._cache_key(messages, max_tokens, temperature, json_mode)
        cpath = CACHE_DIR / (key + ".json")
        if self.cache and cpath.exists():
            try:
                hit = json.loads(cpath.read_text(encoding="utf-8"))
                parsed = check(hit["content"]) if check else None
                u = hit.get("usage") or {}
                with self._lock:
                    self.totals["cache_hits"] += 1
                    self.totals["cached_prompt_tokens"] += u.get("prompt_tokens") or 0
                    self.totals["cached_completion_tokens"] += u.get("completion_tokens") or 0
                return Reply(hit["content"], parsed, u, hit.get("cost"), cached=True,
                             finish_reason=hit.get("finish_reason"))
            except (ValueError, KeyError, OSError):
                pass                       # a stale or broken entry: call again
        if self.cache_only:
            raise LLMError("cache miss (cache-only client): " + tag)

        caps = self.capabilities()
        attempt, bad, last_err = 0, 0, None
        while attempt < config.LLM_MAX_ATTEMPTS:
            if self._stop:
                raise StopCalls(self._stop)
            now = time.time()
            if now >= self.deadline:
                self.stop("deadline (%ds) reached" % config.LLM_DEADLINE_S)
                raise DeadlineReached(self._stop)
            attempt += 1
            with self._lock:
                now_caps = dict(self._caps) if self._caps else caps      # a 400 may have dropped one
            send_json = json_mode and now_caps.get("json", True)
            send_seed = now_caps.get("seed", True)
            body = {"model": self.model, "messages": messages, "temperature": temperature}
            if max_tokens:
                body["max_tokens"] = max_tokens
            if send_json:
                body["response_format"] = {"type": "json_object"}
            if send_seed and config.LLM_SEED is not None:
                body["seed"] = config.LLM_SEED
            if self.openrouter:
                body["usage"] = {"include": True}
                if self.reasoning:
                    body["reasoning"] = self.reasoning
            timeout = max(10.0, min(config.LLM_TIMEOUT_S, self.deadline + config.LLM_DEADLINE_GRACE_S - now))
            t0 = time.time()
            with self._lock:
                self.totals["requests"] += 1
                if attempt > 1:
                    self.totals["retries"] += 1
            try:
                data = self._request("/chat/completions", body, timeout=timeout)
            except urllib.error.HTTPError as e:
                msg = _error_text(e)
                code = e.code
                if code == 429:
                    with self._lock:
                        self.totals["rate_limited"] += 1
                    wait = _rate_wait(e.headers, msg)
                    if wait is None or wait > config.LLM_MAX_BACKOFF_S * 2:
                        self.stop("rate limit that won't clear soon (%s)" % _short(msg))
                        raise StopCalls(self._stop)
                    last_err = "429 %s" % _short(msg)
                    self._sleep(max(wait, _backoff(attempt)), tag, last_err)
                    continue
                if code == 402:
                    self.stop("402 payment required (%s)" % _short(msg))
                    raise StopCalls(self._stop)
                if code in (401, 403):
                    self.stop("%d not authorised (%s)" % (code, _short(msg)))
                    raise StopCalls(self._stop)
                if code in (400, 422):
                    low = msg.lower()
                    if send_json and ("response_format" in low or "json" in low) and self._drop_cap("json"):
                        attempt -= 1
                        continue
                    if send_seed and "seed" in low and self._drop_cap("seed"):
                        attempt -= 1
                        continue
                    if body.get("reasoning") is not None and "reasoning" in low and self._drop_reasoning():
                        attempt -= 1
                        continue
                    with self._lock:
                        self.totals["errors"] += 1
                    raise LLMError("%d %s" % (code, _short(msg)))
                last_err = "%d %s" % (code, _short(msg))
                with self._lock:
                    self.totals["errors"] += 1
                self._sleep(_backoff(attempt), tag, last_err)
                continue
            except Exception as e:  # timeouts, resets, DNS, a non-JSON body
                last_err = "%s: %s" % (type(e).__name__, _short(str(e)))
                with self._lock:
                    self.totals["errors"] += 1
                self._sleep(_backoff(attempt), tag, last_err)
                continue
            dt = time.time() - t0

            # OpenRouter can answer 200 with an error object instead of choices.
            err = data.get("error") if isinstance(data, dict) else None
            choices = data.get("choices") if isinstance(data, dict) else None
            if err or not choices:
                emsg = json.dumps(err)[:200] if err else "no choices"
                ecode = (err or {}).get("code") if isinstance(err, dict) else None
                if ecode == 429:
                    with self._lock:
                        self.totals["rate_limited"] += 1
                last_err = "error in body: " + emsg
                with self._lock:
                    self.totals["errors"] += 1
                self._sleep(_backoff(attempt), tag, last_err)
                continue

            choice = choices[0]
            content = ((choice.get("message") or {}).get("content")) or ""
            finish = choice.get("finish_reason")
            usage = data.get("usage") or {}
            cost = usage.get("cost")
            self._record(usage, cost, dt, attempt, tag, finish)
            parsed = None
            if check:
                try:
                    parsed = check(content)
                except ValueError as e:
                    last_err = "unusable reply (%s, finish=%s)" % (_short(str(e)), finish)
                    with self._lock:
                        self.totals["errors"] += 1
                    bad += 1
                    if bad >= config.LLM_MAX_BAD_REPLIES:
                        break
                    self._sleep(_backoff(1), tag, last_err)
                    continue
            if self.cache:
                _write_atomic(cpath, json.dumps({"model": self.model, "content": content, "usage": usage,
                                                  "cost": cost, "finish_reason": finish}, ensure_ascii=False))
            return Reply(content, parsed, usage, cost, cached=False, attempts=attempt, seconds=dt,
                         finish_reason=finish)
        raise LLMError("gave up after %d attempts: %s" % (attempt, last_err))

    def _sleep(self, s, tag, why):
        s = min(s, config.LLM_MAX_BACKOFF_S, max(0.0, self.deadline - time.time()))
        _log("%s retry in %.0fs: %s" % (tag or "call", s, why))
        time.sleep(s)

    def _record(self, usage, cost, dt, attempt, tag, finish):
        rt = ((usage.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
        row = {"model": self.model, "prompt_tokens": usage.get("prompt_tokens"),
               "completion_tokens": usage.get("completion_tokens"), "seconds": round(dt, 2),
               "cost": cost, "reasoning_tokens": rt, "attempts": attempt, "finish_reason": finish, "tag": tag}
        with self._lock:
            t = self.totals
            t["ok"] += 1
            t["prompt_tokens"] += usage.get("prompt_tokens") or 0
            t["completion_tokens"] += usage.get("completion_tokens") or 0
            t["reasoning_tokens"] += rt
            t["seconds_in_calls"] += dt
            if cost is not None:
                t["cost"] += float(cost)
                t["cost_known"] += 1
            try:                        # a read-only cwd must not throw away a good reply
                with open(self.usage_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(row) + "\n")
            except OSError as e:
                if not self._usage_warned:
                    self._usage_warned = True
                    _log("could not write %s (%s): reply kept" % (self.usage_path, type(e).__name__))

    # ------------------------------------------------------------------ fan-out
    def map(self, fn, items, workers=None):
        """fn(item) for every item on a thread pool; results in input order (exceptions returned, not raised)."""
        items = list(items)
        if not items:
            return []

        def safe(x):
            try:
                return fn(x)
            except Exception as e:     # each caller decides what a failed item means
                return e
        with ThreadPoolExecutor(max_workers=max(1, min(workers or config.LLM_WORKERS, len(items)))) as ex:
            return list(ex.map(safe, items))

    def summary(self):
        t = dict(self.totals)
        t["model"] = self.model
        t["reasoning"] = self.reasoning
        t["seconds_in_calls"] = round(t["seconds_in_calls"], 1)
        t["cost"] = round(t["cost"], 6) if t["cost_known"] else None
        t["stopped"] = self._stop
        return t


# ---------------------------------------------------------------------- helpers
def _slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)


def _write_atomic(path, s):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp%d" % threading.get_ident())
    tmp.write_text(s, encoding="utf-8")
    os.replace(tmp, path)


def _short(s, n=160):
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[:n] + "..."


def _error_text(e):
    try:
        raw = e.read().decode("utf-8", "replace")
    except Exception:
        return str(e)
    finally:
        e.close()
    try:
        d = json.loads(raw)
        err = d.get("error") or {}
        meta = err.get("metadata") or {}
        return " ".join(str(x) for x in (err.get("message"), meta.get("raw"), meta.get("provider_name")) if x) or raw
    except ValueError:
        return raw


def _backoff(attempt):
    return min(config.LLM_MAX_BACKOFF_S, config.LLM_BACKOFF_BASE_S * (2 ** (attempt - 1))) + random.uniform(0, 1)


def _rate_wait(headers, msg):
    """Seconds to wait for a 429, or None when it is a daily quota (waiting won't help this run)."""
    low = (msg or "").lower()
    if "per-day" in low or "per day" in low or "daily" in low:
        return None
    ra = headers.get("Retry-After") if headers else None
    if ra:
        try:
            return float(ra)
        except ValueError:
            pass
    reset = headers.get("X-RateLimit-Reset") if headers else None
    if reset:
        try:
            r = float(reset)
            r = r / 1000.0 if r > 1e11 else r       # OpenRouter sends epoch milliseconds
            return max(1.0, r - time.time())
        except ValueError:
            pass
    return _backoff(2)


# ---------------------------------------------------------------------- CLI
def key_info():
    """Non-secret facts about the key from OpenRouter's /key: free-model requests left today, spend, limit."""
    c = Client.from_env()
    if c is None:
        return 1
    try:
        d = c._request("/key", timeout=30)
    except Exception as e:
        print("could not read /key: %s" % type(e).__name__)
        return 1
    d = d.get("data", d)
    keep = ("is_free_tier", "limit", "limit_remaining", "usage", "usage_daily", "free_model_daily_requests")
    print(json.dumps({k: d.get(k) for k in keep}, indent=1))
    print("model:", c.model, "| capabilities:", c.capabilities())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="LLM client checks")
    ap.add_argument("--key-info", action="store_true", help="free requests left today, spend and limit (no key shown)")
    args = ap.parse_args(argv)
    if args.key_info:
        return key_info()
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
