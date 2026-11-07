"""Open-loop candidates (plan 4.5 b): rules tuned for recall. The LLM filters next.

    cands = find(corpus)              -> [Candidate], in time order
    explain(corpus, msg_id)           -> why a message is or isn't a candidate (ids and cue words only)

A message is a candidate when all of these hold:
  1. it is in the window (coldstart/loops/window.py: scored_from minus the margin day);
  2. its chat is in scope: a 1:1 chat (or a group with at most LOOP_DIRECT_MAX_PARTICIPANTS people), or a
     group where ME has written at least once or is @-mentioned or named. Groups where ME is silent
     and never mentioned are skipped;
  3. in a group, it involves ME: ME wrote it, it @-mentions or names ME, or it is within
     LOOP_GROUP_NEAR_ME_MSGS messages and LOOP_GROUP_NEAR_ME_S seconds of a message by ME;
  4. it has text: not a bare media placeholder, not a forward, not only greetings / acks / emoji;
  5. it carries at least one cue: request, commitment, deadline (a due word, or a date word like
     "by"/"tak" next to a date timeparse finds), question, a date or clock time, or money. With
     LOOP_TURN_CUES, a message also takes the cues of the other messages in its turn, so the "Blue one"
     after "Need a new kettle" counts.

1:1 chats where ME is (almost) silent -- at least LOOP_ME_SILENT_MIN_MSGS messages, ME at most
LOOP_ME_SILENT_ME_SHARE of them (a vendor's offers, a shop's updates) -- keep only their last
LOOP_ME_SILENT_KEEP candidates that carry a LOOP_ME_SILENT_CUES cue (money, a deadline, a direct ask), so a
vendor chasing an unanswered payment still reaches the model but a feed doesn't fill whole requests (D14).

With LOOP_OCCASIONS, the first birthday / anniversary wish of each IST day in an in-scope group is a
candidate too, whether or not it involves ME (scope "group:occasion"). The dev key labels "wish X"
loops; the hand-labelled public example has none, so this is a switch.

Cue lists are in coldstart/lexicons/loop_cues.json. Nothing here reads `quoted_id`: the organisers
confirmed it is null in every dataset (FAQ, 4 Nov).
"""
import argparse
import json
import re
import sys
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
from typing import Dict, List

from .. import config, lexicon, text, timeparse
from . import window

CUE_CATEGORIES = ("request", "commitment", "deadline", "question", "time", "money")
_URL = re.compile(r"https?://\S+|www\.\S+")
_LETTER = re.compile(r"[^\W\d_]")
_ACK_PUNCT = re.compile(r"[^\w\s']+")


@dataclass
class Candidate:
    msg_id: str
    chat_id: str
    sender_id: str
    ts: int
    scope: str                      # direct | group:me | group:addressed | group:near-me | group:occasion
                                    # | group:family-silent
    cues: Dict[str, List[str]] = field(default_factory=dict)   # category -> matched cue words

    def cue_summary(self):
        return "; ".join("%s=%s" % (k, ",".join(v)) for k, v in self.cues.items())


# --------------------------------------------------------------------------- lexicon access
@lru_cache(maxsize=None)
def _lists():
    d = lexicon.load("loop_cues")
    out = {}
    for cat, spec in d.items():
        words = [w for lang, ws in spec.items() if lang != "patterns" for w in ws]
        pats = [re.compile(p) for p in spec.get("patterns", [])]
        out[cat] = (words, pats)
    return out


def reload():
    _lists.cache_clear()
    lexicon.reload()


def _ack_words():
    words, _ = _lists().get("skip_ack", ([], []))
    return sorted({text.fold(w) for w in words}, key=len, reverse=True)


# --------------------------------------------------------------------------- cue analysis
def cues_of(folded, ts):
    """Cue words found in an already-folded message text, by category (empty categories left out)."""
    L = _lists()
    out = {}
    for cat in CUE_CATEGORIES:
        words, pats = L.get(cat, ([], []))
        hits = lexicon.find(words, folded)
        hits += ["/%s/" % p.pattern for p in pats if p.search(folded)]
        if hits:
            out[cat] = hits
    dates = timeparse.resolve_all(folded, ts)
    if dates:
        words, _ = L.get("deadline_needs_date", ([], []))
        near = lexicon.find(words, folded)
        if near:
            out.setdefault("deadline", []).extend("%s+date" % w for w in near)
        out["date"] = sorted({folded[h.start:h.end] for h in dates})
    return out


def is_forward(m):
    words, pats = _lists().get("skip_forward", ([], []))
    if any(p.search(m.low) for p in pats) or lexicon.find(words, m.low):
        return True
    return (m.sender_id != "ME" and len(m.text) >= config.LOOP_FORWARD_MIN_CHARS
            and bool(_URL.search(m.low)))


