"""LLM loop extraction (plan 4.5 c-d): candidates -> chunks -> one request per chunk -> loops.

    loops, report = run(corpus, circles)           # output-shaped loops, plus counts for the log

The prompt is coldstart/prompts/loops_extract.md (its `version:` line is logged with every run). The
few-shot example in it is the public Meera data; nothing from dev goes into a prompt.

What is checked here, so the output never points at something the model wasn't given:
  - source_msg must be an id shown in that chunk, and at or after the loop window's start;
  - closed_by must be shown in the same chunk, in the same chat, and later than the source; otherwise
    it is dropped (null);
  - owner must be ME or a participant of the chat. An owner written as a display name instead of an id (S13: 6 of
    327 loops on the renamed dev copy, 0 on dev) becomes the one participant of that chat with that name; with
    no match, or two, the loop is dropped;
  - chat_id comes from the source message, never from the model; due comes from our timeparse on the
    model's due_text, never from a date the model computed, and only when due_text is really in that
    chat's lines of the chunk (else both are dropped).
Then coldstart/loops/verify.py runs the deterministic rules of plan 4.5 e (group owner, source choice,
dedupe) and, last, the asymmetric status/help policy of 4.5 f-g (coldstart/loops/policy.py).

A chunk the model didn't answer (failed, timed out, never sent because of the deadline / quota / no LLM at all,
or a reply where more than LOOP_FALLBACK_BAD_SHARE of the loops point at ids it wasn't shown) falls back to the
rules: its strongest candidates go out as open / leave loops (coldstart/loops/fallback.py, D15). A garbage
reply's loops that did pass the checks are kept too.

Env (dev only): COLDSTART_LOOP_CHATS=C01,C05 sends only those chats; COLDSTART_LOOP_MAX_CHUNKS=N sends
only the first N chunks. CLI: python -m coldstart.loops.extract data/dev --dry-run [--dump N]
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, time as dtime, timedelta
from pathlib import Path

from .. import config, text, timeparse
from ..llm_client import Client, DeadlineReached, LLMError, StopCalls
from . import candidates as cand_mod
from . import chunks as chunk_mod
from . import fallback
from . import verify as rules
from . import window

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "loops_extract.md"
TYPES = ("commitment", "followup", "deadline", "question")
STATUSES = ("open", "done", "dropped")
ACTIONS = ("assist", "remind", "leave")
_ID = re.compile(r"[A-Za-z]*\d+")


def _log(msg):
    print("loops: " + msg, file=sys.stderr)


# --------------------------------------------------------------------------- prompt
def load_prompt(path=PROMPT_PATH):
    """{'version': str, 'system': str, 'example_input': str, 'example_output': str, 'user': str}"""
    raw = Path(path).read_text(encoding="utf-8")
    first, rest = raw.split("\n", 1)
    if not first.startswith("version:"):
        raise ValueError("%s: first line must be 'version: ...'" % path)
    out = {"version": first.split(":", 1)[1].strip()}
    parts = re.split(r"^=== (\w+) ===\s*$", rest, flags=re.M)
    for name, body in zip(parts[1::2], parts[2::2]):
        out[name] = body.strip()
    missing = {"system", "example_input", "example_output", "user"} - set(out)
    if missing:
        raise ValueError("%s: missing sections %s" % (path, sorted(missing)))
    json.loads(out["example_output"])          # the example must itself be valid JSON
    return out


def end_label(c):
    return datetime.fromtimestamp(c.now_ts, config.IST).strftime("%a %d %b %Y, %H:%M")


def messages_for(prompt, chunk, end):
    return [
        {"role": "system", "content": prompt["system"]},
        {"role": "user", "content": prompt["example_input"]},
        {"role": "assistant", "content": prompt["example_output"]},
        {"role": "user", "content": prompt["user"].replace("{end}", end).replace("{transcript}", chunk.text)},
    ]


# --------------------------------------------------------------------------- reply parsing
def parse_reply(content):
    """The loops list from a reply. Tolerates code fences and text around the JSON; ValueError if unusable."""
    s = (content or "").strip()
    if not s:
        raise ValueError("empty reply")
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        d = json.loads(s)
    except ValueError:
        i, j = s.find("{"), s.rfind("}")
        if i < 0 or j <= i:
            raise ValueError("no JSON object")
        d = json.loads(s[i:j + 1])
    if isinstance(d, list):
        loops = d
    elif isinstance(d, dict) and isinstance(d.get("loops"), list):
        loops = d["loops"]
    else:
        raise ValueError("no 'loops' list")
    return [x for x in loops if isinstance(x, dict)]


def _clean_id(v):
    if not isinstance(v, str):
        return None
    m = _ID.search(v.strip().lstrip("*"))
    return m.group(0) if m else None


def _conf(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(1.0, f))


def _said_in_chat(c, chunk, chat_id, phrase):
    """Is `phrase` (folded, spaces squeezed) in a line of this chat shown in the chunk? The model must quote."""
    p = " ".join(text.fold(phrase).split())
    if not p:
        return False
    for i in chunk.ids:
        m = c.by_id.get(i)
        if m is not None and m.chat_id == chat_id and p in " ".join(m.low.split()):
            return True
    return False


def owner_from_name(c, chat, name):
    """The one non-ME participant of `chat` whose display name is `name` (or has it as a whole word), else None."""
    f = " ".join(text.fold(name).split())
    if not f or chat is None:
        return None
    hits = set()
    for m in c.by_chat.get(chat.chat_id, []):
        if m.is_me or not m.sender_name or m.sender_id not in chat.participants:
            continue
        n = " ".join(text.fold(text.clean(m.sender_name)).split())
        if f == n or (" " not in f and len(f) >= 3 and f in n.split()) or n.startswith(f + " "):
            hits.add(m.sender_id)
    return hits.pop() if len(hits) == 1 else None


def verify(c, raw, chunk, start_ts, stats):
    """Raw model loops of one chunk -> checked loop dicts (internal shape). Counts drops in `stats`."""
    shown = set(chunk.ids)
    out = []
    for r in raw:
        src = _clean_id(r.get("source_msg"))
        if not src or src not in shown or src not in c.by_id:
            stats["dropped_unknown_source"] += 1
            continue
        m = c.by_id[src]
        if m.ts < start_ts:
            stats["dropped_before_window"] += 1
            continue
        if not config.LOOP_EMIT_OCCASIONS and m.text and cand_mod.is_occasion(m):
            stats["dropped_occasion"] += 1
            continue
        ch = c.chats.get(m.chat_id)
        owner = r.get("owner")
        owner = owner.strip() if isinstance(owner, str) else ""
        if owner.upper() == "ME":
            owner = "ME"
        elif owner not in (ch.participants if ch else ()):
            pid = owner_from_name(c, ch, owner) if owner and not _ID.fullmatch(owner) else None
            if pid is None:
                stats["dropped_bad_owner"] += 1
                continue
            stats["owner_from_name"] = stats.get("owner_from_name", 0) + 1
            owner = pid
        title = " ".join(str(r.get("title") or "").split())[:140]
        if not title:
            stats["dropped_no_title"] += 1
            continue
        typ = r.get("type") if r.get("type") in TYPES else "commitment"
        status = r.get("status") if r.get("status") in STATUSES else "open"
        closed = _clean_id(r.get("closed_by"))
        if closed and not (closed in shown and closed in c.by_id and c.by_id[closed].chat_id == m.chat_id
                           and (c.by_id[closed].ts, closed) > (m.ts, src)):
            stats["closed_by_removed"] += 1
            closed = None
        due_text = r.get("due_text") if isinstance(r.get("due_text"), str) and r.get("due_text").strip() else None
        if due_text and not _said_in_chat(c, chunk, m.chat_id, due_text):
            stats["due_text_not_found"] = stats.get("due_text_not_found", 0) + 1
            due_text = None
        due = timeparse.resolve(due_text, m.ts) if due_text else None
        out.append({
            "source_msg": src, "chat_id": m.chat_id, "ts": m.ts, "type": typ, "owner": owner, "title": title,
            "due_text": due_text, "due": due.isoformat() if due else None, "status": status,
            "closed_by": closed if status != "open" else None, "status_conf": _conf(r.get("status_conf")),
            "help": r.get("help") if r.get("help") in ACTIONS else None, "help_conf": _conf(r.get("help_conf")),
            "loop_conf": _conf(r.get("loop_conf")),
            "next_step": r.get("next_step") if isinstance(r.get("next_step"), str) else None,
            "needs_yes": r.get("needs_yes") if isinstance(r.get("needs_yes"), bool) else None,
            "chunk": chunk.index, "marked": src in chunk.candidate_ids,
        })
    return out


# --------------------------------------------------------------------------- output shape
def _remind_at(due_iso):
    d = datetime.strptime(due_iso, "%Y-%m-%d").date() - timedelta(days=1)
    return datetime.combine(d, dtime(10, 0), config.IST).isoformat()


def to_output(x):
    """Internal loop -> schema.json open_loops item."""
    o = {"title": x["title"], "type": x["type"], "owner": x["owner"], "chat_id": x["chat_id"],
         "source_msg": x["source_msg"], "due": x["due"], "status": x["status"], "closed_by": x["closed_by"]}
    if x["status"] == "open":
        act = x["help"] or "leave"
        h = {"action": act}
        if act == "assist":
            if x["next_step"]:
                h["next_step"] = " ".join(x["next_step"].split())[:200]
            h["needs_yes"] = True if x["needs_yes"] is None else x["needs_yes"]
        elif act == "remind" and x.get("remind_at"):
            h["remind_at"] = x["remind_at"]
        elif act == "remind" and x["due"]:
            h["remind_at"] = _remind_at(x["due"])
        o["help"] = h
    else:
        o["help"] = None
    return o


# --------------------------------------------------------------------------- run
def _subset_env():
    chats = {s.strip() for s in os.environ.get("COLDSTART_LOOP_CHATS", "").split(",") if s.strip()}
    try:
        max_chunks = int(os.environ.get("COLDSTART_LOOP_MAX_CHUNKS", "") or 0)
    except ValueError:
        max_chunks = 0
    return chats or None, max_chunks or None


def plan(c, circles, chats=None, max_chunks=None, types=None):
    """(candidates sent, chunks) without calling anything."""
    cands = [x for x in cand_mod.find(c, types=types) if config.LOOP_EMIT_OCCASIONS or x.scope != "group:occasion"]
    chs = chunk_mod.build(c, cands, circles, chats=chats, types=types)
    if max_chunks:
        chs = chs[:max_chunks]
    return cands, chs


def run(c, circles, client=None, start=None, types=None):
    """Loops for the output, and a report dict (counts, tokens, prompt version). Never raises."""
    t0 = time.time()
    report = {"prompt_version": None, "chunks": 0, "chunks_ok": 0, "chunks_failed": 0, "chunks_garbage": 0,
              "chunks_fallback": 0, "fallback_loops": 0, "loops": 0}
    if not c.messages:
        return [], report
    prompt = load_prompt()
    report["prompt_version"] = prompt["version"]
    chats, max_chunks = _subset_env()
    if chats or max_chunks:
        _log("subset run: chats=%s max_chunks=%s" % (",".join(sorted(chats)) if chats else "all", max_chunks or "all"))
    cands, chs = plan(c, circles, chats, max_chunks, types)
    report.update(chunks=len(chs), candidates=len({i for x in chs for i in x.candidate_ids}),
                  est_tokens=sum(x.est_tokens for x in chs))
    if client is None:
        client = Client.from_env(start=start)
    start_ts = window.window_start(c.now_ts)
    if client is None:                     # no LLM configured: every chunk falls back to the rules
        fb = fallback.for_chunks(c, chs, cands)
        report.update(chunks_fallback=len(chs), fallback_loops=len(fb), loops=len(fb),
                      seconds=round(time.time() - t0, 1))
        return [to_output(x) for x in fb], report
    end = end_label(c)

    def one(ch):
        return client.chat(messages_for(prompt, ch, end), max_tokens=config.LOOP_MAX_TOKENS,
                           check=parse_reply, tag="loops/%s/%s" % (prompt["version"], ch.key))

    results = client.map(one, chs)
    stats = {k: 0 for k in ("dropped_unknown_source", "dropped_before_window", "dropped_occasion", "dropped_bad_owner",
                            "dropped_no_title", "closed_by_removed", "duplicate_source", "raw_loops",
                            "dropped_group_other_owner", "dropped_low_conf", "dropped_unmarked_source", "dropped_me_asked_other",
                            "source_moved", "merged_same_task", "due_text_not_found")}
    loops, fell, seen = [], [], set()
    for ch, res in zip(chs, results):
        if isinstance(res, Exception):
            report["chunks_failed"] += 1
            kind = "deadline" if isinstance(res, DeadlineReached) else ("stopped" if isinstance(res, StopCalls) else "failed")
            _log("%s %s: %s; falling back to its candidates" % (ch.key, kind, res))
            fell.append(ch)
            continue
        report["chunks_ok"] += 1
        if res.finish_reason == "length":
            _log("%s hit max_tokens: the reply may be cut short" % ch.key)
        raw = res.parsed if isinstance(res.parsed, list) else []
        stats["raw_loops"] += len(raw)
        bad0 = stats["dropped_unknown_source"] + stats["dropped_bad_owner"]
        loops.extend(verify(c, raw, ch, start_ts, stats))
        bad = stats["dropped_unknown_source"] + stats["dropped_bad_owner"] - bad0
        if raw and bad > config.LOOP_FALLBACK_BAD_SHARE * len(raw):
            report["chunks_garbage"] += 1
            _log("%s: %d of %d loops point at ids it wasn't shown or owners not in the chat; "
                 "falling back to its candidates" % (ch.key, bad, len(raw)))
            fell.append(ch)
        else:
            seen.update(ch.ids)            # the model saw these lines and decided
    loops = rules.apply(c, loops, types, start_ts, stats)
    taken = seen | {x["source_msg"] for x in loops} | {i for x in loops for i in x.get("merged", ())}
    fb = fallback.for_chunks(c, fell, cands, taken)
    report.update(chunks_fallback=len(fell), fallback_loops=len(fb))
    loops = sorted(loops + fb, key=lambda x: (x["ts"], x["source_msg"]))
    report.update(stats)
    report["loops"] = len(loops)
    report["llm"] = client.summary()
    report["seconds"] = round(time.time() - t0, 1)
    return [to_output(x) for x in loops], report


def format_report(r):
    u = r.get("llm") or {}
    lines = ["prompt %s: %d chunks (%d ok, %d failed, %d garbage), %d candidates sent, ~%d est. transcript tokens"
             % (r.get("prompt_version"), r.get("chunks", 0), r.get("chunks_ok", 0), r.get("chunks_failed", 0),
                r.get("chunks_garbage", 0), r.get("candidates", 0), r.get("est_tokens", 0))]
    if r.get("chunks_fallback"):
        lines.append("fallback: %d chunks -> %d rule loops (open / leave)" % (r["chunks_fallback"], r.get("fallback_loops", 0)))
    if u:
        lines.append("model %s: %d requests (%d ok, %d retries, %d rate-limited, %d errors), %d cache hits"
                     % (u["model"], u["requests"], u["ok"], u["retries"], u["rate_limited"], u["errors"], u["cache_hits"]))
        lines.append("tokens this run: %d prompt + %d completion (%d reasoning); cost %s; %.0fs in calls"
                     % (u["prompt_tokens"], u["completion_tokens"], u["reasoning_tokens"],
                        "$%.6f" % u["cost"] if u["cost"] is not None else "not reported", u["seconds_in_calls"]))
        if u["cache_hits"]:
            lines.append("from cache: %d prompt + %d completion tokens (what these replies cost when first made)"
                         % (u["cached_prompt_tokens"], u["cached_completion_tokens"]))
        if u.get("stopped"):
            lines.append("calls stopped: " + u["stopped"])
    if "raw_loops" in r:
        lines.append("loops: %d from the model -> %d kept; dropped: unknown source %d, before window %d, occasion %d, "
                     "bad owner %d (%d more given by name, resolved), no title %d, duplicate source %d; closed_by removed %d; "
                     "due_text not in chat %d"
                     % (r["raw_loops"], r["loops"] - r.get("fallback_loops", 0), r["dropped_unknown_source"], r["dropped_before_window"],
                        r["dropped_occasion"], r["dropped_bad_owner"], r.get("owner_from_name", 0), r["dropped_no_title"], r["duplicate_source"],
                        r["closed_by_removed"], r.get("due_text_not_found", 0)))
        lines.append("rules: dropped %d group loops owned by others, %d below loop_conf, %d unmarked sources, "
                     "%d ME-asked-other; "
                     "moved %d sources; merged %d same-task loops"
                     % (r.get("dropped_group_other_owner", 0), r.get("dropped_low_conf", 0), r.get("dropped_unmarked_source", 0),
                        r.get("dropped_me_asked_other", 0), r.get("source_moved", 0), r.get("merged_same_task", 0)))
    return "\n".join(lines)


# --------------------------------------------------------------------------- CLI
def main(argv=None):
    from .. import circles as circles_mod, contacts
    from ..corpus import build_corpus
    from ..io import load_input

    ap = argparse.ArgumentParser(description="Loop extraction: dry-run sizes, dump a chunk's prompt, or run it.")
    ap.add_argument("input_dir")
    ap.add_argument("--dry-run", action="store_true", help="chunk sizes and request count only; no calls")
    ap.add_argument("--dump", type=int, action="append", default=[],
                    help="write chunk N's full prompt to debug/ (gitignored); repeatable")
    args = ap.parse_args(argv)

    c = build_corpus(*load_input(args.input_dir))
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    cm = circles_mod.circle_map(circles_mod.build(c, d, types))
    prompt = load_prompt()
    chats, max_chunks = _subset_env()
    cands, chs = plan(c, cm, chats, max_chunks, types)
    fixed = sum(chunk_mod.est_tokens(prompt[k]) for k in ("system", "example_input", "example_output"))
    print("prompt %s: instructions + example ~%d tokens per request" % (prompt["version"], fixed))
    print("%d candidates -> %d chunks (= requests), %d lines; est. transcript tokens per chunk: %s"
          % (len(cands), len(chs), sum(len(x.ids) for x in chs), [x.est_tokens for x in chs]))
    print("est. prompt tokens for the run: %d" % sum(x.est_tokens + fixed for x in chs))
    for n in args.dump:
        if 0 <= n < len(chs):
            out = Path("debug") / ("loops-%s-chunk%02d.txt" % (prompt["version"], n))
            out.parent.mkdir(exist_ok=True)
            msgs = messages_for(prompt, chs[n], end_label(c))
            out.write_text("\n\n".join("##### %s\n%s" % (m["role"], m["content"]) for m in msgs), encoding="utf-8")
            print("wrote", out)
    if args.dry_run or args.dump:
        return 0
    loops, rep = run(c, cm, types=types)
    print(format_report(rep))
    print("%d loops" % len(loops))
    return 0


if __name__ == "__main__":
    sys.exit(main())
