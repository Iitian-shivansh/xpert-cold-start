#!/usr/bin/env python3
"""Hand-written silver goals for dev (the dev key has none), and scoring against them.

    py eval/goal_labels.py browse gym trip invest      # dev messages matching any keyword: id | date | chat | sender | text
    py eval/goal_labels.py browse "next year" --me     # a phrase; --me = ME's messages only, --chat C05 = one chat
    py eval/goal_labels.py template                    # writes data/silver/goals.json with one example entry (never overwrites)
    py eval/goal_labels.py check                       # validates the file: areas, types, horizons, evidence ids exist
    py eval/goal_labels.py score [--output out.json]   # each silver goal and the output goal that matches it
    py eval/goal_labels.py coverage [--input-dir example]  # rules only, no LLM: which goal cluster holds each
                                                       # labelled goal's evidence, and is it among the lines shown

Keywords match case-insensitively at the start of a word ("invest" finds "investing", not "reinvest");
several keywords mean any of them. Text is printed whole on one line, in the terminal only.

The file is a list of {"title", "area", "type", "horizon", "evidence": [message ids], "note"}; "note" is
optional and never scored. Entries whose title starts with "EXAMPLE" are skipped, so the template's
example can stay while you write. Scoring is check.score's own goal rule (same area and >= 1 shared
evidence id, greedy 1:1, F1, seeded goals excluded), run by writing the silver goals into a copy of the key.
eval/evaluate.py does the same automatically when the key has no goals and this file exists.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from _common import ROOT, REPORTS_DIR, check, load_json

SILVER = ROOT / "data" / "silver" / "goals.json"
AREAS = ("self", "spouse", "kids", "parents", "work", "friends", "experiences", "finances", "health", "home")
TYPES = tuple(sorted(check.GOAL_TYPES))
HORIZONS = ("3mo", "1yr", "3yr", "5yr")
IST = timezone(timedelta(hours=5, minutes=30))

EXAMPLE = {
    "title": "EXAMPLE (skipped when scoring; copy it, then delete it): a short title for something ME is working towards",
    "area": "health",
    "type": "milestone",
    "horizon": "3mo",
    "evidence": ["M00000", "M00000"],
    "note": "optional: why you think it's a goal. area: %s. type: %s. horizon: %s. evidence: 1+ message ids, "
            "more ids make a match likelier" % (" / ".join(AREAS), " / ".join(TYPES), " / ".join(HORIZONS)),
}


def is_example(g):
    return str(g.get("title", "")).startswith("EXAMPLE")


# ------------------------------------------------------------------ browse

def cmd_browse(args, chats, messages):
    if not args.keywords:
        raise SystemExit("give at least one keyword")
    pat = re.compile("|".join(r"\b" + re.escape(k) for k in args.keywords), re.I)
    cname = {c["chat_id"]: c.get("name") or c["chat_id"] for c in chats}
    n = 0
    for m in sorted(messages, key=lambda m: (m["ts"], m["id"])):
        text = " ".join((m.get("body") or "").split())
        if not pat.search(text):
            continue
        if args.me and m["sender_id"] != "ME":
            continue
        if args.chat and m["chat_id"] not in args.chat:
            continue
        n += 1
        date = datetime.fromtimestamp(m["ts"], IST).strftime("%Y-%m-%d")
        sender = "ME" if m["sender_id"] == "ME" else (m.get("sender_name") or m["sender_id"])
        print("%s | %s | %s %s | %s | %s" % (m["id"], date, m["chat_id"], cname.get(m["chat_id"], "")[:24],
                                          sender[:20], text))
        if args.limit and n >= args.limit:
            print("... stopped at --limit %d" % args.limit)
            break
    print("%d messages" % n, file=sys.stderr)
    return 0


# ------------------------------------------------------------------ the file

def cmd_template(args, chats, messages):
    if SILVER.exists():
        raise SystemExit("%s already exists; not overwriting it" % SILVER)
    SILVER.parent.mkdir(parents=True, exist_ok=True)
    SILVER.write_text(json.dumps([EXAMPLE], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote %s with one example entry (skipped when scoring)" % SILVER)
    return 0


def load_silver(messages, path=SILVER):
    """The silver goals, validated. Raises SystemExit with every problem listed."""
    path = Path(path)
    if not path.exists():
        raise SystemExit("no silver goals: run `py eval/goal_labels.py template` and fill in %s" % path)
    rows = load_json(path)
    if not isinstance(rows, list):
        raise SystemExit("%s must be a JSON list of goals" % path)
    ids = {m["id"] for m in messages}
    errs, goals = [], []
    for i, g in enumerate(rows):
        if is_example(g):
            continue
        where = "goal %d (%s)" % (i, str(g.get("title", ""))[:40])
        if not g.get("title"):
            errs.append("%s: no title" % where)
        if g.get("area") not in AREAS:
            errs.append("%s: area must be one of %s" % (where, " / ".join(AREAS)))
        if g.get("type") not in TYPES:
            errs.append("%s: type must be one of %s" % (where, " / ".join(TYPES)))
        if g.get("horizon") not in HORIZONS:
            errs.append("%s: horizon must be one of %s" % (where, " / ".join(HORIZONS)))
        ev = g.get("evidence")
        if not isinstance(ev, list) or not ev:
            errs.append("%s: evidence must be a non-empty list of message ids" % where)
        else:
            bad = [x for x in ev if x not in ids]
            if bad:
                errs.append("%s: evidence ids not in the messages: %s" % (where, " ".join(map(str, bad))))
        goals.append({k: g[k] for k in ("title", "area", "type", "horizon", "evidence") if k in g})
    if errs:
        raise SystemExit("%s has %d problem(s):\n  " % (path, len(errs)) + "\n  ".join(errs))
    return goals


def with_goals(key, goals):
    """A copy of the key with these goals in it (the original is left alone)."""
    return dict(key, goals=[dict(g) for g in goals])


def cmd_check(args, chats, messages):
    goals = load_silver(messages)
    from collections import Counter
    print("%d silver goals, all valid" % len(goals))
    print("  area    %s" % dict(Counter(g["area"] for g in goals)))
    print("  type    %s" % dict(Counter(g["type"] for g in goals)))
    print("  horizon %s" % dict(Counter(g["horizon"] for g in goals)))
    print("  evidence ids per goal: %s" % [len(g["evidence"]) for g in goals])
    return 0


# ------------------------------------------------------------------ scoring

def match_goals(out_goals, key_goals, seed):
    """check.score's goal matching, returning the pairs too. (out index, key index) in output order."""
    seeded_titles = {g.get("title") for g in seed.get("goals", [])}
    seeded = [g for g in key_goals if g.get("title") in seeded_titles]
    key_idx = [j for j, g in enumerate(key_goals) if g.get("title") not in seeded_titles]
    out_idx = [i for i, g in enumerate(out_goals)
               if not any(g.get("area") == a["area"] and set(g.get("evidence", [])) & set(a["evidence"]) for a in seeded)]
    pairs, used = [], set()
    for i in out_idx:
        g = out_goals[i]
        for j in key_idx:
            a = key_goals[j]
            if j not in used and g.get("area") == a["area"] and set(g.get("evidence", [])) & set(a["evidence"]):
                used.add(j)
                pairs.append((i, j))
                break
    return pairs, out_idx, key_idx


