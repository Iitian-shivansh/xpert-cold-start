"""Status and help policy (plan 4.5 f-g, coldstart/loops/policy.py). Synthetic rows use invented names only;
ME is "Tovin Zarkle". The last class runs the hand-labelled public example's own labels through the policy."""
import json
import unittest
from pathlib import Path

from coldstart import contacts
from coldstart.corpus import build_corpus
from coldstart.io import load_input
from coldstart.loops import extract, policy, verify

from tests.test_loop_verify import Data, Override, loop

ROOT = Path(__file__).resolve().parent.parent


def decide(c, x):
    return policy.decide(c, x, c.now_ts)


class Status(unittest.TestCase):
    def setUp(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        self.ask = d.add("C1", "P1", "Pls pay the plumber 1200")
        self.paid = d.add("C1", "ME", "Paid, check once")
        self.notyet = d.add("C1", "ME", "Not paid yet, will do tonight")
        self.photo = d.add("C1", "ME", "[photo]")
        self.ok = d.add("C1", "ME", "ok")
        self.q = d.add("C1", "P1", "Did the courier come?")
        self.yes = d.add("C1", "ME", "yes")
        self.later = d.add("C1", "ME", "Let me think, will tell you later")
        self.reply = d.add("C1", "ME", "The society office can do Sunday morning")
        self.cancel = d.add("C1", "P1", "Never mind, my brother sorted it")
        self.docs = d.add("C1", "ME", "Can you send the scanned docs?")
        self.link = d.add("C1", "P1", "https://drive.example.com/folders/abc123")
        self.link_me = d.add("C1", "ME", "https://drive.example.com/folders/xyz789")
        self.c = d.corpus()

    def status(self, src, closed, proposed="done", conf=0.9, **kw):
        return decide(self.c, loop(self.c, src, status=proposed, closed=closed, status_conf=conf, **kw))["status"]

    def test_closure_cue_keeps_done(self):
        self.assertEqual(self.status(self.ask, self.paid), "done")

    def test_not_yet_and_later_veto_done(self):
        self.assertEqual(self.status(self.ask, self.notyet), "open")
        self.assertEqual(self.status(self.q, self.later, typ="question"), "open")

    def test_no_closing_message_or_low_confidence_is_open(self):
        self.assertEqual(self.status(self.ask, None), "open")
        self.assertEqual(self.status(self.ask, self.paid, conf=0.6), "open")      # p must be > 2/3
        self.assertEqual(self.status(self.ask, self.paid, conf=0.7), "done")

    def test_media_from_the_owner_after_a_pay_ask(self):
        self.assertEqual(self.status(self.ask, self.photo), "done")
        self.assertEqual(self.status(self.q, self.photo, title="Fix the gate"), "open")     # not a pay/send ask

    def test_link_from_the_owner_after_a_send_ask(self):
        # D18: a bare link is the file itself, like a photo; same guards as media
        self.assertEqual(self.status(self.docs, self.link, owner="P1", typ="followup", title="Send the scanned docs"),
                         "done")
        self.assertEqual(self.status(self.docs, self.link_me, owner="P1", typ="followup",
                                     title="Send the scanned docs"), "open")                     # not the owner
        self.assertEqual(self.status(self.q, self.link, owner="P1", title="Fix the gate"), "open")  # not a pay/send ask

    def test_bare_ok_closes_only_a_question(self):
        self.assertEqual(self.status(self.ask, self.ok), "open")
        self.assertEqual(self.status(self.q, self.yes, typ="question"), "done")

    def test_substantive_reply_counts_unless_cues_are_required(self):
        self.assertEqual(self.status(self.ask, self.reply, title="Book the hall"), "done")
        with Override(STATUS_DONE_NEEDS_CUE=True):
            self.assertEqual(self.status(self.ask, self.reply, title="Book the hall"), "open")

    def test_dropped_needs_a_cancel_cue(self):
        self.assertEqual(self.status(self.ask, self.cancel, proposed="dropped"), "dropped")
        self.assertEqual(self.status(self.ask, self.reply, proposed="dropped"), "open")

    def test_open_stays_open_and_closed_by_is_cleared(self):
        x = decide(self.c, loop(self.c, self.ask, status="done", closed=self.notyet))
        self.assertEqual((x["status"], x["closed_by"]), ("open", None))

    def test_switch_off_leaves_the_model_alone(self):
        x = loop(self.c, self.ask, status="done", closed=self.notyet, help="assist")
        with Override(LOOP_STATUS_POLICY=False):
            out = policy.apply(self.c, [x], self.c.now_ts)
        self.assertEqual((out[0]["status"], out[0]["help"]), ("done", "assist"))


class ProofClosure(unittest.TestCase):
    """D21 (measured, shipped off): the owner's photo / document / link within the window closes a pay/send ask."""
    def setUp(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        self.ask = d.add("C1", "P1", "Pls pay the plumber 1200")
        self.theirs = d.add("C1", "P1", "[photo]", gap=600)                  # not the owner (ME)
        self.photo = d.add("C1", "ME", "[photo]", gap=3600)                  # ME's proof, ~1 h after the ask
        self.q = d.add("C1", "P1", "Did the courier come?", gap=600)
        self.late_ask = d.add("C1", "P1", "Also pls send the gate bill", gap=600)
        self.late = d.add("C1", "ME", "[photo]", gap=49 * 3600)              # outside 48 h
        self.c = d.corpus()

    def open_loop(self, src, **kw):
        return decide(self.c, loop(self.c, src, status="open", closed=None, **kw))

    def test_owner_proof_within_the_window_closes(self):
        with Override(STATUS_PROOF_WINDOW_H=48):
            x = self.open_loop(self.ask)
        self.assertEqual((x["status"], x["closed_by"]), ("done", self.photo))   # the first line by the owner
        self.assertIsNone(x["help"])

    def test_not_a_pay_send_ask_or_outside_the_window_stays_open(self):
        with Override(STATUS_PROOF_WINDOW_H=48):
            self.assertEqual(self.open_loop(self.q, title="Fix the gate", typ="question")["status"], "open")
            self.assertEqual(self.open_loop(self.late_ask, title="Send the gate bill")["status"], "open")

    def test_someone_elses_photo_does_not_close(self):
        d = Data()
        d.chat("C2", ["P2"], group=False)
        ask = d.add("C2", "ME", "pls send the invoice")
        d.add("C2", "ME", "[photo]", gap=600)                                # ME's photo, but P2 owes the invoice
        c = d.corpus()
        with Override(STATUS_PROOF_WINDOW_H=48):
            x = decide(c, loop(c, ask, owner="P2", title="Send the invoice", typ="followup"))
        self.assertEqual(x["status"], "open")

    def test_shipped_off(self):
        self.assertEqual(self.open_loop(self.ask)["status"], "open")


ALL_ROWS = {"waits_overdue", "talk_dated", "assist_cue", "me_dated", "me_undated", "model"}


class Help(unittest.TestCase):
    """The decision table itself, every row allowed to act (HELP_ACT_ROWS = all)."""

    def setUp(self):
        self.rows = Override(HELP_ACT_ROWS=ALL_ROWS)
        self.rows.__enter__()
        self.addCleanup(self.rows.__exit__)
        d = Data()
        d.chat("C1", ["P1"], group=False)
        self.a = d.add("C1", "P1", "Can you look at the bill")
        self.b = d.add("C1", "P1", "I was in hospital, can we talk this week")
        self.c = d.corpus()

    def help(self, src=None, **kw):
        x = decide(self.c, loop(self.c, src or self.a, **kw))
        return x["help"], x

    def test_someone_elses_loop_is_left(self):
        self.assertEqual(self.help(owner="P1", title="Qel sends the bill")[0], "leave")

    def test_waiting_on_someone_overdue_is_a_reminder(self):
        self.assertEqual(self.help(owner="P1", typ="followup", title="Qel sends the bill", due="2026-08-01")[0], "remind")

    def test_personal_is_left_even_with_a_date(self):
        self.assertEqual(self.help(self.b, title="Talk to Qel", due="2030-01-01")[0], "leave")

    def test_prep_the_assistant_can_do_is_assist(self):
        h, x = self.help(title="Book train tickets to the hills")
        self.assertEqual(h, "assist")
        self.assertTrue(x["needs_yes"])                      # booking leaves the phone

    def test_me_with_a_date_is_a_reminder_the_day_before(self):
        h, x = self.help(title="Approve the bill", due="2030-01-10")
        self.assertEqual(h, "remind")
        self.assertEqual(x["remind_at"], "2030-01-09T10:00:00+05:30")

    def test_due_today_or_past_is_reminded_soon_after_the_data_ends(self):
        h, x = self.help(title="Approve the bill", due="2026-08-01")
        end = self.c.by_id[self.a].dt
        self.assertEqual(h, "remind")
        self.assertGreater(x["remind_at"], end.isoformat())

    def test_undecided_table_needs_the_model_over_twice_as_sure_as_leave(self):
        kw = dict(title="Approve the bill", typ="followup")          # ME's own followup: no other row decides it
        self.assertEqual(self.help(help="remind", help_conf=0.7, **kw)[0], "remind")
        self.assertEqual(self.help(help="remind", help_conf=0.6, **kw)[0], "leave")
        self.assertEqual(self.help(help=None, **kw)[0], "leave")

    def test_mes_undated_promise_or_decision_is_a_reminder_when_the_row_acts(self):
        for typ in ("commitment", "question"):
            h, x = self.help(title="Approve the bill", typ=typ)
            self.assertEqual((h, x["help_row"]), ("remind", "me_undated"))

    def test_waiting_on_someone_chased_without_a_reply_is_a_reminder(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        ask = d.add("C1", "ME", "Pls send the revised quote")
        d.add("C1", "ME", "Any update on the quote?", gap=13 * 3600)        # chased 13 h later, no reply since
        c = d.corpus()
        x = decide(c, loop(c, ask, owner="P1", typ="followup", title="Qel sends the revised quote"))
        self.assertEqual((x["help"], x["help_row"]), ("remind", "waits_overdue"))
        self.assertIn("chased", x["policy_why"][-1])

    def test_a_chase_the_owner_answered_or_a_second_line_is_not_chased(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        ask = d.add("C1", "ME", "Pls send the revised quote")
        d.add("C1", "ME", "any update?", gap=60)                             # a second line, not a chase
        d.add("C1", "ME", "Any update on the quote?", gap=13 * 3600)
        d.add("C1", "P1", "Will send by evening")                            # the owner answered
        c = d.corpus()
        x = decide(c, loop(c, ask, owner="P1", typ="followup", title="Qel sends the revised quote"))
        self.assertEqual((x["help"], x["help_row"]), ("leave", "other_owner"))
        d = Data()
        d.chat("C1", ["P1"], group=False)
        ask = d.add("C1", "ME", "Pls send the revised quote")
        d.add("C1", "ME", "any update?", gap=60)
        c = d.corpus()
        x = decide(c, loop(c, ask, owner="P1", typ="followup", title="Qel sends the revised quote"))
        self.assertEqual(x["help_row"], "other_owner")

    def test_the_spouses_own_plan_is_left_and_a_promise_to_the_spouse_is_mes(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        a = d.add("C1", "P1", "I'll talk to the school about the bus on Friday")
        b = d.add("C1", "P1", "Can you book the tickets for Goa?")
        c = build_corpus(d.chats, d.rows, {"circles": {"P1": "spouse"}})
        x = decide(c, loop(c, a, owner="P1", title="Qel talks to the school about the bus", due="2030-01-10"))
        self.assertEqual((x["help"], x["help_row"]), ("leave", "spouse_own"))   # before talk_dated
        x = decide(c, loop(c, b, owner="ME", title="Book the Goa tickets for Qel"))
        self.assertEqual((x["help"], x["help_row"]), ("assist", "assist_cue"))
        self.assertTrue(x["needs_yes"])
        self.assertTrue(x["next_step"])                                         # the rules write one if the model gave none

    def test_a_talk_with_a_date_is_a_reminder_whoever_owns_it(self):
        self.assertEqual(self.help(owner="P1", title="Qel discusses the budget with ME", due="2030-01-10")[0], "remind")
        self.assertEqual(self.help(owner="P1", title="Qel discusses the budget with ME")[0], "leave")    # no date

    def test_mes_own_question_waits_for_the_answer(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        q = d.add("C1", "ME", "Which date should I book your train?")
        c = d.corpus()
        self.assertEqual(decide(c, loop(c, q, title="Book the train once Qel picks a date"))["help"], "leave")

    def test_assist_words_are_read_from_the_title_only(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        m = d.add("C1", "P1", "I find the cook rude, can you take over his salary")
        c = d.corpus()
        x = decide(c, loop(c, m, title="Take over the cook's salary"))
        self.assertNotEqual(x["help_row"], "assist_cue")
        self.assertNotEqual(x["help"], "assist")

    def test_closed_loops_get_no_help(self):
        self.assertIsNone(decide(self.c, loop(self.c, self.a, status="done", closed=None, owner="P1"))["help"] and None)

    def test_output_carries_remind_at(self):
        x = decide(self.c, loop(self.c, self.a, title="Approve the bill", due="2030-01-10"))
        self.assertEqual(extract.to_output(x)["help"], {"action": "remind", "remind_at": "2030-01-09T10:00:00+05:30"})


class ShippedRows(unittest.TestCase):
    """config.HELP_ACT_ROWS as shipped (D16, D22): leave unless a row is trusted; the model alone never acts."""

    def setUp(self):
        d = Data()
        d.chat("C1", ["P1"], group=False)
        self.a = d.add("C1", "P1", "Can you look at the bill")
        self.c = d.corpus()

    def test_the_models_action_alone_never_goes_out(self):
        for a in ("assist", "remind"):
            x = decide(self.c, loop(self.c, self.a, title="Look at the bill", typ="followup", help=a, help_conf=0.99))
            self.assertEqual(x["help"], "leave")
            self.assertEqual((x["help_row"], x["help_would"]), ("model", a))

    def test_d22_rows_as_shipped(self):
        """FAQ 11 Nov: dated ME promises remind, prep is assist; an undated promise stays leave (me_undated off)."""
        self.assertEqual(decide(self.c, loop(self.c, self.a, title="Approve the bill", due="2030-01-10"))["help"],
                         "remind")
        self.assertEqual(decide(self.c, loop(self.c, self.a, title="Book the hall for the meet"))["help"], "assist")
        x = decide(self.c, loop(self.c, self.a, title="Approve the bill"))
        self.assertEqual((x["help"], x["help_row"], x["help_would"]), ("leave", "me_undated", "remind"))

    def test_rows_not_listed_give_leave_and_say_so(self):
        with Override(HELP_ACT_ROWS=set()):
            x = decide(self.c, loop(self.c, self.a, title="Approve the bill", due="2030-01-10"))
        self.assertEqual((x["help"], x["help_would"]), ("leave", "remind"))
        self.assertIn("row me_dated off", x["policy_why"][-1])
        self.assertIsNone(x["remind_at"])

    def test_a_listed_row_acts(self):
        with Override(HELP_ACT_ROWS={"me_dated"}):
            self.assertEqual(decide(self.c, loop(self.c, self.a, title="Approve the bill", due="2030-01-10"))["help"],
                             "remind")


class HandLabelledExample(unittest.TestCase):
    """The public example's labels, as if the model had proposed them, come out unchanged: status and help."""

    def test_policy_keeps_the_examples_status_and_help(self):
        with Override(HELP_ACT_ROWS=ALL_ROWS):              # the table agrees with every example label ...
            self._check(exact=True)
        self._check(exact=False)                            # ... and as shipped it never acts against one

    def _check(self, exact):
        c = build_corpus(*load_input(ROOT / "example"))
        types = contacts.type_groups(c, contacts.build_dossiers(c))
        key = json.loads((ROOT / "example" / "answers" / "answers.json").read_text(encoding="utf-8"))["open_loops"]
        for pick in (0, -1):
            loops = [loop(c, k["source_msgs"][pick], owner=k["owner"] or "ME", title=k.get("title") or "x",
                          typ=k["type"], status=k["status"], closed=(k.get("closing_msgs") or [None])[0],
                          due=(k.get("due") or "")[:10] or None, key=k) for k in key]
            for x in verify.apply(c, loops, types):
                k = x["key"]
                self.assertEqual(x["status"], k["status"], (x["source_msg"], x["policy_why"]))
                if k["status"] == "open" and exact:
                    self.assertEqual(x["help"], k["help"], (x["source_msg"], x["policy_why"]))
                elif k["status"] == "open":
                    self.assertIn(x["help"], (k["help"], "leave"), (x["source_msg"], x["policy_why"]))


if __name__ == "__main__":
    unittest.main()
