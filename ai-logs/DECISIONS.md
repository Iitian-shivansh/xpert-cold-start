# Decisions

## D1 (S3): how to find ME's @handle

- **Decision:** resolve *every* `@<digits>` handle to a person by score = chats covered + 0.5 × "spoke first after the mention" − 1 × "wrote the mention"; the winner needs a margin of 1. ME's handles are the set that resolves to ME. Chats with ≤2 members add no coverage, and one mention never resolves.
- **Alternative:** the handle most often followed by an ME message (the first idea in the plan).
- **Why:** ME is in every chat, so a handle mentioned across many groups with no other common member is ME's. On dev the true ME handle spans 12 chats where the best other person covers 7, but ME speaks after only 6 of its 17 mentions. The follow-up signal alone is weak in busy groups. It also gives handles for everyone, and allows several per person (phone vs. LID).
- **Evidence:** the first version also gave ME a single mention in a 2-member group (minus the mentioner, ME is left by construction). Two rules fixed it, each with a test. Dev now has 1 ME handle, 8 of 53 handles resolved and 17 messages addressed to ME.

## D2 (S4): community groups can belong to the company

- **Decision:** a community group is tied to an org when its name contains the org's alias, or when it shares a distinctive name token (stopwords like "circle", "community", "connect" excluded) with one of that org's alias-tied community groups, or failing that shares members with them. Otherwise it goes to its most active member, like any non-org group.
- **Alternative:** treat every community group as outside the org (the group typer's default reading of "community").
- **Why (my hypothesis):** most "community" groups looked like the company's own community, the series of circle/connect groups, with only the generic founders/club groups unrelated. A big community the company runs is part of the company; a forum you happen to be in is not.
- **Evidence:** on dev it ties all 10 of the company's community groups and none of the 3 generic ones. Chats went from 3.80 to 7.32 / 8, and the company pairs at J = 0.82.

## D3 (S6): circle rules use guards, not a re-ordered priority list

- **Decision:** the rules keep the plan's order (seed, spouse, staff, vendor, client, colleague/partner, family, friend, propagation, default friend) and the first that fires decides. Rules that read *group membership* or *chat vocabulary* as work evidence are skipped for anyone with family evidence (ME's surname, or a kin term in their name or in ME's greeting). Rules that read a person's own name ("… Driver", "… Trading Company", an org alias) always fire. Every rule that would also have fired is kept in `Decision.others`.
- **Alternative:** a weighted score per circle, or moving family above the work rules.
- **Why:** relatives sit in the work groups of a family business, so "in a client group" must not beat "has ME's surname". But a contact name is the user's own label and should beat both. A fixed order plus explicit guards keeps every decision a single readable reason, which a live correction needs.
- **Evidence:** dev circles 0.122 → 0.780 (32/41). Two bugs found on the way, each now pinned by a test: ME's message "mummy is asking…" was read as addressing the spouse as mummy (address now needs a greeting word before the term), and one "ok mumma" in 378 messages still vetoed the spouse (a greeting-derived kin term must be ≥ 5% of ME's messages, and only kin terms in a *name* veto the spouse).

## D4 (S6): org links need a direct tie to ME

- **Decision:** a colleague, partner or staff member is linked to an org only if they have a 1:1 chat with ME, or quoted / @-mentioned ME (or were by ME) in a group, or are seeded. `ORG_LINK_NEEDS_DIRECT_TIE` in config.
- **Alternative:** link everyone the circles call colleague or staff (what S5 did once circles existed).
- **Why:** with real circles, every member of an internal or home_ops group became a colleague or staff member and was linked. The key links only people the user actually deals with, and an org's Jaccard counts every extra person against it. This is also the S5 rule "never link random group members".
- **Evidence:** dev orgs 0.420 → 0.465. The seeded company paired at J 0.24 with 29 members (key: 12) before, J 0.47 with 13 after. Chats unchanged.

## D5 (S6): the shared-surname rule only fires for rare surnames

