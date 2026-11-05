#!/usr/bin/env python3
"""Build a synthetic longer input from dev, to size the scored run without spending requests.

    py tools/synth_input.py data/dev data/synth/6w                 # 3 copies, 14 days apart: ~6 weeks
    py tools/synth_input.py data/dev data/synth/6w-dense --overlay  # + a 2nd copy of the last 2 weeks

The hidden set is "the six weeks after" dev (starter README), and only its last 14 days are sent to the
LLM. Copy k of dev's messages is shifted back by (copies-1-k) x 14 days, so weekdays and times of day stay
as they are and the last copy keeps dev's own timestamps. Chats continue across copies (same chat ids and
chats.jsonl, as a real six-week export would have). Every message gets a fresh id, numbered in time order,
and quoted_id is remapped.

--overlay adds one more copy of the last two weeks in new chats (fresh chat ids, same names and members),
37 minutes earlier. That doubles the loop window's volume: an upper bound for a busier hidden set.

Only chats.jsonl, messages.jsonl and seed.json are written, never answers/. The output holds dev message
text, so write it under data/ (gitignored) and never commit it. Stdlib only.
"""
import argparse
import json
import sys
from pathlib import Path

DAY = 86400


def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(p, rows):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def build(chats, messages, copies=3, period_days=14, overlay=False, overlay_offset_s=37 * 60):
    """(chats, messages) for the synthetic input. Pure: inputs are not modified."""
    period = period_days * DAY
    rows = []                                            # (ts, copy tag, original message)
    for k in range(copies):
        shift = -(copies - 1 - k) * period
        for m in messages:
            rows.append((m["ts"] + shift, "c%d" % k, m, None))
    out_chats = [dict(c) for c in chats]
    if overlay:
        width = max(len(c["chat_id"]) - 1 for c in chats)
        base = max(int(c["chat_id"][1:]) for c in chats)
        chat_map = {}
        for i, c in enumerate(chats, 1):
            new = "C%0*d" % (width, base + i)
            chat_map[c["chat_id"]] = new
            out_chats.append(dict(c, chat_id=new))
        end = max(m["ts"] for m in messages)
        for m in messages:
            if m["ts"] > end - period:
                rows.append((m["ts"] - overlay_offset_s, "ov", m, chat_map[m["chat_id"]]))
    rows.sort(key=lambda r: (r[0], r[1], r[2]["id"]))
    width = max(5, len(str(len(rows))))
    new_id = {(tag, m["id"]): "M%0*d" % (width, i) for i, (_, tag, m, _) in enumerate(rows, 1)}
    out = []
    for ts, tag, m, chat in rows:
        n = dict(m, id=new_id[(tag, m["id"])], ts=ts)
        if chat:
            n["chat_id"] = chat
        if m.get("quoted_id"):
            n["quoted_id"] = new_id.get((tag, m["quoted_id"]))
        out.append(n)
    return out_chats, out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("src", help="input dir with chats.jsonl, messages.jsonl, seed.json (e.g. data/dev)")
    ap.add_argument("out", help="output dir, under data/ (gitignored)")
    ap.add_argument("--copies", type=int, default=3)
    ap.add_argument("--period-days", type=int, default=14)
    ap.add_argument("--overlay", action="store_true", help="add a 2nd copy of the last two weeks in new chats")
    args = ap.parse_args(argv)
    src, out = Path(args.src), Path(args.out)
    if "data" not in out.resolve().parts:
        print("refusing to write outside data/ (the output holds message text)", file=sys.stderr)
        return 2
    chats = read_jsonl(src / "chats.jsonl")
    messages = read_jsonl(src / "messages.jsonl")
    seed = (src / "seed.json").read_text(encoding="utf-8")
    new_chats, new_msgs = build(chats, messages, args.copies, args.period_days, args.overlay)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "chats.jsonl", new_chats)
    write_jsonl(out / "messages.jsonl", new_msgs)
    (out / "seed.json").write_text(seed, encoding="utf-8")
    span = (new_msgs[-1]["ts"] - new_msgs[0]["ts"]) / DAY
    print("%s: %d chats, %d messages over %.1f days" % (out, len(new_chats), len(new_msgs), span))
    return 0


if __name__ == "__main__":
    sys.exit(main())
