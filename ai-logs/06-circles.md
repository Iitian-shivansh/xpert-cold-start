# 06: circles

- Session: `e04ca088-f1d3-4d35-b8dc-f44dd0d6b4e5`
- Time: 2026-11-04T10:56:30.651Z to 2026-11-04T11:14:56.684Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

As usual, export the previous session into ai-logs first.

Circles (plan/plan.md 4.3). Seed first, then rules in priority order: spouse (exactly one), staff (+ looks_after), vendor, client, colleague/partner, family subtypes, friend. Propagation through typed groups for the rest. Each decision should carry a reason string so I can debug it.

Only ~41 people are scored on dev, so I'm worried about overfitting. Tell me which rules are general and which smell like they only work for this dataset. After that, give me the confusion matrix. Log the before/after in SCORES.md.

## Claude

I'll start by getting oriented: memory, plan section 4.3, the ai-logs exporter, and the current code.

- `Read`: xpert-cold-start-project.md
- `Bash`: List tracked files and ai-logs
- `Read`: ai-logs/README.md
- `Read`: tools/export_log.py
- `Bash`: Inspect raw logs dir and recent commits

The previous session (the orgs/links work, commit 0dcc662) hasn't been exported yet. Let me find it.

- `Bash`: List session transcripts by recency

Previous session is `f0ff916d` (6d7bb188 is excluded as private notes). Exporting it:

- `Bash`: Export previous session to ai-logs with redaction

Let me read the export before going further: one warning, and a "Class 3 B…" group name that might be dev data.

- `Read`: ai-logs/05-orgs-and-links.md

The log reads cleanly. Two things to verify: whether "Class 3 B parents" is a dev chat name, and a full scan of the log against every data name.

- `Bash`: Check for dev chat name and scan log for data names

The log is clean. "Class 3 B" isn't in the data, and the only hits are the generic words "Home" and "Office". Next I'll fix line endings, then look at the index row, SCORES.md and the plan.

- `Bash`: Normalise line endings; show index, scores, decisions

I'll fill in the 05 row after this session's work, so it lands in the same commit. Now the plan section 4.3 and the code it builds on.

- `Bash`: Show plan headings and section 4.3
- `Bash`: Read plan facts, pipeline and config
- `Read`: coldstart/contacts.py
- `Read`: coldstart/lexicons/person_cues.json
- `Read`: coldstart/lexicon.py

Next: the corpus API, the schema's circle fields (including `looks_after`), the seed shape, and how the evaluator scores circles.

- `Bash`: Read corpus, text, naive, schema people, seed

The circle enum has 12 values and no "acquaintance", so everyone needs a real circle. Now the scorer's circle part and the dev key's distribution (counts only, no names).

- `Bash`: Read circle scoring and dev key distribution

Interesting: dev has **no `looks_after` labels**, and the spouse isn't seeded, so it has to be found. Let me check the key's notes and the evaluator's CLI.

- `Bash`: Show key notes and evaluator CLI

Now a diagnostic table of the 41 scored people: key circle, dossier signals, and the types of their groups. It goes in the scratchpad, and names stay in tool output only.

- `Bash`: Print diagnostic features for labelled people
- `Bash`: Inspect org link logic and lexicons
- `Read`: coldstart/orgs.py

Now which people the key links to orgs, by circle. This tells me how circle mistakes on unlabelled people will move the org score.

- `Bash`: List linked people in the key by circle
- `Bash`: Sample 1:1 chat lines for low-signal people
- `Bash`: Sample family and friend chats; show example looks_after
- `Bash`: Show family/home_ops groups with member labels
- `Bash`: Read test helpers and entry point

I'm writing the cue lexicon first, from general knowledge of Indian personal and work WhatsApp, not by mining dev. Every word below is one I'd expect in any such dataset. Then I'll measure.

- `Write`: coldstart/lexicons/circle_cues.json
- `Bash`: Tighten ambiguous cue words in circle lexicon

That script aborted before writing, but my follow-up sed still ran and left a broken doc line. Rather than patch it piecemeal, I'll rewrite the file cleanly:

- `Read`: coldstart/lexicons/circle_cues.json
- `Write`: coldstart/lexicons/circle_cues.json

Lexicon done. Next the thresholds in config.py: each one gets a comment, so a live correction is a one-line change.

- `Bash`: Append circle thresholds to config
- `Edit`: coldstart/lexicon.py
- `Write`: coldstart/circles.py

One thing to fix before running: I used a function attribute (`build.last_meta`) to pass the spouse diagnostics, which is fragile. I'll replace it with an explicit `meta` dict parameter:

- `Bash`: Replace function-attribute meta; run circles debug vs key
- `Read`: coldstart/circles.py
- `Edit`: coldstart/circles.py
- `Bash`: Add address openers, lower propagation minimum, rerun
- `Bash`: Split name vs greeting kin terms; rerun circles

My heredoc mangled the `\n` escapes, so the script aborted and nothing was written. I'll make the four edits with the Edit tool instead:

