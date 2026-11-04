#!/usr/bin/env python3
"""Export a Claude Code session transcript to ai-logs/NN-<slug>.md, redacted.

    py tools/export_log.py --previous <slug>
    py tools/export_log.py --session <id> <slug>

What goes in the .md: the user's prompts and Claude's replies verbatim, each
tool call as one line (tool name + its description), and no tool outputs,
thinking, IDE context or subagent traffic.

Redaction: every string under data/ (contact names, chat names, organisation
names, message bodies, loop titles, amounts, URLs, emails, long digit runs)
is turned into match rules and anything matching becomes [redacted]. Ids such
as M01234, P13, C05, O7 are kept. Things it can't decide on are printed as
WARN lines for a manual look before committing.

The raw .jsonl is copied to ai-logs/raw/ (gitignored). Session ids listed in
ai-logs/raw/.exclude (one per line, # comments) are never picked or exported. Words in
ai-logs/raw/.force-redact (same format) are always redacted, even common words.
Stdlib only.
"""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGS = ROOT / "ai-logs"
RAW = LOGS / "raw"
EXCLUDE = RAW / ".exclude"
FORCE = RAW / ".force-redact"
DATA = ROOT / "data"
DEFAULT_SESSIONS = Path.home() / ".claude-vscode" / "projects" / (
    "c--Hackathons-Xpert-Lab-Challenge-xpert-cold-start-starter-cold-start")

R = "[redacted]"
SHINGLE = 6            # a run of this many words from any message body is redacted
SHORT_MIN_WORDS = 3    # bodies shorter than SHINGLE but at least this long match whole
NEAR = 4               # rarer 4-word overlaps are only warned about
TOKEN = re.compile(r"\w+", re.UNICODE)
ID_LIKE = re.compile(r"^[A-Z]{1,2}\d+$")

# Words that also show up as name tokens but are too ordinary to redact blindly.
# They are reported instead, so a human decides.
COMMON = set("""
a an and are as at be but by for from has have he her his i if in into is it its me my
no not of on or our she so that the their them then there they this to too up us was we
were what when which who will with you your all any can did do does done get got just
like more new now one only out over see some than very how why where also about after
again been before being both each few here most other same should such through under
until while would could may might must shall ok okay yes yeah hi hello thanks thank good
great nice day week time today tomorrow group team chat chats circle circles family
friends friend home office work operations sales update updates bank court club city
star rose grace will hope joy may june april august summer dawn faith gold king raja
prince sunny happy lucky honey baby love sweet pickle ball agri coffee
""".split())
# Grammar words: never names on their own, so not even worth a warning.
STOP = set("""
a an and are as at be but by for from has have he her his i if in into is it its me my
no not of on or our she so that the their them then there they this to too up us was we
were what when which who with you your all any can did do does how why where also
""".split())

AMOUNT = re.compile(
    r"(?:₹|\brs\.?|\binr)\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:k|l|lakh|lakhs|lac|lacs|cr|crore|crores)\b)?"
    r"|\b\d[\d,]*(?:\.\d+)?\s?(?:k|lakh|lakhs|lac|lacs|cr|crore|crores)\b"
    r"|\b\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\b(?:\s?/-)?"
    r"|\b\d+\s?/-",
    re.IGNORECASE)
URL = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
DIGITS = re.compile(r"(?<![\w.])\d{4,}(?![\w.])")


def warn(msg):
    print(f"WARN  {msg}", file=sys.stderr)


def norm_amount(s):
    # Numeric core only, so "₹43,400", "43400/-" and "₹43,400 crore" all compare equal.
    m = re.search(r"\d[\d,]*(?:\.\d+)?", s)
    return m.group(0).replace(",", "") if m else s


def words(text):
    return [m.group(0).lower() for m in TOKEN.finditer(text)]


