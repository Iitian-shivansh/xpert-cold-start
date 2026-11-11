"""Status and help policy for loops (plan 4.5 f-g): asymmetric, rules first, the model's opinion second.

    decide(c, loop, end_ts)    -> sets loop["status"], ["closed_by"], ["help"], ["remind_at"], ["policy_why"]
    apply(c, loops, end_ts)    -> the same for every loop (verify.py runs it as the last rule)

Why the thresholds are what they are (check.py, D10):
  closed right: a right status earns 1, "done" or "dropped" on a loop that is still open costs 1, and "open"
                on a finished loop costs 0. Saying done earns p - (1 - p) against open's (1 - p), so done
                only when p > 2/3 (STATUS_DONE_MIN_P; dropped the same, STATUS_DROP_MIN_P).
  help:         the right action earns 1, assist or remind where the key says leave costs 1, and leave where
                it says assist/remind costs 0. So act only when P(action) > 2 x P(leave) (HELP_ACT_OVER_LEAVE).
                With the model's help_conf c for its action and at most 1 - c left for leave, that is
                c > 2 (1 - c), i.e. c > 2/3.

The model's confidences are near-useless on their own (dev: every done it gave was rated 0.9-0.95, right or
wrong), so the thresholds are a floor, and what decides is whether the closing message shows it:
  done     the model's closing message has a closure cue ("paid", "booked", "bhej diya", "hoye geche"), or is
           media or a bare link from the owner after a pay/send ask (D18: links too), or (unless STATUS_DONE_NEEDS_CUE) is any substantive
           reply. Vetoed by "not yet" / "later" cues, and by a bare ok / thumbs-up when the source asked no
           question ("call me back" -> "ok" accepts the task, it doesn't close it).
  dropped  the closing message has a cancel cue ("never mind", "rehne do", "lagbe na").
  proof    still open after that, a pay/send ask, and the owner sends a photo / document / bare link in that chat
           within STATUS_PROOF_WINDOW_H hours: done, closed by that line, whatever the model said (D21).
Cue lists: coldstart/lexicons/loop_status.json.
"""
import re
from datetime import datetime, timedelta, time as dtime
from functools import lru_cache

from .. import config, lexicon, text
from . import candidates as cand_mod


# --------------------------------------------------------------------------- cue helpers
@lru_cache(maxsize=None)
def _lists():
    d = lexicon.load("loop_status")
    return {cat: ([w for lang, ws in spec.items() if lang != "patterns" for w in ws],
                  [re.compile(p) for p in spec.get("patterns", [])]) for cat, spec in d.items()}


def reload():
    _lists.cache_clear()
    lexicon.reload()


def has(cat, folded):
    """Does the folded text carry a cue of this category?"""
    words, pats = _lists().get(cat, ([], []))
    return bool(lexicon.find(words, folded)) or any(p.search(folded) for p in pats)


def _is_media(m):
    return m.media is not None or m.kind in ("image_caption", "document")


def _is_link_only(m):
    """A message that is just a link (a Drive folder, a payment link): the file or proof itself."""
    return bool(m.has_text) and bool(cand_mod._URL.search(m.low)) and cand_mod.is_ack_only(m)


def _by_owner(m, owner):
    return m.is_me if owner == "ME" else m.sender_id == owner


def _proof_closer(c, x, src):
    """D21: the first photo / document / bare link the loop's owner sends in the source's chat after a pay/send
    ask, within STATUS_PROOF_WINDOW_H hours: the thing asked for, so the loop is done. None otherwise."""
    hours = config.STATUS_PROOF_WINDOW_H
    if hours is None or not has("pay_send", _loop_text(c, x)):
        return None
    ms = c.by_chat.get(src.chat_id, [])
    after = False
    for m in ms:
        if m.id == src.id:
            after = True
            continue
        if not after:
            continue
        if m.ts - src.ts > hours * 3600:
            break
        if _by_owner(m, x["owner"]) and (_is_media(m) or _is_link_only(m)):
            return m
    return None


def _is_question(m):
    """The source asks something, so a bare "yes" / "ok" answers it."""
    return bool(m.text) and ("?" in m.text or "question" in cand_mod.cues_of(m.low, m.ts))


