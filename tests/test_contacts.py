"""Contact graph (plan 4.1): org aliases, lexicons, dossiers, group typing.

Synthetic rows only; every name here is invented.
"""
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from coldstart import aliases, lexicon
from coldstart.contacts import build_dossiers, type_groups
from coldstart.corpus import build_corpus

IST = timezone(timedelta(hours=5, minutes=30))
T0 = int(datetime(2026, 9, 9, 10, 0, tzinfo=IST).timestamp())
SEED = {"organisations": ["QuillMarkPro", "VEXOR"], "circles": {}}


def chat(cid, parts, name, group=True):
    return {"chat_id": cid, "name": name, "is_group": group, "participants": ["ME"] + parts}


def msg(mid, cid, sender, dt, body="hi", name=None, quoted=None):
    return {"id": mid, "chat_id": cid, "sender_id": sender,
            "sender_name": name or ("Tovin Zarkle" if sender == "ME" else "Person " + sender),
            "ts": T0 + dt, "kind": "text", "body": body, "quoted_id": quoted}


def typed(chats, msgs=(), seed=SEED):
    c = build_corpus(chats, list(msgs), seed)
    return type_groups(c, build_dossiers(c))


class Aliases(unittest.TestCase):
    def test_camelcase_initials_and_caps(self):
        self.assertEqual(aliases.for_name("QuillMark"), ["quillmark"])   # 2 initials of 1 word: too weak
        self.assertIn("pqr", aliases.for_name("PostQuillRay"))
        self.assertEqual(aliases.for_name("VEXOR"), ["vexor"])
        al = aliases.for_name("Brightloom Design")
        self.assertIn("brightloom", al)
        self.assertIn("bd", al)
        self.assertEqual(aliases.for_name("quillmark.com"), ["quillmark"])


class ClientNames(unittest.TestCase):
    def setUp(self):
        self.names = {
            "G1": "Ferro Foods: Vexor - Ad Targeting",
            "G2": "Vexor x KESTREL Marketing",
            "G3": "Mivo x Vexor ads",
            "G4": "Vexor: Ad Targeting - Tilezone + Fixora",
            "G5": "Lumo - Vexor: Ad Targeting",
            "G6": "Vexor: Finance",
            "G7": "Pune : VEXOR Community",
            "G8": "QMP Operations",
            "G9": "Vexor Meta AI",
            "G10": "Pebblewick & Thorne / SMM",
        }
        self.t = typed([chat(cid, [cid + "a", cid + "b"], n) for cid, n in self.names.items()])  # no shared members

    def test_client_variants(self):
        for cid in ("G1", "G2", "G3", "G4", "G5"):
            self.assertEqual(self.t[cid].type, "work_client", (cid, self.names[cid], self.t[cid].reasons))

    def test_not_client(self):
        self.assertEqual(self.t["G6"].type, "work_internal")     # finance is an internal word, not a brand
        self.assertEqual(self.t["G7"].type, "community")         # community word beats the alias
        self.assertEqual(self.t["G9"].type, "work_internal")     # alias without structure
        self.assertNotEqual(self.t["G10"].type, "work_client")   # structure but no org alias

    def test_initials_alias_internal(self):
        g = self.t["G8"]
        self.assertEqual(g.type, "work_internal")
        self.assertTrue(any("org alias" in r for r in g.reasons["work_internal"]))


