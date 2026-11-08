#!/usr/bin/env python3
"""Permutation test: the same data under new ids and new names must score the same.

    py eval/permute.py data/dev                    # build data/permuted/dev-s1, run both rules-only, compare
    py eval/permute.py data/dev --seed 2 --shuffle-msgs
    py eval/permute.py data/dev --build-only       # just write the copy (e.g. for one LLM run on it)
    py eval/permute.py data/dev --compare OUT_ORIG OUT_PERM   # compare two existing outputs (e.g. LLM runs)

The copy (under data/, gitignored) has:
  - person ids (P..) and chat ids (C..) renumbered in a shuffled order, so nothing can lean on id order;
  - message ids (M..) renumbered in time order with a new width (--shuffle-msgs: shuffled too);
  - first names swapped among first names and surnames among surnames (a bijection), in sender names, chat names
    and message bodies, whole words, case kept. Tokens that are cue words in coldstart/lexicons (Mummy, Bhaiya,
    Sir, ...) or common words are left alone: those are legitimate role cues, not names;
  - every seeded organisation renamed to an invented word of the same shape (CamelCase parts / all caps), and
    every alias form of it (aliases.for_name: spaced, joined, initials) replaced by the new name's form;
  - the key, seed and silver goals rewritten with the same id maps, so the scores are comparable.
Then both inputs run through `python -m coldstart` with COLDSTART_LLM=0 (0 requests), both outputs are scored
with check.score, and the permuted output is mapped back to the original ids and diffed item by item: which
person changed circle, which chat changed tie, which org changed members. Ids and counts only on the terminal.
"""
import argparse
import json
import os
import random
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

from _common import ROOT, check, load_json, safe_write_json

sys.path.insert(0, str(ROOT / "tools"))
from coldstart import aliases, lexicon, text  # noqa: E402

PARTS = ("circles", "organisations", "chats", "goals", "loops_found", "loops_closed", "help")
_SYL = ("ka", "ri", "zo", "ven", "tal", "mor", "qui", "lex", "dar", "bo", "nu", "sen", "fy", "rok", "pa", "il")


def read_jsonl(p):
    with open(p, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def write_jsonl(rows, p):
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ maps
def id_map(ids, prefix, rng, shuffle=True, start=None):
    ids = sorted(set(ids), key=lambda s: (len(s), s))
    new = list(range(start or 1, (start or 1) + len(ids)))
    if shuffle:
        rng.shuffle(new)
    return {old: "%s%d" % (prefix, n) for old, n in zip(ids, new)}


def protected_words():
    """Words never swapped: every word in every lexicon, plus common words (the log exporter's list)."""
    out = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(k)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str):
            out.update(re.findall(r"[^\W\d_]+", text.fold(o)))
    for f in sorted(lexicon.lexicon_dir().glob("*.json")):
        walk(json.loads(f.read_text(encoding="utf-8")))
    try:
        import export_log
        out |= export_log.COMMON
    except Exception:
        pass
    return out


def name_map(messages, chats, rng, seed=None):
    """{folded token: folded token}: first names permuted among first names, surnames among surnames.
    Words of the seeded orgs' aliases stay out (a contact saved with the company in the name): they are renamed by
    org_map, and swapping a name into them would bring the old org name back."""
    prot = protected_words()
    for al in aliases.seed_aliases(seed or {}).values():
        for a in al:
            prot.update(a.split())
    firsts, lasts = Counter(), Counter()
    names = {m.get("sender_name") or "" for m in messages}
    for n in names:
        toks = [t for t in re.findall(r"[^\W\d_]+", text.fold(n)) if len(t) >= 3 and t not in prot]
        if not toks:
            continue
        firsts[toks[0]] += 1
        for t in toks[1:]:
            lasts[t] += 1
    lasts = Counter({t: n for t, n in lasts.items() if t not in firsts})
    out = {}
    for pool in (firsts, lasts):
        a = sorted(pool)
        b = a[:]
        if len(a) > 1:
            rng.shuffle(b)
            for i in range(len(b)):          # no token maps to itself (a derangement, if possible)
                if b[i] == a[i]:
                    j = (i + 1) % len(b)
                    b[i], b[j] = b[j], b[i]
        out.update(zip(a, b))
    return out


