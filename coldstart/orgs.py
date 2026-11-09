"""Stage 2 (plan 4.2 + 4.4): organisations, people links and chat ties.

    r = build(corpus, dossiers, types, circles)    # circles: {person id: circle}
    r.orgs     [Org]                     every organisation, with the chats tied to it and why
    r.ties     {chat_id: ("person"|"organisation", id, why)}
    r.links    {person id: [(org id, "runs"|"supports", why)]}

How org scoring works (check.py): ours and theirs are paired by the Jaccard of {chats tied} ∪
{people linked}, and the sum is divided by max(#ours, #theirs). So an extra org costs a whole pair,
and an extra chat or person in an org lowers its Jaccard. Everything here leans to precision.

Organisations
  seeded     one company per seed name, matched through aliases.py (exact, folded, initials, domain)
  companies  '<Name> operations' groups whose <Name> is not ours or a client brand (company_words)
  places     Home always. Office / Holiday home / Society / School only with evidence (a group name, or
             a staff member's own name), and dropped if nothing ends up tied or linked to them.
             A family group whose whole name is a home word ('Apna Ghar') -> Home (D19).

Chat ties
  1:1        the other person, always
  groups     alias in the name (client, internal, community or other groups) -> that company
             work_internal without an alias: '<Name> ops' -> new company; else member overlap
             community without an alias: its org's community family (shared name token, then
               shared members)
             home_ops -> Home; place cue in the name -> that place
             everything else -> its most active non-ME member, so it never pollutes an org

Links (plan 4.2 step 6): runs only for colleague / partner, supports only for staff. Clients,
vendors and plain group members get none. Only people with a direct tie to ME (D4), or in a small
group tied to an org (D19), are linked.

Debug print:  py -m coldstart.orgs data/dev [--groups]
"""
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from . import aliases, config, contacts, lexicon, text

_TOKEN = re.compile(r"[^\W_]+")
NEVER_ORG_TYPES = ("family", "friends")        # group types never tied to an org, whatever the name says
ALIAS_TIE_TYPES = ("work_internal", "work_client", "community", "other")


@dataclass
class Org:
    id: str
    name: str
    type: str
    side: str
    role: str
    source: str                                # seed | company | place
    aliases: List[str] = field(default_factory=list)
    why: List[str] = field(default_factory=list)

    def as_output(self):
        return {"id": self.id, "name": self.name, "type": self.type, "side": self.side, "role": self.role}


@dataclass
class Result:
    orgs: List[Org]
    ties: Dict[str, Tuple[str, str, str]]
    links: Dict[str, List[Tuple[str, str, str]]]

    def org(self, oid):
        return next((o for o in self.orgs if o.id == oid), None)

    def chats_of(self, oid):
        return sorted(cid for cid, (k, v, _) in self.ties.items() if k == "organisation" and v == oid)

    def people_of(self, oid):
        return sorted(p for p, ls in self.links.items() for o, _, _ in ls if o == oid)


def _slug(name, taken):
    base = "org_" + (re.sub(r"[^a-z0-9]+", "_", text.fold(name)).strip("_") or "x")
    oid, i = base, 2
    while oid in taken:
        oid, i = "%s_%d" % (base, i), i + 1
    taken.add(oid)
    return oid


def _members(ch):
    return {p for p in ch.participants if p and p != "ME"}