def is_ack_only(m):
    """Nothing left after removing URLs, emoji/punctuation and greeting/ack phrases."""
    s = _URL.sub(" ", m.low)
    if not _LETTER.search(s):
        return True
    s = " " + " ".join(_ACK_PUNCT.sub(" ", s).split()) + " "
    for w in _ack_words():
        s = s.replace(" " + w + " ", " ")
        s = s.replace(" " + w + " ", " ")      # twice: "ok ok"
    return not _LETTER.search(s)


# --------------------------------------------------------------------------- chat scope
def _me_name_re(c):
    first = (c.me_name or "").split()
    if not first or len(first[0]) < 3 or not _LETTER.search(first[0]):
        return None
    return re.compile(r"(?<![^\W_])" + re.escape(text.fold(first[0])) + r"(?![^\W_])")


def addresses_me(c, m, name_re):
    return c.mentions_me(m) or bool(name_re and m.sender_id != "ME" and name_re.search(m.low))


def chat_scope(c, name_re=None, types=None, silent_family=None):
    """{chat_id: 'direct' | 'group' | 'family-silent' | None}. None = out of scope (a group where ME is silent
    and unmentioned). With silent_family (default config.LOOP_SILENT_FAMILY_GROUPS) and group types, such a
    group typed family is 'family-silent' instead: every message with a cue in it can be a candidate."""
    name_re = name_re if name_re is not None else _me_name_re(c)
    if silent_family is None:
        silent_family = config.LOOP_SILENT_FAMILY_GROUPS
    out = {}
    for cid, ch in c.chats.items():
        ms = c.by_chat.get(cid, [])
        if not ch.is_group or len(ch.participants) <= config.LOOP_DIRECT_MAX_PARTICIPANTS:
            out[cid] = "direct"
        elif any(m.is_me or addresses_me(c, m, name_re) for m in ms):
            out[cid] = "group"
        elif silent_family and types and getattr(types.get(cid), "type", None) == "family":
            out[cid] = "family-silent"
        else:
            out[cid] = None
    return out


def _near_me(ms, i, me_idx):
    """Is ms[i] within LOOP_GROUP_NEAR_ME_MSGS messages and LOOP_GROUP_NEAR_ME_S seconds of a ME message?"""
    k = bisect_left(me_idx, i)
    for j in (me_idx[k - 1] if k else None, me_idx[k] if k < len(me_idx) else None):
        if j is not None and abs(j - i) <= config.LOOP_GROUP_NEAR_ME_MSGS \
                and abs(ms[j].ts - ms[i].ts) <= config.LOOP_GROUP_NEAR_ME_S:
            return True
    return False


def is_occasion(m):
    words, pats = _lists().get("occasion", ([], []))
    return bool(any(p.search(m.low) for p in pats) or lexicon.find(words, m.low))


def _occasion_ids(c, scopes, start):
    """First wish of each IST day in each in-scope group, from someone other than ME."""
    if not config.LOOP_OCCASIONS:
        return set()
    out, seen = set(), set()
    for m in c.messages:
        if (m.ts >= start and scopes.get(m.chat_id) == "group" and not m.is_me and m.text
                and m.media is None and (m.chat_id, m.dt.date()) not in seen and is_occasion(m)):
            seen.add((m.chat_id, m.dt.date()))
            out.add(m.id)
    return out


def _turn_cues(c, m, force=False):
    """Cues of the other messages in m's turn, as 'category:word' (only with LOOP_TURN_CUES, or force)."""
    turn = c.turn_of.get(m.id)
    if not (config.LOOP_TURN_CUES or force) or not turn or len(turn.msg_ids) < 2:
        return []
    out = []
    for mid in turn.msg_ids:
        x = c.by_id[mid]
        if mid != m.id and x.media is None and x.text and not is_forward(x):
            for cat, ws in cues_of(x.low, x.ts).items():
                out.extend("%s:%s" % (cat, w) for w in ws)
    return list(dict.fromkeys(out))


