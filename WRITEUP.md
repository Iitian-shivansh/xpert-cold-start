# Write-up

Model: **`nvidia/nemotron-3.5-super-vl`** (OpenRouter, paid id, reasoning off). "Dev" is the dev data and
its answers; "Meera" is the public example. Numbers: `ai-logs/SCORES.md`; decisions: `ai-logs/DECISIONS.md`.
The data README says dev's loop answers come from the organisers' system and the hidden set is labelled by
hand, so I also checked every change against Meera's loops and my own dev labels (26 loops, 24 help, 6 goals).

## What I focused on, and why

Open loops (found, closed, help) are 38 of the 100 points, so most of my time went there. First I read
`check.py`, because wrong answers can cost points:

- **Status:** saying "done" earns p − (1 − p), saying "open" earns 1 − p. So I say done only if **p > 2/3**.
- **Help:** a correct "leave" earns 1, but assist or remind on a "leave" loop costs 1. So I act only when it
  is **more than twice as likely as leave**.
- **Loops found** is F1, so duplicate and extra loops lose points.

Circles and orgs got one late pass with general rules, because loops depend on them (who a person is
decides a loop's owner and help). Chats (dev 0.91) and goals (0.60) were already decent, so I left them.

## My approach

1. **Rules for the basics.** Contacts, circles, orgs and chat links come from rules that store a reason.
   Our code reads dates in English, Hinglish and romanised Bengali.
2. **Pick likely loops, then ask the LLM.** From the last 14 days, messages that sound like a task are sent
   with 4–8 messages around them, in ~9k-token requests (8 on dev). The model only finds loops in those.
3. **Check every answer.** Ids must be ones the model was shown and owners must be in the chat.
4. **Status and help by fixed rules.** "Done" needs a closing message and confidence above 2/3. Help follows
   Arjun's own test (FAQ, 11 Nov): his or his wife's own plans → leave; someone else's task → leave, unless
   it is overdue and Arjun is waiting → remind; his dated promise or decision → remind, or assist if the
   assistant can do the prep. Goals: one LLM request, at most 6.

**Reliability.** With every name and id changed, rules-only scores the same. If all calls fail, the output is still valid.

| | dev /64 | help (my labels) | my loops found / closed | Meera loops found / closed |
|---|---|---|---|---|
| LLM | **34.3** | 0.21 | **0.57** / 0.35 | **0.86 / 0.90** |
| rules only | 32.6 | 0.50 | 0.47 / 0.42 | 0.55 / 0.40 |

On dev the two are within run-to-run noise. I kept the LLM because of a rule set before measuring: keep it
only if it clearly wins on Meera's loops (a fairer test, since the prompt's example is made up). It won by
about 4 points on found and 7 on closed.

**Compared with the organisers' baseline** (dev, /56):

| | circles | orgs | chats | found | closed | total | $ / 1k msgs | calls | time |
|---|---|---|---|---|---|---|---|---|---|
| baseline | 4.7 | 1.4 | 6.0 | 2.0 | 3.4 | 17.5 | $0.038 | 110 | 15.5 min |
| ours | 9.7 | 3.8 | 7.3 | 3.3 | 4.5 | **28.6** | **$0.0069** | 9 | ~70 s |

## What it costs

Paid rate ($0.15 / M tokens in, $0.50 / M out); token counts from the same model's `:free` id.

| | messages | requests | tokens in / out | **$ per 1,000 msgs** |
|---|---|---|---|---|
| dev | 4,502 | 9 | 100k / 32k | **$0.0069** |
| 6-week size (dev × 3) | 13,506 | 10 | ~162k / ~36k | **~$0.0031** |

Under the full-points bar ($0.0095, a quarter of the baseline). Loops are 93% of the cost, goals 7%, rules
free. It stays cheap because only messages around likely tasks in the last 14 days are sent (1,919 lines on
dev, not ~2,850 messages).

## Where it's wrong

Rates are measured on the final code. **Expect** ranges are my guesses for the hidden set.

- **Circles** (dev 33/41). Little to read defaults to *friend*; parent / sibling / relative get mixed up.
  **Expect 20–35% wrong.**
- **Orgs** (dev 0.48). Orgs seen in only a few messages are missed (a company never named, a holiday home).
  **Expect 0.3–0.5.**
- **Loops found** (dev precision 0.15 / recall 0.62; Meera 0.82 / 0.90). The main mistake is picking the
  wrong message when one request spans several: 11 of dev's 24 misses. Dev's answers list fewer loops, so
  dev precision looks worse than it is. Some loops may point at vague lines ("let's talk later").
  **Expect recall 0.7–0.85, precision 0.4–0.6.**
- **Loops closed.** I say "done" less often on purpose (dev: 11 of 22 done loops left open, 2 of 17 open
  loops called done; Meera 9/9). **Expect ~40% of done loops left open, 10–20% wrongly called done.**
- **Help** (0.21 on my labels). The rules get 2 of my 14 assists / reminds and make 2 wrong assists; undated
  promises stay "leave". **Expect most assists missed, dated reminds mostly right, 1–2 wrong assists per 10.**
- **Goals** (dev F1 0.60). One goal merged into another, one missed. **Expect F1 0.4–0.6.**