def invented(shape, rng, used):
    """A new org name with the same shape: CamelCase part lengths, or all caps of the same length."""
    while True:
        def word(n):
            s = ""
            while len(s) < n:
                s += rng.choice(_SYL)
            return s[:n]
        if shape.isupper():
            cand = word(len(shape)).upper()
        else:
            parts = re.findall(r"[A-Z][a-z0-9]*|[a-z0-9]+", shape) or [shape]
            cand = "".join(word(len(p)).capitalize() for p in parts)
            if " " in shape:
                cand = " ".join(word(len(w)).capitalize() for w in shape.split())
        if cand.lower() not in used:
            used.add(cand.lower())
            return cand


def org_map(seed, rng):
    """{old seed org name: new name} and the alias rewrites [(old folded alias, new folded alias)], longest first."""
    names, rewrites, used = {}, [], set()
    for o in (seed or {}).get("organisations") or []:
        old = o if isinstance(o, str) else (o or {}).get("name", "")
        if not old:
            continue
        new = invented(old, rng, used)
        names[old] = new
        oa, na = aliases.for_name(old), aliases.for_name(new)
        for a, b in zip(oa, na):
            rewrites.append((a, b))
        rewrites.append((text.fold(old), text.fold(new)))
    rewrites = sorted(set(rewrites), key=lambda t: -len(t[0]))
    return names, rewrites