class Composition(unittest.TestCase):
    def test_surname_share_beats_weak_home_cue(self):
        chats = [chat("G1", ["P1", "P2", "P3"], "Home sweet home")]
        msgs = [msg("M1", "G1", "P1", 0, name="Asha Zarkle"), msg("M2", "G1", "P2", 10, name="Ravi Zarkle"),
                msg("M3", "G1", "P3", 20, name="Mo Plinth"), msg("M4", "G1", "ME", 30)]
        g = typed(chats, msgs)["G1"]
        self.assertEqual(g.type, "family", g.reasons)

    def test_flat_number_name_beats_family_members(self):
        chats = [chat("G1", ["P1", "P2"], "4B & 9C")]
        msgs = [msg("M1", "G1", "P1", 0, name="Asha Zarkle"), msg("M2", "G1", "P2", 10, name="Ravi Zarkle"),
                msg("M3", "G1", "ME", 20)]                     # ME is "Tovin Zarkle"
        g = typed(chats, msgs)["G1"]
        self.assertEqual(g.type, "home_ops", g.reasons)
        self.assertTrue(any("home_ops name" in r for r in g.reasons["family"]))

    def test_family_name_keeps_full_member_votes(self):
        chats = [chat("G1", ["P1", "P2"], "Zarkle family kitchen")]
        msgs = [msg("M1", "G1", "P1", 0, name="Asha Zarkle"), msg("M2", "G1", "P2", 10, name="Ravi Zarkle"),
                msg("M3", "G1", "ME", 20)]
        g = typed(chats, msgs)["G1"]
        self.assertEqual(g.type, "family", g.reasons)
        self.assertFalse(any("home_ops name" in r for r in g.reasons["family"]))

    def test_large_silent_group_is_community(self):
        parts = ["P%d" % i for i in range(1, 15)]
        g = typed([chat("G1", parts, "Weekend Updates")], [msg("M1", "G1", "P1", 0)])["G1"]
        self.assertEqual(g.type, "community", g.reasons)

    def test_seed_circle_votes(self):
        seed = dict(SEED, circles={"P1": "parent", "P2": "sibling"})
        g = typed([chat("G1", ["P1", "P2", "P3"], "Sunday lunch")], seed=seed)["G1"]
        self.assertEqual(g.type, "family", g.reasons)

    def test_propagation_from_members_other_groups(self):
        team = ["P%d" % i for i in range(1, 6)]
        chats = [chat("G1", team, "QM Operations"), chat("G2", team[:4], "Acq numbers")]
        g = typed(chats)["G2"]
        self.assertEqual(g.type, "work_internal", g.reasons)
        self.assertTrue(any("other groups" in r for r in g.reasons["work_internal"]))

    def test_no_evidence_is_other(self):
        self.assertEqual(typed([chat("G1", ["P1", "P2"], "XQZ")])["G1"].type, "other")


class Dossiers(unittest.TestCase):
    def setUp(self):
        chats = [chat("C1", ["P1"], "Asha Didi", group=False), chat("G1", ["P1", "P2"], "Plinths")]
        msgs = [
            msg("M1", "C1", "P1", 0, name="Asha Z"), msg("M2", "C1", "P1", 30, name="Asha Z"),
            msg("M3", "C1", "ME", 600),                                   # replies to the run M1+M2
            msg("M4", "C1", "P1", 1000, name="Asha Zarkle"),              # never answered
            msg("M5", "G1", "P2", 2000, "pls check"),
            msg("M6", "G1", "ME", 2100, "done", quoted="M5"),             # ME -> P2 in a group
            msg("M7", "G1", "P2", 2200, "thanks", quoted="M6"),           # P2 -> ME in a group
            msg("M8", "G1", "ME", 2300, "np"),
        ]
        c = build_corpus(chats, msgs, SEED)
        self.d = build_dossiers(c)

    def test_names_dm_and_counts(self):
        p = self.d["P1"]
        self.assertEqual(p.dm_chat, "C1")
        self.assertEqual(p.dm_name, "Asha Didi")
        self.assertEqual(p.names, {"Asha Z": 2, "Asha Zarkle": 1})
        self.assertEqual((p.sent, p.to_me, p.from_me), (3, 3, 1))
        self.assertEqual(p.groups, [("G1", 3)])
        self.assertEqual((p.first_ts, p.last_ts), (T0, T0 + 1000))
        self.assertIn("family", p.cue_types)                          # "didi" in the 1:1 name

    def test_me_reply_rate(self):
        self.assertEqual((self.d["P1"].prompts, self.d["P1"].me_replied), (2, 1))
        p2 = self.d["P2"]
        self.assertEqual((p2.sent, p2.to_me, p2.from_me), (2, 1, 1))
        self.assertEqual((p2.prompts, p2.me_replied), (1, 1))

    def test_surname_skips_cue_words(self):
        # "Asha Didi": didi is a cue word, not a surname; "Asha Z": one letter is not a surname
        self.assertEqual(self.d["P1"].surnames, ("zarkle",))


class LiveEdit(unittest.TestCase):
    """Editing a lexicon file changes the result without touching code."""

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
        path = os.path.join(self.tmp, "group_names.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        fn(data)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        lexicon.reload()

    def test_new_cue_takes_effect(self):
        chats = [chat("G1", ["P1", "P2"], "Padel Thursdays")]
        self.assertEqual(typed(chats)["G1"].type, "other")
        self._edit(lambda d: d["friends"]["strong"].append("padel"))
        self.assertEqual(typed(chats)["G1"].type, "friends")

    def test_typo_fails_loudly(self):
        self._edit(lambda d: d.update({"famliy": {"strong": ["x"]}}))
        with self.assertRaises(lexicon.LexiconError):
            lexicon.load("group_names")

    def test_bad_regex_fails_loudly(self):
        self._edit(lambda d: d["home_ops"]["patterns"].append("(unclosed"))
        with self.assertRaises(lexicon.LexiconError):
            lexicon.load("group_names")


if __name__ == "__main__":
    unittest.main()
