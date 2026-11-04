#!/usr/bin/env python3
"""Write a copy of the dev answers with `loops_scored_from` set, to mimic hidden-set scoring.

    python3 eval/window_sim.py data/dev [--days 7] [--raw | --key PATH] [--out data/keys/answers_window7.json]

The hidden set (6 weeks) scores loops only from midnight IST at the start of the day 14 days before
the data ends (organiser FAQ, 4 Nov). Dev is only two weeks, so we apply the same rule with N days
(default 7): loops_scored_from = 00:00 IST of (IST date of the last message - N days). Loops whose
source is earlier are ignored on both sides by check.score. The cutoff comes from
coldstart.loops.window.scored_from, the same function the pipeline uses.

It starts from the deduplicated key by default, because the hidden key is labelled by hand and
won't repeat loops the way the dev key does. `--raw` starts from the dev key as shipped, and
`--key` from any key file.
"""
import argparse
from collections import Counter

from _common import KEYS_DIR, check, load_json, safe_write_json
import dedupe_key
from coldstart.loops.window import scored_from


def build(answers, messages, days):
    last_ts = max(m["ts"] for m in messages)
    since = scored_from(last_ts, days)
    key = dict(answers)
    key["loops_scored_from"] = since
    return key, last_ts, since


def loops_in_window(loops, messages, since):
    ts = {m["id"]: m["ts"] for m in messages}
    return [l for l in loops if min(ts.get(x, 0) for x in l["source_msgs"]) >= since]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--days", type=int, default=7)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--raw", action="store_true", help="start from the raw dev key instead of the deduped one")
    src.add_argument("--key", help="answer key file to start from")
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    _, messages, _, answers = check.load_input(args.input_dir)
    if args.key:
        answers = load_json(args.key)
    if answers is None:
        raise SystemExit("no answers/answers.json in %s" % args.input_dir)
    if not args.key and not args.raw:
        answers = dedupe_key.build(answers)
    key, last_ts, since = build(answers, messages, args.days)
    default_name = "answers_window%d%s.json" % (args.days, "_raw" if args.raw else "")
    out = args.out or str(KEYS_DIR / default_name)
    path = safe_write_json(key, out, args.input_dir)
    kept = loops_in_window(key["open_loops"], messages, since)
    print("window: last ts %d, loops_scored_from %d (midnight IST, %d days before the last day): %d of %d key loops scored, status %s"
          % (last_ts, since, args.days, len(kept), len(key["open_loops"]), dict(Counter(l["status"] for l in kept))))
    print("wrote", path)


if __name__ == "__main__":
    main()