# --------------------------------------------------------------------------
# Redaction rules from data/
# --------------------------------------------------------------------------
class Redactor:
    def __init__(self):
        self.names = set()       # whole name strings, matched case-insensitively
        self.name_tokens = set()  # single name words
        self.skipped_tokens = set()  # name words left alone because they are common
        self.initials = set()     # 2-letter names, matched case-sensitively
        self.shingles = set()     # SHINGLE-word tuples from bodies
        self.short = set()        # whole short bodies as word tuples
        self.near = {}            # NEAR-word tuple -> count over bodies
        self.amounts = set()
        self.exact = set()        # urls, emails
        self.digits = set()
        self.files = []
        self.forced = set()       # from ai-logs/raw/.force-redact

    # ---- loading ----------------------------------------------------------
    def load(self, data_dir):
        if not data_dir.is_dir():
            warn(f"no {data_dir} folder: nothing to redact against, output is NOT safe")
            return self
        for p in sorted(data_dir.rglob("*")):
            if p.suffix not in (".json", ".jsonl") or not p.is_file():
                continue
            self.files.append(p)
            try:
                with open(p, encoding="utf-8") as f:
                    if p.suffix == ".jsonl":
                        for line in f:
                            line = line.strip()
                            if line:
                                self._walk(json.loads(line), None)
                    else:
                        self._walk(json.load(f), None)
            except (OSError, ValueError) as e:
                warn(f"could not read {p.relative_to(ROOT)}: {e}")
        return self.load_forced(FORCE)

    def load_forced(self, path):
        """Words or phrases that are always redacted, even common ones like a name that is also a
        season. One per line, # comments. The file lives in ai-logs/raw/ because it holds data names."""
        self.forced = set()
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                w = line.split("#", 1)[0].strip().lower()
                if w:
                    self.forced.add(w)
        self.names |= self.forced
        self.skipped_tokens -= self.forced
        return self

    def _walk(self, obj, key):
        if isinstance(obj, dict):
            for k, v in obj.items():
                self._walk(v, k)
        elif isinstance(obj, list):
            for v in obj:
                self._walk(v, key)
        elif isinstance(obj, str) and obj.strip():
            self._string(obj, key)

    def _string(self, s, key):
        s = s.strip()
        if ID_LIKE.match(s):
            return
        if key in ("sender_name", "person_name", "sender"):
            self._name(s, split=True)
        elif key in ("name", "organisations", "organisation"):
            # Chat and organisation names: whole string only. Their words
            # ("table", "dev", "operations") are ordinary and would wreck the log.
            self._name(s, split=False)
        elif key in ("body", "text", "title", "notes", "summary", "description", "caption",
                     "evidence", "goal", "why", "reason"):
            self._body(s)
        # Other keys (ids, kinds, circles, statuses, paths) carry no message content.

    def _name(self, s, split):
        if s.upper() == "ME" or len(s) < 2:
            return
        low = s.lower()
        if len(s) < 3:
            self.initials.add(s)   # "PK", "RD": exact case only, so "pk" in code survives
        elif low in COMMON:
            self.skipped_tokens.add(low)
        else:
            self.names.add(low)
        if not split:
            return
        for w in words(s):
            if len(w) < 3 or w.isdigit():
                continue
            if w in STOP:
                continue
            if w in COMMON:
                self.skipped_tokens.add(w)
            else:
                self.name_tokens.add(w)

    def _body(self, s):
        toks = words(s)
        if len(toks) >= SHINGLE:
            for i in range(len(toks) - SHINGLE + 1):
                self.shingles.add(tuple(toks[i:i + SHINGLE]))
        elif len(toks) >= SHORT_MIN_WORDS and len(s) >= 15:
            self.short.add(tuple(toks))
        for i in range(len(toks) - NEAR + 1):
            t = tuple(toks[i:i + NEAR])
            self.near[t] = self.near.get(t, 0) + 1
        for m in AMOUNT.finditer(s):
            self.amounts.add(norm_amount(m.group(0)))
        for m in URL.finditer(s):
            self.exact.add(m.group(0).rstrip(".,)").lower())
        for m in EMAIL.finditer(s):
            self.exact.add(m.group(0).lower())
        for m in DIGITS.finditer(s):
            self.digits.add(m.group(0))

    def finish(self):
        # Longest first so a full name wins over its parts.
        alts = sorted(self.names | self.name_tokens | self.exact, key=len, reverse=True)
        self.name_re = re.compile(
            r"(?<!\w)(?:" + "|".join(re.escape(a) for a in alts) + r")(?!\w)",
            re.IGNORECASE) if alts else None
        ini = sorted(i for i in self.initials if i.strip() and i.upper() != "ME")
        self.initials_re = re.compile(
            r"(?<!\w)(?:" + "|".join(re.escape(i) for i in ini) + r")(?!\w)") if ini else None
        self.skipped_re = re.compile(
            r"(?<!\w)(" + "|".join(re.escape(a) for a in sorted(self.skipped_tokens)) + r")(?!\w)",
            re.IGNORECASE) if self.skipped_tokens else None
        self.short_lens = sorted({len(t) for t in self.short}, reverse=True)
        return self

    def summary(self):
        return (f"{len(self.files)} data files: {len(self.names)} names, "
                f"{len(self.name_tokens)} name words, {len(self.shingles)} body shingles, "
                f"{len(self.short)} short bodies, {len(self.amounts)} amounts, "
                f"{len(self.exact)} urls/emails, {len(self.forced)} forced")

    # ---- applying ---------------------------------------------------------
    def redact(self, text, where, stats):
        if not text:
            return text
        spans = []

        # 1. message-body overlaps, on word tokens
        toks = list(TOKEN.finditer(text))
        low = [m.group(0).lower() for m in toks]
        covered = [False] * len(toks)
        for i in range(len(toks)):
            if i + SHINGLE <= len(toks) and tuple(low[i:i + SHINGLE]) in self.shingles:
                spans.append((toks[i].start(), toks[i + SHINGLE - 1].end()))
                for j in range(i, i + SHINGLE):
                    covered[j] = True
                continue
            for n in self.short_lens:
                if i + n <= len(toks) and tuple(low[i:i + n]) in self.short:
                    spans.append((toks[i].start(), toks[i + n - 1].end()))
                    for j in range(i, i + n):
                        covered[j] = True
                    break

        # 2. names, urls, emails
        if self.name_re:
            spans += [m.span() for m in self.name_re.finditer(text)]
        if self.initials_re:
            spans += [m.span() for m in self.initials_re.finditer(text)]

        # 3. amounts that occur in the data; other amount-shaped strings are warned
        for m in AMOUNT.finditer(text):
            if norm_amount(m.group(0)) in self.amounts:
                spans.append(m.span())
            else:
                stats["warn"].append((where, f"amount-like '{m.group(0)}' not found in data, kept", text, m.span()))

        # 4. digit runs that occur in bodies: 7+ digits (phones etc.) redacted, shorter warned
        for m in DIGITS.finditer(text):
            if m.group(0) in self.digits:
                if len(m.group(0)) >= 7:
                    spans.append(m.span())
                else:
                    stats["warn"].append((where, f"number {m.group(0)} also appears in message data, kept", text, m.span()))

        # 5. warnings: rarer 4-word overlaps not already redacted
        for i in range(len(toks) - NEAR + 1):
            if any(covered[i:i + NEAR]):
                continue
            t = tuple(low[i:i + NEAR])
            c = self.near.get(t)
            if c and c <= 2 and sum(w not in COMMON for w in t) >= 2:
                stats["warn"].append((where, f"4-word overlap with a message: '{' '.join(t)}'",
                                      text, (toks[i].start(), toks[i + NEAR - 1].end())))

        if self.skipped_re:
            for m in self.skipped_re.finditer(text):
                stats["skipped"][m.group(1).lower()] = stats["skipped"].get(m.group(1).lower(), 0) + 1

        if not spans:
            return text
        spans.sort()
        merged = [list(spans[0])]
        for a, b in spans[1:]:
            if a <= merged[-1][1] + 1 and not text[merged[-1][1]:a].strip(" "):
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        out, last = [], 0
        for a, b in merged:
            out.append(text[last:a])
            out.append(R)
            last = b
        out.append(text[last:])
        stats["count"] += len(merged)
        return "".join(out)


