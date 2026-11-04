# 07: loop-candidates

- Session: `8cc8ab5f-2c22-477f-9a9e-584795f90147`
- Time: 2026-11-04T17:36:17.595Z to 2026-11-04T17:55:46.275Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

Export last session to ai-logs and update the index, then:

Starting open loops. This session is rules only: the window and high-recall candidate detection (plan/plan.md 4.5 a–b).

The organisers answered my questions (see plan/plan.md §1.4), and two of the answers matter here. First, loops_scored_from on the hidden set is midnight IST at the start of the day 14 days before the data ends, so compute that cutoff exactly and keep a one-day margin, configurable. Please also switch eval/window_sim.py to the same midnight-IST rule (7 days for dev) so the window view matches how they score. Second, quoted_id is null everywhere, hidden set included, so nothing in candidates should rely on quotes. Leave the existing quote handling alone, it's harmless, but say so in a DECISIONS entry along with these answers.

Back to candidates: Requests to ME, commitments, deadlines and questions, with cue lists in English, Hinglish and romanised Bengali in the lexicon files. Skip forwards, bare media, and groups where ME is silent and never mentioned.

Measure candidate recall against the deduped dev key's source_msgs, and how many candidates we produce. I'd rather have high recall at a sensible volume, because the LLM filters next. Print the missed sources as ids + cue analysis, not the raw text

## Claude

I'll start by reading the project memory and the relevant plan sections.

- `Bash`: Read project memory and list repo files
- `Bash`: Read ai-logs index and exporter
- `Bash`: Read the plan
- `Bash`: Show plan headings and section 1.4
- `Bash`: Read judging, architecture and loops sections

Now the exporter's `--previous` logic, plus the existing window sim and eval code.

- `Bash`: Inspect exporter selection logic and session files
- `Bash`: Read eval helpers, config and data layout

The previous session is `e04ca088` (the circles session, S5). Exporting it as log 06.

- `Bash`: Read session picking and index-row code
- `Bash`: Export the circles session as log 06

Exported with only 1 redaction, so I'll read it and run my own leak scan against contact and chat names before trusting it.

- `Bash`: Leak-scan the exported log against dev names and messages

Loop titles flooded that with ordinary words; rerunning against person, chat and org names only.

- `Bash`: Rerun leak scan on names only

The body check read the wrong field (`text` instead of `body`). Fixing that, then checking the context of each name-token hit.

- `Bash`: Fix body scan and inspect name-token hit contexts
- `Bash`: Read log 06 text, scores and decisions

Log 06 is clean. Now I'll replace the exporter's TODO row with one in your voice, and check line endings the way last session did.

- `Bash`: Check index row and line endings
- `Bash`: Fix CRLF and write index row 06
- `Bash`: Use neutral wording in row 06

Log housekeeping done. Next I'm reading the code the candidate layer builds on.

- `Bash`: Read corpus and lexicon modules
- `Bash`: Read text, pipeline, handles and timeparse APIs

Now the dev facts this needs: the time range, where the deduped key's sources sit, and the dedup and window keys. Counts only.

- `Bash`: Summarise dev time range and key source stats
- `Bash`: Measure candidate pools and where key sources fall
- `Bash`: Read timeparse internals and test conventions

Writing the window module and config entries.

- `Bash`: Add window module and config

Dev's 7-day cutoff is now 30 Aug 00:00 IST, not 30 Aug 22:59. Switching window_sim to the same function:

- `Bash`: Switch window_sim to the midnight-IST rule

Updating `evaluate.py`, which still describes the old rule and formats days as float:

- `Bash`: Find days handling in evaluate.py
- `Bash`: Update evaluate.py for the midnight rule and rerun

Eval still runs. Now the cue lexicon, with every cue grouped by language:

- `Write`: coldstart/lexicons/loop_cues.json
- `Bash`: Restrict forward cues in the lexicon
- `Bash`: Verify the forward regexes survived intact

The `\b` got turned into a backspace character. Fixing it directly in the file:

- `Bash`: Fix the forward regex escapes

Regexes are fixed. Now the detector module:

- `Write`: coldstart/loops/candidates.py

Adding the config values and a lexicon validator, and tidying two imports:

- `Bash`: Wire config and validator, then measure recall
- `Bash`: Inspect missed sources with context (tool output only)
- `Bash`: Inspect missed sources with UTF-8 output
- `Bash`: Inspect missed sources with reconfigured stdout
- `Bash`: Check example key for birthday-wish loops
- `Bash`: Add time, money, occasion cues and validator categories