# --------------------------------------------------------------------------- main entry
def _assess(c, m, scope, ms, i, me_idx, name_re, start, occasions):
    """(Candidate or None, reason it was skipped or None)."""
    if m.ts < start:
        return None, "before window"
    if scope is None:
        return None, "group where ME is silent and unmentioned"
    if m.id in occasions:
        return Candidate(m.id, m.chat_id, m.sender_id, m.ts, "group:occasion", {"occasion": ["wish"]}), None
    if scope == "direct":
        where = "direct"
    elif scope == "family-silent":
        where = "group:family-silent"
    elif m.is_me:
        where = "group:me"
    elif addresses_me(c, m, name_re):
        where = "group:addressed"
    elif _near_me(ms, i, me_idx):
        where = "group:near-me"
    else:
        return None, "group message not involving ME"
    if m.media is not None or not m.text:
        return None, "bare media"
    if is_forward(m):
        return None, "forward"
    if is_ack_only(m):
        return None, "greeting / ack / emoji only"
    cues = cues_of(m.low, m.ts)
    turn = _turn_cues(c, m)
    if turn:
        cues["turn"] = turn
    if not cues:
        return None, "no cue"
    return Candidate(m.id, m.chat_id, m.sender_id, m.ts, where, cues), None


def find(c, days=None, margin_days=None, types=None, silent_family=None):
    if not c.messages:
        return []
    start = window.window_start(c.now_ts, days, margin_days)
    name_re = _me_name_re(c)
    scopes = chat_scope(c, name_re, types, silent_family)
    occasions = _occasion_ids(c, scopes, start)
    out = []
    for cid in sorted(c.by_chat):
        ms = c.by_chat[cid]
        me_idx = [i for i, m in enumerate(ms) if m.is_me]
        for i, m in enumerate(ms):
            cand, _ = _assess(c, m, scopes.get(cid), ms, i, me_idx, name_re, start, occasions)
            if cand:
                out.append(cand)
    out = cap_me_silent(c, out)
    out.sort(key=lambda x: (x.ts, x.msg_id))
    return out


def me_silent_chats(c):
    """1:1 chats (incl. 2-person groups) with >= LOOP_ME_SILENT_MIN_MSGS messages, ME <= the share."""
    out = set()
    for cid, ms in c.by_chat.items():
        ch = c.chats.get(cid)
        if ch is None or (ch.is_group and len(ch.participants) > config.LOOP_DIRECT_MAX_PARTICIPANTS):
            continue
        if len(ms) >= config.LOOP_ME_SILENT_MIN_MSGS and sum(m.is_me for m in ms) <= config.LOOP_ME_SILENT_ME_SHARE * len(ms):
            out.add(cid)
    return out


def cap_me_silent(c, cands):
    """Candidates with ME-silent 1:1 chats cut to their last LOOP_ME_SILENT_KEEP cue-bearing ones (None = off)."""
    if config.LOOP_ME_SILENT_KEEP is None:
        return cands
    silent = me_silent_chats(c)
    if not silent:
        return cands
    keep = set()
    by_chat = {}
    for x in cands:
        if x.chat_id in silent and any(k in x.cues for k in config.LOOP_ME_SILENT_CUES):
            by_chat.setdefault(x.chat_id, []).append(x)
    for xs in by_chat.values():
        xs.sort(key=lambda x: (x.ts, x.msg_id))
        keep.update(x.msg_id for x in xs[-config.LOOP_ME_SILENT_KEEP:] if config.LOOP_ME_SILENT_KEEP > 0)
    return [x for x in cands if x.chat_id not in silent or x.msg_id in keep]


def explain(c, msg_id, days=None, margin_days=None):
    """Why msg_id is or isn't a candidate: ids, scope, skip reason and cue words. No message text."""
    m = c.by_id.get(msg_id)
    if m is None:
        return {"msg": msg_id, "error": "unknown id"}
    name_re = _me_name_re(c)
    scopes = chat_scope(c, name_re)
    scope = scopes.get(m.chat_id)
    ms = c.by_chat[m.chat_id]
    i = ms.index(m)
    me_idx = [j for j, x in enumerate(ms) if x.is_me]
    start = window.window_start(c.now_ts, days, margin_days)
    cand, why = _assess(c, m, scope, ms, i, me_idx, name_re, start, _occasion_ids(c, scopes, start))
    ch = c.chats[m.chat_id]
    turn = c.turn_of.get(m.id)
    return {
        "msg": m.id, "chat": m.chat_id,
        "chat_kind": "1:1" if not ch.is_group else "group(%d)" % len(ch.participants),
        "scope": scope, "sender": "ME" if m.is_me else "other", "kind": m.kind,
        "media": m.media, "chars": len(m.text), "words": len(m.text.split()),
        "candidate": cand is not None, "skipped": why,
        "cues": cues_of(m.low, m.ts) if m.text else {},
        "turn_size": len(turn.msg_ids) if turn else 1, "turn_cues": _turn_cues(c, m, force=True) if m.text else [],
        "occasion": bool(m.text) and is_occasion(m),
        "near_me": scope == "group" and _near_me(ms, i, me_idx),
        "chat_has_candidates": None,      # filled in by measure()
    }


