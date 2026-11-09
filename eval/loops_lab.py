#!/usr/bin/env python3
"""Replay cached loop replies through the deterministic rules, one step at a time. Costs 0 requests.

    py eval/loops_lab.py data/dev                                    # current prompt + config
    py eval/loops_lab.py data/dev --prompt old_prompt.md --chars-per-token 3.2   # an older run's replies
    options: --model ID  --reasoning JSON  --ids  --silent-family

The client is cache-only: a chunk whose reply isn't in .cache/llm/ is reported and skipped, never sent.
So the chunks must be built exactly as in the cached run (same prompt file, same chunk settings, same model
and reasoning setting); --prompt / --chars-per-token / --model / --reasoning pin those.

Printed (ids and counts only, never message text):
  1. the loop scores after each rule step (check.score, dedup key and window-sim key), with the
     alternative source-choice variant as an extra row;
  2. status on matched loops before / after the status policy, with the policy's reasons;
  3. a false-positive breakdown: owner x "chat has a key loop" first, then one category per FP;
  4. a false-negative breakdown by why it was missed;
  5. with --silent-family: how many candidates (and chunk lines) ME-silent family groups would add.
"""
import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

from _common import ROOT, check
import dedupe_key
import window_sim

from coldstart import circles as circles_mod, config, contacts
from coldstart.corpus import build_corpus
from coldstart.io import load_input
from coldstart.llm_client import Client, LLMError
from coldstart.loops import candidates as cand_mod, chunks as chunk_mod, extract, verify as rules, window

NEAR = 4             # "next to" a key source: at most this many messages away in the same chat
STEPS = [
    # label, config overrides (cumulative from the previous step)
    ("S7: id checks + same-source dedupe", {"LOOP_DROP_GROUP_OTHER_OWNER": False, "LOOP_REQUIRE_MARKED_SOURCE": False,
                                            "LOOP_DROP_ME_ASKED_OTHER": False, "LOOP_SOURCE_CHOICE": None,
                                            "LOOP_MIN_CONF": None, "LOOP_BURST_S": 0, "LOOP_BURST_MSGS": 3,
                                            "LOOP_DEDUPE_HOURS": 0, "LOOP_STATUS_POLICY": False,
                                            "LOOP_DROP_ME_SELF_QUESTION": False}),
    ("+ drop others' loops in non-family groups", {"LOOP_DROP_GROUP_OTHER_OWNER": True}),
    ("+ source choice: request (plan)", {"LOOP_SOURCE_CHOICE": "request"}),
    ("+ dedupe same task within 48 h", {"LOOP_DEDUPE_HOURS": 48}),
    ("+ status/help policy (4.5 f-g)", {"LOOP_STATUS_POLICY": True}),
    ("+ drop ME's own questions (D18, 1a)", {"LOOP_DROP_ME_SELF_QUESTION": True}),
]
VARIANTS = [
    # label, the step it builds on, overrides on top of that step (shown under it, not carried forward)
    ("  (variant) source choice: commitment", 2, {"LOOP_SOURCE_CHOICE": "commitment"}),
    ("  (variant, off) + source must be a candidate line", 3, {"LOOP_REQUIRE_MARKED_SOURCE": True}),
    ("  (variant) + same-burst merge (30 min, 3 msgs)", 3, {"LOOP_BURST_S": 1800}),
    ("  (variant) + same-burst merge (10 min, 2 msgs)", 3, {"LOOP_BURST_S": 600, "LOOP_BURST_MSGS": 2}),
    ("  (variant) + loop_conf >= 0.5", 3, {"LOOP_MIN_CONF": 0.5}),
    ("  (variant) + loop_conf >= 0.7", 3, {"LOOP_MIN_CONF": 0.7}),
    ("  (variant) + loop_conf >= 0.8", 3, {"LOOP_MIN_CONF": 0.8}),
    ("  (variant) + loop_conf >= 0.9", 3, {"LOOP_MIN_CONF": 0.9}),
    ("  (variant, off) + drop ME's asks to others", 3, {"LOOP_DROP_ME_ASKED_OTHER": True}),
    ("  (variant, off) done needs a closure cue", 4, {"STATUS_DONE_NEEDS_CUE": True}),
]
DEDUPE_STEP = 3      # the variants above build on this step


