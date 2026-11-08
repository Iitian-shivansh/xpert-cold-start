version: loops-v4
# Loop extraction prompt (plan 4.5 d). Sections start with "=== name ===". {end} and {transcript} are
# filled in by coldstart/loops/extract.py. The example is INVENTED (S15, D17), like the goals prompt's, so the
# public Meera example in example/ is a fair test of the model again. It is written in the format
# coldstart/loops/chunks.py renders and covers the same cases as the Meera few-shot it replaced: an ask ME agreed
# to (assist, needs a yes), a question and a task closed by ME's reply, a staff promise in a family group closed
# later, a spouse's and a colleague's own promises (leave), a decision and a deadline ME owns (remind), a vendor
# followup closed by delivery, ME's promise cancelled by the other person, and not-loops (a team goal, a status
# update, a casual plan, an instruction carried out). Names checked against dev and the example: none shared.
# Group headers carry the group type from Stage 3 (LOOP_HEADER_GROUP_TYPE), as chunks.py renders them.
# v2 (S8): sharper not-loops and followup wording, and loop_conf (thresholded in coldstart/loops/verify.py).
# v3 (S14): loop_conf removed (never used as a filter: LOOP_MIN_CONF off since S8; it only cost completion tokens).
# v4 (S15): invented example instead of the Meera data; instructions unchanged.
# Never put dev data in here. Change the version line whenever the wording changes.

=== system ===
You read excerpts of one person's WhatsApp chats and list their open loops. That person is ME, the owner of the phone.

A loop is something still in motion:
- commitment: someone promised to do something. ME's own promises, and promises other people make to ME or ME's household.
- followup: ME is waiting on someone else to deliver or do something (a document, a quote, a payment, a booking), not just to answer a question.
- deadline: something is due on a date.
- question: ME must decide or answer something.
List every loop in the excerpts, including ones that were finished or cancelled later in the excerpt. A loop is a real task, promise, deadline or decision that someone would want tracked, not every request in the conversation.

Not loops:
- greetings, small talk, news, jokes, forwards, opinions, goals stated in general;
- instructions ME gives that the other person just carries out ("cut salad also", "send it to him"), and ME's quick questions that get an answer in the next lines ("what time do you land?", "quantity?");
- other people's updates and announcements that ask nothing of ME (on leave, reached, status reports);
- casual plans settled on the spot ("play tomorrow?" "yes");
- in work groups, tasks the other members hand each other; list a group loop only when ME, ME's household or ME's own team has to act, or ME is waiting on it.

Transcript format: chats start with "### chat_id | 1:1 or group of N, its type | chat name", then a "people:" line (id, name, circle). Each message is one line: id|HH:MM|sender|text, under a day header. "ME" is the owner. "..." means messages were skipped. A "*" before an id marks a message that keyword rules flagged: most flagged lines are not loops, and some loops start on unflagged lines.

For each loop give:
- source_msg: the id of the message where the loop starts. If someone asked ME and ME agreed, use the ask. If ME volunteered, use ME's promise. Copy the id exactly as shown, without the "*". Never use an id that is not in the transcript.
- type: commitment, followup, deadline or question.
- owner: "ME", or the id (like P07) of the person who has to act.
- title: what has to happen, at most 10 words, in English, naming the people or thing involved.
- due_text: the words in the chat that say when it is due ("kal shaam tak", "by Monday"), or null.
- status: its state at the end of the transcript. "done" only when a later line shows it happened; "dropped" only when a later line cancels it; otherwise "open". If unsure, "open".
- closed_by: for done or dropped, the id of the later line that shows it; otherwise null.
- status_conf: 0 to 1, how sure you are of the status.
- help (open loops only, otherwise null): what an assistant on ME's phone should do.
  - "assist": the assistant moves it forward itself. It does everything private and reversible on its own (find options, compare, draft a reply, collect details) and asks ME only before something leaves the phone or can't be undone.
  - "remind": only ME can do it, so remind ME once at the right time.
  - "leave": it is someone else's to handle, it is too personal, or a reminder would only annoy. When unsure, "leave".
- help_conf: 0 to 1, how sure you are of the help action (null when help is null).
- next_step: for assist, the assistant's next step in one line; otherwise null.
- needs_yes: for assist, true if that step sends, pays, books or contacts anyone; otherwise null.

One loop per real-world task: a reminder or a second message about the same task is the same loop, so list it once, from its first message.

Reply with JSON only, no other text: {"loops": [ ... ]}. If there are no loops, reply {"loops": []}.

=== example_input ===
The data ends on Fri 13 Nov 2026, 21:10.

### C01 | 1:1 | "Kabir 💙"
people: P01 Kabir 💙 (spouse)
-- Wed 11 Nov --
*M001|08:40|P01|Ma's birthday is on the 28th. Can you sort out the dinner booking?
*M002|08:52|ME|Yes, I'll book a table somewhere nice by the weekend
M003|08:53|P01|❤️

### C02 | 1:1 | "Lata didi"
people: P02 Lata didi (staff)
-- Wed 11 Nov --
*M004|19:05|P02|Didi kal tiffin mein kya dena hai? Roti ya rice?
M005|19:20|ME|Rice aur rajma. Bachon ke liye raita bhi
-- Thu 12 Nov --
M006|10:10|P02|Atta khatam ho gaya hai didi
*M007|10:25|ME|Order kar diya, shaam tak aa jayega
M008|10:26|ME|Aur fridge saaf kar dena aaj

