"""Who is @<digits>?  Resolves every mention handle to a person id, and finds ME's handles.

A person can show up under more than one handle (phone number in some groups, a WhatsApp LID in
others), so ME's handles are a set.

For each handle h and each person p in any chat where h is mentioned:

    score(h, p) = coverage + REPLY_WEIGHT * replies - SELF_PENALTY * self_mentions

  coverage       number of chats mentioning h that p belongs to. ME belongs to every chat, so
                 a handle mentioned across many groups with no other common member is ME's.
  replies        mentions of h after which p is among the first K speakers within the window.
                 This is what decides a handle mentioned in only one group.
  self_mentions  mentions of h that p wrote. People rarely @ themselves.

The top person wins only by a margin of HANDLE_MIN_MARGIN; otherwise the handle stays unresolved.
Chats with two participants add no coverage (minus the mentioner, only ME is left, so they
"prove" ME by construction), and a handle needs HANDLE_MIN_MENTIONS mentions to resolve at all.
In dev, before these two rules, a single mention in a 2-member group was resolved to ME.
Ties go nowhere rather than to ME, because "addressed to ME" feeds the loop candidates and a
false positive there costs precision.
"""
from collections import defaultdict

from . import config


def resolve(c):
    """Return ({handle: person_id}, {ME's handles}) for a Corpus."""
    mentions = defaultdict(list)      # handle -> [(chat_id, index in chat, message)]
    for cid, ms in c.by_chat.items():
        for i, m in enumerate(ms):
            for h in dict.fromkeys(m.mentions):
                mentions[h].append((cid, i, m))

    owner = {}
    for h in sorted(mentions):
        rows = mentions[h]
        if len(rows) < config.HANDLE_MIN_MENTIONS:
            continue
        score = defaultdict(float)
        for cid in sorted({cid for cid, _, _ in rows}):
            parts = c.chats[cid].participants
            if len(parts) <= 2:
                continue    # minus the mentioner only ME is left, by construction: no evidence
            for p in parts:
                score[p] += 1.0
        for cid, i, m in rows:
            score[m.sender_id] -= config.HANDLE_SELF_PENALTY
            for p in _first_speakers(c.by_chat[cid], i):
                score[p] += config.HANDLE_REPLY_WEIGHT
        ranked = sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))
        if not ranked:
            continue
        best, s1 = ranked[0]
        s2 = ranked[1][1] if len(ranked) > 1 else 0.0
        if s1 > 0 and s1 - s2 >= config.HANDLE_MIN_MARGIN:
            owner[h] = best
    return owner, {h for h, p in owner.items() if p == "ME"}


def _first_speakers(ms, i):
    """The first K distinct senders (other than the mentioner) within the window after ms[i]."""
    m0, out = ms[i], []
    for m in ms[i + 1:]:
        if m.ts - m0.ts > config.HANDLE_REPLY_WINDOW_S or len(out) >= config.HANDLE_REPLY_FIRST_K:
            break
        if m.sender_id != m0.sender_id and m.sender_id not in out:
            out.append(m.sender_id)
    return out
