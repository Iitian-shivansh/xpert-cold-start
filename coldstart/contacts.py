"""Stage 1 (plan 4.1): contact graph. A dossier per person and a type per group.

    dossiers = build_dossiers(corpus)
    types    = type_groups(corpus, dossiers)      # {chat_id: GroupType}

Debug print (eyeball it against the chat list):

    py -m coldstart.contacts data/dev                 every group: type, runner-up, reasons
    py -m coldstart.contacts data/dev --sort chat     same, in chat-id order
    py -m coldstart.contacts data/dev --group C12     full score breakdown for one group
    py -m coldstart.contacts data/dev --people        every dossier

Group typing adds weighted votes per type (weights in config.py, cue lists in lexicons/*.json):
  name       cue words, ME's org aliases, client structure "<Brand>: <Org> - service", surnames
  members    share carrying ME's surname, seeded circles, cues in their own contact names
  activity   large group where ME never writes -> community
  pass 2     share of members whose *other* groups were typed confidently in pass 1
"other" starts at GT_OTHER_BASE, so a group with no evidence stays "other".
"""
import bisect
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import aliases, config, lexicon, text
from .lexicon import GROUP_TYPES

_ALPHA = re.compile(r"[^\W\d_]{2,}")


# ==========================================================================
# Dossiers
# ==========================================================================
@dataclass
class Dossier:
    pid: str
    names: Dict[str, int] = field(default_factory=dict)   # every cleaned sender_name -> count
    dm_chat: Optional[str] = None                          # the 1:1 chat with ME
    dm_name: str = ""                                      # its (cleaned) chat name
    groups: List[Tuple[str, int]] = field(default_factory=list)  # (chat_id, participants)
    sent: int = 0            # messages this person wrote, anywhere
    sent_dm: int = 0
    to_me: int = 0           # their 1:1 messages + group messages quoting ME or @-mentioning ME
    from_me: int = 0         # ME's 1:1 messages + ME's group messages quoting them or @-mentioning them
    prompts: int = 0         # their turns addressed to ME (1:1 runs, or addressed group turns)
    me_replied: int = 0      # ... that ME answered within ME_REPLY_WINDOW_S
    first_ts: Optional[int] = None
    last_ts: Optional[int] = None
    handles: List[str] = field(default_factory=list)
    seed_circle: Optional[str] = None
    surnames: Tuple[str, ...] = ()
    cue_types: Dict[str, List[str]] = field(default_factory=dict)  # type -> cues in their own names

    @property
    def display_name(self):
        if self.dm_name:
            return self.dm_name
        return max(self.names.items(), key=lambda kv: (kv[1], kv[0]))[0] if self.names else ""

    @property
    def me_reply_rate(self):
        return self.me_replied / self.prompts if self.prompts else None

    def all_names(self):
        return [n for n in [self.dm_name, *self.names] if n]


def _surname(name, skip):
    """Last alphabetic token of a name, if the name has at least two, ignoring cue words."""
    toks = [t for t in _ALPHA.findall(text.fold(name)) if t not in skip]
    return toks[-1] if len(toks) >= 2 else None


def _person_cue_words():
    pc = lexicon.load("person_cues")
    return {t: pc.get(t, []) for t in GROUP_TYPES}


def _name_skip_words(org_aliases):
    words = {text.fold(w) for ws in _person_cue_words().values() for w in ws}
    words |= {a for al in org_aliases.values() for a in al}
    return words


