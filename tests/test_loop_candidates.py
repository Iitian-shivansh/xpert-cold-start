"""Loop window and candidates (plan 4.5 a-b).

Synthetic rows only; every name here is invented. ME is "Tovin Zarkle".
"""
import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from coldstart import config, lexicon, text
from coldstart.corpus import build_corpus
from coldstart.loops import candidates, window

IST = timezone(timedelta(hours=5, minutes=30))


def ts(y, mo, d, h=12, mi=0):
    return int(datetime(y, mo, d, h, mi, tzinfo=IST).timestamp())


class Window(unittest.TestCase):
    def test_midnight_ist_14_days_before_the_last_day(self):
        last = ts(2026, 9, 6, 22, 59)
        self.assertEqual(window.scored_from(last), ts(2026, 8, 23, 0, 0))
        self.assertEqual(window.window_start(last), ts(2026, 8, 22, 0, 0))

    def test_last_message_just_after_midnight_still_uses_its_own_day(self):
        self.assertEqual(window.scored_from(ts(2026, 9, 7, 0, 1), 7), ts(2026, 8, 31, 0, 0))

    def test_day_is_the_ist_day_not_utc(self):
        # 2026-09-06 23:30 UTC is already 7 Sep in IST
        last = int(datetime(2026, 9, 6, 23, 30, tzinfo=timezone.utc).timestamp())
        self.assertEqual(window.scored_from(last, 7), ts(2026, 8, 31, 0, 0))

    def test_days_and_margin_are_configurable(self):
        last = ts(2026, 9, 6, 9)
        self.assertEqual(window.scored_from(last, 7), ts(2026, 8, 30, 0, 0))
        self.assertEqual(window.window_start(last, 7, 0), ts(2026, 8, 30, 0, 0))
        self.assertEqual(window.window_start(last, 7, 2), ts(2026, 8, 28, 0, 0))


T0 = ts(2026, 9, 1, 9)


def chat(cid, parts, name, group=True):
    return {"chat_id": cid, "name": name, "is_group": group, "participants": ["ME"] + parts}


class Msgs:
    def __init__(self, t=T0):
        self.rows, self.t = [], t

    def add(self, cid, sender, body, gap=60):
        self.t += gap
        self.rows.append({"id": "m%d" % len(self.rows), "chat_id": cid, "sender_id": sender,
                          "sender_name": "Tovin Zarkle" if sender == "ME" else "", "ts": self.t,
                          "kind": "text", "body": body, "quoted_id": None})
        return self.rows[-1]["id"]


CHATS = [chat("D1", ["P1"], "Kavo Pell", group=False),
         chat("G1", ["P1", "P2", "P3"], "Pell Builders"),          # ME writes here
         chat("G2", ["P2", "P3", "P4"], "Lane 4 Residents"),       # ME silent, never mentioned
         chat("G3", ["P2", "P3", "P4"], "Weekend Cycling"),        # ME silent but named
         chat("G4", ["P5"], "Two of us")]                          # a two-person "group"


def found(rows, chats=CHATS):
    c = build_corpus(chats, rows, {})
    return {x.msg_id: x for x in candidates.find(c)}, c


class Cues(unittest.TestCase):
    def cues(self, s):
        return candidates.cues_of(text.fold(s), T0)

    def test_english_hinglish_bengali_requests(self):
        for s in ("pls send the form", "bhai bill bhej do", "ektu pathiye dao", "kindly share the deck"):
            self.assertIn("request", self.cues(s), s)

    def test_commitments(self):
        for s in ("i'll send it tonight", "kal kar dunga", "ami kore debo", "ill call him", "on it"):
            self.assertIn("commitment", self.cues(s), s)

    def test_ill_alone_is_not_a_commitment(self):
        self.assertNotIn("commitment", self.cues("feeling ill today"))

    def test_deadline_word_needs_a_date(self):
        self.assertIn("deadline", self.cues("submit by friday"))
        self.assertNotIn("deadline", self.cues("went by car"))

    def test_questions_times_money(self):
        self.assertIn("question", self.cues("which one is better?"))
        self.assertIn("question", self.cues("kobe asbe"))
        self.assertIn("time", self.cues("meet at 3 pm"))
        self.assertIn("time", self.cues("5 baje aana"))
        self.assertIn("money", self.cues("rs 450 per kg"))
        self.assertIn("money", self.cues("₹1200 transfer"))

    def test_plain_chat_has_no_cue(self):
        self.assertEqual(self.cues("the weather was lovely"), {})


