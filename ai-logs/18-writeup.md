# 18: writeup

- Session: `6b5b936b-4d3d-42f3-854f-a9cfe3563f24`
- Time: 2026-11-08T12:15:34.646Z to 2026-11-10T17:46:25.562Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

First export the last session into ai-logs like before.

S16: help me draft WRITEUP.md (template sections, max 2 pages). Feature freeze is on, so no code changes. Sources: ai-logs/SCORES.md, DECISIONS.md D1–D17, plan/plan.md §1. Must include:

Focus and why: loops are 38/100 and the scorer is asymmetric, so the decision maths (done only if p > 2/3; act only if more than 2× as likely as leave). Rules do the structure; the LLM only extracts, and every answer is checked.
Approach: one short paragraph per stage. Also: determinism (byte-identical cached runs), the permutation test (nothing hard-coded), failure injection, and the per-chunk fallback. Include the with/without-LLM table, and the fair [redacted] test that justified keeping the loops LLM (0.86/0.90 vs 0.55/0.40).
Cost: the exact model id nvidia/nemotron-3.5-super-vl (paid id, and why: D14), $ per [redacted] messages on dev and on the 6-week set, tokens by stage (loops vs goals; rules stages $0), and the levers: the 14-day window, the ME-silent chat cap, candidate-centred chunks. One line on how I developed with no spend: free ids, the cache, slices, dry-runs.
Where it's wrong: measured rates only, calibrated for a hand-labelled key. Use [redacted] as the closest guide and dev for the error categories:
circles confusion;
orgs misses;
loops (missed multi-message asks, wrong source line, extra loops);
status (done under-called by design);
help (leave-biased, so expect to miss most assists);
goals (area mistakes, extra goals).
Give a rough expected rate for each and say which numbers come from dev vs [redacted].
Keep it plain and specific, no marketing words. I'll rewrite it in my own voice after, so leave it easy to edit. Don't commit.

## Claude

Starting with the memory notes and the repo layout so I can follow the earlier export pattern.

- `Bash`: Read memory, list repo and ai-logs, show last export commit

The last session is S15 (bf0bf99b), so it becomes log 17. Next I'm checking the exporter, the README index and the WRITEUP template.

- `Bash`: Show writeup template, log index, exporter usage
- `Bash`: List session transcripts
- `Bash`: Export session S15 as log 17

The exporter put the number in twice (17-17-…), so I'm renaming the file and then checking the log.

- `Bash`: Rename log 17 and peek at its structure
- `Bash`: Fix log 17 title to match earlier logs

Next is a separate leak scan of log 17 against the dev contact names and 5-word message fragments.

- `Bash`: List data folders
- `Bash`: Scan log 17 for dev names and 5-word fragments

The scan is clean: "client" is a generic seed value and the 5-word hit is an ordinary phrase. Next I'm reading log 17 for the index row, then the sources for the write-up.

- `Bash`: Read key parts of log 17

Now the README row for log 17, in the user's voice like the earlier rows.

- `Bash`: Append README index row 17
- `Bash`: Read SCORES.md
- `Bash`: Size of decisions and plan, plan headings
- `Bash`: Read plan §0–§1
- `Bash`: Read DECISIONS.md D1–D17
- `Read`: bdjk3smqg.txt
- `Bash`: Check eval and cost_pass usage
- `Bash`: Replay cached dev, [redacted] and cost pass with a dead endpoint
- `Bash`: Show dev eval output
- `Bash`: Show [redacted] eval and cost pass output

The cost pass matched no cache entries under the paid id, so I'm re-running it with the `:free` id the cache was built with.

- `Bash`: Cost pass with free id for cache hits
- `Bash`: Inspect FN report format and goal scoring

That scored the "latest" report (an older rules-only output). Re-running against this replay's output:

- `Bash`: Score goals for the s16dev output
- `Bash`: Score goals with --output flag
- `Bash`: Score goals with UTF-8 output

Goals on this replay: 4 output, 3 matched. Now the loop miss and extra categories:

- `Bash`: Categorise loop misses and extras on dev and [redacted]

The dev FP step read a key that the [redacted] run had just overwritten. Pointing it at the dev answers file instead:

- `Bash`: Rerun categories on dev; check near-miss pairs

The categories are done. First I'm restoring the dev key that the [redacted] run overwrote (cached replay, 0 requests), then drafting.

- `Bash`: Re-run cached dev eval to restore dev keys
- `Write`: WRITEUP.md

Checking two numbers in the draft: the help catch count on this exact run, and the length.

- `Bash`: Score help on this run and count words
- `Bash`: Show full help confusion on dedup view

Help checks out: 2 of 3 reminds, 0 of 9 assists, 0 wrong. At 1,749 words the draft is over two pages, so I'm cutting it down.

- `Write`: WRITEUP.md
- `Bash`: Word count, leak scan of WRITEUP, git status