def replay(c, cm, types, prompt, model, reasoning, chats=None):
    """Raw checked loops of every chunk, from the cache only. (loops, chunks, missing chunk keys)"""
    client = Client("http://cache-only.invalid", "unused", model, cache_only=True, reasoning=reasoning)
    _, chs = extract.plan(c, cm, chats=chats, types=types)
    start_ts = window.window_start(c.now_ts)
    loops, missing, stats = [], [], Counter()
    for ch in chs:
        try:
            r = client.chat(extract.messages_for(prompt, ch, extract.end_label(c)), max_tokens=config.LOOP_MAX_TOKENS,
                            check=extract.parse_reply, tag=ch.key)
        except LLMError:
            missing.append(ch.key)
            continue
        loops.extend(extract.verify(c, r.parsed, ch, start_ts, stats))
    return loops, chs, missing, stats


SCORE_CHATS = None   # --score-chats: only these chats' loops, on both sides


def score(base, loops, keys, messages, seed):
    out = dict(base)
    out["open_loops"] = [extract.to_output(x) for x in loops if not SCORE_CHATS or x["chat_id"] in SCORE_CHATS]
    res = {}
    for view, key in keys.items():
        if SCORE_CHATS:
            key = {**key, "open_loops": [a for a in key["open_loops"] if a["chat_id"] in SCORE_CHATS]}
        s = check.score(out, key, seed, messages)
        ts = {m["id"]: m["ts"] for m in messages}
        since = key.get("loops_scored_from")
        ol = [l for l in out["open_loops"] if since is None or ts.get(l["source_msg"], 0) >= since]
        al = [a for a in key["open_loops"] if since is None or min(ts.get(x, 0) for x in a["source_msgs"]) >= since]
        pairs, used = [], set()
        for i, l in enumerate(ol):
            for j, a in enumerate(al):
                if j not in used and l["source_msg"] in a["source_msgs"]:
                    used.add(j)
                    pairs.append((i, j))
                    break
        total = sum(s[p] * check.POINTS[p] for p in check.POINTS if s.get(p) is not None)
        res[view] = {"pred": len(ol), "key": len(al), "match": len(pairs), "found": s["loops_found"],
                     "closed": s["loops_closed"], "total": total}
    return res


def with_overrides(over):
    old = {k: getattr(config, k) for k in over}
    for k, v in over.items():
        setattr(config, k, v)
    return old


def run_steps(c, raw, types, start_ts, base, keys, messages, seed):
    rows, cur = [], {}
    snaps = []
    for label, over in STEPS:
        cur.update(over)
        old = with_overrides(cur)
        loops = rules.apply(c, [dict(x) for x in raw], types, start_ts, {})
        with_overrides(old)
        rows.append((label, score(base, loops, keys, messages, seed)))
        snaps.append((dict(cur), loops))
    for label, at, over in sorted(VARIANTS, key=lambda v: -v[1]):
        at = min(at, len(snaps) - 1)
        conf = dict(snaps[at][0])
        conf.update(over)
        old = with_overrides(conf)
        loops = rules.apply(c, [dict(x) for x in raw], types, start_ts, {})
        with_overrides(old)
        rows.insert(at + 1, (label, score(base, loops, keys, messages, seed)))
    return rows, snaps


def print_steps(rows, views):
    print("%-46s" % "step" + "".join("%-40s" % ("%s: pred/match  P    R    found closed  total" % v) for v in views))
    for label, r in rows:
        line = "%-46s" % label[:45]
        for v in views:
            s = r[v]
            p = s["match"] / s["pred"] if s["pred"] else 0
            rc = s["match"] / s["key"] if s["key"] else 0
            line += "%-40s" % ("    %3d/%-3d  %.2f %.2f  %.2f  %.2f  %5.2f" % (s["pred"], s["match"], p, rc, s["found"], s["closed"], s["total"]))
        print(line)


# ------------------------------------------------------------------ breakdowns
def match(loops, key):
    pairs, used = {}, set()
    for i, l in enumerate(loops):
        for j, a in enumerate(key):
            if j not in used and l["source_msg"] in a["source_msgs"]:
                used.add(j)
                pairs[i] = j
                break
    return pairs


