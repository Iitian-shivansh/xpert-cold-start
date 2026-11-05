# 09: loop-rules

- Session: `bd41b1de-eabd-476e-b649-97b8954cb12c`
- Time: 2026-11-04T19:35:50.010Z to 2026-11-04T20:20:47.544Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

First export the last session into ai-logs like before.

The LLM output needs a deterministic layer (plan/plan.md 4.5 e): validate ids, chat, ordering and owner; parse due dates with our timeparse, not the model's; dedupe (same source, or same chat + owner + similar title within 48 h); and the source choice rule (request when someone else asked, commitment when ME volunteered). Check that rule against the dev key and tell me which variant matches more.

Then give me a false-positive / false-negative breakdown by category (wrong source picked, duplicate, not a real loop, missed multi-message ask, etc.) with counts.

Precision is the problem right now (273 predicted vs 63 in the key, P 0.14). Last session found half the false positives have an owner other than ME and 134 sit in chats with no key loop at all, so start the breakdown there. Do as much as you can as rules on the cached replies first (those cost 0 requests) and show me the score after each rule. Only then change the prompt (loops-v2) and chunks, and fix chars-per-token to ~2.5 in the same run. Also measure how many candidates ME-silent family groups would add (D8 note 3) so we can decide on that.

Free quota is 50 requests a day and a full dev run is ~10, so plan for at most 2 full runs and check --key-info before each. Use --loop-chats subsets to try prompt [redacted].

## Claude

I'll start by loading the project memory and looking at how previous sessions were exported.

- `Bash`: Read project memory and repo layout

Log 08 should be the S7 session (6af79293). Let me check the exporter and how log 07 was produced.

- `Bash`: Inspect log index and exporter
- `Bash`: Export session 08 to ai-logs
- `Bash`: Review exported log 08 warnings and index row

Warnings are just my own counts and ordinary words. Let me check where the 9 redactions landed and skim the session's end for the index row.

- `Bash`: Show redaction contexts and session ending

Log looks fine (the 9 redactions are over-redactions of token counts like "~[redacted]", harmless). I'll fill the README row now, then move to S8.

- `Bash`: Fill log 08 row and read plan 4.5, D8, scores

Now the code I'll be changing: extraction, chunks, config, prompt, and how the eval matches loops.

- `Bash`: Read extract.py and config.py
- `Bash`: Read evaluate.py and pipeline

Next: the prompt, chunks, cache keying, and the key's loop shape.

- `Bash`: Read prompt head and cache keying
- `Bash`: Inspect key loop format and dedupe logic

Key loops can carry several `source_msgs`; a prediction matches if its source is any of them. Let me read the client's cache path, chunks, and the candidate scope rules.

- `Bash`: Read client constructor and cache logic
- `Bash`: Read chunks.py and candidate scope code
- `Bash`: Check env var names, quota, cache entries
- `Bash`: Read client init and call path
- `Bash`: Add cache-only mode to LLM client

Now an exploration script (scratch, not committed) that replays v1 from cache with 0 requests and tags every prediction with features against the dedup key.

- `Write`: explore.py
- `Bash`: Replay v1 replies from cache

Reproduced all 273 loops from cache, 0 requests. Now a first crosstab of the FPs.

- `Write`: xtab.py
- `Bash`: Crosstab v1 false positives

Two findings already: the key's 12 non-ME loops all have `owner: null` (ME waiting on someone), and C10 alone holds 32 key loops and 64 FPs. Let me confirm what the scorer actually compares.

- `Bash`: Check scoring of loops and owner usage
- `Bash`: Read loop scoring and example key owners
- `Bash`: Break down owner-not-ME loops
- `Bash`: View chat C10 with key and predictions
- `Bash`: Dump C10 keyed and predicted lines
- `Bash`: List FPs in chats with no key loop
- `Bash`: Read candidate cue functions and lexicon keys

Now the source-choice check against the key. For each key loop I'll find whether it's an ask that ME accepted, ME answering an ask, or ME volunteering, and which side the key picked.

- `Bash`: Read candidate assessment code
- `Write`: srcchoice.py
- `Bash`: Measure key's source choice pattern
- `Bash`: Check APIs and Meera group types
- `Bash`: Check GroupType fields and Meera group typing
- `Bash`: Inspect corpus fields and text helpers

