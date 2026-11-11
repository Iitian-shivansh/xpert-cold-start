#!/usr/bin/env python3
"""Hand-labelled help actions for the dev key's open loops (dev labels none), and scoring against them.

    py eval/help_labels.py list [--text]        # each open loop: id, title, owner, type (--text: the source line too)
    py eval/help_labels.py template             # writes data/silver/help.json with "help": "" to fill in (never overwrites)
    py eval/help_labels.py score                # cached loops (0 requests): the model's help vs the policy's
    py eval/help_labels.py score --output out.json   # an existing output instead
    py eval/help_labels.py score --diff         # also each labelled loop: label, ours, and the policy rule that fired
    py eval/help_labels.py table                # per help-table row: right / wrong on my labels and on the example
    py eval/help_labels.py score --rows talk_dated,me_dated   # any command with only these rows acting ("none" = all leave)

Labels live in data/silver/help.json (gitignored with the rest of data/): a list of
{"source_msg", "chat_id", "owner", "type", "title", "help"}, help one of assist / remind / leave, or "" for
not labelled yet. They are matched to the dedup key's loops by source_msg, and scoring goes through the official
check.score (the labels are written into a copy of the key), on the dedup and 7-day views.
"""
import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

from _common import ROOT, check, load_json
import dedupe_key
import window_sim

SILVER = ROOT / "data" / "silver" / "help.json"
ACTIONS = ("assist", "remind", "leave")


def open_loops(answers):
    return [a for a in dedupe_key.build(answers)["open_loops"] if a["status"] == "open"]


def names(messages, chats):
    n = {m["sender_id"]: m.get("sender_name") or m["sender_id"] for m in messages}
    n["ME"] = "ME"
    return n


def cmd_list(args, chats, messages, answers):
    n = names(messages, chats)
    body = {m["id"]: m.get("body") or "" for m in messages}
    loops = open_loops(answers)
    print("%d open loops in the dedup key (label each assist / remind / leave)\n" % len(loops))
    for i, a in enumerate(loops, 1):
        owner = a.get("owner") or "ME"
        print("%2d  %-7s %-5s %-10s %-16s %s" % (i, a["source_msgs"][0], a["chat_id"], a["type"],
                                               ("%s %s" % (owner, "" if owner == "ME" else n.get(owner, "")))[:16],
                                               a["title"]))
        if args.text:
            print("      > %s" % " ".join(body.get(a["source_msgs"][0], "").split())[:160])
    return 0


def cmd_template(args, chats, messages, answers):
    if SILVER.exists():
        raise SystemExit("%s already exists; not overwriting it" % SILVER)
    rows = [{"source_msg": a["source_msgs"][0], "chat_id": a["chat_id"], "owner": a.get("owner") or "ME",
             "type": a["type"], "title": a["title"], "help": ""} for a in open_loops(answers)]
    SILVER.parent.mkdir(parents=True, exist_ok=True)
    SILVER.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote %s: %d loops, fill in each \"help\"" % (SILVER, len(rows)))
    return 0


def load_labels():
    if not SILVER.exists():
        raise SystemExit("no labels yet: run `py eval/help_labels.py template` and fill in %s" % SILVER)
    rows = load_json(SILVER)
    bad = [r["source_msg"] for r in rows if r.get("help") not in ACTIONS + ("",)]
    if bad:
        raise SystemExit("help must be assist / remind / leave or \"\": fix %s" % " ".join(bad))
    return {r["source_msg"]: r["help"] for r in rows if r.get("help")}


def labelled_keys(answers, messages, labels):
    dedup = dedupe_key.build(answers)
    for a in dedup["open_loops"]:
        a.pop("help", None)
        if a["status"] == "open" and labels.get(a["source_msgs"][0]):
            a["help"] = labels[a["source_msgs"][0]]
    return {"dedup": dedup, "win7": window_sim.build(dedup, messages, 7)[0]}


def help_report(out, key, seed, messages):
    """check.score's help part, plus label -> ours counts (ours '-' = not found, or not open)."""
    s = check.score(out, key, seed, messages)
    since = key.get("loops_scored_from")
    ts = {m["id"]: m["ts"] for m in messages}
    ol = [l for l in out["open_loops"] if since is None or ts.get(l["source_msg"], 0) >= since]
    cm = Counter()
    used = set()
    for a in key["open_loops"]:
        if since is not None and min(ts.get(x, 0) for x in a["source_msgs"]) < since:
            continue
        if a["status"] != "open" or not a.get("help"):
            continue
        ours = "-"
        for i, l in enumerate(ol):
            if i not in used and l["source_msg"] in a["source_msgs"]:
                used.add(i)
                ours = (l.get("help") or {}).get("action", "-") if l.get("status") == "open" else "-"
                break
        cm[(a["help"], ours)] += 1
    return s["help"], cm


