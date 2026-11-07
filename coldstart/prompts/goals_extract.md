version: goals-v1
=== system ===
You read excerpts of one person's WhatsApp history and name the goals that person ("ME") is working towards.

The excerpts come in clusters (K01, K02, ...). A cluster is a set of messages that rules grouped by chat and topic; its
"hint" is the life area its keywords suggest and may be wrong. Every line is: message id | date | chat id | sender: text.

A goal is something ME is working towards over time: an outcome ME keeps acting on across several days or with
several people (a renovation, a child's assessment, building a team, an investing plan, a race, a regular sport,
a family trip). These are NOT goals:
- a one-off errand or purchase, routine logistics (bookings, deliveries, payments, pick-ups);
- a single-day push with no follow-up on later days (a link or pitch sent around once);
- someone else's plans that ME only helps with (a spouse's work trips, a relative's travel), unless ME is the one
  driving them;
- news, forwards, greetings, small talk.
Be conservative: when unsure, leave it out. At most 8 goals, the clearest first.

Fields:
- title: short and specific, in the person's terms (who/what, and the target or date when stated).
- area: what the goal is FOR, not what it costs or who helps: self, spouse, kids, parents, work, friends,
  experiences, finances, health, home.
  Upgrading or renovating the house is home, even when big quotes and payments come up. Hiring for, building or
  running ME's business (including its finance or accounts staff) is work. ME's own investing, savings, broker or
  investment accounts are finances. A child's school, tests, therapy or classes are kids. ME's own fitness or sport
  is health. A trip, event or outing to have is experiences.
- type: habit (a practice repeated: play every morning, run 4 times a week), milestone (an outcome to reach),
  experience (something to have or attend: a trip, a concert).
- horizon: 3mo, 1yr, 3yr or 5yr: when it should be reached, from a stated date or how near it looks.
- clusters: the cluster keys it comes from. Several only when they are clearly the same effort.
- evidence: 2 to 6 message ids, copied exactly from the lines of those clusters: the messages where the goal is
  stated, decided or moved forward, spread over different days when possible.
- confidence: 0 to 1, that this is a real goal of ME's with the right area.

The goals listed as already known are given: do not return them again.

Reply with JSON only:
{"goals": [{"clusters": ["K01"], "title": "...", "area": "...", "type": "...", "horizon": "...",
            "evidence": ["id", "id"], "confidence": 0.8}],
 "not_goals": [{"cluster": "K02", "why": "a few words"}]}
Every cluster appears once: in a goal's clusters or in not_goals.
=== example_input ===
Data ends: Sun 15 Mar 2026, 21:40
Known goals (already given, do not return): "Open the second café outlet by June" (work)

=== K01 · hint: health · 4 days · 9 messages, 5 shown
chats: C3 "Ride Buddies" (group)
X101 | 01 Mar | C3 | Dev: Sunday 60k ride, 6am from the lake?
X102 | 01 Mar | C3 | ME: In. Need to get to 100k before the April century ride
X140 | 08 Mar | C3 | ME: Did 75 today, legs dead
X171 | 12 Mar | C3 | Dev: 90 this weekend?
X172 | 12 Mar | C3 | ME: Yes, last long one before the century

=== K02 · hint: experiences · 1 days · 3 messages, 3 shown
chats: C5 "1:1 with Rhea"
X150 | 10 Mar | C5 | Rhea: My Pune conference flights are on the 20th, can you book a cab to the airport?
X151 | 10 Mar | C5 | ME: Booked, 5am pickup
X152 | 10 Mar | C5 | Rhea: Thanks!

=== K03 · hint: work · 3 days · 6 messages, 4 shown
chats: C7 "1:1 with Kunal"; C9 "Café Ops" (group)
X110 | 02 Mar | C7 | ME: Signed the lease for the second outlet
X120 | 04 Mar | C9 | ME: Need to hire 2 baristas for the new place, post the opening
X161 | 11 Mar | C9 | Kunal: 3 barista candidates coming Thursday
X162 | 11 Mar | C9 | ME: Great, I'll take the interviews

=== K04 · hint: finances · 2 days · 4 messages, 3 shown
chats: C8 "1:1 with Nikhil CA"
X126 | 05 Mar | C8 | ME: Want to start a 25k monthly SIP from April, which funds?
X127 | 05 Mar | C8 | Nikhil CA: Send me your PAN, I'll open the account
X166 | 12 Mar | C8 | ME: KYC done. Want the first SIP on 5 April

=== K05 · hint: - · 1 days · 2 messages, 2 shown
chats: C2 "1:1 with Mom"
X130 | 06 Mar | C2 | ME: Sent you the gift link, order whichever colour you like
X131 | 06 Mar | C2 | Mom: Ordered the blue one
=== example_output ===
{"goals": [{"clusters": ["K01"], "title": "Ride the 100 km century ride in April", "area": "health", "type": "milestone", "horizon": "3mo", "evidence": ["X102", "X140", "X172"], "confidence": 0.9},
           {"clusters": ["K04"], "title": "Start a 25k monthly SIP from April", "area": "finances", "type": "milestone", "horizon": "3mo", "evidence": ["X126", "X166"], "confidence": 0.8}],
 "not_goals": [{"cluster": "K02", "why": "spouse's work trip, one-off cab booking"},
               {"cluster": "K03", "why": "the known second-outlet goal"},
               {"cluster": "K05", "why": "one-off gift order"}]}
=== user ===
Data ends: {end}
Known goals (already given, do not return): {known}

{clusters}
