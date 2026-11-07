"""Deterministic goal clusters (plan 4.6 step 2).

    clusters = build(corpus, candidates, idf)     # [Cluster], best first, at most GOAL_MAX_CLUSTERS

1. A candidate with a topic cue goes to (its chat, its top area). Goals live mostly inside one conversation, and
   a busy chat (the spouse's) holds several, which the area keeps apart.
2. A candidate with no topic cue joins the cluster of its own chat whose recurring words it shares most
   (idf-weighted); with none in common it goes to (its chat, no area).
3. Clusters of the same area in different chats merge when their recurring words overlap (idf-weighted Jaccard
   >= GOAL_MERGE_JACCARD): one effort talked about with several people (a rollout across client chats).
4. Rank by breadth: distinct days, then aspiration cues, ME's own messages and chats. A no-area cluster ranks
   lower: it is what is left of a chat once its topics are taken out.
5. Each cluster shows at most GOAL_LINES_PER_CLUSTER lines, best-ranked first (Candidate.rank) but at most
   GOAL_LINES_PER_DAY from one day, so a topic that runs for weeks is shown across its weeks. Only shown lines can become evidence.

Every tie is broken by ids, so the same input always gives the same clusters.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .. import config


@dataclass
class Cluster:
    key: str                          # K01, K02... in rank order
    area: Optional[str]               # the topic-cue area it was built on (a hint for the model)
    chats: Tuple[str, ...]
    members: list                     # every Candidate in it, in time order
    shown: list = field(default_factory=list)   # the lines the model sees, in time order
    score: float = 0.0

    @property
    def days(self):
        return sorted({x.msg.dt.date() for x in self.members})

    @property
    def shown_ids(self):
        return [x.id for x in self.shown]


def _wj(a, b, idf):
    u = sum(idf.get(w, 0.0) for w in a | b)
    return sum(idf.get(w, 0.0) for w in a & b) / u if u else 0.0


def _score(members, area):
    days = len({x.msg.dt.date() for x in members})
    asp = sum(bool(x.aspiration) for x in members)
    me = sum(x.msg.is_me for x in members)
    chats = len({x.msg.chat_id for x in members})
    s = (days + config.GOAL_SCORE_ASPIRATION * asp + config.GOAL_SCORE_ME * min(me, config.GOAL_SCORE_ME_CAP)
         + config.GOAL_SCORE_CHAT * chats)
    return s - (0 if area else config.GOAL_SCORE_NO_AREA_PENALTY)


def select(members, n, area=None):
    """Up to n lines, best-ranked first with at most GOAL_LINES_PER_DAY from one day (then any), in time order."""
    ranked = sorted(members, key=lambda x: (-x.rank(area), x.msg.ts, x.id))
    out, per_day = [], defaultdict(int)
    for x in ranked:
        if len(out) < n and per_day[x.msg.dt.date()] < config.GOAL_LINES_PER_DAY:
            out.append(x)
            per_day[x.msg.dt.date()] += 1
    chosen = {x.id for x in out}
    out += [x for x in ranked if x.id not in chosen][:max(0, n - len(out))]
    return sorted(out, key=lambda x: (x.msg.ts, x.id))


def build(c, cands, idf, max_clusters=None, lines=None):
    max_clusters = config.GOAL_MAX_CLUSTERS if max_clusters is None else max_clusters
    lines = config.GOAL_LINES_PER_CLUSTER if lines is None else lines
    groups = defaultdict(list)
    loose = []
    for x in cands:
        if x.area:
            groups[(x.msg.chat_id, x.area)].append(x)
        else:
            loose.append(x)

    # 2. loose candidates join their chat's best-matching topic cluster
    words = {k: frozenset(w for x in v for w in x.recurring) for k, v in groups.items()}
    by_chat = defaultdict(list)
    for k in sorted(groups):
        by_chat[k[0]].append(k)
    for x in loose:
        best = None
        for k in by_chat.get(x.msg.chat_id, ()):
            s = sum(idf.get(w, 0.0) for w in x.recurring & words[k])
            if s > 0 and (best is None or s > best[0]):
                best = (s, k)
        groups[best[1] if best else (x.msg.chat_id, "")].append(x)

    # 3. same area across chats, overlapping recurring words -> one cluster (union-find, sorted keys)
    keys = sorted(groups)
    words = {k: frozenset(w for x in groups[k] for w in x.recurring) for k in keys}
    parent = {k: k for k in keys}

    def root(k):
        while parent[k] != k:
            k = parent[k]
        return k

    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if (a[1] and a[1] == b[1] and a[0] != b[0] and root(a) != root(b)
                    and _wj(words[a], words[b], idf) >= config.GOAL_MERGE_JACCARD):
                parent[root(b)] = root(a)
    merged = defaultdict(list)
    for k in keys:
        merged[root(k)].extend(groups[k])

    out = []
    for (chat, area), members in merged.items():
        members = sorted(members, key=lambda x: (x.msg.ts, x.id))
        if len(members) < config.GOAL_CLUSTER_MIN_MSGS:
            continue
        cl = Cluster("", area or None, tuple(sorted({x.msg.chat_id for x in members})), members)
        cl.score = _score(members, area)
        out.append(cl)
    out.sort(key=lambda k: (-k.score, k.chats, k.area or ""))
    out = out[:max_clusters]
    for i, k in enumerate(out, 1):
        k.key = "K%02d" % i
        k.shown = select(k.members, lines, k.area)
    return out


def summary(clusters) -> List[dict]:
    """Ids and counts only (safe for the terminal and logs)."""
    return [{"key": k.key, "area": k.area, "chats": list(k.chats), "members": len(k.members),
             "shown": len(k.shown), "days": len(k.days), "score": round(k.score, 2)} for k in clusters]
