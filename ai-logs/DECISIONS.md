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
  - **Occasions are on.** The first birthday or anniversary wish of the day in an in-scope group is a candidate. The dev key has 6 "wish X" loops, but the hand-labelled public example has none, so whether to *emit* them is left to the extraction step. As a candidate it costs 4 marks and no extra chats.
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
