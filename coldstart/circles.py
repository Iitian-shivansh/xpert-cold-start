"""Stage 3 (plan 4.3): a circle for every person, with the rule and the reason that decided it.

    decisions = build(corpus, dossiers, group_types)      # {person id: Decision}

Debug print:

    py -m coldstart.circles data/dev                      everyone: circle, rule, reason
    py -m coldstart.circles data/dev --person P13         every rule's verdict for one person
    py -m coldstart.circles data/dev --key <answers.json> labelled people only, wrong ones marked

Rules run in priority order and the first that fires decides:

    seed > spouse (exactly one) > staff > vendor > client > colleague / partner > family > friend
         > propagation through typed groups > work words in the 1:1 (D20) > default (friend)

Guards, not re-ordering: a rule that reads *group membership* or *chat vocabulary* as work evidence
does not fire for someone with family evidence (ME's surname, or a kin term in their name or in ME's
greeting), because relatives sit in the work groups of a family business. Rules that read a person's
own name always fire. Every rule that would have fired is kept in Decision.others for debugging.

Reasons hold ids, lexicon words and counts only, never names or message text, so they are safe to
paste into logs. Cue lists: lexicons/circle_cues.json. Thresholds: config.py (CIRCLE_*).
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import config, lexicon, text
from .contacts import _name_skip_words, _surname
from . import aliases
from .lexicon import CIRCLES

FAMILY = ("spouse", "child", "parent", "in-law", "sibling", "relative")
# When kin terms of several circles are found, the most specific one wins on equal counts.
_KIN_ORDER = ("parent", "in-law", "child", "sibling", "relative")
_WORD = re.compile(r"[^\W_]+|[^\w\s]", re.UNICODE)


@dataclass
class Decision:
    circle: str
    rule: str                    # seed | spouse | staff | vendor | client | colleague | partner | family
    reason: str                  #   | friend | propagation | default
    conf: float                  # rough: names 0.9, groups 0.7, vocab 0.6, guesses <= 0.4
    looks_after: List[str] = field(default_factory=list)
    others: List[Tuple[str, str, str]] = field(default_factory=list)   # (rule, circle, reason) that lost


@dataclass
class _Profile:
    pid: str
    names: List[str]             # folded
    last_words: List[str]        # folded last word of each name
    me_surname: bool
    me_surname_word: bool        # ME's surname is any word of a name ('Zarkle Home' has no 2-word surname)
    alias_hits: List[str]        # ME's org aliases found in their names
    groups: List[Tuple[str, str, int]]   # (chat id, group type, participants)
    theirs: str                  # their 1:1 messages, folded, one per line
    both: str                    # both sides of the 1:1 chat
    me_lines: List[str]          # ME's 1:1 messages, folded
    kin: Dict[str, List[str]]    # circle -> kin terms found (name, or ME's greetings)
    kin_name: Dict[str, List[str]]   # circle -> kin terms in their own names only

    def in_type(self, t):
        return [cid for cid, gt, _ in self.groups if gt == t]

    @property
    def family_evidence(self):
        return self.me_surname or bool(self.kin)

    @property
    def internal_evidence(self):
        return bool(self.alias_hits) or bool(self.in_type("work_internal"))


def _lex():
    return lexicon.load("circle_cues")


def _vocative(line, terms):
    """Kin terms used as address: a greeting word, at most one other word, then the term ('hi mamaji',
    'thanks maa', 'hello <name> di'). Position alone is not enough: 'mummy is asking' talks *about* her."""
    w = _WORD.findall(line)
    greet = set(_lex().get("address_openers", []))
    hits = []
    for i, tok in enumerate(w):
        if tok not in greet:
            continue
        for h in lexicon.find(terms, " ".join(w[i + 1:i + 4])):
            hw = h.split()
            for j in (i + 1, i + 2):          # the term starts right after the greeting, or one word later
                if w[j:j + len(hw)] == hw or (len(hw) == 1 and j < len(w) and re.fullmatch(
                        re.escape(hw[0]) + r"(?:e?s)?", w[j])):
                    hits.append(h)
                    break
    return list(dict.fromkeys(hits))


def _profiles(c, d, types):
    lex = _lex()
    org_aliases = aliases.seed_aliases(c.seed)
    skip = _name_skip_words(org_aliases)
    me_sn = _surname(c.me_name, skip) if c.me_name else None
    kin_terms = lex.get("kin_terms", {})
    need_sn = set(lex.get("kin_need_me_surname", []))
    out = {}
    for pid, p in d.items():
        names = [text.fold(n) for n in p.all_names()]
        last = [n.split()[-1] for n in names if len(n.split()) >= 2]
        ms = [m for m in c.by_chat.get(p.dm_chat, [])] if p.dm_chat else []
        theirs = [m.low for m in ms if not m.is_me and m.has_text]
        mine = [m.low for m in ms if m.is_me and m.has_text]
        has_sn = bool(me_sn) and me_sn in p.surnames
        kin, kin_name = {}, {}
        min_addr = max(1, config.CIRCLE_KIN_ADDRESS_SHARE * len(mine))
        for circle in _KIN_ORDER:
            if circle in need_sn and not has_sn:
                continue
            terms = kin_terms.get(circle, [])
            in_name = [h for n in names for h in lexicon.find(terms, n)]
            addr = [h for line in mine for h in _vocative(line, terms)]
            if in_name:
                kin_name[circle] = in_name
            # one stray "ok mumma" in hundreds of messages is a nickname, not who they are
            hits = in_name + (addr if len(addr) >= min_addr else [])
            if hits:
                kin[circle] = hits
        groups = [(cid, types[cid].type, n) for cid, n in p.groups if cid in types]
        out[pid] = _Profile(
            pid=pid, names=names, last_words=last, me_surname=has_sn,
            me_surname_word=bool(me_sn) and any(me_sn in n.split() for n in names),
            alias_hits=[a for n in names for _, a in aliases.find(org_aliases, n)],
            groups=groups, theirs="\n".join(theirs), both="\n".join(theirs + mine), me_lines=mine, kin=kin,
            kin_name=kin_name)
    return out, me_sn


def _vocab(key, s):
    return lexicon.find(_lex().get(key, []), s) if s else []


def _q(words):
    return ",".join(repr(w) for w in dict.fromkeys(words))


# ==========================================================================
# Rules, in priority order. Each returns (circle, conf, reason) or None.
# ==========================================================================
def _spouse_pick(c, d, prof, seed):
    """The one spouse, or (None, why not). Global: compares everyone's 1:1 volume."""
    if "spouse" in seed.values():
        return None, "a spouse is seeded"
    vol = {pid: p.sent_dm + p.from_me for pid, p in d.items()
           if p.dm_chat and pid not in seed}
    if not vol:
        return None, "no 1:1 chats"
    ranked = sorted(vol, key=lambda x: (-vol[x], x))
    top = ranked[0]
    second = vol[ranked[1]] if len(ranked) > 1 else 0
    v = vol[top]
    if v < config.CIRCLE_SPOUSE_MIN_MSGS:
        return None, "top 1:1 volume %d < %d" % (v, config.CIRCLE_SPOUSE_MIN_MSGS)
    if v < config.CIRCLE_SPOUSE_LEAD * second:
        return None, "top 1:1 volume %d is not %.1fx the next (%d)" % (v, config.CIRCLE_SPOUSE_LEAD, second)
    pf = prof[top]
    if pf.kin_name:     # names only: how ME greets a spouse ("ok mumma") says little
        k, w = sorted(pf.kin_name.items())[0]
        return None, "%s has the most 1:1 messages but a %s kin term in their name %s" % (top, k, _q(w))
    signals = []
    if pf.me_surname:
        signals.append("ME's surname")
    fam = [cid for cid, t, _ in pf.groups if t in ("family", "home_ops")]
    if fam:
        signals.append("%d family/home_ops groups" % len(fam))
    words = _vocab("vocab_spouse", pf.both)
    if len(words) >= 2:
        signals.append("1:1 words %s" % _q(words[:4]))
    if len(signals) < config.CIRCLE_SPOUSE_MIN_FAMILY:
        return None, "%s has the most 1:1 messages but no family signal" % top
    return (top, "most two-way 1:1 messages (%d; next %d); %s" % (v, second, "; ".join(signals))), None


