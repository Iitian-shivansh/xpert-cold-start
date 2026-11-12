"""Circles (plan 4.3): one test or more per rule and guard.

Synthetic rows only; every name here is invented. ME is "Tovin Zarkle", so ME's surname is "zarkle".
"""
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

import check
from coldstart import circles, config, lexicon, orgs, pipeline
from coldstart.contacts import build_dossiers, type_groups
from coldstart.corpus import build_corpus

IST = timezone(timedelta(hours=5, minutes=30))
T0 = int(datetime(2026, 9, 9, 10, 0, tzinfo=IST).timestamp())
SEED = {"organisations": ["QuillMarkPro"], "circles": {}}


def chat(cid, parts, name, group=True):
    return {"chat_id": cid, "name": name, "is_group": group, "participants": ["ME"] + parts}


def dm(cid, pid, name):
    return chat(cid, [pid], name, group=False)


class Msgs:
    """Builds message rows with increasing timestamps."""
    def __init__(self):
        self.rows, self.t = [], 0

    def add(self, cid, sender, body, name=None):
        self.t += 60
        self.rows.append({"id": "m%d" % len(self.rows), "chat_id": cid, "sender_id": sender,
                          "sender_name": name or ("Tovin Zarkle" if sender == "ME" else ""),
                          "ts": T0 + self.t, "kind": "text", "body": body, "quoted_id": None})
        return self

    def many(self, cid, sender, n, body="ok"):
        for i in range(n):
            self.add(cid, sender, "%s %d" % (body, i))
        return self


def decide(chats, msgs=(), seed=None):
    seed = seed if seed is not None else SEED
    c = build_corpus(chats, list(msgs), seed)
    d = build_dossiers(c)
    meta = {}
    out = circles.build(c, d, type_groups(c, d), meta)
    return out, meta


class Spouse(unittest.TestCase):
    def setUp(self):
        self.chats = [dm("D1", "S1", "Mira Zarkle"), dm("D2", "F1", "Kavo Pell"),
                      chat("G1", ["S1", "F1"], "Zarkle Family")]
        self.m = Msgs().many("D1", "S1", 30).many("D1", "ME", 30).many("D2", "F1", 10)

    def test_top_volume_with_family_signal_is_spouse(self):
        out, meta = decide(self.chats, self.m.rows)
        self.assertEqual(out["S1"].circle, "spouse")
        self.assertEqual(out["S1"].rule, "spouse")
        self.assertIn("most two-way 1:1 messages (60; next 10)", out["S1"].reason)
        self.assertIn("ME's surname", out["S1"].reason)
        self.assertEqual(meta["spouse"], "S1")

    def test_exactly_one(self):
        out, _ = decide(self.chats, self.m.rows)
        self.assertEqual(sum(d.circle == "spouse" for d in out.values()), 1)

    def test_no_clear_lead_no_spouse(self):
        m = Msgs().many("D1", "S1", 30).many("D1", "ME", 10).many("D2", "F1", 30)
        out, meta = decide(self.chats, m.rows)
        self.assertNotEqual(out["S1"].circle, "spouse")
        self.assertIn("not 1.5x", meta["spouse_why"])

    def test_kin_term_in_name_vetoes(self):
        chats = [dm("D1", "S1", "Mummy"), dm("D2", "F1", "Kavo Pell"), chat("G1", ["S1"], "Zarkle Family")]
        out, meta = decide(chats, self.m.rows)
        self.assertEqual(out["S1"].circle, "parent")
        self.assertIn("kin term in their name", meta["spouse_why"])

    def test_a_stray_nickname_does_not_veto(self):
        # couples with kids say "ok mumma"; once in 30 messages is a nickname, not a parent
        m = Msgs().many("D1", "S1", 30).add("D1", "ME", "ok mumma see you").many("D1", "ME", 29).many("D2", "F1", 10)
        out, _ = decide(self.chats, m.rows)
        self.assertEqual(out["S1"].circle, "spouse")

    def test_seeded_spouse_turns_the_rule_off(self):
        seed = {"organisations": [], "circles": {"F1": "spouse"}}
        out, meta = decide(self.chats, self.m.rows, seed)
        self.assertEqual((out["F1"].circle, out["F1"].rule), ("spouse", "seed"))
        self.assertEqual(out["S1"].rule, "family")          # ME's surname, no longer a spouse candidate
        self.assertEqual(meta["spouse_why"], "a spouse is seeded")


