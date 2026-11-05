# 11: midpoint-retro

- Session: `9666ff02-bcfe-4f79-a49d-eead5b50493e`
- Time: 2026-11-05T18:34:40.909Z to 2026-11-05T18:56:39.653Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

Export the previous session first.

Let's step back before building more. Read ai-logs/SCORES.md and DECISIONS.md. Given the points per part and the days left until 12 Nov, what's the highest-leverage work remaining? Argue against my current plan if you think it's wrong. I'd rather hear it now than on day 7. Don't write code in this session, just help me re-prioritise, and note the outcome in DECISIONS.md.

## Claude

- `Bash`: Read memory, project layout, scores and decisions
- `Bash`: Read rest of memory and locate DECISIONS file
- `Bash`: Read decisions, log index and exporter header
- `Bash`: List decision headings and read D10
- `Bash`: Read log index tail and scoring weights

Exporting log 10 now, then I'll read the scoring weights and plan before giving the re-prioritisation.

- `Bash`: Read scoring weights and session list
- `Bash`: Export session 415f7563 as log 10
- `Bash`: Inspect exported log and data layout
- `Bash`: Leak-scan log 10 against dev names and 5-word fragments
- `Bash`: Check whether a name in D10 comes from dev data
- `Bash`: Outline plan, session prompts and write-up

Log 10 exported and leak-clean. Now reading the plan's section 1 and timeline plus the remaining session prompts, so I can argue the priorities.

- `Bash`: Read plan strategy, goals, timeline and S9b–S18 prompts
- `Bash`: Check LLM config and example layout
- `Bash`: Compare loop and goal counts in example vs dev keys
- `Bash`: Check per-request latency in usage log
- `Bash`: Check whether the persona name is in the public brief
- `Bash`: Measure dev date span

Log 10 is exported and leak-clean. Now adding its index row and the retro decision (D11).

- `Bash`: Add log 10 row to the ai-logs index
- `Bash`: Find row 09 and file ending

The exporter already added a TODO row 10; I'll replace it, keeping the file's line endings.

- `Bash`: Replace the TODO row for log 10

Now D11 with the re-prioritisation.

- `Bash`: Append D11 retro outcome to DECISIONS.md

I exported last session as log 10 and filled in its index row in your voice. It's in [ai-logs/10-status-and-help-policy.md](ai-logs/10-status-and-help-policy.md), and my scan against the dev names and 5-word fragments found nothing. The new priorities are written up as D11 in [ai-logs/DECISIONS.md](ai-logs/DECISIONS.md). Nothing is committed.

## I think the current order is wrong in five ways

**1. Make sure the scored run works before doing anything else.** This shouldn't wait for S13/S14 on 9–10 Nov.
- Dev covers only about 13.7 days, so every message falls inside the loop window. If the hidden set (~17k messages) is similar, that's about 40 requests instead of 10.
- From `usage.jsonl`, the median chunk takes 76 s and the slowest 329 s. With 3 workers that's roughly 17 minutes before any retries, right at the 20-minute deadline.
- Any chunk the deadline cuts loses loops found, loops closed and help together. That's about 30 of the 74 scored points riding on one run, plus the 7 points for running with one command.
- We can count the chunks at 4× dev without spending any requests. The model id, its reasoning setting in config (noted in D8) and the worker count all need settling.

**2. Cost is worth 12 points, as much as circles, and we haven't looked at it.** The paid version of the current model works out to about $0.03 per [redacted] messages, roughly 3× the plan's target. Choose the model before tuning more prompts on Nemotron, but after goals has a prompt, so one bake-off covers both prompts.

**3. S10 shouldn't be a full session.** The output is already always valid, so a full no-LLM path only pays off if the endpoint is completely down. A slim version is worth about 2 hours, folded into S13: when a chunk fails or gets cut, output that chunk's strongest candidates as open / leave. Marking a loop "open" can't lose points on loops closed, so a partial failure costs less. You'd still get the with/without LLM table for the write-up.

**4. Cut S12 (circle tie-break).** Only 41 people are scored, so any gain would be noise, and it spends requests and cost.

**5. Stop tuning loops and help on dev.**
- One run already moves about ±0.3 from noise.
- The dev key is automated, but the hidden key is hand-labelled.
- Help can't improve much while 10 of the 24 open loops you labelled are either missed or closed by us.

S18 (mock correction) can move to after the 12 Nov deadline, since shortlist calls start 16 Nov.

## Proposed order

| Day | Work |
|---|---|
| 6 Nov | Run-readiness check: runtime at 4× dev, deadline and workers, model and reasoning setting in config, fresh-clone docker run with no network |
| 7 Nov | S11 goals (write your silver goals first) |
| 8 Nov | S14 model bake-off on loops + goals, then freeze the model |
| 9 Nov | S13 robustness, plus the slim per-chunk fallback |
| 10 Nov | S15 review, freeze features |
| 11 Nov | Write-up, logs, submit v1, send the repo invite |
| 12 Nov | Buffer only |

Requests are the real limit: 50 free a day, and a full dev run uses about 10. So goals and the bake-off have to go on different days. If a day frees up, an orgs breakdown is the best spare slot: 4.3 points of headroom, no requests, but only if it finds a general cause.

## Where I'm least sure
- **The ~40-chunk estimate** assumes the hidden set also covers about two weeks. If it spans longer, the timing risk shrinks, but a 0-request check on 6 Nov will tell us.
- **How cost is scored** isn't known. "12 points at stake" is the ceiling, not an estimate of what a cheaper model would gain.

D11 is written as my recommendation, so change it if you disagree with any part.

## User

agree with the reorder, with one correction: the starter README says the hidden set is "the six weeks after" dev, so it's ~6 weeks, and only the last 14 days are in the loop window — about 5.5k msgs, ~1.2× dev, so more like 12–15 chunks, not 40. please fix that in D11. for the readiness check, build a fake 6-week set (dev shifted in time 3×, new ids) and count chunks with --dry-run, so we test the real shape at 0 requests.

rest of D11 is fine as is. commit as two commits (log 10 export, then D11) and push.

## Claude

- `Bash`: Verify six-weeks claim and check for a dry-run flag
- `Bash`: Fix the chunk estimate and readiness check in D11
- `Bash`: Commit log 10 and D11 separately, then push
- `Bash`: Update project memory with the retro outcome

You were right. I've fixed D11, committed in two parts and pushed to `main`.

The starter README says the hidden set is "the six weeks after" dev, so only its last 14 days get extracted: about 5.5k messages, roughly 12–15 chunks.

**Change to D11 point 1:**
- It now gives your corrected figures and says the estimate was corrected by you.
- At the measured 76 s median per chunk with 3 workers, ~15 chunks take about 6 minutes plus a slow tail. That's well inside the 20-minute deadline.
- So the timing risk is smaller than I argued. Making sure the run works still comes first, because it carries loops, loops closed and help, and the model, reasoning setting and worker count still need settling in config.
- Point 1 and the 6 Nov row in the table now describe your check: a fake six-week set (dev shifted 3× with new ids), with chunks counted by `python -m coldstart.loops.extract <set> --dry-run`. That costs 0 requests. The `--dry-run` flag already exists in `extract.py`.

**Commits:**
- `4e95b57`: log 10 export plus its index row. The exporter had left a TODO row 10 in the index, which I replaced.
- `21af8a7`: D11.

I've also updated my project notes with the new order, and noted to check the starter README before any estimate of the hidden set's size. Next session is the run-readiness check, starting with exporting this session as log 11.