Now the code: turn inheritance, the new categories, an occasion path, and chat-level recall (the LLM reads whole chat windows, so a loop in a chat with any candidate is still reachable).

- `Read`: coldstart/loops/candidates.py
- `Bash`: Add turn cues and occasion switch to candidates

Now chat-level recall in `measure()`, and turn cues in the explanation:

- `Bash`: Add chat-level recall; measure with occasions off and on

Turn inheritance is costly: 330 candidates carry only a turn cue. Total volume goes from 692 to 1,077. I'm measuring the lexicon additions and a tighter turn rule separately:

- `Bash`: Compare turn-inheritance variants
- `Bash`: Set final switches and remeasure both views
- `Bash`: Force turn cues in explain; view test helpers
- `Write`: tests/test_loop_candidates.py
- `Bash`: Run the new loop tests

The test caught a real gap: ME's name only comes from ME's own messages. Checking whether the seed carries it:

- `Bash`: Check the seed for ME's name

No name in the seed, so in real data the name comes from ME's own messages. I'll fix the test to model that, with ME writing once elsewhere.

- `Edit`: tests/test_loop_candidates.py
- `Bash`: Run the full test suite

All 161 tests pass. Next the Python 3.9 check in docker, as in earlier sessions:

- `Bash`: Run tests and candidates on Python 3.9 in docker

Docker Desktop isn't running. Checking for a local Python 3.9 instead:

- `Bash`: List installed Pythons and check Docker Desktop

Docker Desktop is installed but stopped. I'm starting it in the background and will write up DECISIONS and SCORES while it boots.

- `Bash`: Start Docker Desktop and wait until it responds
- `Grep`: C:\Hackathons\Xpert Lab Challenge\xpert-cold-start-starter\cold-start\coldstart
- `Bash`: Append D6 and D7 to DECISIONS.md

Docker is up. First I'm verifying the "54/63 without occasions" figure I just wrote, since I hadn't measured that exact combination:

- `Bash`: Verify recall with occasions off and on

The numbers hold: 54/63 at 747 with occasions off, and 55/63 at 751 with them on. Now Python 3.9:

- `Bash`: Run tests, candidates and run.sh on Python 3.9

Same results on 3.9.25: 161 tests pass and the total is 20.4 / 56. Adding the SCORES row, then running the leak scan over every file I touched:

- `Bash`: Add SCORES row and leak-scan changed files
- `Bash`: Update project memory with S6 status
- `Bash`: Replace a dev-derived example with an invented one

I built the loop window and the candidate rules. On dev they find 55 of the 63 deduped key sources (0.873), and 62 of 63 (0.984) by chat, at 751 candidates. Nothing is committed yet; that's your call below.

## Log 06 (circles session)
- Exported as [06-circles.md](ai-logs/06-circles.md) and fixed its CRLF line endings.
- My leak scan found nothing: no person or chat names, and no 5-word overlap with any message.
- I drafted index row 06 in your voice. Rewrite it if it doesn't match how you remember the session.

## Window (plan 4.5 a)
- [window.py](coldstart/loops/window.py) computes the cutoff as 00:00 IST on the last message's IST date minus 14 days. Candidates start one day earlier.
- Both numbers are in config (`LOOP_SCORED_DAYS`, `LOOP_WINDOW_MARGIN_DAYS`).
- `eval/window_sim.py` and `evaluate.py` now call the same function with 7 days. Dev's win7 cutoff moved from 30 Aug 22:59 to 30 Aug 00:00 IST, which puts 47 of the 63 deduped loops in that window.

## Candidates (plan 4.5 b)
[candidates.py](coldstart/loops/candidates.py) keeps a message if all of these hold:
- It's in a 1:1 chat or two-person group, or a group where ME writes or is @-mentioned or named.
- In a group, it involves ME: ME wrote it, it addresses ME, or it's close to one of ME's messages.
- It isn't bare media, a forward, or only greetings and acks.
- It has a cue: request, commitment, deadline, question, date, clock time or money.

The cue lists are in [loop_cues.json](coldstart/lexicons/loop_cues.json), grouped by English, Hinglish and romanised Bengali. Nothing reads `quoted_id`.

| dev, deduped key | source found | source's chat has a candidate | candidates |
|---|---|---|---|
| Lexicon as first written | 50/63 | — | 692 |
| + clock times, money, "required", the "ill" typo for "I'll" | 54/63 | 62/63 | 747 |
| + birthday/anniversary wishes (final) | **55/63 (0.873)** | **62/63 (0.984)** | **751** (17% of window messages) |
| win7 view (final) | 40/47 (0.851) | 46/47 (0.979) | 519 |

