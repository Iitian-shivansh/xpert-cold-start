"""Chunks for the loop extractor (plan 4.5 c): spans centred on candidates, packed into few requests.

    chunks = build(corpus, candidates, circles)   -> [Chunk], deterministic order
    chunk.text                                    -> the transcript block sent to the model
    chunk.ids / chunk.candidate_ids               -> every message id shown / the ones marked '*'

Free models limit requests, not tokens, so the unit is a span, not a chat:
  1. each candidate gets LOOP_CTX_BEFORE messages before it (reaching back before the cutoff is fine:
     that is context) and LOOP_CTX_AFTER after it, so the model can see whether it closed;
  2. spans in one chat that overlap or sit within LOOP_SPAN_MERGE_GAP messages of each other merge;
  3. chats are packed, in chat-id order, into chunks of about LOOP_CHUNK_TOKENS. A chat that does not
     fit is split between spans; a single span that does not fit is split into pieces that overlap
     by LOOP_CTX_BEFORE lines.

One line per message, under a day header:
    -- Tue 20 Oct --
    *M01234|14:57|P13|Pls pay 1200 by friday
The '*' marks a candidate. Bodies are cleaned, URLs become <url>, digit @handles become @ME / @P13 when
they are known, and long bodies are cut to LOOP_LINE_MAX_CHARS. Each chat block starts with a header
(chat id, 1:1 or group size and type, name) and the people who speak in it with their circle from Stage 3.
"""
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .. import config, text

_URL = re.compile(r"https?://\S+|www\.\S+")
_HANDLE = re.compile(r"(?<![\w.@])@(\d{6,15})(?!\d)")


@dataclass
class Chunk:
    index: int
    text: str
    ids: List[str]                       # every message id in the chunk, in order
    candidate_ids: List[str]             # the '*' ones
    chat_ids: List[str]
    est_tokens: int
    id_chat: Dict[str, str] = field(default_factory=dict)

    @property
    def key(self):
        """A stable name for logs and the cache: chunk number plus its first and last id."""
        return "chunk%02d:%s..%s" % (self.index, self.ids[0], self.ids[-1]) if self.ids else "chunk%02d" % self.index


def est_tokens(s):
    """Rough token count for budgeting (calibrated on dev against the API's prompt_tokens)."""
    return int(len(s) / config.LOOP_CHARS_PER_TOKEN) + 1


# --------------------------------------------------------------------------- rendering
def _body(c, m):
    if m.media is not None:
        return "[%s]" % m.media
    s = _URL.sub("<url>", m.text)

    def handle(mo):
        h = mo.group(1)
        if h in c.me_handles:
            return "@ME"
        owner = c.handle_owner.get(h)
        return "@" + owner if owner else "@" + h[-4:]
    s = _HANDLE.sub(handle, s)
    s = s.replace("|", "/")
    lim = config.LOOP_LINE_MAX_CHARS
    if len(s) > lim:
        s = s[:lim].rstrip() + "…"
    kind = {"voice_transcript": "(voice) ", "document": "(doc) ", "image_caption": "(photo) "}.get(m.kind, "")
    return kind + s


def _line(c, m, marked):
    return "%s%s|%s|%s|%s" % ("*" if marked else "", m.id, m.dt.strftime("%H:%M"),
                              "ME" if m.is_me else m.sender_id, _body(c, m))


def _render(c, ms, cand):
    out, day = [], None
    for m in ms:
        d = m.dt.date()
        if d != day:
            out.append("-- %s --" % m.dt.strftime("%a %d %b"))
            day = d
        out.append(_line(c, m, m.id in cand))
    return out


GROUP_TYPE_LABELS = {"family": "family", "friends": "friends", "work_internal": "work team",
                     "work_client": "work, with a client", "home_ops": "household staff", "community": "community"}


def _header(c, cid, ms, circles, types=None):
    ch = c.chats[cid]
    others = [p for p in ch.participants if p != "ME"]
    if ch.is_group and len(ch.participants) > config.LOOP_DIRECT_MAX_PARTICIPANTS:
        kind = "group of %d" % len(ch.participants)
        label = GROUP_TYPE_LABELS.get(getattr((types or {}).get(cid), "type", None))
        if config.LOOP_HEADER_GROUP_TYPE and label:
            kind += ", " + label
    else:
        kind = "1:1"
    name = (ch.name_clean or "").replace('"', "'")
    head = '### %s | %s | "%s"' % (cid, kind, name)
    speakers = []
    names = {}
    for m in ms:
        if not m.is_me and m.sender_id not in names:
            names[m.sender_id] = text.clean(m.sender_name)
    if kind == "1:1":
        for p in others:
            names.setdefault(p, "")
    for p in names:
        bits = [p]
        if names[p]:
            bits.append(names[p])
        if circles.get(p):
            bits.append("(%s)" % circles[p])
        speakers.append(" ".join(bits))
    return head + ("\npeople: " + "; ".join(speakers) if speakers else "")


