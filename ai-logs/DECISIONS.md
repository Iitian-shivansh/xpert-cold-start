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
