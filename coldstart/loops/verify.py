"""Deterministic rules on the model's loops (plan 4.5 e), after the per-reply id checks in extract.verify.

    loops = apply(corpus, loops, types, stats)     # internal loop dicts in, fewer / corrected ones out

Each rule is a function (corpus, loops, ctx) -> loops, listed in RULES in the order they run, and each has
an on/off switch in config so eval/loops_lab.py can replay cached replies through them one at a time and
show the score after each:

  group_owner    in a group of LOOP_GROUP_OTHER_OWNER_MIN_SIZE or more people (ME included) that is not
                 typed family, a loop owned by someone other than ME is dropped (LOOP_DROP_GROUP_OTHER_OWNER).
                 Big work groups are full of tasks people hand each other. Small groups and family groups
                 stay: the hand-labelled example has a colleague's promise in a 3-person team group and a
                 driver's promise in a family group as loops.
  min_conf       a loop the model rates below LOOP_MIN_CONF (loop_conf, prompt loops-v2 on) is dropped.
  marked_source  (off) a loop whose source, as the model chose it, is not a '*' candidate line is dropped
                 (LOOP_REQUIRE_MARKED_SOURCE): the keyword rules and the model must agree.
  me_asked_other (off) a loop owned by someone else whose source ME wrote is dropped
                 (LOOP_DROP_ME_ASKED_OTHER). Helps on dev, but the hand-labelled example has such a loop.
  source_choice  for an ask followed by ME's acceptance, the loop's source is the ask when someone else
                 asked and ME's message when ME volunteered (LOOP_SOURCE_CHOICE = "request"). The other
                 variant, "commitment", always prefers ME's acceptance. Checked on dev: see D9.
  dedupe         one loop per real-world task: the same source twice keeps the first; loops in the same
                 chat with the same owner, titles overlapping by LOOP_DEDUPE_TITLE_OVERLAP or more and
                 sources at most LOOP_DEDUPE_HOURS apart (and at least LOOP_DEDUPE_MIN_SHARED title words in
                 common) merge into the earliest, which takes the status
                 of the latest (a repeat ask means the first one was not done yet).
  status_help    the status and help policy of plan 4.5 f-g (coldstart/loops/policy.py, LOOP_STATUS_POLICY).

Nothing here reads the model's dates or trusts its ids: those were checked before (extract.verify).
"""
import json
import re
from collections import Counter

from .. import config, text
from . import candidates as cand_mod

_WORD = re.compile(r"[^\W_]+", re.UNICODE)
# Words that say nothing about which task a title is about.
_TITLE_STOP = set("""
a an the to for of in on at by with and or from about up into is are be me my our your his her their
it its this that these those some any all next new get got do does make send share ask tell check give
confirm decide arrange follow followup update reply respond discuss call
""".split())


def _log_drop(stats, name, n=1):
    if stats is not None:
        stats[name] = stats.get(name, 0) + n


class Context:
    """What the rules need besides the loops: group types, name words per chat, window start."""

    def __init__(self, c, types=None, start_ts=None, stats=None):
        self.c = c
        self.types = types or {}
        self.start_ts = start_ts
        self.stats = stats if stats is not None else {}
        self._pos = None
        self._names = {}

    def pos(self, msg_id):
        if self._pos is None:
            self._pos = {m.id: i for ms in self.c.by_chat.values() for i, m in enumerate(ms)}
        return self._pos.get(msg_id)

    def group_type(self, chat_id):
        t = self.types.get(chat_id)
        return getattr(t, "type", t)

    def is_group(self, chat_id):
        ch = self.c.chats.get(chat_id)
        return bool(ch) and len(ch.participants) > config.LOOP_DIRECT_MAX_PARTICIPANTS

    def name_words(self, chat_id):
        """Folded words of the chat's name, its senders' names and ME's name: not evidence of the same task."""
        if chat_id not in self._names:
            ws = set()
            ch = self.c.chats.get(chat_id)
            for s in [self.c.me_name, ch.name_clean if ch else ""] + [m.sender_name for m in self.c.by_chat.get(chat_id, ())]:
                ws.update(_WORD.findall(text.fold(s or "")))
            self._names[chat_id] = ws
        return self._names[chat_id]


# --------------------------------------------------------------------------- rule: group_owner
def group_owner(c, loops, ctx):
    if not config.LOOP_DROP_GROUP_OTHER_OWNER:
        return loops
    out = []
    for x in loops:
        ch = c.chats.get(x["chat_id"])
        if (x["owner"] != "ME" and ctx.is_group(x["chat_id"]) and ctx.group_type(x["chat_id"]) != "family"
                and len(ch.participants) >= config.LOOP_GROUP_OTHER_OWNER_MIN_SIZE):
            _log_drop(ctx.stats, "dropped_group_other_owner")
            continue
        out.append(x)
    return out


