"""Goal candidates (plan 4.6 step 1): rules only, over the whole input.

    cands = find(corpus)        # [Candidate], in time order

A message is *eligible* when it is part of ME's own conversation: ME wrote it, or it is in a 1:1 chat, or in a
small group ME writes in, or it @-mentions or quotes ME. Feeds (chats where ME almost never writes), forwards
(someone else's long message with a link) and broadcasts (the same long text in several chats) are not.

Birthday and festival wishes are not eligible either.

An eligible message is a *candidate* when it has an aspiration cue ("want to", "target", "by March"), a topic cue
(gym, invest, tiles, admission, hire, trip: lexicons/goal_cues.json), or a recurring word: a non-stopword that
ME's conversation uses on at least GOAL_RECUR_DAYS distinct days, but not on most days and not in many chats
(those are filler). Recurrence is what makes a goal different from an errand, and catches the topics no cue
list can know (a product's name, a child's name, a broker's name).
"""
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import FrozenSet, Tuple

from .. import config, lexicon
from ..loops.candidates import is_occasion

_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
_URL = re.compile(r"https?://|www\.")


@dataclass
class Candidate:
    msg: object                       # corpus.Message
    aspiration: Tuple[str, ...]       # cues found
    areas: Tuple[str, ...]            # topic areas whose cues it has, most hits first
    recurring: FrozenSet[str]         # its recurring words
    words: FrozenSet[str] = field(default_factory=frozenset)   # all its non-stopwords

    @property
    def id(self):
        return self.msg.id

    @property
    def area(self):
        return self.areas[0] if self.areas else None

    def rank(self, area=None):
        """Which lines of a cluster to show first: plans, cues of the cluster's own area, ME's own words,
        recurring topic words, and a line long enough to say something."""
        topic = (config.GOAL_RANK_TOPIC if area and area in self.areas
                 else config.GOAL_RANK_OTHER_TOPIC if self.areas else 0.0)
        return (config.GOAL_RANK_ASPIRATION * bool(self.aspiration) + topic + config.GOAL_RANK_ME * self.msg.is_me
                + config.GOAL_RANK_RECURRING * min(3, len(self.recurring))
                + config.GOAL_RANK_SUBSTANCE * (len(self.msg.text) >= config.GOAL_SUBSTANCE_CHARS))


def cues():
    d = lexicon.load("goal_cues")
    asp = [x for k, v in d["aspiration"].items() if k != "patterns" for x in v]
    pats = [re.compile(p) for p in d["aspiration"].get("patterns", [])]
    return asp, pats, d["topics"], frozenset(d.get("stopwords", []))


def words(m, stop):
    return frozenset(w for w in _WORD.findall(m.low) if w not in stop)


class Scope:
    """Which messages count as ME's own conversation (see the module doc)."""

    def __init__(self, c):
        self.c = c
        total, mine = Counter(), Counter()
        for m in c.messages:
            total[m.chat_id] += 1
            mine[m.chat_id] += m.is_me
        self.me_writes = mine
        self.feeds = {k for k, n in total.items()
                      if n >= config.GOAL_FEED_MIN_MSGS and mine[k] <= config.GOAL_FEED_ME_SHARE * n}
        chats_of = defaultdict(set)
        for m in c.messages:
            if len(m.low) >= config.GOAL_BROADCAST_MIN_CHARS:
                chats_of[m.low].add(m.chat_id)
        self.broadcast = {b for b, s in chats_of.items() if len(s) >= config.GOAL_BROADCAST_MIN_CHATS}

    def eligible(self, m):
        c = self.c
        if not m.has_text or m.chat_id in self.feeds or m.low in self.broadcast or is_occasion(m):
            return False
        if not m.is_me and _URL.search(m.low) and len(m.low) > config.GOAL_FORWARD_MIN_CHARS:
            return False
        if m.is_me:
            return True
        ch = c.chats.get(m.chat_id)
        n = len(ch.participants) if ch else 0
        if n <= 2:
            return True
        if n <= config.GOAL_GROUP_MAX_PARTICIPANTS and self.me_writes[m.chat_id] > 0:
            return True
        if c.mentions_me(m):
            return True
        q = c.quoted(m)
        return bool(q and q.is_me)


def recurring_words(msgs, stop):
    """Words of ME's conversation that recur: >= GOAL_RECUR_DAYS distinct days, but not filler."""
    days, chats = defaultdict(set), defaultdict(set)
    all_days = set()
    for m in msgs:
        d = m.dt.date()
        all_days.add(d)
        for w in words(m, stop):
            days[w].add(d)
            chats[w].add(m.chat_id)
    max_days = max(config.GOAL_RECUR_DAYS, config.GOAL_RECUR_MAX_DAY_SHARE * len(all_days))
    return frozenset(w for w, ds in days.items()
                     if config.GOAL_RECUR_DAYS <= len(ds) <= max_days and len(chats[w]) <= config.GOAL_RECUR_MAX_CHATS)


def find(c, scope=None):
    """Candidates in time order, plus the idf of every word in eligible messages (for clustering)."""
    asp, pats, topics, stop = cues()
    scope = scope or Scope(c)
    msgs = [m for m in c.messages if scope.eligible(m)]
    rec = recurring_words(msgs, stop)
    df = Counter()
    out = []
    for m in msgs:
        ws = words(m, stop)
        df.update(ws)
        a = tuple(lexicon.find(asp, m.low)) + tuple(p.pattern for p in pats if p.search(m.low))
        hits = [(len(lexicon.find(v, m.low)), i, area) for i, (area, v) in enumerate(topics.items())]
        areas = tuple(area for n, i, area in sorted((h for h in hits if h[0]), key=lambda h: (-h[0], h[1])))
        r = ws & rec
        if a or areas or r:
            out.append(Candidate(m, a, areas, r, ws))
    n = max(1, len(msgs))
    idf = {w: math.log(n / k) for w, k in df.items()}
    return out, idf


def stats(c):
    """Aggregate counts only (safe for logs)."""
    scope = Scope(c)
    cands, _ = find(c, scope)
    return {"messages": len(c.messages), "eligible": sum(scope.eligible(m) for m in c.messages),
            "feeds": len(scope.feeds), "candidates": len(cands),
            "with_aspiration": sum(bool(x.aspiration) for x in cands), "with_topic": sum(bool(x.areas) for x in cands)}