Writing the rule module:

- `Write`: coldstart/loops/verify.py

Config switches and wiring into extract.run (the old duplicate-source step moves into `dedupe`):

- `Bash`: Add rule config and wire rules into extraction
- `Bash`: Ground due_text in the chat before parsing
- `Bash`: Read chat_scope, find, eval common
- `Bash`: Add switchable ME-silent family group scope

Pass the group types through `extract.plan` so the switch works end to end, then write the lab:

- `Bash`: Pass group types through plan and CLI
- `Write`: eval/loops_lab.py
- `Bash`: Run lab on cached v1 replies
- `Bash`: Inspect near-miss FNs and repeat FPs
- `Bash`: Check turn positions of TPs and example sources
- `Bash`: Score candidate rule [redacted] on cached loops
- `Bash`: Add marked-source rule and re-run lab

The heredoc tripped over the quoting, so I'll put the patch in a scratch file instead.

- `Write`: patch_d.py
- `Bash`: Apply patch and re-run lab
- `Bash`: Read rest of v1 prompt
- `Bash`: Group sizes of dropped other-owner loops
- `Read`: coldstart/loops/verify.py
- `Edit`: coldstart/loops/verify.py
- `Edit`: coldstart/loops/verify.py
- `Edit`: coldstart/config.py

Now the Meera generalisation check in the lab:

- `Edit`: eval/loops_lab.py
- `Bash`: Re-run lab with size-limited rule and example check
- `Bash`: Locate ask/acceptance helpers
- `Bash`: Tighten source choice and re-run lab
- `Bash`: Find duplicate example check call
- `Read`: eval/loops_lab.py
- `Bash`: Add chunk settings, group-type header, lab flags
- `Bash`: Check the header line and config state

My pattern missed a `+ "\n"`. The config part already applied, so I'll fix the pattern and drop the config step from the patch.

- `Bash`: Fix patch pattern and apply

Escaping through two layers keeps biting, so I'll make the chunks.py edits directly with Edit and run the rest of the patch afterwards.

- `Edit`: coldstart/loops/chunks.py
- `Bash`: Apply remaining patch and replay v1 with old chunks

v1 still replays exactly with `--v1-chunks`. Now the dry run with the new chunk settings, to check the request count before spending anything:

- `Bash`: Dry-run new chunk sizes; compare real token usage
- `Bash`: Locate prompt header lines
- `Write`: make_v2.py
- `Bash`: Generate v2 prompt and check example headers

Example headers render the same way the prompt shows them. Now `loop_conf` parsing and the threshold rule (off until tuned on the cached v2 replies):

- `Bash`: Add loop_conf threshold rule and run tests

All 193 tests still pass. Now choosing a subset for trying v2: FP-heavy chats with no key loop, plus chats that do have key loops, sized to fit about 2 requests.

- `Bash`: Dry-run subset chunk counts

The second set fits one request: 6 FP-heavy chats with no key loops and 8 chats that have key loops. Here is v1's baseline on exactly these chats, from cache (rules applied):

- `Bash`: Score v1 on subset; check quota

On these 14 chats, v1 with the rules gives 54 loops and 6 of 14 matched (P 0.11). 23 requests are left, so I'll spend 1 on the v2 subset:

- `Bash`: Run v2 on the one-request subset
- `Bash`: Sweep loop_conf on cached v2 subset
- `Read`: coldstart/loops/verify.py
- `Edit`: coldstart/loops/verify.py
- `Bash`: Measure burst-merge variants on v1 full and v2 subset
- `Bash`: Check quota and run full v2 dev evaluation
- `Bash`: Lab on cached full v2 replies
- `Bash`: Inspect v2 merges and silent-family candidates
- `Bash`: Locate title helpers
- `Bash`: Require two shared title words; re-measure v1 and v2
- `Bash`: Read existing loop extract tests
- `Bash`: See synthetic corpus helpers in tests
- `Bash`: See how synthetic corpora are built

Writing the tests with synthetic data (invented names only), plus a regression test that every hand-labelled Meera loop survives the rules:

- `Write`: tests/test_loop_verify.py
- `Bash`: Run the new verify tests

