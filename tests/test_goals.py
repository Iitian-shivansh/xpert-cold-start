"""Goals (plan 4.6): candidates, clusters, the one request and its checks. Fake client, no network."""
import json
import unittest
from pathlib import Path

from coldstart import config, lexicon
from coldstart.corpus import build_corpus
from coldstart.goals import candidates, clusters, extract
from coldstart.io import load_input
from coldstart.llm_client import Reply, StopCalls

ROOT = Path(__file__).resolve().parent.parent
DAY = 86400
T0 = 1767225600  # 2026-01-01 00:00 UTC


def corpus(rows, chats=None, seed=None):
    chats = chats or [
        {"chat_id": "C1", "name": "Asha", "is_group": False, "participants": ["ME", "P1"]},
        {"chat_id": "C2", "name": "Deals Daily", "is_group": False, "participants": ["ME", "P2"]},
        {"chat_id": "C3", "name": "Big Society", "is_group": True, "participants": ["ME"] + ["P%d" % i for i in range(10, 40)]},
        {"chat_id": "C4", "name": "Coach", "is_group": False, "participants": ["ME", "P4"]},
    ]
    msgs = []
    for i, (day, chat, sender, body) in enumerate(rows):
        msgs.append({"id": "M%03d" % i, "chat_id": chat, "sender_id": sender,
                     "sender_name": "Me" if sender == "ME" else sender, "ts": T0 + day * DAY + i * 60,
                     "kind": "text", "body": body})
    return build_corpus(chats, msgs, seed or {})


def example():
    return build_corpus(*load_input(ROOT / "example"))


class FakeClient:
    def __init__(self, goals=None, exc=None, raw=None):
        self.goals, self.exc, self.raw, self.calls = goals or [], exc, raw, []
        self.model = "fake"

    def chat(self, messages, **kw):
        self.calls.append(messages)
        if self.exc:
            raise self.exc
        content = self.raw if self.raw is not None else json.dumps({"goals": self.goals, "not_goals": []})
        return Reply(content, kw["check"](content), finish_reason="stop")


class Lexicon(unittest.TestCase):
    def test_goal_cues_load_and_areas_are_schema_areas(self):
        d = lexicon.load("goal_cues")
        self.assertTrue(set(d["topics"]) <= set(extract.AREAS))
        self.assertIn("want to", d["aspiration"]["en"])

    def test_bad_area_fails_loudly(self):
        with self.assertRaises(lexicon.LexiconError):
            lexicon._v_goal_cues(Path("goal_cues.json"), {"topics": {"hobbies": ["chess"]}})


class Candidates(unittest.TestCase):
    def test_scope_skips_feeds_forwards_broadcasts_and_wishes(self):
        long_link = "Big sale on running shoes, read more " + "x" * 300 + " https://shop.example/a"
        blast = "Check out our new product, it will change how you invest forever"
        rows = [(0, "C1", "ME", "I want to run the half marathon in March")]
        rows += [(d % 5, "C2", "P2", "deal %d" % d) for d in range(25)]          # feed: ME never writes
        rows += [(1, "C1", "P1", long_link),                                       # forward
                 (2, "C1", "ME", blast), (2, "C4", "ME", blast),                   # broadcast
                 (3, "C1", "P1", "Happy birthday!! 🎂"),                           # wish
                 (4, "C3", "P11", "Society gym opens on Monday")]                  # big group, not to ME
        c = corpus(rows)
        sc = candidates.Scope(c)
        elig = {m.id for m in c.messages if sc.eligible(m)}
        self.assertEqual(elig, {"M000"})
        self.assertIn("C2", sc.feeds)

    def test_cue_and_recurring_words_make_candidates(self):
        rows = [(0, "C1", "ME", "Target is 10 retainer clients by March"),       # aspiration (+ topic)
                (1, "C4", "P4", "pickleball at 7?"), (3, "C4", "ME", "pickleball yes"),
                (5, "C4", "P4", "pickleball tmrw"),                                # topic + recurring
                (6, "C1", "ME", "zorblat docs pending"), (8, "C1", "ME", "zorblat call done"),
                (9, "C1", "P1", "zorblat signed"),                                 # recurring only (3 days)
                (9, "C1", "P1", "ok")]
        c = corpus(rows)
        cands, idf = candidates.find(c)
        by = {x.id: x for x in cands}
        self.assertTrue(by["M000"].aspiration)
        self.assertEqual(by["M001"].area, "health")
        self.assertIn("zorblat", by["M004"].recurring)
        self.assertNotIn("M007", by)