def build_dossiers(c):
    org_aliases = aliases.seed_aliases(c.seed)
    skip = _name_skip_words(org_aliases)
    cue_words = _person_cue_words()
    seed_circles = (c.seed or {}).get("circles") or {}
    window = config.ME_REPLY_WINDOW_S

    people = set()
    for ch in c.chats.values():
        people.update(ch.participants)
    people.update(m.sender_id for m in c.messages)
    people.discard("ME")
    people.discard("")
    d = {p: Dossier(pid=p, seed_circle=seed_circles.get(p)) for p in sorted(people)}

    # 1:1 chats and groups
    dm_size = {}
    for cid in sorted(c.chats):
        ch = c.chats[cid]
        others = [p for p in dict.fromkeys(ch.participants) if p != "ME"]
        if not ch.is_group and len(others) == 1 and others[0] in d:
            p, n = others[0], len(c.by_chat.get(cid, []))
            if d[p].dm_chat is None or n > dm_size[p]:
                d[p].dm_chat, d[p].dm_name, dm_size[p] = cid, ch.name_clean, n
        elif ch.is_group:
            members = set(others) | {m.sender_id for m in c.by_chat.get(cid, [])}
            for p in sorted(members - {"ME", ""}):
                d[p].groups.append((cid, len(ch.participants)))

    for h, p in sorted(c.handle_owner.items()):
        if p in d:
            d[p].handles.append(h)
    handle_of = defaultdict(set)
    for h, p in c.handle_owner.items():
        handle_of[p].add(h)

    # message counts, both directions, and first / last seen
    for m in c.messages:
        ch = c.chats.get(m.chat_id)
        is_dm = ch is not None and d.get(m.sender_id) is not None and d[m.sender_id].dm_chat == m.chat_id
        if not m.is_me:
            p = d.get(m.sender_id)
            if p is None:
                continue
            p.sent += 1
            if m.sender_name:
                n = text.clean(m.sender_name)
                if n:
                    p.names[n] = p.names.get(n, 0) + 1
            p.first_ts = m.ts if p.first_ts is None else min(p.first_ts, m.ts)
            p.last_ts = m.ts if p.last_ts is None else max(p.last_ts, m.ts)
            if is_dm:
                p.sent_dm += 1
                p.to_me += 1
            else:
                q = c.quoted(m)
                if (q is not None and q.is_me) or c.mentions_me(m):
                    p.to_me += 1
        else:
            if ch is not None and not ch.is_group:
                others = [x for x in ch.participants if x != "ME"]
                if len(others) == 1 and others[0] in d and d[others[0]].dm_chat == m.chat_id:
                    d[others[0]].from_me += 1
                    continue
            targets = set()
            q = c.quoted(m)
            if q is not None and not q.is_me:
                targets.add(q.sender_id)
            targets.update(c.handle_owner[h] for h in m.mentions if h in c.handle_owner)
            for p in targets - {"ME"}:
                if p in d:
                    d[p].from_me += 1

    _reply_stats(c, d, window)

    for p in d.values():
        if p.first_ts is None and p.dm_chat and c.by_chat.get(p.dm_chat):
            ms = c.by_chat[p.dm_chat]
            p.first_ts, p.last_ts = ms[0].ts, ms[-1].ts
        p.surnames = tuple(dict.fromkeys(s for s in (_surname(n, skip) for n in p.all_names()) if s))
        folded = [text.fold(n) for n in p.all_names()]
        for t, words in cue_words.items():
            hits = [h for f in folded for h in lexicon.find(words, f)]
            if hits:
                p.cue_types[t] = list(dict.fromkeys(hits))
        org_hits = [a for f in folded for _, a in aliases.find(org_aliases, f)]
        if org_hits:
            p.cue_types.setdefault("work_internal", []).extend("org:" + a for a in dict.fromkeys(org_hits))
    return d


def _reply_stats(c, d, window):
    """prompts / me_replied: how often ME answers this person (plan 4.1 'ME-reply ratio').

    1:1 chat: a run of their turns uninterrupted by ME is one prompt; it is answered when the
    next turn is ME's and starts within the window. Group: a turn of theirs that quotes ME or
    @-mentions ME is a prompt; it is answered when ME's next turn in that chat is within the window.
    """
    for cid, turns in c.turns.items():
        ch = c.chats.get(cid)
        if ch is None:
            continue
        if not ch.is_group:
            others = [x for x in ch.participants if x != "ME"]
            if len(others) != 1 or others[0] not in d or d[others[0]].dm_chat != cid:
                continue
            p = d[others[0]]
            run_end = None
            for t in turns:
                if t.sender_id == "ME":
                    if run_end is not None:
                        p.prompts += 1
                        p.me_replied += t.start_ts - run_end <= window
                    run_end = None
                else:
                    run_end = t.end_ts
            if run_end is not None:
                p.prompts += 1
            continue
        me_starts = [t.start_ts for t in turns if t.sender_id == "ME"]
        for t in turns:
            p = d.get(t.sender_id)
            if p is None:
                continue
            addressed = False
            for mid in t.msg_ids:
                m = c.by_id[mid]
                q = c.quoted(m)
                if (q is not None and q.is_me) or c.mentions_me(m):
                    addressed = True
                    break
            if not addressed:
                continue
            p.prompts += 1
            i = bisect.bisect_right(me_starts, t.end_ts)
            if i < len(me_starts) and me_starts[i] - t.end_ts <= window:
                p.me_replied += 1