def fp_fn(c, loops, key, chs, raw0, raw_matched, types, show_ids):
    ctx = rules.Context(c, types)
    pairs = match(loops, key)
    matched_keys = set(pairs.values())
    key_chats = {k["chat_id"] for k in key}
    key_pos = [(k["chat_id"], ctx.pos(k["source_msgs"][0]), j) for j, k in enumerate(key)]

    def near_key(x):
        p = ctx.pos(x["source_msg"])
        best = None
        for cid, kp, j in key_pos:
            if cid == x["chat_id"] and kp is not None and abs(kp - p) <= NEAR and (best is None or abs(kp - p) < best[0]):
                best = (abs(kp - p), j)
        return best[1] if best else None

    fps = [x for i, x in enumerate(loops) if i not in pairs]
    print("\nFalse positives: %d of %d predicted" % (len(fps), len(loops)))
    grid = Counter()
    for x in fps:
        own = "owner ME" if x["owner"] == "ME" else ("owner other, group" if ctx.is_group(x["chat_id"]) else "owner other, 1:1")
        grid[(own, x["chat_id"] in key_chats)] += 1
    print("  %-22s %16s %16s" % ("", "chat has key loop", "chat has none"))
    for own in ("owner ME", "owner other, 1:1", "owner other, group"):
        print("  %-22s %16d %16d" % (own, grid[(own, True)], grid[(own, False)]))

    cats, ids = Counter(), defaultdict(list)
    for x in fps:
        m = c.by_id[x["source_msg"]]
        j = near_key(x)
        closed_fast = x["closed_by"] and c.by_id[x["closed_by"]].ts - m.ts <= 3600
        if j is not None and j not in matched_keys:
            cat = "wrong source picked (next to a missed key loop)"
        elif j is not None:
            cat = "another task next to a found key loop (unlabelled)"
        elif x["owner"] != "ME" and ctx.is_group(x["chat_id"]):
            cat = "not ME's: someone else's task in a group"
        elif x["owner"] != "ME" and m.is_me:
            cat = "ME's own ask or instruction to the other person"
        elif x["owner"] != "ME":
            cat = "the other person's own promise or update"
        elif x["chat_id"] not in key_chats and closed_fast:
            cat = "ask to ME settled within the hour, chat has no key loop"
        elif x["chat_id"] not in key_chats:
            cat = "ME's loop in a chat with no key loop"
        elif closed_fast:
            cat = "ME's loop settled within the hour, unlabelled"
        else:
            cat = "ME's loop, unlabelled, in a chat with key loops"
        cats[cat] += 1
        ids[cat].append(x["source_msg"])
    print("  by category (first match wins, in this order):")
    for cat, n in cats.most_common():
        print("    %4d  %s%s" % (n, cat, ("  " + " ".join(ids[cat][:40])) if show_ids else ""))

    # ---- false negatives
    shown = {i for ch in chs for i in ch.ids}
    marked = {i for ch in chs for i in ch.candidate_ids}
    raw_src = defaultdict(list)
    for x in raw0:
        raw_src[x["chat_id"]].append(x)
    fns = [(j, k) for j, k in enumerate(key) if j not in matched_keys]
    print("\nFalse negatives: %d of %d key loops" % (len(fns), len(key)))
    cats, ids = Counter(), defaultdict(list)
    for j, k in fns:
        s = k["source_msgs"][0]
        p = ctx.pos(s)
        turn = c.turn_of.get(s)
        near = [x for x in raw_src[k["chat_id"]] if abs(ctx.pos(x["source_msg"]) - p) <= NEAR]
        same_turn = [x for x in near if turn and x["source_msg"] in turn.msg_ids]
        if j in raw_matched:
            cat = "found by the model, removed by a rule"
        elif s not in shown:
            cat = "not shown to the model (outside every span)"
        elif same_turn:
            cat = "multi-message ask: model picked another line of the same turn"
        elif near:
            cat = "wrong source picked: model's loop is <= %d messages away" % NEAR
        elif s not in marked:
            cat = "shown unmarked (not a candidate), model gave nothing near"
        else:
            cat = "candidate shown, model gave nothing near"
        cats[cat] += 1
        ids[cat].append(s)
    for cat, n in cats.most_common():
        print("    %4d  %s  %s" % (n, cat, " ".join(ids[cat])))