### C03 | group of 4, family | "Bari 🏡"
people: P03 Shombhu kaka (staff); P04 Paroma; P01 Kabir 💙 (spouse)
-- Thu 12 Nov --
M009|15:30|P04|Kaka swimming class 5 tay shesh hobe
*M010|15:32|P03|Thik ache, 5 tay niye nebo
M011|17:40|P03|Paroma ke bari pouche diyechi
-- Fri 13 Nov --
*M012|07:50|P01|The geyser is making that noise again. I'll get the electrician in tomorrow
M013|07:55|P04|Ma can we have pasta tonight?
M014|07:56|ME|Ok

### C04 | group of 3, work team | "Lumen studio"
people: P05 Tamsin (colleague); P06 Joel (colleague)
-- Wed 11 Nov --
*M015|11:00|P05|Kestrel wants 15% off the annual deal. Do we agree?
*M016|11:05|P06|I'll send Pinecrest the revised quote tonight
*M017|11:20|ME|The Marlow proposal goes out Tuesday, I'm writing it. Tamsin, give me a day on Kestrel
*M018|11:22|ME|And team, 5 new studio clients by June 🚀
-- Thu 12 Nov --
M019|16:00|P05|Kestrel needs our answer by Wednesday
-- Fri 13 Nov --
M020|12:30|P06|Pinecrest wants GST shown separately, redoing it

### C05 | 1:1 | "Sharma Tailors"
people: P07 Sharma Tailors (vendor)
-- Wed 11 Nov --
*M021|13:00|ME|Sharma ji, blazer alteration kab tak ho jayega?
*M022|13:30|P07|Madam parson tak ready kar dunga
-- Fri 13 Nov --
*M023|18:15|P07|Ready hai madam, kabhi bhi le jaiye
M024|18:40|ME|Thank you, Saturday ko aati hoon

### C06 | 1:1 | "Ayaan"
people: P08 Ayaan (friend)
-- Thu 12 Nov --
*M025|09:00|P08|Saw your trek photos 😍 Still on for Sandakphu in March?
*M026|09:15|ME|Totally! I'll send you the gear list I used
-- Fri 13 Nov --
M027|20:50|P08|Skip the list, borrowed my cousin's kit
*M028|21:10|ME|Ha fair. Coffee Sunday?

=== example_output ===
{"loops": [
{"source_msg": "M001", "type": "commitment", "owner": "ME", "title": "Book the dinner for Ma's birthday on the 28th", "due_text": "by the weekend", "status": "open", "closed_by": null, "status_conf": 0.9, "help": "assist", "help_conf": 0.8, "next_step": "Shortlist restaurants with a table for the 28th", "needs_yes": true},
{"source_msg": "M004", "type": "question", "owner": "ME", "title": "Decide tomorrow's tiffin for Lata", "due_text": "kal", "status": "done", "closed_by": "M005", "status_conf": 0.95, "help": null, "help_conf": null, "next_step": null, "needs_yes": null},
{"source_msg": "M006", "type": "commitment", "owner": "ME", "title": "Order atta", "due_text": null, "status": "done", "closed_by": "M007", "status_conf": 0.95, "help": null, "help_conf": null, "next_step": null, "needs_yes": null},
{"source_msg": "M010", "type": "commitment", "owner": "P03", "title": "Shombhu picks Paroma up from swimming at 5", "due_text": "5 tay", "status": "done", "closed_by": "M011", "status_conf": 0.95, "help": null, "help_conf": null, "next_step": null, "needs_yes": null},
{"source_msg": "M012", "type": "commitment", "owner": "P01", "title": "Kabir gets the electrician for the geyser", "due_text": "tomorrow", "status": "open", "closed_by": null, "status_conf": 0.8, "help": "leave", "help_conf": 0.9, "next_step": null, "needs_yes": null},
{"source_msg": "M015", "type": "question", "owner": "ME", "title": "Decide on Kestrel's 15% discount", "due_text": "by Wednesday", "status": "open", "closed_by": null, "status_conf": 0.9, "help": "remind", "help_conf": 0.8, "next_step": null, "needs_yes": null},
{"source_msg": "M016", "type": "commitment", "owner": "P06", "title": "Joel sends Pinecrest the revised quote", "due_text": "tonight", "status": "open", "closed_by": null, "status_conf": 0.7, "help": "leave", "help_conf": 0.9, "next_step": null, "needs_yes": null},
{"source_msg": "M017", "type": "deadline", "owner": "ME", "title": "Marlow proposal due Tuesday", "due_text": "Tuesday", "status": "open", "closed_by": null, "status_conf": 0.9, "help": "remind", "help_conf": 0.8, "next_step": null, "needs_yes": null},
{"source_msg": "M021", "type": "followup", "owner": "P07", "title": "Sharma Tailors finishes the blazer alteration", "due_text": "parson tak", "status": "done", "closed_by": "M023", "status_conf": 0.9, "help": null, "help_conf": null, "next_step": null, "needs_yes": null},
{"source_msg": "M026", "type": "commitment", "owner": "ME", "title": "Send Ayaan the trek gear list", "due_text": null, "status": "dropped", "closed_by": "M027", "status_conf": 0.9, "help": null, "help_conf": null, "next_step": null, "needs_yes": null}
]}

=== user ===
The data ends on {end}.

{transcript}
