# Write-up

Model: **`nvidia/nemotron-3.5-super-vl`** (OpenRouter, paid id, reasoning off). "Dev" is the dev set and its
key; "Meera" is the public example and its key. Details: `ai-logs/SCORES.md`, `ai-logs/DECISIONS.md`.

**Which key to trust.** The organisers' data README says dev's open loops come from "our current system"
("good, not perfect") and that the hidden set is labelled by hand; it doesn't say how the example was made.
The example key gives a closing message for every done loop and has no wish or chit-chat loops; dev's has
none on its 49 done loops and counts birthday wishes. So the example is our closer guide to the hidden key,
and dev shows the kinds of error. "My labels" are 26 dev loops, 24 help actions and 6 goals I labelled.

## What I focused on, and why

Open loops (found, closed, help) are 38 of the 100 points, and the scorer is asymmetric, so I worked out
the policy from `check.py` first:

- **Status:** saying done earns p − (1 − p), saying open earns 1 − p, so say done only if **p > 2/3**.
- **Help:** a right leave earns 1, and assist or remind costs 1 when the answer was leave. So acting earns
  P(act) − P(leave) against leave's P(leave): act only if it is **more than 2× as likely as leave**.
- **Loops found** is F1, so duplicates and extras cost points.

Rules do the structure; the LLM only extracts loops and goals from lines the rules picked, and every answer
is checked (ids must be lines it was shown, owners must be in the chat, dates are parsed by our code). Chats
and goals were left at a solid baseline on purpose (dev 0.91 and 0.60) so the time went into loops.
Circles and orgs got one late pass with general rules only (work words place a colleague, kitchen and
trade words place staff and vendors, a family group named "home" goes to Home); fixes that only fit dev
were skipped, and the permutation test stays identical.

## My approach

1. **Input, contacts, groups.** IST times, a date parser for English, Hinglish and romanised Bengali, a
   dossier per person, a type per group from name cues, members and activity (cue words in JSON).
2. **Circles, orgs, chat ties.** Fixed-order circle rules with reasons, family evidence guarded against
   "is in a work group". Orgs: seeded companies plus home, others only on evidence; only people who deal
   with ME directly (1:1, @mention, small org group) are linked.
3. **Loops.** Candidates from midnight IST 14 days before the end (+1 day), with a cue (55 of 63 dev
   sources); ±4/8 lines around each, packed into ~9k-token requests (8 on dev), prompt `loops-v4`.
4. **Loop rules.** Id, chat and owner checks, dedupe, and no loops for ME's own quick questions. Every rule
   had to pass the Meera check as well as dev; three that won on dev failed it and are off.
5. **Status and help.** Done needs a closing message, confidence > 2/3 and no veto ("not yet", "later").
   Help follows the test Arjun labels with (FAQ 11 Nov): personal or the spouse's own plans → leave;
   someone else's → leave unless ME waits and it is overdue or chased without a reply → remind; ME's dated
   promise or decision → remind, or assist when the assistant can do the prep. ME's undated promises stay
   leave. The model's suggestion alone never gives assist.
6. **Goals.** Rule candidates, chat × area clusters, one LLM request, evidence ids checked, at most 6.
   The output passes `check.validate` before it is written.

**Robustness.** Cached runs are byte-identical across hash seeds and shuffled input. The hidden set renames
everyone again, so a permuted dev copy (new ids, swapped names, renamed orgs) must score the same: rules-only
gives 0 item differences, so nothing person-specific is learned from dev. 13 injected endpoint failures all
give a valid file; an endpoint that never answers ends at 20.7 min. A failed loop chunk puts out its
action-cue candidates as open / leave. The organisers rerun provider failures up to 3 times; even when every
call fails, our code still exits 0 with the rules-only output below.

| | dev /64 | dev 7-day /64 | dev loops found / closed | goals (my labels) | help (my labels) | my loops found / closed | Meera loops found / closed |
|---|---|---|---|---|---|---|---|
| LLM | **34.3** | 33.1 | 0.24 / 0.38 | 0.60 | 0.21 | **0.57** / 0.35 | **0.86 / 0.90** |
| rules only = all calls failed | 32.6 | 33.6 | 0.18 / 0.35 | 0.55 | 0.50 | 0.47 / 0.42 | 0.55 / 0.40 |

