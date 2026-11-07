#!/usr/bin/env python3
"""How long the loop requests of one scored run take, simulated from measured call times (0 requests).

    py eval/runtime_sim.py --chunks 15 25 --workers 3 5 8

Call times are the usage.jsonl rows with reasoning off (reasoning_tokens == 0), the setting we ship with.
Each simulated run draws one time per attempt from those rows and schedules the chunks like
Client.map does: a thread pool of W workers taking chunks in order. On top:
  - each attempt fails with probability p_fail (429 / 5xx / unusable reply). Half of the failures are
    fast (2 s), half cost a full call (an unusable reply comes after the whole generation). Then it backs
    off like llm_client (4, 8, 16 ... s + up to 1 s, at most 60 s) and tries again, up to
    LLM_MAX_ATTEMPTS;
  - a chunk's call time is drawn once and jittered +-25% per attempt (a long chunk stays long), and an
    attempt longer than --timeout (LLM_TIMEOUT_S, now a hard cap) is cut there and fails;
  - with probability p_hang an attempt hangs until the timeout, then counts as a failure;
  - no attempt starts after the deadline, and an attempt still running at deadline + grace is cut
    (the hard cap in llm_client). A chunk not finished by then is lost.
`--slow` multiplies every call time (a slower scored model). Reports p50 / p95 / p99 of the loop phase
and how often at least one chunk is lost. Stdlib only.
"""
import argparse
import heapq
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from coldstart import config  # noqa: E402


def call_times(path, model=None, tag_prefix="loops/"):
    """Reasoning-off call times from usage.jsonl, optionally of one model and one prompt version."""
    rows = [json.loads(x) for x in open(path, encoding="utf-8") if x.strip()]
    ts = [r["seconds"] for r in rows if r.get("seconds") and (r.get("reasoning_tokens") or 0) == 0
          and str(r.get("tag", "")).startswith(tag_prefix) and (model is None or r.get("model") == model)]
    if not ts:
        raise SystemExit("no reasoning-off %s calls%s in %s" % (tag_prefix, " of " + model if model else "", path))
    return ts


def backoff(a, rnd):
    return min(config.LLM_MAX_BACKOFF_S, config.LLM_BACKOFF_BASE_S * 2 ** (a - 1)) + rnd.uniform(0, 1)


def one_chunk(start, times, rnd, p_fail, p_hang, slow, deadline, cut, timeout):
    """(finish time or None if lost, attempts, worker free at) for a chunk a worker picks up at `start`.
    A chunk's call time is drawn once (a long chunk stays long on a retry), with +-25% jitter per attempt;
    an attempt longer than `timeout` is cut there and fails."""
    base = rnd.choice(times) * slow
    t = start
    for a in range(1, config.LLM_MAX_ATTEMPTS + 1):
        if t >= deadline:
            return None, a - 1, t
        if rnd.random() < p_hang:
            d, ok = timeout, False
        else:
            d = base * rnd.uniform(0.8, 1.25)
            ok = True
            if d > timeout:
                d, ok = timeout, False
            elif rnd.random() < p_fail:
                d = 2.0 if rnd.random() < 0.5 else d
                ok = False
        if t + d > cut:
            return None, a, cut
        t += d
        if ok:
            return t, a, t
        t = min(t + backoff(a, rnd), max(t, deadline))
    return None, config.LLM_MAX_ATTEMPTS, t


def simulate(n, workers, times, rnd, p_fail, p_hang, slow, deadline, cut, pre, timeout):
    free = [pre] * workers                      # when each worker is next free
    heapq.heapify(free)
    end, lost, attempts = pre, 0, 0
    for _ in range(n):
        s = heapq.heappop(free)
        fin, a, busy_until = one_chunk(s, times, rnd, p_fail, p_hang, slow, deadline, cut, timeout)
        attempts += a
        if fin is None:
            lost += 1
        end = max(end, busy_until)
        heapq.heappush(free, busy_until)
    return end, lost, attempts


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--usage", default=str(ROOT / "usage.jsonl"))
    ap.add_argument("--model", help="only this model's calls (default: every model in usage.jsonl)")
    ap.add_argument("--tag-prefix", default="loops/", help="only calls whose tag starts with this, e.g. loops/loops-v3/")
    ap.add_argument("--chunks", type=int, nargs="+", default=[15, 25])
    ap.add_argument("--workers", type=int, nargs="+", default=[3, 5, 8])
    ap.add_argument("--p-fail", type=float, nargs="+", default=[0.1, 0.25])
    ap.add_argument("--p-hang", type=float, default=0.02)
    ap.add_argument("--slow", type=float, nargs="+", default=[1.0, 2.0])
    ap.add_argument("--pre", type=float, default=15.0, help="seconds of rule stages before the first call")
    ap.add_argument("--deadline", type=float, default=config.LLM_DEADLINE_S)
    ap.add_argument("--grace", type=float, default=config.LLM_DEADLINE_GRACE_S)
    ap.add_argument("--timeout", type=float, default=config.LLM_TIMEOUT_S, help="one call's hard cap")
    ap.add_argument("--runs", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args(argv)
    times = call_times(args.usage, args.model, args.tag_prefix)
    st = sorted(times)
    print("%d reasoning-off loop calls: median %.0fs, p90 %.0fs, max %.0fs, sum %.0fs"
          % (len(st), pct(st, .5), pct(st, .9), st[-1], sum(st)))
    print("deadline %.0fs + grace %.0fs (hard cut at %.0fs), timeout %ds, %d attempts, rules before calls %.0fs"
          % (args.deadline, args.grace, args.deadline + args.grace, args.timeout, config.LLM_MAX_ATTEMPTS,
             args.pre))
    print("%6s %5s %6s %4s | %6s %6s %6s | %8s %9s" % ("chunks", "slow", "p_fail", "W", "p50", "p95", "p99",
                                                       "P(lost)", "mean lost"))
    for n in args.chunks:
        for slow in args.slow:
            for pf in args.p_fail:
                for w in args.workers:
                    rnd = random.Random(args.seed)
                    ends, losts = [], []
                    for _ in range(args.runs):
                        e, lost, _a = simulate(n, w, times, rnd, pf, args.p_hang, slow, args.deadline,
                                               args.deadline + args.grace, args.pre, args.timeout)
                        ends.append(e)
                        losts.append(lost)
                    pl = sum(1 for x in losts if x) / len(losts)
                    print("%6d %5.1f %6.2f %4d | %5.1fm %5.1fm %5.1fm | %7.2f%% %9.3f"
                          % (n, slow, pf, w, pct(ends, .5) / 60, pct(ends, .95) / 60, pct(ends, .99) / 60,
                             100 * pl, sum(losts) / len(losts)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
