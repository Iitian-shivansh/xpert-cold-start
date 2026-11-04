# Scores

Dev-set scores from `py eval/evaluate.py data/dev`. Columns: raw = the dev key as given; dedup =
duplicate loop rows merged (74 → 63); win7 = deduped key, loops scored on the last 7 days only (closest
to how the hidden set is scored). Goals and help are unlabelled on dev, so the total is out of 56.

| after log | change | circles /12 | orgs /8 | chats /8 | loops found /14 | loops closed /14 | total raw | total dedup | total win7 |
|---|---|---|---|---|---|---|---|---|---|
| 01 | baseline: naive starter logic | 1.46 (0.122) | 0.10 (0.013) | 3.80 (0.476) | 0.0 | 0.0 | 5.37 / 56 | 5.37 / 56 | 5.37 / 56 |
| 02–04 | no pipeline change (exporter, input layer, contact graph not wired in) | 1.46 (0.122) | 0.10 (0.013) | 3.80 (0.476) | 0.0 | 0.0 | 5.37 / 56 | 5.37 / 56 | 5.37 / 56 |
| 05 | organisations, links and chat ties (plan 4.2 / 4.4); links use seed circles only until 4.3 | 1.46 (0.122) | 2.58 (0.323) | 7.32 (0.915) | 0.0 | 0.0 | 11.36 / 56 | 11.36 / 56 | 11.36 / 56 |
