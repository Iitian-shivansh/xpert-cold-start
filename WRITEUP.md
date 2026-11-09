# Write-up

Model: **`nvidia/nemotron-3.5-super-vl`** (OpenRouter, paid id, reasoning off). "Dev" is the dev set and its
automated key; "Meera" is the public hand-labelled example. Details: `ai-logs/SCORES.md`, `ai-logs/DECISIONS.md`.

## What I focused on, and why

Open loops (found, closed, help) are 38 of the 100 points, and the scorer is asymmetric, so I worked out
the policy from `check.py` first:

- **Status:** saying done earns p − (1 − p), saying open earns 1 − p, so say done only if **p > 2/3**.
- **Help:** a right leave earns 1, and assist or remind costs 1 when the answer was leave. So acting earns
  P(act) − P(leave) against leave's P(leave): act only if it is **more than 2× as likely as leave**.
- **Loops found** is F1, so duplicates and extras cost points.

Rules do the structure; the LLM only extracts loops and goals from lines the rules picked, and every answer
is checked (ids must be lines it was shown, owners must be in the chat, dates are parsed by our code). Chats and goals were left at a
solid baseline on purpose (dev 0.91 and 0.60) so the time went into loops.
<!-- orgs / circles line to add -->

## My approach

1. **Input, contacts, groups.** IST times, a date parser for English, Hinglish and romanised Bengali, a
   dossier per person, and a type per group from name cues, members and activity (cue words in JSON).
2. **Circles, orgs, chat ties.** Fixed-order circle rules with reasons, family evidence guarded against
   "is in a work group". One org per seeded company plus home, others only on evidence; only people who
   deal with ME directly are linked; a group goes to its org or else its most active person.
3. **Loop candidates.** From midnight IST 14 days before the data ends (+1 day), involving ME, with a cue
   (ask, promise, deadline, money, question, date). 55 of 63 dev loop sources are candidates.
4. **Loop extraction (LLM).** Candidates with 4 lines before and 8 after, packed into ~9k-token requests
   (8 on dev), prompt `loops-v4`.
5. **Loop rules.** Id, chat and owner checks, dedupe. Every rule had to pass the Meera check as well as
   dev; three that won on dev failed it and are off.
6. **Status and help.** Done needs a closing message, confidence > 2/3 and no veto ("not yet", "later").
   Help is leave unless a table row is right on my hand labels *and* Meera's; only "a dated talk ME asked
   for → remind" is on. The model's suggestion alone never gives assist.
7. **Goals.** Rule candidates, chat × area clusters, one LLM request, evidence ids checked, at most 6.
   The output is checked with `check.validate` before writing.

**Robustness.** Cached runs are byte-identical across hash seeds and shuffled input. A permuted dev copy
(new ids, names, org names) gives identical rules-only output, so nothing is hard-coded. 13 injected
endpoint failures all give a valid file; an endpoint that never answers ends at 20.7 min. A failed loop
chunk puts out its action-cue candidates as open / leave, so all calls failing gives the rules-only result.

| | dev /64 | dev 7-day /64 | dev loops found / closed | goals (my labels) | help (my labels) | Meera found / closed | Meera /74 |
|---|---|---|---|---|---|---|---|
| LLM | 34.1 | 32.9 | 0.25 / 0.38 | 0.60 | 0.42 | **0.86 / 0.90** | 51.5 |
| rules only = all calls failed | 32.1 | 33.2 | 0.18 / 0.35 | 0.55 | 0.50 | 0.55 / 0.40 | 40.1 |

On dev the two are within noise (±4 matched loops between runs). Meera, our only hand-labelled test, was
the loop prompt's example until `loops-v3`, so it proved nothing. `loops-v4` uses an invented example, and
I set the rule beforehand: keep the loops LLM only if it is clearly ahead on Meera. It was, by ~4 points on
found and ~7 on closed (10 loops, one run).

## What it costs

OpenRouter list price for the paid id on 8 Nov ($0.15 / M in, $0.50 / M out), with token counts from the same
model's `:free` id. The paid id itself was never called.

| | messages | requests | tokens in / out | $ per run | **$ per 1,000 msgs** |
|---|---|---|---|---|---|
| dev | 4,502 | 9 | 100k / 32k | $0.031 | **$0.0069** |
| 6-week set (dev × 3, built locally) | 13,506 | 10 | ~162k / ~36k | ~$0.042 | **~$0.0031** |

On dev, loops are 88k + 32k tokens, $0.029 (93%); goals 12k + 0.7k, $0.002 (7%); everything else is rules,
$0. The hidden set (~17k messages) should cost ~$0.045. Levers: the **14-day window** (3× the messages:
8 → 9 requests); the **cap on chats where ME is silent** (last 5 money / deadline / ask candidates; dev
10 → 8 requests, 6-week 15 → 9); **candidate-centred chunks** (1,919 lines on dev, not ~2,850 messages
of whole chats).

Not `:free`: its limits are per account and the organisers score once on their key, so a quota 429 would
risk ~14 dev points to save ~$0.045. I developed for $0: `:free` ids only (about 100 logged calls), a disk
cache so re-scoring costs 0 requests, chat / chunk slices, and `--dry-run` chunk counts.

## Where it's wrong

Rates in brackets are measured on the current code. Meera's key is hand-labelled like the hidden one, so it
guides the rates; dev's automated key shows the kinds of error. The **Expect** ranges are my estimates
between Meera and dev, not measured (Meera has only 7 people and 10 loops).

- **Circles** (dev 32/41, Meera 4/7). Dev's 9 errors: 5 people put in *friend* on thin evidence, 4 family
  sub-types (parent / sibling / relative). Meera: child → relative, staff → relative, vendor → friend.
  **Expect 20–35% wrong.**
- **Orgs** (dev 0.47, Meera 0.17). Orgs seen in few messages are missed (a vacation home and a small
  company on dev, home on Meera), home's members differ, and Meera gets one extra org. **Expect 0.3–0.5.**
- **Loops found** (dev P 0.16 / R 0.68; Meera P 0.82 / R 0.90). *Wrong line of a multi-message ask:* 11 of
  dev's 20 misses have an unmatched loop of ours within 3 lines (one miss plus one extra); Meera's only miss
  is this. *Missed outright:* 5 of 20, in chats where we output nothing. *Extra loops:* dev 234 of 277, half
  in chats with no key loop; Meera 2 of 11. Dev's key labels fewer loops, so dev precision is pessimistic.
  **Expect recall 0.7–0.85, precision 0.4–0.6.**
- **Loops closed.** Done is under-called on purpose. Dev: 11 of 24 done loops left open (0 points), 4 of 19
  open loops called done (−1 each). Meera 9/9. **Expect ~40% of done loops left open, 10–20% of open loops
  closed wrongly.**
- **Help** (dev 0.42 on my labels, Meera 0.40). Leave-biased: dev catches 2 of 12 assist / remind (0 of 9
  assists) with no wrong ones; Meera 0 of 3. **Expect to miss 80–100% of assists and most reminds,** with
  almost no −1s.
- **Goals** (dev 3 of 6 matched from 4 output, F1 0.60; Meera 2/2). Dev: one goal folded into another, one
  with evidence that doesn't overlap the label (a miss plus an extra), one not returned. Areas were right on
  this run; the risk is neighbours like home vs finances. Runs vary by ±1 goal.
  **Expect F1 0.4–0.6: 1–2 extra goals of ≤ 6, maybe 1 in the wrong area.**