# --------------------------------------------------------------------------- rule: min_conf
def min_conf(c, loops, ctx):
    """Drop loops the model itself rates below LOOP_MIN_CONF (its loop_conf; loops-v2 on). A loop without a
    loop_conf (an older prompt, or the model left it out) is kept."""
    t = config.LOOP_MIN_CONF
    if not t:
        return loops
    out = []
    for x in loops:
        if x.get("loop_conf") is not None and x["loop_conf"] < t:
            _log_drop(ctx.stats, "dropped_low_conf")
            continue
        out.append(x)
    return out


# --------------------------------------------------------------------------- rule: marked_source
def marked_source(c, loops, ctx):
    """Drop loops whose source (as the model chose it) is not a '*' candidate line: rules and model must agree."""
    if not config.LOOP_REQUIRE_MARKED_SOURCE:
        return loops
    out = []
    for x in loops:
        if x.get("marked") is False:
            _log_drop(ctx.stats, "dropped_unmarked_source")
            continue
        out.append(x)
    return out


# --------------------------------------------------------------------------- rule: me_asked_other (off)
def me_asked_other(c, loops, ctx):
    """Drop loops owned by someone else whose source ME wrote (ME's ask or instruction). Off by default: the
    hand-labelled example keeps such a loop (ME asks, the other person owes it), the dev key mostly doesn't."""
    if not config.LOOP_DROP_ME_ASKED_OTHER:
        return loops
    out = []
    for x in loops:
        if x["owner"] != "ME" and c.by_id[x["source_msg"]].is_me:
            _log_drop(ctx.stats, "dropped_me_asked_other")
            continue
        out.append(x)
    return out


# --------------------------------------------------------------------------- rule: me_self_question (D18, 1a)
def me_self_question(c, loops, ctx):
    """Drop question loops that ME asked and ME owns: ME thinking aloud or asking a quick question in the chat
    ("need to keep driver?"), not a decision someone is waiting on ME for. Runs after source_choice, on the final
    source. D18: dev 16 extras dropped for 1 match lost; never fires on the hand-labelled example."""
    if not config.LOOP_DROP_ME_SELF_QUESTION:
        return loops
    out = []
    for x in loops:
        if x["type"] == "question" and x["owner"] == "ME" and c.by_id[x["source_msg"]].is_me:
            _log_drop(ctx.stats, "dropped_me_self_question")
            continue
        out.append(x)
    return out


# --------------------------------------------------------------------------- rule: source_choice
def _cues(m):
    return cand_mod.cues_of(m.low, m.ts) if m.text else {}


def is_ask(m):
    """Someone else's message with a request or question cue, and no commitment cue (not their own promise)."""
    if m.is_me or not m.text:
        return False
    cues = set(_cues(m))
    return bool({"request", "question"} & cues) and "commitment" not in cues


def is_acceptance(m):
    """ME agreeing, not volunteering something new: a bare ok / sure / thumbs-up, or a short message (at most
    LOOP_ACCEPT_MAX_WORDS words) with a commitment cue ("will do", "kar dunga")."""
    if not m.is_me or not m.text:
        return False
    if cand_mod.is_ack_only(m):
        return True
    return len(m.text.split()) <= config.LOOP_ACCEPT_MAX_WORDS and "commitment" in _cues(m)


def ask_before(c, m, ctx):
    """The ask ME's message m answers: the latest message by someone else within LOOP_PAIR_MSGS messages and
    LOOP_PAIR_S seconds before m, if it is an ask and ME has not written in between. Else None."""
    i = ctx.pos(m.id)
    ms = c.by_chat[m.chat_id]
    for p in reversed(ms[max(0, i - config.LOOP_PAIR_MSGS):i]):
        if m.ts - p.ts > config.LOOP_PAIR_S:
            return None
        if p.is_me:
            return None
        return p if is_ask(p) else None
    return None


def acceptance_after(c, m, ctx):
    """ME's first message within LOOP_PAIR_MSGS messages and LOOP_PAIR_S seconds after the ask m, if it accepts."""
    i = ctx.pos(m.id)
    ms = c.by_chat[m.chat_id]
    for n in ms[i + 1:i + 1 + config.LOOP_PAIR_MSGS]:
        if n.ts - m.ts > config.LOOP_PAIR_S:
            return None
        if n.is_me:
            return n if is_acceptance(n) else None
    return None