def r_staff(pf):
    lex = _lex()
    hits = [h for n in pf.names for h in lexicon.find(lex.get("name_staff", []), n)]
    if hits:
        return "staff", 0.9, "name cue %s" % _q(hits)
    suf = [w for w in pf.last_words if w in {text.fold(x) for x in lex.get("name_staff_suffix", [])}]
    if suf and not pf.me_surname_word:
        return "staff", 0.8, "name ends in %s (how staff are saved: 'Baldev Home')" % _q(suf)
    if pf.family_evidence or pf.internal_evidence:
        return None
    words = _vocab("vocab_staff", pf.theirs)
    if len(words) >= config.CIRCLE_VOCAB_MIN:
        return "staff", 0.6, "household words in their 1:1 messages %s" % _q(words[:5])
    return None


def r_vendor(pf):
    hits = [h for n in pf.names for h in lexicon.find(_lex().get("name_vendor", []), n)]
    if hits and not pf.alias_hits and not pf.me_surname_word:
        return "vendor", 0.85, "business / service word in name %s" % _q(hits)
    if pf.family_evidence or pf.internal_evidence or pf.in_type("work_client"):
        return None
    strong = _vocab("vocab_vendor_strong", pf.theirs)
    weak = _vocab("vocab_vendor_weak", pf.theirs)
    if len(strong) >= config.CIRCLE_VENDOR_STRONG_MIN and len(set(strong + weak)) >= config.CIRCLE_VENDOR_ALL_MIN:
        return "vendor", 0.6, "supplier words in their 1:1 messages %s" % _q((strong + weak)[:5])
    return None


