# 04: contact-graph

- Session: `9f349985-a190-4cd1-9fe5-b52090d6541f`
- Time: 2026-11-04T09:37:38.888Z to 2026-11-04T10:00:21.387Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

Start by exporting the previous session into ai-logs, same as last time, and show me what got redacted.

Now the contact graph (plan/plan.md 4.1). For each person build a dossier: every sender_name variant, the 1:1 chat name, groups, message counts both ways, how often ME replies, first and last seen.

Then type every group as family / friends / work_internal / work_client / community / home_ops / other, using name cues, member makeup (share with ME's surname, seed circles) and size/ME activity. Client groups often look like <Brand>: <Org> - something.

Keep every cue list in coldstart/lexicons/*.json, not hard-coded, because I may have to change them live in an interview. Add a debug print of every group with its type and the reason. I'll eyeball it against the chat list.

## Claude

I'll start by getting oriented in the repo: the plan, the exporter, and the existing input layer.

- `Bash`: List tracked files and ai-logs contents
- `Read`: xpert-cold-start-project.md
- `Bash`: Inspect exporter and log files
- `Bash`: Find exporter CLI and session files

The current session is `9f349985`, so `--previous` should pick `d507cfb7` (the input-layer session). Checking its first prompt to choose a slug:

- `Bash`: Show user prompts of previous session
- `Bash`: Show user prompts of previous session
- `Bash`: Show user prompts of previous session

That's the input-layer session. Running the exporter:

- `Bash`: Export previous session to ai-logs
- `Bash`: Show redaction contexts and flagged words
- `Bash`: Find original text behind redactions

Here's what got redacted, and one thing that slipped through:

- `Bash`: Redact [redacted] in log 03, check index row

Log 03 is written. Now the contact graph. Reading the plan and the input layer:

- `Bash`: Read design plan
- `Bash`: Read input layer modules
- `Bash`: Show plan section 4.1

Now the data shape: seed, chats, and the dev folder.

- `Bash`: Inspect seed, chats, data layout, text helpers

Let me look at the dev chat list, seed, and what the answer key says about chats, so I can check the group typing against it.

- `Bash`: List dev groups and answer-key shapes
- `Bash`: List dev groups with sizes and activity
- `Bash`: Derive reference group types from answer key
- `Bash`: Check ME name variants and name coverage
- `Bash`: Create lexicons directory
- `Write`: coldstart/lexicons/group_names.json
- `Write`: coldstart/lexicons/org_names.json
- `Write`: coldstart/lexicons/person_cues.json
- `Bash`: Fix separator regex and cue lists, validate JSON

The separator fix didn't apply (sed escaping). Doing it with Edit:

- `Read`: coldstart/lexicons/org_names.json
- `Edit`: coldstart/lexicons/org_names.json
- `Write`: coldstart/lexicon.py

Next, org aliases. 4.2 will need these too, so they get their own module rather than living inside contacts:

- `Write`: coldstart/aliases.py

One fix: an all-caps word like "[redacted]" would be split letter by letter by the CamelCase regex, so all-caps words should stay whole.

- `Edit`: coldstart/aliases.py
- `Bash`: Append dossier and group-typing weights to config

Now the main module: dossiers, the two-pass group typer, and the debug CLI.

- `Write`: coldstart/contacts.py
- `Bash`: Run group typing debug print on dev
- `Edit`: coldstart/contacts.py
- `Edit`: coldstart/lexicons/person_cues.json
- `Edit`: coldstart/lexicons/person_cues.json
- `Bash`: Rerun typing, inspect fixes and dossiers
- `Edit`: coldstart/contacts.py
- `Edit`: coldstart/contacts.py
- `Edit`: coldstart/contacts.py

Now tests, all synthetic. The names are invented, and afterwards I'll run the exporter's redactor over the test file, the same way the previous session checked the tests for data leaks.

- `Write`: tests/test_contacts.py

Two of those assertions are written in a muddled way (`[...][:1]` tricks). Making them plain:

- `Edit`: tests/test_contacts.py
- `Edit`: tests/test_contacts.py
- `Bash`: Run the full test suite
- `Bash`: Fix test setup and rerun tests

All 75 tests pass. Next, the leak check on everything new that gets committed (code, lexicons, tests), plus a Python 3.9 check, since the target is 3.9:

- `Bash`: Scan new files for data leaks, list Pythons
- `Bash`: Rerun leak scan with default stats
- `Bash`: Replace real org name in docstring, rescan all files

The scan script keeps tripping on the redactor's stats shape. Checking what `render` passes in:

- `Bash`: Find stats initialisation in exporter
- `Bash`: Rerun leak scan with exporter's stats shape
- `Bash`: Remove leaks and dev-tuned cue, retest, rerun
- `Bash`: Exclude community from propagation, diff results
- `Bash`: Run tests locally and under Python 3.9 docker

The outer `tail` cut off the 3.9 unittest line. Rerunning just that:

- `Bash`: Run unit tests under Python 3.9

Python 3.9: all tests pass, and the debug print plus the full pipeline run clean. Last look at the groups the printer flags `?`, so I can tell you exactly where to look:

- `Bash`: Show low-margin groups and git status

I exported the previous session as log 03 and built the contact graph: a dossier for every person and a type for every group. The cue lists are in `coldstart/lexicons/*.json`, and there's a debug print showing each group's type and reasons. All 75 tests pass on 3.14 and in Python 3.9 docker. Nothing is committed yet.

## 1. Session export → [ai-logs/03-input-layer.md](ai-logs/03-input-layer.md)
What the redactor caught:
- **A contact's first name, ×3**: the name you had me swap out of `test_timeparse` (in your prompt, my reply and the summary).
- **`[redacted]`**: a Hindi verb I discussed that also appears in a contact's name. It's harmless over-redaction.
- **`[redacted]`**: from a fake test email address. Also harmless.

What it missed: **"[redacted]", ×4.** It skips that name because it's also a common word, even though you decided last session it's a name. I replaced all four by hand, the same fix as in log 02. The index row for 03 in `ai-logs/README.md` still says TODO, since last time you wrote the row yourself.

## 2. Dossiers and group typing
New files:
- [coldstart/contacts.py](coldstart/contacts.py): dossiers, group typing and the debug print.
- [coldstart/lexicon.py](coldstart/lexicon.py): loads the cue files and checks them.
- [coldstart/aliases.py](coldstart/aliases.py): org aliases (initials, first word, domain), which 4.2 will reuse.

Weights are in `config.py` next to the other thresholds.

Each dossier has every sender name variant, the 1:1 chat and its name, groups with sizes, and message counts both ways. In groups, a message counts as "to ME" or "from ME" when it quotes the other side or @-mentions them. It also has how often ME replies within 24h, first and last seen, handles, the seed circle, surnames, and any cue words in the person's own names.

To run it:
```
py -m coldstart.contacts data/dev               # groups by type: size, msgs, ME msgs, type, runner-up, reasons
py -m coldstart.contacts data/dev --sort chat   # same, in chat-list order
py -m coldstart.contacts data/dev --group C48   # every type's score and reasons for one group
py -m coldstart.contacts data/dev --people      # all dossiers
```
For a live edit, change a JSON file and re-run; no code changes needed. A typo in a type name or a broken regex stops the run with an error naming the file and key, and a test checks exactly that.

## 3. Against the answer key (I only looked at it to check; the code never reads it)
- **Matches:**
  - all 22 client groups, across four naming shapes: `<Brand>: <Org> - service`, `<Org> x <Brand>`, `<Brand> x <Org> ads`, and `<Org>: service - <Brand> + <Brand>`
  - the ops and finance groups, and the metric-named internal group (C12). C12 has no name cue and is typed only because its members are also in the ops group.
  - all 13 community groups, including the two whose names contain the org name
  - the 12 family groups, including the one whose name starts "Home…"
  - [redacted] and kitchen
- **Weak spot: friends.** Friend groups don't use telltale words. C01 and C66, which are mostly friends, come out "other". Lines marked `?` are the low-margin ones to check by eye.
- **Your call on C48:** two flat numbers in the name point to home_ops, but both members share your surname, so it comes out family. The answer key ties it to Home.

## 4. Things I fixed along the way
- **A dev name in committed code.** My `aliases.py` docstring used the real dev org name and its initials, and two comments used the initials too. The redactor scan caught all of these; they're now invented examples.
- **A dev chat name used as a cue.** I had added "[redacted]" as a friends cue after seeing a dev chat with that name, which is overfitting, so I removed it.
- **Two scoring changes:**
  - A seeded *vendor* no longer votes work_client, because it had typed a [redacted]-class group as a client group.
  - "Community" no longer passes from groups to their members' other groups, because sharing a big forum says nothing about a small group.

The pipeline doesn't use this stage yet, so `output.json` and the score are unchanged. The plan also lists vocabulary and kinship terms in each dossier; I left those for the circles step (4.3).

## User

Nice work, especially catching the "[redacted]" cue yourself. A few things before we commit:

There are still two dev names around. The comment at contacts.py:295 uses a real brand from the data, and the "[redacted] & [redacted]" example in test_contacts is basically a dev chat name. Swap both for invented ones.
C48: go with home_ops. A name built from flat numbers is about running the house, even if the members are family. Let the flat-number pattern beat the shared surname.
The friends weakness is fine for now. Those groups aren't tied to orgs anyway; we'll see if circles need it.
"[redacted]": instead of fixing it by hand every time, add a force-redact list to the exporter, words that always get redacted even if they're common words. Keep the list in ai-logs/raw/, since it's names from the data.
Then commit. I'll fill in the README row myself.

## Claude

- `Bash`: Locate the two dev names and exporter hooks
- `Bash`: Read the exporter's name-rule and redact code
- `Bash`: Read Redactor.load and docstring section

Making all the edits: the exporter, the two dev names, and C48's typing.

- `Edit`: tools/export_log.py
- `Bash`: Wire force-redact file, swap the two dev names
- `Bash`: Locate vote sites in contacts.py
- `Bash`: Add home-name family discount, diff dev types

C48 is now home_ops and nothing else moved. Its margin is only 0.7, so it still shows a `?`. Adding tests for both changes:

- `Bash`: Add tests for home rule and force-redact
- `Bash`: Show failing test details
- `Bash`: Find a common word not in data names
- `Bash`: Fix both tests and rerun suite

80 tests pass. Now I'll confirm the force list works end to end: re-export session 03 and check it matches my hand-fixed log 03. First, how the exporter numbers a re-export:

- `Bash`: Check how exporter numbers output files

A re-export would be written as `04-<slug>.md`. I'll export to a throwaway `04-verify.md` without an index row, diff it against 03, then delete it:

- `Bash`: Re-export session 03, diff against hand-fixed log
- `Bash`: Diff re-export ignoring line endings, clean up

The re-export now matches my hand-fixed log, so the force list replaces the manual fix. Last checks before committing: a leak scan over every new or changed file, and the 3.9 tests.

- `Bash`: Final leak scan and Python 3.9 tests
- `Bash`: Commit log export and contact graph

I've made all four changes and committed them in two commits on `main`. Nothing is pushed and the working tree is clean.

- `e305585`: log 03, plus the force-redact list in the exporter and its tests.
- `14a74b5`: the contact graph, lexicons and tests.

**The two dev names:**
- The brand in the comment in [contacts.py](coldstart/contacts.py) is now an invented one, "Kestrel".
- The test group is now "Pebblewick & Thorne / SMM".

A redactor scan over every new or changed file finds no other names.

**C48 is now home_ops.** I made it a general rule rather than a fix for one group. When a group name has a strong home_ops cue (flat numbers, kitchen, [redacted]) and no family cue, family votes that come from members count half. Those votes are the shared surname, seed circles, contact-name cues and other groups. The factor is `GT_HOME_NAME_FAMILY_FACTOR = 0.5` in `config.py`.
- On dev, C48 is the only group that changed type.
- It wins by only 0.7, so the debug print still marks it `?`.
- A family name cue still counts in full: a name with both "family" and "kitchen" stays family, and there's a test for that.

**The force-redact list** is `ai-logs/raw/.force-redact`: one word per line, `#` comments, and it's gitignored. For now it holds only "[redacted]".
- Words in it are always redacted and no longer show up in the "common word, kept" warning.
- I re-exported session 03 with the list in place, and the result matches my hand-fixed log 03 exactly, so you won't need to fix it by hand again.
- 3 new tests cover it. They use "dawn", which I checked is not a name in the data. All 80 tests pass on Python 3.14 and on 3.9 in docker.

The README row for 03 is in the commit as TODO, ready for you to fill in.

One thing I didn't change: `export_log.py` itself still has "[redacted]" in its built-in common-word list. That line was committed in session 02, so it's already in history. I can drop it if you like, though now that the force list covers it, it does no harm.
