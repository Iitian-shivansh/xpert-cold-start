# Decisions

## D1 (S3): how to find ME's @handle

- **Decision:** resolve *every* `@<digits>` handle to a person by score = chats covered + 0.5 × "spoke first after the mention" − 1 × "wrote the mention"; the winner needs a margin of 1. ME's handles are the set that resolves to ME. Chats with ≤2 members add no coverage, and one mention never resolves.
- **Alternative:** the handle most often followed by an ME message (the first idea in the plan).
- **Why:** ME is in every chat, so a handle mentioned across many groups with no other common member is ME's. On dev the true ME handle spans 12 chats where the best other person covers 7, but ME speaks after only 6 of its 17 mentions. The follow-up signal alone is weak in busy groups. It also gives handles for everyone, and allows several per person (phone vs. LID).
- **Evidence:** the first version also gave ME a single mention in a 2-member group (minus the mentioner, ME is left by construction). Two rules fixed it, each with a test. Dev now has 1 ME handle, 8 of 53 handles resolved and 17 messages addressed to ME.
