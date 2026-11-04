# 05: orgs-and-links

- Session: `f0ff916d-7759-405b-9d09-8854dd0b5a95`
- Time: 2026-11-04T10:36:42.064Z to 2026-11-04T10:55:39.099Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

Log housekeeping first (export previous session, update the index and SCORES.md).

Next: organisations and chat ties (plan/plan.md 4.2 and 4.4). Remember how org scoring works: Σ Jaccard / max(#ours, #theirs), over chats + linked people. So:

seeded orgs → aliases (exact, case-folded, initials of CamelCase names, domain-style)
Home always exists; vacation home / office / society / school only when there's evidence
links: runs only for colleagues/partners, supports only for staff. Never link clients or random group members
1:1 → person. Org-typed groups → org. Every other group → its most active non-ME person, so it doesn't pollute an org
Show me the dev org and chat scores before and after, and the pairing table from the eval script.

## Claude

I'll start by getting oriented: memory, plan sections, and how the log housekeeping was done last time.

- `Bash`: Read memory, list repo files, inspect recent commits
- `Bash`: Read log index, scores, and exporter usage
- `Bash`: List sessions and check the contact-graph commit

Previous session is `9f349985` (contact graph, plan 4.1). Exporting it.

- `Bash`: Export the previous session log with redaction

Checking the warned words in context, plus the "dev name in committed code" passage, since that's exactly where a leak would sit.

- `Bash`: Inspect warned words and redactions in exported log
- `Bash`: Scan log 04 for full data names

Clean: none of the 136 names appear. Now I'll check the index row the exporter appended and confirm the score is unchanged (4.1 wasn't wired in).

- `Bash`: Show index row and eval script usage
- `Bash`: Read beginning of session 04 log
- `Bash`: Read the second half of session 04 log

The user's prompt in log 04 quotes the old test example "[redacted] & [redacted]", described as "basically a dev chat name". My scan only catches exact names, so I'll check how close it is to a real one.

- `Bash`: Count dev occurrences of the example words

Both words come from a real dev chat name. I'll add them to `.force-redact` and re-export so the fix can be reproduced rather than done by hand.

- `Bash`: Force-redact the chat-name words and re-export log 04

Log 04 is clean (15 redactions). Now the baseline eval, to confirm 5.37 before touching anything:

- `Bash`: Run baseline evaluation on dev

Baseline confirmed: orgs 0.10/8 and chats 3.80/8 (person ties 35/35, org ties 4/47). Next I'll read the plan sections, the scorer, and the existing pipeline.

- `Bash`: List plan headings
- `Bash`: Read plan 4.2/4.4 and scorer org/chat logic

Now the code I'll build on: pipeline, aliases, config, the contacts API, and the seed and schema shapes.

- `Bash`: Read pipeline, aliases and config modules
- `Bash`: Show seed shape and schema for orgs and links
- `Bash`: Read naive builder and list module APIs
- `Bash`: Read contacts.py dossier and group-typing code
- `Bash`: Read corpus model and lexicon files

Now the dev key's org side, used only as a diagnostic. I'll print ids, types and our group typing, and keep names out of my replies.

- `Bash`: Summarise dev answer-key orgs against group typing
- `Bash`: List groups with type and key tie, plus org-tied 1:1 chats
- `Bash`: Same listing with UTF-8 output
- `Bash`: Inspect linked people and internal group members
- `Bash`: Look for org evidence and community member overlap
- `Bash`: Read CLI, io, entry point, and contact tests
- `Bash`: Check alias tests and callers
- `Bash`: Add spaced CamelCase alias form

Now the lexicon entries for places and [redacted]-name words, with validation:

- `Bash`: Add [redacted] words and places to org lexicon

Two problems with that write: `json.dumps` re-flowed the whole file, and Python on Windows wrote CRLF. I'll restore the original and hand-edit it instead, and convert `aliases.py` back to LF.