class _Builder:
    def __init__(self, c, d, types, circles, rules=None):
        self.c, self.d, self.types = c, d, types
        self.circles = circles or {}
        self.rules = rules or {}               # person id -> the circle rule that decided it (D19)
        self.lex = lexicon.load("org_names")
        self.places_lex = self.lex.get("places", {})
        self.orgs, self.ids = [], set()
        self.ties, self.links = {}, defaultdict(list)
        self.by_alias_org = {}                 # seed name -> Org
        self.place = {}                        # place type -> Org
        self.seed_aliases = aliases.seed_aliases(c.seed)

    # ---- organisations --------------------------------------------------------
    def add_org(self, name, typ, side, role, source, why, al=()):
        o = Org(_slug(name, self.ids), name, typ, side, role, source, list(al), [why])
        self.orgs.append(o)
        return o

    def seeded(self):
        for name, al in self.seed_aliases.items():
            self.by_alias_org[name] = self.add_org(name, "company", "work", "owner", "seed", "seed organisation", al)

    def get_place(self, ptype, why):
        if ptype not in self.place:
            spec = self.places_lex[ptype]
            self.place[ptype] = self.add_org(spec["name"], ptype, spec["side"], spec["role"], "place", why)
        return self.place[ptype]

    # ---- chat ties --------------------------------------------------------------
    def tie_org(self, cid, org, why):
        self.ties[cid] = ("organisation", org.id, why)

    def tie_person(self, cid, pid, why):
        self.ties[cid] = ("person", pid, why)

    def place_cue(self, folded):
        for ptype, spec in self.places_lex.items():
            hits = lexicon.find(spec.get("group_cues", []), folded)
            hits += ["/%s/" % p for p in spec.get("group_patterns", []) if re.search(p, folded)]
            if hits:
                return ptype, hits[0]
        return None

    def home_named(self, folded):
        """'Apna Ghar 🏡' -> True: the whole name, emoji and punctuation removed, is a home word."""
        words = " ".join(_TOKEN.findall(folded))
        return bool(words) and words in {text.fold(w) for w in self.places_lex.get("residence", {}).get("whole_names", [])}

    def alias_org(self, folded):
        """The seeded org named in a folded group name. A client name decides by its org segment."""
        client = contacts._client_structure(folded, self.seed_aliases)
        hits = aliases.find(self.seed_aliases, folded)
        if client:
            for name, al in self.seed_aliases.items():
                if client[1] in al:
                    return self.by_alias_org[name], "client of %r (brand %r)" % (client[1], client[0])
        if hits:
            # several orgs named: the longest alias is the most specific
            name, a = max(hits, key=lambda h: (len(h[1]), h[1]))
            return self.by_alias_org[name], "alias %r" % a
        return None, ""

    def company_name(self, ch):
        """'Kestrel operations' -> 'Kestrel', when Kestrel is not ours and not a client brand."""
        words = self.lex.get("company_words", [])
        clean = ch.name_clean.strip()
        for w in sorted(words, key=len, reverse=True):
            m = re.match(r"^(.*?\S)\s*[:\-–—|]?\s+" + r"\s+".join(map(re.escape, w.split())) + r"$",
                         clean, re.IGNORECASE)
            if not m:
                continue
            name = m.group(1).strip(" :-–—|")
            folded = text.fold(name)
            if not re.search(r"[^\W\d_]{2,}", folded) or len(folded.split()) > 3:
                return None
            if aliases.find(self.seed_aliases, folded) or folded in self.client_brands:
                return None
            if folded in {text.fold(x) for x in self.lex.get("alias_stopwords", [])}:
                return None
            return name
        return None

    def groups(self):
        gs = [(cid, self.c.chats[cid]) for cid in sorted(self.types)]
        self.client_brands = set()
        for cid, ch in gs:
            cl = contacts._client_structure(text.fold(ch.name_clean), self.seed_aliases)
            if cl:
                self.client_brands.add(cl[0])

        companies = {}
        later_internal, later_community = [], []
        for cid, ch in gs:
            t = self.types[cid].type
            folded = text.fold(ch.name_clean)
            if t in NEVER_ORG_TYPES:
                if t == "family" and config.ORG_HOME_NAMED_FAMILY_GROUPS and self.home_named(folded):
                    self.tie_org(cid, self.get_place("residence", "group named for the home"),
                                 "family group whose whole name is a home word")
                continue
            org, why = self.alias_org(folded) if t in ALIAS_TIE_TYPES else (None, "")
            if org:
                self.tie_org(cid, org, "%s group, %s" % (t, why))
                continue
            # A place named outright beats the group type: "Class 3B parents" also looks like a flat number.
            pc = self.place_cue(folded) if folded else None
            by_type = next((p for p, spec in self.places_lex.items() if t in spec.get("group_types", [])), None)
            if pc:
                self.tie_org(cid, self.get_place(pc[0], "group name %r" % pc[1]),
                             "%s group, place cue %r" % (t, pc[1]))
            elif by_type:
                self.tie_org(cid, self.get_place(by_type, "%s groups" % t), "%s group" % t)
            else:
                if t == "work_internal":
                    name = self.company_name(ch)
                    if name:
                        key = text.fold(name)
                        if key not in companies:
                            ms = self.c.by_chat.get(cid, [])
                            share = sum(m.is_me for m in ms) / len(ms) if ms else 0.0
                            role = "helper" if share < config.ORG_HELPER_ME_SHARE else "owner"
                            companies[key] = self.add_org(
                                name, "company", "work", role, "company",
                                "group %s '<Name> <company word>', ME writes %.0f%% -> %s" % (cid, 100 * share, role))
                        self.tie_org(cid, companies[key], "work_internal group named for company %r" % name)
                    else:
                        later_internal.append(cid)
                elif t == "community":
                    later_community.append(cid)

        self._internal_by_overlap(later_internal)
        self._community_family(later_community)

    def _org_members(self, kinds):
        """{org id: members of its groups whose type is in kinds}"""
        out = defaultdict(set)
        for cid, (k, oid, _) in self.ties.items():
            if k == "organisation" and cid in self.types and self.types[cid].type in kinds:
                out[oid] |= _members(self.c.chats[cid])
        return out

    def _internal_by_overlap(self, cids):
        companies = {o.id for o in self.orgs if o.type == "company"}
        pool = self._org_members(("work_internal", "work_client"))
        by_id = {o.id: o for o in self.orgs}
        for cid in cids:
            mem = _members(self.c.chats[cid])
            if not mem:
                continue
            scored = sorted(((len(mem & pool[oid]), oid) for oid in companies), reverse=True)
            if not scored:
                continue
            k, oid = scored[0]
            runner = scored[1][0] if len(scored) > 1 else 0
            if k >= config.ORG_OVERLAP_MIN_MEMBERS and k / len(mem) >= config.ORG_OVERLAP_MIN_SHARE and k > runner:
                self.tie_org(cid, by_id[oid], "work_internal group, %d/%d members in %s's work groups"
                             % (k, len(mem), by_id[oid].name))

    def _tokens(self, folded):
        stop = {text.fold(w) for w in self.lex.get("community_token_stopwords", [])}
        stop |= {text.fold(w) for w in self.lex.get("alias_stopwords", [])}
        stop |= {text.fold(w) for w in self.lex.get("generic_brand_words", [])}
        gn = lexicon.load("group_names").get("community", {})
        cues = gn.get("strong", [])
        for a in self.seed_aliases.values():
            cues = cues + a
        rest = contacts._strip_words(folded, [text.fold(x) for x in cues])
        return {t for t in _TOKEN.findall(rest)
                if len(t) >= config.ORG_TOKEN_MIN_LEN and re.search(r"[^\W\d_]", t) and t not in stop}

    def _community_family(self, cids):
        by_id = {o.id: o for o in self.orgs}
        anchors = defaultdict(set)              # org id -> distinctive tokens of its alias-tied community groups
        family = defaultdict(set)               # org id -> members of its community groups
        for cid, (k, oid, _) in self.ties.items():
            if k == "organisation" and self.types.get(cid) and self.types[cid].type == "community":
                anchors[oid] |= self._tokens(text.fold(self.c.chats[cid].name_clean))
                family[oid] |= _members(self.c.chats[cid])
        left = list(cids)
        # 1. a shared distinctive name token with an alias-tied community group
        for cid in list(left):
            toks = self._tokens(text.fold(self.c.chats[cid].name_clean))
            hit = sorted((oid, sorted(toks & a)) for oid, a in anchors.items() if toks & a)
            if len(hit) == 1:
                oid, shared = hit[0]
                self.tie_org(cid, by_id[oid], "community group, shares name token %s with %s's community groups"
                             % ("+".join(map(repr, shared)), by_id[oid].name))
                family[oid] |= _members(self.c.chats[cid])
                left.remove(cid)
        # 2. shared members with a group already in the family, until nothing changes
        changed = True
        while changed:
            changed = False
            for cid in list(left):
                mem = _members(self.c.chats[cid])
                hit = sorted((oid, len(mem & f)) for oid, f in family.items()
                             if len(mem & f) >= config.ORG_COMMUNITY_MIN_SHARED)
                if len(hit) == 1:
                    oid, k = hit[0]
                    self.tie_org(cid, by_id[oid], "community group, %d member(s) shared with %s's community groups"
                                 % (k, by_id[oid].name))
                    family[oid] |= mem
                    left.remove(cid)
                    changed = True

    def people_ties(self):
        home = self.place.get("residence")
        for cid in sorted(self.c.chats):
            if cid in self.ties:
                continue
            ch = self.c.chats[cid]
            ms = self.c.by_chat.get(cid, [])
            others = [p for p in dict.fromkeys(ch.participants) if p and p != "ME"]
            if not ch.is_group and others:
                self.tie_person(cid, others[0], "1:1")
                continue
            sent = Counter(m.sender_id for m in ms if not m.is_me and m.sender_id)
            if sent:
                order = {p: i for i, p in enumerate(others)}
                p = sorted(sent, key=lambda x: (-sent[x], order.get(x, len(order)), x))[0]
                self.tie_person(cid, p, "most active member (%d msgs)" % sent[p])
            elif others:
                self.tie_person(cid, others[0], "first member (nobody but ME writes)")
            else:
                home = home or self.get_place("residence", "needed for a chat with nobody but ME")
                self.tie_org(cid, home, "nobody but ME in it")

    # ---- links -------------------------------------------------------------------
    def _name_aliases(self, pid):
        hits = []
        for n in self.d[pid].all_names():
            hits += [name for name, _ in aliases.find(self.seed_aliases, text.fold(n))]
        return list(dict.fromkeys(hits))

    def _work_orgs(self, pid):
        """Companies whose internal groups this person is in."""
        out = []
        for cid, _ in self.d[pid].groups:
            k, oid, _ = self.ties.get(cid, ("", "", ""))
            if k == "organisation" and cid in self.types and self.types[cid].type == "work_internal":
                o = next(x for x in self.orgs if x.id == oid)
                if o.type == "company" and o not in out:
                    out.append(o)
        return out

    def _dm_alias_org(self, pid):
        dm = self.d[pid].dm_chat
        if not dm:
            return None
        seen = Counter()
        for m in self.c.by_chat.get(dm, []):
            for name, _ in aliases.find(self.seed_aliases, text.fold(m.text)):
                seen[name] += 1
        if not seen:
            return None
        top = seen.most_common(2)
        if len(top) > 1 and top[0][1] == top[1][1]:
            return None
        return self.by_alias_org[top[0][0]], top[0][1]

    def link_people(self):
        # A colleague with no evidence for any org works for ME's company, but only when there is
        # exactly one: with two, a guess is as likely to pollute the wrong org as to help the right one.
        companies = [o for o in self.orgs if o.source == "seed"]
        main = companies[0] if len(companies) == 1 else None
        seeded = set((self.c.seed or {}).get("circles") or {})
        for pid in sorted(self.circles):
            circle = self.circles[pid]
            if pid not in self.d:
                continue
            p = self.d[pid]
            if (config.ORG_LINK_NEEDS_DIRECT_TIE and pid not in seeded and not (p.dm_chat or p.to_me or p.from_me)
                    and not self._in_small_org_group(pid)):
                continue      # a group member ME never exchanged a word with: linking them only dilutes the org
            if circle in config.ORG_RUNS_CIRCLES:
                found = [(self.by_alias_org[n], "own name carries %r's alias" % n) for n in self._name_aliases(pid)]
                found += [(o, "in %s's internal groups" % o.name) for o in self._work_orgs(pid)]
                if not found:
                    hit = self._dm_alias_org(pid)
                    if hit:
                        found = [(hit[0], "1:1 chat names %s %d times" % (hit[0].name, hit[1]))]
                if not found and circle == "colleague" and main is not None:
                    found = [(main, "colleague with no other evidence -> the only seeded company")]
                for o, why in self._dedupe(found):
                    self.links[pid].append((o.id, "runs", "%s; %s" % (circle, why)))
            elif circle in config.ORG_SUPPORTS_CIRCLES:
                o, why = self._staff_place(pid)
                self.links[pid].append((o.id, "supports", "%s; %s" % (circle, why)))

    def _in_small_org_group(self, pid):
        """In a group of at most ORG_LINK_SMALL_GROUP_MAX participants that is tied to an org (D19)."""
        n_max = config.ORG_LINK_SMALL_GROUP_MAX
        if n_max is None or self.rules.get(pid) in ("propagation", "default"):
            return False          # a circle borrowed from the group itself is no evidence of dealing with ME
        return any(n <= n_max and self.ties.get(cid, ("",))[0] == "organisation" for cid, n in self.d[pid].groups)

    @staticmethod
    def _dedupe(found):
        seen, out = set(), []
        for o, why in found:
            if o.id not in seen:
                seen.add(o.id)
                out.append((o, why))
        return out

    def _staff_place(self, pid):
        folded = [text.fold(n) for n in self.d[pid].all_names()]
        for ptype, spec in self.places_lex.items():
            hits = [h for f in folded for h in lexicon.find(spec.get("person_cues", []), f)]
            if hits:
                return self.get_place(ptype, "staff member's name %r" % hits[0]), "name cue %r" % hits[0]
        for cid, _ in self.d[pid].groups:
            k, oid, _ = self.ties.get(cid, ("", "", ""))
            o = next((x for x in self.orgs if x.id == oid), None) if k == "organisation" else None
            if o is not None and o.source == "place":
                return o, "member of %s" % cid
        return self.get_place("residence", "staff"), "staff, no other place -> Home"

    # ---- finish --------------------------------------------------------------------
    def prune(self):
        """Evidence-only places with nothing tied or linked are dropped (an empty org only costs)."""
        used = {v for k, v, _ in self.ties.values() if k == "organisation"}
        used |= {o for ls in self.links.values() for o, _, _ in ls}
        keep = []
        for o in self.orgs:
            always = o.source == "place" and self.places_lex.get(o.type, {}).get("always")
            if o.source == "place" and not always and o.id not in used:
                continue
            keep.append(o)
        self.orgs = keep