The leak scan only hit generic circle labels. I'm adding a short note to memory.

- `Bash`: Record S16 progress in memory

Written for: the organisers who score the write-up.

I've drafted [WRITEUP.md](WRITEUP.md) and exported the last session (S15) as log 17. Nothing is committed and no code changed.

**Log export**
- S15 is now [ai-logs/17-help-and-freeze.md](ai-logs/17-help-and-freeze.md), with a new row in [ai-logs/README.md](ai-logs/README.md) written in your voice. Please read that row over.
- The exporter doubled the number in the filename (17-17-…), so I renamed the file and fixed its title.
- A separate leak scan against dev names and 5-word fragments found nothing.

**WRITEUP.md**
- It's about 1,400 words including the tables, which should fit two pages. Every section in your list is covered.
- I filled in four sets of numbers by replaying cached runs (0 requests):
  - **Cost by stage on dev:** loops 88k in + 32k out, $0.029 (93%). Goals [redacted] + 0.7k, $0.002.
  - **Cost per [redacted] messages:** $0.0069 on dev and about $0.0031 on the 6-week set. The 6-week tokens are the cost tool's estimate from dev's real counts, not a real run.
  - **Where dev loops go wrong:**
    - 11 of the 20 misses have one of our unmatched loops within 3 lines, so the right ask was put on the wrong line.
    - 5 misses are in chats where we output nothing.
    - Half of the 234 extra loops are in chats with no key loop at all.
  - **Help and goals on dev:** help catches 2 of the 12 assist/remind labels (0 of the 9 assists) and makes no wrong ones. Goals match 3 of 6 from 4 output.

**Check before you rewrite**
- **The "Expect…" ranges are my judgment,** set between the [redacted] and dev numbers. They aren't measured. The weakest one is "maybe 1 in the wrong area" for goals: no area mistakes appeared on this run.
- **I added one line on chat ties** under orgs, even though they weren't on your list.
- **"~2,850 messages for whole chats"** is the S6 measurement, from before the cap on chats where ME is silent existed.
- **The dev key file was overwritten and restored.** Running the eval on the [redacted] example overwrote `data/keys/`, so I re-ran the dev eval from cache to put it back.

## User