class Staff(unittest.TestCase):
    def test_name_cue(self):
        out, _ = decide([dm("D1", "A1", "Baldev Driver")])
        self.assertEqual((out["A1"].circle, out["A1"].rule), ("staff", "staff"))
        self.assertIn("'driver'", out["A1"].reason)

    def test_home_suffix_but_not_with_me_surname(self):
        me = Msgs().add("D1", "ME", "ok").rows             # ME writes, so ME's name (and surname) is known
        out, _ = decide([dm("D1", "A1", "Sunita Home"), dm("D2", "A2", "Zarkle Home")], me)
        self.assertEqual(out["A1"].circle, "staff")
        self.assertNotEqual(out["A2"].circle, "staff")      # the family landline, not staff

    def test_home_must_be_the_last_word(self):
        out, _ = decide([dm("D1", "A1", "Home Loans Desk")])
        self.assertNotEqual(out["A1"].circle, "staff")

    def test_household_vocab(self):
        m = Msgs().add("D1", "A1", "sir aaj chutti chahiye").add("D1", "A1", "gaadi ki chabi rakh di")
        out, _ = decide([dm("D1", "A1", "Rampal")], m.rows)
        self.assertEqual(out["A1"].circle, "staff")

    def test_kitchen_and_gas_words(self):
        # D20: asking what to cook and saying the cylinder is running out is household staff talk
        m = Msgs().add("D1", "A1", "aaj dinner mein kya banana hai").add("D1", "A1", "naya cylinder book kar dena")
        out, _ = decide([dm("D1", "A1", "Meenal")], m.rows)
        self.assertEqual((out["A1"].circle, out["A1"].rule), ("staff", "staff"))

    def test_looks_after_known_child(self):
        chats = [dm("D1", "A1", "Baldev Driver"), dm("D2", "K1", "Ishu Zarkle")]
        m = Msgs().add("D2", "ME", "hi beta").add("D1", "A1", "school pickup done")
        out, _ = decide(chats, m.rows)
        self.assertEqual(out["K1"].circle, "child")
        self.assertEqual(out["A1"].looks_after, ["K1"])

    def test_no_child_known_no_looks_after(self):
        m = Msgs().add("D1", "A1", "school pickup done")
        out, _ = decide([dm("D1", "A1", "Baldev Driver")], m.rows)
        self.assertEqual(out["A1"].looks_after, [])


class Vendor(unittest.TestCase):
    def test_business_word_in_name(self):
        out, _ = decide([dm("D1", "A1", "Gopal Trading Company"), dm("D2", "A2", "Neha Yoga")])
        self.assertEqual(out["A1"].circle, "vendor")
        self.assertEqual(out["A2"].circle, "vendor")

    def test_trade_word_in_name(self):
        out, _ = decide([dm("D1", "A1", "Bose Printers"), dm("D2", "A2", "Lily Florists")])
        self.assertEqual(out["A1"].circle, "vendor")
        self.assertEqual(out["A2"].circle, "vendor")

    def test_org_alias_beats_business_word(self):
        out, _ = decide([dm("D1", "A1", "Ravi QMP Studio")])
        self.assertEqual(out["A1"].circle, "colleague")

    def test_supplier_vocab_needs_a_strong_word(self):
        m = Msgs().add("D1", "A1", "will send quotation with rates").add("D2", "A2", "payment and delivery done")
        out, _ = decide([dm("D1", "A1", "Hemant"), dm("D2", "A2", "Jai")], m.rows)
        self.assertEqual(out["A1"].circle, "vendor")
        self.assertEqual(out["A2"].circle, "friend")        # only weak words


