#!/usr/bin/env python3
"""Failure injection: run the real CLI against a fake OpenAI-style endpoint that misbehaves on purpose.

    py eval/inject.py data/dev                       # every mode, short timings (deadline 40 s), ~2-3 min
    py eval/inject.py data/dev --modes hang,402      # some modes
    py eval/inject.py data/dev --modes hang --real-timing   # config's own timings: shows the real end time
    options: --key PATH (answers to score against; default data/keys/answers_dedup.json for dev)

Each mode starts a local server (127.0.0.1, random port), then runs `python -m coldstart <input> <out>` in a
subprocess with LLM_BASE_URL pointing at it, from a scratch working directory (so usage.jsonl and the dev cache
are never touched; COLDSTART_DEV is not set, as in the scored run). Nothing leaves this machine.

Modes:
  hang         accepts the request and never answers
  drip         sends headers, then one byte every 2 s forever (a per-read timeout would never fire)
  500          HTTP 500 every time
  html         HTTP 200 with a non-JSON body
  garbage      HTTP 200, a reply whose content is not JSON
  truncated    HTTP 200, finish_reason "length", JSON cut in the middle
  fake_ids     valid JSON, but every loop / goal points at ids that don't exist or weren't shown
  empty_body   HTTP 200 with {"error": {...}} and no choices
  429          rate-limited, Retry-After 3 s, every time
  429_daily    a daily-quota 429 (the client should stop at once)
  402 / 401    payment required / not authorised (stop at once)
  partial      half the chunks (by a hash of the prompt) get a 500, the others a valid reply that opens a loop
               on every marked line: shows the fallback filling in only what failed

Printed per mode: valid (check.validate), wall time, requests the server saw, loops (and how many came from the
fallback), goals, and loops-found / closed / goals F1 from check.score. Ids and counts only.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from _common import ROOT, check, load_json

MODES = ("hang", "drip", "500", "html", "garbage", "truncated", "fake_ids", "empty_body", "429", "429_daily",
         "402", "401", "partial")
SHORT = {"LLM_DEADLINE_S": 40, "LLM_DEADLINE_GRACE_S": 10, "LLM_TIMEOUT_S": 8, "LLM_BACKOFF_BASE_S": 0.5,
         "LLM_MAX_BACKOFF_S": 4.0}


def _completion(content, finish="stop"):
    return {"id": "fake", "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                                       "finish_reason": finish}],
            "usage": {"prompt_tokens": 1000, "completion_tokens": 100}}


def _is_goals(body):
    last = (body.get("messages") or [{}])[-1].get("content") or ""
    return bool(re.search(r"\bK\d\d\b", last)) and "goal" in json.dumps(body.get("messages", [])[:1]).lower()


def _marked(body):
    last = (body.get("messages") or [{}])[-1].get("content") or ""
    return re.findall(r"^\*([A-Za-z]*\d+)\|", last, flags=re.M)


class Fake(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, mode):
        super().__init__(("127.0.0.1", 0), Handler)
        self.mode, self.requests, self.stop_event = mode, 0, threading.Event()
        self.lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, code, obj, headers=None):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.endswith("/models"):
            return self._json(200, {"data": [{"id": "fake/model", "supported_parameters": ["response_format", "seed"]}]})
        return self._json(404, {"error": {"message": "no such path"}})

    def do_POST(self):
        srv = self.server
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        with srv.lock:
            srv.requests += 1
        mode = srv.mode
        try:
            if mode == "hang":
                srv.stop_event.wait(3600)
                return
            if mode == "drip":
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                while not srv.stop_event.wait(2):
                    self.wfile.write(b" ")
                    self.wfile.flush()
                return
            if mode == "500":
                return self._json(500, {"error": {"message": "upstream exploded"}})
            if mode == "html":
                raw = b"<html><body>Bad gateway</body></html>"
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            if mode == "garbage":
                return self._json(200, _completion("Sure! Here are the loops you asked for: none, really."))
            if mode == "truncated":
                return self._json(200, _completion('{"loops": [{"source_msg": "M0', finish="length"))
            if mode == "empty_body":
                return self._json(200, {"error": {"message": "provider returned error", "code": 502}})
            if mode == "429":
                return self._json(429, {"error": {"message": "rate limited upstream"}}, {"Retry-After": "3"})
            if mode == "429_daily":
                return self._json(429, {"error": {"message": "Rate limit exceeded: free-models-per-day"}})
            if mode == "402":
                return self._json(402, {"error": {"message": "Insufficient credits"}})
            if mode == "401":
                return self._json(401, {"error": {"message": "No auth credentials found"}})
            if mode == "fake_ids":
                if _is_goals(body):
                    out = {"goals": [{"clusters": ["K01"], "title": "Made up", "area": "work", "type": "milestone",
                                      "horizon": "3mo", "evidence": ["M9999999", "X1"], "confidence": 0.9}]}
                else:
                    out = {"loops": [{"source_msg": "M9999999", "type": "commitment", "owner": "ME", "title": "Made up",
                                      "status": "done", "closed_by": "M9999998", "status_conf": 0.99},
                                     {"source_msg": "M9999997", "type": "question", "owner": "P99999",
                                      "title": "Also made up", "status": "open"}]}
                return self._json(200, _completion(json.dumps(out)))
            if mode == "partial":
                h = int(hashlib.sha256(json.dumps(body.get("messages"), sort_keys=True).encode()).hexdigest(), 16)
                if _is_goals(body) or h % 2:
                    return self._json(500, {"error": {"message": "flaky"}})
                loops = [{"source_msg": i, "type": "commitment", "owner": "ME", "title": "Loop on " + i,
                          "status": "open", "help": "leave"} for i in _marked(body)]
                return self._json(200, _completion(json.dumps({"loops": loops})))
            return self._json(500, {"error": {"message": "unknown mode"}})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return


def run_mode(mode, input_dir, key, real_timing=False, model="fake/model"):
    srv = Fake(mode)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    work = Path(tempfile.mkdtemp(prefix="inject-"))
    out_path = work / "out.json"
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LLM_", "COLDSTART_"))}
    env.update(LLM_BASE_URL="http://127.0.0.1:%d/api/v1" % srv.server_address[1], LLM_API_KEY="fake-key",
               LLM_MODEL=model, PYTHONPATH=str(ROOT))
    over = {} if real_timing else SHORT
    code = ("import sys; from coldstart import config\n"
            + "".join("config.%s = %r\n" % kv for kv in over.items())
            + "from coldstart.__main__ import main\nsys.exit(main(sys.argv[1:]))\n")
    t0 = time.time()
    p = subprocess.run([sys.executable, "-c", code, str(Path(input_dir).resolve()), str(out_path)], cwd=str(work),
                       env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    dt = time.time() - t0
    srv.stop_event.set()
    srv.shutdown()
    srv.server_close()
    row = {"mode": mode, "exit": p.returncode, "seconds": round(dt, 1), "requests": srv.requests}
    try:
        out = load_json(out_path)
    except Exception as e:
        row.update(valid=False, error="no output: %s" % type(e).__name__)
        return row, p.stderr
    chats, messages, seed, _ = check.load_input(input_dir)
    errs = check.validate(out, chats, messages)
    fb = re.search(r"fallback: (\d+) chunks -> (\d+) rule loops", p.stderr)
    row.update(valid=not errs, loops=len(out["open_loops"]), fallback_loops=int(fb.group(2)) if fb else 0,
               goals=len(out["goals"]), goals_fallback="goals: fallback" in p.stderr or "from the rules instead" in p.stderr,
               done=sum(l["status"] != "open" for l in out["open_loops"]),
               acting=sum(((l.get("help") or {}).get("action") in ("assist", "remind")) for l in out["open_loops"]))
    if key:
        ans = key if isinstance(key, dict) else load_json(key)
        s = check.score(out, ans, seed, messages)
        row.update(found=s.get("loops_found"), closed=s.get("loops_closed"), goals_f1=s.get("goals"))
    return row, p.stderr


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--real-timing", action="store_true", help="keep config's deadline, timeouts and backoff")
    ap.add_argument("--key", help="answers to score against (default: dev dedup key for data/dev, else the input's)")
    ap.add_argument("--stderr", action="store_true", help="print each run's last stderr lines")
    args = ap.parse_args(argv)
    key = args.key
    if key is None and (Path(args.input_dir) / "answers" / "answers.json").exists():
        # the dedup key built from this input's own answers, not data/keys/ (evaluate.py rewrites that for any input)
        import dedupe_key
        key = dedupe_key.build(load_json(Path(args.input_dir) / "answers" / "answers.json"))
        silver = ROOT / "data" / "silver" / "goals.json"
        if not key.get("goals") and Path(args.input_dir).resolve() == (ROOT / "data" / "dev").resolve() and silver.exists():
            import goal_labels                    # the dev key has no goals: score them on the silver ones, as evaluate.py does
            key["goals"] = goal_labels.load_silver(check.load_input(args.input_dir)[1])
    timing = "config timings" if args.real_timing else "short timings %s" % SHORT
    print("input %s, %s; scored against %s" % (args.input_dir, timing, "its dedup key" if isinstance(key, dict) else key or "nothing"))
    hdr = ("mode", "valid", "exit", "seconds", "requests", "loops", "fallback_loops", "done", "acting", "goals",
           "goals_fallback", "found", "closed", "goals_f1")
    print(" | ".join(hdr))
    bad = 0
    for mode in [m.strip() for m in args.modes.split(",") if m.strip()]:
        if mode not in MODES:
            print("unknown mode %s" % mode)
            continue
        row, err = run_mode(mode, args.input_dir, key, args.real_timing)
        bad += not row.get("valid")
        print(" | ".join(("%.3f" % row[h]) if isinstance(row.get(h), float) and h not in ("seconds",) else str(row.get(h, "-"))
                         for h in hdr), flush=True)
        if args.stderr or not row.get("valid"):
            print("    " + "\n    ".join([l for l in err.splitlines() if l.startswith(("llm:", "loops:", "goals:", "coldstart:"))][-8:]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