# ==========================================================================
# Group typing
# ==========================================================================
@dataclass
class GroupType:
    chat_id: str
    type: str
    scores: Dict[str, float]
    reasons: Dict[str, List[str]]          # type -> ["name 'family' +3.0", ...]

    def ranked(self):
        order = {t: i for i, t in enumerate(_TIE_ORDER)}
        return sorted(self.scores.items(), key=lambda kv: (-kv[1], order[kv[0]]))

    @property
    def runner_up(self):
        r = self.ranked()
        return r[1] if len(r) > 1 else ("other", 0.0)

    @property
    def margin(self):
        return self.scores[self.type] - self.runner_up[1]


# On equal scores a typed answer beats "other", and the more specific type wins.
_TIE_ORDER = ("family", "home_ops", "work_client", "work_internal", "friends", "community", "other")


class _Votes:
    def __init__(self):
        self.scores = {t: 0.0 for t in GROUP_TYPES}
        self.reasons = {t: [] for t in GROUP_TYPES}
        self.strong_names = set()      # types with a strong name cue, set by _name_votes

    def add(self, t, w, why):
        if t in self.scores and w:
            self.scores[t] += w
            self.reasons[t].append("%s %+.1f" % (why, w))

    def add_member(self, t, w, why):
        """A vote that comes from who is in the group. Family members are expected in the house
        group, so when the name says home_ops (flat numbers, kitchen) and not family, their
        family votes count for less."""
        if t == "family" and "home_ops" in self.strong_names and "family" not in self.strong_names:
            w *= config.GT_HOME_NAME_FAMILY_FACTOR
            why += " (x%.1f: home_ops name)" % config.GT_HOME_NAME_FAMILY_FACTOR
        self.add(t, w, why)


def _segments(folded, sep):
    return [s.strip() for s in re.split(sep, folded) if s and s.strip()]


def _strip_words(seg, words):
    for w in sorted(words, key=len, reverse=True):
        seg = re.sub(r"(?<![^\W_])" + r"\s+".join(map(re.escape, w.split())) + r"(?![^\W_])", " ", seg)
    return " ".join(seg.split())


def _client_structure(folded, org_aliases):
    """(brand, alias) when the name reads '<Brand> <sep> <Org alias> [<sep> service]', else None."""
    on = lexicon.load("org_names")
    gn = lexicon.load("group_names")
    service = [text.fold(w) for w in on.get("service_words", [])]
    generic = {text.fold(w) for w in on.get("generic_brand_words", [])}
    not_brand = [w for t in ("work_internal", "community")
                 for k in ("strong", "weak") for w in gn.get(t, {}).get(k, [])]
    segs = _segments(folded, on.get("separators", ":"))
    if len(segs) < 2:
        return None
    alias_seg, brand = None, None
    for s in segs:
        hits = aliases.find(org_aliases, s)
        rest = _strip_words(s, service)
        if hits:
            if _strip_words(rest, [a for _, a in hits]) == "":
                alias_seg = alias_seg or hits[0][1]
            continue
        if not rest or not _ALPHA.search(rest) or set(rest.split()) <= generic:
            continue
        if lexicon.find(not_brand, rest):    # after removing service words: "Kestrel Marketing" is a brand
            continue
        brand = brand or rest
    return (brand, alias_seg) if alias_seg and brand else None


