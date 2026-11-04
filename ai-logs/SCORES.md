# Scores

Dev-set scores from `py eval/evaluate.py data/dev`. Columns: raw = the dev key as given; dedup =
duplicate loop rows merged (74 → 63); win7 = deduped key, loops scored on the last 7 days only (closest
to how the hidden set is scored). Goals and help are unlabelled on dev, so the total is out of 56.

| after log | change | circles /12 | orgs /8 | chats /8 | loops found /14 | loops closed /14 | total raw | total dedup | total win7 |
|---|---|---|---|---|---|---|---|---|---|
| 01 | baseline: naive starter logic | 1.46 (0.122) | 0.10 (0.013) | 3.80 (0.476) | 0.0 | 0.0 | 5.37 / 56 | 5.37 / 56 | 5.37 / 56 |
| 02–04 | no pipeline change (exporter, input layer, contact graph not wired in) | 1.46 (0.122) | 0.10 (0.013) | 3.80 (0.476) | 0.0 | 0.0 | 5.37 / 56 | 5.37 / 56 | 5.37 / 56 |
| 05 | organisations, links and chat ties (plan 4.2 / 4.4); links use seed circles only until 4.3 | 1.46 (0.122) | 2.58 (0.323) | 7.32 (0.915) | 0.0 | 0.0 | 11.36 / 56 | 11.36 / 56 | 11.36 / 56 |
| 06 | circles (plan 4.3): seed, spouse, staff, vendor, client, colleague/partner, family, friend, propagation; org links still from every colleague/staff | 9.37 (0.780) | 3.36 (0.420) | 7.32 (0.915) | 0.0 | 0.0 | 20.05 / 56 | 20.05 / 56 | 20.05 / 56 |
| 06 | + links only for people with a direct tie to ME, or seeded (D4) | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 0.0 | 0.0 | 20.40 / 56 | 20.40 / 56 | 20.40 / 56 |
| 06 | + "shares a surname with a seeded relative" only for rare surnames (≤ 3 contacts carry it); no change on dev | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 0.0 | 0.0 | 20.40 / 56 | 20.40 / 56 | 20.40 / 56 |
| 07 | loop window (midnight IST, 14 d + 1 d margin) and candidates, not wired into the output yet; win7 view now uses the midnight-IST cutoff. Candidate recall on the dedup key: 55/63 sources, 62/63 chats, 751 candidates (D6, D7) | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 0.0 | 0.0 | 20.40 / 56 | 20.40 / 56 | 20.40 / 56 |
| 08 | LLM loop extraction, **prompt `loops-v1`**, `nvidia/nemotron-3-ultra-550b-a55b:free`, reasoning left on: 5 of 10 chunks came back empty (all 8k completion tokens spent thinking: 93.8k of 96.3k were reasoning); 15 requests, 1,186 s | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 0.9 (0.07) | 0.4 (0.03) | 21.7 / 56 | 21.9 / 56 | 21.7 / 56 |
| 08 | same prompt `loops-v1` and model, **reasoning off** (`{"enabled": false}`): 10/10 chunks, 10 requests, 109.8k prompt + 27.8k completion tokens, $0 (free id; the paid id would be ~$0.13 per dev run), 343 s. 273 loops, 38/63 matched on dedup: P 0.14, R 0.60. Status and help are the model's, no dedupe yet (D8) | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 3.2 (0.23) | 4.4 (0.32) | 27.3 / 56 | 28.0 / 56 | 27.5 / 56 |
| 09 | rules (plan 4.5 e) replayed on the cached `loops-v1` replies, 0 requests (`eval/loops_lab.py`): + in groups of 5+ that aren't family, drop loops owned by someone else (D9) | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 3.4 (0.24) | 4.4 (0.32) | 27.5 / 56 | 28.2 / 56 | 27.8 / 56 |
| 09 | + source choice "request" (the ask when someone else asked, ME's message when ME volunteered): moves 0 dev loops; the "commitment" variant loses 2 matches (27.6 dedup) | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 3.4 (0.24) | 4.4 (0.32) | 27.5 / 56 | 28.2 / 56 | 27.8 / 56 |
| 09 | + dedupe: same chat and owner, titles overlap ≥ 0.6 with ≥ 2 shared words, within 48 h. `loops-v1` + rules: 243 loops, 38/63, P 0.16 | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 3.5 (0.25) | 4.4 (0.32) | 27.5 / 56 | 28.3 / 56 | 27.9 / 56 |
| 09 | **prompt `loops-v2`** + chunks at 2.5 chars/token (9,000-token chunks, same real size) with group types in headers; model's loops before the rules. 10 requests, 112.7k prompt + 23.1k completion tokens, 437 s, $0 | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 3.9 (0.28) | 4.4 (0.32) | 28.0 / 56 | 28.8 / 56 | 28.8 / 56 |
| 09 | `loops-v2` + all rules: 193 loops, 38/63 matched, P 0.20 R 0.60 (re-scored from cache, 0 requests) | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 4.2 (0.30) | 4.4 (0.32) | 28.2 / 56 | 29.0 / 56 | 29.0 / 56 |
| 09 | + ME-silent family groups on (`LOOP_SILENT_FAMILY_GROUPS`, user's call): 757 candidates, 10 chunks, 4 requests (6 unchanged chunks from cache). 202 loops, 39/63 matched, P 0.19 R 0.62. The family groups add 3 loops (all FP on dev); the rest of the change is the model's run-to-run variance on the 4 re-packed chunks (+3 matches, −2, one with a right open status) | 9.37 (0.780) | 3.72 (0.465) | 7.32 (0.915) | 4.1 (0.29) | 4.2 (0.30) | 28.0 / 56 | 28.7 / 56 | 28.6 / 56 |
