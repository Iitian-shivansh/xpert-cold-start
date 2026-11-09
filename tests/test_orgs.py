"""Organisations, links and chat ties (plan 4.2 / 4.4).

Synthetic rows only; every name here is invented.
"""
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import check
from coldstart import aliases, lexicon, orgs, pipeline
from coldstart.contacts import build_dossiers, type_groups
from coldstart.corpus import build_corpus

IST = timezone(timedelta(hours=5, minutes=30))
T0 = int(datetime(2026, 9, 9, 10, 0, tzinfo=IST).timestamp())


def chat(cid, parts, name, group=True):
    return {"chat_id": cid, "name": name, "is_group": group, "participants": ["ME"] + parts}


def msg(mid, cid, sender, dt=0, body="hi", name=None):
    return {"id": mid, "chat_id": cid, "sender_id": sender,
            "sender_name": name or ("Tovin Zarkle" if sender == "ME" else "Person " + sender),
            "ts": T0 + dt, "kind": "text", "body": body, "quoted_id": None}


def run(chats, msgs=(), seed=None, circles=None):
    seed = seed if seed is not None else {"organisations": ["QuillMarkPro", "VEXOR"], "circles": {}}
    c = build_corpus(chats, list(msgs), seed)
    d = build_dossiers(c)
    t = type_groups(c, d)
    return orgs.build(c, d, t, circles if circles is not None else seed.get("circles", {}))


def tie(r, cid):
    kind, val, _ = r.ties[cid]
    if kind == "organisation":
        return r.org(val).name
    return val


class Aliases(unittest.TestCase):
    def test_spaced_camelcase(self):
        self.assertIn("quill mark pro", aliases.for_name("QuillMarkPro"))
        self.assertNotIn("quill mark", aliases.for_name("QuillMark"))   # 2 parts: too phrase-like


class SeededOrgs(unittest.TestCase):
    def setUp(self):
        self.r = run([
            chat("G1", ["A1", "A2"], "Ferro Foods: Vexor - Ad Targeting"),
            chat("G2", ["B1", "B2", "B3"], "QMP Operations"),
            chat("G3", ["B1", "B2", "B3", "B4"], "Weekly numbers"),       # no alias, same people as G2
            chat("G4", ["C1", "C2"], "Vexor: Finance"),
            chat("G5", ["D1", "D2"], "Lumo x QMP ads"),
        ], [msg("m1", "G3", "B1"), msg("m2", "G3", "B2", 5)])

    def test_one_org_per_seed_and_home(self):
        self.assertEqual(sorted(o.name for o in self.r.orgs), ["Home", "QuillMarkPro", "VEXOR"])

    def test_alias_ties(self):
        self.assertEqual(tie(self.r, "G1"), "VEXOR")
        self.assertEqual(tie(self.r, "G2"), "QuillMarkPro")
        self.assertEqual(tie(self.r, "G4"), "VEXOR")
        self.assertEqual(tie(self.r, "G5"), "QuillMarkPro")

    def test_internal_group_without_alias_follows_members(self):
        # typed work_internal by its members' other groups, then tied by member overlap (3 of 4)
        self.assertEqual(tie(self.r, "G3"), "QuillMarkPro")
        self.assertIn("3/4 members", self.r.ties["G3"][2])


class Companies(unittest.TestCase):
    def test_operations_group_is_a_helper_company(self):
        r = run([chat("G1", ["A1", "A2"], "Kestrel operations")],
                [msg("m%d" % i, "G1", "A1", i) for i in range(9)] + [msg("me", "G1", "ME", 20)])
        o = r.org(r.ties["G1"][1])
        self.assertEqual((o.name, o.type, o.role), ("Kestrel", "company", "helper"))

    def test_owner_when_me_runs_it(self):
        r = run([chat("G1", ["A1"], "Kestrel ops")],
                [msg("m1", "G1", "A1"), msg("m2", "G1", "ME", 5), msg("m3", "G1", "ME", 9)])
        self.assertEqual(r.org(r.ties["G1"][1]).role, "owner")

    def test_our_alias_is_not_a_new_company(self):
        r = run([chat("G1", ["A1"], "Vexor operations")])
        self.assertEqual(tie(r, "G1"), "VEXOR")
        self.assertEqual(len([o for o in r.orgs if o.type == "company"]), 2)