def _name_votes(v, ch, org_aliases, me_surname, member_surnames):
    folded = text.fold(ch.name_clean)
    if not folded:
        return
    gn = lexicon.load("group_names")
    for t in GROUP_TYPES:
        spec = gn.get(t, {})
        strong = lexicon.find(spec.get("strong", []), folded)
        strong += ["/%s/" % p for p in spec.get("patterns", []) if re.search(p, folded)]
        weak = lexicon.find(spec.get("weak", []), folded)
        if strong:
            v.strong_names.add(t)
            v.add(t, config.GT_NAME_STRONG, "name %s" % ",".join(repr(s) for s in strong))
        if weak:
            v.add(t, config.GT_NAME_WEAK, "name(weak) %s" % ",".join(repr(s) for s in weak))

    client = _client_structure(folded, org_aliases)
    org_hits = aliases.find(org_aliases, folded)
    if client:
        v.add("work_client", config.GT_CLIENT_STRUCT, "client name: brand %r + org %r" % client)
    elif org_hits:
        al = ",".join(a for _, a in org_hits)
        v.add("work_internal", config.GT_ORG_ALIAS, "org alias %r" % al)
        internal = gn.get("work_internal", {})
        if lexicon.find(internal.get("strong", []) + internal.get("weak", []), folded):
            v.add("work_internal", config.GT_ORG_INTERNAL, "org alias + internal word")

    # surnames in the name: ME's own, or one that at least two members share
    alias_words = {a for _, a in org_hits}
    toks = {re.sub(r"(?:'s|s)$", "", w) for w in _ALPHA.findall(folded.replace("’", "'"))}
    toks |= set(_ALPHA.findall(folded))
    shared = {s for s, n in member_surnames.items() if n >= 2}
    hit = sorted(((toks & ({me_surname} if me_surname else set())) | (toks & shared)) - alias_words)
    if hit:
        v.add("family", config.GT_NAME_SURNAME, "surname in name %s" % ",".join(map(repr, hit)))


def _member_votes(v, c, ch, d, me_surname, circle_map):
    members = [p for p in dict.fromkeys(ch.participants) if p != "ME" and p in d]
    n = len(members)
    if not n:
        return
    named = [p for p in members if d[p].surnames]
    if me_surname and named:
        k = sum(me_surname in d[p].surnames for p in named)
        if k >= config.GT_SURNAME_MIN:
            v.add_member("family", config.GT_SURNAME_SHARE * k / len(named),
                  "ME's surname %d/%d members" % (k, len(named)))

    seeded = Counter()
    for p in members:
        t = circle_map.get(d[p].seed_circle) if d[p].seed_circle else None
        if t:
            seeded[t] += 1
    for t, k in sorted(seeded.items()):
        v.add_member(t, config.GT_SEED_SHARE * k / n, "seed circle %d/%d" % (k, n))

    cued = Counter()
    for p in members:
        for t in d[p].cue_types:
            cued[t] += 1
    for t, k in sorted(cued.items()):
        v.add_member(t, config.GT_PERSON_CUE_SHARE * k / n, "contact-name cue %d/%d" % (k, n))

    me_msgs = sum(m.is_me for m in c.by_chat.get(ch.chat_id, []))
    if len(ch.participants) >= config.GT_LARGE_MIN and me_msgs == 0:
        v.add("community", config.GT_LARGE_SILENT, "%d members, ME silent" % len(ch.participants))


def type_groups(c, d):
    org_aliases = aliases.seed_aliases(c.seed)
    circle_map = lexicon.load("person_cues").get("seed_circle_to_type", {})
    skip = _name_skip_words(org_aliases)
    me_surname = _surname(c.me_name, skip) if c.me_name else None
    groups = [ch for cid, ch in sorted(c.chats.items()) if ch.is_group]

    pass1 = {}
    for ch in groups:
        v = _Votes()
        v.add("other", config.GT_OTHER_BASE, "base")
        member_surnames = Counter(s for p in ch.participants if p in d for s in d[p].surnames[:1])
        _name_votes(v, ch, org_aliases, me_surname, member_surnames)
        _member_votes(v, c, ch, d, me_surname, circle_map)
        pass1[ch.chat_id] = v

    # pass 2: what each member's *other* confidently typed groups say
    confident = {}
    for cid, v in pass1.items():
        gt = _result(cid, v)
        if gt.type in config.GT_PROPAGATE_TYPES and gt.margin >= config.GT_PROPAGATE_MARGIN:
            confident[cid] = gt.type
    in_groups = defaultdict(list)
    for ch in groups:
        for p in ch.participants:
            if p != "ME":
                in_groups[p].append(ch.chat_id)

    out = {}
    for ch in groups:
        v = pass1[ch.chat_id]
        members = [p for p in dict.fromkeys(ch.participants) if p != "ME"]
        share = Counter()
        for p in members:
            seen = Counter(confident[g] for g in in_groups[p] if g != ch.chat_id and g in confident)
            total = sum(seen.values())
            for t, k in seen.items():
                share[t] += k / total
        if members:
            for t, s in sorted(share.items()):
                v.add_member(t, config.GT_PROPAGATE * s / len(members),
                      "members' other groups %.1f/%d" % (s, len(members)))
        out[ch.chat_id] = _result(ch.chat_id, v)
    return out