class Filters(unittest.TestCase):
    def test_direct_chat_with_a_cue_is_a_candidate(self):
        m = Msgs()
        a = m.add("D1", "P1", "can you check the invoice")
        b = m.add("D1", "P1", "the weather was lovely")
        got, _ = found(m.rows)
        self.assertEqual(got[a].scope, "direct")
        self.assertNotIn(b, got)

    def test_silent_unmentioned_group_is_skipped(self):
        m = Msgs()
        a = m.add("G2", "P2", "pls pay the maintenance by friday")
        got, c = found(m.rows)
        self.assertNotIn(a, got)
        self.assertEqual(candidates.explain(c, a)["skipped"], "group where ME is silent and unmentioned")

    def test_group_where_me_is_named_is_in_scope(self):
        m = Msgs()
        m.add("D1", "ME", "hi")          # ME's name comes from ME's own messages
        a = m.add("G3", "P2", "Tovin can you send the route?")
        got, _ = found(m.rows)
        self.assertEqual(got[a].scope, "group:addressed")

    def test_group_messages_must_involve_me(self):
        m = Msgs()
        far = m.add("G1", "P2", "pls send the drawings")
        near = m.add("G1", "P3", "pls share the quote", gap=10 * 3600)
        me = m.add("G1", "ME", "will send tomorrow")
        got, _ = found(m.rows)
        self.assertNotIn(far, got)                  # 10 h before ME spoke
        self.assertEqual(got[near].scope, "group:near-me")
        self.assertEqual(got[me].scope, "group:me")

    def test_two_person_group_counts_as_direct(self):
        m = Msgs()
        a = m.add("G4", "P5", "send the photos pls")
        got, _ = found(m.rows)
        self.assertEqual(got[a].scope, "direct")

    def test_bare_media_ack_and_forward_are_skipped(self):
        m = Msgs()
        ids = [m.add("D1", "P1", "[photo]"), m.add("D1", "P1", "ok thanks 👍"),
               m.add("D1", "P1", "Forwarded: please share with everyone you know"),
               m.add("D1", "P1", "good morning"), m.add("D1", "P1", "🙏🙏")]
        got, c = found(m.rows)
        for i in ids:
            self.assertNotIn(i, got)
        self.assertEqual(candidates.explain(c, ids[0])["skipped"], "bare media")
        self.assertEqual(candidates.explain(c, ids[2])["skipped"], "forward")

    def test_forward_word_later_in_a_message_is_a_request(self):
        m = Msgs()
        a = m.add("D1", "P1", "pls forward the invoice to accounts")
        got, _ = found(m.rows)
        self.assertIn(a, got)

    def test_long_message_with_url_from_someone_else_is_a_forward(self):
        m = Msgs()
        a = m.add("D1", "P1", "please read " + "x " * config.LOOP_FORWARD_MIN_CHARS + "https://ex.example/a")
        got, _ = found(m.rows)
        self.assertNotIn(a, got)

    def test_messages_before_the_window_are_skipped(self):
        m = Msgs()
        old = m.add("D1", "P1", "pls send the form")
        new = m.add("D1", "P1", "pls send the form again", gap=20 * 86400)
        got, c = found(m.rows)
        self.assertNotIn(old, got)
        self.assertIn(new, got)
        self.assertEqual(candidates.explain(c, old)["skipped"], "before window")

    def test_quoted_id_is_never_needed(self):
        m = Msgs()
        a = m.add("D1", "P1", "pls send the form")
        rows = [dict(r, quoted_id="nope") for r in m.rows]
        self.assertEqual(set(found(rows)[0]), set(found(m.rows)[0]))
        self.assertIn(a, found(rows)[0])


