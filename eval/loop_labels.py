#!/usr/bin/env python3
"""Hand-labelled silver open loops for chosen dev chats, and scoring against them.

    py eval/loop_labels.py chats                 # every chat with messages in the loop window: id | kind | msgs | ME msgs | name
    py eval/loop_labels.py show C05              # every message of C05 in the loop window: id | time | sender | text
    py eval/loop_labels.py show C10 --from 2026-09-02 [--to 2026-09-04]   # only that part (IST dates, inclusive)
    py eval/loop_labels.py template              # writes data/silver/loops.json with one example entry (never overwrites)
    py eval/loop_labels.py check                 # validates the file: ids exist, chat matches, in window, types, closings
    py eval/loop_labels.py score out1.json [out2.json ...] [--diff]   # loops found / closed on the labelled chats only

The loop window is the one the hidden key scores: from 00:00 IST, LOOP_SCORED_DAYS (14) days before the
data ends (coldstart/loops/window.py). `show` also prints the pipeline's margin day before it, under a
"not scored" line, as context only. Text is printed in the terminal only.

The file is {"chats": [...], "loops": [...]}. Each loop is
    {"source_msg", "chat_id", "owner", "type", "status", "closing_msg", "note"}
source_msg is one id or a list of ids: the lines you would accept as the loop's source (check.py's
source_msgs). owner is "ME" or a person id (P..). type: commitment / followup / deadline / question.
status: open / done / dropped; closing_msg is the id that closes it (null when open). "note" is optional and
never scored; a loop whose note starts with "EXAMPLE" is skipped, so the template's example can stay.

Labelled chats = every chat_id in "loops", the ids in "chats" (add a chat there when you read it and
found no loops, so our extras in it count) and the chats in "ranges". "ranges": {"C10": ["2026-09-02", null]}
labels only part of a long chat: from 00:00 IST of the first date to the end of the second (null = to the
end of the data). In a ranged chat, labels must have their sources inside the range, and only our loops whose
source is inside it are scored. Scoring only looks at those chats, on both sides, and uses
check.score's own loop rules: a loop is found when our source_msg is one of the accepted sources (greedy,
1:1), loops found = F1, loops closed = (status right - open loops we closed) / labelled loops.
"""
import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from _common import ROOT, check, load_json

sys.path.insert(0, str(ROOT))
from coldstart import config  # noqa: E402
from coldstart.loops import window  # noqa: E402

SILVER = ROOT / "data" / "silver" / "loops.json"
TYPES = tuple(sorted(check.LOOP_TYPES))
STATUSES = ("open", "done", "dropped")

EXAMPLE = {
    "source_msg": "M00000",
    "chat_id": "C00",
    "owner": "ME",
    "type": "commitment",
    "status": "open",
    "closing_msg": None,
    "note": "EXAMPLE (skipped when scoring; copy it, then delete it). source_msg: one id or a list of ids you'd "
            "accept as the source. owner: ME or P... type: %s. status: %s. closing_msg: the id that closes it, "
            "null when open. Put chats you read and found no loops in under \"chats\"." % (" / ".join(TYPES),
                                                                                     " / ".join(STATUSES)),
}


def is_example(l):
    return str(l.get("note") or "").startswith("EXAMPLE")


def sources(l):
    s = l.get("source_msg")
    return [s] if isinstance(s, str) else list(s or [])


def bounds(messages):
    now = max(m["ts"] for m in messages)
    return window.window_start(now), window.scored_from(now)


def day_ts(date, end=False):
    """IST date 'YYYY-MM-DD' -> unix seconds at 00:00 IST that day (end=True: 00:00 IST the day after)."""
    d = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=config.IST)
    return int(d.timestamp()) + (86400 if end else 0)


def in_range(ranges, chat_id, ts):
    r = ranges.get(chat_id)
    if not r:
        return True
    lo, hi = r
    return (lo is None or ts >= day_ts(lo)) and (hi is None or ts < day_ts(hi, end=True))


def fmt_time(ts):
    return datetime.fromtimestamp(ts, config.IST).strftime("%a %d %b %H:%M")