On dev the two are within noise (±4 matched loops between runs), and rules-only is ahead on the 7-day view,
on help and on closing my labelled loops. Meera's loops are the fairer test: since `loops-v4` the loop
prompt's example is invented, and my rule, set beforehand, was to keep the loops LLM only if clearly ahead
there. It was, by ~4 points on found and ~7 on closed (10 loops, one run). Meera's circles, orgs and help
are not evidence: rules were written after reading those misses.

**Against the organisers' baseline** (dev, the key as given, /56; ours from the final run):

| | circles | orgs | chats | loops found | loops closed | total /56 | $ / 1k msgs | calls | time |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 4.7 | 1.4 | 6.0 | 2.0 | 3.4 | 17.5 | $0.038 | 110 | 15.5 min |
| ours | 9.7 | 3.8 | 7.3 | 3.3 | 4.5 | **28.6** | **$0.0069** | 9 | ~70 s |

**Measured, not kept.** `loops-v5` (stricter question loops, proof closes a loop) and closing a pay/send
loop when its owner later sends a photo or link each added a −1 on my labels (one proof closed several asks).

## What it costs

Every token is priced at the named model's paid price, and a `:free` id is priced and run as paid, so we name
the paid id: it is what they run anyway. Prices: OpenRouter's list on 8 Nov ($0.15 / M in, $0.50 / M out);
tokens from the same model's `:free` id (the paid id itself was never called).

| | messages | requests | tokens in / out | $ per run | **$ per 1,000 msgs** |
|---|---|---|---|---|---|
| dev | 4,502 | 9 | 100k / 32k | $0.031 | **$0.0069** |
| 6-week set (dev × 3, built locally) | 13,506 | 10 | ~162k / ~36k | ~$0.042 | **~$0.0031** |

Full cost points need ≤ 1/4 of the baseline's $0.038 / 1k (≤ $0.0095); we are under that bar at $0.0069 / 1k
on dev and ~$0.003 / 1k at hidden size (~$0.045 a run). Loops are 93% of the cost, goals 7%, the rest is
rules ($0). Levers: the 14-day window, a cap on chats where ME is silent (dev 10 → 8 requests), and
candidate-centred chunks (1,919 lines on dev, not ~2,850 messages). I developed for $0 (`:free` ids, ~100
logged calls, a disk cache so re-scoring costs 0 requests, `--dry-run` chunk counts).

## Where it's wrong

Rates in brackets are measured on the final code. Meera is quoted for loops only. The **Expect** ranges are
my estimates, not measured.

- **Circles** (dev 33/41, 0.805). Dev's 8 errors: 4 people left as *friend* with almost nothing to read,
  2 people whose work talk outweighs a family label, 2 family sub-types
  (parent / sibling / relative) with no kin term. **Expect 20–35% wrong.**
- **Orgs** (dev 0.48). Orgs seen in few messages are missed (a company whose name never appears, a vacation
  home), and the dev key ties 7 1:1 chats to orgs where we tie the person. **Expect 0.3–0.5.**
- **Loops found** (dev P 0.15 / R 0.62; Meera P 0.82 / R 0.90). *Wrong line of a multi-message ask:* 11 of
  dev's 24 misses have an unmatched loop of ours within 3 lines (one miss plus one extra); Meera's only miss
  is this. *Missed outright:* 5 of 24, in chats where we output nothing. *Extra loops:* dev 219 of 258, half
  in chats with no key loop; Meera 2 of 11. Dev's key labels fewer loops, so dev precision is pessimistic.
  *Vague sources:* the loop prompt doesn't forbid them, so a few loops may point at "let's talk later"
  instead of the concrete message (FAQ 11 Nov; not changed before the deadline).
  **Expect recall 0.7–0.85, precision 0.4–0.6.**
- **Loops closed.** Done is under-called on purpose. Dev: 11 of 22 done loops left open (0 points), 2 of 17
  open loops called done (−1 each). Meera 9/9. **Expect ~40% of done loops left open, 10–20% of open loops
  closed wrongly.**
- **Help** (0.21 on my labels; Meera 1.00, the guard, not a test). The rules act on 43 of dev's 180 open
  loops. On my labels (6 re-judged under the FAQ test) it gets 2 of 14 assist / remind and 2 −1s, both
  assists on tasks I'd leave. ME's undated promises stay leave (1 right / 4 −1s there if reminded). **Expect most
  assists and undated reminds missed, dated reminds mostly right, and 1–2 wrong assists per 10 labels.**
- **Goals** (dev 3 of 6 matched from 4 output, F1 0.60). One folded into another, one with non-overlapping
  evidence, one not returned; runs vary by ±1 goal. **Expect F1 0.4–0.6, maybe 1 in the wrong area.**
