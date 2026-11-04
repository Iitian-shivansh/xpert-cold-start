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