# ------------------------------------------------------------------ browse

def cmd_chats(args, chats, messages):
    start, since = bounds(messages)
    n, me = Counter(), Counter()
    for m in messages:
        if m["ts"] >= since:
            n[m["chat_id"]] += 1
            me[m["chat_id"]] += m["sender_id"] == "ME"
    print("loop window from %s IST (%d chats with messages)\n" % (fmt_time(since), len(n)))
    print("chat  kind   msgs  ME   name")
    for c in sorted(chats, key=lambda c: c["chat_id"]):
        cid = c["chat_id"]
        if n[cid]:
            print("%-5s %-6s %4d %4d   %s" % (cid, "group" if c.get("is_group") else "1:1", n[cid], me[cid],
                                           c.get("name") or ""))
    return 0


def cmd_show(args, chats, messages):
    start, since = bounds(messages)
    cname = {c["chat_id"]: c.get("name") or "" for c in chats}
    if args.chat not in cname:
        raise SystemExit("no chat %s" % args.chat)
    rng = {args.chat: [args.date_from, args.date_to]}
    rows = sorted((m for m in messages if m["chat_id"] == args.chat and m["ts"] >= start
                   and in_range(rng, args.chat, m["ts"])), key=lambda m: (m["ts"], m["id"]))
    if args.date_from or args.date_to:
        start = rows[0]["ts"] if rows else start
    print("%s %s: %d messages from %s IST\n" % (args.chat, cname[args.chat], len(rows), fmt_time(start)))
    marked = False
    if rows and rows[0]["ts"] < since:
        print("---- margin day: context only, not scored ----")
    for m in rows:
        if not marked and m["ts"] >= since:
            if rows[0]["ts"] < since:
                print("---- loop window: scored from here ----")
            marked = True
        sender = "ME" if m["sender_id"] == "ME" else "%s %s" % (m["sender_id"], m.get("sender_name") or "")
        text = " ".join((m.get("body") or "").split())
        if m.get("voice_transcript"):
            text = (text + " [voice] " + " ".join(m["voice_transcript"].split())).strip()
        print("%s | %s | %s | %s" % (m["id"], fmt_time(m["ts"]), sender[:24], text))
    return 0


# ------------------------------------------------------------------ the file