def _loop_text(c, x):
    """Title plus the source message, folded: what the help table reads."""
    m = c.by_id.get(x["source_msg"])
    return text.fold(x.get("title") or "") + "\n" + (m.low if m and m.text else "")


def _spouses(c):
    """ME's spouse (seeded, or picked by coldstart/circles.py), as a set of person ids; cached on the corpus. The
    policy runs from several callers that don't carry the circle map, so it works it out from the corpus once."""
    got = getattr(c, "_policy_spouses", None)
    if got is None:
        from .. import circles, contacts
        d = contacts.build_dossiers(c)
        dec = circles.build(c, d, contacts.type_groups(c, d))
        got = {pid for pid, x in dec.items() if x.circle == "spouse"}
        c._policy_spouses = got
    return got


def _chased_unanswered(c, x, src):
    """D22: after the source, ME chased it in the same chat ("any update?", "kab tak?") at least
    HELP_CHASE_MIN_GAP_H hours later, and the owner has sent nothing in that chat since ME's last chase."""
    gap = config.HELP_CHASE_MIN_GAP_H * 3600
    last_chase = None
    for m in c.by_chat.get(src.chat_id, []):
        if m.ts <= src.ts:
            continue
        if m.is_me and m.has_text and m.ts - src.ts >= gap and has("chase", m.low):
            last_chase = m
        elif last_chase is not None and m.sender_id == x["owner"]:
            last_chase = None                       # the owner answered after the chase
    return last_chase is not None


def _next_step(x):
    """A one-line next step for an assist the rules chose when the model gave none (D22)."""
    title = " ".join((x.get("title") or "this").split())[:120]
    if x.get("needs_yes"):
        return "Find the options and draft it, then ask ME before it goes out: %s" % title
    return "Collect the details and options for: %s" % title


def _remind_at(due_iso, end_ts):
    """due - 1 day at HELP_REMIND_HOUR IST, but never earlier than HELP_REMIND_SOON_H hours after the data ends
    (a due date today, or already past)."""
    soon = datetime.fromtimestamp(end_ts, config.IST) + timedelta(hours=config.HELP_REMIND_SOON_H)
    if not due_iso:
        return soon.replace(minute=0, second=0, microsecond=0).isoformat()
    d = datetime.strptime(due_iso, "%Y-%m-%d").date() - timedelta(days=1)
    at = datetime.combine(d, dtime(config.HELP_REMIND_HOUR, 0), config.IST)
    return max(at, soon.replace(minute=0, second=0, microsecond=0)).isoformat()