# --------------------------------------------------------------------------- measurement CLI
def measure(c, key, days=None, margin_days=None):
    """Recall of candidates against a key's loops (a loop counts as found when any source is a candidate)."""
    cands = find(c, days, margin_days)
    ids = {x.msg_id for x in cands}
    since = window.scored_from(c.now_ts, days)
    loops = [l for l in key.get("open_loops", [])
             if l.get("source_msgs") and min(c.by_id[s].ts for s in l["source_msgs"] if s in c.by_id) >= since]
    found = [l for l in loops if ids & set(l["source_msgs"])]
    missed = [l for l in loops if not ids & set(l["source_msgs"])]
    chats = {x.chat_id for x in cands}
    # The LLM reads the whole window of every chat with a candidate, so a loop in such a chat is
    # still reachable: chat-level recall is the hard ceiling, message-level recall the hint quality.
    chat_found = [l for l in loops if any(c.by_id[s].chat_id in chats for s in l["source_msgs"] if s in c.by_id)]
    in_scored = [x for x in cands if x.ts >= since]
    start = window.window_start(c.now_ts, days, margin_days)
    pool = [m for m in c.messages if m.ts >= start]
    return {
        "scored_from": since, "window_start": start,
        "key_loops": len(loops), "found": len(found), "recall": len(found) / len(loops) if loops else None,
        "chat_found": len(chat_found),
        "candidates": len(cands), "candidates_in_scored_window": len(in_scored),
        "window_messages": len(pool), "window_text_messages": sum(1 for m in pool if m.has_text),
        "chats_with_candidates": len(chats),
        "window_messages_in_those_chats": sum(1 for m in pool if m.chat_id in chats),
        "by_scope": dict(Counter(x.scope for x in cands)),
        "by_cue": dict(Counter(k for x in cands for k in x.cues)),
        "only_cue": dict(Counter(next(iter(x.cues)) for x in cands if len(x.cues) == 1)),
        "missed": [l["source_msgs"] for l in missed], "chats": chats,
        "candidate_ids": ids,
    }


def main(argv=None):
    from ..corpus import build_corpus
    from ..io import load_input

    ap = argparse.ArgumentParser(description="Open-loop candidates: counts, and recall against a key.")
    ap.add_argument("input_dir")
    ap.add_argument("--key", help="answer key to measure recall against (e.g. data/keys/answers_dedup.json)")
    ap.add_argument("--days", type=int, help="scored window in days (default config.LOOP_SCORED_DAYS)")
    ap.add_argument("--margin", type=float, help="margin days before the window (default config)")
    ap.add_argument("--msg", action="append", default=[], help="explain one message id (repeatable)")
    args = ap.parse_args(argv)

    c = build_corpus(*load_input(args.input_dir))
    for mid in args.msg:
        print(json.dumps(explain(c, mid, args.days, args.margin), ensure_ascii=False))
    if args.msg:
        return
    if not args.key:
        cands = find(c, args.days, args.margin)
        print("%d candidates in %d chats" % (len(cands), len({x.chat_id for x in cands})))
        print("by scope:", dict(Counter(x.scope for x in cands)))
        return
    key = json.loads(open(args.key, encoding="utf-8").read())
    r = measure(c, key, args.days, args.margin)
    fmt = lambda ts: datetime.fromtimestamp(ts, config.IST).strftime("%Y-%m-%d %H:%M")
    print("window: scored from %s, candidates from %s (IST)" % (fmt(r["scored_from"]), fmt(r["window_start"])))
    print("recall: %d / %d key loops = %.3f (source is a candidate); %d / %d = %.3f (source's chat has a candidate)"
          % (r["found"], r["key_loops"], r["recall"] or 0, r["chat_found"], r["key_loops"],
             r["chat_found"] / r["key_loops"] if r["key_loops"] else 0))
    print("volume: %d candidates (%d in the scored window) of %d window messages (%d with text); "
          "%d chats, %d window messages in them"
          % (r["candidates"], r["candidates_in_scored_window"], r["window_messages"], r["window_text_messages"],
             r["chats_with_candidates"], r["window_messages_in_those_chats"]))
    print("by scope:", r["by_scope"])
    print("by cue category (a candidate can have several):", r["by_cue"])
    print("candidates with a single category:", r["only_cue"])
    print("missed (%d):" % len(r["missed"]))
    for srcs in r["missed"]:
        for s in srcs:
            e = explain(c, s, args.days, args.margin)
            e["chat_has_candidates"] = e["chat"] in r["chats"]
            print("  " + json.dumps(e, ensure_ascii=False))


if __name__ == "__main__":
    main()
