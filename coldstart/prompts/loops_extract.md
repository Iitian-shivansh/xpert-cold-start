version: loops-v2
# Loop extraction prompt (plan 4.5 d). Sections start with "=== name ===". {end} and {transcript} are
# filled in by coldstart/loops/extract.py. The example is the public Meera data in example/, rendered by
# coldstart/loops/chunks.py, with the "Ghar" group added by hand (ME is silent there, so the candidate
# rules skip it, but its loops are labelled) and Das Printers' circle corrected to vendor.
# Group headers carry the group type from Stage 3 (LOOP_HEADER_GROUP_TYPE), as chunks.py renders them.
# v2 (S8): sharper not-loops and followup wording, and loop_conf (thresholded in coldstart/loops/verify.py).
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
- loop_conf: 0 to 1, how sure you are that this is a real loop by the rules above and not chatter, an instruction done on the spot or someone else's business.

One loop per real-world task: a reminder or a second message about the same task is the same loop, so list it once, from its first message.

Reply with JSON only, no other text: {"loops": [ ... ]}. If there are no loops, reply {"loops": []}.

=== example_input ===
The data ends on Thu 22 Oct 2026, 20:42.

### C01 | 1:1 | "Karan ❤️"
people: P01 Karan ❤️ (spouse)
-- Tue 20 Oct --
*M001|09:10|P01|Did you look at Coorg for December? Kids' holidays start 20th
*M002|09:14|ME|Not yet. I'll book the tickets and the homestay this week, promise
M003|09:15|P01|👍
-- Thu 22 Oct --
*M004|20:40|P01|Coorg?
*M005|20:42|ME|On it, will send options tomorrow

### C02 | 1:1 | "Sunita didi"
people: P02 Sunita didi (relative)
-- Tue 20 Oct --
*M006|18:05|P02|Didi kal guests ke liye kya banana hai? Paneer ya chicken?
M007|18:30|ME|Paneer butter masala aur dal makhani. 8 log honge
M008|18:31|P02|Theek hai didi
-- Wed 21 Oct --
M009|11:00|P02|Gas cylinder khatam hone wala hai
*M010|11:20|ME|Booked, kal aa jayega

### C03 | group of 5, family | "Ghar 🏠"
people: P04 Anya; P03 Raju driver (staff); P01 Karan ❤️ (spouse); P02 Sunita didi (relative)
-- Tue 20 Oct --
M011|17:20|P04|Raju bhaiya tuition 6 baje khatam hoga
M012|17:22|P03|Ok baby, 6 baje pick kar lunga
M013|18:25|P03|Anya ko ghar chhod diya
-- Wed 21 Oct --
M014|08:00|P01|Bathroom tap is leaking again. I'll call the plumber
M015|08:05|P02|Haan bhaiya, paani gir raha hai

### C04 | group of 3, work team | "Brightside team"
people: P06 Neha Brightside (colleague); P05 Vikram B (colleague)
-- Tue 20 Oct --
*M016|10:00|P06|Zest wants us at 60k/month instead of 80. Should we take it?
*M017|10:12|P05|I'll send Orbit their October invoice today
*M018|10:30|ME|Pitch deck for Halcyon is due Friday, I'm on it. Neha let me think about Zest
*M019|10:31|ME|Reminder to us all: 10 retainer clients by March is the target 💪
-- Wed 21 Oct --
M020|16:00|P06|Any thoughts on Zest? They want an answer by Monday
-- Thu 22 Oct --
M021|12:00|P05|Orbit asked for a revised invoice with GST, will do

### C05 | 1:1 | "Das Printers"
people: P07 Das Printers (vendor)
-- Tue 20 Oct --
*M022|12:00|ME|Das ji, brochure proofs kab tak?
*M023|12:40|P07|Madam kal shaam tak bhej dunga
-- Wed 21 Oct --
*M024|19:10|P07|Proofs attached madam, please check
M025|21:00|ME|Looks good, go ahead with 500 copies

### C06 | 1:1 | "Rohan"
people: P08 Rohan (friend)
-- Tue 20 Oct --
*M026|07:00|P08|Ran 14k today! You still on for the half marathon in Jan?
*M027|07:20|ME|Yes!! Doing 4 runs a week. I'll send you my training plan
-- Wed 21 Oct --
M028|07:30|P08|Never mind the plan, coach gave me one
*M029|07:45|ME|Haha fair. See you at the 10k Sunday

=== example_output ===
{"loops": [
{"source_msg": "M002", "type": "commitment", "owner": "ME", "title": "Book Coorg tickets and homestay", "due_text": "this week", "status": "open", "closed_by": null, "status_conf": 0.9, "help": "assist", "help_conf": 0.8, "next_step": "Shortlist Coorg trains or flights and homestays for 20 Dec onwards", "needs_yes": true, "loop_conf": 0.9},
{"source_msg": "M006", "type": "question", "owner": "ME", "title": "Decide the guest menu for Sunita", "due_text": "kal", "status": "done", "closed_by": "M007", "status_conf": 0.95, "help": null, "help_conf": null, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M009", "type": "commitment", "owner": "ME", "title": "Book the gas cylinder", "due_text": null, "status": "done", "closed_by": "M010", "status_conf": 0.95, "help": null, "help_conf": null, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M012", "type": "commitment", "owner": "P03", "title": "Raju picks Anya up from tuition at 6", "due_text": "6 baje", "status": "done", "closed_by": "M013", "status_conf": 0.95, "help": null, "help_conf": null, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M014", "type": "commitment", "owner": "P01", "title": "Karan calls the plumber about the leaking tap", "due_text": null, "status": "open", "closed_by": null, "status_conf": 0.8, "help": "leave", "help_conf": 0.9, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M016", "type": "question", "owner": "ME", "title": "Decide whether to take Zest at 60k a month", "due_text": "by Monday", "status": "open", "closed_by": null, "status_conf": 0.9, "help": "remind", "help_conf": 0.8, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M017", "type": "commitment", "owner": "P05", "title": "Vikram sends Orbit the October invoice", "due_text": "today", "status": "open", "closed_by": null, "status_conf": 0.7, "help": "leave", "help_conf": 0.9, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M018", "type": "deadline", "owner": "ME", "title": "Halcyon pitch deck due Friday", "due_text": "Friday", "status": "open", "closed_by": null, "status_conf": 0.9, "help": "remind", "help_conf": 0.8, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M022", "type": "followup", "owner": "P07", "title": "Das Printers sends brochure proofs", "due_text": "kal shaam tak", "status": "done", "closed_by": "M024", "status_conf": 0.9, "help": null, "help_conf": null, "next_step": null, "needs_yes": null, "loop_conf": 0.9},
{"source_msg": "M027", "type": "commitment", "owner": "ME", "title": "Send Rohan the training plan", "due_text": null, "status": "dropped", "closed_by": "M028", "status_conf": 0.9, "help": null, "help_conf": null, "next_step": null, "needs_yes": null, "loop_conf": 0.9}
]}

=== user ===
The data ends on {end}.

{transcript}