class Work(unittest.TestCase):
    def setUp(self):
        self.chats = [chat("G1", ["A1", "A2", "Z1"], "Ferro Foods: QMP - Ads"),
                      chat("G2", ["A2", "A3"], "QMP Operations"),
                      dm("D1", "Z1", "Pria Zarkle")]

    def decide(self):
        return decide(self.chats, Msgs().add("G2", "ME", "hello team").rows)

    def test_client_group_member(self):
        out, _ = self.decide()
        self.assertEqual(out["A1"].circle, "client")
        self.assertIn("G1", out["A1"].reason)

    def test_internal_member_is_colleague_not_client(self):
        out, _ = self.decide()
        self.assertEqual(out["A2"].circle, "colleague")
        self.assertEqual(out["A3"].circle, "colleague")

    def test_family_guard_on_group_rules(self):
        # ME's surname in a client group: a relative in the family business, not a client
        out, _ = self.decide()
        self.assertEqual(out["Z1"].circle, "relative")
        self.assertEqual(out["Z1"].rule, "family")

    def test_client_by_vocab(self):
        m = Msgs().add("D1", "A1", "how is the campaign doing").add("D1", "ME", "sharing the report and roas")
        out, _ = decide([dm("D1", "A1", "Varun")], m.rows)
        self.assertEqual(out["A1"].circle, "client")

    def test_partner_meeting_invite(self):
        m = Msgs().add("D1", "ME", "Varun <> QuillMark Thursday 3pm")
        out, _ = decide([dm("D1", "A1", "Varun Ostrel")], m.rows)
        self.assertEqual(out["A1"].circle, "partner")

    def test_colleague_by_hr_vocab(self):
        m = Msgs().add("D1", "A1", "sir please share my offer letter").add("D1", "A1", "and the internship certificate")
        out, _ = decide([dm("D1", "A1", "Tara")], m.rows)
        self.assertEqual(out["A1"].circle, "colleague")


class Family(unittest.TestCase):
    def test_address_after_greeting(self):
        m = Msgs().add("D1", "ME", "hi mamaji, please call")
        out, _ = decide([dm("D1", "A1", "Prem Lal")], m.rows)
        self.assertEqual(out["A1"].circle, "relative")
        self.assertIn("'mamaji'", out["A1"].reason)

    def test_talking_about_is_not_address(self):
        m = Msgs().add("D1", "ME", "mamaji is coming tomorrow")
        out, _ = decide([dm("D1", "A1", "Prem Lal")], m.rows)
        self.assertEqual(out["A1"].circle, "friend")

    def test_sibling_word_needs_me_surname(self):
        m = Msgs().add("D1", "ME", "ok bhai see you").add("D2", "ME", "ok bhai see you")
        out, _ = decide([dm("D1", "A1", "Kunal Oberai"), dm("D2", "A2", "Kunal Zarkle")], m.rows)
        self.assertEqual(out["A1"].circle, "friend")       # "bhai" is said to friends
        self.assertEqual(out["A2"].circle, "sibling")

    def test_me_surname_without_dm_is_relative(self):
        out, _ = decide([chat("G1", ["A1", "A2"], "Picnic")],
                        Msgs().add("G1", "A1", "hello", name="Lata Zarkle").add("G1", "ME", "hi").rows)
        self.assertEqual(out["A1"].circle, "relative")

    def test_shares_surname_with_seeded_family(self):
        seed = {"organisations": [], "circles": {"S1": "sibling"}}
        chats = [dm("D1", "S1", "Anu Fennick"), dm("D2", "A1", "Rohit Fennick")]
        out, _ = decide(chats, seed=seed)
        self.assertEqual(out["A1"].circle, "relative")
        self.assertIn("S1 (sibling)", out["A1"].reason)

    def test_common_surname_is_not_family(self):
        # 4 contacts carry it (the seeded sibling included): more than CIRCLE_RARE_SURNAME_MAX, so strangers
        seed = {"organisations": [], "circles": {"S1": "sibling"}}
        chats = [dm("D1", "S1", "Anu Fennick")] + [dm("D%d" % i, "A%d" % i, "Rohit%d Fennick" % i) for i in (2, 3, 4)]
        out, _ = decide(chats, seed=seed)
        self.assertEqual((out["A2"].circle, out["A2"].rule), ("friend", "default"))