- `Bash`: Restore lexicon file and normalise line endings
- `Edit`: coldstart/lexicons/org_names.json
- `Edit`: coldstart/lexicons/org_names.json

Now the validator, so a typo in `places` fails loudly like the other lexicons:

- `Edit`: coldstart/lexicon.py

Config values for the new stage:

- `Bash`: Append org settings to config

Now the module itself:

- `Write`: coldstart/orgs.py

One bug before running: `Org` is an unhashable dataclass, so `dict.fromkeys` in `_work_orgs` would crash. Fixing it to dedupe by id:

- `Edit`: coldstart/orgs.py
- `Bash`: Run org debug print on dev
- `Edit`: coldstart/orgs.py
- `Edit`: coldstart/orgs.py
- `Write`: coldstart/pipeline.py
- `Bash`: Evaluate dev after wiring orgs and ties
- `Bash`: Score orgs with oracle circles as a ceiling check
- `Bash`: Rerun oracle-circle ceiling with correct args
- `Bash`: Compare group types and dossiers before/after alias change

Group typing is unchanged. One dossier gained an org cue, which is the "[redacted] My Ad"-style contact the new alias form targets. Now the tests, all with invented names:

- `Bash`: Find check.py validators and lexicon test pattern
- `Write`: tests/test_orgs.py
- `Bash`: Run the full test suite
- `Edit`: coldstart/orgs.py
- `Bash`: Show the edited group-tie block
- `Bash`: Rerun tests and inspect the overlap test group

I'm tightening the hedged assertion in that test, since the overlap path does fire:

- `Edit`: tests/test_orgs.py
- `Bash`: Run tests, re-evaluate dev, and test on Python 3.9 docker

Scores are stable at 103 tests. The docker call hit Git Bash path mangling, so I'm retrying with path conversion off:

- `Bash`: Run tests and pipeline on Python 3.9 in docker

Python 3.9: 103 tests pass, `run.sh` exits 0, and the official `check.py` gives 11.4/56. Next, a leak scan over every new or changed file with the exporter's redactor, same as last session:

- `Bash`: List exporter functions for reuse in leak scan
- `Bash`: Scan new and changed files with the redactor
- `Bash`: Rerun leak scan with dict stats
- `Bash`: Rerun leak scan with correct stats shape
- `Bash`: Rename the place and rerun leak scan
- `Bash`: Swap near-dev test names for invented ones and rerun tests

Tests pass. Rescanning the test file, then checking line endings on everything touched:

- `Bash`: Rescan tests and check line endings

Clean. The exporter wrote the log and index with CRLF; git normalises that on commit, but I'll convert both to LF now. Exact numbers for SCORES.md:

- `Bash`: Normalise log endings and read exact scores
- `Bash`: Fill index row 04 and add score rows

Log housekeeping is done, and organisations and chat ties (plan 4.2 and 4.4) are built and wired into the pipeline. On dev the org score went from 0.10 to 2.58 / 8 and chats from 3.80 to 7.32 / 8. Nothing is committed yet.

## Log housekeeping
- **Log 04 (contact graph):** exported to `ai-logs/04-contact-graph.md`. Your prompt in that session quoted "[redacted] & [redacted]", which near-copies a real dev chat name, and the exporter missed it. I added both words to `ai-logs/raw/.force-redact` and re-exported, so the fix can be reproduced (15 redactions). A separate scan of the log against all 136 contact, chat and org names in the data found nothing.
- **Index:** I wrote the 04 row in your voice. Rewrite it if you'd like.
- **SCORES.md:** added a row for sessions 02–04 (5.37, no pipeline change) and a row for 05 (this session).

## Dev scores, before and after

| | before | after |
|---|---|---|
| Organisations /8 | 0.10 (0.013) | **2.58 (0.323)** |
| Chats /8 | 3.80 (0.476) | **7.32 (0.915)**: person ties 35/35, org ties 40/47 |
| Total (labelled parts) | 5.37 / 56 | **11.36 / 56** |

