"""The real pipeline. Stages replace the naive solution one part at a time.

    corpus -> dossiers + group types (4.1) -> circles (4.3) -> organisations, links, chat ties (4.2, 4.4)
           -> open loops: candidates, chunks, LLM extraction (4.5 a-d)

Still naive: goals.

Each stage added here should repair or drop its own bad items (plan 4.7), not rely on the
whole-output fallback in __main__, which throws away every stage's work at once.
"""
import sys
import time
import traceback

from . import circles, contacts, naive, orgs
from .corpus import build_corpus
from .loops import extract


def build(chats, messages, seed):
    t0 = time.time()                   # the LLM deadline counts from here
    out = naive.build(chats, messages, seed)
    c = build_corpus(chats, messages, seed)
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    decisions = circles.build(c, d, types)
    r = orgs.build(c, d, types, circles.circle_map(decisions))
    out["organisations"], out["chats"], links = orgs.to_output(r)

    people = {p["id"]: p for p in out["people"]}
    for pid in sorted(decisions):
        if pid == "ME":
            continue
        if pid not in people:
            people[pid] = {"id": pid}
            out["people"].append(people[pid])
        dec = decisions[pid]
        people[pid]["circle"] = dec.circle
        if dec.looks_after:
            people[pid]["looks_after"] = list(dec.looks_after)
    for pid, ls in links.items():
        if pid not in people:
            people[pid] = {"id": pid, "circle": "friend"}
            out["people"].append(people[pid])
        people[pid]["links"] = ls

    # Loops last, guarded on their own: a failure here must not cost the rule stages.
    try:
        loops, report = extract.run(c, circles.circle_map(decisions), start=t0, types=types)
        print(extract.format_report(report), file=sys.stderr)
    except Exception:
        print("loops: extraction crashed, writing no loops", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        loops = []
    out["open_loops"] = loops
    return out