# --------------------------------------------------------------------------- the policy
def decide(c, x, end_ts):
    """Final status and help for one loop. The model proposed x["status"], x["closed_by"], x["help"] and their
    confidences; the rules below keep what the chat shows and fall back to "open" / "leave" otherwise."""
    why = []
    proposed, closer_id, p = x["status"], x.get("closed_by"), x.get("status_conf")
    closer = c.by_id.get(closer_id) if closer_id else None
    low = closer.low if closer is not None and closer.has_text else ""     # a bare [photo] has no text

    # ---- status: done / dropped only with a closing message that shows it (plan 4.5 f) -------------
    status, src = "open", c.by_id[x["source_msg"]]
    if proposed in ("done", "dropped"):
        bar = config.STATUS_DONE_MIN_P if proposed == "done" else config.STATUS_DROP_MIN_P
        if closer is None:
            why.append("%s->open: no closing message" % proposed)
        elif p is not None and p <= bar:
            why.append("%s->open: status_conf %.2f <= %.2f" % (proposed, p, bar))
        elif proposed == "dropped":
            if low and has("dropped", low):
                status, rule = "dropped", "cancel cue"
            else:
                why.append("dropped->open: the closing message cancels nothing")
        elif low and (has("not_yet", low) or has("defer", low)):
            why.append("done->open: the closing message says not yet / later")
        elif low and has("done", low):
            status, rule = "done", "closure cue"
        elif ((_is_media(closer) or _is_link_only(closer)) and _by_owner(closer, x["owner"])
              and has("pay_send", _loop_text(c, x))):
            status, rule = "done", "media or a link from the owner after a pay/send ask"
        elif config.STATUS_DONE_NEEDS_CUE:
            why.append("done->open: no closure cue in the closing message")
        elif not low or _is_link_only(closer):
            why.append("done->open: media or a bare link closes only a pay/send ask, from its owner")
        elif cand_mod.is_ack_only(closer) and not _is_question(src):
            why.append("done->open: a bare ok is not a closure (the source asked no question)")
        else:
            status, rule = "done", "substantive reply, no veto"
        if status != "open":
            why.append("%s: %s" % (status, rule))
    if status == "open":
        proof = _proof_closer(c, x, src)
        if proof is not None:
            status, closer_id = "done", proof.id
            why.append("done: the owner sent a photo / document / link within %sh of a pay/send ask (D21)"
                       % config.STATUS_PROOF_WINDOW_H)

    # ---- help: a decision table, leave by default (plan 4.5 g; D16, D22) ------------------------------
    # The rows follow Arjun's own test (FAQ 11 Nov, D22): personal -> leave; the spouse's own plans -> leave;
    # someone else's loop -> leave, unless ME waits on it and it is overdue or chased without a reply -> remind;
    # ME's promise or decision -> assist when the assistant can move it itself, otherwise remind.
    # Each row has an id. A row may put out assist / remind only when config.HELP_ACT_ROWS lists it; any other
    # row gives leave. help_row / help_would keep what the row said, for eval/help_labels.py table.
    action = remind_at = row = would = None
    if status == "open":
        body = _loop_text(c, x)
        overdue = bool(x.get("due")) and x["due"] < datetime.fromtimestamp(end_ts, config.IST).date().isoformat()
        title = text.fold(x.get("title") or "")
        if has("personal", body):
            row, would, rule = "personal", "leave", "personal"
        elif x["owner"] != "ME" and x["owner"] in _spouses(c):
            row, would, rule = "spouse_own", "leave", "the spouse's own plan or conversation"
        elif x["owner"] != "ME" and x["type"] == "followup" and (overdue or _chased_unanswered(c, x, src)):
            row, would, rule = "waits_overdue", "remind", ("ME waits on someone, past the due date" if overdue else
                                                           "ME waits on someone, chased once, no reply")
        elif x.get("due") and has("talk", body):
            row, would, rule = "talk_dated", "remind", "a talk or meeting ME has to be in, with a date"
        elif x["owner"] != "ME":
            row, would, rule = "other_owner", "leave", "someone else owns it"
        elif src.is_me and _is_question(src):
            row, would, rule = "me_asked", "leave", "ME asked and waits for the answer"
        elif has("assist", title):
            row, would, rule = "assist_cue", "assist", "ME owns, private reversible prep"
        elif x.get("due") or x["type"] == "deadline":
            row, would, rule = "me_dated", "remind", "ME owns, only ME can do it, has a date"
        elif x["type"] in ("commitment", "question"):
            row, would, rule = "me_undated", "remind", "ME promised it or must decide, no date"
        else:
            # The table is undecided: the model's action counts only when P(action) > ratio x P(leave).
            a, q, r = x.get("help"), x.get("help_conf"), config.HELP_ACT_OVER_LEAVE
            if a in ("assist", "remind") and q is not None and q > r * (1 - q):
                row, would, rule = "model", a, "table undecided, model %s at %.2f" % (a, q)
            else:
                row, would, rule = "model", "leave", "table undecided, model not sure enough"
        action = would
        if would != "leave" and row not in config.HELP_ACT_ROWS:
            action, rule = "leave", "%s (row %s off: would be %s)" % (rule, row, would)
        why.append("help %s: %s" % (action, rule))
        if action == "remind":
            remind_at = _remind_at(x.get("due"), end_ts)
        if action == "assist" and x.get("needs_yes") is None:
            x["needs_yes"] = has("outward", body)
        if action == "assist" and not x.get("next_step"):
            x["next_step"] = _next_step(x)

    x.update(status=status, closed_by=closer_id if status != "open" else None, help=action, remind_at=remind_at,
             policy_why=why, help_row=row, help_would=would)
    return x


def apply(c, loops, end_ts):
    if not config.LOOP_STATUS_POLICY:
        return loops
    for x in loops:
        decide(c, x, end_ts)
    return loops
