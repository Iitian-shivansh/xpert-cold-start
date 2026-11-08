# 16: robustness

- Session: `e15ab16c-ec9e-49eb-a4b4-f361dce6e9fb`
- Time: 2026-11-08T05:06:56.947Z to 2026-11-08T06:13:25.236Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

First export the last session into ai-logs like before.

S13 robustness + the slim fallback (D11). Already done in run-readiness, so don't redo: the 6-week scale test and the no-network docker run. Please build:

Slim per-chunk fallback: when a loop chunk or the goals request fails, returns garbage or misses the deadline, output that chunk's strongest candidates as open / leave (never done, never remind/assist), so a partial failure still scores. Show me a with/without-LLM table (full LLM / every chunk failed / rules only) for the write-up.
eval/permute.py: consistently rename person/chat/message ids, and swap names, surnames and org names, in a copy of dev. Run it rules-only (COLDSTART_LLM=0, 0 requests): circles, orgs and chats must score the same. If they move, find what's hard-coded. Only then, if quota allows, one LLM run on the permuted copy.
Determinism: 2–3 runs from the cache must give byte-identical output. The rules after the LLM must be stable (sorted order etc.).
Failure injection with a fake endpoint: timeouts, garbage JSON, made-up ids, 429s, a 402/401. Output must always be valid and the run must end inside the deadline.
The paid id we named was never called. Note in D-something that the fallback is what covers a slower or different paid route.

Requests: keep it under ~15 today. Check --key-info first. Laptop is plugged in.

Then give me the docker command for a fresh clone on python:3.9-slim, and I'll run it myself from outside the working folder.

## Claude

Starting by loading project memory and the current state.

- `Bash`: Read memory and list project layout

Last session is S14 (9f58d160) → log 15. Checking how the exporter was used before.

- `Bash`: Inspect log exporter and logs index
- `Bash`: Export S14 session as log 15

Warnings are all token counts / config numbers — fine. Running an independent leak scan of the new log against data names and 5-word fragments.

- `Bash`: Leak-scan the exported log

Clean (only "home", the generic org). Now I'll read the user's prompts in log 15 so the index row is truthful.

- `Bash`: Show user prompts from log 15
- `Bash`: Check SCORES tail, decisions list, S14 details

Now the README row for log 15.

- `Bash`: Add index row for log 15

Log 15 done. Now the S13b work — reading the pipeline's LLM paths first.

- `Bash`: List package modules and entrypoint
- `Bash`: Read run entry and pipeline
- `Bash`: Read loop extraction module
- `Bash`: Find fallback plan text and D11
- `Bash`: Read S13 notes and LLM client

Checking the quota first, as asked.

- `Bash`: Check free-request quota via key-info
- `Bash`: Load .env (key masked) and run key-info
- `Bash`: Read evaluate.py header and options
- `Bash`: Cached baseline dev eval on Super-VL free
- `Bash`: Show top of baseline eval output

Baseline reproduced from cache: 33.9/64 dedup, 0 requests. Now the candidate and chunk structures the fallback will draw from.

- `Bash`: Read loop candidate module structure
- `Bash`: Read chunk and verify module heads
- `Bash`: Read policy decide and verify apply

Now how check.py matches loops, so the fallback emits what can actually score.

- `Bash`: Find loop scoring in check.py
- `Bash`: Read loop scoring and validation rules

Scoring matches loops on `source_msg` only, and an "open" loop can never cost points on closed — so open/leave fallback loops can only cost precision. Now the goals side.

- `Bash`: Read goals extraction and schema
- `Bash`: Read goals verify/run and clustering
- `Bash`: Inspect loops_lab and example data layout
- `Bash`: Locate dedup key helpers
- `Bash`: Measure cue precision vs dev and [redacted] keys
- `Bash`: Score fallback selection rules on dev and [redacted]
- `Bash`: Test two more fallback selection variants
- `Bash`: Inspect goal candidate fields and [redacted] goals
- `Bash`: Read goal matching helpers
- `Bash`: Score top-N goal clusters as fallback goals
- `Bash`: Rerun goal cluster fallback analysis