- `Edit`: coldstart/circles.py
- `Edit`: coldstart/circles.py
- `Edit`: coldstart/circles.py
- `Edit`: coldstart/circles.py
- `Bash`: Add kin address share config and rerun
- `Write`: coldstart/pipeline.py
- `Bash`: Evaluate full pipeline on dev with circles
- `Bash`: Compare our linked people with key links
- `Bash`: Ablate link filter: all vs direct-tie people
- `Read`: coldstart/orgs.py
- `Edit`: coldstart/orgs.py
- `Bash`: Add link config and re-evaluate dev
- `Write`: tests/test_circles.py
- `Bash`: Run the full test suite
- `Bash`: List failures, read org link tests, check surnames
- `Bash`: Fix surname-word guard and test fixtures; rerun tests

All 137 tests pass. A small cleanup in the pipeline test: `check.validate` exists, so the `hasattr` hedge goes. Then I'll re-score dev and run the Python 3.9 docker check, as in previous sessions:

- `Edit`: tests/test_circles.py
- `Bash`: Re-evaluate dev; run tests and run.sh on Python 3.9
- `Bash`: Run official check.py on Python 3.9 output
- `Bash`: Leak-scan changed files and check line endings
- `Bash`: Replace data name and rerun leak scan

Clean: only generic role and kin words remain, and no person or chat names. Now the exact numbers for SCORES.md, both with and without the link change so each step's effect is visible:

- `Bash`: Compute exact scores with and without link filter
- `Bash`: Append score rows and decisions D3, D4

Now the 05 index row. I'm drafting it in your voice from that session's log, as was done for 04; rewrite it if it doesn't match how you remember it.

- `Bash`: Fill index row 05 and show working tree
- `Bash`: Per-rule reach and accuracy on dev

I've built circles (plan 4.3) and exported last session's log. On dev, circles went from 0.12 to **0.78 (32/41)**, above the plan's 0.75 target, and the total went from 11.36 to **20.40 / 56**. Nothing is committed yet.

## Log housekeeping
- **Log 05:** exported to [05-orgs-and-links.md](ai-logs/05-orgs-and-links.md). I read it and checked it against all 447 names in the data: only "Home" and "Office" match, and both are generic words. The "Class 3 B parents" group in it is invented, not from dev.
- **Index row 05:** I drafted it in your voice from that session's log. Rewrite it if it doesn't match how you remember it.

## Scores on dev (logged in SCORES.md)

| | before | circles only | + direct-tie links |
|---|---|---|---|
| Circles /12 | 1.46 (0.122) | 9.37 (0.780) | 9.37 (0.780) |
| Orgs /8 | 2.58 (0.323) | 3.36 (0.420) | **3.72 (0.465)** |
| Chats /8 | 7.32 | 7.32 | 7.32 |
| Total /56 | 11.36 | 20.05 | **20.40** |

The last column is one change you didn't ask for. With real circles, every silent member of an internal or home_ops group became a colleague or staff member and got linked. One seeded [redacted] grew to 29 members against 12 in the key. Links now need a direct tie to ME (a 1:1 chat, or a quote or @mention either way) or a seed. That's your own rule from last session, "never link random group members". It's a config switch (`ORG_LINK_NEEDS_DIRECT_TIE`), recorded as D4 in DECISIONS.md.

## Confusion matrix (41 scored people, seeds excluded)
```
true \ pred  clien colle frien partn relat sibli spous staff vendo    n   acc
client           4     .     2     .     .     .     .     .     .    6  0.67
colleague        .     8     2     .     .     .     .     .     .   10  0.80
friend           .     .     5     .     .     .     .     .     .    5  1.00
parent           .     .     .     .     .     1     .     .     .    1  0.00
partner          .     .     .     2     .     .     .     .     .    2  1.00
relative         1     1     .     .     6     .     .     .     .    8  0.75
sibling          .     .     .     .     1     1     .     .     .    2  0.50
spouse           .     .     .     .     .     .     1     .     .    1  1.00
staff            .     .     1     .     .     .     .     2     .    3  0.67
vendor           .     .     .     .     .     .     .     .     3    3  1.00
```
The 9 misses:
- **3 look like label noise:** a "relative" whose contact name carries the org alias and who talks about having worked there; a relative sitting in a client group; and a "client" who is actually a service provider for ME's child.
- **1 has nothing to go on:** a 1:1 chat with no text and no groups.
- **3 are 1:1-only work contacts with no cue words:** these fall to the default (friend). They're the natural input for the LLM tie-break in plan step 10.
- **2 are family-subtype calls:** a parent marked sibling, and a married sister marked relative.

## Overfitting: which rules are general
No cue word was taken from dev chats. I wrote the lexicon from general knowledge first, and the only edits after that removed ambiguous words ("reach", "leave", "uncle/aunty", "ma"). I stopped tuning at 32/41.

