# AI session logs

Transcripts of my sessions with Claude Code, exported with `tools/export_log.py`: my prompts and
the replies verbatim, each tool call shrunk to one line, no tool outputs. Anything matching the
challenge data (names, chat names, message text, amounts) is replaced with `[redacted]`; ids like
`P13` or `M01234` are kept. Raw exports stay in `ai-logs/raw/`, which is gitignored.

Scores per session are in [SCORES.md](SCORES.md); design decisions in [DECISIONS.md](DECISIONS.md).

| # | session | goal | what I changed or rejected | score after |
|---|---|---|---|---|
| 01 | [01-eval-harness.md](01-eval-harness.md) `4e6387dd` | S1: `coldstart/` package skeleton (still the naive output) and an eval harness: raw, deduped and last-7-days keys, loops P/R, circle confusion, org pairings | Found it wrote no file at all when it crashed (a ME-only 1:1 chat broke `naive.py`), so I asked for a crash-proof fallback chain. Switched win7 to the deduped key, since the hidden key is hand-labelled. Checked it on Python 3.9 in docker. | 5.37 / 56 (all three views) |