Rules-only goals are strong: top 5 area clusters with 6 evidence ids score silver F1 0.55 (the LLM gets 0.60) and [redacted] 1.00. I'll use 5. Now writing the loop fallback module.

- `Bash`: Read loop config and corpus message fields
- `Write`: coldstart/loops/fallback.py

Now wiring it into `extract.run`: failed / unsent / garbage chunks fall back, and no client at all means every chunk falls back.

- `Bash`: Wire fallback into loop extraction run

Config entries:

- `Edit`: coldstart/config.py
- `Edit`: coldstart/config.py

Now the goals fallback in `goals/extract.py`:

- `Bash`: Add goals fallback and show report/parse code
- `Edit`: coldstart/goals/extract.py

Running the test suite, then the rules-only eval.

- `Bash`: Run unit tests
- `Bash`: List failing tests and read them

These three failures are the old "failure → nothing" contract, which this change replaces on purpose. Updating them to assert the new behaviour:

- `Bash`: Read the failing goals test
- `Bash`: Read goals test helpers
- `Bash`: Update tests for fallback behaviour and rerun

268 tests pass. Now the fake endpoint for failure injection. Checking the LLM timing knobs first:

- `Bash`: List LLM config and env switches
- `Write`: eval/inject.py

Quick trial on the small [redacted] example first:

- `Bash`: Trial failure injection on the example

Works on all four: valid output, open/leave only, rule goals take over. One cosmetic fix — the report says "0 from the model -> 12 kept", counting fallback loops as model loops:

- `Bash`: Fix report count; run all injection modes on dev
- `Bash`: Check [redacted], run real-timing hang injection

Adding a keep-awake request for the duration (S14 lost a run to standby):

- `PowerShell`: Start a 2-hour keep-awake helper
- `Bash`: Rules-only dev evaluation
- `Bash`: Score help on silver labels for both outputs
- `Bash`: Score help on silver labels for both outputs
- `Bash`: Score [redacted] example with cached LLM vs rules-only
- `Bash`: Show field structure of dev data files
- `Bash`: Inspect lexicons, alias logic and seed shape
- `Bash`: Read alias generation and seed org shape

Writing `eval/permute.py`:

- `Write`: eval/permute.py
- `Bash`: Run rules-only permutation test on dev

Every part scores identically. One unscored person (P177) changes circle — worth finding out why, since that's exactly the "something hard-coded or order-dependent" signal:

- `Bash`: Compare circle decision reasons for P177
- `Bash`: Show rule and competing rules for P177

Propagation through group C138 in the original, nothing in the permuted copy. Checking how C138 is typed in each:

- `Bash`: Compare group typing of C138 in both copies
- `Bash`: Read surname helper and me_name source
- `Bash`: Check whether ME's name tokens get swapped
- `Bash`: Check surname form in the group name
- `Bash`: Fix plural handling in permuter and rerun
- `Bash`: Permute with shuffled message ids, and on example

Identical on dev with shuffled message ids, and on [redacted] too. Checking the copy really is renamed (counts of old org names / old id strings left in it):

- `Bash`: Verify org names and ids are replaced in the copy

A few alias mentions survive (e.g. 22 of 282 initials). Let me see what surrounds them, printing only the neighbouring character classes, no text:

- `Bash`: Classify contexts of leftover org aliases
- `Bash`: Exclude org words from name pools; rerun
- `Bash`: Show item diff and leftover alias counts
- `Write`: eval/determinism.py
- `Bash`: Determinism runs from cache and rules-only
- `Bash`: Find sorting in corpus and chunking
- `Bash`: Count same-second messages and id order in dev
- `Bash`: Test rule-layer stability under shuffled loop order

Found a real instability: in 3 of 5 shuffles the rule layer gives a different result depending on the order the model's loops arrive. Finding which loops differ and why:

- `Bash`: Read source_choice and group_owner rules
- `Edit`: coldstart/loops/verify.py
- `Bash`: Add json import; find other (ts, source) sorts
- `Bash`: Canonical final sort; rerun shuffle stability test

Stable under 10 shuffles now. The count moved 292 → 293, because the canonical order changed which duplicate survives. Re-scoring dev from cache and running the tests:

- `Bash`: Re-score dev from cache, help, tests

Same score (33.9/64; one extra unmatched loop, within noise). I'll add a regression test for order independence:

- `Bash`: Find the loop rules test file and helpers
- `Bash`: Read loop verify test helpers
- `Bash`: Read dedupe tests
- `Edit`: tests/test_loop_verify.py
- `Bash`: Run tests; confirm new test fails on old code
- `Bash`: Normalize LF; check new test fails on old verify

Both new tests fail on the old `verify.py` and pass on the new one. Next is the one LLM run on the permuted copy. Checking quota first:

- `Bash`: Check quota and permuted chunk count

Same 674 candidates and 8 chunks as the original, so this run costs 8 + 1 goals = 9 requests (0 used so far today). Running it:

- `Bash`: One LLM run on the permuted dev copy
- `Bash`: Classify bad owners in both runs' replies
- `Bash`: Check if name-owners resolve to one participant

6 of the 7 resolve to exactly one participant of the chat. This is a cheap robustness gain: the hidden set's ids are new too. Checking whether the 7th is ME's own name:

- `Bash`: Check whether the unresolved owner is ME's name
- `Bash`: Resolve name-written owners to participant ids

Adding a unit test, then re-scoring both from cache (0 requests):

- `Bash`: Add owner-name test; rescore dev and permuted from cache
- `Bash`: Find the earlier docker command in D12
- `Bash`: Find docker usage in log 12
- `Bash`: Read log 12 docker section

Docker is available here, but you'll run it yourself. Checking the repo root and remote so the clone command is right:

- `Bash`: Show repo root, remote and run.sh mode
- `Bash`: List LLM client tests and fake server helpers
- `Bash`: Read real-timing hang run result
- `Bash`: Check which input the shared dedup key came from
- `Bash`: Make inject and permute build their own dedup key

Now re-scoring the real-timing `hang` output (still in its temp folder) against the proper dev key, and restoring `data/keys` with a cached dev eval:

- `Bash`: Restore dev keys; rescore hang output

Byte-identical to the rules-only output, as it should be: **32.1/64**. Now the paid-route gap: drop `reasoning` on a 400 that names it, the same way `response_format` and `seed` are handled.

- `Bash`: Read client test base and 400 tests
- `Bash`: Drop reasoning on a 400 naming it; add test

Tests pass. Quick re-check that the refactored `inject.py` and `permute.py` still score correctly with their own keys:

- `Bash`: Recheck inject and permute after key change

`inject.py` lost the goals score: the dev key has no goals, so I need to add your silver goals the way `permute.py` does:

- `Bash`: Score goals on silver in inject for dev

Everything changed since the first determinism check (canonical order, owner resolution, reasoning drop), so I'm re-running it, cached and rules-only:

- `Bash`: Re-run determinism checks after changes
- `Bash`: Read SCORES header and summary format
- `Bash`: Print scores and totals per run

Writing the SCORES rows and D15:

- `Bash`: Add S13b rows to SCORES.md

Now D15 in DECISIONS.md:

- `Bash`: Read end of D14
- `Bash`: Append D15 to DECISIONS.md
- `Bash`: Leak-scan every new or changed file

Clean on 5-word fragments. The name hits are generic words or public [redacted]-example strings; checking that `[redacted]` and `take it` aren't from my edits:

- `Bash`: Check where flagged words come from

Both pre-existing or generic. Final checks: full test suite, quota used, and stopping the keep-awake helper.

- `Bash`: Run tests, check quota, stop keep-awake
- `Bash`: Smoke-test docker command on a local clone

Docker Desktop isn't running here, so I couldn't smoke-test it; I'm not going to start it on your machine. Updating project memory:

- `Bash`: Record S13b status in project memory