class Switches(unittest.TestCase):
    def setUp(self):
        self.saved = (config.LOOP_OCCASIONS, config.LOOP_TURN_CUES)

    def tearDown(self):
        config.LOOP_OCCASIONS, config.LOOP_TURN_CUES = self.saved

    def test_first_wish_of_the_day_in_an_in_scope_group(self):
        config.LOOP_OCCASIONS = True
        m = Msgs()
        m.add("G1", "ME", "hello all", gap=0)
        first = m.add("G1", "P2", "Happy birthday Kavo!", gap=20 * 3600)
        second = m.add("G1", "P3", "Happy 40th Kavo 🎉")
        silent = m.add("G2", "P2", "Happy birthday Lune!")
        got, _ = found(m.rows)
        self.assertEqual(got[first].scope, "group:occasion")
        self.assertNotIn(second, got)
        self.assertNotIn(silent, got)
        config.LOOP_OCCASIONS = False
        self.assertNotIn(first, found(m.rows)[0])

    def test_turn_cues(self):
        m = Msgs()
        a = m.add("D1", "P1", "need a new kettle")
        b = m.add("D1", "P1", "Blue one")
        config.LOOP_TURN_CUES = False
        got, c = found(m.rows)
        self.assertIn(a, got)
        self.assertNotIn(b, got)
        self.assertIn("request:need", candidates.explain(c, b)["turn_cues"])
        config.LOOP_TURN_CUES = True
        self.assertIn("turn", found(m.rows)[0][b].cues)


class Lexicon(unittest.TestCase):
    def test_bad_category_fails_loudly(self):
        d = tempfile.mkdtemp()
        try:
            for f in os.listdir(lexicon.DEFAULT_DIR):
                shutil.copy(os.path.join(lexicon.DEFAULT_DIR, f), d)
            with open(os.path.join(d, "loop_cues.json"), "w", encoding="utf-8") as fh:
                json.dump({"requests": {"en": ["pls"]}}, fh)
            os.environ["COLDSTART_LEXICONS"] = d
            candidates.reload()
            with self.assertRaises(lexicon.LexiconError):
                lexicon.load("loop_cues")
        finally:
            os.environ.pop("COLDSTART_LEXICONS", None)
            candidates.reload()
            shutil.rmtree(d)


class MeSilentCap(unittest.TestCase):
    """A 1:1 chat where ME (almost) never writes keeps only its last few money / deadline / ask candidates (D14)."""

    def rows(self, n_cue=12, me_msgs=0):
        m = Msgs()
        ids = []
        for i in range(n_cue):
            ids.append(m.add("D1", "P1", "pls pay 1200 by friday, invoice %d" % i, gap=3600))
            m.add("D1", "P1", "did you like the new colours %d?" % i)        # question / time cues only
            m.add("D1", "P1", "store opens at 10 am")
        for _ in range(me_msgs):
            m.add("D1", "ME", "ok")
        return m.rows, ids

    def test_cap_keeps_the_last_cue_candidates(self):
        rows, ids = self.rows()
        got, c = found(rows)
        self.assertEqual(candidates.me_silent_chats(c), {"D1"})
        self.assertEqual(sorted(got), sorted(ids[-config.LOOP_ME_SILENT_KEEP:]))

    def test_off_and_zero(self):
        rows, ids = self.rows()
        old = config.LOOP_ME_SILENT_KEEP
        try:
            config.LOOP_ME_SILENT_KEEP = None
            got, _ = found(rows)
            self.assertTrue(set(ids) <= set(got) and len(got) > len(ids))
            config.LOOP_ME_SILENT_KEEP = 0
            got, _ = found(rows)
            self.assertEqual(got, {})
        finally:
            config.LOOP_ME_SILENT_KEEP = old

    def test_chat_where_me_writes_is_not_capped(self):
        rows, ids = self.rows(n_cue=8, me_msgs=5)          # 29 msgs, ME 5 (17%)
        got, c = found(rows)
        self.assertEqual(candidates.me_silent_chats(c), set())
        self.assertTrue(set(ids) <= set(got))

    def test_short_chat_is_not_capped(self):
        rows, ids = self.rows(n_cue=6)                     # 18 msgs < LOOP_ME_SILENT_MIN_MSGS
        got, c = found(rows)
        self.assertEqual(candidates.me_silent_chats(c), set())
        self.assertTrue(set(ids) <= set(got))


if __name__ == "__main__":
    unittest.main()