def cmd_template(args, chats, messages):
    if SILVER.exists():
        raise SystemExit("%s already exists; not overwriting it" % SILVER)
    SILVER.parent.mkdir(parents=True, exist_ok=True)
    SILVER.write_text(json.dumps({"chats": [], "loops": [EXAMPLE]}, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    print("wrote %s: one example loop, add yours under \"loops\"" % SILVER)
    return 0


def load_silver(messages, path=SILVER):
    """-> (labelled chat ids, loops without the example, ranges {chat: [from, to]}).
    Raises SystemExit listing every problem."""
    if not Path(path).exists():
        raise SystemExit("no labels yet: run `py eval/loop_labels.py template` and fill in %s" % path)
    data = load_json(path)
    loops = [l for l in data.get("loops", []) if not is_example(l)]
    by_id = {m["id"]: m for m in messages}
    _, since = bounds(messages)
    errs = []
    ranges = data.get("ranges") or {}
    for c, r in ranges.items():
        try:
            ok = isinstance(r, list) and len(r) == 2 and all(x is None or day_ts(x) for x in r)
        except (TypeError, ValueError):
            ok = False
        if not ok:
            errs.append("ranges %s: must be [\"YYYY-MM-DD\" or null, \"YYYY-MM-DD\" or null]" % c)
            ranges = {}
            break
    for i, l in enumerate(loops):
        where = "loop %d (%s)" % (i + 1, l.get("source_msg"))
        src = sources(l)
        if not src:
            errs.append("%s: no source_msg" % where)
        for s in src:
            m = by_id.get(s)
            if m is None:
                errs.append("%s: %s is not a message" % (where, s))
            elif m["chat_id"] != l.get("chat_id"):
                errs.append("%s: %s is in %s, not %s" % (where, s, m["chat_id"], l.get("chat_id")))
            elif m["ts"] < since:
                errs.append("%s: %s is before the loop window, it would never be scored" % (where, s))
            elif not in_range(ranges, m["chat_id"], m["ts"]):
                errs.append("%s: %s is outside the range you labelled in %s" % (where, s, m["chat_id"]))
        if l.get("type") not in TYPES:
            errs.append("%s: type must be one of %s" % (where, " / ".join(TYPES)))
        if l.get("status") not in STATUSES:
            errs.append("%s: status must be one of %s" % (where, " / ".join(STATUSES)))
        owner = l.get("owner")
        if owner != "ME" and not (isinstance(owner, str) and owner.startswith("P")):
            errs.append("%s: owner must be ME or a person id" % where)
        cl = l.get("closing_msg")
        if l.get("status") == "open" and cl:
            errs.append("%s: open loops have no closing_msg" % where)
        if cl:
            m = by_id.get(cl)
            if m is None:
                errs.append("%s: closing_msg %s is not a message" % (where, cl))
            elif m["chat_id"] != l.get("chat_id"):
                errs.append("%s: closing_msg %s is in another chat (%s)" % (where, cl, m["chat_id"]))
            elif src and src[0] in by_id and m["ts"] < by_id[src[0]]["ts"]:
                errs.append("%s: closing_msg %s is before the source" % (where, cl))
    seen = Counter(s for l in loops for s in sources(l))
    errs += ["%s is a source of %d loops" % (s, n) for s, n in seen.items() if n > 1]
    chat_ids = {m["chat_id"] for m in messages}
    labelled = {l.get("chat_id") for l in loops} | set(data.get("chats", [])) | set(ranges)
    errs += ["chat %s is not in the input" % c for c in sorted(labelled - chat_ids, key=str)]
    if errs:
        raise SystemExit("%s:\n  " % path + "\n  ".join(errs))
    return labelled, loops, ranges


def cmd_check(args, chats, messages):
    labelled, loops, ranges = load_silver(messages)
    print("ok: %d loops in %d labelled chats (%s)" % (len(loops), len(labelled), " ".join(sorted(labelled))))
    for c, (lo, hi) in sorted(ranges.items()):
        n = sum(m["chat_id"] == c and m["ts"] >= bounds(messages)[1] and in_range(ranges, c, m["ts"]) for m in messages)
        print("range %s: %s to %s, %d messages in the loop window" % (c, lo or "start", hi or "end", n))
    print("status %s, type %s, owner ME %d / others %d" % (
        dict(Counter(l["status"] for l in loops)), dict(Counter(l["type"] for l in loops)),
        sum(l["owner"] == "ME" for l in loops), sum(l["owner"] != "ME" for l in loops)))
    return 0


# ------------------------------------------------------------------ scoring

def silver_key(answers, messages, loops):
    """A copy of the key with the silver loops in check.py's shape and the 14-day loops_scored_from."""
    key = dict(answers)
    key["open_loops"] = [{"title": l.get("note") or "", "type": l["type"], "owner": l["owner"], "chat_id": l["chat_id"],
                          "source_msgs": sources(l), "due": None, "status": l["status"],
                          "closing_msgs": [l["closing_msg"]] if l.get("closing_msg") else []} for l in loops]
    key["loops_scored_from"] = bounds(messages)[1]
    key.pop("goals", None)
    key["goals"] = []
    return key


def score_output(out, answers, seed, messages, labelled, loops, ranges=None):
    """check.score's loop parts on the labelled chats (and ranges) only, plus the pairs for a diff."""
    key = silver_key(answers, messages, loops)
    ts = {m["id"]: m["ts"] for m in messages}
    mine = dict(out, open_loops=[l for l in out["open_loops"] if l.get("chat_id") in labelled
                                 and in_range(ranges or {}, l["chat_id"], ts.get(l.get("source_msg"), 0))])
    s = check.score(mine, key, seed, messages)
    since = key["loops_scored_from"]
    ours = [l for l in mine["open_loops"] if ts.get(l.get("source_msg"), 0) >= since]
    pairs, used = {}, set()
    for i, l in enumerate(ours):           # same greedy order as check.score
        for j, a in enumerate(key["open_loops"]):
            if j not in used and l.get("source_msg") in a["source_msgs"]:
                used.add(j)
                pairs[j] = i
                break
    return s, key["open_loops"], ours, pairs


def print_diff(gold, ours, pairs):
    print("    missed / status (label -> ours):")
    for j, a in enumerate(gold):
        if j not in pairs:
            print("      miss   %-7s %-5s %-5s %-10s %s" % (a["source_msgs"][0], a["chat_id"], a["owner"][:5], a["type"],
                                                         a["status"]))
        else:
            l = ours[pairs[j]]
            flag = "ok    " if l.get("status") == a["status"] else ("-1    " if a["status"] == "open" else "wrong ")
            print("      %s %-7s %-5s %-5s %-10s %s -> %s%s" % (flag, a["source_msgs"][0], a["chat_id"], a["owner"][:5],
                                                             a["type"], a["status"], l.get("status"),
                                                             "" if l["source_msg"] == a["source_msgs"][0]
                                                             else "  (ours %s)" % l["source_msg"]))
    extra = [l for i, l in enumerate(ours) if i not in set(pairs.values())]
    print("    extras (ours, no label): %d" % len(extra))
    for l in extra:
        print("      extra  %-7s %-5s %-5s %-10s %s" % (l["source_msg"], l["chat_id"], (l.get("owner") or "ME")[:5],
                                                     l.get("type"), l.get("status")))


def cmd_score(args, chats, messages):
    seed = check.load_input(args.input_dir)[2]
    answers = check.load_input(args.input_dir)[3] or {"people": [], "organisations": [], "chats": [], "goals": [],
                                                       "open_loops": []}
    labelled, loops, ranges = load_silver(messages)
    print("%d silver loops in %d chats (%s)" % (len(loops), len(labelled), dict(Counter(l["status"] for l in loops))))
    if not args.outputs:
        raise SystemExit("give one or more output.json files")
    for path in args.outputs:
        out = load_json(path)
        s, gold, ours, pairs = score_output(out, answers, seed, messages, labelled, loops, ranges)
        n_found = len(pairs)
        right = sum(ours[i].get("status") == gold[j]["status"] for j, i in pairs.items())
        minus = sum(ours[i].get("status") != "open" and gold[j]["status"] == "open" for j, i in pairs.items())
        print("  %-40s found %s (P %.2f R %.2f: %d ours / %d labels / %d matched)  closed %s (%d right, %d -1)"
              % (path[-40:], "%.2f" % s["loops_found"] if s["loops_found"] is not None else "n/a",
                 n_found / len(ours) if ours else 0, n_found / len(gold) if gold else 0, len(ours), len(gold), n_found,
                 "%.2f" % s["loops_closed"] if s["loops_closed"] is not None else "n/a", right, minus))
        if args.diff:
            print_diff(gold, ours, pairs)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("chats", "show", "template", "check", "score"))
    ap.add_argument("args", nargs="*", help="show: a chat id; score: output.json files")
    ap.add_argument("--input-dir", default=str(ROOT / "data" / "dev"))
    ap.add_argument("--from", dest="date_from", help="show: from this IST date (YYYY-MM-DD)")
    ap.add_argument("--to", dest="date_to", help="show: up to and including this IST date")
    ap.add_argument("--diff", action="store_true", help="score: each label (found / status) and our extras, ids only")
    args = ap.parse_args(argv)
    if args.cmd == "show":
        if len(args.args) != 1:
            raise SystemExit("show takes one chat id")
        args.chat = args.args[0]
    args.outputs = args.args if args.cmd == "score" else []
    chats, messages, _, _ = check.load_input(args.input_dir)
    return {"chats": cmd_chats, "show": cmd_show, "template": cmd_template, "check": cmd_check,
            "score": cmd_score}[args.cmd](args, chats, messages)


if __name__ == "__main__":
    sys.exit(main())