S13b is built and nothing is committed yet. All 271 tests pass and the leak scan of every new or changed file is clean. I used 9 of the 15 requests (41 left today), all on the one LLM run on the permuted copy.

Log 15 (S14) is exported to [15-model-bakeoff.md](ai-logs/15-model-bakeoff.md), with its README row in your voice.

## With / without the LLM (dev, deduped key, /64)

| run | requests | time | goals | loops found | loops closed | total | help (your labels) |
|---|---|---|---|---|---|---|---|
| full LLM (Super-VL) | 9 | ~70 s | 0.60 | 0.22 | 0.40 | **33.9** | **0.00** |
| every chunk failed (fake endpoint that never answers, real timings) | 42 attempts | 1,244 s | 0.55 | 0.18 | 0.35 | **32.1** | 0.50 |
| rules only | 0 | 11.5 s | 0.55 | 0.18 | 0.35 | **32.1** | 0.50 |
| before today: any failure | 0 | | 0 | 0 | 0 | 20.4 | 0 |

The failed run's output is byte-identical to the rules-only one. On the [redacted] example, rules only gets loops found 0.55, closed 0.40, help 0.40, goals 1.00.

**Two things you should know before S15:**
- **On dev the LLM adds only about 1.8 points**, and on the 7-day view rules only is ahead (33.2 vs 32.9).
- **Help on your silver labels is 0.00 with the current model and prompt.** Seven loops you labelled *leave* get *assist*. It was 0.25 in S9, and nobody noticed the drop because help isn't in the totals. I didn't change anything for it. Your label file now reads assist 9 / leave 12 / remind 3, so I assume you relabelled it.

## What was built
- **Fallback** ([fallback.py](coldstart/loops/fallback.py)): a loop chunk that fails, times out, is never sent, or comes back garbage puts out its candidates that have an action cue (request, commitment, deadline or money). They are always open / leave. If the goals request fails, the top 5 clusters become goals.
  - I chose "has an action cue" as the definition of "strongest" because per-cue precision differs too much between dev and [redacted] to weight cues.
  - Sending every candidate scores better on [redacted] (0.62 vs 0.55 found) but slightly worse on dev; that option is one config value away.
- **[permute.py](eval/permute.py)**: rules only, circles, orgs and chats score the same, and so do goals and loops, with 0 item differences. That holds with message ids shuffled too, and on [redacted].
  - Nothing in the pipeline is hard-coded. The two differences I hit on the way were bugs in the permuter itself (plural surnames, and contacts saved with the [redacted] name in them).
  - The LLM run on the copy scored 34.8 vs 33.9, which is inside the usual run-to-run noise. It did show the model sometimes writes an owner as a person's name. Such an owner is now matched to that person in the chat (6 of the 7 cases).
- **Determinism** ([determinism.py](eval/determinism.py)): three cached runs, each with a different hash seed, give byte-identical output.
  - I found and fixed one real problem: when two loops shared a source message, which one survived depended on the order the replies arrived. It's now a fixed sort order, with a test that fails on the old code. The score didn't change.
- **Failure injection** ([inject.py](eval/inject.py)): 13 modes (timeouts, slow trickle, garbage JSON, made-up ids, 429, daily quota, 402, 401, half failing). Every mode gives valid output, exit 0, and never done or assist/remind from the fallback.
  - 402, 401 and the daily-quota 429 stop after 1 request.
  - With the real timings, an endpoint that never answers ends at 20.7 min, inside the 30-min limit.
- **D15** covers the paid id: it was never called, and the fallback is what covers a slower or different paid route. I also made the client drop the `reasoning` setting if a provider rejects it, instead of failing every chunk.

## Docker command
This needs today's work committed and pushed first; say if you want me to do that. Docker Desktop wasn't running here, so the command is untested. Run it from Git Bash with Docker Desktop started:

```bash
cd ~ && rm -rf xcs-fresh xcs-out && git clone https://github.[redacted]/Iitian-shivansh/xpert-cold-start.git xcs-fresh && mkdir xcs-out
DATA="/c/Hackathons/Xpert Lab Challenge/xpert-cold-start-starter/cold-start/data/dev"
MSYS_NO_PATHCONV=1 docker run --rm --network none \
  -v "$(cygpath -m ~/xcs-fresh):/app:ro" -v "$(cygpath -m "$DATA"):/in:ro" -v "$(cygpath -m ~/xcs-out):/out" \
  -w /tmp python:3.9-slim bash -c 'start=$(date +%s); /app/run.sh /in /out/output.json 2>/out/stderr.txt; echo "exit=$? seconds=$(( $(date +%s) - start ))"; python3 -c "
import json, sys; sys.path.insert(0, \"/app\"); import check
o = json.load(open(\"/out/output.json\")); c, m, s, _ = check.load_input(\"/in\")
print(\"python\", sys.version.split()[0], \"| valid:\", not check.validate(o, c, m), \"|\", len(o[\"open_loops\"]), \"loops,\", len(o[\"goals\"]), \"goals\")"'
```

You should see exit 0, valid output, about 454 loops and 5 goals, in well under a minute. To also test the fallback with no network, add `-e LLM_BASE_URL=https://openrouter.ai/api/v1 -e LLM_API_KEY=dummy -e LLM_MODEL=nvidia/nemotron-3.5-super-vl` after `--network none`. Expect about 10 minutes of retries, then the same output.

Windows reported the battery as discharging (45%) during the session, so check the charger before long runs.

## User

yes, commit and push (log 15 export, then S13b), then I'll run the docker command from a fresh clone myself.

about help: yes I relabelled on 7 Nov after rethinking — 5 loops moved to leave. the 0.00 vs 0.50 for always-leave is the most important finding today; note it in D15 and SCORES (help column with my labels) so it isn't invisible again.

## Claude

- `Bash`: Add help column to SCORES and finding to D15

The help column didn't land on the rows. Checking why:

- `Bash`: Inspect row endings in SCORES
- `Bash`: Show row tails and pipe counts
- `Bash`: Check characters and blank lines in SCORES

Characters are fine (it was the console). Removing the stray blank line at 29 and adding the help cell to rows 15–16:

- `Bash`: Join table and add help cells to rows 15-16

Table is one piece again, 14 columns everywhere. Re-running the leak scan on the two edited docs and the tests, then committing:

- `Bash`: Leak-scan, test, commit both, push
- `Bash`: Update memory with commit status

Both commits are pushed to `main`, so a fresh clone now has everything: `26268f5` is the log 15 export with its index row, and `b5daac1` is S13b. Tests passed and the leak scan was clean before committing. Your commit `951cbcd` (the 8 Nov FAQ notes) was already on `main` before these two.

The help finding is now recorded in two places:
- **D15** has a bullet calling it the most important finding today. It records your 7 Nov relabel (5 loops moved to *leave*, now assist 9 / leave 12 / remind 3) and what it means: the current help step scores 0.00 on your labels, while always answering *leave* scores 0.50.
  - The 0.00 is 7 right answers and 7 wrong *assist* calls on loops you labelled *leave*, which cancel out. Always-*leave* gets 12 right and nothing costs a point.
  - So on your labels the help step does worse than doing nothing. The bullet also says the fix belongs in S15 and must be checked on your labels and on [redacted], not tuned on dev's automated key.
- **SCORES.md** has a new last column, "help (my silver labels) /10".
  - The S13b rows show 0.00 (full LLM) and 0.50 (rules only).
  - Earlier rows show "–", and the header explains that row 10's 0.25 was scored on your first labels.
  - From now on every row gets a help value, so this can't go unseen again.

While doing this I found that a blank line left in the table in S14 had split it in two, so the S14 rows were showing as a broken separate table. I removed it, and every row now has the same 14 columns.

Run the docker command from my previous message from your home folder, with Docker Desktop started. The rules-only run should finish in well under a minute with exit 0, valid output, about 454 loops and 5 goals.