def _result(cid, v):
    g = GroupType(cid, "other", dict(v.scores), {t: list(r) for t, r in v.reasons.items()})
    g.type = g.ranked()[0][0]
    return g


# ==========================================================================
# Debug print
# ==========================================================================
LOW_MARGIN = 1.0   # display only: flag groups that win by less than this
def _fmt_ts(c, ts):
    if ts is None:
        return "-"
    from datetime import datetime
    return datetime.fromtimestamp(ts, config.IST).strftime("%Y-%m-%d")


def print_groups(c, types, sort="type", out=None):
    import sys
    out = out or sys.stdout
    rows = sorted(types.values(), key=(lambda g: (_TIE_ORDER.index(g.type), g.chat_id))
                  if sort == "type" else (lambda g: g.chat_id))
    counts = Counter(g.type for g in rows)
    print("%d groups: %s" % (len(rows), ", ".join("%s %d" % (t, counts[t]) for t in _TIE_ORDER if counts[t])),
          file=out)
    print("(? = margin over the runner-up below %.1f: worth a look)" % LOW_MARGIN, file=out)
    print("%-6s %4s %5s %4s  %-15s %5s  %-20s  %s" % ("chat", "size", "msgs", "me", "type", "score",
                                                       "runner-up", "name | reasons"), file=out)
    for g in rows:
        ch = c.chats[g.chat_id]
        ms = c.by_chat.get(g.chat_id, [])
        ru_t, ru_s = g.runner_up
        weak = " ?" if g.margin < LOW_MARGIN else ""
        print("%-6s %4d %5d %4d  %-15s %5.1f  %-20s  %s | %s" % (
            g.chat_id, len(ch.participants), len(ms), sum(m.is_me for m in ms), g.type + weak,
            g.scores[g.type], "%s %.1f" % (ru_t, ru_s), ch.name_clean[:48] or "(no name)",
            "; ".join(g.reasons[g.type]) or "-"), file=out)


def print_group_detail(c, types, cid, out=None):
    import sys
    out = out or sys.stdout
    g = types.get(cid)
    if g is None:
        print("%s is not a group" % cid, file=out)
        return
    print("%s  %r  -> %s (margin %.1f)" % (cid, c.chats[cid].name_clean, g.type, g.margin), file=out)
    for t, s in g.ranked():
        print("  %-13s %5.1f  %s" % (t, s, "; ".join(g.reasons[t]) or "-"), file=out)


def print_people(c, d, out=None):
    import sys
    out = out or sys.stdout
    print("%-6s %-26s %-6s %3s %5s %5s %5s %9s  %-10s %-10s %-10s %s" % (
        "id", "name", "dm", "grp", "sent", "toME", "fromME", "MEreply", "first", "last", "seed", "variants | cues"),
        file=out)
    for p in sorted(d.values(), key=lambda p: (-(p.sent + p.from_me), p.pid)):
        rate = "-" if p.me_reply_rate is None else "%d/%d" % (p.me_replied, p.prompts)
        cues = ",".join("%s:%s" % (t, "+".join(w)) for t, w in sorted(p.cue_types.items()))
        aka = sorted(n for n in p.names if n != p.display_name)
        variants = ("aka " + " / ".join(aka)) if aka else ""
        print("%-6s %-26s %-6s %3d %5d %5d %5d %9s  %-10s %-10s %-10s %s" % (
            p.pid, p.display_name[:26], p.dm_chat or "-", len(p.groups), p.sent, p.to_me, p.from_me, rate,
            _fmt_ts(c, p.first_ts), _fmt_ts(c, p.last_ts), p.seed_circle or "-",
            " | ".join(x for x in (variants, cues) if x)), file=out)


def main(argv=None):
    import argparse
    import sys

    from .corpus import build_corpus
    from .io import load_input

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows consoles + emoji names
    ap = argparse.ArgumentParser(prog="python -m coldstart.contacts", description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--people", action="store_true", help="print every dossier instead of groups")
    ap.add_argument("--group", metavar="CHAT_ID", help="full score breakdown for one group")
    ap.add_argument("--sort", choices=("type", "chat"), default="type")
    a = ap.parse_args(argv)
    c = build_corpus(*load_input(a.input_dir))
    d = build_dossiers(c)
    if a.people:
        print_people(c, d)
        return 0
    types = type_groups(c, d)
    if a.group:
        print_group_detail(c, types, a.group)
    else:
        print_groups(c, types, a.sort)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
