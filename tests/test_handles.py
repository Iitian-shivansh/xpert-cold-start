"""@handle -> person resolution on synthetic groups.

Handles here are made-up digit strings.
"""
import unittest
from datetime import datetime, timedelta, timezone

from coldstart.corpus import build_corpus

IST = timezone(timedelta(hours=5, minutes=30))
T0 = int(datetime(2026, 9, 9, 10, 0, tzinfo=IST).timestamp())
ME_H = "11111111111111"
ME_H2 = "222222222222222"
P1_H = "33333333333333"


class Builder:
    def __init__(self):
        self.chats, self.rows, self.t = [], [], 0

    def group(self, cid, parts):
        self.chats.append({"chat_id": cid, "name": cid, "is_group": True, "participants": parts})

    def say(self, cid, sender, body, gap=60):
        self.t += gap
        self.rows.append({"id": "M%04d" % len(self.rows), "chat_id": cid, "sender_id": sender,
                          "sender_name": "Me Person" if sender == "ME" else sender,
                          "ts": T0 + self.t, "kind": "text", "body": body, "quoted_id": None})

    def build(self):
        return build_corpus(self.chats, self.rows, {})


class Handles(unittest.TestCase):
    def test_me_by_coverage_across_groups(self):
        b = Builder()
        for i, others in enumerate((["P1", "P2"], ["P3", "P4"], ["P5", "P6"])):
            cid = "G%d" % i
            b.group(cid, ["ME"] + others)
            b.say(cid, others[0], "@%s can you check" % ME_H)
        c = b.build()
        self.assertEqual(c.me_handles, {ME_H})
        self.assertEqual(c.handle_owner[ME_H], "ME")

    def test_reply_decides_inside_one_group(self):
        b = Builder()
        b.group("G0", ["ME", "P1", "P2", "P3"])
        for _ in range(3):
            b.say("G0", "P2", "@%s pls send" % P1_H, gap=3600)
            b.say("G0", "P1", "sending")
        c = b.build()
        self.assertEqual(c.handle_owner[P1_H], "P1")
        self.assertEqual(c.me_handles, set())

    def test_me_by_reply_inside_one_group(self):
        b = Builder()
        b.group("G0", ["ME", "P1", "P2", "P3"])
        for _ in range(3):
            b.say("G0", "P2", "@%s thoughts?" % ME_H, gap=3600)
            b.say("G0", "ME", "yes")
        self.assertEqual(b.build().me_handles, {ME_H})

    def test_single_mention_is_ambiguous(self):
        b = Builder()
        b.group("G0", ["ME", "P1", "P2"])
        b.say("G0", "P1", "@%s hi" % P1_H)
        c = b.build()
        self.assertIsNone(c.handle_owner.get(P1_H))
        self.assertEqual(c.me_handles, set())

    def test_two_person_chat_is_no_evidence(self):
        # Once the mentioner is excluded, ME is the only one left in a 2-person chat by
        # construction; the handle is far more likely a third person being tagged.
        b = Builder()
        b.group("G0", ["ME", "P1"])
        for _ in range(3):
            b.say("G0", "P1", "@%s will handle it" % P1_H, gap=3600)
        self.assertEqual(b.build().me_handles, set())

    def test_one_mention_never_resolves(self):
        b = Builder()
        b.group("G0", ["ME", "P1", "P2"])
        b.say("G0", "P1", "@%s ?" % ME_H)
        b.say("G0", "ME", "yes")
        self.assertEqual(b.build().handle_owner, {})

    def test_people_do_not_mention_themselves(self):
        # P1 is in every chat with ME, but P1 keeps writing the handle, so it can't be P1's.
        b = Builder()
        for i in range(3):
            cid = "G%d" % i
            b.group(cid, ["ME", "P1", "P%d" % (i + 5)])
            b.say(cid, "P1", "@%s look" % ME_H)
        self.assertEqual(b.build().me_handles, {ME_H})

    def test_two_handles_for_me(self):
        b = Builder()
        for i in range(3):
            b.group("A%d" % i, ["ME", "P%d" % (10 + i), "P%d" % (30 + i)])
            b.say("A%d" % i, "P%d" % (10 + i), "@%s ping" % ME_H)
            b.group("B%d" % i, ["ME", "P%d" % (20 + i), "P%d" % (40 + i)])
            b.say("B%d" % i, "P%d" % (20 + i), "@%s ping" % ME_H2)
        self.assertEqual(b.build().me_handles, {ME_H, ME_H2})

    def test_one_self_mention_by_me_does_not_flip_it(self):
        # ME forwarding or copying a message with their own handle once.
        b = Builder()
        for i in range(4):
            cid = "G%d" % i
            b.group(cid, ["ME", "P%d" % (i + 1), "P%d" % (i + 11)])
            b.say(cid, "P%d" % (i + 1), "@%s check" % ME_H)
        b.say("G0", "ME", "fwd: @%s check" % ME_H)
        self.assertEqual(b.build().me_handles, {ME_H})

    def test_addressed_to_me(self):
        b = Builder()
        for i in range(3):
            cid = "G%d" % i
            b.group(cid, ["ME", "P%d" % (i + 1), "P%d" % (i + 11)])
            b.say(cid, "P%d" % (i + 1), "@%s check" % ME_H)
        b.say("G0", "P1", "no mention here")
        c = b.build()
        msgs = c.by_chat["G0"]
        self.assertTrue(c.mentions_me(msgs[0]))
        self.assertFalse(c.mentions_me(msgs[-1]))


if __name__ == "__main__":
    unittest.main()
