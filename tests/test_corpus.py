"""Loading raw rows into the corpus: IST times, cleaning, kinds, quotes, turns.

Synthetic rows only.
"""
import unittest
from datetime import datetime, timedelta, timezone

from coldstart.corpus import build_corpus

IST = timezone(timedelta(hours=5, minutes=30))
T0 = int(datetime(2026, 9, 9, 10, 0, tzinfo=IST).timestamp())


def chat(cid, parts, group=False, name="Chat"):
    return {"chat_id": cid, "name": name, "is_group": group, "participants": parts}


def msg(mid, cid, sender, dt, body, kind="text", quoted=None, name=None):
    return {"id": mid, "chat_id": cid, "sender_id": sender,
            "sender_name": name or ("Me Person" if sender == "ME" else "Person " + sender),
            "ts": T0 + dt, "kind": kind, "body": body, "quoted_id": quoted}


class Loading(unittest.TestCase):
    def setUp(self):
        self.chats = [chat("C1", ["ME", "P1"]), chat("C2", ["ME", "P1", "P2"], True, "‎")]
        self.rows = [
            msg("M3", "C1", "P1", 120, "second"),
            msg("M1", "C1", "P1", 0, "Pls​  SEND it"),
            msg("M2", "C1", "ME", 60, "[photo]", kind="image_caption"),
            msg("M4", "C1", "ME", 200, "kal bhej dunga", kind="voice_transcript", quoted="M1"),
            msg("M5", "C2", "P2", 300, None, kind="sticker"),
            msg("M6", "C2", "ME", 400, "re that", quoted="M999"),
        ]
        self.c = build_corpus(self.chats, self.rows, {})

    def test_sorted_by_time_and_indexed(self):
        self.assertEqual([m.id for m in self.c.messages], ["M1", "M2", "M3", "M4", "M5", "M6"])
        self.assertEqual([m.id for m in self.c.by_chat["C1"]], ["M1", "M2", "M3", "M4"])
        self.assertIs(self.c.by_id["M3"], self.c.messages[2])

    def test_ist_datetime(self):
        m = self.c.by_id["M1"]
        self.assertEqual(m.dt.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual((m.dt.hour, m.dt.minute), (10, 0))
        self.assertEqual(self.c.now_ts, T0 + 400)

    def test_original_kept_and_clean_copies(self):
        m = self.c.by_id["M1"]
        self.assertEqual(m.body, "Pls​  SEND it")
        self.assertEqual(m.text, "Pls SEND it")
        self.assertEqual(m.low, "pls send it")

    def test_media(self):
        self.assertEqual(self.c.by_id["M2"].media, "photo")
        self.assertIsNone(self.c.by_id["M1"].media)

    def test_voice_transcript_is_plain_text(self):
        m = self.c.by_id["M4"]
        self.assertEqual(m.kind, "voice_transcript")
        self.assertTrue(m.has_text)
        self.assertEqual(m.low, "kal bhej dunga")
        self.assertIsNone(m.media)

    def test_unknown_kind_and_null_body_survive(self):
        m = self.c.by_id["M5"]
        self.assertEqual(m.body, "")
        self.assertFalse(m.has_text)

    def test_quotes(self):
        self.assertEqual(self.c.by_id["M4"].quoted_id, "M1")
        self.assertIs(self.c.quoted(self.c.by_id["M4"]), self.c.by_id["M1"])
        self.assertEqual([m.id for m in self.c.replies_to("M1")], ["M4"])
        # A quote pointing at a message we don't have is kept but resolves to None.
        self.assertEqual(self.c.by_id["M6"].quoted_id, "M999")
        self.assertIsNone(self.c.quoted(self.c.by_id["M6"]))

    def test_chat_names(self):
        self.assertEqual(self.c.chats["C2"].name, "‎")
        self.assertEqual(self.c.chats["C2"].name_clean, "")
        self.assertTrue(self.c.chats["C2"].is_group)

    def test_me_name(self):
        self.assertEqual(self.c.me_name, "Me Person")

    def test_empty_input(self):
        c = build_corpus([], [], {})
        self.assertEqual(c.messages, [])
        self.assertIsNone(c.now_ts)


class Turns(unittest.TestCase):
    def turns(self, rows):
        c = build_corpus([chat("C1", ["ME", "P1"])], rows, {})
        return [t.msg_ids for t in c.turns["C1"]]

    def test_merge_within_gap(self):
        rows = [msg("M1", "C1", "P1", 0, "Pls"), msg("M2", "C1", "P1", 30, "pay it"),
                msg("M3", "C1", "P1", 200, "today")]   # 170 s after M2
        self.assertEqual(self.turns(rows), [("M1", "M2", "M3")])

    def test_split_on_gap(self):
        rows = [msg("M1", "C1", "P1", 0, "a"), msg("M2", "C1", "P1", 181, "b")]
        self.assertEqual(self.turns(rows), [("M1",), ("M2",)])

    def test_split_on_other_sender(self):
        rows = [msg("M1", "C1", "P1", 0, "a"), msg("M2", "C1", "ME", 10, "b"),
                msg("M3", "C1", "P1", 20, "c")]
        self.assertEqual(self.turns(rows), [("M1",), ("M2",), ("M3",)])

    def test_quote_starts_new_turn(self):
        rows = [msg("M1", "C1", "P1", 0, "a"), msg("M2", "C1", "P1", 10, "b", quoted="M0"),
                msg("M3", "C1", "P1", 20, "c")]
        self.assertEqual(self.turns(rows), [("M1",), ("M2", "M3")])

    def test_span_cap(self):
        rows = [msg("M%d" % i, "C1", "P1", i * 170, "x") for i in range(6)]   # 850 s chain
        out = self.turns(rows)
        self.assertEqual(sum(len(t) for t in out), 6)
        self.assertGreater(len(out), 1)

    def test_turn_fields(self):
        rows = [msg("M1", "C1", "P1", 0, "Pls"), msg("M2", "C1", "P1", 30, "[photo]", "image_caption"),
                msg("M3", "C1", "P1", 60, "PAY 1200")]
        c = build_corpus([chat("C1", ["ME", "P1"])], rows, {})
        t = c.turns["C1"][0]
        self.assertEqual(t.sender_id, "P1")
        self.assertEqual((t.start_ts, t.end_ts), (T0, T0 + 60))
        self.assertEqual(t.text, "Pls\n[photo]\nPAY 1200")
        self.assertEqual(t.low, "pls\n[photo]\npay 1200")
        self.assertIs(c.turn_of["M2"], t)


if __name__ == "__main__":
    unittest.main()
