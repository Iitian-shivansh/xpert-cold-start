# 20: orgs-and-circles

- Session: `b20524c4-45fb-4d62-b6b8-7a5cefcc8f5b`
- Time: 2026-11-09T19:14:20.678Z to 2026-11-10T13:21:55.572Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

First export the last session into ai-logs like before.

Today: organisations, then circles. Rules only, 0 requests.

Orgs (0.47): for every key org, show ours vs theirs (missing/extra chats and people, and which rule placed each). Two key orgs are missing entirely and one is half-matched. Find general causes (org evidence in names/groups, vacation-home cues, staff → right home, a [redacted] seen only through its people) and fix them precision-first. Report the org score before/after, [redacted]'s orgs, and the permutation test.

Circles (0.78): 7 of 9 errors are people falling back to friend. For each wrong person, show the reason string and why no earlier rule fired. Add general signals before the friend fallback (work vocabulary in the 1:1, shared work groups → colleague, service words → staff, kinship terms → relative/sibling/parent). Report circles before/after, the confusion table, [redacted], and the permutation test.

No dev-specific fixes: if a fix only works for one person, skip it. Record D19/D20 and SCORES rows, commit and push. After this, feature freeze.

## Claude

Starting with the project memory and repo layout.

- `Bash`: Read memory files and list project layout

Last session was d3504c50 (silver loops) → log 19. Checking the exporter and index format.

- `Bash`: Inspect log exporter and ai-logs index

The index has a leftover "18 TODO" row; I'll remove it while adding row 19. Exporting session d3504c50.

- `Bash`: Export session d3504c50 as log 19
- `Bash`: Export session with full id

Now reading the exported log to write a truthful index row and check for leaks.

- `Bash`: Read exported log 19 prose
- `Bash`: Read end of log 19

Writing the index row and removing the stale "18 TODO" row, then a leak scan.

- `Bash`: Find any leak scan tooling

No saved leak scanner; I'll write one in the scratchpad that checks added lines against data names and 5-word body fragments. First the data layout:

- `Bash`: List data and package layout
- `Bash`: Look at dev answer and input formats
- `Write`: leak.py
- `Bash`: Check answers org format
- `Bash`: Print dev answer organisations
- `Bash`: Leak-scan the exported log 19

Log 19 is clean. Now the index row (in your voice) and removing the stale "18 TODO" duplicate:

- `Bash`: Write index row 19, drop stale row, commit

Log 19 committed (`842e34c`). Now orgs: reading the org code and how check.py scores orgs.

- `Bash`: Size up modules and check.py org scoring
- `Bash`: Read check.py org matching and scoring

