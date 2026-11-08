"""Loop chunks and extraction (plan 4.5 c-d) on the public example, with a fake client. No network."""
import json
import unittest
from pathlib import Path

from coldstart import circles, config, contacts
from coldstart.corpus import build_corpus
from coldstart.io import load_input
from coldstart.llm_client import Reply, StopCalls
from coldstart.loops import candidates, chunks, extract

ROOT = Path(__file__).resolve().parent.parent


def example():
    c = build_corpus(*load_input(ROOT / "example"))
    d = contacts.build_dossiers(c)
    cm = circles.circle_map(circles.build(c, d, contacts.type_groups(c, d)))
    return c, cm


class FakeClient:
    """Answers every chunk with `loops` (or raises `exc`), like Client.chat + map."""

    def __init__(self, loops=None, exc=None):
        self.loops, self.exc, self.calls = loops or [], exc, []
        self.model = "fake"

    def chat(self, messages, **kw):
        self.calls.append(messages)
        if self.exc:
            raise self.exc
        content = json.dumps({"loops": self.loops})
        return Reply(content, kw["check"](content), finish_reason="stop")

    def map(self, fn, items, workers=None):
        out = []
        for x in items:
            try:
                out.append(fn(x))
            except Exception as e:
                out.append(e)
        return out

    def summary(self):
        return {}


class Prompt(unittest.TestCase):
    def test_prompt_loads_with_version_and_valid_example(self):
        p = extract.load_prompt()
        self.assertTrue(p["version"].startswith("loops-v"))
        ex = json.loads(p["example_output"])["loops"]
        ids = {l["source_msg"] for l in ex}
        # every id in the example output is shown in the example input
        for l in ex:
            self.assertIn(l["source_msg"] + "|", p["example_input"])
            if l["closed_by"]:
                self.assertIn(l["closed_by"] + "|", p["example_input"])
        self.assertEqual(len(ids), len(ex))
        self.assertIn("{transcript}", p["user"])

    def test_messages_are_system_example_pair_then_chunk(self):
        c, cm = example()
        _, chs = extract.plan(c, cm)
        msgs = extract.messages_for(extract.load_prompt(), chs[0], extract.end_label(c))
        self.assertEqual([m["role"] for m in msgs], ["system", "user", "assistant", "user"])
        self.assertIn(chs[0].text, msgs[-1]["content"])


class Chunks(unittest.TestCase):
    def test_lines_and_marks(self):
        c, cm = example()
        cands = candidates.find(c)
        chs = chunks.build(c, cands, cm)
        self.assertEqual(len(chs), 1)
        t = chs[0].text
        self.assertIn("|ME|", t)
        for x in cands:
            self.assertIn("*" + x.msg_id + "|", t)
        self.assertTrue(all(i in c.by_id for i in chs[0].ids))

    def test_subset_and_split_of_an_oversized_chat(self):
        c, cm = example()
        cands = candidates.find(c)
        self.assertEqual(chunks.build(c, cands, cm, chats={"C05"})[0].chat_ids, ["C05"])
        saved = config.LOOP_CHUNK_TOKENS
        try:
            config.LOOP_CHUNK_TOKENS = 60
            chs = chunks.build(c, cands, cm)
            self.assertGreater(len(chs), 1)
            shown = {i for x in chs for i in x.ids}
            self.assertTrue({x.msg_id for x in cands} <= shown)   # nothing lost by splitting
        finally:
            config.LOOP_CHUNK_TOKENS = saved

    def test_spans_merge_when_close(self):
        class M:
            def __init__(self, i):
                self.id = "M%d" % i
        ms = [M(i) for i in range(40)]
        self.assertEqual(chunks.spans_for_chat(ms, ["M5", "M10"]), [(1, 18)])
        self.assertEqual(len(chunks.spans_for_chat(ms, ["M5", "M30"])), 2)


