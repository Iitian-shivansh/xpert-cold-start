# 12: run-readiness

- Session: `d2ca3c7f-540c-4cc2-b001-630d588539ab`
- Time: 2026-11-05T18:59:34.945Z to 2026-11-05T19:31:33.709Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

First export the last session into ai-logs like before.

Today is run-readiness (D11). The scored run happens once, so I want proof it finishes in time:

Build a synthetic 6-week input from dev (shift copies in time, fresh message/chat ids, never committed) and count chunks + estimated tokens for the loop window with --dry-run, 0 requests.
From usage.jsonl timings, estimate wall-clock for that many chunks at 3, 5 and 8 workers, including retries. Pick a worker count and deadline that leave a safe margin under 30 min, and tell me what happens to chunks that don't finish.
Put the reasoning setting for the model in config itself (D8), not only the env var.
Fresh clone → docker python:3.9-slim → ./run.sh with no network: it must write a valid output (rules only) and exit cleanly, and with the network it must stay inside the deadline.
Show me the numbers before changing defaults. Log the decision in DECISIONS.md

## Claude

I'll start by loading the project memory and the existing session-export convention.

- `Bash`: Read memory and list project files

Memory says log 11 = session 9666ff02 (the S9b retro). Let me see how previous exports were done.

- `Bash`: Inspect previous export commit and exporter
- `Bash`: Export session 9666ff02 as log 11
- `Bash`: List recent session files
- `Bash`: Export session 9666ff02 as log 11

Warnings are benign (17k / 5.5k are my own estimates). Let me read the log and check what was redacted.

- `Bash`: Read exported log 11

Log 11 is clean (one redaction, a number). Checking whether the exporter added a TODO index row, then on to the readiness work.

- `Bash`: Check index tail, run.sh and config

Filling the row-11 TODO in your voice, then reading the LLM client, extract dry-run and pipeline.

- `Bash`: Fill row 11 and read LLM config
- `Bash`: Read starter llm.py and llm_client

Note the model id comes from `LLM_MODEL` (set by the organisers to whatever we name), so the reasoning setting needs to be keyed by model in config. Reading extract/chunks/pipeline next.

- `Bash`: Read extract.py
- `Bash`: Read main, pipeline and usage samples
- `Bash`: Dump usage.jsonl timings
- `Bash`: Check timeout history and input format
- `Bash`: Check docker and reasoning references

Writing the synthetic-input builder (the tool is committed; its output goes under the gitignored `data/`).

- `Write`: tools/synth_input.py
- `Bash`: Build synthetic sets and dry-run chunk counts
- `Bash`: Read chunk packing logic
- `Bash`: Time rules-only pipeline on dev and synthetic sets
- `Bash`: Time rules-only pipeline on each set
- `Bash`: Time rules-only runs and validate outputs

Rules-only runtimes: dev 9.6 s, 6-week 13.1 s, dense 90.5 s (something superlinear when chats double, but still small). All three outputs are valid. Now the timing simulation from `usage.jsonl`:

- `Write`: eval/runtime_sim.py
- `Bash`: Run timing simulation with current deadline
- `Bash`: Inspect test stubs and reasoning references
- `Bash`: Read test stubs for llm client
- `Edit`: coldstart/config.py
- `Edit`: coldstart/llm_client.py
- `Edit`: coldstart/llm_client.py
- `Edit`: coldstart/llm_client.py
- `Edit`: coldstart/llm_client.py
- `Edit`: coldstart/llm_client.py
- `Edit`: coldstart/llm_client.py
- `Edit`: eval/loops_lab.py

Now tests: the reasoning table, the env override, and a server that trickles bytes (the case that let calls run past the timeout).

- `Bash`: Read remaining llm client tests

Adding a trickle mode to the fake server plus the new tests:

- `Bash`: Add tests and run the suite
- `Bash`: Show failing test details
- `Bash`: Read background test output
- `Read`: b21hpoc0a.output
- `Bash`: Run llm client tests verbosely with a timeout

The test failed because `chat()` raises any timeout to at least 10 s, so a 5-second trickle simply succeeded. I'll test `_request` directly, which is where the cap lives:

