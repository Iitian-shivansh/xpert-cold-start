"""eval/loop_labels.py: the file loader must skip the template's example and reject bad rows, scoring must
only see the labelled chats, and its matched pairs must agree with check.score. Synthetic ids only."""
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import loop_labels  # noqa: E402

DAY = 86400
NOW = 1_800_000_000
# 10 messages in each of C01 and C02 inside the window, one very old message in C01
MSGS = ([{"id": "M%05d" % i, "chat_id": "C01" if i <= 10 else "C02", "sender_id": "ME", "ts": NOW - (20 - i) * 3600}
         for i in range(1, 21)] + [{"id": "M00099", "chat_id": "C01", "sender_id": "ME", "ts": NOW - 60 * DAY}])
EMPTY = {"people": [], "organisations": [], "chats": [], "goals": [], "open_loops": []}


def lab(src, chat="C01", status="open", closing=None, **kw):
    return dict({"source_msg": src, "chat_id": chat, "owner": "ME", "type": "commitment", "status": status,
                 "closing_msg": closing}, **kw)


def ours(src, chat="C01", status="open"):
    return {"title": "t", "type": "commitment", "owner": "ME", "chat_id": chat, "source_msg": src, "due": None,
            "status": status, "closing_msg": None, "help": {"action": "leave", "next_step": None}}


def load(data):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "loops.json"
        p.write_text(json.dumps(data), encoding="utf-8")
        return loop_labels.load_silver(MSGS, p)


class FileTest(unittest.TestCase):
    def test_example_skipped_and_empty_chats_count(self):
        labelled, loops, _ = load({"chats": ["C02"], "loops": [loop_labels.EXAMPLE, lab("M00002")]})
        self.assertEqual(labelled, {"C01", "C02"})
        self.assertEqual([l["source_msg"] for l in loops], ["M00002"])

    def test_bad_rows_rejected(self):
        for bad in (lab("M00002", chat="C02"),                       # source in another chat
                    lab("M00099"),                                   # before the window
                    lab("M00002", status="closed"),
                    lab("M00002", type="todo"),
                    lab("M00002", owner="Ravi"),
                    lab("M00002", closing="M00003"),                 # open with a closing
                    lab("M00005", status="done", closing="M00002"),  # closing before source
                    lab("M00002", status="done", closing="M00012"),  # closing in another chat
                    lab("M99999")):
            with self.assertRaises(SystemExit, msg=bad):
                load({"loops": [bad]})
        with self.assertRaises(SystemExit):
            load({"loops": [lab("M00002"), lab(["M00003", "M00002"])]})   # one source in two loops

    def test_list_of_sources(self):
        _, loops, _ = load({"loops": [lab(["M00002", "M00003"], status="done", closing="M00004")]})
        self.assertEqual(loop_labels.sources(loops[0]), ["M00002", "M00003"])


# M00030..M00033 in C03, one per day; a range from the day of M00032 to the end
C03 = [{"id": "M%05d" % (30 + i), "chat_id": "C03", "sender_id": "ME", "ts": NOW - (3 - i) * DAY} for i in range(4)]
FROM = loop_labels.datetime.fromtimestamp(C03[2]["ts"], loop_labels.config.IST).strftime("%Y-%m-%d")


class RangeTest(unittest.TestCase):
    def load(self, data):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "loops.json"
            p.write_text(json.dumps(data), encoding="utf-8")
            return loop_labels.load_silver(MSGS + C03, p)

    def test_ranged_chat_is_labelled_and_sources_must_be_inside(self):
        labelled, loops, ranges = self.load({"ranges": {"C03": [FROM, None]}, "loops": [lab("M00032", chat="C03")]})
        self.assertEqual(labelled, {"C03"})
        with self.assertRaises(SystemExit):
            self.load({"ranges": {"C03": [FROM, None]}, "loops": [lab("M00031", chat="C03")]})
        with self.assertRaises(SystemExit):
            self.load({"ranges": {"C03": ["2nd Sept", None]}, "loops": []})

    def test_scoring_ignores_our_loops_outside_the_range(self):
        out = dict(EMPTY, open_loops=[ours("M00031", chat="C03"), ours("M00032", chat="C03")])
        s, gold, mine, pairs = loop_labels.score_output(out, EMPTY, {}, MSGS + C03, {"C03"},
                                                        [lab("M00032", chat="C03")], {"C03": [FROM, None]})
        self.assertEqual([l["source_msg"] for l in mine], ["M00032"])
        self.assertEqual(s["loops_found"], 1.0)

    def test_to_date_is_inclusive(self):
        r = {"C03": [None, FROM]}
        self.assertTrue(loop_labels.in_range(r, "C03", C03[2]["ts"]))
        self.assertFalse(loop_labels.in_range(r, "C03", C03[3]["ts"]))
        self.assertTrue(loop_labels.in_range(r, "C01", 0))


class ScoreTest(unittest.TestCase):
    def test_only_labelled_chats_and_accepted_sources(self):
        loops = [lab(["M00002", "M00003"]), lab("M00005", status="done", closing="M00006")]
        out = dict(EMPTY, open_loops=[ours("M00003"), ours("M00005"), ours("M00007"), ours("M00012", chat="C02")])
        s, gold, mine, pairs = loop_labels.score_output(out, EMPTY, {}, MSGS, {"C01"}, loops)
        self.assertEqual(len(mine), 3)                     # the C02 loop is not looked at
        self.assertEqual(pairs, {0: 0, 1: 1})
        self.assertAlmostEqual(s["loops_found"], 2 * (2 / 3 * 1) / (2 / 3 + 1))
        self.assertEqual(s["loops_closed"], 0.5)           # one right, done labelled loop read as open = 0

    def test_open_called_done_costs_one(self):
        out = dict(EMPTY, open_loops=[ours("M00002", status="done")])
        s = loop_labels.score_output(out, EMPTY, {}, MSGS, {"C01"}, [lab("M00002")])[0]
        self.assertEqual(s["loops_closed"], 0.0)

    def test_pairs_agree_with_found_score(self):
        rnd = random.Random(3)
        ids = ["M%05d" % i for i in range(1, 11)]
        for _ in range(200):
            srcs = rnd.sample(ids, rnd.randint(2, 8))
            loops, k = [], 0
            while k < len(srcs):
                n = rnd.randint(1, 2)
                loops.append(lab(srcs[k:k + n]))
                k += n
            out = dict(EMPTY, open_loops=[ours(x) for x in rnd.sample(ids, rnd.randint(0, 6))])
            s, gold, mine, pairs = loop_labels.score_output(out, EMPTY, {}, MSGS, {"C01"}, loops)
            p, r = (len(pairs) / len(mine) if mine else 0), len(pairs) / len(gold)
            self.assertAlmostEqual(s["loops_found"], 2 * p * r / (p + r) if p + r else 0.0)


if __name__ == "__main__":
    unittest.main()