class CommunityFamily(unittest.TestCase):
    def setUp(self):
        big = ["X%d" % i for i in range(14)]
        self.r = run([
            chat("G1", big[:12] + ["K1"], "Vexor Makers Community"),  # alias: the anchor
            chat("G2", big[2:13], "Makers Circle Kochi"),              # shares the token makers
            chat("G3", ["K1", "Y1"], "Harbor Connect"),                # no shared token, shares a member with G1
            chat("G4", ["Z%d" % i for i in range(13)], "Lantern Founders"),   # nothing shared
        ])

    def test_family_joins_and_strangers_do_not(self):
        self.assertEqual(tie(self.r, "G1"), "VEXOR")
        self.assertEqual(tie(self.r, "G2"), "VEXOR")
        self.assertEqual(tie(self.r, "G3"), "VEXOR")
        self.assertEqual(self.r.ties["G4"][0], "person")


class PersonTies(unittest.TestCase):
    def test_one_to_one_is_always_the_person(self):
        r = run([chat("D1", ["A1"], "Ravi QMP", group=False)])
        self.assertEqual(r.ties["D1"], ("person", "A1", "1:1"))

    def test_other_groups_go_to_most_active_member(self):
        r = run([chat("G1", ["A1", "A2", "A3"], "Sunday brunch")],
                [msg("m1", "G1", "A2"), msg("m2", "G1", "A3", 1), msg("m3", "G1", "A3", 2),
                 msg("m4", "G1", "ME", 3), msg("m5", "G1", "ME", 4), msg("m6", "G1", "ME", 5)])
        self.assertEqual(r.ties["G1"][:2], ("person", "A3"))

    def test_family_group_with_alias_stays_with_a_person(self):
        r = run([chat("G1", ["A1", "A2"], "Vexor family picnic")])
        self.assertEqual(r.ties["G1"][0], "person")

    def test_me_only_group_goes_home(self):
        r = run([chat("G1", [], "Notes to self")], [msg("m1", "G1", "ME")])
        self.assertEqual(tie(r, "G1"), "Home")


class Places(unittest.TestCase):
    def test_home_ops_group_goes_home(self):
        r = run([chat("G1", ["A1", "A2"], "Groceries 4B")])
        self.assertEqual(tie(r, "G1"), "Home")

    def test_place_needs_evidence(self):
        r = run([chat("G1", ["A1", "A2"], "Sunday brunch")])
        self.assertEqual([o.type for o in r.orgs if o.source == "place"], ["residence"])

    def test_home_named_family_group_goes_home(self):
        # D19: the whole name is a home word -> Home; a longer name with 'home' in it stays with a person
        seed = {"organisations": [], "circles": {"A1": "spouse", "A2": "child"}}
        r = run([chat("G1", ["A1", "A2", "A3"], "Apna Ghar 🏡"),
                 chat("G2", ["A1", "A2", "A3"], "Home renovation plans")], seed=seed)
        self.assertEqual(tie(r, "G1"), "Home")
        self.assertEqual(r.ties["G2"][0], "person")

    def test_society_group(self):
        r = run([chat("G1", ["A%d" % i for i in range(5)], "Lotus Towers RWA")])
        self.assertEqual(r.org(r.ties["G1"][1]).type, "society")

    def test_school_needs_parents_or_pta(self):
        r = run([chat("G1", ["A1", "A2"], "Class 3 B parents"), chat("G2", ["B1", "B2"], "School gang 2009")])
        self.assertEqual(r.org(r.ties["G1"][1]).type, "school")
        self.assertEqual(r.ties["G2"][0], "person")