Org score = sum of matched Jaccard (chats + linked people) / max(#key, #ours). Now the org builder:

- `Bash`: Read orgs.py
- `Bash`: Read pipeline and org/circle config

Now the eval entry points (rules-only switch, permutation test):

- `Bash`: Read evaluate/permute headers and SCORES tail

Now circles.py, to know the decision/reason structure:

- `Bash`: Read circles.py

Writing a scratch diagnostic: for each key org, our matched org, Jaccard, and missing/extra chats and people with the rule that placed each.

- `Write`: orgdiff.py
- `Bash`: Run org/circle diff on dev
- `Bash`: List key 1:1-to-org ties and linked people
- `Bash`: Show every 1:1 chat, key tie and whether person is labelled

The key ties 7 of 34 labelled 1:1 chats to an org, with no clear pattern (colleague 1:1s split 4 org / 6 person). Before deciding anything, here's what the starter README says a chat tie should be:

- `Bash`: Read starter README on orgs and chat ties
- `Bash`: Grep README for org and chat-tie rules
- `Bash`: Read README output spec and plan notes
- `Bash`: Inspect vacation-home and [redacted] evidence
- `Bash`: Print 1:1 chats of misclassified people
- `Bash`: Show circle cue lexicon contents
- `Bash`: Per-person cue hits across circle lexicons

Interesting: [redacted]'s own circles are only 4 of 7 right, and those 3 misses are hand-labelled, so they're the better guide. Reading [redacted]'s chats (29 messages):

- `Bash`: Print [redacted] example in full
- `Bash`: Measure candidate cue lists on labelled people
- `Bash`: Measure alias-in-1:1 and trade-name cues
- `Bash`: Org diff on [redacted] and show places lexicon
- `Bash`: Find history of the direct-tie guard
- `Bash`: Read D4 and SCORES header
- `Bash`: List small groups and home-named groups
- `Bash`: Read config org/circle section and lexicon keys

Now the code edits — config, lexicon, and orgs.py:

- `Bash`: Add org config switches and residence whole-name cues

The JSON rewrite reformatted the whole file; reverting and inserting the entry as text instead:

- `Bash`: Revert lexicon and locate insertion points
- `Bash`: Insert residence whole_names as text

Now the orgs.py logic: the home-named family group, and the small-group exception in the link guard.

- `Bash`: Implement org changes and re-run diffs

The lexicon has a schema validator; adding the new key there:

- `Bash`: Read org_names validator
- `Bash`: Allow whole_names in validator and re-run diffs
- `Bash`: Skip propagated circles; sweep small-group size
- `Bash`: Ablate org changes and diff dev detail
- `Bash`: Read circle cue validator and lexicon layout
- `Bash`: Read circle list names and lexicon body
- `Bash`: Add circle cue lists and work-vocab rule, measure
- `Bash`: List all people whose circle changed
- `Bash`: List dev people whose circle changed
- `Bash`: Find cache-replay and rules-only run options
- `Bash`: Run rules-only dev evaluation

Rules-only dev: dedup 30.5... correction, **32.6 / 64** (was 32.1), with chats unchanged at 0.91. Now [redacted] rules-only, then the cached LLM replays of [redacted] and dev:

- `Bash`: Evaluate [redacted] rules-only and cached LLM
- `Bash`: Find where circles enter loop prompts

Chunk headers list each speaker's circle, so a changed circle changes that chunk's prompt. Running the dev cached replay to count how many chunks are affected:

- `Bash`: Run cached LLM dev evaluation
- `Bash`: Check other uses of circles in loops/goals
- `Bash`: Read SCORES row 19 kept values and D18
- `Bash`: Run permutation test on dev, rules only

Identical on every part with 0 item differences. One more seed with shuffled message order, and the same test on [redacted]:

- `Bash`: Permutation test seed 2 and on [redacted]

All permutation runs are identical. Now tests for the new behaviour, following the existing org and circle tests:

- `Bash`: List existing org and circle tests
- `Bash`: Read test helpers and relevant tests
- `Bash`: Run full test suite

Only that one. Updating it so it keeps testing D4's intent (a big group, so the exception doesn't apply), and adding tests for each new rule:

- `Bash`: Read pipeline test and probe group typing
- `Bash`: Probe group typing for test names

Both test names type as family with a seeded spouse and child, as I need. Writing the tests:

- `Bash`: Add tests and run circle/org tests

66 tests pass. Full suite, plus a Python 3.9 syntax check, since the scored run uses 3.9:

- `Bash`: Run full tests and py3.9 compile check

293 tests pass. There's no local Python 3.9, so I'll try Docker on `python:3.9-slim`, run no-network and rules-only as in earlier audits:

- `Bash`: Check whether Docker is available
- `Bash`: Run tests and [redacted] check in python 3.9 docker
- `Bash`: run.sh + check.py on dev and [redacted] in py3.9 docker

The dev run didn't happen: `time` doesn't exist in that image's `sh`. Rerunning without it:

- `Bash`: run.sh + check.py on dev in py3.9 docker
- `Bash`: Measure orgs-only and full rules-only on dev
- `Bash`: Read summary.json for exact totals

Numbers collected. Leak scan of every added line against dev and [redacted] names and 5-word message fragments:

- `Bash`: Leak-scan working-tree diff
- `Bash`: Find every copy of the flagged strings
- `Bash`: Replace flagged strings, re-test, re-scan

Only the generic word "home" remains, which was already in the lexicon. Now D19, D20 and the SCORES rows. Checking the exact row format first:

- `Bash`: Locate SCORES rows and DECISIONS end
- `Bash`: Add three SCORES rows for log 20

Now D19 and D20:

- `Bash`: Append D19 and D20 to DECISIONS