def _case_like(src, new):
    if src.isupper() and len(src) > 1:
        return new.upper()
    if src[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


class Rewriter:
    """Whole-word, case-keeping replacement of org aliases (phrases) and name tokens, in one pass each."""

    def __init__(self, org_rewrites, org_names, names):
        self.org_exact = org_names
        self.org = dict(org_rewrites)
        self.names = names
        self.org_re = (re.compile(r"(?<![\w])(" + "|".join(re.escape(a).replace(r"\ ", r"\s+") for a, _ in org_rewrites)
                                  + r")(?![\w])", re.I) if org_rewrites else None)
        # a plural / possessive keeps its ending ("Sharmas", "Sharma's"): contacts.py strips it to find surnames
        self.name_re = (re.compile(r"(?<![\w])(" + "|".join(re.escape(t) for t in sorted(names, key=len, reverse=True))
                                   + r")((?:['’]s|s)?)(?![\w])", re.I) if names else None)
        self.hits = Counter()

    def __call__(self, s):
        if not s:
            return s
        for old, new in self.org_exact.items():          # exact CamelCase spelling first
            if old in s:
                self.hits["org"] += s.count(old)
                s = s.replace(old, new)
        if self.org_re:
            def org_sub(m):
                key = " ".join(text.fold(m.group(0)).split())
                new = self.org.get(key)
                if new is None:
                    return m.group(0)
                self.hits["org"] += 1
                return _case_like(m.group(0), new)
            s = self.org_re.sub(org_sub, s)
        if self.name_re:
            def name_sub(m):
                new = self.names.get(text.fold(m.group(1)))
                if new is None:
                    return m.group(0)
                self.hits["name"] += 1
                return _case_like(m.group(1), new) + m.group(2)
            s = self.name_re.sub(name_sub, s)
        return s


# ------------------------------------------------------------------ build
def build(input_dir, out_dir, seed_n=1, shuffle_msgs=False, silver=None):
    rng = random.Random(seed_n)
    inp = Path(input_dir)
    chats = read_jsonl(inp / "chats.jsonl")
    msgs = read_jsonl(inp / "messages.jsonl")
    seed = load_json(inp / "seed.json") if (inp / "seed.json").exists() else {}
    people = {p for c in chats for p in c["participants"]} | {m["sender_id"] for m in msgs}
    people.discard("ME")
    pm = id_map(people, "P", rng, start=500)
    cm = id_map([c["chat_id"] for c in chats], "C", rng, start=300)
    order = sorted(msgs, key=lambda m: (m["ts"], m["id"]))
    mm = id_map([m["id"] for m in msgs], "M", rng, shuffle=shuffle_msgs, start=100000)
    if not shuffle_msgs:                 # in time order
        mm = {m["id"]: "M%d" % (100000 + i) for i, m in enumerate(order)}
    nm = name_map(msgs, chats, rng, seed)
    onames, orew = org_map(seed, rng)
    rw = Rewriter(orew, onames, nm)
    P = lambda x: "ME" if x == "ME" else pm.get(x, x)   # noqa: E731

    new_chats = [dict(c, chat_id=cm[c["chat_id"]], name=rw(c.get("name") or ""),
                      participants=[P(p) for p in c["participants"]]) for c in chats]
    new_chats.sort(key=lambda c: c["chat_id"])
    new_msgs = [dict(m, id=mm[m["id"]], chat_id=cm[m["chat_id"]], sender_id=P(m["sender_id"]),
                     sender_name=rw(m.get("sender_name") or ""), body=rw(m.get("body") or ""),
                     quoted_id=mm.get(m.get("quoted_id")) if m.get("quoted_id") else m.get("quoted_id"))
                for m in order]
    new_seed = dict(seed)
    if "circles" in seed:
        new_seed["circles"] = {P(k): v for k, v in seed["circles"].items()}
    if "organisations" in seed:
        new_seed["organisations"] = [onames.get(o, o) if isinstance(o, str) else dict(o, name=onames.get(o.get("name"), o.get("name")))
                                     for o in seed["organisations"]]
    if seed.get("goals"):
        new_seed["goals"] = [dict(g, evidence=[mm.get(i, i) for i in g.get("evidence", [])]) for g in seed["goals"]]

    out = Path(out_dir)
    write_jsonl(new_chats, out / "chats.jsonl")
    write_jsonl(new_msgs, out / "messages.jsonl")
    safe_write_json(new_seed, out / "seed.json", input_dir)

    key = map_key(load_json(inp / "answers" / "answers.json"), pm, cm, mm, rw) if (inp / "answers" / "answers.json").exists() else None
    if key is not None:
        if silver and not key.get("goals"):
            key["goals"] = [dict(g, evidence=[mm.get(i, i) for i in g["evidence"]]) for g in silver]
        safe_write_json(key, out / "answers" / "answers.json", input_dir)
    maps = {"person": pm, "chat": cm, "message": mm}
    safe_write_json(maps, out / "_maps.json", input_dir)
    return maps, {"persons": len(pm), "chats": len(cm), "messages": len(mm), "first/last names swapped": len(nm),
                  "orgs renamed": len(onames), "org mentions rewritten": rw.hits["org"],
                  "name mentions rewritten": rw.hits["name"]}


def map_key(k, pm, cm, mm, rw):
    P = lambda x: "ME" if x == "ME" else pm.get(x, x)   # noqa: E731
    k = json.loads(json.dumps(k))
    for p in k.get("people", []):
        p["id"] = P(p["id"])
    for o in k.get("organisations", []):
        o["name"] = rw(o.get("name") or "")
    for c in k.get("chats", []):
        c["chat_id"] = cm.get(c["chat_id"], c["chat_id"])
        if c.get("person"):
            c["person"] = P(c["person"])
    for l in k.get("open_loops", []):
        l["chat_id"] = cm.get(l["chat_id"], l["chat_id"])
        l["owner"] = P(l["owner"])
        l["source_msgs"] = [mm.get(i, i) for i in l["source_msgs"]]
        if l.get("closed_by"):
            l["closed_by"] = mm.get(l["closed_by"], l["closed_by"])
    for g in k.get("goals", []):
        g["evidence"] = [mm.get(i, i) for i in g["evidence"]]
    if "loops_scored_from" in k:
        pass                              # timestamps are unchanged
    return k


# ------------------------------------------------------------------ run + compare
def run_rules(input_dir, out_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLM_")}
    env.update(COLDSTART_LLM="0", PYTHONPATH=str(ROOT))
    env.pop("COLDSTART_DEV", None)
    p = subprocess.run([sys.executable, "-m", "coldstart", str(input_dir), str(out_path)], env=env, cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode != 0 or not Path(out_path).exists():
        raise SystemExit("pipeline failed on %s:\n%s" % (input_dir, p.stderr[-2000:]))
    return load_json(out_path)


def back(out, maps):
    """The permuted output with every id mapped back to the original ones."""
    inv = {k: {v: o for o, v in m.items()} for k, m in maps.items()}
    P = lambda x: inv["person"].get(x, x)                # noqa: E731
    C = lambda x: inv["chat"].get(x, x)                  # noqa: E731
    M = lambda x: inv["message"].get(x, x)               # noqa: E731
    o = json.loads(json.dumps(out))
    for p in o["people"]:
        p["id"] = P(p["id"])
        if p.get("looks_after"):
            p["looks_after"] = sorted(P(x) for x in p["looks_after"])
    for c in o["chats"]:
        c["chat_id"] = C(c["chat_id"])
        if c.get("person"):
            c["person"] = P(c["person"])
    for l in o["open_loops"]:
        l.update(chat_id=C(l["chat_id"]), owner=P(l["owner"]), source_msg=M(l["source_msg"]))
        if l.get("closed_by"):
            l["closed_by"] = M(l["closed_by"])
    for g in o["goals"]:
        g["evidence"] = [M(i) for i in g["evidence"]]
    return o


def org_members(out):
    """{frozenset of members (chats + people)} per org: org ids and names differ by design, membership must not."""
    mem = {o["id"]: set() for o in out["organisations"]}
    for c in out["chats"]:
        if c.get("organisation") in mem:
            mem[c["organisation"]].add("chat:" + c["chat_id"])
    for p in out["people"]:
        for l in p.get("links") or []:
            if l.get("organisation") in mem:
                mem[l["organisation"]].add("%s:%s" % (l.get("link"), p["id"]))
    return {o["id"]: frozenset(mem[o["id"]]) for o in out["organisations"]}, {o["id"]: (o["type"], o["side"], o["role"]) for o in out["organisations"]}


def diff(a, b):
    """Item-by-item differences between the original output and the mapped-back permuted one (ids only)."""
    d = {}
    pa, pb = {p["id"]: p for p in a["people"]}, {p["id"]: p for p in b["people"]}
    d["people only in one"] = sorted(set(pa) ^ set(pb))
    d["circle changed"] = sorted(i for i in set(pa) & set(pb) if pa[i].get("circle") != pb[i].get("circle"))
    d["looks_after changed"] = sorted(i for i in set(pa) & set(pb) if pa[i].get("looks_after") != pb[i].get("looks_after"))
    ca = {c["chat_id"]: (c.get("person"), c.get("organisation")) for c in a["chats"]}
    cb = {c["chat_id"]: (c.get("person"), c.get("organisation")) for c in b["chats"]}
    ma, ta = org_members(a)
    mb, tb = org_members(b)
    # an org is "the same" when its members are; chats tied to orgs compare by the org's member set
    def tie(c, mem):
        p, o = c
        return ("person", p) if p else ("org", mem.get(o))
    d["chat tie changed"] = sorted(i for i in set(ca) | set(cb) if tie(ca.get(i, (None, None)), ma) != tie(cb.get(i, (None, None)), mb))
    sa, sb = Counter(ma.values()), Counter(mb.values())
    d["orgs (by members) only in original"] = sum((sa - sb).values())
    d["orgs (by members) only in permuted"] = sum((sb - sa).values())
    d["org type/side/role changed"] = sorted({ta[x] for x in ta} ^ {tb[x] for x in tb})
    la = {(l["source_msg"], l["status"], (l.get("help") or {}).get("action")) for l in a["open_loops"]}
    lb = {(l["source_msg"], l["status"], (l.get("help") or {}).get("action")) for l in b["open_loops"]}
    d["loops only in original"] = len(la - lb)
    d["loops only in permuted"] = len(lb - la)
    ga = {(g["area"], tuple(g["evidence"])) for g in a["goals"]}
    gb = {(g["area"], tuple(g["evidence"])) for g in b["goals"]}
    d["goals differ"] = len(ga ^ gb)
    return d


def scores(out, key, input_dir):
    chats, messages, seed, _ = check.load_input(input_dir)
    s = check.score(out, key, seed, messages)
    return {k: s.get(k) for k in PARTS}


def report(orig_dir, perm_dir, out_a, out_b, maps, key_a):
    key_b = load_json(Path(perm_dir) / "answers" / "answers.json")
    sa, sb = scores(out_a, key_a, orig_dir), scores(out_b, key_b, perm_dir)
    print("%-15s %9s %9s %8s" % ("part", "original", "permuted", "diff"))
    moved = []
    for k in PARTS:
        x, y = sa[k], sb[k]
        if x is None and y is None:
            continue
        dlt = (y or 0) - (x or 0)
        print("%-15s %9.4f %9.4f %+8.4f" % (k, x or 0, y or 0, dlt))
        if abs(dlt) > 1e-9:
            moved.append(k)
    print("\nitem diff (permuted output mapped back to original ids):")
    for k, v in diff(out_a, back(out_b, maps)).items():
        print("  %-38s %s" % (k, v if not isinstance(v, list) else ("%d %s" % (len(v), v[:20]) if v else "0")))
    return moved


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input_dir")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--shuffle-msgs", action="store_true", help="shuffle message ids too (not in time order)")
    ap.add_argument("--out", help="permuted copy folder (default data/permuted/<input>-s<seed>)")
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--compare", nargs=2, metavar=("OUT_ORIG", "OUT_PERM"), help="compare two existing outputs")
    ap.add_argument("--key", help="original key (default: the dedup key of <input>/answers/answers.json)")
    args = ap.parse_args(argv)
    inp = Path(args.input_dir)
    out_dir = Path(args.out or ROOT / "data" / "permuted" / ("%s-s%d%s" % (inp.name, args.seed, "m" if args.shuffle_msgs else "")))
    silver = None
    if inp.resolve() == (ROOT / "data" / "dev").resolve() and (ROOT / "data" / "silver" / "goals.json").exists():
        import goal_labels
        silver = goal_labels.load_silver(read_jsonl(inp / "messages.jsonl"))
    if args.key:
        key_a = load_json(args.key)
    else:
        # the dedup key built from the input's own answers (data/keys/ is rewritten by evaluate.py for any input)
        import dedupe_key
        key_a = dedupe_key.build(load_json(inp / "answers" / "answers.json"))
    if silver and not key_a.get("goals"):
        key_a = dict(key_a, goals=silver)
    if not args.compare:
        maps, info = build(inp, out_dir, args.seed, args.shuffle_msgs, silver)
        # replace the permuted key by the mapped version of the key the original is scored on
        rw_key = map_key(key_a, maps["person"], maps["chat"], maps["message"], lambda s: s)
        safe_write_json(rw_key, out_dir / "answers" / "answers.json", inp)
        print("built %s: %s" % (out_dir, info))
        if args.build_only:
            return 0
        rep = ROOT / "data" / "reports" / "permute"
        rep.mkdir(parents=True, exist_ok=True)
        out_a = run_rules(inp, rep / ("orig-%s.json" % inp.name))
        out_b = run_rules(out_dir, rep / ("perm-%s.json" % out_dir.name))
    else:
        maps = load_json(out_dir / "_maps.json")
        out_a, out_b = load_json(args.compare[0]), load_json(args.compare[1])
    moved = report(inp, out_dir, out_a, out_b, maps, key_a)
    print("\n%s" % ("SAME scores on every part" if not moved else "MOVED: " + ", ".join(moved)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