class ParseReply(unittest.TestCase):
    def test_tolerates_fences_and_text(self):
        self.assertEqual(extract.parse_reply('```json\n{"loops": [{"a": 1}]}\n```'), [{"a": 1}])
        self.assertEqual(extract.parse_reply('Here you go: {"loops": []} hope it helps'), [])
        self.assertEqual(extract.parse_reply('[{"a": 1}, 3]'), [{"a": 1}])

    def test_unusable(self):
        for bad in ("", "nothing", '{"items": []}'):
            with self.assertRaises(ValueError):
                extract.parse_reply(bad)


class Verify(unittest.TestCase):
    def setUp(self):                    # these check how assist / remind are written out: let every help row act
        old = config.HELP_ACT_ROWS
        config.HELP_ACT_ROWS = {"waits_overdue", "talk_dated", "assist_cue", "me_dated", "model"}
        self.addCleanup(setattr, config, "HELP_ACT_ROWS", old)

    def run_with(self, loops):
        c, cm = example()
        out, rep = extract.run(c, cm, client=FakeClient(loops))
        return out, rep

    def test_only_given_ids_survive(self):
        out, rep = self.run_with([
            {"source_msg": "M999", "type": "commitment", "owner": "ME", "title": "Invented", "status": "open"},
            {"source_msg": "*M002", "type": "commitment", "owner": "ME", "title": "Book Coorg", "status": "open",
             "help": "assist", "next_step": "Shortlist homestays", "needs_yes": True},
        ])
        self.assertEqual([l["source_msg"] for l in out], ["M002"])
        self.assertEqual(out[0]["chat_id"], "C01")           # from the message, not the model
        self.assertEqual(out[0]["help"]["action"], "assist")
        self.assertEqual(rep["dropped_unknown_source"], 1)

    def test_ids_from_skipped_chats_are_not_given(self):
        # C03 (ME silent) is not in any chunk, so a loop sourced there is dropped even though the id exists.
        # Every loop of that reply was bad, so the chunk counts as garbage and falls back to its candidates.
        out, rep = self.run_with([{"source_msg": "M014", "owner": "P01", "title": "Plumber", "status": "open"}])
        self.assertNotIn("M014", [l["source_msg"] for l in out])
        self.assertEqual(rep["dropped_unknown_source"], 1)
        self.assertEqual(rep["chunks_garbage"], 1)
        self.assertTrue(out and all(l["status"] == "open" and l["help"] == {"action": "leave"} for l in out))

    def test_an_owner_given_as_a_display_name_becomes_that_participant(self):
        c, cm = example()
        m = c.by_id["M017"]
        other = next(x for x in c.by_chat[m.chat_id] if not x.is_me and x.sender_name)
        out, rep = self.run_with([{"source_msg": "M017", "owner": other.sender_name, "title": "Invoice", "status": "open"},
                                  {"source_msg": "M018", "owner": "Nobody Atall", "title": "Deck", "status": "open"}])
        by = {l["source_msg"]: l for l in out}
        self.assertEqual(by["M017"]["owner"], other.sender_id)
        self.assertEqual(rep["owner_from_name"], 1)
        self.assertEqual(rep["dropped_bad_owner"], 1)

    def test_closed_by_must_be_later_and_same_chat(self):
        out, rep = self.run_with([
            {"source_msg": "M022", "type": "followup", "owner": "P07", "title": "Proofs", "status": "done", "closed_by": "M024"},
            {"source_msg": "M006", "type": "question", "owner": "ME", "title": "Menu", "status": "done", "closed_by": "M002"},
            {"source_msg": "M010", "type": "commitment", "owner": "ME", "title": "Gas", "status": "done", "closed_by": "M006"},
        ])
        by = {l["source_msg"]: l for l in out}
        self.assertEqual(by["M022"]["closed_by"], "M024")
        self.assertIsNone(by["M006"]["closed_by"])           # other chat
        self.assertIsNone(by["M010"]["closed_by"])           # earlier message
        self.assertEqual(rep["closed_by_removed"], 2)

    def test_owner_must_be_me_or_participant_and_duplicates_dropped(self):
        out, rep = self.run_with([
            {"source_msg": "M017", "owner": "P99", "title": "x", "status": "open"},
            {"source_msg": "M017", "owner": "P05", "title": "Invoice", "status": "open", "help": "leave"},
            {"source_msg": "M017", "owner": "P05", "title": "Invoice again", "status": "open"},
        ])
        self.assertEqual(len(out), 1)
        self.assertEqual(rep["dropped_bad_owner"], 1)
        self.assertEqual(rep["duplicate_source"], 1)

    def test_due_from_timeparse_and_remind_at_day_before(self):
        out, _ = self.run_with([{"source_msg": "M018", "type": "deadline", "owner": "ME", "title": "Deck",
                                 "due_text": "due Friday", "status": "open", "help": "remind"}])
        self.assertEqual(out[0]["due"], "2026-10-23")
        # the day before at 10:00 (22 Oct) is already past when the data ends (22 Oct 20:42): soon after the end
        self.assertEqual(out[0]["help"]["remind_at"], "2026-10-22T22:00:00+05:30")

    def test_output_passes_the_official_checker(self):
        import sys
        sys.path.insert(0, str(ROOT))
        import check
        p = extract.load_prompt()
        loops = json.loads(p["example_output"])["loops"]
        c, cm = example()
        out_loops, _ = extract.run(c, cm, client=FakeClient(loops))
        self.assertTrue(out_loops)
        chats, messages, seed, _ = check.load_input(ROOT / "example")
        from coldstart import pipeline
        out = pipeline.build(chats, messages, seed)          # tests/__init__ sets COLDSTART_LLM=0
        out["open_loops"] = out_loops
        self.assertEqual(check.validate(out, chats, messages), [])

    def test_a_failed_chunk_falls_back_to_open_leave_loops(self):
        c, cm = example()
        out, rep = extract.run(c, cm, client=FakeClient(exc=StopCalls("quota")))
        self.assertEqual(rep["chunks_failed"], 1)
        self.assertEqual(rep["chunks_fallback"], 1)
        self.assertTrue(out)
        cands = {x.msg_id: x for x in candidates.find(c)}
        for l in out:
            self.assertEqual((l["status"], l["closed_by"], l["help"]), ("open", None, {"action": "leave"}))
            self.assertTrue(set(cands[l["source_msg"]].cues) & set(config.LOOP_FALLBACK_CUES))
        self.assertEqual(out, sorted(out, key=lambda l: (c.by_id[l["source_msg"]].ts, l["source_msg"])))

    def test_no_llm_falls_back_too_and_the_switch_turns_it_off(self):
        c, cm = example()
        failed, _ = extract.run(c, cm, client=FakeClient(exc=StopCalls("quota")))
        import os
        old_env, old = os.environ.get("COLDSTART_LLM"), config.LOOP_FALLBACK
        os.environ["COLDSTART_LLM"] = "0"
        try:
            none, rep = extract.run(c, cm)
            self.assertEqual(none, failed)
            config.LOOP_FALLBACK = False
            self.assertEqual(extract.run(c, cm)[0], [])
        finally:
            config.LOOP_FALLBACK = old
            if old_env is None:
                os.environ.pop("COLDSTART_LLM", None)
            else:
                os.environ["COLDSTART_LLM"] = old_env

    def test_fallback_skips_lines_an_answered_chunk_showed(self):
        from coldstart.loops import fallback
        c, cm = example()
        cands, chs = extract.plan(c, cm)
        all_ = fallback.for_chunks(c, chs, cands)
        skip = {all_[0]["source_msg"]}
        self.assertNotIn(all_[0]["source_msg"], [x["source_msg"] for x in fallback.for_chunks(c, chs, cands, skip)])


if __name__ == "__main__":
    unittest.main()