def r_client(pf):
    if pf.family_evidence:
        return None
    if pf.internal_evidence:
        return None
    cg = pf.in_type("work_client")
    if cg:
        return "client", 0.7, "in client groups %s and in no internal group" % ",".join(cg[:4])
    words = _vocab("vocab_client", pf.both)
    if len(words) >= config.CIRCLE_VOCAB_MIN:
        return "client", 0.55, "client-work words in the 1:1 chat %s" % _q(words[:5])
    return None


def r_colleague(pf):
    if pf.alias_hits:
        return "colleague", 0.9, "own name carries ME's org alias %s" % _q(pf.alias_hits)
    if pf.family_evidence:
        return None
    ig = pf.in_type("work_internal")
    if ig:
        return "colleague", 0.75, "in internal work groups %s" % ",".join(ig[:4])
    return None


def r_partner(pf):
    if pf.family_evidence or pf.internal_evidence:
        return None
    pats = [p for p in _lex().get("partner_patterns", []) if pf.both and re.search(p, pf.both)]
    words = _vocab("vocab_partner", pf.both)
    if pats:
        return "partner", 0.6, "meeting invite naming two parties ('<Name> <> <Org>')" + (
            "; words %s" % _q(words[:3]) if words else "")
    if len(words) >= config.CIRCLE_VOCAB_MIN:
        return "partner", 0.55, "collaboration words in the 1:1 chat %s" % _q(words[:5])
    return None


def r_colleague_vocab(pf):
    if pf.family_evidence:
        return None
    words = _vocab("vocab_colleague", pf.both)
    if len(words) >= config.CIRCLE_VOCAB_MIN:
        return "colleague", 0.55, "employment words in the 1:1 chat %s" % _q(words[:5])
    return None


def r_family(pf, d, family_surnames):
    if pf.kin:
        counts = {k: len(v) for k, v in pf.kin.items()}
        best = sorted(counts, key=lambda k: (-counts[k], _KIN_ORDER.index(k)))[0]
        why = "kin term %s (name or ME's greeting)" % _q(pf.kin[best])
        if len(counts) > 1:
            why += "; also %s" % ", ".join("%s %s" % (k, _q(pf.kin[k])) for k in sorted(counts) if k != best)
        return best, 0.8, why
    if pf.me_surname:
        p = d[pf.pid]
        close = [cid for cid, t, n in pf.groups if t == "family" and n <= config.CIRCLE_NUCLEAR_MAX]
        if p.dm_chat and close:
            return "sibling", 0.4, ("ME's surname, a 1:1 chat and close-family group %s; parent or sibling, "
                                    "no kin term to tell them apart, sibling is the guess" % ",".join(close[:3]))
        return "relative", 0.7, "ME's surname" + ("" if p.dm_chat else ", no 1:1 chat")
    shared = [s for s in d[pf.pid].surnames if s in family_surnames]
    if shared:
        return "relative", 0.5, "shares a surname with %s" % family_surnames[shared[0]]
    return None