def silent_family(c, types, cm):
    base = cand_mod.find(c, types=types, silent_family=False)
    more = cand_mod.find(c, types=types, silent_family=True)
    extra = [x for x in more if x.scope == "group:family-silent"]
    groups = Counter(x.chat_id for x in extra)
    _, ch0 = extract.plan(c, cm, types=types)
    old = with_overrides({"LOOP_SILENT_FAMILY_GROUPS": True})
    _, ch1 = extract.plan(c, cm, types=types)
    with_overrides(old)
    fam_silent = [cid for cid, s in cand_mod.chat_scope(c, types=types, silent_family=True).items() if s == "family-silent"]
    print("\nME-silent family groups: %d groups (%s)" % (len(fam_silent), " ".join(sorted(fam_silent))))
    print("  candidates %d -> %d (+%d, from %d groups); chunks %d -> %d; lines sent %d -> %d; est. tokens %d -> %d"
          % (len(base), len(more), len(extra), len(groups), len(ch0), len(ch1), sum(len(x.ids) for x in ch0),
             sum(len(x.ids) for x in ch1), sum(x.est_tokens for x in ch0), sum(x.est_tokens for x in ch1)))
    return fam_silent, extra


def status_table(c, before, after, key):
    """Status on matched loops, key -> ours, before and after the policy; then why the policy changed each one."""
    def conf(loops):
        return Counter((key[j]["status"], loops[i]["status"]) for i, j in match(loops, key).items())
    b, a = conf(before), conf(after)
    print("\nStatus on matched loops, key -> ours (before policy / after):")
    for k in sorted(set(b) | set(a)):
        print("    %-16s %3d / %-3d" % ("%s -> %s" % k, b[k], a[k]))
    wrong_done = lambda cm: sum(v for (ks, os_), v in cm.items() if ks == "open" and os_ != "open")
    print("  false closures (key open, ours done/dropped): %d -> %d" % (wrong_done(b), wrong_done(a)))
    why = Counter(w for x in after for w in x.get("policy_why", []) if not w.startswith("help "))
    helps = Counter(w.split(":")[0] + ":" + w.split(":")[1] for x in after for w in x.get("policy_why", []) if w.startswith("help "))
    print("  status reasons on all %d loops: %s" % (len(after), dict(why.most_common())))
    print("  help on open loops: %s" % dict(helps.most_common()))


