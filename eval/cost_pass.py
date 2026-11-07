"""Cost pass: where the tokens of one run go, and which of them earn nothing. 0 requests.

    py eval/cost_pass.py data/dev [--model ID] [--reasoning JSON] [--synth data/synth/6w]

Replays the current dev run from the LLM cache (a miss is reported, never called) and prints:
  1. usage.jsonl history by stage (every real call ever made, all prompt versions);
  2. the current run by stage: loop chunks vs the goals request, real prompt / completion / reasoning
     tokens from the cached usage, call seconds from usage.jsonl;
  3. waste in the loop chunks: the fixed instructions + example repeated per request, lines sent twice
     (split pieces overlap), context before the loop window, chats that never produce a loop (neither ours
     nor the key's), cut bodies and media lines;
  4. the same sizes for a synthetic 6-week input (--synth), from the planner only.
Real token counts are split between parts by character share of the request.
"""
import argparse
import json
import os
import sys
from collections import Counter, defaultdict

from _common import ROOT, check
import dedupe_key

from coldstart import circles as circles_mod, config, contacts
from coldstart.corpus import build_corpus
from coldstart.io import load_input
from coldstart.llm_client import Client, LLMError
from coldstart.goals import extract as gx
from coldstart.loops import chunks as chunk_mod, extract as lx, window

DEFAULT_MODEL = "nvidia/nemotron-3.5-super-vl:free"


def usage_rows():
    p = ROOT / "usage.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def stage_of(tag):
    parts = (tag or "untagged").split("/")
    return "/".join(parts[:2]) if len(parts) > 1 else parts[0]


def history(rows):
    by = defaultdict(lambda: Counter())
    for r in rows:
        k = (r.get("model", "?").split("/")[-1], stage_of(r.get("tag")))
        b = by[k]
        b["calls"] += 1
        b["prompt"] += r.get("prompt_tokens") or 0
        b["completion"] += r.get("completion_tokens") or 0
        b["reasoning"] += r.get("reasoning_tokens") or 0
        b["seconds"] += r.get("seconds") or 0
        b["length_cut"] += r.get("finish_reason") == "length"
    print("== 1. usage.jsonl history (%d real calls)" % len(rows))
    print("%-40s %-18s %5s %9s %9s %9s %7s %4s" % ("model", "stage", "calls", "prompt", "complet.", "reason.", "secs", "cut"))
    for (m, s), b in sorted(by.items()):
        print("%-40s %-18s %5d %9d %9d %9d %7.0f %4d" % (m[:40], s, b["calls"], b["prompt"], b["completion"],
                                                         b["reasoning"], b["seconds"], b["length_cut"]))


def seconds_by_tag(rows, model):
    """Latest real call time per tag for this model (a cached reply has no time of its own)."""
    out = {}
    for r in rows:
        if r.get("model") == model and r.get("tag"):
            out[r["tag"]] = r.get("seconds")
    return out


