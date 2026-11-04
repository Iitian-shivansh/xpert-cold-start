# AI session logs

Transcripts of my sessions with Claude Code, exported with `tools/export_log.py`: my prompts and
the replies verbatim, each tool call shrunk to one line, no tool outputs. Anything matching the
challenge data (names, chat names, message text, amounts) is replaced with `[redacted]`; ids like
`P13` or `M01234` are kept. Raw exports stay in `ai-logs/raw/`, which is gitignored.

Scores per session are in [SCORES.md](SCORES.md); design decisions in [DECISIONS.md](DECISIONS.md).

| # | session | goal | what I changed or rejected | score after |
|---|---|---|---|---|
| 01 | [01-eval-harness.md](01-eval-harness.md) `4e6387dd` | S1: `coldstart/` package skeleton (still the naive output) and an eval harness: raw, deduped and last-7-days keys, loops P/R, circle confusion, org pairings | Found it wrote no file at all when it crashed (a ME-only 1:1 chat broke `naive.py`), so I asked for a crash-proof fallback chain. Switched win7 to the deduped key, since the hidden key is hand-labelled. Checked it on Python 3.9 in docker. | 5.37 / 56 (all three views) |
| 02 | [02-log-exporter.md](02-log-exporter.md) `a08da866` | `tools/export_log.py`: session → redacted `ai-logs/NN-*.md` (prompts and replies verbatim, tool calls as one line, no tool output), plus this index, SCORES.md and DECISIONS.md | I set the rules up front: no tool outputs in logs at all, redaction driven by the local data rather than a hand-made list, and an exclude list for my private notes. Before committing I ran a separate leak scan of log 01 against every contact name and message fragment: clean. I also rewrote the S1 row in my own words and committed the design plan, since the logs point to it. (The session itself caught the "dev"/"table" false positives and the amount-suffix leak with its own tests.) | 5.37 / 56 (no pipeline change) |
| 03 | [03-input-layer.md](03-input-layer.md) `d507cfb7` | Input layer: messages and chats as dataclasses in IST, text cleaning, turns, `quoted_id` and `voice_transcript` support, @handle detection, and a Hinglish-aware date parser (kal/parso, weekdays, "15/09", "27 sept"), with 60 tests | Accepted its coverage-based @handle method over my reply-timing idea, since mine only fired on 6 of 17 mentions (D1). Agreed quoted replies start a new turn. Asked for `voice_transcript` and `quoted_id` to be handled from day one, even though dev has neither. Before committing I had a contact name swapped out of a test and a name word redacted from log 02, and caught a wrong test count (60, not 62). | 5.37 / 56 (no pipeline change) |