def build(c, d, types, circles=None, rules=None):
    """rules: {person id: circle rule name}, so the small-group link exception can skip borrowed circles."""
    b = _Builder(c, d, types, circles, rules)
    b.seeded()
    for ptype, spec in b.places_lex.items():
        if spec.get("always"):
            b.get_place(ptype, "always created")
    b.groups()
    b.people_ties()
    b.link_people()
    b.prune()
    return Result(b.orgs, dict(b.ties), {p: ls for p, ls in b.links.items() if ls})


def to_output(r):
    """(organisations, chats, {person id: links}) in the output.json shapes."""
    orgs = [o.as_output() for o in r.orgs]
    chats = [{"chat_id": cid, kind: val} for cid, (kind, val, _) in sorted(r.ties.items())]
    links = {p: [{"organisation": o, "link": l} for o, l, _ in ls] for p, ls in sorted(r.links.items())}
    return orgs, chats, links


# ==========================================================================
# Debug print
# ==========================================================================
def print_orgs(c, d, types, r, out=None):
    import sys
    out = out or sys.stdout
    for o in r.orgs:
        chats, people = r.chats_of(o.id), r.people_of(o.id)
        print("%s  %r  %s/%s/%s  [%s: %s]  %d chats + %d people" % (
            o.id, o.name, o.type, o.side, o.role, o.source, "; ".join(o.why), len(chats), len(people)), file=out)
        for cid in chats:
            print("   chat %-6s %-13s %-40s  %s" % (cid, types[cid].type if cid in types else "1:1",
                                                  c.chats[cid].name_clean[:40], r.ties[cid][2]), file=out)
        for p in people:
            for oid, link, why in r.links[p]:
                if oid == o.id:
                    print("   %-4s %-6s %-28s  %s" % (link, p, d[p].display_name[:28] if p in d else "", why), file=out)


def print_group_ties(c, types, r, out=None):
    import sys
    out = out or sys.stdout
    for cid in sorted(types):
        kind, val, why = r.ties[cid]
        print("%-6s %-13s %-40s -> %-13s %s" % (cid, types[cid].type, c.chats[cid].name_clean[:40],
                                                val, why), file=out)


def main(argv=None):
    import argparse
    import sys

    from .corpus import build_corpus
    from .io import load_input

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="python -m coldstart.orgs", description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--groups", action="store_true", help="every group's tie and why, instead of the orgs")
    a = ap.parse_args(argv)
    c = build_corpus(*load_input(a.input_dir))
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    r = build(c, d, types, (c.seed or {}).get("circles") or {})
    if a.groups:
        print_group_ties(c, types, r)
    else:
        print_orgs(c, d, types, r)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