class WorkWords(unittest.TestCase):
    """D20: broad work talk in the 1:1 places someone nothing else placed, just before the friend default."""
    def test_three_work_words_make_a_colleague(self):
        m = Msgs().add("D1", "A1", "how is the start-up going").add("D1", "ME", "new project, saw your linkedin")
        out, _ = decide([dm("D1", "A1", "Varun")], m.rows)
        self.assertEqual((out["A1"].circle, out["A1"].rule), ("colleague", "work_vocab"))

    def test_two_are_not_enough(self):
        m = Msgs().add("D1", "A1", "how is the project").add("D1", "ME", "saw your linkedin")
        out, _ = decide([dm("D1", "A1", "Varun")], m.rows)
        self.assertEqual(out["A1"].circle, "friend")

    def test_friends_group_and_family_win(self):
        m = Msgs().add("D1", "A1", "how is the start-up going").add("D1", "ME", "new project, saw your linkedin")
        m.add("D2", "A2", "how is the start-up going").add("D2", "ME", "new project, saw your linkedin")
        chats = [dm("D1", "A1", "Varun"), chat("G1", ["A1", "A3"], "College Gang"), dm("D2", "A2", "Pria Zarkle")]
        out, _ = decide(chats, m.add("D3", "ME", "hi").rows)
        self.assertEqual(out["A1"].rule, "friend")          # a friends group comes first
        self.assertEqual(out["A2"].circle, "relative")      # ME's surname: never by work words

    def test_switch_off(self):
        m = Msgs().add("D1", "A1", "how is the start-up going").add("D1", "ME", "new project, saw your linkedin")
        old = config.CIRCLE_WORK_VOCAB_MIN
        try:
            config.CIRCLE_WORK_VOCAB_MIN = None
            out, _ = decide([dm("D1", "A1", "Varun")], m.rows)
        finally:
            config.CIRCLE_WORK_VOCAB_MIN = old
        self.assertEqual(out["A1"].circle, "friend")


class FriendAndPropagation(unittest.TestCase):
    def test_friends_group(self):
        out, _ = decide([chat("G1", ["A1", "A2"], "College Gang")])
        self.assertEqual((out["A1"].circle, out["A1"].rule), ("friend", "friend"))

    def test_family_group_propagates(self):
        out, _ = decide([chat("G1", ["A1", "A2", "A3"], "Fennick Family")])
        self.assertEqual((out["A1"].circle, out["A1"].rule), ("relative", "propagation"))

    def test_default_is_friend_with_reason(self):
        out, _ = decide([dm("D1", "A1", "Somebody")])
        self.assertEqual((out["A1"].circle, out["A1"].rule), ("friend", "default"))
        self.assertTrue(out["A1"].reason)

    def test_seed_wins_and_losers_are_kept(self):
        seed = {"organisations": [], "circles": {"A1": "vendor"}}
        out, _ = decide([dm("D1", "A1", "Baldev Driver")], seed=seed)
        self.assertEqual((out["A1"].circle, out["A1"].rule), ("vendor", "seed"))
        self.assertIn(("staff", "staff"), [(r, c) for r, c, _ in out["A1"].others])


