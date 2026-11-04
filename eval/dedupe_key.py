#!/usr/bin/env python3
"""Write a deduplicated copy of the dev answer key, for an honest loops F1.

    python3 eval/dedupe_key.py data/dev [--out data/keys/answers_dedup.json]

Why: the dev key sometimes lists the same real-world loop several times (74 rows, 63 distinct
source messages). check.score matches each predicted loop to at most one key row, so with the raw
key a perfect system still misses the duplicates and recall is capped at 63/74.

Merge rule: rows whose `source_msgs` share any message are one loop (union-find, so chains merge
too). The merged loop keeps the earliest row's fields, the union of source_msgs and closing_msgs,
and the majority status (ties -> "open", the safe side of the scorer's asymmetry).
"""
import argparse
from collections import Counter

from _common import KEYS_DIR, check, safe_write_json


def dedupe_loops(loops):
    """Return (merged_loops, groups) where groups[i] lists the original row indexes of merged_loops[i]."""
    parent = list(range(len(loops)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    owner_of_msg = {}
    for i, loop in enumerate(loops):
        for m in loop.get("source_msgs", []):
            if m in owner_of_msg:
                parent[find(i)] = find(owner_of_msg[m])
            else:
                owner_of_msg[m] = i

    groups = {}
    for i in range(len(loops)):
        groups.setdefault(find(i), []).append(i)

    merged, out_groups = [], []
    for root in sorted(groups, key=lambda r: min(groups[r])):  # stable: order of first appearance
        idx = groups[root]
        rows = [loops[i] for i in idx]
        base = dict(rows[0])
        base["source_msgs"] = sorted({m for r in rows for m in r.get("source_msgs", [])})
        base["closing_msgs"] = sorted({m for r in rows for m in (r.get("closing_msgs") or [])})
        counts = Counter(r.get("status") for r in rows)
        top = counts.most_common()
        if len(top) > 1 and top[0][1] == top[1][1]:
            base["status"] = "open"
        else:
            base["status"] = top[0][0]
        helps = [r.get("help") for r in rows if r.get("help")]
        if helps:
            base["help"] = Counter(helps).most_common(1)[0][0]
        base["dedup_rows"] = len(rows)
        merged.append(base)
        out_groups.append(idx)
    return merged, out_groups


def build(answers):
    merged, groups = dedupe_loops(answers["open_loops"])
    key = dict(answers)
    key["open_loops"] = merged
    key["dedup_info"] = {
        "rows_before": len(answers["open_loops"]),
        "loops_after": len(merged),
        "merged_groups": [g for g in groups if len(g) > 1],
    }
    return key


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--out", default=str(KEYS_DIR / "answers_dedup.json"))
    args = ap.parse_args(argv)
    _, _, _, answers = check.load_input(args.input_dir)
    if answers is None:
        raise SystemExit("no answers/answers.json in %s" % args.input_dir)
    key = build(answers)
    path = safe_write_json(key, args.out, args.input_dir)
    info = key["dedup_info"]
    st = Counter(l["status"] for l in key["open_loops"])
    print("dedupe: %d rows -> %d loops (%d merged groups), status %s -> %s"
          % (info["rows_before"], info["loops_after"], len(info["merged_groups"]),
             dict(Counter(l["status"] for l in answers["open_loops"])), dict(st)))
    print("wrote", path)


if __name__ == "__main__":
    main()