def r_friend(pf):
    fg = pf.in_type("friends")
    if fg:
        return "friend", 0.6, "in friends groups %s" % ",".join(fg[:4])
    return None


def r_work_vocab(pf):
    """Last before the friend default (D20): broad work talk in the 1:1 chat with ME, no family evidence."""
    n = config.CIRCLE_WORK_VOCAB_MIN
    if n is None or pf.family_evidence:
        return None
    words = _vocab("vocab_work", pf.both)
    if len(set(words)) >= n:
        return "colleague", 0.4, "work words in the 1:1 chat %s, nothing else placed them" % _q(words[:5])
    return None


def r_propagation(pf):
    votes, why = Counter(), {}
    for cid, t, n in pf.groups:
        circle = config.CIRCLE_PROP_VOTES.get(t)
        if not circle:
            continue
        if circle in ("staff", "colleague", "client") and pf.family_evidence:
            continue
        w = 1.0 / max(n, 1) ** 0.5
        votes[circle] += w
        why.setdefault(circle, []).append(cid)
    if not votes:
        return None
    ranked = votes.most_common()
    best, s = ranked[0]
    runner = ranked[1][1] if len(ranked) > 1 else 0.0
    if s < config.CIRCLE_PROP_MIN or s - runner < config.CIRCLE_PROP_MARGIN:
        return None
    return best, min(0.6, s), "group votes %s (from %s)" % (
        ", ".join("%s %.2f" % (k, v) for k, v in ranked), ",".join(why[best][:4]))


# ==========================================================================
# Driver
# ==========================================================================
def build(c, d, types, meta=None):
    """{person id: Decision}. Pass a dict as meta to get the spouse pick and why (debug print)."""
    seed = {k: v for k, v in ((c.seed or {}).get("circles") or {}).items() if v in CIRCLES}
    prof, _ = _profiles(c, d, types)
    spouse, spouse_why = _spouse_pick(c, d, prof, seed)

    # surnames of known family (seeded, or the spouse) -> who carries it, for "shares a surname with".
    # Only rare ones: a common surname is shared by unrelated people.
    carriers = Counter(s for p in d.values() for s in set(p.surnames))
    family_surnames = {}
    anchors = [pid for pid, circ in seed.items() if circ in FAMILY]
    if spouse:
        anchors.append(spouse[0])
    for pid in sorted(anchors):
        for s in (d[pid].surnames if pid in d else ()):
            if carriers[s] <= config.CIRCLE_RARE_SURNAME_MAX:
                family_surnames.setdefault(s, "%s (%s), a surname %d contacts carry" % (
                    pid, seed.get(pid, "spouse"), carriers[s]))

    out = {}
    for pid in sorted(set(d) | set(seed)):
        verdicts = []
        if pid in seed:
            verdicts.append(("seed", (seed[pid], 1.0, "seeded")))
        if spouse and spouse[0] == pid:
            verdicts.append(("spouse", ("spouse", 0.9, spouse[1])))
        pf = prof.get(pid)
        if pf is not None:
            for name, fn in (("staff", r_staff), ("vendor", r_vendor), ("client", r_client),
                             ("colleague", r_colleague), ("partner", r_partner),
                             ("colleague", r_colleague_vocab)):
                v = fn(pf)
                if v:
                    verdicts.append((name, v))
            v = r_family(pf, d, family_surnames)
            if v:
                verdicts.append(("family", v))
            for name, fn in (("friend", r_friend), ("propagation", r_propagation), ("work_vocab", r_work_vocab)):
                v = fn(pf)
                if v:
                    verdicts.append((name, v))
        verdicts.append(("default", ("friend", 0.2, "no evidence for any other circle")))
        rule, (circle, conf, why) = verdicts[0]
        out[pid] = Decision(circle, rule, why, conf,
                            others=[(r, v[0], v[2]) for r, v in verdicts[1:] if r != "default"])
    _looks_after(c, d, prof, out)
    if meta is not None:
        meta.update(spouse=spouse[0] if spouse else None, spouse_why=spouse[1] if spouse else spouse_why)
    return out