The grounding works, but timeparse doesn't parse "this week". I'll swap the test to "tomorrow", which is in the example chat and does parse:

- `Bash`: Fix due test and run full suite

All 217 tests pass. Re-running the full evaluation from cache (0 requests) so the recorded scores include the dedupe fix:

- `Bash`: Final cached evaluation and quota check
- `Bash`: Read SCORES header and decision list

SCORES needs the raw-key total for the rules-only rows, so I'll add the raw key as a third lab view and pull each row's numbers:

- `Bash`: Get raw/dedup/win7 numbers per step

Now the SCORES rows and D9:

- `Bash`: Append session 09 rows to SCORES
- `Bash`: Write decision D9

Adding the result under plan 4.5 e, then the leak scan on new and changed files (dev names, chat names, 5-word message fragments), as with previous sessions:

- `Bash`: Record plan result and leak-scan changed files

Single-token hits are ordinary words, and they're spread over files that were already committed (plan.md even cites the challenge's own "[redacted]" from check.py). The 4 real hits are what matter:

- `Bash`: Show name and fragment hits
- `Bash`: Update project memory

One last cheap re-run, so the breakdown I report matches the final rules exactly:

- `Bash`: Final FP/FN breakdown for v2 with rules

Dev is now at **29.0 / 56** on both the dedup key and the 7-day window view (from 28.0). Loops F1 went from 0.23 to 0.30: precision 0.14 → 0.20, recall unchanged at 0.60, closed-right unchanged at 0.32. Nothing is committed yet. All 217 tests pass, and the leak scan of the changed files is clean.

**Log 08** is exported as [08-llm-loop-extraction.md](ai-logs/08-llm-loop-extraction.md). I filled in its README row in your voice; the export warnings were only my own token counts.

**Rules on the cached v1 replies (0 requests).** The new [loops_lab.py](eval/loops_lab.py) replays the cache through a client that cannot send a request. It also runs Meera's hand-labelled loops through every rule, and a rule that drops or moves one of them doesn't ship.

| step (v1 replies) | loops | matched | P | dedup | 7-day |
|---|---|---|---|---|---|
| S7 baseline | 273 | 38 | 0.14 | 28.02 | 27.53 |
| + drop others' loops in non-family groups of 5+ | 251 | 38 | 0.15 | 28.24 | 27.76 |
| + source choice "request" | 251 | 38 | 0.15 | 28.24 | 27.76 |
| + dedupe (same task, 48 h) | 243 | 38 | 0.16 | 28.33 | 27.89 |

The rules alone only add about +0.3. The Meera check caught three dev-winning rules that contradict the hand-labelled key, so I narrowed them or switched them off:
- **Owner rule:** dropping others' loops in *every* non-family group scored higher (28.79 with the rest), but Meera labels a colleague's promise in a 3-person team group. So it now applies only to groups of 5 or more.
- **"Source must be a candidate line":** 11 FPs removed, 0 matches lost on dev, but Meera has an implicit ask with no cue word. Off.
- **"Drop ME's asks to others":** higher dev precision but a lower total, and Meera labels exactly that case. Off.

**Source choice: the "request" variant matches the key better.** Where someone asked and ME replied, the key picked the ask 31 times and ME's reply 8 times (6 to 2 on clear ask-then-accept pairs). The "commitment" variant loses 2–3 matches. The model already picks the ask, so the rule moves nothing on dev and acts as a guard.

**v2 prompt and chunks (one full run).** Tokens are now estimated at 2.5 chars per token (from 3.2); the estimate lands within ~3% of what the API reported. Chunks went from 7,000 to [redacted] estimated tokens, so a dev run is still 10 requests. Group types now appear in chat headers. On its own, before any rule, v2 cuts the model's loops from 273 to 205 with the same 38 matches. The model's new confidence score was useless as a filter: it rates almost everything 0.8 or higher.

**False positives: 155 of 193.**

| | chat has key loops | chat has none |
|---|---|---|
| owner ME | 46 | 51 |
| owner someone else, 1:1 | 17 | 28 |
| owner someone else, group | 2 | 11 |