# --------------------------------------------------------------------------- spans
def spans_for_chat(ms, cand_ids):
    """Merged (start, end) index ranges (inclusive) around the candidates of one chat."""
    pos = {m.id: i for i, m in enumerate(ms)}
    raw = sorted((max(0, pos[x] - config.LOOP_CTX_BEFORE), min(len(ms) - 1, pos[x] + config.LOOP_CTX_AFTER))
                 for x in cand_ids if x in pos)
    out = []
    for s, e in raw:
        if out and s <= out[-1][1] + 1 + config.LOOP_SPAN_MERGE_GAP:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


@dataclass
class _Piece:
    chat_id: str
    msgs: list
    lines: List[str]
    tokens: int


def _pieces(c, cid, ms, spans, cand, circles):
    """Rendered spans of one chat, each split further if it alone is over the budget."""
    budget = config.LOOP_CHUNK_TOKENS
    out = []
    for s, e in spans:
        seg = ms[s:e + 1]
        lines = _render(c, seg, cand)
        tok = est_tokens("\n".join(lines))
        if tok <= budget * 0.9:
            out.append(_Piece(cid, seg, lines, tok))
            continue
        # Too big for one request: cut by messages, overlapping so an ask and its answer stay together.
        per = max(20, int(len(seg) * budget * 0.8 / tok))
        step = max(1, per - config.LOOP_CTX_BEFORE)
        i = 0
        while i < len(seg):
            sub = seg[i:i + per]
            ln = _render(c, sub, cand)
            out.append(_Piece(cid, sub, ln, est_tokens("\n".join(ln))))
            if i + per >= len(seg):
                break
            i += step
    return out


def build(c, candidates, circles=None, chats=None, types=None):
    """Chunks for the given candidates. `chats` (a set of chat ids) restricts the run to a subset; `types`
    (group types from Stage 3) label group headers when LOOP_HEADER_GROUP_TYPE is on."""
    circles = circles or {}
    cand_by_chat: Dict[str, List[str]] = {}
    for x in candidates:
        if chats and x.chat_id not in chats:
            continue
        cand_by_chat.setdefault(x.chat_id, []).append(x.msg_id)
    cand = {m for ids in cand_by_chat.values() for m in ids}

    pieces: List[_Piece] = []
    for cid in sorted(cand_by_chat):
        ms = c.by_chat[cid]
        pieces.extend(_pieces(c, cid, ms, spans_for_chat(ms, cand_by_chat[cid]), cand, circles))

    budget = config.LOOP_CHUNK_TOKENS
    groups: List[List[_Piece]] = []
    cur, cur_tok = [], 0
    for p in pieces:
        head_tok = 0 if (cur and cur[-1].chat_id == p.chat_id) else 60
        if cur and cur_tok + p.tokens + head_tok > budget:
            groups.append(cur)
            cur, cur_tok = [], 0
            head_tok = 60
        cur.append(p)
        cur_tok += p.tokens + head_tok
    if cur:
        groups.append(cur)

    out = []
    for gi, g in enumerate(groups):
        blocks, ids, id_chat = [], [], {}
        k = 0
        while k < len(g):
            cid = g[k].chat_id
            same = []
            while k < len(g) and g[k].chat_id == cid:
                same.append(g[k])
                k += 1
            body = []
            for j, p in enumerate(same):
                if j:
                    body.append("...")
                body.extend(p.lines)
                for m in p.msgs:
                    if m.id not in id_chat:
                        ids.append(m.id)
                        id_chat[m.id] = cid
            blocks.append(_header(c, cid, [m for p in same for m in p.msgs], circles, types) + "\n" + "\n".join(body))
        txt = "\n\n".join(blocks)
        out.append(Chunk(index=gi, text=txt, ids=ids, candidate_ids=[i for i in ids if i in cand],
                         chat_ids=sorted({p.chat_id for p in g}), est_tokens=est_tokens(txt), id_chat=id_chat))
    return out


def stats(chunks):
    return {
        "chunks": len(chunks),
        "lines": sum(len(x.ids) for x in chunks),
        "candidates": sum(len(x.candidate_ids) for x in chunks),
        "chats": len({cid for x in chunks for cid in x.chat_ids}),
        "est_tokens": [x.est_tokens for x in chunks],
        "est_tokens_total": sum(x.est_tokens for x in chunks),
    }
