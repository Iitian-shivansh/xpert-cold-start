# Scores

Dev-set scores from `py eval/evaluate.py data/dev`. Columns: raw = the dev key as given; dedup =
duplicate loop rows merged (74 → 63); win7 = deduped key, loops scored on the last 7 days only (closest
to how the hidden set is scored). Goals and help are unlabelled on dev, so the total is out of 56.

| after log | change | circles /12 | orgs /8 | chats /8 | loops found /14 | loops closed /14 | total raw | total dedup | total win7 |
|---|---|---|---|---|---|---|---|---|---|
| 01 | baseline: naive starter logic | 1.46 (0.122) | 0.10 (0.013) | 3.80 (0.476) | 0.0 | 0.0 | 5.37 / 56 | 5.37 / 56 | 5.37 / 56 |
