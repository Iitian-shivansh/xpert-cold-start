"""Deterministic loop rules (plan 4.5 e, coldstart/loops/verify.py), due grounding, ME-silent family groups,
group-type headers and the cache-only client. Synthetic rows use invented names only; ME is "Tovin Zarkle".
"""
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from coldstart import config, contacts
from coldstart.corpus import build_corpus
from coldstart.io import load_input
from coldstart.llm_client import Client, LLMError
from coldstart.loops import candidates, chunks, extract, verify

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
T0 = int(datetime(2026, 9, 1, 9, 0, tzinfo=IST).timestamp())


class Override:
    """with Override(LOOP_X=1): ... sets config values and restores them."""

    def __init__(self, **kw):
        self.kw, self.old = kw, {}

    def __enter__(self):
        for k, v in self.kw.items():
            self.old[k] = getattr(config, k)
            setattr(config, k, v)

    def __exit__(self, *a):
        for k, v in self.old.items():
            setattr(config, k, v)


class Data:
    def __init__(self):
        self.chats, self.rows, self.t = [], [], T0

    def chat(self, cid, parts, name="", group=True):
        self.chats.append({"chat_id": cid, "name": name, "is_group": group, "participants": ["ME"] + parts})

    def add(self, cid, sender, body, gap=60):
        self.t += gap
        self.rows.append({"id": "m%02d" % len(self.rows), "chat_id": cid, "sender_id": sender,
                          "sender_name": "Tovin Zarkle" if sender == "ME" else "Qel Varo", "ts": self.t,
                          "kind": "text", "body": body, "quoted_id": None})
        return self.rows[-1]["id"]

    def corpus(self):
        return build_corpus(self.chats, self.rows, {})


def loop(c, src, owner="ME", title="Pay the plumber", typ="commitment", status="open", closed=None, **kw):
    m = c.by_id[src]
    x = {"source_msg": src, "chat_id": m.chat_id, "ts": m.ts, "type": typ, "owner": owner, "title": title,
         "due_text": None, "due": None, "status": status, "closed_by": closed, "status_conf": 0.9,
         "help": None, "help_conf": None, "next_step": None, "needs_yes": None, "loop_conf": None, "marked": True}
    x.update(kw)
    return x


def gtype(t):
    return SimpleNamespace(type=t)


class GroupOwner(unittest.TestCase):
    def setUp(self):
        d = Data()
        d.chat("G1", ["P1", "P2", "P3", "P4"], "Ops desk")            # 5 people incl. ME
        d.chat("G2", ["P1", "P2"], "Tiny team")                      # 3 people
        d.chat("G3", ["P1", "P2", "P3", "P4"], "Varo family")
        self.a = d.add("G1", "P1", "P2 please update the sheet")
        self.b = d.add("G2", "P1", "I'll send the invoice today")
        self.f = d.add("G3", "P1", "I'll pick the kids at 6")
        self.c = d.corpus()
        self.types = {"G1": gtype("work_internal"), "G2": gtype("work_internal"), "G3": gtype("family")}

    def run_rule(self, loops):
        return verify.group_owner(self.c, loops, verify.Context(self.c, self.types))

    def test_someone_elses_task_in_a_big_work_group_is_dropped(self):
        out = self.run_rule([loop(self.c, self.a, owner="P2")])
        self.assertEqual(out, [])

    def test_small_groups_family_groups_and_me_are_kept(self):
        loops = [loop(self.c, self.b, owner="P1"), loop(self.c, self.f, owner="P1"), loop(self.c, self.a, owner="ME")]
        self.assertEqual(len(self.run_rule(loops)), 3)

    def test_switch_off_keeps_everything(self):
        with Override(LOOP_DROP_GROUP_OTHER_OWNER=False):
            self.assertEqual(len(self.run_rule([loop(self.c, self.a, owner="P2")])), 1)