class Safety(unittest.TestCase):
    def test_reasons_carry_no_names(self):
        chats = [dm("D1", "A1", "Baldev Driver"), chat("G1", ["A2", "A3"], "Fennick Family"),
                 dm("D2", "S1", "Mira Zarkle")]
        m = Msgs().many("D2", "S1", 30).many("D2", "ME", 30)
        out, meta = decide(chats, m.rows)
        blob = " ".join(d.reason for d in out.values()) + meta["spouse_why"]
        for word in ("Baldev", "Fennick", "Mira", "Zarkle", "zarkle", "fennick"):
            self.assertNotIn(word, blob)

    def test_bad_lexicon_fails_loudly(self):
        tmp = tempfile.mkdtemp()
        try:
            for f in os.listdir(lexicon.DEFAULT_DIR):
                shutil.copy(os.path.join(str(lexicon.DEFAULT_DIR), f), tmp)
            p = os.path.join(tmp, "circle_cues.json")
            with open(p, encoding="utf-8") as fh:
                data = json.load(fh)
            data["kin_terms"]["cousinish"] = ["x"]
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.environ["COLDSTART_LEXICONS"] = tmp
            lexicon.reload()
            with self.assertRaises(lexicon.LexiconError):
                lexicon.load("circle_cues")
        finally:
            os.environ.pop("COLDSTART_LEXICONS", None)
            lexicon.reload()
            shutil.rmtree(tmp)


class Pipeline(unittest.TestCase):
    def test_output_valid_and_links_need_a_direct_tie(self):
        # bigger than ORG_LINK_SMALL_GROUP_MAX, so the small-group exception (D19) does not apply
        big = ["A%d" % i for i in range(1, 11)]
        chats = [chat("G1", big, "QMP Operations"), dm("D1", "A1", "Neel")]
        m = Msgs().add("G1", "A1", "standup at 10").add("G1", "A2", "ok").add("D1", "A1", "joining")
        out = pipeline.build(chats, m.rows, SEED)
        self.assertEqual(check.validate(out, chats, m.rows), [])
        people = {p["id"]: p for p in out["people"]}
        self.assertEqual(people["A2"]["circle"], "colleague")
        self.assertIn("links", people["A1"])                # has a 1:1 chat with ME
        self.assertNotIn("links", people["A2"])             # in the group, never spoke with ME

    def test_small_group_links_own_evidence_only(self):
        # D19: in a small org group everyone deals with ME; a circle borrowed from the group is not evidence
        chats = [chat("G1", ["A1", "A2"], "QMP Operations"), chat("G2", ["S1", "S2"], "Groceries 4B"),
                 dm("D1", "S1", "Gopal driver")]
        out = pipeline.build(chats, Msgs().add("G2", "S2", "ok").rows, SEED)
        people = {p["id"]: p for p in out["people"]}
        self.assertIn("links", people["A2"])                # colleague by the internal group: own evidence
        self.assertEqual(people["S2"]["circle"], "staff")   # staff only by propagation from G2 ...
        self.assertNotIn("links", people["S2"])             # ... so no link
        old = config.ORG_LINK_SMALL_GROUP_MAX
        try:
            config.ORG_LINK_SMALL_GROUP_MAX = None
            out = pipeline.build(chats, [], SEED)
        finally:
            config.ORG_LINK_SMALL_GROUP_MAX = old
        self.assertNotIn("links", {p["id"]: p for p in out["people"]}["A2"])

    def test_link_rule_can_be_switched_off(self):
        chats = [chat("G1", ["A1", "A2"], "QMP Operations")]
        old = config.ORG_LINK_NEEDS_DIRECT_TIE
        try:
            config.ORG_LINK_NEEDS_DIRECT_TIE = False
            out = pipeline.build(chats, [], SEED)
        finally:
            config.ORG_LINK_NEEDS_DIRECT_TIE = old
        self.assertIn("links", {p["id"]: p for p in out["people"]}["A2"])


if __name__ == "__main__":
    unittest.main()
