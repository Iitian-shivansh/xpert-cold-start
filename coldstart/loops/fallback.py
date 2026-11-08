"""Slim per-chunk fallback (D11 point 3, plan 4.5 h): loops from the rules alone, for chunks the model didn't answer.

    loops = for_chunks(corpus, chunks, candidates, skip_ids)   # internal loop dicts, status open, help leave

A chunk falls back when its request failed (HTTP errors, timeouts, a reply that never parsed), was never sent
(the deadline, a used-up quota, no LLM configured at all), or came back as garbage (most of its loops point at
ids it wasn't shown). Its strongest candidates then go out as loops:

  - "strongest" = the candidate carries at least one action cue (LOOP_FALLBACK_CUES: request, commitment,
    deadline, money). Question-only and time-only lines are left out. Measured in S13 on dev and on the
    hand-labelled Meera example: per-cue precision differs between them (commitment 0.04 on dev, 0.86 on Meera),
    so there are no per-cue weights, only this one filter;
  - always status "open", help "leave", closed_by null. check.py: an open loop can't cost anything on "loops
    closed" (only a false done/dropped does) and "leave" can't cost anything on help, so a partial failure
    loses precision on "loops found" and nothing else;
  - a candidate the model was shown in a chunk that did answer is skipped: the model saw it and decided;
  - title from a template plus the line itself, type and owner from the cues (neither is scored).

Deterministic: candidates in (ts, id) order, no randomness, no LLM.
"""
from .. import config

_LEAD = (
    # (cue, ME wrote it, title prefix, type)
    ("money", None, "Settle payment", "commitment"),
    ("deadline", None, "Due", "deadline"),
    ("commitment", True, "Do as promised", "commitment"),
    ("commitment", False, "Follow up on their promise", "followup"),
    ("request", True, "Follow up on request", "followup"),
    ("request", False, "Do as asked", "commitment"),
)


def is_strong(x):
    cues = config.LOOP_FALLBACK_CUES
    return cues is None or any(k in x.cues for k in cues)


def _snippet(m, n=100):
    s = " ".join((m.text or "").split())
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _shape(c, x):
    m = c.by_id[x.msg_id]
    prefix, typ = "Follow up", "followup"
    for cue, by_me, p, t in _LEAD:
        if cue in x.cues and (by_me is None or by_me == m.is_me):
            prefix, typ = p, t
            break
    ch = c.chats.get(m.chat_id)
    owner = "ME"
    # Someone else's promise in a 1:1: they owe it. Everything else ME has to act on.
    if not m.is_me and typ == "followup" and ch is not None and not ch.is_group:
        owner = m.sender_id
    title = ("%s: %s" % (prefix, _snippet(m))).strip()
    return typ, owner, title[:140]


def loop_for(c, x, chunk_index=None):
    """One candidate -> an internal loop dict (the shape extract.verify produces), open / leave."""
    m = c.by_id[x.msg_id]
    typ, owner, title = _shape(c, x)
    return {
        "source_msg": x.msg_id, "chat_id": m.chat_id, "ts": m.ts, "type": typ, "owner": owner, "title": title,
        "due_text": None, "due": None, "status": "open", "closed_by": None, "status_conf": None,
        "help": "leave", "help_conf": None, "loop_conf": None, "next_step": None, "needs_yes": None,
        "chunk": chunk_index, "marked": True, "fallback": True,
    }


def for_chunks(c, chunks, candidates, skip_ids=()):
    """Fallback loops for these chunks' strongest candidates, minus `skip_ids`, one per source, in time order."""
    if not config.LOOP_FALLBACK:
        return []
    by_id = {x.msg_id: x for x in candidates}
    skip, seen, out = set(skip_ids), set(), []
    for ch in chunks:
        for i in ch.candidate_ids:
            x = by_id.get(i)
            if x is None or i in skip or i in seen or i not in c.by_id or not is_strong(x):
                continue
            seen.add(i)
            out.append(loop_for(c, x, ch.index))
    return sorted(out, key=lambda x: (x["ts"], x["source_msg"]))