- **Decision:** "shares a surname with a seeded relative or the spouse → relative" fires only when at most `CIRCLE_RARE_SURNAME_MAX` = 3 contacts carry that surname, the relative included.
- **Alternative:** any shared surname (S6's first version).
- **Why (my call):** common surnames are shared by unrelated people, and the hidden set has ~3× more people than dev.
- **Evidence:** no change on dev (32/41). The one scored person it decides has a surname exactly 3 contacts carry, so a cutoff of 2 would have lost it. I kept 3 rather than fit the threshold to that case.

## D6 (S7): organiser answers on the loop window and on quotes

- **Decision:** `loops_scored_from` is computed exactly as the organisers stated it (FAQ, 4 Nov): 00:00 IST at the start of the day 14 days before the IST date of the last message (`coldstart/loops/window.py`). Loop candidates start one day earlier (`LOOP_WINDOW_MARGIN_DAYS = 1`), and both numbers are in config. `eval/window_sim.py` now calls the same function with 7 days, so the dev "win7" view uses the hidden set's rule instead of "last timestamp − 7 × 24 h".
- **Decision:** nothing in loop candidates reads `quoted_id`. The organisers confirmed it is null everywhere, hidden set included. The quote handling written in S3/S4 stays: turns split at a quoted message (`corpus.py`), and a quote counts as a direct tie to ME in `contacts.py` (used by D4). With null quotes these never fire, so they're harmless dead code. Removing them would touch tested code for no gain. On the hidden set, D4's direct tie therefore comes from 1:1 chats and @mentions only.
- **Why:** listing loops before the cutoff costs tokens and earns nothing, and a window view that doesn't match the hidden rule would make dev numbers misleading.
- **Evidence:** dev's win7 cutoff moved from 30 Aug 22:59 to 30 Aug 00:00 IST. The scored deduped key loops are now 47 of 63. Scores don't move, because loops are still empty in the output.

## D7 (S7): loop candidates favour recall; three scope choices

- **Decision:** a candidate is a message in the window, in a 1:1 chat (or a two-person group) or in a group ME writes in or is @-mentioned/named in, that involves ME when it's in a group (ME wrote it, it addresses ME, or it's within 6 messages and 6 h of ME's message), has real text (not bare media, a forward, or only greetings/acks), and carries a cue: request, commitment, deadline, question, date, clock time, or money. Cues are in `lexicons/loop_cues.json`, grouped by English, Hinglish and romanised Bengali.
- **Scope choices, each a config switch:**
  - Groups where ME is silent and never mentioned are skipped. This loses one dev loop.
  - Bare media is skipped. This loses one dev loop, sourced on a photo.
  - **Turn cues are off.** Letting a message borrow cues from its own turn found 1 more dev loop for 140–330 more candidates. That loop's chat is sent to the LLM anyway, because the message next to it is a candidate.
  - **Occasions are on.** The first birthday or anniversary wish of the day in an in-scope group is a candidate. The dev key has 6 "wish X" loops, but the public example's key has none, so whether to *emit* them is left to the extraction step. As a candidate it costs 4 marks and no extra chats.
- **Why:** the LLM reads the whole window of every chat that has a candidate and filters. So missing a chat entirely is the costly error. Missing one message inside a chat that's already sent is cheap.
- **Evidence (dev, deduped key):**
  - The lexicon as first written from general knowledge: 50/63 sources found, 692 candidates.
  - After looking at the misses, I added clock times, money words and amounts, "required", and the "ill <verb>" typo. These are general cue types, but the misses told me to add them: 54/63.
  - Plus occasions: 55/63 (0.873) at 751 candidates, 17% of the window's messages.
  - Chat-level recall is 62/63 (0.984). The one chat missed is a silent group.
  - Win7 view: 40/47 (0.851) message-level and 46/47 chat-level.

## D8 (S8): LLM client and loop extraction (plan 4.5 c–d)

- **Client** (`coldstart/llm_client.py`): it keeps `llm.py`'s contract (the three `LLM_*` variables, `/chat/completions`, one `usage.jsonl` line per real call with the same fields), plus cost, reasoning tokens and a tag. It doesn't call `llm.chat` itself, because that returns only the text and hides the status code, headers, cost and finish reason that retries and logging need.
  - **Retries:** backoff on 429, 5xx, timeouts and error bodies, honouring Retry-After and OpenRouter's reset header.
  - **Stop rules:** a daily-quota 429, a 402, or a 401/403 stops all calls at once.
  - **Capabilities:** `json_object` and `seed` are sent only when `<base>/models` lists them, and are dropped if the endpoint rejects them.
  - **Deadline:** no call starts after 20 min.
  - **Dev mode** (`COLDSTART_DEV=1`, set by `eval/evaluate.py`): replies are cached in `.cache/llm/` and paid model ids are refused. The scored run sets neither.
- **Chunks** (`coldstart/loops/chunks.py`): each candidate gets 4 messages before and 8 after. Spans within 3 messages merge, and chats are packed into ~7k-token requests. On dev that is 10 requests for 2,131 lines.
  - **Trade-off against D7:** D7 assumed whole chats would be sent. With spans, 59/63 dedup-key sources are shown to the model, not the 62/63 chat-level ceiling.
- **Prompt** `coldstart/prompts/loops_extract.md`, version `loops-v1`:
  - Wording: the challenge's own loop and help definitions, and strict id rules.
  - Few-shot: the public Meera example only. Its "Ghar" group was added by hand, because ME is silent there and the candidate rules skip it, though it holds 2 labelled loops. Das Printers' circle was corrected to vendor.
- **Safety checks:** `source_msg` and `closed_by` must be ids shown in that chunk; `closed_by` must also be in the same chat and later than the source. `owner` must be ME or a chat participant. `chat_id` comes from the message, and `due` from our timeparse. A duplicate source keeps the first. Status and help are still the model's own; 4.5 e–h come next.
- **Reasoning off** (`LLM_REASONING`): with the default on, Nemotron Ultra spent the whole completion budget thinking and half the chunks came back empty. Off, every chunk worked, with 1/7 of the completion tokens and the same matches on the smoke subset.
- **Model for development:** `google/gemma-4-31b-it:free` was the first choice (Gemma is strong on Indic languages, and its paid id costs ~4× less than Nemotron's). But its free route was rate-limited upstream all session, so v1 is measured on `nvidia/nemotron-3-ultra-550b-a55b:free`. S14 decides the scored id.
- **Evidence:** dev dedup loops found 0 → 0.23 F1 (P 0.14, R 0.60) and closed right 0 → 0.32, for a total of 20.40 → 28.0 / 56. The real prompt tokens were ~29% above the chunker's estimate (`LOOP_CHARS_PER_TOKEN` 3.2 should be about 2.5), so actual requests are ~11k prompt tokens. Left as is, because recalibrating re-chunks and needs a fresh 10-request run.
- **Note for S14, the reasoning setting:** the scored run won't have my `COLDSTART_LLM_REASONING` env var, which is dev-only. So whichever model we finally name needs its reasoning setting in `config.LLM_REASONING` itself. Nemotron Ultra returns empty replies without `{"enabled": false}`.
- **Note for S8, the token estimate:** chars per token is really ~2.5, not 3.2. Fix `LOOP_CHARS_PER_TOKEN` in S8: any chunk change costs a new 10-request run, so it goes in with S8's other chunk changes.
- **Note for S8, ME-silent groups:** the S6 rule that skips groups where ME is silent stays for now. In S8, measure how many candidates it would add to include ME-silent *family* groups, and decide from that number.

## D9 (S9): deterministic loop rules, source choice, loops-v2 (plan 4.5 e)

- **How rules were measured.** `eval/loops_lab.py` replays the cached replies through a cache-only client (it can't send a request), applies the rules one at a time, and scores each step with `check.score`. It also runs the Meera key's own loops through every rule: a rule that drops or moves one of them contradicts that key, whatever it does on dev. The organisers' data README says dev's loops come from "our current system" ("good, not perfect") and that the hidden set is labelled by hand; it says nothing about how the example was made. We treat Meera's key as the closer guide to the hidden one because of what we observed: its done loops carry closing messages and it has no wish loops, while dev's done loops have none and it labels birthday wishes.
- **Kept, on by default** (`coldstart/loops/verify.py`, switches in `config.py`):
  - **Group owner:** in a group of 5+ people (ME included) that isn't typed family, a loop owned by someone else is dropped. Dropping it in every non-family group looked better on dev, but Meera's key has a colleague's promise in a 3-person team group, and dev's small-group drops (24 of 46) included a 3-person household group of the same kind.
  - **Source choice "request"** (the ask when someone else asked, ME's message when ME volunteered). On dev's key, where an ask is followed by ME's reply, the key picked the ask 31 times and ME's reply 8 times. On strict pairs (an ask cue, then an acceptance cue from ME) it was 6 to 2. The "commitment" variant loses 2–3 matches. An acceptance has to be a bare ack or ≤ 6 words with a commitment cue, and an ask must not carry the asker's own commitment cue. The first, looser version moved two of Meera's volunteered promises onto the previous message. The model already picks the ask, so on dev the rule moves nothing; it is a guard.
  - **Dedupe:** same source, or same chat and owner with titles overlapping ≥ 0.6, ≥ 2 shared words (names of the chat's people removed, plurals folded) and ≤ 48 h apart. They merge into the earliest loop, which takes the latest one's status. "≥ 2 shared words" came from the v2 run, where one shared child's name merged two tasks and cost a match.
  - **Due grounding** (`extract.verify`): `due_text` must appear in that chat's lines of the chunk before our timeparse reads it. 2–5 per run did not.
- **Measured, kept off:**
  - **Source must be a candidate line:** dev 11 FP removed, 0 TP lost, but Meera has an implicit ask with no cue word ("about to run out").
  - **Drop ME's asks to others** (owner ≠ ME, ME wrote the source): dev precision up but total down (it also loses 4 correct statuses), and Meera labels exactly this case.
  - **`loop_conf` threshold:** the model rates almost everything ≥ 0.8. At 0.8 it removes 15 loops including 2 matches; at 0.9 it is a disaster.
  - **Same-burst merge** (≤ 3 messages, ≤ 30 min): +0.1 on v2, but on v1 it merged different tasks the spouse sent in one burst, and the key labels those separately.
  - **Rejected outright:** "answered question" and "model said leave". Both look good on dev, but Meera labels an answered question as a done loop, and leave loops are still loops.
- **What the rules can't fix.** The key picks the first, middle and last line of a multi-line turn about equally (12 / 9 / 12, plus 30 one-line turns), so there's no rule for multi-message asks. Most remaining FPs are plausible loops the dev key doesn't label. Tuning further toward it risks fitting the organisers' current system, not the hand-labelled hidden key.
- **`loops-v2`** (one full run, plus one subset request first): sharper not-loops (instructions done on the spot, ME's quick questions, others' announcements, casual plans, work-group hand-offs), followup = waiting for a deliverable, not an answer, `loop_conf`, and group types in chat headers. Model loops 273 → 205 before rules; final dev 29.0 / 56 (loops F1 0.23 → 0.30, P 0.14 → 0.20, recall unchanged at 0.60, closed 0.32).
- **Chunks:** `LOOP_CHARS_PER_TOKEN` 3.2 → 2.5 (S7 note done), `LOOP_CHUNK_TOKENS` 7000 → 9000, so real requests stay ~11k tokens and 10 per dev run. The estimate is now within ~3% (109.3k estimated vs 109.8k billed on v1's chunks).
- **ME-silent family groups** (`LOOP_SILENT_FAMILY_GROUPS`; measured off, then **turned on by the user's call**: it costs nothing and the example key has loops there): dev has 8 such groups. Including them adds 10 candidates from 5 of them, ~49 lines and ~2.2k tokens, and 0 extra requests at the new chunk size. Dev gains nothing: its one key loop in such a group has no cue word, so it stays out either way. Meera's 3 family-group loop sources all become candidates.
  - **Run with it on** (4 requests, 6 chunks from cache): 29.0 → 28.7 / 56 dedup (28.6 win7). The family groups add 3 loops, all FP on dev (the dev key has none there). The other change is the model's run-to-run variance on the 4 chunks that were re-packed: 3 new matches, 2 lost, one of them with a right open status. So one dev run moves by about ±0.3 from re-packing alone, and differences smaller than that between runs are noise.

## D10 (S10): status and help policy (plan 4.5 f–g)

- **Thresholds come from the scoring, not from tuning** (`check.py`). Closed right: a right status earns 1, "done"/"dropped" on a loop the key has open costs 1, "open" on a finished loop costs 0. Saying done is worth p − (1 − p) against open's (1 − p), so **done only when p > 2/3** (`STATUS_DONE_MIN_P`, same for dropped). Help: the right action earns 1, assist/remind where the key says leave costs 1, leave costs 0, so **act only when P(action) > 2 × P(leave)** (`HELP_ACT_OVER_LEAVE = 2`). With the model's `help_conf` c for its action and at most 1 − c left for leave, that is c > 2/3.
- **The model's confidences can't carry that alone.** Every done it gave on dev was rated 0.9–0.95, right or wrong; help confidences are 0.7–0.9. So the thresholds are a floor, and the closing message decides.
- **Where closed-right is lost (dev, cached `loops-v2`, 39 matched loops).** Key → ours: done→done 7, done→open 16, open→done 2, open→open 14. The dev key gives no closing message for any of its 49 done loops (Meera's gives one for every done and dropped loop). Reading what follows each of the 16 key-done / ours-open sources (up to 72 h): about 13 show nothing that closes them (pay requests never confirmed, event announcements nobody answered, long threads that move on); 1–2 are a question ME answered in the next lines; none has a closure word later outside the shown span. The dev key seems to mark done from knowledge outside the messages (none of its done loops has a closing message); the example key marks done only where the chat shows a closing message. So this gap is not chased by rules or by the prompt (a prompt pushed toward "assume done" would earn −1s on the hand-labelled hidden key).
- **Policy** (`coldstart/loops/policy.py`, one function `decide`, cue lists in `lexicons/loop_status.json`, run as the last rule in `verify.py`):
  - **done** needs the model's closing message, status_conf > 2/3, and no veto ("not yet", "pending", "will do", "let me think", "later"). It holds with a closure cue ("paid", "booked", "bhej diya", "hoye geche"), media from the owner after a pay/send ask, or any substantive reply. A bare ok / thumbs-up / media counts only when the source asked a question ("call me back" → "ok" accepts the task, it doesn't close it).
  - **dropped** needs a cancel cue ("never mind", "rehne do", "lagbe na", "can't make it").
  - **help table**, first row that fires: owner ≠ ME and a followup past its due → remind; owner ≠ ME → leave; personal (health, grief, relationships, a child's behaviour) → leave; ME owns, private reversible prep (find, compare, book options, draft) → assist, `needs_yes` when the step sends, pays, books or contacts; ME owns with a date → remind at due − 1 day 10:00 IST, never earlier than 2 h after the data ends; otherwise the model's assist/remind only at help_conf > 2/3, else leave.
- **Measured and changed: done needs a closure cue (the plan as first written).** Dev dedup 28.75 → 28.08 (closed 0.30 → 0.25): it removes one false done but three right ones. I then read all 27 of the model's dones that have no closure word: most are real closures a human would accept (a reply naming who will pick someone up, ME sending the details that were asked for, someone saying they joined the call or spoke to the person), and the wrong ones are mostly bare acceptances, which the ack veto catches. At roughly 3 of 4 right, above 2/3, dropping them loses expected points, so cues veto rather than being required. The strict version stays behind `STATUS_DONE_NEEDS_CUE`.
- **Measured and rejected: promote an open question to done when ME answers within 4 messages.** +2 right, −2 wrong (net −2 after the penalty), and two of the "answers" were a counter-question and "will research".
- **Cue lists** were written from general knowledge of Indian WhatsApp before reading dev cases. After reading them I added only single general words (told, informed, spoke, called, joined, arranged, handled; cancel: skipping, can't make it, not coming). On dev these change one unmatched loop, a cancelled game, to dropped.
- **Result:** dev 28.7 / 56 dedup, unchanged (2 false closures stay, both with a closing message that looks like a closure: one is a different task in the key). The policy is a guard for the hand-labelled hidden key, not a dev gain. Meera check: all 10 statuses and all 5 help actions come out as labelled, from either accepted source. 0 requests this session.
- **Help, scored against my own labels** (`data/silver/help.json`, all 24 open dev loops: assist 12, leave 7, remind 5). I labelled from the message, not the title: assist when it's something findable, orderable or draftable; remind for a talk with a time; leave when Arjun is waiting on someone or has to be there in person. 14 of the 24 are matched and still open in our output; the rest are recall misses or loops we close, so help can't score on them. Dedup view:
  - the model's own help: 0.08 (0.8 / 10), 4 −1s;
  - the first table: 0.04 (0.4 / 10), 4 −1s. Owner ≠ ME came first, so talks the model gave to the other person ("discuss with me tomorrow") became leave. Assist words were read from the source text too, so an unrelated "find" in the message fired assist;
  - **after three changes my labels showed were needed: 0.25 (2.5 / 10), 3 −1s** (win7 0.30). The changes: (1) a talk or meeting with a date → remind, whoever the model made the owner, checked after "personal" (a personal talk stays leave); (2) ME's own question → leave, since ME is waiting on the answer; (3) assist words are read from the loop's title only.
  - **Left alone:** one leave loop where Arjun has to decide something (the model's assist at 0.8 passes the bar, and there is no general cue for it); one that needs him there in person, which only the key's title says; one staff-instructions loop rated 0.70, the same as a correct assist; one remind I gave a loop where he waits on someone, which contradicts my own leave rule; one talk whose time isn't in the message. Meera still 10/10 statuses and 5/5 help.

## D11 (S9b): midpoint retro, re-prioritised for 6–12 Nov

- **Where we stand (dev dedup 28.7 / 56):** circles 9.4 / 12, orgs 3.7 / 8, chats 7.3 / 8, loops found 4.1 / 14, loops closed 4.2 / 14. Goals (8) and help (10) aren't labelled on dev: goals are 0, help is 0.25 on my own labels. The other 26 of the 100 points are cost 12, write-up 7 and runs-with-one-command 7. We're about a day ahead of the plan's timeline (status and help were due 7 Nov).
- **What the retro argued against the plan as written (S10 → S11 → S12 → S13 → S14 → …):**
  1. **Making sure the scored run actually works comes before any quality work, not on 9–10 Nov.** (Corrected by the user: the retro first assumed the hidden set fits inside the loop window like dev's ~13.7 days and estimated ~40 chunks. The starter README says the hidden set is the six weeks after dev, so only its last 14 days, about 5.5k messages or ~1.2× dev, are extracted: about 12–15 chunks.) At the measured median of 76 s per chunk (max 329 s) with 3 workers, that's ~6 min plus a slow tail, well inside the 20-min `LLM_DEADLINE_S`. So the deadline is a smaller risk than first argued, but the run still carries up to ~30 of the 74 scored points (loops, closed and help) plus the 7 for runs-with-one-command. The model id, its reasoning setting (needed in `config.LLM_REASONING`, D8), the worker count and `:free` vs. paid have to be settled. **The check:** build a fake six-week set (dev shifted in time 3×, new ids) and count chunks with `python -m coldstart.loops.extract <set> --dry-run`, so the real shape is tested at 0 requests.
  2. **The model decision also drives cost (12 points, as many as circles), which we haven't looked at yet.** The paid id of the current model is ~$0.03 per 1,000 dev messages, about 3× the plan's target. Choose the model before tuning more prompts on Nemotron. But pick it once goals have a prompt, so the bake-off covers both prompts that call the model.
  3. **S10 (no-LLM fallback) is low expected value as a full session.** The output is already always valid. A full template fallback only pays when the endpoint is down. A slim version is worth it: when a chunk fails or the deadline cuts it, emit that chunk's strongest-cue candidates as open / leave. "Open" can't cost points on closed, so partial failures degrade gracefully. Fold it into S13's failure injection and timebox it to ~2 h. The LLM vs. no-LLM table for the write-up still comes out of it.
  4. **Cut S12 (circle tie-break).** It has 41 scored people, so the gain would be noise, and it spends requests and cost points. The plan already lists it first to cut.
  5. **Stop tuning loops and help on dev.** Run-to-run noise is ±0.3, dev's loops come from the organisers' current system while the hidden key is labelled by hand (data README), and help can't climb past loop recall (10 of 24 labelled open loops aren't found or are closed by us). Further rules would be overfitting.
  6. **Move S18 (mock live correction) to after submission.** Shortlist calls start 16 Nov, so it doesn't need a slot before the deadline.
- **Request budget is the binding constraint:** 50 free requests a day, ~10 per full dev run. Goals plus a 2–3 model bake-off fits only if they're on different days and the cache stays warm.
- **Proposed order** (recommended; the user decides):

  | day | session | why |
  |---|---|---|
  | 6 Nov | **S13a run-readiness**: a fake six-week set (dev shifted 3×, new ids), chunk count with `--dry-run` (0 requests), workers and deadline, model and reasoning in config, fresh-clone docker run with `--network none` | protects the run that carries ~30 points, plus the 7 for runs-with-one-command |
  | 7 Nov | **S11 goals**, one LLM call, the user's silver goals written first | 8 points at 0; even F1 0.3–0.5 is +2.5–4 |
  | 8 Nov | **S14 bake-off** on loops + goals, 2–3 free variants, then **freeze the model** | cost (12) and reliability; it needs the goals prompt to exist |
  | 9 Nov | **S13b robustness**: permute, determinism, failure injection, plus the slim per-chunk fallback (S10) | generalisation to the renamed hidden set |
  | 10 Nov | **S15 review** and fixes, **feature freeze** | |
  | 11 Nov | **S16 write-up, S17 logs, submit v1**, send the repo invite | write-up is 7 points; the invite expires in 7 days |
  | 12 Nov | buffer, fixes only, resubmit by the evening | |

  Optional slot if a day frees up: an orgs breakdown (4.3 points of headroom, 0 requests), but only if it finds a general cause such as extra orgs, not a dev-specific fix.

## D12 (S13a): run-readiness: the scored run's size, workers, a hard deadline, reasoning in config

- **Size, measured at 0 requests.** `tools/synth_input.py` builds a fake six-week input from dev: 3 copies 14 days apart, so weekdays and times stay as they were, the same chats, fresh message ids in time order. It is written under `data/` and never committed. `--overlay` adds a second copy of the last two weeks in new chats, as a 2× upper bound. `python -m coldstart.loops.extract <set> --dry-run`:

  | input | messages | candidates | chunks = requests | est. prompt tokens | rule stages |
  |---|---|---|---|---|---|
  | dev | 4.5k | 757 | 10 | 115k | 9.6 s |
  | six weeks | 13.5k | 845 | **15** | 152k | 13 s |
  | six weeks + 2× last two weeks | 18.0k | 1,602 | 25 | 267k | 90 s |

  Tokens grow 31% over dev but chunks grow 50%: greedy packing in chat order leaves two small chunks (1.9k and 2.3k tokens). Better packing could save ~2 requests, but it re-packs dev too (±0.3 noise), so not now.
- **The deadline wasn't hard (fixed).** `urlopen`'s timeout limits each socket read, not the call. S7 logged calls of 286–338 s under `LLM_TIMEOUT_S = 240`, so a reply trickling keep-alive bytes could hold a worker, and the whole run, past 30 minutes. Each HTTP call now runs on a daemon thread with a wall-clock cap (test: a server sending a byte every 0.1 s is cut at the timeout). So the LLM phase ends by `LLM_DEADLINE_S + LLM_DEADLINE_GRACE_S` = 24 min after the pipeline starts, and the run by ~24.5 min at worst.
- **Consequence for the model choice:** with a hard cap, a chunk slower than the timeout fails on every retry. `eval/runtime_sim.py` with a 2× slower model loses a chunk in ~87% of runs at 240 s. **At the S14 bake-off, set `LLM_TIMEOUT_S` to at least ~1.5× the chosen model's slowest chunk and re-run the sim with its times.** Nemotron's slowest reasoning-off chunk is 168 s, so 240 s stays.
- **Workers 3 → 5 (user's choice after seeing the numbers).** `eval/runtime_sim.py` replays the 26 reasoning-off call times in `usage.jsonl` (median 66 s, max 168 s) through the thread pool, 10k runs. Each chunk's time is drawn once and jittered ±25% per attempt; failures cost 2 s or a whole call, then back off like the client; 2% of attempts hang until the timeout. Loop-phase p99 in minutes:

  | chunks | fail / attempt | 3 workers | **5 workers** | 8 workers | runs losing a chunk (5) |
  |---|---|---|---|---|---|
  | 15 | 10% | 13.4 | **10.6** | 9.7 | 0.01% |
  | 15 | 25% | 15.5 | **12.7** | 11.5 | 1.7% (5 attempts used up, not time) |
  | 25 | 25% | 20.8 | **16.0** | 13.6 | 3.0% |

  5 gets most of 8's gain with less burst load on rate limits, which the sim doesn't model. Deadline 20 min, grace 4 min and timeout 240 s are unchanged, leaving ~5.5 min of the 30 under the hard ceiling.
- **Chunks that don't finish** (deadline, quota, 5 failed attempts) give no loops today; the rule-based parts are unaffected. The slim per-chunk fallback (strongest candidates as open / leave) is S13b on 9 Nov.
- **Reasoning in config (D8 carry-over).** `config.LLM_REASONING_BY_MODEL` is keyed by model id with the `:free` / `:variant` suffix stripped; Nemotron Ultra → `{"enabled": false}`. A model not in the table gets `LLM_REASONING`. `COLDSTART_LLM_REASONING` still overrides, for dev only. The client logs model, reasoning, workers and deadline at start. Dev eval without the env var: the same cache keys, 10/10 hits, 0 requests, 28.7 / 56 dedup.
- **Fresh clone, `python:3.9-slim`, six-week set** (the clone plus this session's diff):
  - `--network none`, no `LLM_*`: valid, exit 0, 30 s.
  - `--network none` with `LLM_*` set: every call fails DNS and is retried 5×, so ~2 min of backoff per chunk. Valid, exit 0, 629 s with 3 workers. Kept: a "stop after N network errors" breaker could throw away the real run's LLM part on a short blip, and this case already ends inside the cap.
  - With the network (free Nemotron, scored-style: only `LLM_*`, no cache, no env reasoning, 5 workers): 15/15 chunks OK, 0 retries, 150k prompt + 23k completion tokens, calls 1–51 s, **run.sh 94 s**, valid, exit 0. 15 of the day's 50 free requests.

## D13 (S11): goals: rule candidates, deterministic clusters, one LLM request (plan 4.6)

- **Shape.** `coldstart/goals/`: `candidates.py` (rules, whole input) → `clusters.py` (deterministic) → `extract.py` (one request, `prompts/goals_extract.md` = `goals-v1`, then checks). It runs in a thread beside the loop chunks with the same client, so it shares the deadline and the usage log and adds one request per run.
- **Candidates.** A message is in scope when it is part of ME's own conversation: ME wrote it, a 1:1 chat, a group of ≤ 12 where ME writes, or it @-mentions / quotes ME. Skipped: feeds (≥ 20 messages, ME ≤ 5%: dev's news-link chat), others' long messages with a link (forwards), the same ≥ 40-char text in ≥ 2 chats (broadcasts: the one-day product-link push the user left out of the silver goals), birthday / festival wishes. A candidate has an aspiration cue, a topic cue (`lexicons/goal_cues.json`: general vocabulary, plus a few generic words and inflections added after reading the silver evidence, so dev is a little optimistic), or a recurring word (≥ 3 distinct days, ≤ 60% of days, ≤ 4 chats). Dev: 4,502 messages → 1,575 in scope → 717 candidates. Six-week synth: 3,567.
- **Clusters: chat × area, not free text.** Tried first and dropped: (a) idf-weighted Jaccard between 1-hour segments, (b) recurring words clustered by co-occurrence. Each split every silver goal over 3–5 clusters, or chained topics together through filler words. Goals mostly live in one conversation, so: a candidate with a topic cue goes to (chat, top area); one without joins its chat's cluster with the most shared recurring words; same-area clusters in different chats merge at idf-Jaccard ≥ 0.1 (one effort discussed with several people). Rank by distinct days + aspiration lines + ME's lines + chats; a no-area cluster ranks 2 lower. 22 clusters are sent, each with ≤ 12 lines: best-ranked first, ≤ 2 per day. Ties break on ids. Dev 203 lines, ~12k prompt tokens; six-week synth 261 lines, ~16k, 6 s of rules.
- **Rules-only ceiling** (`py eval/goal_labels.py coverage`, 0 requests): every labelled goal has an evidence id among the lines sent. Silver 6/6 (the store-attribution rollout only through K22 of 22). Meera 2/2 plus the seed.
- **The request.** The few-shot example is invented, neither dev nor Meera, so the Meera check stays a real test. The area rules generalise the user's silver calls: renovating the house is home even when the quotes are big; hiring for ME's business, finance staff included, is work; ME's own investing is finances; a one-day push with no follow-up is not a goal; a spouse's or relative's own travel is not ME's goal. Known (seed) goals are listed in the prompt and must not be returned.
- **Checks.** Evidence ids must be lines we showed: others are removed, and a goal with none left is dropped. The cluster keys the model names are bookkeeping only. In the second dev run it put a finances goal under a travel key with three right finances lines, and a per-cluster check dropped the whole goal (F1 0.55). So an id shown in any sent cluster is kept and counted (`evidence_other_cluster`: 5 on that run). Evidence still never points at a line the model wasn't shown. The area must be a schema area; type / horizon default to milestone / 3mo. A goal whose evidence overlaps a more confident goal's is dropped. Keep ≤ 8, ranked by confidence, then evidence days. No key, a failed call or the deadline → no goals; the rule stages are untouched.
- **Seed goal: not output (deviation from plan 4.6 step 4).** check.py ignores an output goal only when it shares the area and an evidence id with the key's seeded goal. A seed goal carrying other ids counts as a false positive, so `GOAL_INCLUDE_SEED = False`, and a returned goal that looks like the seed (same area, most title words) is dropped.
- **Results, prompt `goals-v1`, free Nemotron, 5 requests in all** (dev 2, Meera 2 + 1 loop chunk for the example):
  - Dev vs silver, two runs; the only change between them was renaming the few-shot's contact, which a leak scan found was also a dev contact's name:
    - Run 1: 7 goals, 5/6 matched, F1 0.77. Missed the store-attribution rollout; extras were a lobby panel order and a basketball hoop.
    - Run 2 (committed): 6 goals, 4/6 matched, **F1 0.67 (5.3 / 8)**. Misses: the rollout (the model folded it into the AI-team goal) and pickleball (folded into a "family sports" goal whose ids aren't silver's). Extras: that sports goal and a personal-documents handover (self).
    - So run-to-run variance is about ±1 matched goal. Plan 4.6's bar (silver F1 ≥ 0.5) is met in both runs. The titles read right by inspection.
  - **Meera: F1 1.00 in both runs**: half marathon (M026, M027) and the Coorg trip (M001, M002); the seeded Brightside goal was not returned.
  - Totals now include goals: dev **34.1 / 64** dedup (28.7 / 56 without goals, unchanged; loop replies from cache).
- **Caveats.** The silver goals and the prompt's area rules come from the same person's calls, so dev F1 is optimistic; Meera is the independent check, but tiny. The F1 is one sample at temperature 0 on a free model, and the S14 model may differ. Two runs are not a variance estimate. One matched goal more or less moves goals by about 0.7–1.3 pts.

## D14 (S14): cost pass, capped ME-silent chats, `loops-v3`, model bake-off → Nemotron 3.5 Super-VL

- **Cost pass first** (`py eval/cost_pass.py data/dev`, cache replay, 0 requests). The cached dev run used 127k prompt + 25k completion tokens: loop chunks were 91% of prompt and 96% of completion, the one goals request 9%. Waste, largest first:
  - 1:1 chats where ME (almost) never writes (≥ 20 messages, ME ≤ 5%: a vendor's offers, a shop's updates). Dev has 4, with 0 key loops and 0 output loops, and one of them alone filled most of 3 of the 10 chunks;
  - the instructions + Meera example repeated per request: 3.6k tokens, 32% of loop prompt tokens (cut by having fewer requests, not by trimming the example);
  - `loop_conf`, asked for in every loop but unused since S8.
  - Small: 16 lines sent twice (~1.7k tokens), headers ~5.7k, 0 lines before the window. The goals request was left alone.
- **ME-silent 1:1 chats are capped, not skipped (user's call).** Skipping them outright gave dev 10 → 7 chunks, 6-week 15 → 9. But a vendor chasing a payment ME never answered is exactly the open loop a person reading the chat would mark, and neither dev nor Meera can test that case. So each such chat keeps its last 5 candidates with a money, deadline or request cue (`LOOP_ME_SILENT_*`, `candidates.cap_me_silent`, tests). Dev 10 → 8 chunks (~79k → ~55k transcript tokens), 6-week 15 → 9, dense 25 → 17. Meera has no such chat, so its check passes vacuously.
- **`loops-v3`**: `loop_conf` removed from the field list and the example. Nothing else changed.
- **A lost run.** The first Ultra run took 49 min and only 2 of 8 chunks came back: the laptop was on battery and went into Modern Standby with the network cut (Windows Kernel-Power 506/507, 01:28–02:15). That is not a code fault: the same chunks came back in 30 s once it woke. Bake-off runs after that held a keep-awake request. It cost 5 free requests.
- **Bake-off** (table in SCORES.md). `:free` ids only, the same code, reasoning off for all (the Nemotron family's setting; Super-VL then used 0 reasoning tokens):
  - Ultra (baseline, all chunks fresh on v3): 33.4 / 64.
  - Lightning: 5 of 8 chunks were still invalid JSON after a retry, and its working chunks found 4 / 63. Ruled out.
  - Super-VL: 33.9 / 64. It finds more loops but with more extras (P 0.14), closes better (0.40 vs 0.30), goals 0.60 vs 0.67. 8/8 chunks, 0 retries, slowest call 33 s.
  - No upstream 429s on any of the three. The Meera loop check can't tell models apart (it is the few-shot), so Meera goals and dev decide.
  - Gemma-4-26b was not run: a full run needs ~11 requests and 6 were left. The user's rule was to stop rather than half-run one.
- **Chosen: `nvidia/nemotron-3.5-super-vl`**, the user's rule: the cheapest model within ~1 point of the best. Here it is the best and also 4× cheaper than Ultra on input and ~5× on output. The 0.5-point gap to Ultra is inside Ultra's own fresh-call variance (39 → 35 matched loops between two v2/v3 runs).
  - Reasoning: `LLM_REASONING_BY_MODEL["nvidia/nemotron-3.5-super-vl"] = {"enabled": False}`. A cached re-run without the env var gave 9/9 hits and the same score. Not tested with reasoning on (quota).
  - `LLM_TIMEOUT_S` 240 → 120: 3.6× its slowest call (33 s; the goals request takes 6 s on dev, about 8 s at 6-week size). `eval/runtime_sim.py --model ... --tag-prefix loops/loops-v3/` (new filters), 9 and 17 chunks, 5 workers: at 120 s no chunk is lost beyond the 1–2% from repeated failures, even when every call is 2× slower; p99 3.8–8.3 min. At 60 s, 2× slower calls lose a chunk in 51–85% of runs. 240 s only lengthens the tail.
  - `json_object` and structured outputs are listed for its free endpoint; `seed` is listed but not relied on.
- **Run-to-run variance: about ±4 matched loops.** Two Ultra runs with all chunks fresh (loops-v2 → v3, otherwise the same prompt) matched 39 and 35 of 63 dedup loops. The misses were spread over the same chats, and none were in the newly capped ones. That is ~±0.6 pts on loops found alone, more than the ±0.3 measured in S8 when only 4 chunks were re-packed. So any dev difference under ~1 point between runs or models is noise.
- **Free id vs paid id: we name the paid id `nvidia/nemotron-3.5-super-vl` (user's decision).** Same weights either way; the organisers' key pays. The options as laid out:
  - **`nvidia/nemotron-3.5-super-vl:free`**: $0, so the best possible cost score. The risk is in the single scored run. OpenRouter limits `:free` models to 20 requests/min, plus 50/day under $10 of all-time credits (1,000/day at $10+), counted across the whole account ("we govern capacity globally"). If the organisers score many submissions on one key, a 429 that won't clear makes our client stop all calls (D8). That run would then have no LLM loops or goals: about 13–14 of our dev points (loops found 3.2, closed 5.6, goals 4.8) would fall to the rules-only fallback. A negative balance also gives 402s on free models. Upstream capacity is shared with every free user. Today: 0 upstream 429s in 20 calls.
  - **`nvidia/nemotron-3.5-super-vl`** (paid): no platform request cap. $0.15 / $0.50 per M tokens, about **$0.003 per 1,000 messages** on the 6-week set (~$0.05 for the hidden run). That is a third of the plan's < $0.01 / 1k target and ~4× cheaper than the paid Ultra. It costs some of the cost points; how many depends on the organisers' curve, which isn't published.
  - **Why paid (user):** the free limits are per account, and the organisers score every submission once on their own account. So a `:free` id puts ~14 points (loops found, loops closed, goals) at risk to save a few cost points at most. Break-even needs a failure risk under ~25%, and the user judges it higher. Paid is ~$0.003 / 1k messages, a third of our target.
  - **Update (FAQ, 10 Nov): the free-tier reason no longer holds.** Every token is priced at the paid price of the named model, and a `:free` id is priced and run as paid, so free-tier limits never apply to the scored run. We still name the paid id `nvidia/nemotron-3.5-super-vl`, now simply because that is what they run anyway. The cost curve is now published: full 12 points at ≤ 1/4 of the baseline's $0.038 / 1k messages (≤ $0.0095), falling on a log scale up to 4× the baseline, with cost points multiplied by the share of quality points. We are under the full-points bar: $0.0069 / 1k on dev, ~$0.003 / 1k at hidden size.
  - **Config matches the paid id exactly:** `LLM_REASONING_BY_MODEL` is keyed by the bare id `nvidia/nemotron-3.5-super-vl` (`reasoning_for` gives `{"enabled": False}` for it and for the `:free` form), and `LLM_TIMEOUT_S = 120` was set from the free id's call times. The paid endpoints (several providers) were not called: dev is free-only.

## D15 (S13b): robustness: the slim per-chunk fallback, permutation, determinism, failure injection

- **Slim fallback (D11 point 3, plan 4.5 h): a partial failure still scores.** A loop chunk the model didn't answer falls back to the rules: the request failed, timed out, was never sent (deadline, quota, 402/401, no LLM configured), or the reply was garbage, meaning more than half its loops point at ids it wasn't shown or owners not in the chat. Its candidates that carry an action cue (request, commitment, deadline, money) then go out as loops (`coldstart/loops/fallback.py`, `LOOP_FALLBACK*`):
  - always status `open`, `closed_by` null, help `leave`. In `check.py`, an open loop can't cost anything on "loops closed" and `leave` can't cost anything on help. So a failure costs only precision on "loops found";
  - a candidate the model saw in a chunk that did answer is skipped (the model decided); a garbage reply's loops that passed the id checks are kept;
  - goals: when the one goals request fails, isn't sent or returns only goals that fail the checks, the top 5 clusters with an area become goals, with their 6 best-ranked shown lines as evidence (`GOAL_FALLBACK_MAX`). A valid empty reply stays empty.
  - **"Strongest" is a single filter, not per-cue weights,** because cue precision differs between the dev key and the Meera key (commitment: 0.04 on dev, 0.86 on Meera). Measured: action cues give dev found 0.18, closed 0.35 and Meera 0.55 / 0.40. Every candidate gives dev 0.15 / 0.37 and Meera 0.62 / 0.50. A top-half or top-N-per-chunk cut was worse on both. Kept: action cues (fewer, more defensible loops); the every-candidate variant is one config value away.
- **With / without the LLM** (dev dedup /64; help is on my silver labels and not in the totals; Meera is the public example):

  | run | requests | time | goals | loops found | loops closed | total /64 | win7 /64 | help (silver) | Meera found / closed / help / goals |
  |---|---|---|---|---|---|---|---|---|---|
  | full LLM (Super-VL `:free`) | 9 | ~70 s fresh, 13 s cached | 0.60 | 0.22 | 0.40 | **33.9** | 32.9 | **0.00** | 1.00 / 1.00 / 1.00 / 1.00 (few-shot: not a test) |
  | every chunk failed (fake endpoint that never answers, config timings) | 42 attempts | 1,244 s | 0.55 | 0.18 | 0.35 | **32.1** | 33.2 | 0.50 | as rules only |
  | rules only (`COLDSTART_LLM=0`) | 0 | 11.5 s | 0.55 | 0.18 | 0.35 | **32.1** | 33.2 | 0.50 | 0.55 / 0.40 / 0.40 / 1.00 |
  | before S13b: any failure or no LLM | 0 | | 0 | 0 | 0 | 20.4 | 20.4 | 0 | 0 / 0 / 0 / 0 |

  The failed run's output is byte-identical to the rules-only one. On dev the LLM adds only ~1.8 points over the fallback, and on the 7-day view the fallback is ahead. Part of that is how the dev key labels loops, and part is that the LLM's help is net-negative on my labels: 7 loops I labelled `leave` get `assist` from the S14 model + `loops-v3` (0.25 in S9 on `loops-v2`). Not fixed here; it's for S15.
- **The most important finding today: help is 0.00 with the LLM and 0.50 when everything is `leave`** (my silver labels for the 24 open dev loops, relabelled on 7 Nov when 5 loops moved to `leave`: assist 9 / leave 12 / remind 3). With the S14 model and `loops-v3`, the policy gives `assist` to 7 loops I labelled `leave` (−7) and gets 7 right, so it nets 0. The fallback's all-`leave` gets 12 right and costs nothing. So on these labels the current help step is worse than doing nothing. It went unseen because help isn't in the dev totals. From now on SCORES carries a help column on my labels in every row. To fix in S15, checked on my labels and on Meera, not tuned on dev's key.
- **Permutation (`eval/permute.py`).** It writes a copy of dev with new person, chat and message ids (persons and chats shuffled, messages in time order; `--shuffle-msgs` shuffles them too). First names are swapped among first names and surnames among surnames (lexicon cue words and common words stay), and both seeded orgs get invented names of the same shape, with every alias form rewritten (0 old aliases left). Key and silver goals are mapped. Rules only, 0 requests: **every part identical, 0 item differences** (circles, ties, org memberships, loops, goals), also with shuffled message ids and on Meera. Two diffs came up on the way, both in the permuter, not the pipeline: plural / possessive surnames ("…s", "…'s"), which `contacts.py` strips on purpose, and contacts saved with the company in the name, whose org word got into the name pools. One LLM run on the copy (9 requests): 34.8 vs 33.9 on dev, inside the ±1 goal / ±4 loop noise. It did show that the model sometimes writes an owner as a display name with the new ids (7 of 327 loops, 0 on dev). Such an owner now maps to the chat's one participant with that name (6 of the 7); otherwise the loop is dropped as before.
- **Determinism (`eval/determinism.py`).** 3 runs from the cache, each with a different `PYTHONHASHSEED`, are byte-identical; so are rules-only runs with the input lines shuffled, and runs on the permuted copy. One real instability was found and fixed: `dedupe` sorted by (ts, source) only, so when two loops shared a source, which title, status and help survived depended on the order of the replies (3 of 5 shuffles of the cached dev replies changed the output). Now it uses a total order (time, source, chunk, then every other field) and is stable under 10 shuffles, with a test that fails on the old code. Score unchanged (293 loops instead of 292). Left as is: messages with the same timestamp keep the file's order (226 on dev, and dev's file order equals id order). The prompts depend on that order, by design, because the file is the true sequence.
- **Failure injection (`eval/inject.py`, a local fake endpoint, 13 modes)**: hang, byte-drip, 500, an HTML body, non-JSON content, a reply cut at `length`, made-up ids, an error body with no choices, 429 with Retry-After, a daily-quota 429, 402, 401, and half the chunks failing. Every mode gave valid output, exit 0, no `done` and no assist/remind from the fallback. With short timings (40 s deadline + 10 s grace) every run ended by 45 s. 402, 401 and the daily 429 stop after 1 request. With the config's timings, the never-answering endpoint ended at 1,244 s (20.7 min), inside the 24-min LLM cap and the 30-min limit.
- **The paid id `nvidia/nemotron-3.5-super-vl` was never called** (dev is free-only; D14). Its providers may be slower than the free id, or reject a parameter. Two things now cover that: (1) the per-chunk fallback, so a chunk that times out on every attempt (120 s cap × 5) or is cut by the deadline still puts out its strongest candidates, and the run still ends inside the cap; (2) the client now drops the `reasoning` setting on a 400 that names it, as it already did for `response_format` and `seed`, instead of failing every chunk. A slower paid route therefore costs at most the LLM's ~1.8 dev points per failed share of chunks, never the whole loops part.
- **Tooling note:** `evaluate.py` rewrites `data/keys/answers_dedup.json` for whatever input it scores. So `inject.py` and `permute.py` now build their keys from the input's own answers instead of reading that file. It caught one wrong score this session (the real-timing run scored 0 against the permuted copy's key).

## D16 (S15): help is leave unless a table row is right on my labels and on Meera's

- **Problem (D15).** On my silver labels (24 open dev loops: assist 9 / leave 12 / remind 3) help was 0.00 with Super-VL + `loops-v3`, against 0.50 for always-leave. A wrong assist/remind costs 1 and a missed one costs 0, so a row that acts has to be right more than twice as often as it is wrong.
- **What changed.** Each row of the help table in `coldstart/loops/policy.py` now has an id (`waits_overdue`, `personal`, `talk_dated`, `other_owner`, `me_asked`, `assist_cue`, `me_dated`, `model`). Only rows listed in `config.HELP_ACT_ROWS` may put out assist or remind; every other row gives leave and says so in `policy_why`. The `model` row (the model's own action when the table is undecided) is never listed, so the model's suggestion alone never produces assist or remind.
- **Per row** (`py eval/help_labels.py table`, 0 requests): ok / wrong / −1 on labelled loops.

  | row | says | dev, our loops | dev, key loops | Meera, key loops |
  |---|---|---|---|---|
  | talk_dated | remind | 2: 2 / 0 / 0 | 2: 2 / 0 / 0 | never fires |
  | assist_cue | assist | 2: 0 / 0 / 2 | 6: 3 / 1 / 2 | 1: 1 / 0 / 0 |
  | me_dated | remind | never fires | 3: 0 / 2 / 1 | 2: 2 / 0 / 0 |
  | model | the model's action | 10: 4 / 0 / 6 | (no model on key loops) | (no model on key loops) |
  | waits_overdue | remind | never fires | never fires | never fires |

  No assist/remind row is right on both sets, so by the rule help would always be leave: dev help 0.00 → 0.38 (win7 0.35), with 0 −1s; Meera help on her key's loops 1.00 → 0.40.
- **My decisions after the table:** `talk_dated` is **on** (`HELP_ACT_ROWS = {"talk_dated"}`): 2/2 on my labels, and a dated talk I asked for is a fair remind; it never fires on Meera, so it's untested there rather than wrong. Dev help 0.38 → **0.46** (win7 0.45), still 0 −1s; Meera unchanged at 0.40. And `GOAL_MAX_GOALS` 8 → **6**, since F1 counts precision: no change on dev (the model gave 4) or Meera (2); it only trims a 7th or 8th goal on the hidden set.
- **Why always-leave scores 0.50 rules-only but 0.38 with the LLM:** under leave-only, help counts the leave-labelled loops we find and keep open. The LLM run misses 3 of them and calls 2 done.
- **Also fixed in S15:** the client threw away a good reply when `usage.jsonl` couldn't be written (read-only working directory); it now logs once and keeps the reply (test added). The starter `llm.py` has the same weakness.

## D17 (S15): `loops-v4`, an invented loop few-shot, so Meera tests the loops LLM fairly

- **Why.** Up to `loops-v3` the loop prompt's few-shot was the public Meera example itself, so the LLM's Meera loop scores (1.00 / 1.00) said nothing. The hidden key is labelled by hand (data README) and Meera's key is the closest guide we have to it, so before deciding whether the loops LLM stays I had the example replaced, as the goals prompt already does (D13).
- **What changed.** `coldstart/prompts/loops_extract.md` → `loops-v4`: a new invented example in the same rendered format, covering the same cases (an ask ME agreed to → assist with a yes; a question and a task closed by ME's reply; a staff promise in a family group closed later; a spouse's and a colleague's own promises → leave; a decision and a deadline ME owns → remind; a vendor followup closed by delivery; ME's promise cancelled by the friend; not-loops: a team goal, a status update, a casual plan, an instruction). The instructions are word for word the same. No name in it occurs in dev or the example data (two that did were swapped out before the run).
- **Runs** (Super-VL `:free`, 9 requests in all; goals from cache):

  | | Meera loops found | Meera loops closed | Meera total /74 | dev found (dedup / win7) | dev closed (dedup / win7) | dev total /64 | help, my labels |
  |---|---|---|---|---|---|---|---|
  | LLM, `loops-v4` | **0.86** (9/10, P 0.82) | **0.90** | **51.5** | 0.25 / 0.29 | 0.38 / 0.26 | 34.1 | 0.42 |
  | LLM, `loops-v3` (few-shot = Meera, not fair) | 1.00 | 1.00 | 54.9 | 0.22 / 0.25 | 0.40 / 0.30 | 33.9 | 0.46 |
  | rules only | 0.55 (6/10, P 0.50) | 0.40 | 40.1 | 0.18 / 0.22 | 0.35 / 0.38 | 32.1 | 0.50 |

  On Meera, v4 misses 1 loop (the dropped training-plan promise, put on the friend's question one line earlier) and adds 2; every matched status is right. Rules only misses 4 (three of them done loops) and calls a done and a dropped loop open. Meera has only 10 loops and this is one run, but +4.4 found and +7.0 closed points is far outside the ±1-loop noise.
- **v4 stays the prompt** whatever is decided on the loops LLM: it is the fair one, and dev is the same within noise (34.1 vs 33.9).


## D18 (log 19): silver loops, ME's own questions dropped, `loops-v5` measured and not kept

- **Why.** Open loops are 38 of the 100 points. The hidden key is labelled by hand, dev's loops come from the organisers' current system (data README), and Meera has only 10 loops. So I labelled real loops myself first, without suggestions: 26 loops in 7 dev chats (C10 from 4 Sep only, C13 and C25 with none), in `data/silver/loops.json` (gitignored). `eval/loop_labels.py` (`chats`, `show <chat> [--from]`, `template`, `check`, `score`) scores an output with check.py's own loop rules on the labelled chats only (and only inside a chat's range). My calls while labelling: a photo plus "pls pay X" are both accepted sources and ME's payment screenshot closes it; a social request whose date passed with no reply is dropped; a client reporting the same kind of bug again days later is a new loop per burst; ME's own dated reminder notes are loops owned by ME.
- **These fixes come from my 26 labels and are scored on them, so the silver numbers are optimistic.** Meera and dev are the real guards. My rule: keep a part only if Meera doesn't drop and there are no new −1s anywhere.
- **Baseline** (cache, 0 requests):

  | | silver found | silver closed | Meera found / closed | dev found / closed (dedup) |
  |---|---|---|---|---|
  | `loops-v4` | 0.59 (P 0.53, R 0.65) | 0.35 (10 right, 1 −1) | 0.86 / 0.90 | 0.25 / 0.38 |
  | rules only | 0.47 (P 0.35, R 0.73) | 0.42 (11 right) | 0.55 / 0.40 | 0.18 / 0.35 |

- **Error categories, v4 on silver** (26 labels, 17 matched, 9 missed, 15 extras): extras were question loops ("Decide whether…", ME thinking aloud, quick questions answered in the next lines) 7, other 8 (a payment-reminder bot 3, family broadcasts 2, a repeat of a matched ask 1, 2 more); status errors were done/dropped → ours open 6 (5 closed by proof: ME's payment screenshot ×2, the owner's photo / Drive link / quote document ×3; 1 model-dropped reset by the policy), open → done 1 (ME's "sure" read as done, −1); misses were a client's bug-report bursts with no ask word 4 (C21: only 2 of 17 lines were candidates), source on a nearby line or two loops merged 4, a plain commitment 1. Meera v4: 1 source on a nearby line, 1 extra question loop. Dev v4: question loops 86 out, 8 matched.
- **Kept: 1a, `LOOP_DROP_ME_SELF_QUESTION`** (`coldstart/loops/verify.py`, after source choice): drop question loops ME asked and ME owns. Silver found 0.59 → 0.62 (3 extras gone, closed unchanged); Meera unchanged (never fires; the example check keeps all 10 key loops); dev 277 → 262 loops, one open key loop lost (dev 34.1 → 33.9, help on my labels 0.42 → 0.38 because I had labelled that loop leave). No new −1s.
- **Kept: a bare link closes a loop only as media does** (`policy.py`): from the loop's owner, after a pay/send ask, a later line in the same chat. Before, the "bare ok" veto skipped question sources, so anyone's link closed a loop whose source had a "?". Checked on my cases: ME's two payment screenshots and P28's quote document → done; P12's photo after a "check if it arrived" ask, ME's photo after a non-payment ask and a photo from someone else → open. No score change on any set.
- **Measured, not kept: `loops-v5`** (one run, Super-VL `:free`, 9 requests: 8 dev + 1 Meera; goals from cache). Two instruction changes, the example unchanged: (1b) a question is a loop only when someone is still owed a decision or answer; quick questions and ME thinking aloud are not; (2) the owner sending what was asked (a payment screenshot, the document, the link) in that chat is done.

  | change | silver found / closed | Meera found / closed | dev found / closed | new −1s |
  |---|---|---|---|---|
  | 1a (rule, v4 replies) | 0.59 → 0.62 / 0.35 → 0.35 | 0.86 / 0.90 (no change) | 0.25 → 0.26 / 0.38 → 0.37 | none |
  | 2 (v5 closings reverted to measure it) | no change (fired once, on a duplicate) | no change (didn't fire) | closed 0.35 → 0.38 (8 closings) | none |
  | 1b + run noise (rest of v5) | 0.62 → 0.64 / 0.35 → 0.31 | 0.86 → 0.87 / 0.90 → 1.00 | 0.26 → 0.25 / 0.37 → 0.35 | 1 on silver |

  Meera rose (51.5 → 53.0), but the new −1 on silver breaks the rule. It is P12's bare "ok" read as closing ME's 📌 reminder note (the note has a "?", so the policy lets an "ok" answer it). That is neither change and is likely run noise, but one run can't tell, so v5 is not kept and the prompt stays `loops-v4`. 1b and 2 can't be separated as prompt text without a second run. Question loops went 71 → 60 on dev. Part 2 only added points on dev.
- **Not chased:** the C21 bug-report gap (a candidate-lexicon change that is hard to check on Meera); the policy honouring the model's "dropped" (+1 on silver, 4 other dropped calls on dev all on lines with no key loop).
- **Final** (cache, 0 requests): dev 33.9 / 64 (dedup), Meera 51.5 / 74, silver loops found 0.62 / closed 0.35, help on my labels 0.38 (no −1s). Rules only unchanged (32.1, 40.1).

## D19 (log 20): organisations: home-named family groups, and small org groups count as a direct tie

- **Why.** Orgs were 0.47 on dev and only 0.17 on Meera. Per key org I listed our members against theirs and the rule that placed each (ids only).
- **Causes found, and what was done:**
  - **Meera, home:** her household group is named just "home" (in Hindi) but is typed family, and family groups never looked at place cues. **Fixed:** a family group whose *whole* name, emoji and punctuation removed, is a home word (`places.residence.whole_names`) goes to Home. A longer name with "home" in it stays with a person (dev has one, unlabelled).
  - **Meera company and home, dev staff:** D4 links only people with a 1:1 chat or an @mention, so members of a 3–5 person team or household group were never linked (Meera's two colleagues and her driver; dev's P195, staff, group-only). **Fixed:** being in an org-tied group of ≤ 8 participants (ME included; the close-family size) counts as dealing with ME, but only for people whose circle came from their own evidence (name, words, work groups), not from propagation. Without that guard it linked 4 members of a home_ops group who were "staff" only through that group (dev 0.449); with it dev is 0.479. The limit gives the same dev and Meera scores anywhere from 5 to 8; 8 is kept, the value set before the sweep.
  - **Not fixable without dev-specific rules, skipped:** O1, the company seen only through its people: its name never appears in any message or chat name, and its 4 people carry the other company's alias. O2, the vacation home: ME and the spouse mention the farm, but its one member sends 3 bare photos, so the org would stay empty (and an empty org scores nothing). 7 of the key's 34 labelled 1:1 chats are tied to an org with no pattern (colleagues' 1:1s split 4 org / 6 person; names with an org word split both ways); the example key and a person reading the chat tie a 1:1 to the person, so they stay person (plan 4.4). Extra links on people the key leaves unlabelled (names carrying ME's alias, "<name> Home / Office") are kept: Meera links exactly such a person.
- **Effect** (rules only, 0 requests): dev orgs 0.465 → 0.479 (Home J 0.43 → 0.57; one unlabelled colleague more in the seeded company, J 0.47 → 0.44); Meera orgs 0.17 → 0.83 (1.00 with D20), chats 0.83 → 1.00. Home-named groups alone: Meera 0.33, dev unchanged; small groups alone: Meera 0.50, dev 0.479. Permutation test identical (dev seeds 1 and 2 with shuffled messages, and Meera). Switches: `ORG_HOME_NAMED_FAMILY_GROUPS`, `ORG_LINK_SMALL_GROUP_MAX` (None = off).
- **Meera is now in-sample for organisations (and chats).** These rules were written after reading Meera's org misses, so her 1.00 is not a test of them, like the silver loops in D18. **From here on, only Meera's loops numbers (found / closed, from the invented few-shot of D17) are a fair test**; her circles, orgs and chats are not. The rules are general (no ids, names or dev words), dev did not drop, and the permutation test is identical.

## D20 (log 20): circles: work words before the friend default, kitchen words for staff, trade words for vendors

- **Why the misses happened** (dev, 9 of 41 wrong; 5 fell back to friend, not 7):

  | id | key → ours (rule) | why no earlier rule fired |
  |---|---|---|
  | P172 | staff → friend (default) | 3 bare photos, no name cue, no groups: nothing to read |
  | P201 | colleague → friend (default) | work talk (project, start-up, LinkedIn) but none of the HR words `vocab_colleague` needs, no work group. **Fixed by the work-words rule** |
  | P223 | colleague → friend (default) | one short line each way, no cue |
  | P25 | client → friend (default) | one client word ("report"); client vocab needs 2, no client group |
  | P33 | client → friend (default) | a learning centre writing about a test for ME's son; no business word in the saved name. A person reading the chat would likely say vendor |
  | P183 | relative → colleague (own name carries ME's org alias) | name rule fires first; the key's relative isn't visible in the chat |
  | P26 | relative → client (client group) | no ME surname or kin term, so the family guard can't fire |
  | P46 | sibling → relative (propagation, 4 family groups) | no kin term, no ME surname |
  | P59 | parent → sibling (ME's surname + close family, sibling is the guess) | no kin term to tell parent from sibling |

  The kinship signal I asked for already exists (`kin_terms`, in names and in ME's greetings); no wrong person has a kin term, so it can't help here. Shared internal work groups → colleague also exists (`r_colleague`). Meera's misses: her cook (household words, in a family-typed group), her printer (a trade word not in `name_vendor`), her child (no signal).
- **Decision:** (1) `r_work_vocab`: at least `CIRCLE_WORK_VOCAB_MIN` = 3 distinct broad work words (`vocab_work`) in the 1:1 chat, no family evidence → colleague, run after friends groups and propagation, just before the default, so it only places someone nothing else placed. 3, not 2, because the list is broad and friends talk about work (dev friends hit at most 1). (2) Kitchen and gas words added to `vocab_staff` (their messages only, still ≥ 2 needed). (3) Trade words added to `name_vendor`.
- **Generality checks:** across all 282 dev people (labelled or not) exactly one changes circle (P201, right). On Meera, P02 and P07 change, both right. Left out of the list: the two words that came only from reading P201's chat, and "office", which correctly-placed dev friends use. Permutation identical. The cue file's "nothing taken from the dev data" still holds for the words, but **P201 sits exactly at the threshold of 3**, so the dev +1 is optimistic. **Meera is now in-sample for circles:** her 2 fixes were chosen after reading her misses, so her 0.86 is not a test of them; only her loops numbers stay a fair test (see D19).
- **Effect** (rules only, 0 requests): dev circles 0.780 → 0.805 (32 → 33 / 41); Meera circles 0.57 → 0.86, orgs → 1.00; Meera total rules only 40.1 → 51.5 / 74; dev 32.3 → 32.6 / 64.
- **LLM confirmation (measured, 2 requests).** Loop chunk headers carry each speaker's circle, so the changed circles change 1 of 8 dev chunks and Meera's one chunk; only those were sent (Super-VL `:free`), everything else came from cache. Dev **34.3 / 64** dedup (was 33.9): rule parts +0.4; loops 262 → 258, matched 42 → 39, found 0.26 → 0.24, closed 0.37 → 0.38, which is the one fresh reply and within run noise (±4 matched, D14). Help on my labels 0.38 → 0.42 (0 −1s). Silver loops found 0.62 → 0.57, closed 0.35 (0 −1s): my silver chats are in the re-sent chunk, so this is the same fresh-reply noise, not the circle change. Meera **62.9 / 74** (was 51.5): loops 0.86 / 0.90 unchanged, the gain is all circles / orgs / chats, which are in-sample.

## D21 (log 20): a deterministic proof-closure rule, measured and not kept

- **Rule tried** (`coldstart/loops/policy.py`, `_proof_closer`; switch `STATUS_PROOF_WINDOW_H`): after the existing status checks, a loop that is still open, whose title or source asks to pay or send something (`pay_send` cues), is done when the loop's owner sends a photo, document or bare link in the same chat within 48 h of the source; the first such line becomes `closed_by`. It only touches LLM loops: the rules-only fallback never goes through the policy and stays always open (D15).
- **My condition, set before measuring:** keep it only if there are no new −1s on any set.
- **Measured from cache** (0 requests; Super-VL `:free` replies from the D20 confirmation run):

  | set | found | closed | −1s |
  |---|---|---|---|
  | my silver loops | 0.57 → 0.57 | 0.35 → 0.35 (9 → 10 right) | 0 → **1** |
  | Meera | 0.86 → 0.86 | 0.90 → 0.90 (fires on nothing) | 0 → 0 |
  | dev (dedup) | 0.24 → 0.24 | 0.38 → 0.38 (done→done 11 → 13) | open→done 2 → **3** |

  Help on my labels 0.42 → 0.38 (a loop I labelled leave now goes out done, with no help). Totals unchanged (dev 34.3 / 64, Meera 62.9 / 74).
- **Why it fails:** 16 dev loops flip to done, 12 of them unlabelled. Both new −1s come from a proof that belongs to a *different* ask: one payment screenshot (M03929) closes four loops at once, including M03730, which I labelled open; and a link sent 27 h later closes M01945, which the dev key has open. The rule can't tell which ask a proof answers. A one-proof-one-loop version (each proof closes only the nearest earlier ask) would be the next thing to try, but it would be a second change, after the freeze.
- **Decision: not kept.** Code and tests stay, shipped off (`STATUS_PROOF_WINDOW_H = None`), like the other measured-not-kept switches. The final state is the D20 confirmation run: dev 34.3 / 64, Meera 62.9 / 74, help 0.42 on my labels.

## D22 (FAQ 11 Nov): help follows Arjun's own test

- **What the organisers said (11 Nov).** Help on the hidden set is labelled by Arjun himself, with this test: someone else owns it and is handling it → leave, but if ME is waiting and it is overdue (past its due date, or ME has already chased once with no reply) → remind; the spouse's own plans and conversations → leave, while something ME promised the spouse is like any ME promise; ME promised something or must decide, and forgetting costs him → remind, or assist (with a next step, and needs_yes when it would send, pay or book) if the assistant can move it forward itself (find options, draft, book, compare, collect info); personal, emotional or trivial → leave. Both FAQ answers are in plan §1.4.
- **What changed** (`coldstart/loops/policy.py`, 0 requests, loops and status untouched). The table now reads, first match wins: `personal` → leave; `spouse_own` (new: the owner is ME's spouse, seeded or picked by the circle rules) → leave; `waits_overdue` → remind, now also when ME chased it in the same chat ≥ 12 h after the source (`chase` cues in `loop_status.json`, `HELP_CHASE_MIN_GAP_H`) and the owner has said nothing since; `talk_dated` → remind (D16); `other_owner` → leave; `me_asked` → leave; `assist_cue` → assist; `me_dated` → remind; `me_undated` (new: ME's undated promise or decision) → remind; `model` → leave. `HELP_ACT_ROWS` = `talk_dated`, `waits_overdue`, `assist_cue`, `me_dated`. An assist the rules chose gets a one-line next step when the model gave none, and needs_yes from the `outward` cues as before; remind_at is unchanged.
- **The guard: Meera's help labels must not get worse.** They are the organisers' own example, and they fit the test exactly. Per row, labelled loops right / wrong / −1, from `py eval/help_labels.py table`:

  | row | says | out | Meera (key loops) | my labels (our loops) | my labels (key loops) |
  |---|---|---|---|---|---|
  | spouse_own | leave | | 1: 1 / 0 / 0 | 1: 0 / 1 / 0 | – |
  | waits_overdue | remind | yes | – | – (fires 3×, none labelled) | – |
  | talk_dated | remind | yes | – | 1: 1 / 0 / 0 | 2: 2 / 0 / 0 |
  | other_owner | leave | | 1: 1 / 0 / 0 | 2: 1 / 1 / 0 | – |
  | me_asked | leave | | – | – | 2: 1 / 1 / 0 |
  | assist_cue | assist | yes | 1: 1 / 0 / 0 | 3: 1 / 0 / **2** | 6: 3 / 1 / **2** |
  | me_dated | remind | yes | 2: 2 / 0 / 0 | – | 3: 0 / 2 / **1** |
  | me_undated | remind | **no** | – | 7: 0 / 1 / **6** | 7: 0 / 2 / **5** |
  | model | leave | | – | 1: 0 / 1 / 0 | 4: 3 / 1 / 0 |

  On our cached LLM loops, Meera help goes **0.40 → 1.00** (total 62.9 → 68.9 / 74). This is a guard, not evidence: Meera's labels were read while writing the table (D16).
- **My labels, for information** (they predate the test, so they are not the gate): help 0.42 → **0.29** (win7 0.40 → 0.35), 9 right and **2 −1s**, both from `assist_cue` on loops I had labelled leave (M01810, a deadline that first waits on someone else's answer; M02503, an order ME has to go and see first).
- **`me_undated` measured, not kept.** It is the test's "ME promised something or must decide" without a date. It never fires on Meera, and on my labels it is 0 right / 6 −1s (help 0.00 with it on). Without a date nothing shows that forgetting costs him, which the test requires, so the row exists but stays off. Turning it on is one line in `config.HELP_ACT_ROWS`.
- **Re-judged labels (same day).** My labels for those 6 loops predate the test, so I had Claude re-read each in its chat with the FAQ test. Two changed: M01634 leave → remind (ME promised the spouse he'd have his dad tell the driver to settle through the office; she is plainly worn down by it), M02581 leave → assist (ME replied he'd turn her cleaning list into reminders, which the assistant can draft itself). Four stay leave: a picnic ME said won't happen (M01945), a room idea with no promise or decision taken (M02340), a sign-in ME already sent and now waits on (M03452), and a call ME's team is setting up (M03947). Labels now assist 10 / leave 10 / remind 4. Shipped help on my labels 0.29 → **0.21** (win7 0.35 → 0.30), as both are now misses; `me_undated` on is 1 right / 2 wrong / 4 −1s (help 0.00), so it stays off. Two of my 24 help labels are now Claude's judgement, made after seeing what the rows do, so treat this set as even less independent than before.
- **What it risks.** On dev, 43 of 180 open loops now get assist or remind (was 8). A wrong one costs 1 only when it matches a key loop labelled leave, and dev's matched loops are a minority, but this is the first help setting that acts on more than one row.
- **The second FAQ answer** (a vague message like "let's talk later" is never a source): the loop prompt `loops-v4` does **not** say it. Its "Not loops" list covers small talk and casual plans settled on the spot, but not a vague promise to talk. I left the prompt alone: any change to it re-sends every chunk (9 requests) and has to be measured like `loops-v5` (D18), and that is outside a 0-request change in the freeze.