def chars(msgs):
    return sum(len(m["content"]) for m in msgs)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--model", default=os.environ.get("LLM_MODEL") or DEFAULT_MODEL)
    ap.add_argument("--reasoning", default=None, help="JSON; default: config.LLM_REASONING_BY_MODEL")
    ap.add_argument("--synth", default=str(ROOT / "data" / "synth" / "6w"), help="'' to skip")
    args = ap.parse_args(argv)
    os.environ["COLDSTART_LLM"] = "0"

    rows = usage_rows()
    history(rows)
    secs = seconds_by_tag(rows, args.model)

    chats, messages, seed, answers = check.load_input(args.input_dir)
    c = build_corpus(*load_input(args.input_dir))
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    cm = circles_mod.circle_map(circles_mod.build(c, d, types))
    kw = {"reasoning": json.loads(args.reasoning)} if args.reasoning else {}
    client = Client("http://cache-only.invalid", "unused", args.model, cache_only=True, **kw)

    # ---------------------------------------------------------------- loop chunks
    prompt = lx.load_prompt()
    cands, chs = lx.plan(c, cm, types=types)
    end = lx.end_label(c)
    start_ts = window.window_start(c.now_ts)
    fixed_chars = sum(len(prompt[k]) for k in ("system", "example_input", "example_output"))
    fixed_chars += len(prompt["user"].replace("{transcript}", ""))
    tot = Counter()
    per_chunk = []
    raw_by_chat = Counter()
    missing = []
    for ch in chs:
        msgs = lx.messages_for(prompt, ch, end)
        tag = "loops/%s/%s" % (prompt["version"], ch.key)
        try:
            r = client.chat(msgs, max_tokens=config.LOOP_MAX_TOKENS, check=lx.parse_reply, tag=tag)
        except LLMError:
            missing.append(ch.key)
            continue
        u = r.usage or {}
        pt, ct = u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0
        rt = ((u.get("completion_tokens_details") or {}).get("reasoning_tokens")) or 0
        share = fixed_chars / chars(msgs)
        st = Counter()
        checked = lx.verify(c, r.parsed, ch, start_ts, st)
        for x in checked:
            raw_by_chat[x["chat_id"]] += 1
        per_chunk.append((ch, pt, ct, rt, share, secs.get(tag), len(r.parsed), len(checked), r.finish_reason))
        tot.update(prompt=pt, completion=ct, reasoning=rt, fixed=round(pt * share))
    tpt = tot["prompt"] / max(1, sum(len(x.text) for x, *_ in per_chunk))   # real tokens per transcript char

    # ---------------------------------------------------------------- goals request
    gprompt = gx.load_prompt(gx.PROMPT_PATH)
    _, clusters = gx.plan(c)
    gmsgs = gx.messages_for(gprompt, c, clusters)
    g = None
    try:
        g = client.chat(gmsgs, max_tokens=config.GOAL_MAX_TOKENS, check=gx.parse_reply,
                        tag="goals/%s" % gprompt["version"])
    except LLMError:
        missing.append("goals")
    gu = (g.usage or {}) if g else {}
    gfixed = sum(len(gprompt[k]) for k in ("system", "example_input", "example_output")) + len(
        gprompt["user"].split("{clusters}")[0])
    gshare = gfixed / chars(gmsgs)
    gtag_secs = secs.get("goals/%s" % gprompt["version"])

    print("\n== 2. current dev run, %s (cache replay; %s not cached)" % (args.model, " ".join(missing) or "nothing"))
    print("loop chunks: %d requests, %d candidates, %d lines" % (len(chs), len(cands), sum(len(x.ids) for x in chs)))
    print("%-30s %7s %7s %7s %6s %5s %5s %5s %s" % ("chunk", "prompt", "fixed", "compl.", "reas.", "secs", "raw", "kept", "finish"))
    for ch, pt, ct, rt, share, s, nraw, nk, fin in per_chunk:
        print("%-30s %7d %7d %7d %6d %5s %5d %5d %s" % (ch.key[:30], pt, pt * share, ct, rt,
                                                       "%.0f" % s if s else "-", nraw, nk, fin))
    gpt, gct = gu.get("prompt_tokens") or 0, gu.get("completion_tokens") or 0
    allp, allc = tot["prompt"] + gpt, tot["completion"] + gct
    print("\n%-14s %8s %6s %8s %6s %10s %s" % ("stage", "prompt", "%", "complet.", "%", "fixed part", "slowest call"))
    slow = max([x[5] for x in per_chunk if x[5]] or [0])
    print("%-14s %8d %5.0f%% %8d %5.0f%% %10d %.0fs" % ("loop chunks", tot["prompt"], 100 * tot["prompt"] / max(1, allp),
                                                        tot["completion"], 100 * tot["completion"] / max(1, allc), tot["fixed"], slow))
    print("%-14s %8d %5.0f%% %8d %5.0f%% %10d %s" % ("goals (1 req)", gpt, 100 * gpt / max(1, allp), gct,
                                                     100 * gct / max(1, allc), gpt * gshare,
                                                     "%.0fs" % gtag_secs if gtag_secs else "-"))
    print("%-14s %8d %6s %8d   (%d messages in the input: %.0f prompt + %.0f completion tokens per 1k msgs)"
          % ("total", allp, "", allc, len(messages), 1000 * allp / len(messages), 1000 * allc / len(messages)))
    print("goals: %d clusters, %d lines; finish %s" % (len(clusters), sum(len(k.shown) for k in clusters),
                                                     g.finish_reason if g else "-"))

    # ---------------------------------------------------------------- waste
    print("\n== 3. waste in the loop chunks (tokens are real prompt tokens split by character share)")
    print("a) instructions + example sent with every request: %d of %d prompt tokens (%.0f%%), %d per request"
          % (tot["fixed"], tot["prompt"], 100 * tot["fixed"] / max(1, tot["prompt"]), tot["fixed"] / max(1, len(per_chunk))))
    seen = Counter()
    for ch in chs:
        for line in ch.text.splitlines():
            if "|" in line and line.lstrip("*")[:1] == "M":
                seen[line.lstrip("*").split("|", 1)[0]] += 1
    dup = {i: n for i, n in seen.items() if n > 1}
    dup_chars = 0
    for ch in chs:
        for line in ch.text.splitlines():
            i = line.lstrip("*").split("|", 1)[0]
            if i in dup:
                dup_chars += len(line) * (dup[i] - 1) / dup[i]
    print("b) overlap: %d message ids shown more than once (%d extra lines, ~%d tokens)"
          % (len(dup), sum(n - 1 for n in dup.values()), dup_chars * tpt))
    pre_lines = pre_chars = after_lines = 0
    cut = media = 0
    head_chars = 0
    for ch in chs:
        for line in ch.text.splitlines():
            if line.startswith("### ") or line.startswith("people: "):
                head_chars += len(line) + 1
                continue
            i = line.lstrip("*").split("|", 1)[0]
            m = c.by_id.get(i)
            if not m:
                continue
            if m.ts < start_ts:
                pre_lines += 1
                pre_chars += len(line) + 1
            if line.endswith("…"):
                cut += 1
            if m.media is not None:
                media += 1
    print("c) context from before the loop window: %d lines, ~%d tokens (wanted: what an ask refers to)"
          % (pre_lines, pre_chars * tpt))
    print("d) chat headers + people lines: ~%d tokens" % (head_chars * tpt))
    print("e) bodies cut at %d chars: %d lines; media-only lines: %d" % (config.LOOP_LINE_MAX_CHARS, cut, media))

    key = dedupe_key.build(answers)["open_loops"] if answers else []
    key_by_chat = Counter(x["chat_id"] for x in key)
    chat_chars = Counter()
    chat_lines = Counter()
    chat_cands = Counter()
    for ch in chs:
        cur = None
        for line in ch.text.splitlines():
            if line.startswith("### "):
                cur = line[4:].split(" |", 1)[0]
            if cur:
                chat_chars[cur] += len(line) + 1
                if "|" in line and line.lstrip("*")[:1] == "M":
                    chat_lines[cur] += 1
                    chat_cands[cur] += line.startswith("*")
    dead = [cid for cid in chat_chars if not raw_by_chat[cid] and not key_by_chat[cid]]
    ours_only = [cid for cid in chat_chars if raw_by_chat[cid] and not key_by_chat[cid]]
    dead_tok = sum(chat_chars[x] for x in dead) * tpt
    print("f) chats sent: %d. No loop from the model and none in the key: %d chats, %d lines, %d candidates, ~%d tokens "
          "(%.0f%% of transcript tokens)" % (len(chat_chars), len(dead), sum(chat_lines[x] for x in dead),
                                            sum(chat_cands[x] for x in dead), dead_tok,
                                            100 * dead_tok / max(1, tot["prompt"] - tot["fixed"])))
    print("   model loops but none in the key: %d chats, ~%d tokens; key loops in chats not sent: %d"
          % (len(ours_only), sum(chat_chars[x] for x in ours_only) * tpt,
             sum(n for cid, n in key_by_chat.items() if cid not in chat_chars)))
    by_type = Counter()
    for cid in dead:
        t = getattr(types.get(cid), "type", None) if cid in types else None
        kind = ("group:" + (t or "?")) if c.chats[cid].is_group and len(c.chats[cid].participants) > 2 else "1:1"
        by_type[kind] += chat_chars[cid] * tpt
    print("   those dead chats by kind (tokens): %s" % ", ".join("%s %d" % kv for kv in by_type.most_common()))
    lines_per_cand = sum(chat_lines.values()) / max(1, sum(chat_cands.values()))
    print("g) lines per candidate: %.1f (context %d before / %d after, merge gap %d)"
          % (lines_per_cand, config.LOOP_CTX_BEFORE, config.LOOP_CTX_AFTER, config.LOOP_SPAN_MERGE_GAP))
    rs = tot["reasoning"]
    print("h) completion: %d tokens, of which reasoning %d; %d chunks cut at max_tokens"
          % (tot["completion"], rs, sum(1 for x in per_chunk if x[8] == "length")))

    # ---------------------------------------------------------------- 6-week projection
    if args.synth and os.path.isdir(args.synth):
        sc = build_corpus(*load_input(args.synth))
        sd = contacts.build_dossiers(sc)
        st = contacts.type_groups(sc, sd)
        scm = circles_mod.circle_map(circles_mod.build(sc, sd, st))
        _, schs = lx.plan(sc, scm, types=st)
        _, scl = gx.plan(sc)
        sg = gx.messages_for(gprompt, sc, scl)
        fixed_tok = tot["fixed"] / max(1, len(per_chunk))
        loop_tok = sum(len(x.text) for x in schs) * tpt + fixed_tok * len(schs)
        g_tok = chars(sg) * (gpt / max(1, chars(gmsgs)))
        print("\n== 4. synthetic 6-week input %s (%d messages): planner only, tokens scaled from dev's real counts"
              % (os.path.relpath(args.synth, ROOT), len(sc.messages)))
        print("loop chunks %d, ~%d prompt tokens; goals 1 request, ~%d prompt tokens (%d clusters); "
              "completion at dev's rate ~%d" % (len(schs), loop_tok, g_tok, len(scl),
                                                tot["completion"] / max(1, len(per_chunk)) * len(schs) + gct))
        print("per 1k msgs: ~%.0f prompt tokens" % (1000 * (loop_tok + g_tok) / len(sc.messages)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
