# 15: model-bakeoff

- Session: `9f58d160-60c9-4ed0-9409-8eb8889b0c8c`
- Time: 2026-11-07T19:37:28.247Z to 2026-11-08T05:03:34.772Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

First export the last session into ai-logs like before.

S14 cost and model bake-off (D11). First a cost pass from usage.jsonl: tokens by stage (loop chunks vs the goals request), and any waste like prompt length, chunk overlap, or chats that never produce loops. Show it before changing anything.

Then compare 2–3 OpenRouter models that have a :free variant (free ids only, I'm not paying). Nemotron is the baseline (cached). For each: loops found/closed, goals F1 on my silver goals and on Meera, runtime per chunk and of the single goals request, rate-limit hits, whether json_object works, and the reasoning setting it needs. Budget: one full dev run is ~10 loop chunks + 1 goals + Meera ~3, so plan for at most 3 models today and check --key-info first.

For the chosen model, set its reasoning entry in LLM_REASONING_BY_MODEL, set LLM_TIMEOUT_S to ≥ 1.5× its slowest call (including the goals request at 6-week size), and re-run eval/runtime_sim.py with its timings.

Then lay out the choice between naming the :free id and the paid id of the same model for scoring: the cost score vs. the risk of a rate-limited single run. Get current prices from OpenRouter. I'll choose. I want the cheapest model within ~1 point of the best. Put the comparison table in SCORES.md and the decision in DECISIONS.md.

## Claude

I'll start by loading project memory and the repo layout.

- `Bash`: Read memory files and list project layout

Last session was S11 goals (152f35b1) → log 13. Checking how the exporter and index were used before.

- `Bash`: Inspect log exporter and ai-logs index
- `Bash`: Check excluded sessions and recent transcripts

There's a session 39ed30f6 newer than S11 (152f35b1). Checking what it is before picking.

- `Bash`: Peek at first prompts of two recent sessions
- `Bash`: Show first user prompts of the two sessions
- `Bash`: Inspect structure of session 39ed30f6

Session 39ed30f6 (7 Nov evening) also works on goals. Reading its opening prompt to see whether it's the S11 build continuation.

- `Bash`: Print user prompts from both sessions
- `Bash`: Print user prompts with UTF-8 output
- `Bash`: Check exporter arguments and numbering
- `Bash`: Export both S11 sessions as logs 13 and 14

Both exported. The warnings are my own size estimates and common words. Now my usual independent leak scan (5-word fragments + names) over the two new logs.

- `Bash`: List tools, eval scripts and data layout
- `Bash`: Scan new logs for 5-word data fragments and names

Clean ("home" is the Home org/area word). A quick look at the redacted spots in log 14 and its tail:

- `Bash`: Show redaction spots and tail of log 14

Token counts got over-redacted (they coincide with data numbers) — harmless, same as before. Now the index rows; reading log 13's prompt and closing reply so the rows are accurate.

- `Bash`: Read prompts and summaries of logs 13 and 14
- `Bash`: Show appended index rows
- `Bash`: Fill index rows 13 and 14 and leak-scan README
- `Bash`: Commit exported logs 13-14 and index rows

Logs committed locally (5fbddcb). Now the S14 cost pass — first the usage log and the client/config.

- `Bash`: Inspect usage log and LLM config
- `Bash`: Read LLM/loop config and cache settings

Usage has 47 real calls across sessions. To split tokens by stage and find waste I need the chunk builder and prompt layout.

- `Bash`: List module sizes and function signatures
- `Bash`: Read chunk builder and loop extract run code

Now how the cache stores replies (so the cost pass can use the current dev run's exact tokens, not just history):

- `Bash`: Read cache code and a sample cache entry

I'll need the cost scoring rule from the starter README to judge what waste matters.

- `Bash`: Find cost scoring rules in README and plan
- `Bash`: Read cost plan section and check.py cost logic
- `Bash`: Read starter README cost section and llm.py

Now the goals request builder and how loops_lab replays the cache, so the cost pass can reuse them.

- `Bash`: Read goals plan/run and loops_lab replay code
- `Bash`: Read loops_lab replay and keys structure
- `Bash`: Read loop verify output and synth layout

I have what I need. Writing `eval/cost_pass.py`: cache-only replay of the current dev run (0 requests), tokens by stage, and the waste checks you listed.

- `Write`: eval/cost_pass.py
- `Edit`: eval/cost_pass.py
- `Bash`: Run the cost pass on dev from cache
- `Bash`: Inspect chats in the low-yield chunks
- `Bash`: Measure feed-chat skip on dev, Meera and synth
- `Bash`: Count current output loops in feed chats
- `Bash`: Score current output with and without feed-chat loops
- `Bash`: Check reply fields used downstream and key quota

The key isn't in this shell's environment. Checking how earlier sessions loaded it:

- `Bash`: Look for env file and how key was loaded
- `Bash`: List env var names in .env without values
- `Bash`: Check OpenRouter key quota and limits
- `Bash`: List free OpenRouter models with paid twin prices

Before I stop, a short memory note so the pause point is recorded.

- `Bash`: Record S14 progress in project memory

I've exported the logs and finished the cost pass. As you asked, I haven't changed anything yet: one decision decides how the bake-off's requests get spent.

## Log export
S11 ran across two chats, and neither had been exported, so I exported both:
- **Log 13:** [13-goal-labels.md](ai-logs/13-goal-labels.md) (`152f35b1`), the silver-goal tooling.
- **Log 14:** [14-goals.md](ai-logs/14-goals.md) (`39ed30f6`), the goals build.

Both index rows are filled in your voice. My 5-word and name leak scan found nothing. The only redactions are a few token counts that happen to match numbers in the data. They're committed locally as `5fbddcb` and not pushed yet.

## Cost pass
This comes from the new [eval/cost_pass.py](eval/cost_pass.py), which replays the current dev run from the cache and used 0 requests.

| stage | prompt tok | completion tok | slowest call |
|---|---|---|---|
| loop chunks (10 requests) | 115,188 (91%) | 24,169 (96%) | 91 s |
| goals (1 request) | 11,810 (9%) | 900 | 2 s |
| **total, dev (4,502 msgs)** | **127k** (28k per [redacted] msgs) | **[redacted]** | |
| 6-week set, planned | ~211k (15 chunks) | ~[redacted] | |

Where the loop tokens go:
- **The biggest waste is 1:1 chats where I never write.** C05 is a vendor chat where ME has 0 of 223 messages. It produces 48 candidates and fills most of chunks 00–02, and the model finds 0 loops in all three. Goals already has a rule for this kind of chat: at least 20 messages, ME at most 5%. Applied to loops, that rule flags 4 chats (C05, C08, C27, C33):
  - none of them has a loop in the key, and our output has none either;
  - dev drops from 10 to 7 chunks and transcript tokens fall 38%;
  - the 6-week set drops from 15 to 9 chunks.
  - **Meera check:** it can't confirm or reject the rule, because the example has no such chat.
  - **Risk:** a vendor who keeps chasing an unpaid bill in 20+ messages while I never answer. That case would be lost.
- **Instructions plus the Meera example** are 3.6k tokens per request, 32% of loop prompt tokens. Fewer chunks cut this directly. I'd leave the few-shot alone.
- **Small items:** overlap is 16 lines (~1.7k tokens), headers are ~5.7k, and context from before the window is 0. None are worth touching.
- **Completion** is [redacted] tokens. The model returns about 218 raw loops against roughly 60 in the key. On a paid model, completion is about 44% of the dollar cost. `loop_conf` is requested but never used (~[redacted] tokens), so it can go in the next prompt version.
- **Goals** are only 9% of tokens, so there's nothing to cut there.

## Bake-off setup
- **Quota:** 45 of 50 free requests left today (`--key-info`).
- **`:free` models with a paid twin, current prices per M tokens in/out:**

| model | price in / out | json_object |
|---|---|---|
| Nemotron 3 Ultra (baseline) | $0.60 / $2.40, the most expensive | not listed |
| nemotron-3.5-lightning | $0.07 / $0.20 | not listed |
| nemotron-3.5-super-vl | $0.15 / $0.50 | listed |
| gemma-4-26b-a4b-it | $0.068 / $0.225 | listed |
| gemma-4-31b-it | $0.20 / $0.40 | listed (rate-limited upstream all of S7) |

  The Liquid models (1.7B and 2.6B) are too small for Hinglish.
- **Baseline cost:** at Ultra's paid price the current dev run is about $0.14, or $0.03 per [redacted] messages.

**Decision 1, the feed-chat skip:** I recommend applying it before the bake-off, so every model is compared on the chunking we'd actually ship:
- **With it:** about 7 requests to re-run the Nemotron baseline (its Meera chunk is still cached), then 3 models × ~11 = 33. That's ~40 of 45.
- **Without it:** the baseline stays cached at 0, and 3 models × ~14 = 42, but we'd be comparing on chunking we wouldn't ship.

**Decision 2, the models:** I'd compare nemotron-3.5-lightning, nemotron-3.5-super-vl and gemma-4-26b-a4b.

Should I go ahead with the skip and those three models?

`eval/cost_pass.py` is uncommitted.

## User

go ahead, with one change: don't skip the ME-silent 1:1 chats entirely — a vendor chasing me for a payment I never answered is exactly the open loop a human labeller would mark, and neither dev nor meera can test it. instead cap them: keep at most the last 5 candidates per such chat that have a money/deadline/direct-ask cue. show me the chunk count and tokens with that version.

also drop loop_conf from the prompt in the same change (loops-v3), since the baseline needs a fresh run anyway.

models: lightning, super-vl, gemma-4-26b — in that order (cheapest first), checking --key-info between them, and stop if the quota gets tight rather than half-running one. if a model gets upstream 429s, note it and move on; that counts against it for a single scored run.

push the log commits with this work when you commit.

## Claude

Starting with the candidate code, to see which cue tags each candidate carries.

- `Bash`: Read loop candidate code and cue categories

Cue categories map directly: money → `money`, deadline → `deadline`, direct ask → `request`. Reading `find()` to add the cap there:

- `Bash`: Read find() and downstream scope uses

I'll put the cap in `find()`, with its settings in config. Capped chats keep scope `direct`, so nothing downstream changes.

- `Bash`: Add ME-silent 1:1 candidate cap and config

Now the comparison you asked for: no cap, skipping outright, and the cap at 5, on dev, Meera and the 6-week set. Planner only, 0 requests.

- `Bash`: Compare chunk counts for no cap, skip and cap

The cap costs dev 1 chunk over skipping outright (8 vs 7). On the 6-week set it costs no extra chunk (9 either way, down from 15). Now loops-v3, dropping `loop_conf` from the prompt:

- `Bash`: Find loop_conf mentions in prompt and tests
- `Bash`: Read prompt header and field list
- `Bash`: Make prompt loops-v3 without loop_conf; tidy config comments

Adding a test for the cap. First, how the existing candidate tests build a corpus:

- `Bash`: Read loop candidate tests structure
- `Bash`: Read test helpers found() and a filter test
- `Bash`: Add cap tests and run the full suite

The test's "noise" lines carry deadline cues themselves ("this week", "tomorrow"). I'll swap in question-only and time-only lines:

- `Bash`: Fix test noise lines, rerun tests, check cue mix

264 tests pass. Before spending requests, checking how evaluate runs dev and Meera, and where it reports timings and rate limits:

- `Bash`: Read evaluate.py options and how Meera was run
- `Bash`: Run Nemotron Ultra baseline on dev

The run has passed 10 minutes, much slower than the 6 November run. I'll check usage.jsonl to see which calls have finished.

- `Bash`: Show new usage rows from this run
- `Bash`: Read baseline run output and usage rows

Only 2 of 8 chunks came back (27 loops, F1 0.02), so this run didn't complete. Reading the error lines:

- `Bash`: Extract LLM error and retry lines from run log
- `Bash`: Show start of baseline run output

My `tail -45` cut off the pipeline's own log lines. summary.json should have the LLM report:

- `Bash`: Read LLM report fields from summary.json
- `Bash`: Check quota and client deadline handling

Quota went 5 → 12, so 7 requests counted and only 2 came back. Reading the client's timeout and retry path:

- `Bash`: Read client error handling, map and request code
- `Bash`: Check endpoint status and uptime for candidate models

Those are the paid endpoints, and they're all healthy. Now the `:free` endpoints:

- `Bash`: Check free endpoint status for candidate models
- `Bash`: Reproduce failure on one uncached Nemotron chunk

While that runs, I'll read how the pipeline creates clients and threads, in case the 49 min comes from there:

- `Bash`: Find client and thread setup in pipeline
- `Bash`: Check how from_env sets client start time
- `Bash`: Read client start and deadline init

Waiting for the one-chunk diagnostic to finish.

- `ToolSearch`
- `Monitor`: retries and errors in the one-chunk Nemotron diagnostic

I'm watching the one-chunk Nemotron diagnostic for retry and error lines. I'll continue when it reports.

The diagnostic started with the expected settings: reasoning off from config, 5 workers, 1200 s deadline. Waiting for the chunk result.

- `Bash`: Read diagnostic run result
- `PowerShell`: Look for sleep or network events in last 2 hours
- `PowerShell`: Check battery and start a keep-awake helper
- `Bash`: Re-run Nemotron Ultra baseline on dev with full log
- `Monitor`: retries, failures and the request summary in the Ultra dev run

While that runs, I'm looking at what summary.json holds, to build the bake-off table from it:

- `Bash`: Inspect summary scores and SCORES.md format
- `Bash`: Write bake-off row summariser in scratchpad

I've written a scratch summariser for the bake-off rows. Waiting for the Ultra dev run.

- `Bash`: Read Ultra dev run result and summary row
- `Bash`: Compare loops in ME-silent chats and misses
- `Bash`: Run Ultra on the Meera example
- `Bash`: Check free request quota

32 left. A full Lightning run is about 11 requests. I'll probe on Meera first (2 requests) with reasoning off, the setting its sibling needs, to catch empty or invalid replies cheaply.

- `Bash`: Probe Nemotron Lightning on Meera, reasoning off
- `Bash`: Run Nemotron Lightning on dev
- `Monitor`: retries, failures and request summary in the Lightning dev run

Lightning dev run is going. Waiting for it.

Lightning sent one invalid JSON reply on chunk04, and the client is retrying once. I'm counting that as a strike against Lightning's JSON reliability, since its endpoint doesn't list `json_object`. Waiting for the rest.

A second invalid-JSON reply, on chunk02 this time, at almost the same position (~4.3k characters in). That looks systematic, not random noise. Waiting for the run to finish.

A third failure: chunk03 hit the 8,000-token completion cap (`finish=length`, 21k characters of output), so Lightning over-generates. Still waiting for the summary.

That's four invalid first replies out of 8 chunks. Each retry costs a request, so I'll check the quota once this run ends, before deciding on the next model.

Five of 8 chunks have now needed a retry: three were malformed JSON, two were cut off at the token cap. Waiting for the final count.

Lightning is out: 5 of 8 chunks failed even after the retry, all on malformed JSON, across 14 requests. In a single scored run that would lose most of the loops. Waiting for the process to exit, then I'll check quota.

- `Bash`: Read Lightning dev summary and check quota
- `Bash`: Run Nemotron Super-VL on dev
- `Monitor`: retries, failures and request summary in the Super-VL dev run

While Super-VL runs, the paid-price arithmetic for Ultra from today's real tokens. Dev: 100.8k prompt + 25.5k completion at $0.60/$2.40 per M comes to **$0.122 per dev run, $0.027 per [redacted] messages**. The 6-week projection with the cap is ~124k prompt + ~29k completion, about **$0.14 per run, $0.011 per [redacted] messages**. I'll finish the table once Super-VL is in.

Super-VL ran clean: 8/8 chunks plus goals, 9 requests, no retries or 429s. Waiting for the scores.

- `Bash`: Read Super-VL dev summary and check quota
- `Bash`: Run Super-VL on the Meera example
- `Bash`: Read runtime_sim usage and options

runtime_sim pools every model's call times, so I'll add a `--model` filter and simulate on Super-VL's timings only:

- `Bash`: Find call_times usage in runtime_sim main
- `Bash`: Add model filter and simulate Super-VL runtimes
- `Bash`: Find model id references in code and docs
- `Bash`: Set Super-VL reasoning entry, timeout and eval defaults
- `Bash`: Cached re-run, cost pass on Super-VL, and tests
- `Agent`: Fetch OpenRouter free-tier limits
- `Bash`: Read DECISIONS and SCORES tail formats

Pulling every number for the rows from the three summaries, so nothing is typed by hand:

- `Bash`: Compute SCORES row values for each model

Writing the SCORES rows: the log-15 changes, a bake-off comparison table, and the goals row renumbered 13 → 14 to match the logs as exported.

- `Bash`: Add log-15 rows and bake-off table to SCORES.md

Now D14 in DECISIONS.md. The free-vs-paid choice is marked open for you:

- `Bash`: Write D14 decision entry

Final checks before committing: tests, a leak scan of every changed or new file, and the diff summary.

- `Bash`: Run tests, leak-scan changed files, show diff stat

The one 5-word hit is the prompt's existing generic phrase "at the end of the transcript", so it isn't a leak. Committing, pushing both commits, and stopping the keep-awake helper:

- `Bash`: Commit S14, push both commits, stop keep-awake
- `Bash`: Update project memory with S14 results

S14 is done: **Nemotron 3.5 Super-VL** is the chosen model, with its reasoning setting and a 120 s call timeout in config. Only two of the three models got a full run: Gemma-4-26b didn't, because the free quota ran short. Everything is committed and pushed (`5fbddcb` for logs 13–14, `5117098` for S14), and the 264 tests pass.

**The cap and loops-v3.** ME-silent 1:1 chats now keep only their last 5 candidates with a money, deadline or direct-ask cue, as you asked:

| set | no cap | skip outright | cap 5 (shipped) |
|---|---|---|---|
| dev | 10 chunks, ~79k transcript tokens | 7, ~49k | **8, ~55k** |
| 6-week | 15, ~97k | 9, ~63k | **9, ~[redacted]** |

`loop_conf` is gone from the prompt (`loops-v3`).

**Bake-off.** All `:free` ids with reasoning off; full table in [SCORES.md](ai-logs/SCORES.md).

| model | dev /64 | loops found / closed | goals silver | chunks ok | slowest call | 429s | paid $ per [redacted] msgs (6-week) |
|---|---|---|---|---|---|---|---|
| Ultra (baseline) | 33.4 | 0.25 / 0.30 | 0.67 | 8/8 | 50 s | 0 | ~$0.012 |
| Lightning | 25.3 | 0.07 / 0.03 | 0.43 | **3/8**, invalid JSON | 60 s | 0 | – |
| **Super-VL** | **33.9** | 0.23 / **0.40** | 0.60 | 8/8 | 33 s | 0 | **~$0.003** |

- **Why Super-VL:** it's the best score and the cheapest model that works, so it meets your rule. Lightning broke JSON on 5 of 8 chunks even after a retry. Super-VL is also the only one of the three whose free endpoint lists `json_object`.
- **Settings:** reasoning `{"enabled": false}` is in `LLM_REASONING_BY_MODEL`. A re-run with no env var replayed 9/9 from cache at the same score. I didn't test Super-VL with reasoning on, to save quota.
- **Timeout:** `LLM_TIMEOUT_S` is 120 s, 3.6× its slowest call. The goals request takes 6 s on dev and about 8 s at 6-week size. In `runtime_sim`, 60 s loses a chunk in 51–85% of runs if calls are twice as slow; 120 s loses none, with the worst case 8.3 min for 17 chunks.
- **Gemma-4-26b:** after Super-VL 6 requests were left, and a full run needs ~11, so I stopped as you said. It's also the only listed model cheaper than Super-VL ($0.068/$0.225) and also lists `json_object`, so it may be worth one run tomorrow.
- **Meera's loop check can't separate models:** Meera is the loop prompt's few-shot, and every model returned exactly 975 completion tokens on it, i.e. a copy. Only Meera's goals and dev separate them.

Three things went differently from the plan:
- **A run lost to standby.** The first Ultra run took 49 min and got 2 of 8 chunks back. The laptop was on battery and went into Modern Standby with the network cut from 01:28 to 02:15; it wasn't a code fault. The re-run worked, and later runs held a keep-awake request. Keep it plugged in for long runs; it cost about 5 requests.
- **Ultra matched 35/63 loops on loops-v3, not 39.** None of the misses are in capped chats, so this is variance from all 8 chunks being fresh calls. Expect about ±4 matched loops between runs, more than the ±0.3 points we'd assumed.
- **Dev-only cache glitch.** In dev runs, the goals and loops threads race to write the same capabilities cache file and log a harmless `PermissionError`. The scored run doesn't cache, so it's unaffected.

**Your choice: which id to name.** It's the same model and weights either way, and the organisers pay.
- **`nvidia/nemotron-3.5-super-vl:free`**: $0, so the best possible cost score. The risk is the single run:
  - OpenRouter's free limits are 20 requests/minute and 50/day ([redacted]/day with $10+ of credits), counted across the whole account, not per key. If the organisers score many submissions on one key and hit that, our client stops calling.
  - That run would have no LLM loops or goals, losing about 13–14 of our dev points (loops 3.2, closed 5.6, goals 4.8) down to the rules-only fallback.
  - A negative balance on their account also blocks free models.
  - Today there were 0 upstream 429s in 20 calls.
- **`nvidia/nemotron-3.5-super-vl`** (paid): no request cap. At $0.15/$0.50 per M tokens it's about $0.003 per [redacted] messages, roughly $0.05 for the hidden run and a third of our $0.01 target. It gives up some cost points, but how many depends on a scoring curve they haven't published.

Both options are written up as open in D14 in [DECISIONS.md](ai-logs/DECISIONS.md). Tell me which you pick and I'll record it there.

That notice is only the old monitor on the one-chunk diagnostic timing out; that run finished long ago. Nothing has changed since my last message, and the only open item is still your free-vs-paid choice.

That's the old monitor on the Ultra dev run expiring; the run itself finished long ago. Nothing is running now, and the only open item is still which Super-VL id to name.

The Lightning run's monitor has expired too; that run finished long ago. Only the Super-VL run's monitor is still waiting to time out. The open question is still the `:free` vs paid Super-VL id.

That was the last old monitor (the Super-VL dev run) timing out, so nothing is left running. S14 is pushed, and I'm waiting for you to pick the `:free` or paid Super-VL id.

## User

paid id: nvidia/nemotron-3.5-super-vl. reasoning: the free limits are per account, and the organisers score every submission once on their account, so a :free id risks ~14 points (loops, closed, goals) to save a few cost points at most — break-even needs <25% failure risk and I think it's higher. paid is ~$0.003/[redacted] msgs, a third of our target. record it in D14 with that reasoning, make sure the config's reasoning/timeout entries match the paid id exactly, and note the ±4 matched-loops run variance in D14 too — I'll mention it in the write-up. commit and push.

## Claude

The config key is already the bare id `nvidia/nemotron-3.5-super-vl`, so it matches the paid id exactly. Updating D14:

- `Read`: ai-logs/DECISIONS.md
- `Bash`: Locate lines to change in D14
- `Edit`: ai-logs/DECISIONS.md
- `Bash`: Record paid-id decision, verify config, commit and push
- `Bash`: Record paid-id choice in memory

D14 now names the paid id `nvidia/nemotron-3.5-super-vl`, with your reasoning, and it's committed and pushed as `3a29d90`.

- **Your reasoning in D14:** the free limits are per account, and the organisers score every submission once on their account. So a `:free` id risks about 14 points (loops found, loops closed, goals) to save a few cost points at most. Break-even needs under ~25% failure risk, and you judge it higher. Paid costs about $0.003 per [redacted] messages, a third of our target.
- **Config matches the paid id:** the reasoning entry is keyed by the bare id `nvidia/nemotron-3.5-super-vl` and resolves to `{"enabled": False}`, and `LLM_TIMEOUT_S` is 120.
  - We never called the paid endpoints, since dev runs are free-only. The 120 s timeout comes from the free id's call times. D14 says both.
- **Run variance in D14:** there's a new bullet on the ±4 matched loops between fresh runs (Ultra matched 39, then 35 of 63). That's about ±0.6 points on loops found. So any dev difference under about 1 point between runs or models is noise, and you can quote that in the write-up.

Tests pass and the leak scan is clean.