def goal_report(out, key, seed, messages):
    """(official F1, pairs, scored output idx, scored key idx); the pairs are cross-checked against check.score."""
    official = check.score(out, key, seed, messages)["goals"]
    pairs, out_idx, key_idx = match_goals(out["goals"], key["goals"], seed)
    mine = check.f1(len(pairs), len(out_idx), len(key_idx)) if key_idx else None
    if mine is not None and official is not None and abs(mine - official) > 1e-9:
        print("WARNING: goal matching here (F1 %.4f) disagrees with check.score (%.4f)" % (mine, official), file=sys.stderr)
    return official, pairs, out_idx, key_idx


def print_goal_table(out, key, pairs, out_idx, key_idx, titles=True):
    """Per key goal: the output goal that matched it and the shared ids; then unmatched output goals."""
    by_key = {j: i for i, j in pairs}
    for j in key_idx:
        a = key["goals"][j]
        i = by_key.get(j)
        if i is None:
            print("   miss  [%-11s] %s" % (a["area"], a["title"][:70] if titles else "key goal %d" % j))
            close = [k for k in out_idx if set(out["goals"][k].get("evidence", [])) & set(a["evidence"])]
            for k in close:
                print("           shares ids with ours #%d but area %s" % (k, out["goals"][k].get("area")))
        else:
            g = out["goals"][i]
            shared = sorted(set(g["evidence"]) & set(a["evidence"]))
            print("   hit   [%-11s] %s\n           <- ours #%d %s  (shared %s)" % (
                a["area"], a["title"][:70] if titles else "key goal %d" % j, i,
                g["title"][:60] if titles else "", " ".join(shared)))
    matched = {i for i, _ in pairs}
    for i in out_idx:
        if i not in matched:
            g = out["goals"][i]
            print("   extra ours #%d [%-11s] %s" % (i, g.get("area"), g.get("title", "")[:70] if titles else ""))