- `Bash`: Rewrite trickle test and run full suite
- `Bash`: List env var names and how evaluate loads them
- `Bash`: Re-run dev eval without reasoning env var
- `Bash`: Fresh clone with working changes applied

The clone has LF endings and no `data/`. Now two no-network runs in `python:3.9-slim` on the 6-week set: (A) without `LLM_*` variables, (B) with them set, so every call fails.

- `Bash`: Docker no-network runs with and without LLM vars

Case A passes: valid output, exit 0, 30 s. Case B is the bug I suspected: with the network down it has already run more than 10 minutes. Interim log:

- `Bash`: Read interim log of no-network LLM run
- `Bash`: Make sim per-chunk with timeout; run at 240s and 360s
- `Read`: bph55lhh1.output

Run B finished: **629 s**, all 15 chunks failed as expected, output valid, exit 0. I have everything I need for the numbers, so here they are before any default changes.

## Numbers (0 requests spent so far)

**Size of the scored run** (`--dry-run`):

| input | messages | loop candidates | chunks = requests | est. prompt tokens |
|---|---|---|---|---|
| dev | 4.5k | 757 | 10 | 115k |
| synthetic 6 weeks (3 copies, 14 days apart, fresh ids) | 13.5k | 845 | **15** | 152k |
| 6 weeks + second copy of the last 2 weeks (2× bound) | 18.0k | 1,602 | 25 | 267k |

On the 6-week set, rule stages take 13 s (dev 9.6 s, the 2× set 90 s).

**Call times** (`usage.jsonl`, 26 calls with reasoning off): median 66 s, p90 153 s, max 168 s. These go into [eval/runtime_sim.py](eval/runtime_sim.py), a [redacted]-run simulation of the thread pool with retries, backoff, 2% hung calls and the deadline. A chunk's call time is drawn once and stays the same on retries.

Loop phase, with 240 s timeout, 20 min deadline and hard cut at 24 min:

| chunks | model speed | fail/attempt | W=3 p99 | **W=5 p99** | W=8 p99 | runs that lose a chunk (W=5) |
|---|---|---|---|---|---|---|
| 15 | Nemotron | 10% | 13.4m | **10.6m** | 9.7m | 0.01% |
| 15 | Nemotron | 25% | 15.5m | **12.7m** | 11.5m | 1.7% (retries run out, not time) |
| 25 | Nemotron | 25% | 20.8m | **16.0m** | 13.6m | 3.0% |
| 15 | 2× slower | 10% | 24.0m | 24.0m | 24.0m | **87%**: the timeout cuts its long chunks |

**What I found and fixed (no defaults changed):**
1. **The deadline wasn't hard.** `urlopen`'s timeout only limits each socket read. S7 logged calls of 286–338 s under a 240 s timeout, so one stuck call could have run the job past 30 minutes. Each call now runs on a daemon thread with a wall-clock cap, and there's a test for a server that trickles keep-alive bytes. 24 minutes is now a real ceiling, and the run should finish by about 24.5 minutes at worst.
2. **Reasoning setting is now in config (D8):** `LLM_REASONING_BY_MODEL`, keyed by model id with or without `:free`. A dev re-run without the env var got `{"enabled": false}` from config: 10/10 cache hits, 0 requests, 28.7/56 dedup unchanged. The run's log line now prints the model, reasoning setting, worker count and deadline.
3. **Docker, `python:3.9-slim`, fresh clone, `--network none`, 6-week set:**
   - Without `LLM_*` variables: valid output, exit 0, 30 s.
   - With them set: every call fails DNS and retries 5×. Valid output, exit 0, but 629 s, because each chunk spends about 2 minutes in backoff. It's inside the cap, so I left it alone. A "stop after N network errors" switch could kill the real scored run on one short network blip.

**Chunks that don't finish:** right now they produce no loops. Their candidates are lost, and the rule-based parts are unaffected. The slim fallback (output the strongest candidates as open/leave) is planned for 9 Nov in S13b.

**Two side notes:**
- Chunk packing on 6 weeks is worse than on dev: 15 chunks for +31% tokens, including two tiny chunks of 1.9k and [redacted] tokens. Better packing could get it to ~13, but it changes dev results, so it's not for today.
- Because the cap is now hard, the timeout must be re-set at the 8 Nov model bake-off: at least about 1.5× the chosen model's slowest chunk, then re-run the simulation with its times.