class SourceChoice(unittest.TestCase):
    def setUp(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        self.ask = d.add("C1", "P1", "Can you please send the invoice?")
        self.ok = d.add("C1", "ME", "ok will do")
        self.q = d.add("C1", "P1", "Are you coming on Sunday?", gap=3600)
        self.vol = d.add("C1", "ME", "Yes! And I will also bring the projector and the long cable for the hall")
        self.c = d.corpus()

    def apply(self, loops, mode, start=None):
        with Override(LOOP_SOURCE_CHOICE=mode):
            return verify.source_choice(self.c, loops, verify.Context(self.c, {}, start))

    def test_request_mode_moves_mes_acceptance_to_the_ask(self):
        x = self.apply([loop(self.c, self.ok)], "request")[0]
        self.assertEqual((x["source_msg"], x["source_moved_from"]), (self.ask, self.ok))

    def test_commitment_mode_moves_the_ask_to_mes_acceptance(self):
        self.assertEqual(self.apply([loop(self.c, self.ask)], "commitment")[0]["source_msg"], self.ok)

    def test_me_volunteering_something_new_is_not_moved(self):
        # a long message after a question is ME's own promise, not an acceptance of that question
        self.assertEqual(self.apply([loop(self.c, self.vol)], "request")[0]["source_msg"], self.vol)

    def test_not_moved_before_the_window_or_past_its_closing_message(self):
        self.assertEqual(self.apply([loop(self.c, self.ok)], "request", start=self.c.by_id[self.ok].ts)[0]["source_msg"], self.ok)

    def test_off_leaves_the_models_choice(self):
        self.assertEqual(self.apply([loop(self.c, self.ok)], None)[0]["source_msg"], self.ok)

    def test_a_promise_by_the_other_person_is_not_an_ask(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        d.add("C1", "P1", "I'll send the quote, can you check it later?")
        ok = d.add("C1", "ME", "ok")
        c = d.corpus()
        self.assertIsNone(verify.ask_before(c, c.by_id[ok], verify.Context(c)))


class Dedupe(unittest.TestCase):
    def setUp(self):
        d = Data()
        d.chat("C1", ["P1"], name="Qel Varo", group=False)
        self.m = [d.add("C1", "P1", "msg %d" % i, gap=3600) for i in range(4)]
        self.late = d.add("C1", "P1", "much later", gap=72 * 3600)
        self.c = d.corpus()

    def run_rule(self, loops):
        return verify.dedupe(self.c, loops, verify.Context(self.c))

    def test_same_source_twice_keeps_one_whatever_the_order(self):
        a, b = loop(self.c, self.m[0], title="A", chunk=1), loop(self.c, self.m[0], title="B", status="done", chunk=0)
        self.assertEqual([x["title"] for x in self.run_rule([dict(a), dict(b)])], ["B"])     # earlier chunk wins
        self.assertEqual([x["title"] for x in self.run_rule([dict(b), dict(a)])], ["B"])

    def test_all_rules_give_the_same_output_for_any_order_of_the_models_loops(self):
        import random
        base = [loop(self.c, self.m[0], title="Book Goa flight tickets", chunk=0),
                loop(self.c, self.m[0], title="Book flights", status="done", closed=self.m[1], chunk=1),
                loop(self.c, self.m[2], title="Book the Goa flight ticket", chunk=1),
                loop(self.c, self.m[1], title="Send the quote", owner="P1", chunk=0),
                loop(self.c, self.late, title="Send the quote", chunk=1)]
        want = json.dumps(verify.apply(self.c, [dict(x) for x in base]))
        for s in range(8):
            xs = [dict(x) for x in base]
            random.Random(s).shuffle(xs)
            self.assertEqual(json.dumps(verify.apply(self.c, xs)), want, s)

    def test_same_task_merges_into_the_earliest_with_the_latest_status(self):
        a = loop(self.c, self.m[0], title="Book Goa flight tickets for Qel")
        b = loop(self.c, self.m[2], title="Book the Goa flight ticket", status="done", closed=self.m[3])
        out = self.run_rule([b, a])
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["source_msg"], out[0]["status"], out[0]["closed_by"]), (self.m[0], "done", self.m[3]))
        self.assertEqual(out[0]["merged"], [self.m[2]])

    def test_one_shared_word_is_not_the_same_task(self):
        out = self.run_rule([loop(self.c, self.m[0], title="Make Riya's party invite"),
                             loop(self.c, self.m[1], title="Discuss Riya")])
        self.assertEqual(len(out), 2)

    def test_other_owner_or_too_far_apart_is_not_merged(self):
        out = self.run_rule([loop(self.c, self.m[0], title="Book Goa flight tickets"),
                             loop(self.c, self.m[1], title="Book Goa flight tickets", owner="P1"),
                             loop(self.c, self.late, title="Book Goa flight tickets")])
        self.assertEqual(len(out), 3)

    def test_names_of_the_chats_people_do_not_count(self):
        ctx = verify.Context(self.c)
        self.assertNotIn("qel", verify.title_words("Pay Qel the deposit", "C1", ctx))
        self.assertIn("deposit", verify.title_words("Pay Qel the deposits", "C1", ctx))


