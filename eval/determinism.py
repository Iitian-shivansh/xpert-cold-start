#!/usr/bin/env python3
"""Determinism: the same input must give a byte-identical output.json, run after run.

    py eval/determinism.py data/dev                    # 3 runs, LLM replies from the dev cache (0 requests)
    py eval/determinism.py data/dev --runs 2 --no-llm  # rules only
    py eval/determinism.py data/dev --shuffle-input    # + one run on a copy with the input lines shuffled

Each run is `python -m coldstart <input> <out>` in a subprocess with COLDSTART_DEV=1 (cached replies) and a
different PYTHONHASHSEED (1, 2, 3, ...), so anything that leans on set or dict-of-set iteration order shows up
as a byte difference. The client is cache-only here: a reply missing from the cache fails that chunk instead of
calling (it then falls back, which would show as a difference, and is reported). --shuffle-input also checks that
the output doesn't depend on the order of lines in chats.jsonl / messages.jsonl (same chunks -> same cache hits).

Printed: sha256 per run and, when they differ, which output parts differ and how many items. Ids and counts only.
"""
import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from _common import ROOT, load_json

CACHE_ONLY = ("import sys\nfrom coldstart import llm_client\n_f = llm_client.Client.from_env.__func__\n"
              "def _co(cls, start=None):\n    c = _f(cls, start=start)\n    if c is not None:\n"
              "        c.cache_only = True\n        c.cache = True\n    return c\n"
              "llm_client.Client.from_env = classmethod(_co)\n"
              "from coldstart.__main__ import main\nsys.exit(main(sys.argv[1:]))\n")


def run(input_dir, out, hashseed, no_llm):
    env = dict(os.environ, COLDSTART_DEV="1", PYTHONHASHSEED=str(hashseed), PYTHONPATH=str(ROOT))
    if no_llm:
        env["COLDSTART_LLM"] = "0"
    p = subprocess.run([sys.executable, "-c", CACHE_ONLY, str(input_dir), str(out)], env=env, cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    misses = p.stderr.count("cache miss")
    return Path(out).read_bytes(), misses, p.stderr


def shuffled_copy(input_dir, seed=1):
    rng = random.Random(seed)
    d = Path(tempfile.mkdtemp(prefix="shuffled-"))
    for name in ("chats.jsonl", "messages.jsonl"):
        lines = [l for l in (Path(input_dir) / name).read_text(encoding="utf-8").splitlines() if l.strip()]
        rng.shuffle(lines)
        (d / name).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    if (Path(input_dir) / "seed.json").exists():
        (d / "seed.json").write_bytes((Path(input_dir) / "seed.json").read_bytes())
    return d


def part_diff(a, b):
    a, b = json.loads(a), json.loads(b)
    out = {}
    for k in ("people", "organisations", "chats", "goals", "open_loops"):
        if a.get(k) != b.get(k):
            sa = {json.dumps(x, sort_keys=True) for x in a.get(k, [])}
            sb = {json.dumps(x, sort_keys=True) for x in b.get(k, [])}
            out[k] = "order only" if sa == sb else "%d items differ" % len(sa ^ sb)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--no-llm", action="store_true", help="rules only (COLDSTART_LLM=0)")
    ap.add_argument("--shuffle-input", action="store_true", help="one more run on a line-shuffled copy of the input")
    args = ap.parse_args(argv)
    work = Path(tempfile.mkdtemp(prefix="determinism-"))
    outs = []
    for i in range(args.runs):
        raw, misses, err = run(args.input_dir, work / ("run%d.json" % i), i + 1, args.no_llm)
        outs.append(("run %d (PYTHONHASHSEED=%d)" % (i + 1, i + 1), raw, misses))
    if args.shuffle_input:
        d = shuffled_copy(args.input_dir)
        raw, misses, err = run(d, work / "shuffled.json", 99, args.no_llm)
        outs.append(("shuffled input lines (PYTHONHASHSEED=99)", raw, misses))
    ref = outs[0][1]
    same = True
    for label, raw, misses in outs:
        h = hashlib.sha256(raw).hexdigest()[:16]
        tag = "identical" if raw == ref else "DIFFERS: %s" % part_diff(ref, raw)
        same &= raw == ref
        print("%-42s sha256 %s  %d bytes  cache misses %d  %s" % (label, h, len(raw), misses, tag))
    print("\n%s" % ("BYTE-IDENTICAL across all runs" if same else "NOT identical"))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