**The lexicon additions came from looking at the misses.** Clock times, money and "required" are general cue types, but the dev misses told me to add them, so they're not untouched by dev. That's recorded in D7.

**The number that matters next is volume.** The LLM reads the whole window of every chat with a candidate, so chat-level recall is the real ceiling. But those chats hold 2,852 of dev's 4,502 messages, so S7's chunking has to cut that down.

## The 8 misses
| id | where | why it's missed |
|---|---|---|
| M01950 | 1:1 | 2 words, no cue; the cue sits in the turn's other message |
| M04423 | 1:1 | 4 words, no cue; the cue sits in the turn's other message |
| M02228 | 1:1 | emotional follow-up, no cue anywhere in its turn |
| M02931 | 1:1 | bare photo |
| M01693 | group, near ME | 8 words, no cue (a sports result) |
| M02856 | group, near ME | second birthday wish of the day; the first one is a candidate |
| M03284 | group | second birthday wish; only a date cue, and not near ME |
| M04068 | silent group | a birthday wish; skipped by your silent-group rule |

Seven of the 8 sit in chats the LLM will still read. M04068 is the only loop that can't be reached at all.

## Decisions (D6, D7 in DECISIONS.md)
- **D6:** the organiser answers. It also records that the quote code stays as harmless dead code. One effect: on the hidden set, D4's direct ties come from 1:1 chats and @mentions only.
- **D7, turn cues are off.** Borrowing cues from a message's own turn would catch the two short 1:1 misses but cost 140–330 extra candidates. Those chats are already sent, so it isn't worth it.
- **D7, occasions are on.** The first birthday or anniversary wish of the day becomes a candidate. The dev key has 6 "wish X" loops, but the hand-labelled public example has none. Whether to output them is a precision call for S7; as a hint it costs 4 candidates and no extra chats.
- **One cue to know about:** a common Hinglish request word in the list is also a dev first name. I kept it because it's general vocabulary, but it fired once on a birthday wish.

## Checks
- 161 tests pass on Python 3.14 and on 3.9.25 in docker. I started Docker Desktop for that. On 3.9 `run.sh` works and `check.py` still gives 20.4 / 56, with no score change because loops aren't wired into the output yet.
- I replaced one example phrase in a docstring and a test that came from a dev message. It was 2 words, too short for the 5-word scan to catch.

Shall I commit as two commits like last time, one for the log 06 export and index row and one for the window and candidates with D6/D7 and the SCORES row?

## User

Good. Yes, commit as two commits, and I'll push.

Two notes for next session so they're on record: I'd rather not output birthday-wish loops by default. The dev key's ones come from their automated system, the hand-labelled example has none, and the hidden key is hand-labelled. So keep them as candidates but put the output behind a flag. And since I'm on free models, the limit is requests, not tokens, so S7 should pack candidates into fewer, bigger chunks, centred on the candidates rather than whole chats. The 8 misses are fine as they are.

## Claude

- `Bash`: Check commit style and plan anchors

I'll put both notes into plan 4.5 so they're committed with the candidates, and in memory.

- `Bash`: Record the two S7 notes in plan 4.5
- `Bash`: Make the two commits

Both commits are made and the tree is clean. The CRLF warnings are harmless: `.gitattributes` stores those files with LF. Updating memory:

- `Bash`: Record commits and S7 notes in memory

I've made both commits and the working tree is clean, so it's ready for you to push:

- **`a405418`** adds the log 06 export and its index row.
- **`83dc4f7`** adds the window and candidates, with D6/D7, the SCORES row, the tests and your two notes.

I put both notes in plan 4.5, so they're committed with the code that leads into S7:
- **4.5 c (chunking):** S7 packs candidates into fewer, bigger chunks centred on the candidates, a few messages either side and several chats per request. It doesn't send whole chats, because free models limit requests, not tokens. The plan entry gives the dev size: whole candidate chats would be about 2,850 of [redacted] messages.
- **4.5 d (extraction):** birthday and anniversary wishes stay candidates but aren't output as loops by default. That goes behind a separate flag, off by default, because the dev key's wish loops come from the organisers' automated system and the hidden key is hand-labelled.

I also saved both notes to memory, along with your decision to leave the 8 misses alone, so the next session picks them up.