- `AskUserQuestion`
- `Edit`: coldstart/config.py
- `Edit`: coldstart/config.py
- `Bash`: Check free requests left today

50 free requests left today. Re-syncing the clone with the new defaults, then the networked scored-style run: `LLM_*` only, no dev cache, no reasoning env var.

- `Bash`: Refresh the clone with current changes
- `Bash`: Networked docker scored-style run on six-week set

While the networked run is going, I'll run the tests with the new default and read D11's format for D12.

- `Bash`: Run tests and read decision/score formats

Tests pass with 5 workers. I'm drafting D12 now and will fill in the networked-run numbers when it finishes.

- `Bash`: Read DECISIONS ending and line endings

Waiting on the networked docker run (about 15 requests, likely 5–10 minutes). I'll add its numbers to D12 when it finishes.

- `Bash`: Read networked run results and timings

The networked run worked: **94 s total**, 15/15 chunks OK, 0 retries, 150k prompt tokens (the dry-run estimated 152k), valid output, exit 0. Now writing D12.

- `Bash`: Append D12 and a SCORES row

A last check that nothing from the data got into the new files, then a memory update.

- `Bash`: Leak-scan new files against dev names
- `Bash`: Locate the [redacted] match
- `Bash`: Update project memory

The scored run now has proof it finishes in time. In a fresh clone on `python:3.9-slim` with the network on, `./run.sh` on the fake 6-week set took **94 seconds**: all 15 chunks succeeded with no retries, the output is valid, and it exited cleanly. That used 15 of today's 50 free requests. Nothing is committed yet.

**Log export:** last session is now [ai-logs/11-midpoint-retro.md](ai-logs/11-midpoint-retro.md), with its index row filled in your voice. It had one redaction (a number) and two warnings, both about my own size estimates. Scanning today's new files and the D12 entry for dev names found nothing.

**Size of the run (0 requests):** [tools/synth_input.py](tools/synth_input.py) builds the fake set: 3 copies of dev, 14 days apart, with new message ids, written under the gitignored `data/synth/`.

| input | chunks (= requests) | est. prompt tokens |
|---|---|---|
| fake 6 weeks | 15 | 152k (the real run used 150k) |
| last 2 weeks doubled (upper bound) | 25 | 267k |

**Timing:** [eval/runtime_sim.py](eval/runtime_sim.py) feeds the timed calls from `usage.jsonl` through the worker pool, with retries and backoff. You picked 5 workers. That brings the worst case for 15 chunks from 13.4 to 10.6 minutes, and 16 minutes for 25 chunks with heavy failures. The 20-minute deadline, 4-minute grace and 240-second call timeout are unchanged.

**What I fixed:**
- **The deadline wasn't a hard limit.** The call timeout only covered each network read, not the whole call, and the earlier session logged calls of up to 338 seconds under a 240-second timeout. Each call now has a real time limit, with a test for a server that keeps the connection alive by trickling bytes. The run now ends by about 24.5 minutes in the worst case.
- **The reasoning setting is in config (D8).** `LLM_REASONING_BY_MODEL` turns reasoning off for Nemotron, with or without `:free`. A dev re-run without the env var replayed fully from cache and still scored 28.7/56.

**Docker runs with no network:**
- Without `LLM_*` set: rules-only output, valid, exit 0, 30 seconds.
- With `LLM_*` set: every call retries, valid output and exit 0, but 629 seconds. I didn't add a "stop after repeated network errors" switch: one short network blip during the real run would cost all the LLM loops, and this case already ends inside the limit.

**Chunks that don't finish** (deadline, quota used up, or 5 failed attempts) currently produce no loops. People, orgs, chats and circles are unaffected. The planned fallback that outputs their strongest candidates as open/leave is for 9 Nov.

**For the 8 Nov model choice:** because the call timeout is now a real limit, a model 2× slower than Nemotron would have its long chunks cut on every retry. Set `LLM_TIMEOUT_S` to at least 1.5× the chosen model's slowest chunk, then re-run the simulation with its times.

Everything is logged in D12 of [ai-logs/DECISIONS.md](ai-logs/DECISIONS.md), with a SCORES row. 242 tests pass.