**General.** These are structural, decide several people each, and reuse earlier stages:
- **Spouse:** the person with the most two-way 1:1 messages, needing a 1.5× lead plus one family signal. The real lead on dev is 3.9×, so the threshold isn't tuned to it.
- **Internal group → colleague:** 4/4.
- **Org alias in name → colleague:** 3/4.
- **Client group, and in no internal group → client:** 3/4.
- **Business word in name → vendor:** 2/2.
- **Kin term → family subtype:** 2/2.
- **Friends group → friend:** 3/3.
- **The family guard:** relatives in a family business shouldn't become clients.

**General in intent, but dev can't vouch for them.** Each vocabulary rule (client, partner, HR, vendor, staff) and the `<>` meeting-invite rule decides exactly **one** scored person. The Home/Office suffix rule decides two. Their precision on the hidden set is unknown.

**These smell like this dataset:**
- **"ME's surname + 1:1 chat + small family group → sibling":** a coin flip between parent and sibling. It went 1/2 on dev. I labelled it as a guess in its reason string.
- **"Shares a surname with a seeded relative → relative":** it worked once here. Common surnames will produce false positives.
- **Two thresholds I set after seeing a dev error:** propagation minimum 0.25 → 0.1, and the 5% rule for greeting-derived kin terms. Both came from reasoning about the failure rather than fitting it, but they were informed by dev, so count them that way.
- **The weakest rule:** the default (friend). It covers 120 of 286 people and is right on only 2 of the 7 scored people it decides.

## What's in it
- [coldstart/circles.py](coldstart/circles.py): every decision carries `rule`, `reason`, `conf` and `others` (the rules that also fired but lost). Reasons contain only ids, lexicon words and counts, so they're safe to paste into logs.
  - Debug print: `py -m coldstart.circles data/dev --key data/dev/answers/answers.json` lists the wrong ones with the rules they lost to; `--person P13` shows one person.
- **Your priority order is kept**, with guards rather than reordering (D3). Two bugs I found on the way are now pinned by tests:
  - "mummy is asking…" was read as addressing the spouse as mummy. Address now needs a greeting word before the kin term.
  - A single "ok mumma" in 378 messages vetoed the spouse. A kin term taken from ME's greetings now has to appear in at least 5% of ME's messages, and only kin terms in a *name* can veto the spouse.
- **`looks_after` is implemented but can't be measured:** dev has no `looks_after` labels and no child is identified, so it adds nothing on dev.
- **Checks:** 137 tests pass on Python 3.14, and also on 3.9 in docker. On 3.9, `run.sh` exits 0 and the official `check.py` gives 20.4 / 56. The leak scan found one dev first name I'd used as an example in a comment; I swapped it for an invented one.

Should I commit this as two commits like last time: the log 05 export with its index row, then circles with the D3/D4 entries and the score rows?

## User

Good session, and thanks for flagging which rules only decide one person; that's going in the write-up. Keep D4, it's the same rule I gave you last time. One change: the "shares a surname with a seeded relative" rule worries me for the hidden set. Common surnames are shared by unrelated people. Make it fire only when the surname is rare, say shared by 3 contacts or fewer, and tell me if the dev score moves. Leave the sibling coin-flip and the label-noise cases alone; I don't want to fit noise. I also edited my row 05 in the README, so keep my version. Then yes, two commits like last time, and I'll push.

## Claude

I'll make the surname rule fire only for rare surnames, then check whether the dev score moves.

- `Bash`: Locate surname rule code; check README diff
- `Read`: coldstart/circles.py

The count covers every contact carrying the surname, the seeded relative included:

- `Edit`: coldstart/circles.py
- `Bash`: Add rare-surname threshold; check dev effect
- `Edit`: tests/test_circles.py
- `Bash`: Run tests, dev eval, and 3.9 docker check

138 tests pass, and dev is still 20.4 on both 3.14 and 3.9. I'll record the change in SCORES.md and DECISIONS.md, confirm the README row is your version, then commit:

- `Bash`: Log D5 and score row; check README row and endings
- `Bash`: Create the two commits

The shared-surname rule now only fires for rare surnames, and the dev score doesn't move. Both commits are made, and the working tree is clean and ready for you to push.

**The surname change:**
- The rule fires only when 3 or fewer contacts carry the surname, the seeded relative included. The threshold is `CIRCLE_RARE_SURNAME_MAX` in config.py.
- Dev stays at 32/41 circles and 20.40 / 56 in total. The rule still decides the same 2 people as before.
- One thing for the write-up: the one scored person it decides has a surname carried by exactly 3 contacts. A cutoff of 2 would have lost that point, so 3 is the right value for your stated reason, but only just. I recorded this as D5 in DECISIONS.md and added a SCORES row showing no change.
- A new test checks that a surname carried by 4 contacts doesn't fire. 138 tests pass on Python 3.14 and on 3.9 in docker, and `check.py` gives 20.4 / 56 on 3.9.

I didn't change the parent-or-sibling guess or the cases that look like label noise. I didn't touch the README this turn, so your version of row 05 is what got committed.

**Commits:**
- `6eab46f` Export session 05 (orgs and links) and add its index row
- `b8cdf8d` Add circles with a rule and reason per person (plan 4.3), with D3–D5 and the score rows

The README still has no row for this session (06). The exporter will add it when we export this session at the start of the next one.