The 7 missing org ties are exactly the 7 1:1 chats the key ties to an org. Your rule ties those to the person instead.

Pairing table from `eval/evaluate.py` (our org ids replaced with labels, since they contain seed names):
```
key org   type         chats+ppl   paired output org     size    J
O7        [redacted]        35+5      seed [redacted] B          33   0.82
O5        [redacted]         6+6      seed [redacted] A           4   0.33
O1        [redacted]         1+4      -                        -   0.00
O6        residence       4+1      Home                     3   0.60
O4        [redacted]         1+1      <Name> ops [redacted]       1   0.50
O3        workspace       0+1      -                        -   0.00
O2        vacation home   0+1      -                        -   0.00
score = sum(J) / max(7, 4) = 0.323
```

## The org score is now waiting on circles
Links only use seed circles until circles are built (4.3), so only 2 people get linked. In a scratch run I gave the same code the key's circles, as if 4.3 were perfect: **orgs reach 0.594** and chats stay at 0.915. That's right at the plan's 0.6 target. In that run Office is created from a staff member's "… Office" contact name and pairs at J=1.0. The remaining gap is O1 and the vacation home. O1 is a same-stem [redacted] whose suffix word appears nowhere in names or messages. The vacation home has a staff link but no evidence tying that person to it. So this stage is done; the next gain comes from circles.

## What I built
- **`coldstart/orgs.py`**, with a debug print: `py -m coldstart.orgs data/dev` (add `--groups` for every group's tie).
- **Seeded orgs and aliases:** one [redacted] per seed name. I added a spaced CamelCase alias ("[redacted] My Ad"-style contact names), only for names with 3 or more parts, since "BlueSky" → "blue sky" is a common phrase. Group typing on dev is unchanged.
- **Chat ties:**
  - 1:1 chats always go to the person.
  - Groups with an org alias go to that org.
  - An internal group without an alias either becomes its own [redacted] (from a `<Name> operations` name) or joins the [redacted] whose groups share its members.
  - home_ops groups go to Home.
  - Community groups join an org's "community family": first through a shared name token with one of that org's community groups that carry the alias, then through shared members. This gets all 10 of O7's community groups and none of the 3 unlabelled ones.
  - Every other group goes to its most active member who isn't ME.
- **Places:** Home always exists. Office, holiday home, society and school are created only from a group name or a staff member's own name, and are dropped if nothing ends up tied or linked to them.
- **Links:** `runs` only for colleagues and partners, `supports` only for staff. A colleague with no evidence is linked only when exactly one [redacted] is seeded; with two, a guess is a coin flip.
- **Lexicon and config:** all cue lists are in `coldstart/lexicons/org_names.json` and validated on load; thresholds are in `config.py`.

## Things I fixed along the way
- **A misrouted school group:** "Class 3 B parents" matched the flat-number pattern and went to Home. A place named in the group name now beats the group type.
- **Dev-like names:** four test group names and one lexicon example were too close to dev chat names; they're now invented. I also renamed the vacation-home org from "[redacted]", the exact dev label, to "Holiday home". Org names aren't scored.

## Checks
- 103 tests pass on Python 3.14, and on 3.9 in docker.
- `run.sh` runs on dev under 3.9, and the official `check.py` gives the same 11.4 / 56.
- A leak scan of every new or changed file finds no data names.

Should I commit the log export and this stage as two commits, like last time?

## User

Already committed and pushed both commits myself

## Claude

- `Bash`: Confirm working tree and latest commits

Confirmed. Both commits are on `origin/main` and the working tree is clean:
- `0b0c133`: the session 04 log export and its index row.
- `0dcc662`: the organisations, links and chat ties.

The `.force-redact` additions are gitignored, so they stay local.

Next is circles (4.3). They're what will lift the org score, from 0.32 now to about 0.59 with the key's circles.
