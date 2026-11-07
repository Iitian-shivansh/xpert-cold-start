"""eval/goal_labels.py: its goal matching must agree with check.score, and the silver file loader must
skip the template's example and reject bad rows. Synthetic goals and ids only."""
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))

import check  # noqa: E402
import goal_labels  # noqa: E402

MSGS = [{"id": "M%05d" % i, "ts": 1000 + i} for i in range(1, 21)]


def goal(area, *ids, title=None):
    return {"title": title or area + "-" + "-".join(ids), "area": area, "type": "milestone", "horizon": "1yr",
            "evidence": list(ids)}


def scored(out_goals, key_goals, seed_goals=()):
    out = {"people": [], "organisations": [], "chats": [], "goals": out_goals, "open_loops": []}
    key = {"people": [], "organisations": [], "chats": [], "goals": key_goals, "open_loops": []}
    seed = {"goals": [dict(g) for g in seed_goals]}
    official = check.score(out, key, seed, MSGS)["goals"]
    pairs, oi, ki = goal_labels.match_goals(out_goals, key_goals, seed)
    return official, pairs, oi, ki


class MatchTest(unittest.TestCase):
    def test_agrees_with_check_score_on_random_cases(self):
        rnd = random.Random(7)
        areas = ["work", "health", "home"]
        ids = [m["id"] for m in MSGS]
        for _ in range(300):
            mk = lambda: goal(rnd.choice(areas), *rnd.sample(ids, rnd.randint(1, 3)))
            key = [mk() for _ in range(rnd.randint(1, 5))]
            out = [mk() for _ in range(rnd.randint(0, 6))]
            seed = [key[0]] if rnd.random() < 0.3 else []
            official, pairs, oi, ki = scored(out, key, seed)
            mine = check.f1(len(pairs), len(oi), len(ki)) if ki else None
            self.assertEqual(official is None, mine is None)
            if mine is not None:
                self.assertAlmostEqual(official, mine)

    def test_area_must_match(self):
        official, pairs, _, _ = scored([goal("finances", "M00001")], [goal("work", "M00001")])
        self.assertEqual(pairs, [])
        self.assertEqual(official, 0.0)


class LoadTest(unittest.TestCase):
    def write(self, rows):
        d = tempfile.mkdtemp()
        p = Path(d) / "goals.json"
        p.write_text(json.dumps(rows), encoding="utf-8")
        return p

    def test_example_is_skipped(self):
        p = self.write([goal_labels.EXAMPLE, goal("work", "M00002")])
        self.assertEqual([g["area"] for g in goal_labels.load_silver(MSGS, p)], ["work"])

    def test_bad_rows_rejected(self):
        for bad in (dict(goal("career", "M00001")), dict(goal("work", "M99999")), dict(goal("work"), evidence=[]),
                    dict(goal("work", "M00001"), horizon="2yr")):
            with self.assertRaises(SystemExit):
                goal_labels.load_silver(MSGS, self.write([bad]))


if __name__ == "__main__":
    unittest.main()