good draft. changes: (1) cut it to ~[redacted]–[redacted] words so it fits two pages — compress approach steps 1–4, the robustness paragraph and the cost levers; (2) in "what I focused on" add one line that chats and goals were deliberately left at a solid baseline (I'll add orgs/circles after the next two days); (3) fix the help maths line: leave earns 1 when right, acting costs 1 when the answer was leave, so act only if >2× as likely as leave; (4) say "about 100 logged calls", not 101; (5) one line that the "Expect" ranges are my estimates between [redacted] and dev, not measured.

I already removed the duplicate TODO row 17 in the README. then commit (log 17 export, then the write-up v1) and push — this is my safety-net version.

## Claude

- `Bash`: Check status and README diff

The README has a single row 17, as expected. Now the trimmed write-up:

- `Write`: WRITEUP.md
- `Bash`: Count words with and without tables

That's 1,167 words of prose, still above the target. Cutting about 80 more:

- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Bash`: Recount prose words

1,119 words, so a little more to go:

- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Bash`: Recount words and rerun leak scan

Now 1,111 words of prose plus the two tables, and the leak scan is clean. Committing in two parts and pushing:

- `Bash`: Commit log 17 and write-up v1, then push
- `Bash`: Update memory with commit hashes

Both commits are pushed to `main`, so your safety-net version is up:
- **321ce19:** the log 17 export and its README row (the README has just the one row 17).
- **984fbc3:** [WRITEUP.md](WRITEUP.md) v1.

Your five changes, in order:
1. **Length:** the prose is now about 1,110 words, plus two small tables. I merged approach steps 1–4 into steps 1–2, cut the robustness paragraph to four sentences and folded the cost levers into one paragraph. It should fit two pages, though I haven't checked it rendered.
2. **Chats and goals:** "what I focused on" now says they were left at a solid baseline on purpose (dev 0.91 and 0.60). For your orgs/circles line, there's an HTML comment right below it, `<!-- orgs / circles line to add -->`, which doesn't show when the page renders.
3. **Help maths:** it now reads that a right leave earns 1 and assist or remind costs 1 when the answer was leave. So acting earns P(act) − P(leave) against leave's P(leave): act only if it's more than 2× as likely.
4. **Call count:** "about 100 logged calls".
5. **Expect ranges:** "Where it's wrong" now opens by saying the ranges are your estimates between [redacted] and dev, not measured.

The leak scan of the final text is clean.

## User

new FAQ answers (10 Nov), please apply:

cost: every token is priced at the paid price of the named model; a :free id is priced and run as paid, so free-tier limits never apply. full 12 points at ≤ 1/4 of the baseline's $0.038/[redacted] (≤ $0.0095), log scale up to 4×, and cost points are multiplied by the share of quality points. update D14: the "free-tier limits" reason no longer holds; we name the paid id because it's what they run anyway. in WRITEUP's cost section, replace the "why not :free" paragraph with this and say we're under the full-points bar ($0.0069/[redacted] dev, ~$0.003/[redacted] at hidden size).
baseline: add a short table to WRITEUP comparing us to their baseline on dev (/56): circles 4.7 vs ours, orgs 1.4, chats 6.0, loops found 2.0, closed 3.4, total 17.5; cost $0.038/[redacted], 110 calls, 15.5 min. compute our side from the final run.
retries: provider failures are rerun up to 3 times; our code still exits 0 with a rules-only output when every call fails. add one line to the write-up's robustness paragraph saying that.
add all three FAQ answers to plan.md §1.4.
keep WRITEUP ≤ 2 pages (cut elsewhere if needed). commit, push, give me the full hash.

## Claude

A lot has changed since my last draft (logs up to 20, D19–D21, final freeze), so I'm re-reading the current state first.

- `Bash`: Status, recent commits, memory notes
- `Bash`: Read current WRITEUP and word count
- `Bash`: Read final SCORES rows and replay the final dev run

Dedup matches the committed 34.3. Getting the exact raw-view part scores for the /56 comparison:

- `Bash`: Read exact raw part scores from summary
- `Bash`: Locate D14 paid/free text and plan §1.4
- `Read`: ai-logs/DECISIONS.md
- `Read`: plan/plan.md
- `Edit`: ai-logs/DECISIONS.md
- `Edit`: plan/plan.md
- `Edit`: plan/plan.md
- `Edit`: plan/plan.md

I'd written "down to 0 at 4×" in the plan, which is my reading rather than what the FAQ says. Switching to the FAQ's own wording:

- `Edit`: plan/plan.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Bash`: Recount words after edits

The prose went up slightly (1,294 → 1,311 words), and there's now a third table, so I need to cut about 120 more words to stay within two pages. Re-reading to choose the cuts:

- `Read`: WRITEUP.md

Making the cuts: the key-provenance paragraph, robustness, the with/without paragraph, cost wording and one circles aside. The meaning of your provenance wording stays as it is.

- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Edit`: WRITEUP.md
- `Bash`: Recount and show diff stat

The write-up is now 112 lines against 115 in the version you submitted, with the extra table included, so it should still fit two pages. Running a leak scan on the changed files, then committing:

- `Bash`: Leak scan write-up and diffs
- `Bash`: Commit FAQ updates, push, print full hash
- `Bash`: Record the new commit in memory

All three FAQ answers are applied, committed and pushed. Full hash: **`8584a21f056aaa0ce5a84cb83489ec0ef5c6d2b1`**

- **Cost:** in [WRITEUP.md](WRITEUP.md), the "why not `:free`" paragraph is gone. It now says every token is priced at the paid price and a `:free` id is run as paid, so we name the paid id because that's what they run. It also says we're under the full-points bar of $0.0095/[redacted]: $0.0069 on dev and about $0.003 at hidden size.
- **D14:** I added a dated "Update (FAQ, 10 Nov)" bullet saying the free-tier reason no longer holds. I left the original reasoning above it unchanged, so the record still shows why we chose the paid id at the time.
- **Baseline table:** our side is from the final run, replayed from cache at 0 requests. It reproduces the committed 34.3/64.

  | | circles | orgs | chats | loops found | loops closed | total /56 | $/[redacted] | calls | time |
  |---|---|---|---|---|---|---|---|---|---|
  | baseline | 4.7 | 1.4 | 6.0 | 2.0 | 3.4 | 17.5 | $0.038 | 110 | 15.5 min |
  | ours | 9.7 | 3.8 | 7.3 | 3.3 | 4.5 | **28.6** | $0.0069 | 9 | ~70 s |

- **Retries:** the robustness paragraph now says the organisers rerun provider failures up to 3 times, and that even when every call fails our code exits 0 with the rules-only output.
- **plan.md §1.4:** three new rows for cost, baseline and retries, and the heading now includes 10 Nov.
- **Length:** 112 lines, against 115 in the version you submitted, including the new table. I made room by tightening the key paragraph, robustness, the with/without paragraph and the cost wording. I haven't checked how it renders.

Things to check:
- **Which key the 28.6 uses:** it's on the dev key as given, which I assume is what the baseline was scored on. On the deduped key we'd be 29.5.
- **Where ~70 s comes from:** the final run was mostly cached, so its time means nothing. ~70 s is the last fully fresh 9-request run (D15, same model, `loops-v3`).
- **Retries may not trigger for us:** a run where every call fails exits 0 with a valid file, so it looks successful from outside and may not be rerun. Your submission note asking them to rerun covers this; keep it when you resubmit.
- **Resubmit:** the latest submission counts, so it needs this new hash.
