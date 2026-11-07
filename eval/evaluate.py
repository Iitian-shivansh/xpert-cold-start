#!/usr/bin/env python3
"""Score an output three ways, with diagnostics, using the official check.score.

    python3 eval/evaluate.py data/dev                 # runs `python3 -m coldstart` first, then scores
    python3 eval/evaluate.py data/dev out.json        # scores an existing output
    options: --days 7  --tag NAME  --reports DIR  --context 3
             --loop-chats C01,C05  --max-chunks N  --no-llm   (loop extraction subsets, see below)
             --goals-silver PATH | --no-goals-silver           (goals, see below)

Pipeline runs here set COLDSTART_DEV=1: LLM replies are cached in .cache/llm/ (a re-run with the same
prompt costs no requests) and only ':free' model ids are allowed. --loop-chats sends only those chats to
the LLM and adds a "sub" view: the dedup key's loops in those chats only, so a subset run has a fair score.

Views (same output, three answer keys):
  raw      the dev key as shipped (74 loop rows, some duplicated)
  dedup    duplicates merged (eval/dedupe_key.py): an honest loops F1
  winN     dedup key + loops_scored_from = 00:00 IST, N days before the last day (eval/window_sim.py): mimics hidden
           scoring, whose key is hand-labelled and so has no dev-style duplicates

Goals: the dev key has none, so when the key has no goals and the input is data/dev, the hand-written silver
goals in data/silver/goals.json (eval/goal_labels.py) are put into every view's key and scored by check.score's
own rule (same area + >= 1 shared evidence id, F1). The goals row is then marked "silver".

Printed: the part scores per view, loops precision/recall, status confusion on matched loops,
a circle confusion matrix, chat-tie accuracy by kind, and the org pairings with Jaccard.
The terminal shows ids and counts only. Full dumps, including FP/FN loops with surrounding
messages, go to data/reports/<tag>/ (gitignored). Nothing is written inside the input folder.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from _common import REPORTS_DIR, KEYS_DIR, ROOT, check, load_json, safe_write_json, safe_write_text
import dedupe_key
import goal_labels
import window_sim

PART_LABELS = [
    ("circles", "Circles"),
    ("organisations", "Organisations"),
    ("chats", "Chats"),
    ("goals", "Goals"),
    ("loops_found", "Loops found"),
    ("loops_closed", "Loops closed right"),
    ("help", "Where to help"),
]


# ------------------------------------------------------------------ running

def run_pipeline(input_dir, out_path, extra_env=None):
    """Run `python -m coldstart` the same way run.sh does (repo root on PYTHONPATH), in dev mode."""
    env = dict(os.environ)
    env["COLDSTART_DEV"] = "1"
    env.update(extra_env or {})
    env["PYTHONPATH"] = str(ROOT) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    proc = subprocess.run([sys.executable, "-m", "coldstart", str(input_dir), str(out_path)], env=env)
    dt = time.time() - t0
    if proc.returncode != 0:
        raise SystemExit("coldstart exited with code %d" % proc.returncode)
    return dt


# ------------------------------------------------------------------ loops

def window_filter(out_loops, ans_loops, since, ts):
    """Exactly the filter check.score applies when loops_scored_from is set."""
    if since is None:
        return list(out_loops), list(ans_loops)
    return ([l for l in out_loops if ts.get(l.get("source_msg"), 0) >= since],
            [a for a in ans_loops if min(ts.get(x, 0) for x in a["source_msgs"]) >= since])


def match_loops(out_loops, ans_loops):
    """Greedy 1:1 matching in output order, the same rule as check.score.

    We need the pairs themselves (check.score only returns F1), so this mirrors its loop. The
    caller cross-checks the implied F1 against check.score's, so any drift is caught.
    """
    pairs, used = [], set()
    for i, l in enumerate(out_loops):
        for j, a in enumerate(ans_loops):
            if j not in used and l.get("source_msg") in a["source_msgs"]:
                used.add(j)
                pairs.append((i, j))
                break
    return pairs


def loop_stats(out, key, messages, official):
    ts = {m["id"]: m["ts"] for m in messages}
    out_l, ans_l = window_filter(out["open_loops"], key["open_loops"], key.get("loops_scored_from"), ts)
    pairs = match_loops(out_l, ans_l)
    n_pred, n_ans, n_match = len(out_l), len(ans_l), len(pairs)
    p = n_match / n_pred if n_pred else 0.0
    r = n_match / n_ans if n_ans else 0.0
    f1 = check.f1(n_match, n_pred, n_ans) if n_ans else None
    if f1 is not None and official is not None and abs(f1 - official) > 1e-9:
        print("WARNING: loop matching here (F1 %.4f) disagrees with check.score (%.4f)" % (f1, official), file=sys.stderr)
    status_cm = Counter()
    for i, j in pairs:
        status_cm[(ans_l[j]["status"], out_l[i].get("status"))] += 1
    matched_out = {i for i, _ in pairs}
    matched_ans = {j for _, j in pairs}
    return {
        "n_pred": n_pred, "n_key": n_ans, "n_matched": n_match,
        "precision": p, "recall": r, "f1": f1,
        "recall_ceiling": (len(_distinct_loops(ans_l)) / n_ans) if n_ans else None,
        "key_status": dict(Counter(a["status"] for a in ans_l)),
        "status_confusion": {"%s->%s" % k: v for k, v in sorted(status_cm.items())},
        "fp": [out_l[i] for i in range(n_pred) if i not in matched_out],
        "fn": [ans_l[j] for j in range(n_ans) if j not in matched_ans],
    }


def _distinct_loops(ans_loops):
    merged, _ = dedupe_key.dedupe_loops(ans_loops)
    return merged


# ------------------------------------------------------------------ circles / chats / orgs

def circle_confusion(out, answers, seed):
    seeded = set((seed.get("circles") or {}).keys())
    pred = {p["id"]: p.get("circle") for p in out["people"]}
    cm = Counter()
    errors = []
    for p in answers["people"]:
        if p["id"] in seeded:
            continue
        got = pred.get(p["id"]) or "(missing)"
        cm[(p["circle"], got)] += 1
        if got != p["circle"]:
            errors.append({"id": p["id"], "true": p["circle"], "pred": got})
    return cm, errors


def print_matrix(cm, title):
    rows = sorted({t for t, _ in cm})
    cols = sorted({p for _, p in cm} | set(rows))
    w = 6
    head = "%-12s" % "true \\ pred" + "".join("%*s" % (w, c[:w - 1]) for c in cols) + "%*s" % (w + 1, "n") + "%*s" % (w + 1, "acc")
    print(title)
    print("  " + head)
    for t in rows:
        n = sum(cm[(t, c)] for c in cols)
        line = "%-12s" % t[:12] + "".join("%*s" % (w, cm[(t, c)] or ".") for c in cols)
        print("  " + line + "%*d" % (w + 1, n) + "%*.2f" % (w + 1, cm[(t, t)] / n if n else 0))
    total = sum(cm.values())
    right = sum(v for (t, p), v in cm.items() if t == p)
    print("  accuracy %d/%d = %.2f" % (right, total, right / total if total else 0))


def chat_breakdown(out, answers, org_match):
    tie_out = {c["chat_id"]: c for c in out["chats"]}
    res = {"person": [0, 0], "organisation": [0, 0]}
    wrong = []
    for c in answers["chats"]:
        mine = tie_out.get(c["chat_id"], {})
        if "person" in c:
            kind, ok = "person", mine.get("person") == c["person"]
            truth = c["person"]
        else:
            kind = "organisation"
            ok = mine.get("organisation") is not None and org_match.get(c["organisation"], (None,))[0] == mine.get("organisation")
            truth = c["organisation"]
        res[kind][1] += 1
        res[kind][0] += ok
        if not ok:
            wrong.append({"chat_id": c["chat_id"], "kind": kind, "true": truth,
                          "pred": mine.get("person") or mine.get("organisation")})
    return res, wrong


def org_pairings(out, answers):
    matched, n_ours, n_yours = check.match_orgs(out, answers)  # "ours" = answer key, "yours" = output
    key_m = {o["id"]: check.org_members(o["id"], answers["chats"], answers["people"]) for o in answers["organisations"]}
    out_m = {o["id"]: check.org_members(o["id"], out["chats"], out["people"]) for o in out["organisations"]}
    rows = []
    for o in answers["organisations"]:
        km = key_m[o["id"]]
        y, j = matched.get(o["id"], (None, 0.0))
        om = out_m.get(y, set())
        rows.append({
            "key_org": o["id"], "key_type": o.get("type"), "key_size": len(km),
            "key_chats": sum(1 for x in km if x.startswith("c:")), "key_people": sum(1 for x in km if x.startswith("p:")),
            "out_org": y, "out_size": len(om), "jaccard": j,
            "shared": sorted(km & om), "key_only": sorted(km - om), "out_only": sorted(om - km),
        })
    paired_out = {v[0] for v in matched.values()}
    unpaired_out = [o for o in out_m if o not in paired_out]
    score = sum(v[1] for v in matched.values()) / max(n_ours, n_yours) if n_ours else 0.0
    return rows, unpaired_out, n_ours, n_yours, score


def print_goal_table_ids(out, key, pairs, out_idx, key_idx):
    """Ids and areas only (the terminal convention here); goal_labels.py score prints titles."""
    by_key = {j: i for i, j in pairs}
    for j in key_idx:
        a, i = key["goals"][j], by_key.get(j)
        if i is None:
            print("  key #%d %-11s miss" % (j, a["area"]))
        else:
            print("  key #%d %-11s <- ours #%d, shared %s" % (
                j, a["area"], i, " ".join(sorted(set(out["goals"][i]["evidence"]) & set(a["evidence"])))))
    extra = [i for i in out_idx if i not in {i for i, _ in pairs}]
    if extra:
        print("  ours unmatched: %s" % " ".join("#%d %s" % (i, out["goals"][i].get("area")) for i in extra))


# ------------------------------------------------------------------ dumps

def context_index(messages):
    by_chat = defaultdict(list)
    for m in messages:
        by_chat[m["chat_id"]].append(m)
    pos = {}
    for cid, ms in by_chat.items():
        ms.sort(key=lambda m: (m["ts"], m["id"]))
        for i, m in enumerate(ms):
            pos[m["id"]] = (cid, i)
    return by_chat, pos


def with_context(msg_ids, by_chat, pos, k):
    lines = []
    for mid in msg_ids:
        if mid not in pos:
            continue
        cid, i = pos[mid]
        ms = by_chat[cid]
        for m in ms[max(0, i - k): i + k + 1]:
            lines.append({"mark": ">>" if m["id"] == mid else "  ", "id": m["id"], "ts": m["ts"],
                          "sender": m.get("sender_id"), "kind": m.get("kind"), "body": m.get("body")})
    return lines


def dump_loops(stats, view, rdir, by_chat, pos, k, input_dir):
    fp_lines = []
    for l in stats["fp"]:
        rec = dict(l)
        rec["context"] = with_context([l.get("source_msg")], by_chat, pos, k)
        fp_lines.append(json.dumps(rec, ensure_ascii=False))
    fn_lines = []
    for a in stats["fn"]:
        rec = dict(a)
        rec["context"] = with_context(a["source_msgs"][:1], by_chat, pos, k)
        fn_lines.append(json.dumps(rec, ensure_ascii=False))
    safe_write_text("\n".join(fp_lines) + ("\n" if fp_lines else ""), rdir / ("loops_%s_fp.jsonl" % view), input_dir)
    safe_write_text("\n".join(fn_lines) + ("\n" if fn_lines else ""), rdir / ("loops_%s_fn.jsonl" % view), input_dir)


# ------------------------------------------------------------------ main

def fmt_part(score, pts):
    if score is None:
        return "%13s" % "n/a"
    return "%5.1f (%.2f)" % (score * pts, score)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input_dir")
    ap.add_argument("output", nargs="?", help="output.json to score (default: run coldstart into the reports dir)")
    ap.add_argument("--days", type=int, default=7, help="window for the window-sim view (default 7)")
    ap.add_argument("--tag", default="latest", help="reports subfolder name (default: latest)")
    ap.add_argument("--reports", default=str(REPORTS_DIR))
    ap.add_argument("--context", type=int, default=3, help="messages of context around FP/FN loops in dumps")
    ap.add_argument("--loop-chats", help="send only these chats (comma-separated ids) to the LLM; adds the 'sub' view")
    ap.add_argument("--max-chunks", type=int, help="send only the first N loop chunks to the LLM")
    ap.add_argument("--no-llm", action="store_true", help="make no LLM calls (COLDSTART_LLM=0)")
    ap.add_argument("--goals-silver", help="silver goals file to score goals against when the key has none "
                                           "(default: data/silver/goals.json, for data/dev only)")
    ap.add_argument("--no-goals-silver", action="store_true", help="never use silver goals")
    args = ap.parse_args(argv)
    extra_env = {}
    sub_chats = None
    if args.loop_chats:
        sub_chats = {x.strip() for x in args.loop_chats.split(",") if x.strip()}
        extra_env["COLDSTART_LOOP_CHATS"] = ",".join(sorted(sub_chats))
    if args.max_chunks:
        extra_env["COLDSTART_LOOP_MAX_CHUNKS"] = str(args.max_chunks)
    if args.no_llm:
        extra_env["COLDSTART_LLM"] = "0"

    input_dir = Path(args.input_dir)
    rdir = Path(args.reports) / args.tag
    chats, messages, seed, answers = check.load_input(input_dir)
    if answers is None:
        raise SystemExit("no answers/answers.json in %s: nothing to evaluate against" % input_dir)

    if args.output:
        out_path, runtime = Path(args.output), None
    else:
        out_path = rdir / "out.json"
        if out_path.resolve() == input_dir.resolve() or input_dir.resolve() in out_path.resolve().parents:
            raise SystemExit("refusing to write output inside the input folder")
        runtime = run_pipeline(input_dir, out_path, extra_env)
    out = load_json(out_path)

    errs = check.validate(out, chats, messages)
    if errs:
        print("The output has %d problem(s):" % len(errs))
        for e in errs[:30]:
            print("  -", e)
        return 1

    # The three keys. Saved under data/keys/ so they can be inspected or reused with --key.
    wtag = "win%d" % args.days
    dedup = dedupe_key.build(answers)
    keys = {
        "raw": answers,
        "dedup": dedup,
        wtag: window_sim.build(dedup, messages, args.days)[0],
    }
    silver_goals = None
    if not answers.get("goals") and not args.no_goals_silver:
        gpath = Path(args.goals_silver) if args.goals_silver else goal_labels.SILVER
        is_dev = input_dir.resolve() == (ROOT / "data" / "dev").resolve()
        if gpath.exists() and (args.goals_silver or is_dev):
            silver_goals = goal_labels.load_silver(messages, gpath)
            keys = {v: goal_labels.with_goals(k, silver_goals) for v, k in keys.items()}
    if sub_chats:
        keys["sub"] = {**dedup, "open_loops": [l for l in dedup["open_loops"] if l["chat_id"] in sub_chats]}
    safe_write_json(keys["dedup"], KEYS_DIR / "answers_dedup.json", input_dir)
    safe_write_json(keys[wtag], KEYS_DIR / ("answers_window%d.json" % args.days), input_dir)

    scores, lstats = {}, {}
    for view, key in keys.items():
        scores[view] = check.score(out, key, seed, messages)
        lstats[view] = loop_stats(out, key, messages, scores[view]["loops_found"])

    # ---- part table
    views = list(keys)
    print("Output: %s%s" % (out_path, "" if runtime is None else "  (pipeline ran in %.1fs)" % runtime))
    print("%d people, %d orgs, %d chat ties, %d goals, %d loops\n" % (
        len(out["people"]), len(out["organisations"]), len(out["chats"]), len(out["goals"]), len(out["open_loops"])))
    print("%-20s%5s" % ("Part", "pts") + "".join("%15s" % v for v in views))
    totals = {v: [0.0, 0] for v in views}
    for part, label in PART_LABELS:
        pts = check.POINTS[part]
        if part == "goals" and silver_goals is not None:
            label = "Goals (silver)"
        print("%-20s%5d" % (label, pts) + "".join("%15s" % fmt_part(scores[v][part], pts) for v in views))
        for v in views:
            if scores[v][part] is not None:
                totals[v][0] += scores[v][part] * pts
                totals[v][1] += pts
    print("%-25s" % "Total (labelled parts)" + "".join("%15s" % ("%.1f / %d" % tuple(totals[v])) for v in views))

    # ---- goals detail (same for every view: the goals key doesn't depend on the loop window)
    gkey = keys["dedup"]
    if gkey.get("goals"):
        gf1, gpairs, gout, gkeyi = goal_labels.goal_report(out, gkey, seed, messages)
        print("\nGoals vs %s: %d ours scored, %d in key, %d matched (titles: py eval/goal_labels.py score)" % (
            "silver goals" if silver_goals is not None else "the key", len(gout), len(gkeyi), len(gpairs)))
        print_goal_table_ids(out, gkey, gpairs, gout, gkeyi)

    # ---- loops detail
    print("\nLoops (after window filter)")
    print("  %-8s%7s%7s%9s%8s%8s%8s%10s   key status" % ("view", "pred", "key", "matched", "P", "R", "F1", "R-ceil"))
    for v in views:
        s = lstats[v]
        print("  %-8s%7d%7d%9d%8.2f%8.2f%8s%10s   %s" % (
            v, s["n_pred"], s["n_key"], s["n_matched"], s["precision"], s["recall"],
            "-" if s["f1"] is None else "%.2f" % s["f1"],
            "-" if s["recall_ceiling"] is None else "%.2f" % s["recall_ceiling"],
            s["key_status"]))
    print("  (R-ceil = best recall reachable when each source message is predicted once; < 1 means the key has duplicates)")
    for v in views:
        if lstats[v]["status_confusion"]:
            print("  status on matched [%s] true->pred: %s" % (v, lstats[v]["status_confusion"]))

    # ---- circles
    cm, circle_errors = circle_confusion(out, answers, seed)
    print()
    print_matrix(cm, "Circles: confusion on scored people (seeded excluded)")

    # ---- chats
    org_match = check.match_orgs(out, answers)[0]
    chat_res, chat_wrong = chat_breakdown(out, answers, org_match)
    print("\nChats: person ties %d/%d, org ties %d/%d" % (
        chat_res["person"][0], chat_res["person"][1], chat_res["organisation"][0], chat_res["organisation"][1]))

    # ---- orgs
    rows, unpaired, n_key, n_out, oscore = org_pairings(out, answers)
    print("\nOrganisations: %d in key, %d in output, score = sum(J) / max(%d, %d) = %.3f" % (n_key, n_out, n_key, n_out, oscore))
    print("  %-22s%-11s%12s   %-22s%6s%8s" % ("key org", "type", "chats+ppl", "paired output org", "size", "J"))
    for r in sorted(rows, key=lambda r: -r["key_size"]):
        print("  %-22s%-11s%12s   %-22s%6s%8.2f" % (
            r["key_org"][:21], (r["key_type"] or "")[:10], "%d+%d" % (r["key_chats"], r["key_people"]),
            (r["out_org"] or "-")[:21], r["out_size"] if r["out_org"] else "-", r["jaccard"]))
    if unpaired:
        print("  + %d output orgs paired with nothing (each one adds to the denominator)" % len(unpaired))

    # ---- dumps
    by_chat, pos = context_index(messages)
    for v in views:
        dump_loops(lstats[v], v, rdir, by_chat, pos, args.context, input_dir)
    summary = {
        "output": str(out_path),
        "runtime_s": runtime,
        "scores": scores,
        "totals": {v: {"points": round(totals[v][0], 3), "possible": totals[v][1]} for v in views},
        "loops": {v: {k: x for k, x in lstats[v].items() if k not in ("fp", "fn")} for v in views},
        "circle_confusion": {"%s->%s" % k: n for k, n in sorted(cm.items())},
        "circle_errors": circle_errors,
        "chats": {"by_kind": chat_res, "wrong": chat_wrong},
        "org_pairings": rows,
        "org_unpaired_output": unpaired,
        "org_score": oscore,
    }
    safe_write_json(summary, rdir / "summary.json", input_dir)
    print("\nReports: %s  (summary.json, loops_<view>_fp/fn.jsonl)" % rdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