def source_choice(c, loops, ctx):
    mode = config.LOOP_SOURCE_CHOICE
    if mode not in ("request", "commitment"):
        return loops
    for x in loops:
        m = c.by_id[x["source_msg"]]
        new = None
        if mode == "request" and m.is_me and is_acceptance(m):
            new = ask_before(c, m, ctx)
        elif mode == "commitment" and not m.is_me and is_ask(m):
            new = acceptance_after(c, m, ctx)
        if new is None or (ctx.start_ts is not None and new.ts < ctx.start_ts):
            continue
        if x["closed_by"] and c.by_id[x["closed_by"]].ts <= new.ts:
            continue
        x["source_moved_from"] = x["source_msg"]
        x["source_msg"], x["ts"] = new.id, new.ts
        _log_drop(ctx.stats, "source_moved")
    return loops


# --------------------------------------------------------------------------- rule: dedupe
def _stem(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def title_words(title, chat_id, ctx):
    """Content words of a title: folded, plural 's' dropped, without filler words or the chat's people's names."""
    names = ctx.name_words(chat_id)
    return {_stem(w) for w in _WORD.findall(text.fold(title or ""))
            if len(w) > 1 and w not in _TITLE_STOP and w not in names}


def title_overlap(a, b):
    """Overlap coefficient |A & B| / min(|A|, |B|); 0 when they share fewer than LOOP_DEDUPE_MIN_SHARED words
    (one shared word, like a child's name, is not the same task)."""
    if len(a & b) < config.LOOP_DEDUPE_MIN_SHARED:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def _canon(x):
    """A total order on loops: time, source, chunk, then every other field. With (ts, source) alone, which of two
    loops on the same source survives depended on the order the replies listed them (S13: 3 of 5 shuffles of the
    cached dev replies changed the output). Now the rules see a set, not a sequence."""
    rest = json.dumps({k: v for k, v in x.items() if k not in ("ts", "source_msg", "chunk")}, sort_keys=True, default=str)
    return (x["ts"], x["source_msg"], x.get("chunk") if x.get("chunk") is not None else -1, rest)


def dedupe(c, loops, ctx):
    loops = sorted(loops, key=_canon)
    seen, uniq = set(), []
    for x in loops:
        if x["source_msg"] in seen:
            _log_drop(ctx.stats, "duplicate_source")
            continue
        seen.add(x["source_msg"])
        uniq.append(x)
    if not config.LOOP_DEDUPE_HOURS:
        return uniq
    window = config.LOOP_DEDUPE_HOURS * 3600
    words = [title_words(x["title"], x["chat_id"], ctx) for x in uniq]
    groups = []                 # [kept index, [member indexes]]
    home = {}
    for i, x in enumerate(uniq):
        for g in groups:
            k = g[0]
            y = uniq[k]
            z = uniq[g[1][-1]]           # the group's latest member, for bursts
            same = y["chat_id"] == x["chat_id"] and y["owner"] == x["owner"]
            burst = (config.LOOP_BURST_S and same and z["type"] == x["type"]
                     and x["ts"] - z["ts"] <= config.LOOP_BURST_S
                     and abs(ctx.pos(x["source_msg"]) - ctx.pos(z["source_msg"])) <= config.LOOP_BURST_MSGS)
            if burst or (same and x["ts"] - y["ts"] <= window
                         and title_overlap(words[k], words[i]) >= config.LOOP_DEDUPE_TITLE_OVERLAP):
                g[1].append(i)
                home[i] = k
                break
        else:
            groups.append([i, [i]])
    out = []
    for k, members in groups:
        x = uniq[k]
        if len(members) > 1:
            last = uniq[members[-1]]
            x["status"], x["closed_by"], x["status_conf"] = last["status"], last["closed_by"], last["status_conf"]
            x["merged"] = [uniq[i]["source_msg"] for i in members[1:]]
            _log_drop(ctx.stats, "merged_same_task", len(members) - 1)
        out.append(x)
    return out


# --------------------------------------------------------------------------- rule: status_help
def status_help(c, loops, ctx):
    """Last: the asymmetric status and help policy (coldstart/loops/policy.py, plan 4.5 f-g)."""
    from . import policy
    return policy.apply(c, loops, c.now_ts)


RULES = [("group_owner", group_owner), ("min_conf", min_conf), ("marked_source", marked_source), ("me_asked_other", me_asked_other),
         ("source_choice", source_choice), ("me_self_question", me_self_question), ("dedupe", dedupe),
         ("status_help", status_help)]


def apply(c, loops, types=None, start_ts=None, stats=None, upto=None):
    """Run RULES in order (only the first `upto` of them, for the lab). Loops come back in time order."""
    ctx = Context(c, types, start_ts, stats)
    for n, (_, fn) in enumerate(RULES):
        if upto is not None and n >= upto:
            break
        loops = fn(c, loops, ctx)
    return sorted(loops, key=_canon)
