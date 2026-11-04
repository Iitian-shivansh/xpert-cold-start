# 01: eval-harness

- Session: `4e6387dd-3a70-4256-852c-575c39b2de75`
- Time: 2026-11-04T06:16:10.179Z to 2026-11-04T06:39:13.753Z (UTC)
- Model: claude-opus-5-5
- Exported by `tools/export_log.py`: prompts and replies verbatim, tool calls as one line, no tool outputs. Matches against the challenge data are replaced with `[redacted]`.

## User

I'm doing the Xpert Cold Start challenge (https://goals.xpert.chat/w/intern). My design notes are in plan/plan.md. Read them first, especially sections 1, 3 and 6, plus README.md, check.py and schema.json.

Before any real logic, I want the scaffolding and a proper eval setup:

a coldstart/ package with __main__.py so run.sh calls python3 -m coldstart <in> <out>. For now it can just reproduce the naive solution. Keep run.sh's interface the same
eval/evaluate.py that runs check.score and also prints loops precision and recall separately, a circle confusion matrix, and the org pairings with their Jaccard scores. Dumps go to data/reports/ (gitignored)
eval/dedupe_key.py, because the dev key repeats some loops (74 rows, ~63 unique sources). I want an honest F1 too
eval/window_sim.py, which writes a copy of the dev answers with loops_scored_from = last ts − 7 days, to mimic how the hidden set is scored
Constraints: stdlib only, has to run on Python 3.9 (I have 3.14 locally, so don't use newer syntax). Never write anything into data/dev/ itself. Done = I can run one command and see the baseline (~5.4/56) in all three views.

FYI, from the next session on you'll also be maintaining my ai-logs/ folder. We'll set that up next time.

## Claude

I'll start by reading the plan and the starter files.

- `Bash`: List repo files and read README, run.sh
- `Read`: plan/plan.md
- `Bash`: Read check.py, solution.py, schema
- `Read`: check.py
- `Bash`: Locate a real Python interpreter

`python3` here is the Microsoft Store stub, so I'll use `py` for local runs. Next I'm looking at the structure of the answer key, printing only ids and counts.

- `Bash`: Summarise answer-key structure using ids and counts only
- `Bash`: Inspect status split within duplicate loop groups
- `Bash`: Check ai-logs readme, git file mode and autocrlf

Now the package itself:

- `Write`: coldstart/__init__.py
- `Write`: coldstart/io.py
- `Write`: coldstart/naive.py
- `Write`: coldstart/__main__.py
- `Write`: run.sh

Next, the eval scripts: a shared helper, then the two key builders.

- `Write`: eval/_common.py
- `Write`: eval/dedupe_key.py
- `Write`: eval/window_sim.py

Now the main evaluator:

- `Write`: eval/evaluate.py
- `Bash`: Run the evaluator end-to-end and cross-check with check.py

The baseline reproduces (5.4/56), and `check.py` agrees on every part. Before testing further I'm removing a dead field and an inline import from the evaluator.

- `Edit`: eval/evaluate.py
- `Edit`: eval/evaluate.py
- `Edit`: eval/evaluate.py
- `Edit`: eval/evaluate.py
- `Bash`: Test loop metrics on synthetic output, scripts, 3.9 syntax, run.sh
- `Bash`: Test run.sh from another cwd via a python3 shim

The shim path failed because `C:/...` contains a colon, which breaks bash's PATH splitting. Retrying with the `/c/...` form:

- `Bash`: Retry run.sh test with POSIX-style shim path

`run.sh` works when called from another directory, on both `example/` and `data/dev`, and the usage error still exits with code 2. Last, checking what git sees:

- `Bash`: Check git status, exec bit, and ignore rules

The scaffolding and eval harness are in place. One command, `py eval/evaluate.py data/dev`, runs the pipeline and shows the baseline as **5.4 / 56** in all three views (raw key, deduped key, last-7-days window). `check.py` gives the same score on the same output.

```
Part                  pts            raw          dedup           win7
Circles                12     1.5 (0.12)     1.5 (0.12)     1.5 (0.12)
Organisations           8     0.1 (0.01)     0.1 (0.01)     0.1 (0.01)
Chats                   8     3.8 (0.48)     3.8 (0.48)     3.8 (0.48)
Loops found / closed   14     0.0 / 0.0  ...
Total (labelled parts)          5.4 / 56       5.4 / 56       5.4 / 56
```

The command also prints loops precision and recall per view, a circle confusion matrix, chat ties split into person ties (35/35) and org ties (4/47), and the org pairing table with Jaccard scores. On Linux or in docker, use `python3` instead of `py`; here `python3` is the Microsoft Store stub.

**What's there**
- **`coldstart/` package:** [__main__.py](coldstart/__main__.py), [naive.py](coldstart/naive.py) (the starter's logic) and [io.py](coldstart/io.py). It checks its output with the real `check.validate` and falls back to the naive output rather than write an invalid file.
- **[run.sh](run.sh):** same interface and exec bit. It now puts the repo root on `PYTHONPATH` and runs `python3 -m coldstart`, so it works from any directory.
- **[eval/evaluate.py](eval/evaluate.py):** scores through `check.score`, `check.match_orgs` and `check.validate`. The only logic I re-wrote is the loop matching, because `check.score` returns just the F1 and P/R need the matched count; the script compares its F1 with `check.score`'s and warns if they differ. With no output path, it runs the pipeline first. The screen shows ids and counts only. Dumps go to `data/reports/<tag>/`, including false-positive and false-negative loops with ±3 messages of context.
- **[eval/dedupe_key.py](eval/dedupe_key.py):** 74 rows become 63 loops. Rows that share a source message are merged, and the status is decided by majority vote, with ties going to `open`. The only mixed group is 6 done / 1 open, so it becomes `done`; overall that leaves 39 done and 24 open.
- **[eval/window_sim.py](eval/window_sim.py):** sets `loops_scored_from` to the last timestamp minus 7 days. 44 of the 74 key loops fall in that window. `--days` and `--key` are configurable.
- **Write guard:** everything is written to `data/keys/` or `data/reports/`, both gitignored. Any path inside the input folder is refused; I tested this.

**Checks I ran**
- **Synthetic output:** I made an output that predicts every key source once, plus one duplicate, two fake loops and one false `done`. Precision, recall, F1 and the status confusion came out as expected in every view, and the F1 matched `check.score`'s each time.
- **Raw-key recall ceiling:** with the raw key, the best possible loops recall is 0.85 (63/74), even for a perfect system. The table shows this as `R-ceil`.

**Things to know**
- **Python 3.9 not actually run:** every file parses with the 3.9 grammar, but there's no 3.9 interpreter on this machine. The docker test in plan §6 is still needed.
- **Window view uses the raw key,** as you specified. `--key data/keys/answers_dedup.json` gives a windowed version of the deduped key, which is probably closer to a hand-labelled hidden key.
- **Org ids on screen:** the org pairing table prints answer-key org ids. In dev these are opaque (`O1`…`O7`), but the S1b log exporter should still treat terminal output carefully.
- **`solution.py`:** I left it untouched; nothing calls it any more.

Nothing is committed yet. The diff is `run.sh` plus the new `coldstart/` and `eval/` files.

## User

Tested it a bit more before committing. Two things:

If the pipeline throws, no file gets written. I tried a chats file with a 1:1 chat that only has ME in it, and naive.py line 17 raises StopIteration, so there's no output at all. On the hidden set that would cost us everything. Can you wrap the pipeline in a try/except that prints the traceback to stderr and writes the fallback, and make naive.build itself unable to crash on weird chats? Also, the validation fallback right now just calls the same naive.build again, so it doesn't actually change anything. Fine for today, but let's not carry that pattern into the real stages.

You were right about the window view. The hidden key is hand-labelled, so it won't have the dev duplicates. Make win7 use the deduped key by default and keep raw as a separate column for comparison.

After that, show me the eval table again and commit with a clear message. I'll push myself.

## Claude

I'll look at the chat-tie validation rules first, since the fallback has to satisfy them.

- `Read`: check.py
- `Write`: coldstart/naive.py

Next, a tolerant chats loader for the fallback path, a `pipeline.py` for the real stages to grow into, and the fallback chain in `__main__.py`:

- `Edit`: coldstart/io.py
- `Write`: coldstart/pipeline.py
- `Write`: coldstart/__main__.py

Now switching the window view to start from the deduped key, with `--raw` to opt back:

- `Bash`: Make window view use the deduped key; test both variants
- `Bash`: Test fallback chain on malformed inputs built from the example
- `Bash`: Test invalid-output fallback, 3.9 syntax, then rerun eval

Everything passes. Committing:

- `Bash`: Stage and commit the package and eval harness

Both fixes are in and committed as `95d7c7a` on `main`. Nothing is pushed.

**Crash safety**
- **Always writes a file:** `__main__.py` now tries three things in order:
  1. The pipeline's output, if it runs and passes `check.validate`.
  2. A naive output built from `chats.jsonl` alone, using a loader that skips bad lines.
  3. An empty skeleton, which only happens if even the chats can't be read.

  Every failure prints its traceback or validation errors to stderr. The exit code is 0 whenever a file was written, so `run.sh` doesn't fail the run.
- **`naive.build` can't crash on weird chats:**
  - A 1:1 chat with only ME in it gets its own organisation instead of a person, because every chat must be tied exactly once.
  - Missing participants, empty names and repeated chat ids are also handled.
- **Tested on copies of `example/`:**
  - Your ME-only chat: the old code raises `StopIteration`; the new code writes a valid file.
  - A corrupt messages line: the pipeline crashes, the naive fallback writes a valid file.
  - A missing chats file: the skeleton is written.
  - A pipeline that returns an invalid output: the naive fallback is written and is valid.
  - All files still parse with the Python 3.9 grammar.
- **The re-run fallback:** I moved the real work to [coldstart/pipeline.py](coldstart/pipeline.py), which for now just calls naive. So today the fallback is still mostly the same naive code; the difference is that it loads the input more tolerantly. A note in `pipeline.py` says each real stage should repair or drop its own bad items (plan §4.7) instead of relying on throwing away the whole output.

**Window view**
- `win7` now starts from the deduped key, and `raw` keeps its own column. `window_sim.py --raw` still writes the raw-key variant.
- On dev both variants come out identical (44 loops, 18 open / 26 done), because all 5 duplicate groups fall before the last 7 days. The change matters for the hidden set, not for today's numbers.

**Eval table** (the full output above also has the circle confusion matrix and org pairings):

```
Part                  pts            raw          dedup           win7
Circles                12     1.5 (0.12)     1.5 (0.12)     1.5 (0.12)
Organisations           8     0.1 (0.01)     0.1 (0.01)     0.1 (0.01)
Chats                   8     3.8 (0.48)     3.8 (0.48)     3.8 (0.48)
Loops found            14     0.0 (0.00)     0.0 (0.00)     0.0 (0.00)
Loops closed right     14     0.0 (0.00)     0.0 (0.00)     0.0 (0.00)
Total (labelled parts)          5.4 / 56       5.4 / 56       5.4 / 56
```

Git warned that `eval/evaluate.py` and `eval/window_sim.py` have Windows line endings in your working copy. That came from how I rewrote them. Your `.gitattributes` stores them with Unix line endings in the commit, so a clone is fine. `run.sh` kept its exec bit.