D18 is written in your voice, and I slipped into my own voice in a few places ("you listed", "I read…"). I also quoted one dev line. Fixing those, then re-running the leak scan:

- `Bash`: Fix voice in D19/D20 and re-run leak scan

"[redacted]" is a dev chat name; replacing it. "office" and "home" are generic words already in the lexicons.

- `Bash`: Remove dev chat name and re-scan

Clean: the remaining hits are only the generic "home" and "office", and one existing "[redacted]" comment in config.py that predates this session. Final full test run, then commit and push:

- `Bash`: Run tests, commit and push
- `Bash`: Confirm push reached origin

Pushed. Updating project memory:

- `Bash`: Record session outcome in project memory

Organisations and circles are done with rules only and 0 requests, and everything is pushed. Dev went up a little (orgs 0.465 → 0.479, circles 0.780 → 0.805) and [redacted] went up a lot (rules-only total 40.1 → 51.5 / 74). The LLM numbers couldn't be re-run at 0 requests, so they're an estimate (explained below).

**Log export.** Session 19 is now [ai-logs/19-silver-loops.md](ai-logs/19-silver-loops.md), with its index row in your voice. The leak scan was clean. I also removed a leftover duplicate "18 TODO" row from the index.

## Organisations

| | before | after |
|---|---|---|
| dev | 0.465 | **0.479** |
| [redacted] | 0.17 | **1.00** ([redacted]'s chats also go 0.83 → 1.00) |
| permutation (dev seeds 1 and 2 with shuffled messages, and [redacted]) | – | identical, 0 item differences |

**Each key org, ours against theirs:**
- **O7:** J 0.84. What's left is two 1:1 chats the key ties to the org, and three people.
- **O5** (the half-matched one): J 0.47 → 0.44.
  - Missing: three 1:1 chats the key ties to the org, and seeded P212, who has no evidence for either [redacted].
  - Extra: five people whose own names carry the org's alias. The key leaves most of them unlabelled, but [redacted] links exactly that kind of person, so I kept them.
  - One more extra since this change: an unlabelled colleague, which is the 0.47 → 0.44 drop.
- **O6 Home:** J 0.43 → 0.57. Staff member P195 is now linked.
- **O1** (missing): its name never appears in any message or chat name, and its 4 people carry the other [redacted]'s alias. Only a rule written for dev could find it, so I skipped it.
- **O2** (missing): you and your spouse mention the farm, but its only member sends 3 bare photos, so the org would stay empty and score nothing.
- **The key ties 7 of its 34 labelled 1:1 chats to orgs, with no pattern:** colleagues' 1:1 chats split 4 to the org and 6 to the person. Those stay tied to the person.

**What I changed (D19):**
- **A family group whose whole name is a home word goes to Home.** "Home" plus emoji counts; a longer name like "Home renovation plans" doesn't.
- **Being in a small org group (8 people or fewer) counts as dealing with you.** The exception doesn't apply when someone's circle was only inferred from that group. Without that limit it linked 4 members of a household group as staff and dev fell to 0.449.

## Circles

| | before | after |
|---|---|---|
| dev | 0.780 (32 / 41) | **0.805** (33 / 41) |
| [redacted] | 0.57 | **0.86** |
| permutation | – | identical |

One correction to your brief: **5 of the 9 errors fall back to friend, not 7.** Every wrong person, with why no earlier rule fired:

| id | key → ours (rule) | why no earlier rule fired |
|---|---|---|
| P201 | colleague → friend (default) | work talk, but none of the HR words the colleague-words rule needs. **Fixed** |
| P172 | staff → friend (default) | 3 bare photos and nothing else |
| P223 | colleague → friend (default) | one line each way |
| P25 | client → friend (default) | 1 client word; the rule needs 2 |
| P33 | client → friend (default) | a learning centre; a human labeller would probably say vendor |
| P183 | relative → colleague (own name carries your org's alias) | the name rule fires first |
| P26 | relative → client (client group) | no shared surname or kin term, so the family guard can't fire |
| P46 | sibling → relative (family groups vote relative) | no kin term |
| P59 | parent → sibling (shared surname, sibling is the guess) | no kin term |

Your kinship and shared-work-group signals already exist as rules, but none of the wrong people have that evidence, so they can't help here.

**What I added (D20):**
- **Work words → colleague:** at least 3 broad work words in the 1:1 chat, run last before the friend default.
- **Kitchen and gas words** for staff.
- **Trade words** such as "[redacted]" in vendor names.

Across all 282 dev people only P201 changes, and correctly. On [redacted], her cook and her printer are now right; her child is still placed as a relative.

**Confusion after the change (key → ours, errors only):** client → friend 2, colleague → friend 1, staff → friend 1, relative → client 1, relative → colleague 1, sibling → relative 1, parent → sibling 1. Everything else is on the diagonal.

## Totals, caveats and checks

- **Rules-only totals:** dev 32.1 → 32.6 / 64, [redacted] 40.1 → 51.5 / 74.
- **The LLM numbers are an estimate:** the loop prompt shows each speaker's circle, so the changed circles change 1 of 8 dev chunks and [redacted]'s one chunk. The cached replies no longer match, and 0 requests were allowed. The estimate is dev about 34.3 / 64 and [redacted] about 62.9 / 74, assuming those chunks reply as before. One run of about 2 requests would confirm it.
- **The gains are partly in-sample.** I wrote these rules after reading [redacted]'s and dev's misses, and P201 sits exactly on the 3-word threshold. D19 and D20 say so, as D18 did for the silver loops.
- **Checks:** 293 tests pass, and the run works in Docker on Python 3.9 with no network (dev in 10 s). The leak scan was clean after I replaced a dev chat name that had slipped into a test and into my D19 notes.

Committed and pushed as `e7dc8fa`, with D19, D20 and three SCORES rows for log 20; the third row is the LLM estimate. The feature freeze starts now. The orgs/circles line in [WRITEUP.md](WRITEUP.md) at the HTML comment is still yours to write.

## User

before the freeze is final: run the real confirmation now — dev + [redacted] with the LLM, only the changed chunks should miss the cache (~2 requests, check --key-info first). replace the estimate row in SCORES with the measured numbers. in D19/D20 also say clearly that [redacted] is in-sample for orgs/circles now, so only its loops numbers stay a fair test. commit and push. after that, bug fixes only.

## Claude

Checking the key's remaining quota first:

- `Bash`: Check OpenRouter key quota

41 free requests left today. Running [redacted] first: the real endpoint, the same Super-VL `:free` id the cache was built with, so only the changed chunk should be sent:

- `Bash`: Real LLM run on [redacted], changed chunk only

[redacted]: 1 request, loops identical to before (0.86 / 0.90), total **62.9 / 74**, matching the estimate. Now dev, which should send only 1 of 8 chunks:

- `Bash`: Real LLM run on dev, changed chunk only
- `Bash`: Exact totals and label-scorer usage
- `Bash`: Help and silver-loop scores on the measured output
- `Bash`: Replace estimate row, update D19/D20, leak-scan

Leak scan clean (only the generic "office"). The last eval was on dev, so `data/keys/` is dev's. Committing and pushing:

- `Bash`: Commit, push, confirm quota used
- `Bash`: Record confirmation run in memory

The real run matches the estimate: dev **34.3 / 64** and [redacted] **62.9 / 74**. It cost 2 requests (`--key-info` showed 9 used of 50 before, 11 after), and only the two changed chunks missed the cache. Everything is committed and pushed (`3ed633c`).

| | before D19/D20 | measured now |
|---|---|---|
| dev total (dedup) | 33.9 / 64 | **34.3 / 64** |
| dev loops found / closed | 0.26 / 0.37 | 0.24 / 0.38 |
| help on your labels | 0.38 | **0.42** (0 −1s) |
| your silver loops found / closed | 0.62 / 0.35 | 0.57 / 0.35 (0 −1s) |
| [redacted] total | 51.5 / 74 | **62.9 / 74** |
| [redacted] loops found / closed | 0.86 / 0.90 | 0.86 / 0.90 (unchanged) |

- **The dev loop change is run noise, not the circle change.** The one re-sent chunk came back slightly differently: matched loops went 42 → 39, within the ±4 noise recorded in D14. Your silver-labelled chats are in that chunk, which is why silver "found" dropped.
- **All of [redacted]'s gain is in circles, orgs and chats.** Her loops are identical to before.

**Changes:**
- **SCORES:** the estimate row is replaced by the measured numbers.
- **D19 and D20 now say [redacted] is in-sample for circles, organisations and chats,** because those rules were written after reading her misses. From here on, only [redacted]'s loops numbers (found / closed) are a fair test.
- **D20:** the "not re-measured" note is replaced by the confirmation numbers above.

From now on: bug fixes only.

## User

one last measured change before final freeze, 0 requests: a deterministic proof-closure rule in the policy. if a loop's source asks to pay or send something, and the loop's owner later sends a photo/document/link in that chat within 48 h, mark it done with that line as closed_by. measure on cache against my silver loops, dev and [redacted] (found/closed and −1s, per set). keep it only if there are no new −1s on any set. tests, D21, SCORES row, commit and push.

## Claude

Reading the status policy first. D18 already validates a model-proposed media closer, so the new piece is finding the closer deterministically:

- `Bash`: Survey policy.py media/proof logic
- `Bash`: Read policy.py and status config
- `Bash`: Check fallback/verify use of policy and pay_send cues
- `Bash`: Add proof-closure rule and config switch

Measuring off vs on from cache, through a dead endpoint so a miss can't spend a request: dev, [redacted], your silver loops, and help on your labels:

- `Bash`: Cached off/on comparison on dev, [redacted], silver, help
- `Bash`: List loops whose status the rule changed
- `Bash`: Turn rule off and inspect policy tests
- `Bash`: Read policy test fixtures
- `Bash`: Add proof-closure tests; check loop helper

The "someone else's photo" test is muddled: with owner P1, P1's own photo should close it. Rewriting it with a separate chat where only a non-owner sends a photo:

- `Bash`: Fix test and run policy + full suites

297 tests pass. Exact totals of the "on" run for the SCORES row:

- `Bash`: Exact totals with rule off and on
- `Bash`: Add SCORES row and D21; leak-scan

Leak scan clean. Tidying the help cell (I didn't measure a win7 figure for it), then commit and push:

- `Bash`: Commit and push D21
- `Bash`: Record D21 in memory

The proof-closure rule isn't kept: it adds a new −1 on dev and on your silver labels, which breaks your condition. Everything was measured from cache with 0 requests. The code ships switched off (`STATUS_PROOF_WINDOW_H = None`) with its tests, and is committed and pushed as `80f2e91`.

| set | found | closed | −1s |
|---|---|---|---|
| your silver loops | 0.57 → 0.57 | 0.35 → 0.35 (9 → 10 right) | 0 → **1** |
| [redacted] | 0.86 → 0.86 | 0.90 → 0.90 (the rule fires on nothing) | 0 → 0 |
| dev (dedup) | 0.24 → 0.24 | 0.38 → 0.38 (2 more right) | 2 → **3** |

Help on your labels would also drop from 0.42 to 0.38, because a loop you labelled "leave" gets closed and so gets no help.

**Why it fails:** 16 dev loops flip to done, 12 of them unlabelled. Both new −1s come from a proof that belongs to a different ask:
- One payment screenshot (M03929) closes four loops at once, including M03730, which you labelled open.
- A link sent 27 h after the ask closes M01945, which the dev key has open.

The rule can't tell which ask a proof answers. Letting each proof close only the nearest earlier ask would be the next thing to try, but that's another change and the freeze is on.

The rule only ever touches LLM loops; the rules-only fallback stays always-open (D15). The final numbers are unchanged from the confirmation run: dev 34.3 / 64, [redacted] 62.9 / 74, help 0.42 on your labels. D21 and a "measured, not kept" SCORES row record all of this. 297 tests pass and the leak scan is clean.

The final freeze is in effect: bug fixes only from here.

## User

wording fix everywhere in WRITEUP.md: the organisers never say how any key was made. don't write "hand-labelled" or "automated" as facts. say what we observed (the example key gives closing messages for every done loop and skips non-loops; dev's done loops have none and include birthday wishes) and that we therefore treated the example as the closer guide. also add: the hidden set renames everyone again, and our permutation test (renamed ids/names → identical scores) is the evidence that nothing person-specific is learned from dev. same wording fix in DECISIONS where it states this as fact.

## Claude

Checking the facts I'll be stating, before editing anything:
- Do the example key's done loops all carry closing messages?
- Do dev's done loops have none?
- Does the dev key include birthday wishes?

- `Bash`: Verify key facts and find wording to fix
- `Read`: WRITEUP.md
- `Bash`: List every key-provenance phrase with context
- `Bash`: Show full sentences around key claims

Applying the WRITEUP edits: one observation paragraph at the top, the renaming and permutation sentence in Robustness, and neutral wording elsewhere:

- `Bash`: Apply WRITEUP wording fixes

WRITEUP is clean (the remaining match is "beforehand"). Now DECISIONS: the same rewording at each place, keeping each decision's reasoning intact:

- `Bash`: Apply DECISIONS wording fixes and re-check

One left on line 99; fixing it:

- `Bash`: Fix last instance, count leftovers elsewhere, leak-scan

WRITEUP and DECISIONS are clean, and the leak scan shows only the generic words. Saving this as a standing preference, and correcting my own memory note that states it as fact:

- `Bash`: Save wording preference and fix old memory

WRITEUP.md and DECISIONS.md no longer call any key "hand-labelled" or "automated". They now describe what we saw in the keys instead. The changes are not committed yet, since you didn't ask this time.

I checked the facts against both keys first:
- **Example key:** all 4 done loops (and the 1 dropped loop) carry closing messages, and there are no wish loops.
- **Dev key:** none of its 49 done loops has a closing message, and it includes 5 birthday-wish loops.

**[WRITEUP.md](WRITEUP.md)**
- **New "Which key to trust" paragraph at the top:** the organisers don't say how either key was made. It then states those observations and says we therefore treated the example as the closer guide to the hidden key and used dev mainly to see the kinds of error.
- **Robustness paragraph:** now says the hidden set renames everyone again, so a permuted dev copy has to score the same. It does (identical rules-only scores, 0 item differences), and that is our evidence that nothing person-specific is learned from dev.
- **Three other places** now refer back to that top paragraph instead of stating anything as fact. "My hand labels" became "my own labels".

**[DECISIONS.md](ai-logs/DECISIONS.md):** all 18 places that stated it as fact are reworded, from D6 to D20, with the reasoning of each decision unchanged. Where a decision rested on the claim (D9, D10, D17, D18), the reason is now the observed difference. "A hand labeller would…" became "a person reading the chat would…".

**Still to decide:**
- **The same wording appears 8 more times** in SCORES.md, the ai-logs README index rows and plan/plan.md. I left them because you named only these two files. Say if you want them changed too.
- **The WRITEUP numbers are from before D18–D20.** For example, the LLM row still says dev 34.1 and [redacted] 51.5 (now 34.3 and 62.9), circles 32/41 and orgs 0.47 / 0.17. I didn't touch them, since this was a wording fix and you're rewriting it in your own voice.

I've saved "never state key provenance as fact" as a standing preference and corrected my older note that stated it as fact.

## User

yes, apply the same wording fix to SCORES.md, the README index rows and plan.md. don't touch the exported session logs (ai-logs/NN-*.md); they're verbatim and the README says so.

also update every number in WRITEUP.md to the final measured state: dev 34.3 / 64 with LLM vs 32.6 rules-only, circles 33/41 (0.805), orgs 0.48, help 0.42 on my labels, my silver loops found ~0.6 vs rules 0.47 and closed 0.35. [redacted] is a fair test for loops only now (0.86 / 0.90 vs 0.55 / 0.40), so don't quote [redacted] totals, circles or orgs as evidence. fill the orgs/circles line at the HTML comment (general rules only, permutation test identical; skipped dev-only fixes like an org whose name never appears). add one line on the two measured-but-not-kept changes (loops-v5 within noise; proof-closure: one proof closed several asks). keep it to 2 pages.

then commit and push, and give me the full commit hash.

## Claude

First the facts the new WRITEUP needs that I haven't measured on the final output yet: the dev loop miss and extra categories for the final LLM run (`s20-dev-llm`, same as the shipped state).

- `Bash`: Recompute dev loop error categories on final output

That last command ran an eval on the example, which overwrites `data/keys/`. Re-running dev rules-only puts the dev key back and gives a fresh rules-only output to score silver on:

- `Bash`: Restore dev keys; rules-only silver and help
- `Bash`: List remaining provenance phrases in other files
- `Bash`: Trace source of the "our current system" quote
- `Bash`: Read the starter's data/README.md
- `AskUserQuestion`
- `Bash`: Cite data README in DECISIONS, plan, index row
- `Write`: WRITEUP.md

The file changed since I last read it. That may be my own scripted edits or yours in the editor, so I'm reading it before overwriting anything:

- `Bash`: Show WRITEUP changes versus last commit

Only my own edits from last turn, none of yours. Re-reading it and writing the new version:

- `Read`: WRITEUP.md
- `Write`: WRITEUP.md

A quick fix (your labels include 6 goals too), then length, leak scan and a last search for the old wording:

- `Edit`: WRITEUP.md
- `Bash`: Length, leftovers, leak scan, status

About 1,550 words over 117 lines, which renders a bit over 2 pages. Trimming about 15 lines from the approach, cost and goals sections without dropping any number you asked for:

- `Bash`: Trim WRITEUP to about two pages

108 lines, roughly [redacted] words of prose plus the two tables, which fits 2 pages. That last on-disk change was my own trim script. Committing and pushing:

- `Bash`: Commit, push, print full hash

Fixing my memory note, which was too broad:

- `Write`: key-provenance-wording.md
- `Bash`: Update memory index and project note
- `Bash`: Fix wording in memory index

The write-up is updated to the final measured state and pushed. Full commit hash: **`d3057b1a4d2ab248aa370701640bce6ae3d3b8da`**

**Key wording, as you chose:** we now cite the organisers' [data/README.md](data/README.md). It says dev's loops come from "our current system" ("good, not perfect") and [redacted]". It says nothing about how the [redacted] example was made, so [redacted] is never called hand-labelled. Instead we state what we observed in her key, and that's why we treat it as the closer guide. Your own labelling ("I hand-labelled 26 loops") is true and stays. The exported session logs are untouched.
- **[DECISIONS.md](ai-logs/DECISIONS.md):** last turn's rewording is now cited to the README.
- **[plan.md](plan/plan.md):** 3 lines changed.
- **[README index](ai-logs/README.md):** one row changed.
- **SCORES.md:** needed nothing. Its hits only describe your own labels.

**[WRITEUP.md](WRITEUP.md):**
- **Numbers:** LLM against rules-only.

  | | LLM | rules only |
  |---|---|---|
  | dev total | 34.3 / 64 | 32.6 / 64 |
  | circles (dev) | 33/41 (0.805) | same |
  | orgs (dev) | 0.48 | same |
  | help, your labels | 0.42 | 0.50 |
  | your loops found / closed | 0.57 / 0.35 | 0.47 / 0.42 |
  | [redacted] loops found / closed | 0.86 / 0.90 | 0.55 / 0.40 |

- **[redacted] is quoted for loops only.** The text says her circles, orgs and help aren't evidence, because rules were written after reading those misses.
- **Orgs/circles line** filled in at the HTML comment: general rules only, dev-only fixes skipped, permutation test identical.
- **Not-kept line:** `loops-v5` was within noise and added a −1; proof closure added −1s because one proof closed several asks.
- **"Where it's wrong"** recomputed on the final output: dev P 0.15 / R 0.62. Of the 24 misses, 11 are a near-by line and 5 are in chats where we output nothing. 108 of the 219 extras are in chats with no key loop.
- **Length:** 108 lines, about 2 pages.

**Three things to check when you read it:**
- **Your labels show 0.57 found, not ~0.6.** That's what the final run measured.
- **The table shows rules-only ahead** on the 7-day view, on help and on closing your labelled loops. The text says so, and keeps your [redacted]-based reason for keeping the LLM.
- **The "Expect" ranges are unchanged.** They're your estimates; adjust them if the new numbers change your view.

I've also corrected my saved note on key wording so it cites the README rather than claiming nothing is known.