class Links(unittest.TestCase):
    def setUp(self):
        self.chats = [
            chat("G1", ["A1", "A2", "A3"], "QMP Operations"),
            chat("G2", ["C1", "A1"], "Ferro Foods: Vexor - Ad Targeting"),
            chat("D1", ["S1"], "Hemant Office", group=False),
            chat("D2", ["S2"], "Gopal driver", group=False),
            chat("D3", ["P1"], "Mira Vexor", group=False),
            chat("D5", ["A1"], "Neel", group=False),     # links need a direct tie to ME
        ]
        self.circles = {"A1": "colleague", "A2": "client", "A3": "vendor", "C1": "client",
                        "S1": "staff", "S2": "staff", "P1": "partner"}
        self.r = run(self.chats, circles=self.circles)

    def links(self, pid):
        return sorted((self.r.org(o).name, l) for o, l, _ in self.r.links.get(pid, []))

    def test_runs_only_for_colleagues_and_partners(self):
        self.assertEqual(self.links("A1"), [("QuillMarkPro", "runs")])   # internal group, not the client group
        self.assertEqual(self.links("P1"), [("VEXOR", "runs")])           # alias in own name
        for p in ("A2", "A3", "C1"):
            self.assertEqual(self.links(p), [], p)

    def test_staff_supports_their_place(self):
        self.assertEqual(self.links("S1"), [("Office", "supports")])
        self.assertEqual(self.links("S2"), [("Home", "supports")])

    def test_colleague_without_evidence(self):
        chats = self.chats + [chat("D4", ["Q1"], "Anu", group=False)]
        r = run(chats, circles={"Q1": "colleague"})
        self.assertNotIn("Q1", r.links)                                    # two seeded companies: no guess
        r = run(chats, seed={"organisations": ["VEXOR"], "circles": {}}, circles={"Q1": "colleague"})
        self.assertEqual([r.org(o).name for o, _, _ in r.links["Q1"]], ["VEXOR"])


class Output(unittest.TestCase):
    def test_pipeline_output_validates(self):
        chats = [chat("G1", ["A1", "A2"], "QMP Operations"), chat("G2", ["B1"], "Groceries 4B"),
                 chat("D1", ["A1"], "Ravi", group=False), chat("G3", [], "Notes")]
        msgs = [msg("m1", "G1", "A1"), msg("m2", "D1", "ME", 4), msg("m3", "G3", "ME", 8)]
        seed = {"organisations": ["QuillMarkPro"], "circles": {"A1": "colleague"}}
        out = pipeline.build(chats, msgs, seed)
        self.assertEqual(check.validate(out, chats, msgs), [])
        a1 = next(p for p in out["people"] if p["id"] == "A1")
        self.assertEqual(a1["links"][0]["link"], "runs")


class PlacesLexicon(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        for f in os.listdir(lexicon.DEFAULT_DIR):
            shutil.copy(os.path.join(lexicon.DEFAULT_DIR, f), self.tmp)
        os.environ["COLDSTART_LEXICONS"] = self.tmp
        lexicon.reload()

    def tearDown(self):
        os.environ.pop("COLDSTART_LEXICONS", None)
        lexicon.reload()
        shutil.rmtree(self.tmp)

    def _edit(self, fn):
        path = os.path.join(self.tmp, "org_names.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        fn(data)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        lexicon.reload()

    def test_new_place_cue_takes_effect(self):
        chats = [chat("G1", ["A1", "A2"], "Riverside chalet staff")]
        self.assertEqual(run(chats).ties["G1"][0], "person")
        self._edit(lambda d: d["places"]["vacation home"]["group_cues"].append("chalet"))
        self.assertEqual(run(chats).org(run(chats).ties["G1"][1]).type, "vacation home")

    def test_bad_place_type_fails_loudly(self):
        self._edit(lambda d: d["places"].update({"vacation_home": {"name": "x", "side": "home", "role": "owner"}}))
        with self.assertRaises(lexicon.LexiconError):
            lexicon.load("org_names")

    def test_bad_role_fails_loudly(self):
        self._edit(lambda d: d["places"]["school"].update({"role": "teacher"}))
        with self.assertRaises(lexicon.LexiconError):
            lexicon.load("org_names")


if __name__ == "__main__":
    unittest.main()