class SmallRules(unittest.TestCase):
    def setUp(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        self.a = d.add("C1", "P1", "pay 500 pls")
        self.b = d.add("C1", "ME", "can you check the gas?")
        self.c = d.corpus()

    def test_min_conf(self):
        loops = [loop(self.c, self.a, loop_conf=0.4), loop(self.c, self.b, loop_conf=None)]
        with Override(LOOP_MIN_CONF=0.5):
            out = verify.min_conf(self.c, loops, verify.Context(self.c))
        self.assertEqual([x["source_msg"] for x in out], [self.b])
        with Override(LOOP_MIN_CONF=None):
            self.assertEqual(len(verify.min_conf(self.c, loops, verify.Context(self.c))), 2)

    def test_marked_source_and_me_asked_other_are_switches(self):
        loops = [loop(self.c, self.a, marked=False), loop(self.c, self.b, owner="P1")]
        ctx = verify.Context(self.c)
        self.assertEqual(len(verify.marked_source(self.c, loops, ctx)), 2)       # off by default
        self.assertEqual(len(verify.me_asked_other(self.c, loops, ctx)), 2)      # off by default
        with Override(LOOP_REQUIRE_MARKED_SOURCE=True, LOOP_DROP_ME_ASKED_OTHER=True):
            self.assertEqual([x["source_msg"] for x in verify.marked_source(self.c, loops, ctx)], [self.b])
            self.assertEqual([x["source_msg"] for x in verify.me_asked_other(self.c, loops, ctx)], [self.a])


class HandLabelledExample(unittest.TestCase):
    """Every hand-labelled loop of the public example survives the rules, from any of its accepted sources."""

    def test_rules_keep_the_examples_loops(self):
        c = build_corpus(*load_input(ROOT / "example"))
        types = contacts.type_groups(c, contacts.build_dossiers(c))
        key = json.loads((ROOT / "example" / "answers" / "answers.json").read_text(encoding="utf-8"))["open_loops"]
        for pick in (0, -1):
            loops = [loop(c, k["source_msgs"][pick], owner=k["owner"] or "ME", title=k.get("title") or "x",
                          typ=k["type"], status=k["status"]) for k in key]
            out = verify.apply(c, loops, types)
            self.assertEqual(len(out), len(key))
            for x, k in zip(sorted(out, key=lambda x: x["title"]), sorted(key, key=lambda k: k.get("title") or "")):
                self.assertIn(x["source_msg"], k["source_msgs"])


class DueGrounding(unittest.TestCase):
    def test_due_text_must_be_in_the_chat(self):
        c = build_corpus(*load_input(ROOT / "example"))
        d = contacts.build_dossiers(c)
        types = contacts.type_groups(c, d)
        _, chs = extract.plan(c, {}, types=types)
        ch = next(x for x in chs if "M002" in x.ids)
        stats = {}
        raw = [{"source_msg": "M005", "type": "commitment", "owner": "ME", "title": "Send options", "due_text": "Tomorrow"},
               {"source_msg": "M002", "type": "commitment", "owner": "ME", "title": "Book tickets", "due_text": "next Friday"}]
        out = {x["source_msg"]: x for x in extract.verify(c, raw, ch, 0, stats)}
        self.assertIsNotNone(out["M005"]["due"])                     # "tomorrow" is in M005; our timeparse dates it
        self.assertEqual((out["M002"]["due_text"], out["M002"]["due"]), (None, None))   # nowhere in that chat
        self.assertEqual(stats["due_text_not_found"], 1)


class SilentFamilyGroups(unittest.TestCase):
    def setUp(self):
        d = Data()
        d.chat("F1", ["P1", "P2"], "Varo ghar")
        self.m = d.add("F1", "P1", "Driver please pick the kids at 6 tomorrow")
        self.c = d.corpus()
        self.types = {"F1": gtype("family")}

    def test_on_by_default_and_a_switch(self):
        self.assertEqual(len(candidates.find(self.c, types=self.types)), 1)
        self.assertEqual(candidates.find(self.c, types=self.types, silent_family=False), [])
        self.assertEqual(candidates.find(self.c), [])          # without group types nothing is typed family

    def test_on_makes_cue_messages_candidates(self):
        got = candidates.find(self.c, types=self.types, silent_family=True)
        self.assertEqual([(x.msg_id, x.scope) for x in got], [(self.m, "group:family-silent")])

    def test_only_family_groups(self):
        self.assertEqual(candidates.find(self.c, types={"F1": gtype("work_internal")}, silent_family=True), [])


class Headers(unittest.TestCase):
    def test_group_headers_name_the_group_type(self):
        c = build_corpus(*load_input(ROOT / "example"))
        types = contacts.type_groups(c, contacts.build_dossiers(c))
        cands = candidates.find(c)
        self.assertIn("| group of 3, work team |", chunks.build(c, cands, {}, types=types)[0].text)
        with Override(LOOP_HEADER_GROUP_TYPE=False):
            self.assertIn("| group of 3 |", chunks.build(c, cands, {}, types=types)[0].text)

    def test_prompt_example_matches_the_header_format(self):
        self.assertIn("| group of 3, work team |", extract.load_prompt()["example_input"])


class CacheOnlyClient(unittest.TestCase):
    def test_a_cache_miss_raises_without_calling(self):
        cl = Client("http://cache-only.invalid", "unused", "fake/model:free", cache_only=True)
        with self.assertRaises(LLMError):
            cl.chat([{"role": "user", "content": "never cached %s" % T0}], tag="t")
        self.assertEqual(cl.totals["requests"], 0)


if __name__ == "__main__":
    unittest.main()
