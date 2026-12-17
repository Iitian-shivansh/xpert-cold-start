# Personal-Context Extraction from Chat History

My entry to the **Xpert Lab Cold Start Challenge** (Nov 2026). The task: an AI assistant meets a new
user, Arjun, with nothing but his WhatsApp history. From that history alone, work out who the people
around him are, which organisations and chats belong together, what his goals are, and which tasks
are still open: who owns each one, whether it is done, and where the assistant should step in.
The output is one JSON file, scored by the organisers' checker.

The full brief, input format and scoring rules are in [CHALLENGE.md](CHALLENGE.md) (the organisers'
starter-kit README). My write-up for the judges is [WRITEUP.md](WRITEUP.md).

## Results

On the dev set (4,502 messages, two weeks, with answers), against the organisers' baseline:

| | score /56 | $ per 1k messages | LLM calls | time |
|---|---|---|---|---|
| organisers' baseline (gpt-oss-120b) | 17.5 | $0.038 | 110 | 15.5 min |
| **this pipeline** (Nemotron 3.5 Super-VL) | **28.6** | **$0.0069** | **9** | **~70 s** |

- **Cost:** 5.5× cheaper than the baseline and under the full-points bar ($0.0095 per 1k).
- **A fairer test for open tasks:** dev's task answers come from the organisers' own system, so I
  also scored the public example, Meera, which my prompt no longer uses as its example. With the LLM, tasks
  found / closed right are **0.86 / 0.90**. With rules only, they are 0.55 / 0.40. That gap is why the
  LLM stayed in.
- The entry was scored on a hidden six-week set; I have no score for it, so none is claimed here.

## How it works

The design is rules first. The LLM does only the one job rules do badly, and everything it returns is checked.

1. **Rules for the basics.** Contacts, circles (family, staff, colleague, vendor, …), organisations
   and chat ties come from ordered rules, and each decision stores its reason. Dates are read in
   English, Hinglish and romanised Bengali.
2. **Pick likely tasks, then ask the LLM.** From the last 14 days, messages that look like a
   request, promise, deadline or payment are sent with 4–8 messages around them, in ~9k-token
   requests (8 on dev). The model only finds tasks in those lines.
3. **Check every answer.** The message ids must be ones the model was shown, and owners must be in
   the chat. A chunk whose reply fails these checks falls back to rules.
4. **Status and help by fixed rules, derived from the scoring maths.** Saying "done" pays only when
   it is right more than 2/3 of the time, so "done" needs a closing message and confidence above 2/3.
   A wrong "assist" or "remind" costs a point, so help is "leave" unless a tested rule says otherwise.
5. **Goals in one request,** over rule-built clusters, capped at 6.

## Reliability

- **Fallback:** if every LLM call fails, the output is still valid and scores 32.6/64 on dev, against
  34.3 with the LLM (the /64 totals include my own goal labels).
- **No overfitting to names:** with every name and id in dev changed (`eval/permute.py`), the
  rules-only output is identical.
- **Deterministic:** cached runs are byte-identical across hash seeds and shuffled input
  (`eval/determinism.py`).
- **Failure injection:** a fake endpoint in 13 failure modes (hang, 500, 429, quota, cut replies,
  made-up ids, …) always gives valid output and exit 0 (`eval/inject.py`).
- **Run limits:** every call has a hard wall-clock cap, so the run ends inside the 30-minute limit even when the API hangs.
- **Setup:** Python 3.9 standard library only, nothing to install, tested from a fresh clone in Docker.
- **Tests:** 302.

## How I measured

- `eval/evaluate.py` scores any run with the organisers' own checker. An LLM cache means
  re-scoring a rule change costs 0 requests.
- I hand-labelled 26 tasks, 24 help decisions and 6 goals on dev, without suggestions from the AI.
- **The rule for every change:** keep it only if it adds no new errors on my labels or on the
  example. Changes measured and **not** kept include a better-scoring prompt that added one new error
  (D18), a proof-of-payment closing rule (D21) and an undated-promise reminder rule (D22). Each one
  is recorded in [ai-logs/DECISIONS.md](ai-logs/DECISIONS.md).

## Known limits

- **Wrong message:** the most common miss is picking the wrong message when one request spans
  several. That's 11 of dev's 24 missed tasks.
- **Help is weak:** 0.21 on my labels, below the 0.50 an always-"leave" answer gets. It follows
  the test the organisers stated for help (FAQ, 11 Nov) rather than being tuned to my labels; see [WRITEUP.md](WRITEUP.md).
- **Thin evidence:** people with little to read default to "friend", and parent, sibling and
  relative get mixed up.

## Run it

```bash
./run.sh example out.json            # the one command the organisers run
python3 check.py example out.json    # score it (example/ has answers)
python3 -m unittest discover -s tests -t .
```

The LLM settings come from `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL`, for any OpenAI-compatible
API. Without them, the pipeline runs rules-only and still writes a valid output.

## Repo layout

| Path | What it is |
|---|---|
| `coldstart/` | The pipeline: `contacts`, `circles`, `orgs`, `loops/` (candidates, chunks, extract, verify, policy, fallback), `goals/`, `lexicons/` (cue words), `prompts/` |
| `eval/` | Scoring, hand-label tools, cache-only rule lab, permutation, determinism, failure injection, cost and runtime simulation |
| `tests/` | 302 unit tests on synthetic data and the public example |
| `tools/` | Session-log exporter with redaction, synthetic six-week input builder |
| `ai-logs/` | My 20 Claude Code sessions, plus [SCORES.md](ai-logs/SCORES.md) and [DECISIONS.md](ai-logs/DECISIONS.md) |
| `plan/plan.md` | The design plan and the organisers' FAQ answers |
| `WRITEUP.md` | The write-up submitted with the entry |
| `CHALLENGE.md` | The organisers' starter-kit README |

## Working with AI

I built this with Claude Code over 20 sessions. Each one is exported in [ai-logs/](ai-logs/), with an
index row in my own words saying what I asked for, what the AI found by itself, and what I changed
or rejected. Message text from the challenge data is redacted.

## Data and credits

The challenge data is not in this repo (it is gitignored). `run.sh`, `llm.py`, `check.py`,
`schema.json` and `example/` (a made-up person, Meera) come from the organisers' starter kit.
