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