class Clusters(unittest.TestCase):
    def rows(self):
        return [(d, "C4", "ME" if d % 2 else "P4", "pickleball doubles at 7 day %d" % d) for d in range(6)] + [
            (d, "C1", "ME", "tiles and interior quote for the bathroom, round %d" % d) for d in range(0, 6, 2)] + [
            (d, "C1", "P1", "invest in the index fund via the broker, step %d" % d) for d in range(1, 6, 2)]

    def test_chat_and_area_keep_topics_apart_and_are_deterministic(self):
        c = corpus(self.rows())
        cands, idf = candidates.find(c)
        a = clusters.build(c, cands, idf)
        b = clusters.build(c, *candidates.find(c))
        self.assertEqual(clusters.summary(a), clusters.summary(b))
        got = {(k.chats, k.area) for k in a}
        self.assertIn((("C4",), "health"), got)
        self.assertIn((("C1",), "home"), got)
        self.assertIn((("C1",), "finances"), got)
        self.assertEqual([k.key for k in a], ["K%02d" % i for i in range(1, len(a) + 1)])

    def test_shown_lines_are_capped_and_spread_over_days(self):
        rows = [(d // 4, "C4", "ME", "pickleball doubles practice number %d today" % d) for d in range(40)]
        c = corpus(rows)
        ks = clusters.build(c, *candidates.find(c), lines=6)
        k = ks[0]
        self.assertEqual(len(k.shown), 6)
        days = [x.msg.dt.date() for x in k.shown]
        self.assertLessEqual(max(days.count(d) for d in set(days)), config.GOAL_LINES_PER_DAY)

    def test_same_area_merges_across_chats_on_shared_words(self):
        rows = [(d, "C1", "ME", "kavora rollout attribution check %d" % d) for d in range(3)] + [
            (d, "C4", "ME", "kavora rollout attribution live %d" % d) for d in range(3, 6)] + [
            (d, "C1", "P1", "ok") for d in range(6, 15)]     # a word on most days is filler, so pad to 15 days
        c = corpus(rows)
        ks = clusters.build(c, *candidates.find(c))
        self.assertEqual(ks[0].chats, ("C1", "C4"))


class Meera(unittest.TestCase):
    """The hand-labelled example: every labelled goal must be reachable through a shown line (rules only)."""

    def test_every_labelled_goal_has_evidence_among_the_lines_sent(self):
        c = example()
        ans = json.loads((ROOT / "example" / "answers" / "answers.json").read_text(encoding="utf-8"))
        _, ks = extract.plan(c)
        shown = {i for k in ks for i in k.shown_ids}
        for g in ans["goals"]:
            self.assertTrue(shown & set(g["evidence"]), g["title"])


class Verify(unittest.TestCase):
    def setUp(self):
        self.c = example()
        _, self.ks = extract.plan(self.c)
        self.k = {k.area: k for k in self.ks}

    def run_with(self, goals, **kw):
        client = FakeClient(goals, **kw)
        out, rep = extract.run(self.c, client=client)
        return out, rep, client

    def test_ids_must_be_shown_lines_and_cluster_keys_are_only_bookkeeping(self):
        h, e = self.k["health"], self.k["experiences"]
        goals = [
            {"clusters": [h.key], "title": "Half marathon", "area": "health", "type": "milestone", "horizon": "3mo",
             "evidence": [h.shown_ids[0], e.shown_ids[0], "M999", "*" + h.shown_ids[-1]], "confidence": 0.9},
            {"clusters": ["K99"], "title": "Same lines again", "area": "self", "evidence": [h.shown_ids[0]]},
            {"clusters": [e.key], "title": "Trip", "area": "travel", "evidence": [e.shown_ids[-1]]},
            {"clusters": [e.key], "title": "Trip", "area": "experiences", "evidence": ["M999"]},
        ]
        out, rep, _ = self.run_with(goals)
        self.assertEqual(len(out), 1)
        # an id shown in another cluster is kept (and counted); an id never shown is removed
        self.assertEqual(out[0]["evidence"], [h.shown_ids[0], e.shown_ids[0], h.shown_ids[-1]])
        self.assertEqual((out[0]["type"], out[0]["horizon"]), ("milestone", "3mo"))
        self.assertEqual((rep["evidence_other_cluster"], rep["evidence_removed"]), (2, 2))
        self.assertEqual((rep["dropped_duplicate"], rep["dropped_bad_area"], rep["dropped_no_evidence"]), (1, 1, 1))

    def test_seed_goal_duplicates_and_cap(self):
        w, h = self.k["work"], self.k["health"]
        goals = [{"clusters": [w.key], "title": "Brightside to 10 retainer clients by March", "area": "work",
                  "type": "milestone", "horizon": "1yr", "evidence": w.shown_ids[:1], "confidence": 0.9},
                 {"clusters": [h.key], "title": "Run", "area": "health", "evidence": h.shown_ids[:1], "confidence": 0.5},
                 {"clusters": [h.key], "title": "Run more", "area": "health", "evidence": h.shown_ids[:2], "confidence": 0.9}]
        out, rep, _ = self.run_with(goals)
        self.assertEqual([g["title"] for g in out], ["Run more"])
        self.assertEqual((rep["dropped_seed"], rep["dropped_duplicate"]), (1, 1))
        many = [{"clusters": [k.key], "title": "g%s" % i, "area": "health", "evidence": [i]}
                for k in self.ks for i in k.shown_ids]
        old, config.GOAL_MAX_GOALS = config.GOAL_MAX_GOALS, 3
        try:
            stats = {k: 0 for k in extract.STAT_KEYS}
            self.assertEqual(len(extract.verify(self.c, many, self.ks, stats)), 3)
            self.assertEqual(stats["dropped_over_cap"], len(many) - 3)
        finally:
            config.GOAL_MAX_GOALS = old

    def test_one_request_with_known_goals_in_prompt_and_schema_valid_output(self):
        h = self.k["health"]
        out, rep, client = self.run_with([{"clusters": [h.key], "title": "Run the half marathon", "area": "health",
                                           "type": "milestone", "horizon": "3mo", "evidence": h.shown_ids}])
        self.assertEqual(len(client.calls), 1)
        self.assertIn("Brightside", client.calls[0][-1]["content"])
        self.assertEqual(set(out[0]), {"title", "area", "type", "horizon", "evidence"})

    def test_failures_fall_back_to_the_top_clusters(self):
        want = extract.fallback_goals(self.c, self.ks)
        self.assertTrue(want)
        for kw in ({"exc": StopCalls("quota")}, {"raw": "not json at all"},
                   {"raw": json.dumps({"goals": [{"title": "x", "area": "work", "evidence": ["M999"]}]})}):
            out, rep, _ = self.run_with([], **kw)
            self.assertEqual(out, want, kw)
            self.assertTrue(rep["fallback"], kw)
        shown = {i for k in self.ks for i in k.shown_ids}
        for g in want:
            self.assertIn(g["area"], extract.AREAS)
            self.assertTrue(g["evidence"] and set(g["evidence"]) <= shown)
        self.assertLessEqual(len(want), config.GOAL_FALLBACK_MAX)

    def test_a_valid_empty_reply_is_not_a_failure(self):
        out, rep, _ = self.run_with([])
        self.assertEqual(out, [])
        self.assertIsNone(rep["fallback"])

    def test_fallback_off(self):
        old = config.GOAL_FALLBACK_MAX
        config.GOAL_FALLBACK_MAX = 0
        try:
            self.assertEqual(self.run_with([], exc=StopCalls("quota"))[0], [])
        finally:
            config.GOAL_FALLBACK_MAX = old

    def test_parse_reply_tolerates_fences_and_lists(self):
        self.assertEqual(extract.parse_reply('```json\n{"goals": [{"a": 1}]}\n```'), [{"a": 1}])
        self.assertEqual(extract.parse_reply('[{"a": 1}, 2]'), [{"a": 1}])
        with self.assertRaises(ValueError):
            extract.parse_reply('{"loops": []}')


class Prompt(unittest.TestCase):
    def test_example_output_ids_are_in_the_example_input(self):
        p = extract.load_prompt(extract.PROMPT_PATH)
        ex = json.loads(p["example_output"])
        for g in ex["goals"]:
            self.assertIn(g["area"], extract.AREAS)
            for i in g["evidence"]:
                self.assertIn(i + " |", p["example_input"])
        self.assertIn("{clusters}", p["user"])
        self.assertIn("{known}", p["user"])


if __name__ == "__main__":
    unittest.main()