def _looks_after(c, d, prof, out):
    """Staff whose messages talk about children (school, pickup, baby) look after ME's children,
    when we know who they are. Without a known child there is nobody to name, so nothing is added."""
    children = sorted(pid for pid, dec in out.items() if dec.circle == "child")
    if not children:
        return
    for pid, dec in out.items():
        if dec.circle != "staff" or pid not in d:
            continue
        msgs = [m.low for m in c.messages if m.sender_id == pid and m.has_text]
        words = _vocab("vocab_childcare", "\n".join(msgs))
        if words:
            dec.looks_after = list(children)
            dec.reason += "; looks after %s (childcare words %s)" % (",".join(children), _q(words[:3]))


def circle_map(decisions):
    return {pid: dec.circle for pid, dec in decisions.items()}


# ==========================================================================
# Debug print
# ==========================================================================
def print_decisions(decisions, d, key=None, meta=None, out=None):
    import sys
    out = out or sys.stdout
    meta = meta or {}
    print("spouse: %s  (%s)" % (meta.get("spouse") or "none", meta.get("spouse_why", "")), file=out)
    rows = sorted(decisions.items(), key=lambda kv: (kv[1].circle, kv[1].rule, kv[0]))
    if key is not None:
        rows = [r for r in rows if r[0] in key]
    counts = Counter(dec.circle for _, dec in rows)
    print("%d people: %s" % (len(rows), ", ".join("%s %d" % kv for kv in counts.most_common())), file=out)
    by_rule = Counter(dec.rule for _, dec in rows)
    print("decided by: %s" % ", ".join("%s %d" % kv for kv in by_rule.most_common()), file=out)
    right = 0
    for pid, dec in rows:
        mark = ""
        if key is not None:
            ok = key[pid] == dec.circle
            right += ok
            mark = "ok " if ok else "XX %-9s" % key[pid]
        p = d.get(pid)
        act = "%4d/%-4d" % (p.sent, p.from_me) if p else "    -    "
        print("%-12s %-6s %-10s %-11s %s  %s" % (mark, pid, dec.circle, dec.rule, act, dec.reason), file=out)
        if key is not None and mark.startswith("XX") and dec.others:
            for r, circ, why in dec.others:
                print("%-12s %-6s   also %-10s %-9s %s" % ("", "", circ, r, why), file=out)
    if key is not None:
        print("right: %d / %d" % (right, len(rows)), file=out)


def print_person(decisions, d, pid, out=None):
    import sys
    out = out or sys.stdout
    dec = decisions.get(pid)
    if dec is None:
        print("%s: unknown person" % pid, file=out)
        return
    print("%s -> %s by %s (conf %.2f): %s" % (pid, dec.circle, dec.rule, dec.conf, dec.reason), file=out)
    for r, circ, why in dec.others:
        print("   would also: %-10s by %-11s %s" % (circ, r, why), file=out)
    if dec.looks_after:
        print("   looks after: %s" % ", ".join(dec.looks_after), file=out)


def main(argv=None):
    import argparse
    import json
    import sys

    from .contacts import build_dossiers, type_groups
    from .corpus import build_corpus
    from .io import load_input

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="python -m coldstart.circles", description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--person", metavar="ID", help="every rule's verdict for one person")
    ap.add_argument("--key", metavar="ANSWERS", help="answers.json: show labelled people only, mark the wrong ones")
    a = ap.parse_args(argv)
    c = build_corpus(*load_input(a.input_dir))
    d = build_dossiers(c)
    meta = {}
    decisions = build(c, d, type_groups(c, d), meta)
    if a.person:
        print_person(decisions, d, a.person)
        return 0
    key = None
    if a.key:
        with open(a.key, encoding="utf-8") as f:
            ans = json.load(f)
        seeded = set(((c.seed or {}).get("circles") or {}))
        key = {p["id"]: p["circle"] for p in ans.get("people", []) if p["id"] not in seeded}
    print_decisions(decisions, d, key, meta)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
