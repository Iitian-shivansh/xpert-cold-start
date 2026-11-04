"""Stage 0 (plan 4.0): raw rows -> typed, cleaned, indexed corpus.

    corpus = build_corpus(chats_rows, message_rows, seed)

Everything here is a pure function of the input. Times are IST. Each Message keeps the original
body (for prompts) next to cleaned copies (for rules). Unknown kinds and missing fields are
tolerated, because the hidden set may differ from dev: `voice_transcript` is read as plain text,
and `quoted_id` is kept even when the quoted message is missing.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from . import config, handles, text


@dataclass
class Chat:
    chat_id: str
    name: str            # original, may be only invisible characters
    name_clean: str
    is_group: bool
    participants: Tuple[str, ...]


@dataclass
class Message:
    id: str
    chat_id: str
    sender_id: str
    sender_name: str
    ts: int
    dt: datetime         # IST
    kind: str            # text | voice_transcript | image_caption | document | anything else
    body: str            # original, for prompts
    text: str            # cleaned, case kept
    low: str             # cleaned, lower-case, for matching
    quoted_id: Optional[str]
    media: Optional[str]          # 'photo' for a bare '[photo]', else None
    mentions: Tuple[str, ...]     # digit @handles

    @property
    def is_me(self):
        return self.sender_id == "ME"

    @property
    def has_text(self):
        return bool(self.text) and self.media is None


@dataclass
class Turn:
    """Consecutive messages of one sender in one chat, close in time. Keeps every id."""
    chat_id: str
    sender_id: str
    msg_ids: Tuple[str, ...]
    start_ts: int
    end_ts: int
    text: str            # cleaned texts joined by newlines
    low: str
    quoted_ids: Tuple[str, ...]


@dataclass
class Corpus:
    chats: Dict[str, Chat]
    messages: List[Message]                 # sorted by ts (stable on input order)
    seed: dict
    by_id: Dict[str, Message] = field(default_factory=dict)
    by_chat: Dict[str, List[Message]] = field(default_factory=dict)
    turns: Dict[str, List[Turn]] = field(default_factory=dict)
    turn_of: Dict[str, Turn] = field(default_factory=dict)
    replies: Dict[str, List[Message]] = field(default_factory=dict)
    me_name: str = ""
    now_ts: Optional[int] = None            # "now" = last message, never the wall clock
    handle_owner: Dict[str, str] = field(default_factory=dict)
    me_handles: Set[str] = field(default_factory=set)

    def quoted(self, m):
        return self.by_id.get(m.quoted_id) if m.quoted_id else None

    def replies_to(self, msg_id):
        return self.replies.get(msg_id, [])

    def mentions_me(self, m):
        return any(h in self.me_handles for h in m.mentions)


def _s(v):
    return v if isinstance(v, str) else ("" if v is None else str(v))


def _message(r):
    ts = int(r.get("ts") or 0)
    body = _s(r.get("body"))
    q = r.get("quoted_id")
    return Message(
        id=_s(r.get("id")), chat_id=_s(r.get("chat_id")), sender_id=_s(r.get("sender_id")),
        sender_name=_s(r.get("sender_name")), ts=ts, dt=datetime.fromtimestamp(ts, config.IST),
        kind=_s(r.get("kind")) or "text", body=body, text=text.clean(body), low=text.fold(body),
        quoted_id=_s(q) if q not in (None, "") else None,
        media=text.media_placeholder(body), mentions=tuple(text.mentions(body)))


def _turns(msgs):
    out, cur = [], []

    def flush():
        if cur:
            out.append(Turn(
                chat_id=cur[0].chat_id, sender_id=cur[0].sender_id,
                msg_ids=tuple(m.id for m in cur), start_ts=cur[0].ts, end_ts=cur[-1].ts,
                text="\n".join(m.text for m in cur), low="\n".join(m.low for m in cur),
                quoted_ids=tuple(m.quoted_id for m in cur if m.quoted_id)))

    for m in msgs:
        if (cur and m.sender_id == cur[-1].sender_id and not m.quoted_id
                and m.ts - cur[-1].ts <= config.TURN_GAP_S
                and m.ts - cur[0].ts <= config.TURN_MAX_SPAN_S):
            cur.append(m)
        else:
            flush()
            cur = [m]
    flush()
    return out


def build_corpus(chat_rows, message_rows, seed):
    chats = {}
    for r in chat_rows:
        cid = _s(r.get("chat_id"))
        name = _s(r.get("name"))
        chats[cid] = Chat(cid, name, text.clean(name), bool(r.get("is_group")),
                          tuple(_s(p) for p in (r.get("participants") or [])))

    msgs = sorted((_message(r) for r in message_rows), key=lambda m: m.ts)
    c = Corpus(chats=chats, messages=msgs, seed=seed or {})
    by_chat = defaultdict(list)
    for m in msgs:
        c.by_id[m.id] = m
        by_chat[m.chat_id].append(m)
        if m.quoted_id:
            c.replies.setdefault(m.quoted_id, []).append(m)
    c.by_chat = dict(by_chat)

    # Chats that only appear in messages.jsonl get a stub so later stages never KeyError.
    for cid, ms in c.by_chat.items():
        if cid not in chats:
            senders = tuple(sorted({"ME"} | {m.sender_id for m in ms}))
            chats[cid] = Chat(cid, "", "", len(senders) > 2, senders)

    for cid, ms in c.by_chat.items():
        c.turns[cid] = _turns(ms)
        for t in c.turns[cid]:
            for mid in t.msg_ids:
                c.turn_of[mid] = t

    names = Counter(m.sender_name and text.clean(m.sender_name) for m in msgs if m.is_me)
    names.pop("", None)
    if names:
        c.me_name = sorted(names.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
    c.now_ts = msgs[-1].ts if msgs else None

    c.handle_owner, c.me_handles = handles.resolve(c)
    return c


def summary(c):
    """Aggregate counts only (safe to paste into logs)."""
    kinds = Counter(m.kind for m in c.messages)
    nturns = sum(len(v) for v in c.turns.values())
    return {
        "chats": len(c.chats), "groups": sum(ch.is_group for ch in c.chats.values()),
        "messages": len(c.messages), "from_me": sum(m.is_me for m in c.messages),
        "kinds": dict(sorted(kinds.items())),
        "media_placeholders": sum(m.media is not None for m in c.messages),
        "quoted": sum(m.quoted_id is not None for m in c.messages),
        "quoted_resolved": sum(c.quoted(m) is not None for m in c.messages),
        "turns": nturns, "multi_message_turns": sum(len(t.msg_ids) > 1 for v in c.turns.values() for t in v),
        "chat_names_empty_after_clean": sum(not ch.name_clean for ch in c.chats.values()),
        "handles": len({h for m in c.messages for h in m.mentions}),
        "handles_resolved": len(c.handle_owner),
        "me_handles": len(c.me_handles),
        "messages_mentioning_me": sum(c.mentions_me(m) for m in c.messages),
        "first": c.messages[0].dt.isoformat() if c.messages else None,
        "now": c.messages[-1].dt.isoformat() if c.messages else None,
    }


if __name__ == "__main__":
    import json
    import sys

    from .io import load_input

    print(json.dumps(summary(build_corpus(*load_input(sys.argv[1]))), indent=2))