By category:
- 42: ME's loop in a chat with no key loop
- 27: ME's loop, unlabelled, in a chat that has key loops
- 27: ME's own ask or instruction to the other person
- 14: the other person's own promise or update
- 13: another task right next to a found key loop
- 11: someone else's task in a group
- 9: an ask to ME settled within the hour (chat has no key loop)
- 9: wrong source picked
- 3: ME's loop settled within the hour, unlabelled

There are no true duplicates left. Most of what remains looks like real loops the automated dev key just doesn't label, so pushing the prompt further toward it risks fitting dev rather than the hand-labelled hidden key.

**False negatives: 25.**
- 9: wrong source picked (the model's loop is within 4 messages)
- 7: candidate shown, but the model gave nothing near it
- 4: never shown to the model
- 3: multi-message ask where the model picked another line of the same message burst
- 2: shown but not marked as a candidate

No rule can fix the multi-message cases: the key picks the first, middle or last line of a burst about equally often.

**ME-silent family groups:** including them adds 10 candidates from 5 groups, about 2.2k tokens and 0 extra requests at the new chunk size. Dev gains nothing, because its one key loop in such a group has no cue word. All 3 of Meera's family-group loop sources become candidates. It's behind a switch (`LOOP_SILENT_FAMILY_GROUPS`), currently off. I'd turn it on: it costs nothing, and the hand-labelled example has loops there.

**Quota:** this session used 11 requests (1 subset, 1 full run), leaving 12 today. I held back the second full run. Turning the switch on changes the chunks, so it would need a full run when the quota resets.

Decisions are in D9, with score rows in SCORES.md and a result note in plan 4.5 e. Two questions:
1. Should I turn the family-group switch on?
2. Shall I commit as two commits like last time (log 08 export, then S8) and push?

## User

yes turn the family-group switch on, it costs nothing and meera has loops there. do the full run now (we have 12 left, it needs ~10) so tomorrow starts with a fresh quota and a warm cache. add the new score to SCORES and D9, then commit as two commits like last time and push.

also good call on checking every rule against meera before keeping it — keep doing that for status and help next.

## Claude

I'll turn the switch on, check the quota and request count, then run.

- `Bash`: Turn switch on, run tests, dry-run, check quota

10 requests, 12 left. The first five chunks have the same sizes as before, so they may come from the cache. Running:

- `Bash`: Full v2 run with family groups on
- `Bash`: Compare statuses before and after the switch
- `Bash`: Count loops from silent family groups; lab check
- `Bash`: Record run in SCORES, D9, and memory

Now the two commits, matching last time's style. I'll check nothing generated (cache, reports, usage log) gets staged:

- `Bash`: Check working tree before committing

Only intended files are listed (generated files are already ignored). Committing and pushing:

- `Bash`: Make the two commits and push

The family-group switch is on and the full run is done: dev is **28.7 / 56** (28.6 on the 7-day view), down from 29.0. I recorded the result in SCORES and D9, and both commits are pushed (`420445a..f21e446`).

**Why it went down:**
- **The family groups themselves:** they add 3 loops on dev, and all 3 are false positives, because the dev key has no loops in those groups. That costs about 0.1.
- **The rest is noise:** adding the family-group lines changed 4 of the 10 chunks, and the model answered them a bit differently this time. It found 3 key loops it had missed before but lost 2, one of which had its open status right. That loss is what moved closed-right from 0.32 to 0.30.
- **What this means for comparisons:** a single dev run moves about ±0.3 from re-packing alone, so smaller differences between runs are noise. I put that in D9.

Overall: 202 loops predicted, 39 of 63 matched (precision 0.19, recall 0.62, F1 0.29). All 217 tests pass, and every Meera loop still survives every rule.

**Quota:** the run used only 4 requests, because the 6 unchanged chunks came from the cache. 9 are left today. The cache now holds every reply for this prompt and these chunks, so re-scoring after status or help changes costs 0 requests.

**Commits:**
- `57a273e`: the log 08 export and its README row.
- `f21e446`: the S8 code, tests, prompt `loops-v2`, plan note, D9 and the SCORES rows.

I saved the Meera check as a standing rule in memory: for status and help next, every policy gets the dev score and the Meera check side by side, and it isn't kept if it contradicts a hand-labelled loop.