def cached_outputs(input_dir):
    """The final loops from the cached replies (0 requests), with the model's help and with the policy's."""
    import loops_lab
    from coldstart import circles as circles_mod, config, contacts, pipeline
    from coldstart.corpus import build_corpus
    from coldstart.io import load_input
    from coldstart.loops import extract, verify as rules, window
    chats, messages, seed, _ = check.load_input(input_dir)
    c = build_corpus(*load_input(input_dir))
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    cm = circles_mod.circle_map(circles_mod.build(c, d, types))
    os.environ["COLDSTART_LLM"] = "0"
    base = pipeline.build(chats, messages, seed)
    raw, _, missing, _ = loops_lab.replay(c, cm, types, extract.load_prompt(),
                                          os.environ.get("LLM_MODEL") or "nvidia/nemotron-3.5-super-vl:free",
                                          json.loads(os.environ.get("COLDSTART_LLM_REASONING") or '{"enabled": false}'))
    if missing:
        print("warning: %d chunks not in the cache, their loops are missing" % len(missing))
    outs = {}
    for label, on in (("model's help", False), ("policy (4.5 g)", True)):
        old = config.LOOP_STATUS_POLICY
        config.LOOP_STATUS_POLICY = on
        loops = rules.apply(c, [dict(x) for x in raw], types, window.window_start(c.now_ts), {})
        config.LOOP_STATUS_POLICY = old
        outs[label] = dict(base, open_loops=[extract.to_output(x) for x in loops])
        outs[label]["_internal"] = loops
    return outs


def print_diff(out, answers, labels, messages, show_text):
    """Per labelled loop: label, our status/action, and why (policy rules). Terminal only."""
    body = {m["id"]: m.get("body") or "" for m in messages}
    internal = out.get("_internal") or []
    print("\n  #  label   ours          source  owner type        why")
    for n, a in enumerate(open_loops(answers), 1):
        lab = labels.get(a["source_msgs"][0])
        if not lab:
            continue
        x = next((x for x in internal if x["source_msg"] in a["source_msgs"]), None)
        ours = "not found" if x is None else (x["help"] if x["status"] == "open" else "says " + x["status"])
        why = "" if x is None else "; ".join(w for w in x.get("policy_why", []))
        flag = "  " if ours == lab else ("-1" if lab == "leave" and ours in ("assist", "remind") else " x")
        print("%s %2d  %-7s %-13s %-7s %-5s %-11s %s" % (flag, n, lab, ours, a["source_msgs"][0], (a.get("owner") or "ME")[:5],
                                                      a["type"], why))
        if show_text:
            print("        title: %s\n        > %s" % (a["title"], " ".join(body.get(a["source_msgs"][0], "").split())[:150]))


def cmd_score(args, chats, messages, answers):
    seed = check.load_input(args.input_dir)[2]
    labels = load_labels()
    keys = labelled_keys(answers, messages, labels)
    print("%d labelled loops (%s)" % (len(labels), dict(Counter(labels.values()))))
    outs = {Path(args.output).name: load_json(args.output)} if args.output else cached_outputs(args.input_dir)
    for name, out in outs.items():
        out = {k: v for k, v in out.items() if k != "_internal"} if not args.diff else out
        for view, key in keys.items():
            score, cm = help_report(out, key, seed, messages)
            minus = sum(v for (k, o), v in cm.items() if k == "leave" and o in ("assist", "remind"))
            print("  %-16s %-6s help %s  (%.1f / 10 pts)   right %d, -1s %d   label->ours %s"
                  % (name, view, "%.2f" % score if score is not None else "n/a", (score or 0) * 10,
                     sum(v for (k, o), v in cm.items() if k == o), minus,
                     " ".join("%s->%s:%d" % (k, o, v) for (k, o), v in sorted(cm.items()))))
    if args.diff and not args.output:
        print_diff(outs["policy (4.5 g)"], answers, labels, messages, args.text)
    return 0


ROWS = ("personal", "spouse_own", "waits_overdue", "talk_dated", "other_owner", "me_asked", "assist_cue", "me_dated",
        "me_undated", "model")