def cmd_score(args, chats, messages):
    seed = check.load_input(args.input_dir)[2]
    answers = check.load_input(args.input_dir)[3] or {}
    if answers.get("goals"):
        key, source = answers, "the key's own goals"
    else:
        key, source = with_goals(answers, load_silver(messages)), "silver goals (%s)" % SILVER.name
    out_path = Path(args.output) if args.output else REPORTS_DIR / "latest" / "out.json"
    out = load_json(out_path)
    f1, pairs, out_idx, key_idx = goal_report(out, key, seed, messages)
    print("%s: %d output goals scored, %d key goals (%s), %d matched -> goals F1 %s (%.1f / 8 pts)" % (
        out_path, len(out_idx), len(key_idx), source, len(pairs), "n/a" if f1 is None else "%.2f" % f1, (f1 or 0) * 8))
    print_goal_table(out, key, pairs, out_idx, key_idx)
    return 0


def key_goals(input_dir, messages):
    """(goals, seed, source): the key's own goals when it has some (the Meera example), else the silver ones."""
    seed = check.load_input(input_dir)[2] or {}
    answers = check.load_input(input_dir)[3] or {}
    if answers.get("goals"):
        return answers["goals"], seed, "the key's own goals"
    return load_silver(messages), seed, "silver goals (%s)" % SILVER.name


def cmd_coverage(args, chats, messages):
    """The ceiling the rules leave the model: a labelled goal can only be matched through a shown line."""
    sys.path.insert(0, str(ROOT))
    from coldstart.corpus import build_corpus
    from coldstart.goals import candidates, clusters as cl_mod

    goals, seed, source = key_goals(args.input_dir, messages)
    seeded = {g.get("title") for g in seed.get("goals", [])}
    c = build_corpus(chats, messages, seed)
    cands, idf = candidates.find(c)
    every = cl_mod.build(c, cands, idf, max_clusters=10 ** 6)
    sent = {k.key for k in every[:cl_mod.config.GOAL_MAX_CLUSTERS]}
    st = candidates.stats(c)
    print("%s: %d messages, %d eligible, %d candidates -> %d clusters, %d sent (%d lines)" % (
        args.input_dir, st["messages"], st["eligible"], st["candidates"], len(every), len(sent),
        sum(len(k.shown) for k in every if k.key in sent)))
    print("labelled goals: %s" % source)
    reach = 0
    for g in goals:
        ev = set(g["evidence"])
        tag = " (seed)" if g.get("title") in seeded else ""
        where = []
        for k in every:
            inm, ins = ev & {x.id for x in k.members}, ev & set(k.shown_ids)
            if inm:
                where.append("%s%s %s/%s %d in, %d shown" % (k.key, "" if k.key in sent else " (not sent)",
                                                            ",".join(k.chats[:3]), k.area or "-", len(inm), len(ins)))
        ok = any(ev & set(k.shown_ids) for k in every if k.key in sent)
        reach += ok and not tag
        print("  %s [%-11s] %s%s" % ("ok  " if ok else "MISS", g["area"], g["title"][:60], tag))
        for w in where[:6]:
            print("         " + w)
    n = sum(1 for g in goals if g.get("title") not in seeded)
    print("reachable: %d of %d non-seed labelled goals have an evidence id among the lines sent" % (reach, n))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("browse", "template", "check", "score", "coverage"))
    ap.add_argument("keywords", nargs="*", help="browse: words or quoted phrases")
    ap.add_argument("--input-dir", default=str(ROOT / "data" / "dev"))
    ap.add_argument("--me", action="store_true", help="browse: ME's messages only")
    ap.add_argument("--chat", action="append", help="browse: only this chat id (repeatable)")
    ap.add_argument("--limit", type=int, help="browse: stop after N messages")
    ap.add_argument("--output", help="score: output.json (default data/reports/latest/out.json)")
    args = ap.parse_args(argv)
    chats, messages = check.load_input(args.input_dir)[:2]
    return {"browse": cmd_browse, "template": cmd_template, "check": cmd_check, "score": cmd_score,
            "coverage": cmd_coverage}[args.cmd](
        args, chats, messages)


if __name__ == "__main__":
    sys.exit(main())