def example_check(path):
    """The hand-labelled example's own loops, as if the model had found them, through every rule in order.
    A rule that drops or moves one of them contradicts the hand-labeller. Run for each accepted source."""
    c = build_corpus(*load_input(path))
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    key = json.loads((Path(path) / "answers" / "answers.json").read_text(encoding="utf-8"))["open_loops"]
    print("\nExample check (%s): the key's %d loops through the rules" % (path, len(key)))
    for which in ("first", "last"):
        marked = {x.msg_id for x in cand_mod.find(c, types=types)}
        loops = []
        for k in key:
            s = k["source_msgs"][0 if which == "first" else -1]
            m = c.by_id[s]
            loops.append({"source_msg": s, "chat_id": k["chat_id"], "ts": m.ts, "type": k["type"],
                          "owner": k["owner"] or "ME", "title": k.get("title") or "", "status": k["status"],
                          "closed_by": (k.get("closing_msgs") or [None])[0], "status_conf": 1.0,
                          "due": (k.get("due") or "")[:10] or None, "help": None, "help_conf": None,
                          "next_step": None, "needs_yes": None,
                          "marked": s in marked, "key_sources": set(k["source_msgs"]), "key": k})
        ctx = rules.Context(c, types, None, {})
        cur = loops
        problems = []
        for name, fn in rules.RULES:
            before = {id(x): x["source_msg"] for x in cur}
            cur = fn(c, [x for x in cur], ctx)
            after = {id(x) for x in cur}
            for x in loops:
                if id(x) in before and id(x) not in after:
                    problems.append("%s dropped %s" % (name, before[id(x)]))
                elif id(x) in after and x["source_msg"] != before[id(x)] and x["source_msg"] not in x["key_sources"]:
                    problems.append("%s moved %s to %s (not an accepted source)" % (name, before[id(x)], x["source_msg"]))
        for x in cur:
            k = x["key"]
            if x["status"] != k["status"]:
                problems.append("status %s -> %s on %s (%s)" % (k["status"], x["status"], x["source_msg"],
                                                                "; ".join(x.get("policy_why", []))))
            elif k["status"] == "open" and k.get("help") and x.get("help") != k["help"]:
                problems.append("help %s -> %s on %s (%s)" % (k["help"], x.get("help"), x["source_msg"],
                                                            "; ".join(x.get("policy_why", []))))
        print("  %s source of each loop: %d kept, %s" % (which, len(cur), "; ".join(problems) or
                                                         "no rule drops, misplaces or mislabels any (status and help too)"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--prompt", default=str(extract.PROMPT_PATH), help="the prompt file the cached run used")
    ap.add_argument("--chars-per-token", type=float, help="LOOP_CHARS_PER_TOKEN of the cached run")
    ap.add_argument("--chunk-tokens", type=int, help="LOOP_CHUNK_TOKENS of the cached run")
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL") or "nvidia/nemotron-3.5-super-vl:free")
    ap.add_argument("--reasoning", default=os.environ.get("COLDSTART_LLM_REASONING") or '{"enabled": false}')
    ap.add_argument("--v1-chunks", action="store_true",
                    help="chunk settings of the loops-v1 run (3.2 chars/token, 7000-token chunks, no group types)")
    ap.add_argument("--sent-chats", help="the cached run sent only these chats (evaluate.py --loop-chats); scores them")
    ap.add_argument("--score-chats", help="score only these chats' loops (both sides), e.g. to compare with a subset run")
    ap.add_argument("--ids", action="store_true", help="list FP source ids per category")
    ap.add_argument("--silent-family", action="store_true", help="measure ME-silent family groups (candidates only)")
    ap.add_argument("--example", default=str(ROOT / "example"), help="hand-labelled data for the rule check ('' = skip)")
    args = ap.parse_args(argv)
    global SCORE_CHATS
    if args.v1_chunks:
        config.LOOP_CHARS_PER_TOKEN, config.LOOP_CHUNK_TOKENS, config.LOOP_HEADER_GROUP_TYPE = 3.2, 7000, False
    sent = {x.strip() for x in args.sent_chats.split(",")} if args.sent_chats else None
    if args.score_chats or sent:
        SCORE_CHATS = {x.strip() for x in (args.score_chats or args.sent_chats).split(",")}
    if args.chars_per_token:
        config.LOOP_CHARS_PER_TOKEN = args.chars_per_token
    if args.chunk_tokens:
        config.LOOP_CHUNK_TOKENS = args.chunk_tokens

    chats, messages, seed, answers = check.load_input(args.input_dir)
    if answers is None:
        raise SystemExit("no answers in %s" % args.input_dir)
    c = build_corpus(*load_input(args.input_dir))
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    cm = circles_mod.circle_map(circles_mod.build(c, d, types))
    prompt = extract.load_prompt(args.prompt)
    from coldstart import pipeline
    os.environ["COLDSTART_LLM"] = "0"
    base = pipeline.build(chats, messages, seed)

    raw, chs, missing, vstats = replay(c, cm, types, prompt, args.model, json.loads(args.reasoning), sent)
    print("prompt %s, %d chunks (%d not in cache: %s), %d checked loops; model %s"
          % (prompt["version"], len(chs), len(missing), " ".join(missing) or "-", len(raw), args.model))
    if vstats:
        print("id checks: %s" % dict(vstats))
    dedup = dedupe_key.build(answers)
    keys = {"raw": answers, "dedup": dedup, "win7": window_sim.build(dedup, messages, 7)[0]}
    start_ts = window.window_start(c.now_ts)
    rows, snaps = run_steps(c, raw, types, start_ts, base, keys, messages, seed)
    print()
    print_steps(rows, list(keys))

    key = dedup["open_loops"]
    s7 = snaps[0][1]
    raw_matched = set(match(s7, key).values())
    final = snaps[-1][1]
    status_table(c, snaps[DEDUPE_STEP][1], final, key)
    fp_fn(c, final, key, chs, s7, raw_matched, types, args.ids)
    if args.silent_family:
        silent_family(c, types, cm)
    if args.example:
        example_check(args.example)
    return 0


if __name__ == "__main__":
    sys.exit(main())