# --------------------------------------------------------------------------
# Session selection
# --------------------------------------------------------------------------
def excluded_ids():
    if not EXCLUDE.exists():
        return set()
    out = set()
    for line in EXCLUDE.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.add(line)
    return out


def pick_session(args):
    sdir = Path(args.sessions_dir)
    files = sorted(sdir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        sys.exit(f"no .jsonl sessions in {sdir}")
    excl = excluded_ids()
    if args.session:
        if args.session in excl:
            sys.exit(f"session {args.session} is listed in {EXCLUDE.relative_to(ROOT)}; refusing")
        p = sdir / f"{args.session}.jsonl"
        if not p.exists():
            sys.exit(f"no session file {p}")
        return p
    current = args.current or os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not current:
        current = files[0].stem
        warn(f"running session unknown (no CLAUDE_CODE_SESSION_ID); assuming newest file {current} is it")
    for p in files:
        if p.stem != current and p.stem not in excl:
            return p
    sys.exit("no session left after skipping the current and excluded ones")


# --------------------------------------------------------------------------
# Transcript rendering
# --------------------------------------------------------------------------
DROP_TAGS = re.compile(
    r"<(ide_opened_file|system-reminder|local-command-stdout|local-command-stderr|"
    r"command-message)>.*?</\1>", re.DOTALL)
SELECTION = re.compile(r"<ide_selection>.*?</ide_selection>", re.DOTALL)
PASTE = re.compile(r'<pasted_content id="[^"]*">\n?(.*?)\n?</pasted_content id="[^"]*">', re.DOTALL)
COMMAND = re.compile(r"<command-name>(.*?)</command-name>.*?(?:<command-args>(.*?)</command-args>)?",
                     re.DOTALL)
SAFE_FALLBACK = ("description", "file_path", "path", "pattern", "skill", "url", "subagent_type")


def clean_user_text(t, stats):
    if SELECTION.search(t):
        stats["notes"].append("an IDE selection was dropped from a prompt")
        t = SELECTION.sub("", t)
    m = COMMAND.search(t)
    if m:
        t = (m.group(1) + " " + (m.group(2) or "")).strip()
    t = DROP_TAGS.sub("", t)
    t = PASTE.sub(lambda m: m.group(1), t)
    # Harness tags look like <snake_case> or <kebab-case>; <in>/<out> are just placeholders.
    tag = re.search(r"</?[a-z]+[_-][a-z_-]+>", t)
    if tag:
        stats["notes"].append(f"unrecognised tag kept in a prompt: {tag.group(0)}")
    return t.strip()


def tool_line(block):
    name = block.get("name", "?")
    inp = block.get("input") or {}
    detail = ""
    for k in SAFE_FALLBACK:
        v = inp.get(k)
        if isinstance(v, str) and v.strip():
            detail = v.strip().splitlines()[0]
            if k == "file_path":
                try:
                    detail = Path(detail).resolve().relative_to(ROOT).as_posix()
                except ValueError:
                    detail = Path(detail).name
            break
    return name, detail


def render(path, red, slug, num):
    stats = {"count": 0, "warn": [], "skipped": {}, "notes": [], "tools": 0,
             "prompts": 0, "replies": 0, "dropped": 0}
    seen = set()
    turns = []  # [role, [pieces]]
    models, first_ts, last_ts = set(), None, None

    def add(role, piece):
        if turns and turns[-1][0] == role:
            turns[-1][1].append(piece)
        else:
            turns.append([role, [piece]])

    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            try:
                d = json.loads(line)
            except ValueError:
                stats["notes"].append(f"line {n} is not JSON, skipped")
                continue
            t = d.get("type")
            if t not in ("user", "assistant"):
                continue
            if d.get("uuid") in seen:
                continue
            seen.add(d.get("uuid"))
            if d.get("isSidechain") or d.get("isMeta"):
                stats["dropped"] += 1
                continue
            ts = d.get("timestamp")
            if ts:
                first_ts = first_ts or ts
                last_ts = ts
            msg = d.get("message") or {}
            content = msg.get("content")
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            where = f"line {n}"

            if t == "user":
                origin = (d.get("origin") or {}).get("kind")
                for b in content or []:
                    bt = b.get("type")
                    if bt == "tool_result":
                        continue
                    if bt == "image":
                        add("user", "_[image omitted]_")
                        stats["notes"].append(f"{where}: an image in a prompt was omitted")
                        continue
                    if bt != "text":
                        stats["notes"].append(f"{where}: user block type '{bt}' skipped")
                        continue
                    if origin not in (None, "human"):
                        stats["dropped"] += 1
                        stats["notes"].append(f"{where}: non-human user text (origin {origin}) skipped")
                        continue
                    txt = clean_user_text(b.get("text", ""), stats)
                    if not txt:
                        continue
                    if txt.startswith("[Request interrupted"):
                        add("user", f"_{txt}_")
                        continue
                    add("user", red.redact(txt, where, stats))
                    stats["prompts"] += 1
            else:
                if msg.get("model") and not msg["model"].startswith("<"):
                    models.add(msg["model"])
                for b in content or []:
                    bt = b.get("type")
                    if bt == "text" and b.get("text", "").strip():
                        add("claude", red.redact(b["text"].strip(), where, stats))
                        stats["replies"] += 1
                    elif bt in ("tool_use", "server_tool_use", "mcp_tool_use"):
                        name, detail = tool_line(b)
                        detail = red.redact(detail, where, stats)
                        add("claude", f"- `{name}`" + (f": {detail}" if detail else ""))
                        stats["tools"] += 1
                    # thinking / redacted_thinking: not part of the reply

    # Join pieces: consecutive tool lines form one list, prose gets blank lines.
    out = [f"# {num:02d}: {slug}", "",
           f"- Session: `{path.stem}`",
           f"- Time: {first_ts or '?'} to {last_ts or '?'} (UTC)",
           f"- Model: {', '.join(sorted(models)) or '?'}",
           f"- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, "
           f"no tool outputs. Matches against the challenge data are replaced with `{R}`.", ""]
    for role, pieces in turns:
        out.append("## User" if role == "user" else "## Claude")
        out.append("")
        prev_tool = False
        for p in pieces:
            is_tool = p.startswith("- `")
            if out[-1] != "" and not (is_tool and prev_tool):
                out.append("")
            out.append(p)
            prev_tool = is_tool
        out.append("")
    return "\n".join(out).rstrip() + "\n", stats


# --------------------------------------------------------------------------
# Index
# --------------------------------------------------------------------------
INDEX_HEAD = "| # | session | goal | what I changed or rejected | score after |"


def next_number():
    nums = [int(m.group(1)) for p in LOGS.glob("*.md")
            if (m := re.match(r"(\d{2,})-", p.name))]
    return max(nums, default=0) + 1


def add_index_row(num, name, session_id):
    readme = LOGS / "README.md"
    text = readme.read_text(encoding="utf-8") if readme.exists() else ""
    if INDEX_HEAD not in text:
        warn("ai-logs/README.md has no index table; row not added")
        return
    row = f"| {num:02d} | [{name}]({name}) `{session_id[:8]}` | TODO | TODO | TODO |"
    readme.write_text(text.rstrip("\n") + "\n" + row + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--previous", action="store_true", help="newest session other than the running one")
    g.add_argument("--session", metavar="ID", help="a specific session id")
    ap.add_argument("slug", help="short name for the log file, e.g. eval-harness")
    ap.add_argument("--current", metavar="ID", help="id of the running session (default: $CLAUDE_CODE_SESSION_ID)")
    ap.add_argument("--sessions-dir", default=str(DEFAULT_SESSIONS))
    ap.add_argument("--no-index", action="store_true", help="don't append a row to ai-logs/README.md")
    args = ap.parse_args()

    slug = re.sub(r"[^a-z0-9]+", "-", args.slug.lower()).strip("-")
    if not slug:
        sys.exit("slug is empty after cleaning")
    src = pick_session(args)

    for p in LOGS.glob("*.md"):
        if src.stem in p.read_text(encoding="utf-8", errors="replace"):
            warn(f"session {src.stem} already appears in ai-logs/{p.name}; exporting again anyway")

    red = Redactor().load(DATA).finish()
    print(f"redaction rules: {red.summary()}")
    num = next_number()
    name = f"{num:02d}-{slug}.md"
    md, stats = render(src, red, slug, num)

    LOGS.mkdir(exist_ok=True)
    (LOGS / name).write_text(md, encoding="utf-8")
    RAW.mkdir(exist_ok=True)
    shutil.copy2(src, RAW / src.name)
    if not args.no_index:
        add_index_row(num, name, src.stem)

    print(f"session  {src.stem}")
    print(f"wrote    ai-logs/{name}  ({stats['prompts']} prompts, {stats['replies']} replies, "
          f"{stats['tools']} tool calls, {stats['count']} redactions, {stats['dropped']} records dropped)")
    print(f"raw copy ai-logs/raw/{src.name}")

    for note in dict.fromkeys(stats["notes"]):
        warn(note)
    if stats["skipped"]:
        warn("name words not redacted because they are common words (check context): " +
             ", ".join(f"{w} x{c}" for w, c in sorted(stats["skipped"].items())))
    seen = set()
    for where, what, text, (a, b) in stats["warn"]:
        if what in seen:
            continue
        seen.add(what)
        ctx = text[max(0, a - 40):b + 40].replace("\n", " ")
        warn(f"{where}: {what}  ...{ctx}...")
    print(f"{len(seen)} distinct warnings. Read ai-logs/{name} before committing.")


if __name__ == "__main__":
    main()
