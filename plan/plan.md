# Cold Start — Build Plan

> Goal: a **deterministic-first** program that reads ~6 weeks of one person's WhatsApp and writes a
> valid, high-scoring `output.json`, on time and on budget, then a write-up and AI logs that show
> careful engineering.
>
> Deadline: **12 Nov 2026, 23:59 IST**. Aim to submit a solid version by **11 Nov**. Several
> submissions are allowed and the latest one counts.
>
> This file is safe to commit: it contains statistics about the dev set but no message text or
> names from it.

---

## 0. TL;DR — the strategy in 10 lines

1. **Rules do most of the work:** people, circles, organisations and chat ties come from a contact graph, name cues, group typing and the seed (34 of 100 pts).
2. **The LLM's role is small and controlled:** it is an extractor and classifier for open loops and goals, and it only sees **pre-filtered, compressed** text. Each decision it makes is checked by a rule afterwards.
3. **Open loops are scored only on the last two weeks**, and loops raised earlier count on neither side. The cutoff is fixed (FAQ): **midnight IST at the start of the day 14 days before the data ends**. So the LLM only extracts loops whose source is on or after that cutoff (plus one day of margin); the earlier weeks are context only. This is the biggest cost lever.
4. **Skip noise:** groups where Arjun never speaks and is never @-mentioned produce almost no loops. In dev, 51 of 64 groups are like this.
5. **The scorer is asymmetric, so the policy should be too:** say `done` only when P(done) > 2/3. Choose `remind` or `assist` over `leave` only when that action is at least twice as likely as `leave`. `leave` and `open` are the safe defaults.
6. **Never over-create organisations** and never link non-core people to them. The org score is Σ Jaccard / max(#ours, #theirs).
7. **Deterministic execution:** temperature 0, versioned prompts, sorted inputs, "now" taken from the data, and deterministic post-processing. `seed` is sent where the model accepts it but never relied on: the organisers run the code **once**, and many providers ignore `seed` (FAQ). Stability comes from the rule layer, not the model.
8. **It always writes a valid file:** a `--no-llm` mode, a fallback for each stage, a deadline guard, and self-validation through `check.validate` before writing.
9. **Avoid overfitting:** the dev labels are noisy and the hidden set is renamed. Hard-code no names or ids, and run a renaming/permutation test to prove it.
10. **Make the logs and write-up show judgment:** every change is measured, regressions are rejected with reasons, and the write-up's error estimates come from real error analysis.

---

## 1. What is being judged (from the site, README, check.py)

| Part | Pts | How it's scored (exact) | Implication |
|---|---|---|---|
| Circles | 12 | Share of *labelled* people with the right circle; seed people excluded | Only "placed" people count (51 in dev, 41 after removing seed). Focus on people with 1:1 chats and active senders |
| Organisations | 8 | Ours↔theirs paired 1:1 greedily by Jaccard of {chats tied} ∪ {people linked}; score = Σ Jaccard / **max(#ours, #theirs)** | Extra orgs hurt. Linking clients or random group members to an org hurts |
| Chats | 8 | Share of *their* chats tied to the right person, or to our org that is paired with theirs | Groups that aren't org groups are unscored, but tying them to an org pollutes that org's Jaccard, so **tie them to a person** |
| Goals | 8 | F1; a match needs the **same area** and **≥1 shared evidence msg**; seed goal excluded | Precision matters. Several evidence ids per goal raise match odds at no cost. ≤10 goals |
| Loops found | 14 | F1; a match needs our `source_msg` ∈ their accepted `source_msgs`, matched 1:1 | Duplicates are false positives, so **dedupe hard**. Pick the right source message |
| Loops closed right | 14 | For each matched loop: right status +1; we say done/dropped when it's open **−1**; we say open when it's done 0; ÷ #their loops | Default to `open`; say `done` only when confident and with a closing message |
| Where to help | 10 | For each of their *open* labelled loops: right action +1; assist/remind when theirs is `leave` **−1** | Default to `leave` |
| Cost | 12 | $ per 1,000 messages, organisers' key, every token counted | Window, filter, compress, batch, cheap model |
| Write-up | 7 | Human-judged; "be honest rather than modest or bold"; compared with real hidden errors | Measure error rates; don't guess them |
| Runs with one command | 7 | Clean Linux container, no internet except the LLM endpoint, ≤30 min | Stdlib Python, LF line endings, exec bit, timeouts, fallbacks |

### 1.1 Decision math (put this in the write-up; it shows understanding)

- **Status.** Let p = P(truly done). EV(say done) = p − (1−p) = 2p − 1. EV(say open) = (1−p)·1 + p·0 = 1 − p.
  So say done only if **2p − 1 > 1 − p ⇔ p > 2/3**. The same holds for `dropped`.
- **Help.** EV(leave) = P(leave). EV(remind) = P(remind) − P(leave). Choose remind only if
  **P(remind) > 2·P(leave)**, and likewise for assist. When unsure, `leave`.
- **Loops found.** This is F1, so every spurious or duplicate loop costs precision. A loop raised before
  `loops_scored_from` is ignored on both sides, so extracting there costs money and earns nothing.

### 1.2 Dev-set facts that shape the design (measured)

- 4,502 msgs, 138 chats, 286 people; 727 msgs from ME. Kinds in dev are `text`, `image_caption` and `document`, but the hidden set can also contain `voice_transcript`. **`quoted_id` is null everywhere, in dev and hidden (FAQ): build nothing that depends on quotes.** The hidden set has about 50 `voice_transcript` messages in ~17,000; treat them as ordinary text.
- 472 messages are bare media placeholders (`[photo]`, `[video]`). They carry no text but **can be closure evidence**, for example a payment screenshot after "pls pay".
- **Loops:** 74 rows but only **63 unique sources** (the dev key has duplicates). 63 of 74 come from **1:1 chats**, and **42 of 74 from the spouse chat**. Most sources are messages from the other person, not from ME (16 from ME). Status: 49 done, 25 open. `closing_msgs` are all empty, so closure can't be learned from labels.
- **Orgs:** 7 in dev: 3 companies (two seeded, one similar-named), one company Arjun *helps*, an office workspace, home, and a vacation home. 47 of the 82 labelled chat ties go to orgs, 35 of them to one company (client groups named like `<Brand>: <Org> - …`, plus community groups).
- Contact names carry strong cues: org suffixes or acronyms ("… <ORG>", "… Home", "… Office"), business words ("Traders", "Trading Company", "sir … yoga"), shared surnames with ME, client-brand tokens.
- Naive baseline: **5.4 / 56** on dev (circles 0.12, orgs 0.01, chats 0.48, loops 0).
- Size: the hidden set has **~17,000 msgs** (FAQ). Its last two weeks are ~5,500 msgs; after dropping silent groups and media placeholders, ~3,000 msgs (~70–90k tokens) need the LLM.

### 1.3 Dev labels are noisy, so don't overfit

- The dev loops come from "our current system" ("good, not perfect"), while the hidden set is **labelled by hand** (both from the organisers' `data/README.md`; it says nothing about how the Meera example was made). Dev quirks such as one message spawning 7 loops, owners left null, or "wish X happy birthday" loops may **not** be in the hidden key.
- For internal scoring, keep **two views**: the raw dev key, and a **deduped** copy (unique source sets) for true precision and recall.
- Build small **silver labels** by hand for what dev doesn't label: goals (~8–10) and help actions for the ~25 open loops. Use the example's `why` style. Keep them in `data/` (gitignored).

---

### 1.4 Organiser answers (FAQ, 4, 8, 10 and 11 Nov) that change the plan

| Question | Answer | What changes |
|---|---|---|
| Models and providers | Scoring runs through **OpenRouter**; any listed model, named by its exact id. `json_object` and `seed` support depend on the model. **They run the code once**, and many providers ignore `seed`. | Develop and test on OpenRouter. Feature-detect `json_object`. Never rely on `seed`; determinism comes from the rule layer. Put the exact model id in the write-up. |
| `loops_scored_from` | **Midnight IST at the start of the day 14 days before the data ends.** The code never sees it; list every loop and the checker drops earlier ones. Earlier weeks are context. | Compute the cutoff exactly and extract only from it (with a 1-day margin). `window_sim` should use the same midnight-IST rule. |
| `voice_transcript`, `quoted_id` | ~50 voice transcripts in ~17,000 messages, treated as text. **`quoted_id` is null everywhere**, dev and hidden; the brief was wrong. | Hidden size is ~17k, not 15k. Build nothing that depends on quotes; the existing quote handling is harmless but is dead code. |
| Keys or credits for testing (8 Nov) | **No.** Candidates pay for their own testing; working cheaply is part of the challenge. Suggested: test on a small slice of dev, cache responses to disk, batch calls, use free or cheap OpenRouter models. **They score with their own key.** | Already how we work: `--loop-chats` / `--max-chunks` / `--dry-run` slices, the `.cache/llm/` replay (0 requests), ~9k-token multi-chat chunks, `:free` ids for development. Show this with numbers in the write-up. Their single shared key was why we named the paid id (D14); since 10 Nov a `:free` id is run as paid anyway (next rows). |
| Which AI tools count for `ai-logs/` (8 Nov) | Any tool is fine; put in whatever transcript the tool exports. **The logs are read to see how you work, not to count how much AI you used.** | Keep the logs verbatim and the README index honest about who found what; the steering decisions are what's being read. |
| Cost scoring (10 Nov) | Every token is priced at the **paid price of the named model**; a `:free` id is priced and run as paid, so free-tier limits never apply. **Full 12 points at ≤ 1/4 of the baseline's $0.038 / 1k messages (≤ $0.0095)**, then a log scale up to 4× the baseline, and cost points are **multiplied by the share of quality points**. | D14's free-tier reason for the paid id no longer holds; we name the paid id because it is what they run anyway. We are under the full-points bar ($0.0069 / 1k on dev, ~$0.003 / 1k at hidden size), so no cost work is needed; quality points also lift the cost score. |
| Baseline (10 Nov) | The organisers' baseline on dev (/56): circles 4.7, orgs 1.4, chats 6.0, loops found 2.0, closed 3.4, **total 17.5**; **$0.038 / 1k messages, 110 calls, 15.5 min.** | A comparison table in the write-up, our side from the final run: 28.6 / 56 on the same key, $0.0069 / 1k, 9 calls, ~70 s. |
| Retries (10 Nov) | Runs that fail because of the provider are **rerun up to 3 times**. | Nothing to change: when every call fails our code still exits 0 with a valid rules-only output (D15). Note that such a run looks successful from outside, so the submission note asks them to rerun if the provider failed. |
| How help is labelled (11 Nov) | **Arjun labels help himself, with a test:** someone else owns it and is handling it → leave, but if ME is waiting and it is overdue (past its due date, or ME already chased once with no reply) → remind. The spouse's own plans / conversations → leave; something ME promised the spouse is like any ME promise. ME promised something or must decide, and forgetting costs him → remind; if the assistant can move it forward itself (find options, draft, book, compare, collect info) → assist, with a next step and needs_yes when it would send / pay / book. Personal, emotional or trivial → leave. | D22: the help table follows the test (new `spouse_own` row, chased-without-reply counts as overdue, `waits_overdue` / `assist_cue` / `me_dated` act). Guard: Meera's help labels must not get worse (0.40 → 1.00); my dev labels predate the test, so they are information only (0.42 → 0.29; 0.21 after re-judging the 6 `me_undated` loops under the test, 2 changed). ME's undated promises (`me_undated`) stay leave: nothing shows that forgetting costs him, and it is 1 right / 4 −1s on my re-judged labels. |
| Vague messages (11 Nov) | A vague message ("let's talk later") is **never a loop source**. | `loops-v4` does not say this (its not-loops list stops at small talk and casual plans settled on the spot). Not changed in the freeze: a prompt change re-sends every chunk (9 requests) and needs a full re-measure (D22). |

---

## 2. Rules and requirements checklist (failing any of these is costly)

- [ ] `run.sh <input_dir> <output.json>`. Keep the interface **identical**. Finish in < 30 min, budgeting ~10 min.
- [ ] Clean Linux container with **no internet except the LLM endpoint** and **nothing to install**, so use **Python stdlib only** and stay compatible with **Python 3.9**. Locally you have 3.14, so avoid `match`, `X | Y` runtime types, `datetime.UTC` and similar.
- [ ] Read `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` from the environment. **Send nothing anywhere else.** No telemetry, no other downloads.
- [ ] Scoring goes through **OpenRouter** (FAQ). Name the exact OpenRouter model id in the write-up and the form; that is the model they run. Test the same way: `LLM_BASE_URL=https://openrouter.ai/api/v1` with your own OpenRouter key.
- [ ] No fine-tuned or self-hosted models. Rules, regexes, embeddings and small local libraries are allowed. Embeddings would mean an extra endpoint the organisers may not support, so **avoid them**.
- [ ] **Never commit data.** That covers `data/`, `*.zip`, `usage.jsonl`, `output.json`, the LLM cache, silver labels, and **raw message text inside `ai-logs/`** (see §8).
- [ ] Repo: code + `run.sh` + `WRITEUP.md` (≤ 2 pages) + `ai-logs/`. If private, add **rmaslunia** as a collaborator.
- [ ] Windows gotchas: `run.sh` must have **LF** line endings and the **exec bit**. Add a `.gitattributes` with `*.sh text eol=lf` and `*.py text eol=lf`, and run `git update-index --chmod=+x run.sh`.
- [ ] Submit form: name, registered email, repo, **commit hash**, **model name**, notes. The commit you name is the one graded.
- [ ] Solo work only. Delete the data after the challenge.
- [ ] Check the **FAQ daily**. Ask the organisers questions through the form.

---

## 3. Architecture

```
run.sh ──► python3 -m coldstart <in> <out>
              │
   ┌──────────┴─────────────────────────────────────────────────────────────┐
   │ 0 load + normalise  (ids, IST times, text clean, turns, ME handle)     │  rules
   │ 1 contact graph     (person dossiers, group typing, surnames, cues)    │  rules
   │ 2 organisations     (seed aliases, acronyms, home/farm/office cues)    │  rules
   │ 3 circles           (seed → hard rules → propagation → [LLM tiebreak]) │  rules (+tiny LLM, optional)
   │ 4 chat ties         (1:1→person, org groups→org, other groups→person)  │  rules
   │ 5 loops: window → candidates → chunk → LLM extract → verify → dedupe   │  rules + LLM (main spend)
   │ 6 status policy     (closure cues, p>2/3 rule)                         │  rules (+LLM signal)
   │ 7 help policy       (decision table, leave-by-default)                 │  rules (+LLM signal)
   │ 8 goals             (aspiration candidates → topic clusters → LLM)     │  rules + LLM (small)
   │ 9 validate + repair + write (sorted, check.validate, never invalid)    │  rules
   └────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Repo layout

```
cold-start/
  run.sh                      # unchanged interface: exec python3 -m coldstart "$1" "$2"
  coldstart/
    __main__.py               # CLI: <in> <out> [--no-llm] [--cache DIR] [--debug DIR]
    config.py                 # ALL thresholds, windows, model params in one place
    io.py                     # read jsonl/seed, write output
    text.py                   # normalisation, emoji/zero-width strip, tokenise, script detection
    timeparse.py              # deterministic relative dates in IST (kal/parso/Friday/2nd Sep…)
    lexicons/*.json           # cue lists (en + Hinglish + Bengali roman + Devanagari/Bengali script)
    graph.py                  # person dossiers, chat membership, group typing
    orgs.py
    circles.py
    ties.py
    loops/
      window.py  candidates.py  chunk.py  extract_llm.py  extract_rules.py
      verify.py  status.py  help.py  dedupe.py
    goals.py
    llm.py                    # wraps starter llm.py: retries, JSON repair, cache, budget/deadline guard, threads
    prompts/*.txt             # versioned prompt files; prompt hash goes into the debug log
    validate.py               # calls check.validate; repairs or drops bad items
  eval/
    evaluate.py               # check.score + P/R, confusion matrices, FP/FN dumps → data/reports/
    window_sim.py             # add loops_scored_from to a COPY of dev answers (last 7 days) to mimic hidden scoring
    dedupe_key.py             # deduped copy of the dev key
    permute.py                # rename/permute ids & names → proves no hardcoding
    determinism.sh            # run 3×, diff outputs
  tests/                      # unit tests: timeparse, lexicons, dedupe, policy tables (synthetic strings only)
  WRITEUP.md  ai-logs/  plan/  .gitattributes  .gitignore
```

Make everything a **pure function of the input**. Use no `datetime.now()`: "now" = max message `ts`.

---

## 4. Module designs

### 4.0 Load and normalise
- Parse into dataclasses. Convert `ts` to an IST datetime (`timezone(timedelta(hours=5, minutes=30))`, which works on 3.9).
- `text.clean`: NFKC, strip zero-width characters (some chat names are just `\u200e`), collapse whitespace, lowercase for matching. Keep the original for prompts.
- **Turns:** merge consecutive same-sender messages within 3 min ("Pls" + "pay 1200"). Keep every message id; the *key* message of a turn is the one carrying the verb or amount.
- **ME's @handle:** groups contain `@<digits>` mentions. ME's handle is the one most often followed by an ME message in the same chat within N minutes. This is deterministic and makes "addressed to ME" detectable.
- Media: `[photo]`/`[video]`/`[document]` become `MEDIA` tokens. Captions and document filenames are kept as text.

### 4.1 Contact graph and dossiers (feeds circles, orgs, ties)
For each person: all `sender_name` variants, the 1:1 chat name, groups and their sizes, message counts both ways, ME-reply ratio, first and last seen, the vocabulary they use, kinship terms ME uses towards them, and @mentions.

**Group typing.** Each group gets a score vector over {`family`, `friends`, `work_internal`, `work_client`, `community`, `home_ops`, `other`} from:
- name cues: family/fam/siblings/sisters/cousins/"& husbands" → family; kitchen/carpool/flat-number patterns/"home" → home_ops; ops/operations/team/internal/finance + org alias → work_internal; `^<Brand>\s*[:x×<>-]\s*<OrgAlias>` → work_client; circle/community/forum/connect/founders/network → community;
- member composition: the share with ME's surname (ME's surname = last token of ME's `sender_name`), seed-circle members, members already typed;
- size and ME activity: large + ME silent → community.

### 4.2 Organisations (8 pts). Precision over recall.
1. **Seeded orgs** → `company / work / owner`. Build **aliases** from the seed name: the exact name, a case-folded and space-stripped form, **initials of CamelCase or multi-word names**, `name.com` and domain forms, and the first token if distinctive. Assign groups whose name contains an alias.
2. **Same-stem orgs:** another group or contact name containing an alias stem plus a different suffix ("<Org> Labs"-style) **may** be a separate org. Create it only if ≥2 chats or people support it. Otherwise merge it into the parent.
3. **Other companies:** a group name like `<Name> operations|ops|team` whose `<Name>` is not a client brand → company, work, role `helper` when ME is a minority participant, `owner` when ME runs it.
4. **Home** (residence, home, owner): always create one. Members: home_ops groups plus contacts with a "Home" suffix or domestic-staff cues.
5. **Vacation home** (farm/farmhouse/villa/"beach house"), **Office/workspace** ("office", "desk", "co-work"), **society** (society/RWA/residents/association), **school** (school/PTA/"class N parents"): create each only when evidence exists.
6. **Links:** `runs` only for people classified colleague or partner of that org. `supports` only for staff. **Never link clients, vendors, or every group member**: their key links only core people, and extra members lower the Jaccard.
7. Org `type/side/role` aren't scored by `check.py`, but humans read them, so fill them sensibly.

**Done when:** dev org score ≥ 0.6, with no more orgs than evidence supports.

### 4.3 Circles (12 pts). Rules first, then propagation, then an optional LLM tie-break.
Apply in priority order, each producing (circle, confidence, reason):
1. **Seed** → fixed. These are also anchors for propagation.
2. **Spouse (exactly one).** Among 1:1 partners: same surname as ME, or co-member of family and home_ops groups; the highest two-way volume; endearment, household or kids vocabulary. Take the argmax above a threshold.
3. **Staff:** name cues (driver, maid, cook, didi/bhaiya + home context, guard, "Home"/"Office" suffix), domestic Hinglish vocabulary, membership of home_ops groups. Add `looks_after` when a staff member's messages name a child or say "baby/bachcha/school pickup".
4. **Vendor:** business tokens in the contact name (traders, trading, company, enterprises, pvt, ltd, store, studio, "sir" + service word: yoga/tuition/classes/coach), plus quote/invoice/GST/rate/advance vocabulary.
5. **Client:** non-internal members of work_client groups, especially those whose name contains that group's brand token, and 1:1 chats with campaign or ROI vocabulary.
6. **Colleague:** members of work_internal groups, or names carrying an org alias or suffix. **Partner:** external company + collaboration vocabulary (call, partnership, pilot), low volume, usually ME-initiated scheduling. Hard, so this is an LLM tie-break candidate.
7. **Family:** shared surname, or kinship address terms (mom/maa/mummy/papa/dad → parent; bhai/bro/sis/didi + sibling group → sibling; bhabhi/jiju/saasu/sasur/spouse's surname → in-law; chacha/mama/mausi/bua/cousin/large-family-group member → relative; child → mentioned with school, tuition or a driver, or "beta").
8. **Friend:** default for members of friends groups and 1:1 chats with a casual, non-business tone.
9. **Propagation:** for people still undecided, take a weighted vote from typed groups and anchors (a member of three family groups → relative).
10. **Optional LLM tie-break.** Only for *scorable-looking* people (has a 1:1 chat or ≥5 messages) whose rule margin is low. Batch 25 dossiers per call (names, group names, 5 short message snippets each). The output is an enum plus confidence, accepted only if the rules are undecided. **Keep it only if it improves the dev score in an ablation**, and record the result in the write-up.

**Done when:** dev circles ≥ 0.75 on the 41 scored people, with a confusion matrix saved.

### 4.4 Chat ties (8 pts)
- 1:1 → the other person (the default, and right ~85% of the time in dev).
- Group typed work_internal or work_client with an org alias → that org. home_ops → Home. Farm, office or society cues → that org.
- **Every other group → the most active non-ME participant**: a family or friend head, or the spouse if present. This is unscored, but it keeps org Jaccard clean.
- Optional: a 1:1 chat whose person isn't "placed", whose contact name carries an org suffix, and whose content is about that org → the org. Measure before keeping it.

**Done when:** dev chats ≥ 0.85.

### 4.5 Open loops (38 pts in total). The core.

**a) Window.** The hidden key's `loops_scored_from` is **midnight IST at the start of the day 14 days before the data ends** (FAQ), and the code never sees it. So compute it: `cutoff = 00:00 IST of (IST date of max ts − 14 days)`, then extract loops with source ≥ `cutoff − 1 day` (margin; configurable). Loops before the cutoff are dropped by the checker, so listing them costs tokens and earns nothing. Messages before the window are still used as **context** (e.g. what an ask refers to), and closure messages are taken until the end.

**b) Candidate detection (rules, tuned for high recall).** In the window, flag messages that are:
- **Requests to ME**, in a 1:1 chat or a group where ME is @mentioned or named: pls/please/kindly/can you/could you/send/share/pay/order/book/call/check/lmk/bhej(o|do)/kar do/dena/de do/batao/bolo/chahiye/lagbe/pathao/koro…, plus `?`.
- **Commitments by ME or by others to ME:** I'll/I will/will do/will send/on it/let me/shall/by <day>/tomorrow/kal/aaj/tonight/kar dunga|dungi/bhej dunga/de dunga/ho jayega/korbo/pathabo/debo…
- **Deadlines:** due/deadline/before/by + a date or weekday/last date/expires/renewal.
- **Questions/decisions:** should we/what do you think/which one/kya karna hai/confirm.

Skip forwards, greetings, bare-emoji messages and bare media, and **groups where ME is silent and never @mentioned** (configurable allow-rules: family-event deadlines). Lexicons live in `lexicons/*.json`, which makes them easy to change in the live correction.

**c) Chunking and compression.** *(Update after S6: on free models the limit is requests, not tokens. Pack candidates into **fewer, bigger chunks centred on the candidates** (each candidate with a few messages of context either side, several chats per request), not whole chat windows. On dev, whole candidate chats would be ~2.85k of 4.5k messages.)* Original plan: for each chat that has ≥1 candidate, send the window's transcript in chunks of ≤ ~120 messages / ~4k tokens with 15-message overlap. One line per message:
`M01234|25 14:57|S2|Pls pay 1200` (short sender aliases, `ME` kept, URLs → `<url>`, bodies cut to 300 chars, media → `[photo]`). Mark candidate ids with `*`. The header gives the chat type and the counterpart's circle from Stage 3, which helps with owner and help decisions.

**d) LLM extraction (temperature 0, JSON output; `seed` sent but not relied on).** The prompt holds the challenge's own definitions (commitment/followup/deadline/question; done/dropped; assist/remind/leave and their "asks before anything leaves the phone" rule), **few-shot examples taken only from the public Meera example** and never from dev data, and strict output rules: `source_msg` must be a listed id; prefer the message where the ask or commitment is made; `closed_by` must be a later id; give a confidence of 0–1 for the status and the help action; one loop per real-world task.

*Birthday/anniversary wishes (S6 note):* they stay **candidates** (`LOOP_OCCASIONS`), but loops for them are **not output by default**. Output goes behind a separate flag, off by default. The dev key's "wish X" loops come from the organisers' current system, the public example has none, and the hidden set is labelled by hand (`data/README.md`).
Output per loop: `{source_msg, type, owner, title, due_text, status, closed_by, status_conf, help_action, help_conf, next_step, needs_yes}`.

**e) Deterministic verification.**
- Ids exist, in the right chat, and `closed_by` is after `source_msg`. Owner ∈ {ME, a chat participant}. Due: parse `due_text` with `timeparse` relative to the source timestamp in IST, and don't trust LLM-computed dates.
- **Dedupe:** same `source_msg`; or same chat, same owner, token-overlap of titles ≥ 0.6, within 48 h → keep the earliest well-formed one. Merge loops whose source sets overlap.
- **Source choice:** for a request followed by ME's acceptance, pick the **request** when someone else asked and the **commitment** when ME volunteered. Check against dev which choice matches more often.
  *(S9 result, D9: the request variant matches the dev key more often, 31 asks vs 8 replies, 6 to 2 on strict ask/accept pairs; built in `coldstart/loops/verify.py` with group-owner and dedupe rules, each measured on cached replies with `eval/loops_lab.py` and checked against the public example.)*

**f) Status policy (asymmetric).**
- `done` only if `closed_by` exists **and** (it contains a closure cue — done, paid, sent, booked, ordered, received, ho gaya, kar diya, bhej diya, hoye geche — or it's a MEDIA reply from the owner after a pay/send request) **and** `status_conf ≥ τ_done`. Tune τ on dev; the start point follows from p > 2/3.
- `dropped` only with explicit cancel cues (never mind, no need, cancel, rehne do, chhodo, lagbe na, coach gave me one) **and** high confidence.
- Otherwise `open`.
  *(S10 result, D10: built in `coldstart/loops/policy.py`. Cues **veto** a done ("not yet", "later", a bare ok to a non-question) rather than being required: requiring them cost 3 right dones on dev for 1 false one, and most of the model's no-cue dones are real closures. The dev key's done→open misses mostly have no visible closure at all, so they are left alone. Thresholds 2/3 in `config.py`.)*

**g) Help policy (a decision table, leave by default).**

| Situation | Action |
|---|---|
| Owner ≠ ME (someone else promised it) | `leave` |
| Personal/emotional/relationship (talk to me, health, condolence, a kid's behaviour) | `leave` |
| ME owns, only ME can decide, a date exists | `remind` at due − 1 day 10:00 IST (or +2 h if due today) |
| ME owns, and the assistant can do the private, reversible prep (find options, draft a reply, compare, collect links, make a calendar entry) | `assist`, with `next_step` in one line and `needs_yes = true` if the next step sends, pays, books or contacts someone |
| ME is waiting on someone else and it's overdue vs. their promise | `remind` |
| Otherwise / LLM help_conf low | `leave` |

The LLM's suggestion counts only when it agrees with the table, or when the table is undecided and `P(action) > 2·P(leave)`.
*(S10 result, D10: the table is in `policy.decide`. It matches all 5 of Meera's help labels. Dev is scored against the user's hand labels in `data/silver/help.json` with `eval/help_labels.py`: 0.25 on dedup after adding two rows (a talk with a date → remind; ME's own question → leave) and reading assist words from the title only.)*

**h) No-LLM fallback.** Candidates plus templates become loops (e.g. "Pay …", "Send …"), with status from closure cues and help from the table. Precision is lower, but the run stays fully deterministic and always valid.

**Done when:** on dev, measured on the **deduped key**, loops-found F1 ≥ 0.5 and closed-right ≥ 0.4. Also check the **window-sim** score (dev scored from midnight IST 7 days before its end, the same rule as the hidden key).

### 4.6 Goals (8 pts)
1. Candidates over the **whole** input, rules only: ME-authored or ME-addressed messages with aspiration or plan cues (goal, target, plan, want to, by <month>, next year, saving, invest, portfolio, marathon, gym, diet, trip, tickets, renovation, admission, launch, expand, hire, raise…), plus recurring topics (≥3 distinct days or ≥2 chats).
2. Cluster deterministically by keyword and entity overlap (stdlib Jaccard) into ≤ ~15 topics.
3. One LLM call: for each cluster, return a goal or "not a goal", with `area/type/horizon` and 2–6 **evidence ids chosen from that cluster** (verified). Ask it to be conservative: a goal is something Arjun is working towards, not a one-off errand.
4. Keep ≤ 8 goals, ranked by evidence breadth and confidence. Include the seed goal with its evidence; it's excluded from scoring, so including it is harmless. *(Changed in D13: not included. check.py ignores it only when its evidence overlaps the key's; with other ids it is a false positive.)*

**Done when:** silver-label F1 ≥ 0.5, and each goal is readable and correct by inspection.

### 4.7 Validate, repair, write
Use sorted, stable ordering. Run `check.validate`. On any error, drop or repair the offending item; never write an invalid file. If anything throws, write the best partial result, and as a last resort the naive baseline. `help` goes only on `open` loops. `remind_at` is ISO with `+05:30`.

---

## 5. LLM usage: minimal, controlled, cheap

### 5.1 Determinism
`temperature=0`, `seed` sent where the model accepts it (but the organisers run once and many providers ignore it, so never rely on it), prompt files versioned and hashed, inputs sorted, the same chunking every run, JSON parsing with a repair fallback, and **every LLM output checked by rules**. Store the raw responses in `--debug` mode, which shows exactly what happened. Expect minor provider non-determinism; the rule layer absorbs it. `eval/determinism.sh` runs 3 times: the rule-only stages must be byte-identical; the LLM stages are compared by score spread, not bytes.

### 5.2 Cost plan (target well under $0.01 per 1,000 messages with a mini-class model)

| Stage | Input | Est. tokens (hidden, ~17k msgs) |
|---|---|---|
| Loops (from the cutoff, filtered chats, compressed) | ~3k msgs × ~25 tok + ~1.2k-token prompt × ~40 chunks | ~120–150k in, ~25k out |
| Goals (one call or a few) | ~300–600 candidate lines | ~20k in, ~3k out |
| Circle tie-break (optional) | ~60 dossiers | ~20k in, ~2k out |

Sending everything naively would be ~450k+ tokens. This plan is about **3× cheaper** and more precise. Report the real figures from `usage.jsonl` in the write-up as $/1k msgs by stage.

### 5.3 Model choice
- Use the starter `llm.py` (it logs tokens to `usage.jsonl`). Add retries with backoff, timeouts, `response_format={"type":"json_object"}` with feature-detection and a fallback (support depends on the model, not the organisers), a thread pool (6 workers), and a **deadline guard**: after ~20 minutes, stop calling the LLM and use the rule fallback for the remaining chunks.
- Scoring runs through **OpenRouter** (FAQ): any model it lists can be named, by its exact OpenRouter id. **Development uses free models only** (`:free` ids, $0): cache every response in `.cache/`, iterate on a subset of chats, and keep rule work LLM-free, because free models have low per-minute and per-day request limits. At submission, name either the `:free` id ($0, but at the mercy of rate limits in their single run) or the paid id of the **same model** (same weights, more reliable, paid by the organisers). Compare 2–3 models that have free variants and handle Hinglish well. Pick the **cheapest one within ~1 point of the best**, and test `json_object` and `seed` behaviour **on that exact model**. OpenRouter can also report each call's cost in the response, which makes the $/1k msgs figure exact.
- Never ship the LLM cache, and never read a cache during scoring. Cache in `.cache/` (gitignored) for dev iteration only.

---

## 6. Evaluation harness (build this on day 1, before any model work)

- `eval/evaluate.py data/dev out.json` → the official `check.score`, **plus** loops precision/recall separately, a circle confusion matrix, org pairings with Jaccard, and FP/FN loop dumps with context lines → `data/reports/` (gitignored).
- `eval/dedupe_key.py` → a deduped dev key to give a truthful F1.
- `eval/window_sim.py` → a copy of the dev answers with `loops_scored_from` = midnight IST at the start of the day 7 days before dev ends: the same rule as the hidden key (14 days there).
- `eval/permute.py` → permutes person, chat and message ids and swaps surnames and org names consistently. **The score must not change.** This proves there's no hard-coding, and it's a strong point to make in the interview.
- `eval/determinism.sh` → 3 runs: rule stages identical; LLM stages within a small score spread.
- **Clean-container test:** `docker run --rm --network none -v "$PWD":/app -w /app python:3.9-slim ./run.sh data/dev /tmp/o.json` (the no-LLM path). Then run once with the network limited to the LLM host. Time it.
- **Scale test:** concatenate and shift dev 3–4× in time (~15–18k msgs) → check runtime < 10 min and that cost scales as expected.
- Keep a **score ledger** (`ai-logs/SCORES.md`): date, commit, change, the score of each part, cost. This becomes the backbone of the write-up and the logs.

---

## 7. Timeline (today is 4 Nov; the deadline is 12 Nov, 23:59 IST)

| Day | Deliverable | Exit check |
|---|---|---|
| **4 Nov** | `git init`, `.gitattributes`, repo skeleton, eval harness, docker test, questions sent through the form | baseline 5.4/56 reproduced through the harness |
| **5 Nov** | load/normalise, graph, group typing, orgs, chat ties, circle rules | circles ≥0.7, orgs ≥0.5, chats ≥0.85 on dev |
| **6 Nov** | loops: window, candidates, chunking, LLM extraction v1, timeparse, dedupe | loops F1 measured; FP/FN dump reviewed |
| **7 Nov** | status and help policies, silver labels (goals and help), closure cues, error-analysis round 1 | closed-right improving, no false-done spikes |
| **8 Nov** | goals; optional circle tie-break ablation; cost compression | silver goals F1 ≥0.5; cost per stage logged |
| **9 Nov** | robustness: no-LLM mode, deadline guard, 3.9 compat, permute test, scale test, determinism | all tests green in docker |
| **10 Nov** | model bake-off, threshold tuning (light, to avoid overfitting), **freeze features** | final dev scores in the ledger |
| **11 Nov** | WRITEUP.md, ai-logs curation and redaction, README; **submit v1** | form submitted with commit hash |
| **12 Nov** | buffer: fixes only; resubmit by the evening, not at 23:59 | — |

If you're short on time, cut in this order: circle LLM tie-break → goal clustering sophistication → 1:1-to-org tie heuristic. **Never cut** status and help safety, validation, or the clean-container test.

---

## 8. AI logs: how to show you're good at working with AI

The judges read the logs "to see how you work, not to count usage." They're looking for **judgment, verification and ownership**.

### 8.1 What good prompting looks like here
1. **Context, constraints and acceptance criteria in every task prompt.**
   > "Implement `timeparse.resolve(text, ref_ts)` for IST. Must handle: today/tomorrow/tonight, kal/parso, weekday names ('by Friday' → next Friday, or the same day if before noon?), '2nd Sep', '27 Sept', '15/09'. Stdlib only, Python 3.9. Write unit tests first with synthetic strings. Don't touch other files."
2. **Plan first, then code.** Ask for a short design, push back on it, then let it implement. Show the push-back.
3. **Make the AI argue against itself.** "What would make this overfit to the dev set?" "Red-team my help policy against the −1 penalty." "Which of these regexes will false-fire on forwards?"
4. **Verify everything with numbers.** Paste the *score table* or *aggregate error counts* back, not vibes. "This change moved loops-found from 0.41 to 0.47 but closed-right fell from 0.38 to 0.31. Why? Here are the 6 new false-done cases (ids only)."
5. **Reject bad suggestions out loud.** "No, that hard-codes a contact name from dev. The hidden set is renamed. Derive it from the surname instead." These moments are gold for the judges.
6. **Small, reviewable diffs.** One concern per session, and ask "explain the failure modes of this function" before accepting.
7. **Use AI as a reviewer as well as an author:** code review, a determinism audit, a "does this violate the rules (sending data anywhere else)?" check.
8. **Prompt-engineer the program's own LLM calls with ablations:** v1 vs v2 prompt → score and cost. Log both.

### 8.2 Don'ts
- "Write the whole solution, make it score high." Pasting 30 files and accepting everything. Code you can't explain in the interview.
- Editing or fabricating logs. Hiding failed attempts; they show iteration.
- **Pasting raw chat data into AI tools or logs more than needed.** Prefer ids, aggregates, synthetic strings and the public Meera example.

### 8.3 Logistics
- Claude Code saves every session as a `.jsonl` file in `C:\Users\hp\.claude-vscode\projects\<this-project>\`.
- **The AI maintains the logs, and you review them.** An early session builds `tools/export_log.py`. It turns a session `.jsonl` into a redacted `ai-logs/NN-topic.md` containing the prompts and replies verbatim, with each tool call shrunk to one line and no tool output. It also copies the raw file to `ai-logs/raw/` (gitignored).
- **Every session starts with housekeeping:** export the *previous* session, review the redaction warnings, and update the index. The very last session gets exported by hand after it ends.
- `ai-logs/README.md` is an index table: # | session | goal | what I changed or rejected | score after.
- **Redact before committing:** logs must not contain real message bodies, names or amounts from the data, because that counts as committing data. Ids such as `M01234` and `P13`, and aggregate numbers, are fine.
- Keep `ai-logs/SCORES.md` (the score ledger) and a short `ai-logs/DECISIONS.md` (decision, alternatives, why, evidence).
- Private planning sessions are excluded from export through `ai-logs/raw/.exclude`.