def gold_through_policy(path, labels=None):
    """The key's open loops with a help label, as if found exactly, through policy.decide with no model help.
    labels: {source_msg: action} to use instead of the key's own help (dev). Returns [(label, loop)]."""
    from coldstart.corpus import build_corpus
    from coldstart.io import load_input
    from coldstart.loops import policy
    c = build_corpus(*load_input(path))
    key = load_json(Path(path) / "answers" / "answers.json")
    key = dedupe_key.build(key) if labels is not None else key
    out = []
    for k in key["open_loops"]:
        lab = labels.get(k["source_msgs"][0]) if labels is not None else k.get("help")
        if k["status"] != "open" or not lab:
            continue
        s = k["source_msgs"][0]
        x = {"source_msg": s, "chat_id": k["chat_id"], "ts": c.by_id[s].ts, "type": k["type"],
             "owner": k["owner"] or "ME", "title": k.get("title") or "", "status": "open", "closed_by": None,
             "status_conf": None, "due": (k.get("due") or "")[:10] or None, "help": None, "help_conf": None,
             "next_step": None, "needs_yes": None}
        out.append((lab, policy.decide(c, x, c.now_ts)))
    return out


def tally(pairs):
    """[(label, loop)] -> {row: Counter(right / wrong / minus for what the row says, and for what goes out)}."""
    t = {}
    for lab, x in pairs:
        if x is None or x["status"] != "open":
            continue
        row = t.setdefault(x["help_row"], Counter())
        row["n"] += 1
        row["would " + x["help_would"]] += 1
        w = x["help_would"]
        row["w_right" if w == lab else ("w_minus" if lab == "leave" else "w_wrong")] += 1
        row["label " + lab] += 1
    return t


def cmd_table(args, chats, messages, answers):
    labels = load_labels()
    outs = cached_outputs(args.input_dir)
    internal = outs["policy (4.5 g)"]["_internal"]
    ours = []
    for a in open_loops(answers):
        lab = labels.get(a["source_msgs"][0])
        if lab:
            ours.append((lab, next((x for x in internal if x["source_msg"] in a["source_msgs"]), None)))
    views = [("dev, our loops", tally(ours)),
             ("dev, key loops", tally(gold_through_policy(args.input_dir, labels))),
             ("example (key)", tally(gold_through_policy(args.example))) if args.example else ("example", {})]
    fired = Counter(x["help_row"] for x in internal if x["status"] == "open")
    print("\nPer row: what the row says, and on labelled loops right / wrong / -1 (it says assist/remind, label leave).")
    print("'out' = the row is in HELP_ACT_ROWS now (%s)." % ",".join(sorted(config_rows())))
    head = "%-14s %-5s %-4s %6s" % ("row", "says", "out", "fired")
    for name, _ in views:
        head += " | %-20s" % name
    print(head)
    for r in ROWS:
        line = None
        says = sorted({k[6:] for _, t in views for k in t.get(r, {}) if k.startswith("would ")})
        line = "%-14s %-5s %-4s %6d" % (r, "/".join(says) or "-", "yes" if r in config_rows() else "", fired.get(r, 0))
        for _, t in views:
            n = t.get(r)
            line += " | %-20s" % ("%d: %d ok %d x %d -1" % (n["n"], n["w_right"], n["w_wrong"], n["w_minus"]) if n else "-")
        print(line)
    return 0


def config_rows():
    from coldstart import config
    return config.HELP_ACT_ROWS


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("list", "template", "score", "table"))
    ap.add_argument("input_dir", nargs="?", default=str(ROOT / "data" / "dev"))
    ap.add_argument("--text", action="store_true", help="list: also print the source message (terminal only)")
    ap.add_argument("--output", help="score: an output.json instead of the cached loops")
    ap.add_argument("--diff", action="store_true", help="score: list each labelled loop, ours and why")
    ap.add_argument("--rows", help="score/table: rows allowed to act, comma-separated, 'all' or 'none' (default: config)")
    ap.add_argument("--example", default=str(ROOT / "example"), help="table: hand-labelled example ('' = skip)")
    args = ap.parse_args(argv)
    if args.rows:
        from coldstart import config
        config.HELP_ACT_ROWS = set(ROWS) if args.rows == "all" else (set() if args.rows == "none" else
                                                                      {r.strip() for r in args.rows.split(",")})
    chats, messages, _, answers = check.load_input(args.input_dir)
    if answers is None:
        raise SystemExit("no answers in %s" % args.input_dir)
    return {"list": cmd_list, "template": cmd_template, "score": cmd_score,
                       "table": cmd_table}[args.cmd](args, chats, messages, answers)


if __name__ == "__main__":
    sys.exit(main())
