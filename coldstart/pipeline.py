"""The real pipeline. Stages replace the naive solution one part at a time.

    corpus -> dossiers + group types (4.1) -> circles (4.3) -> organisations, links, chat ties (4.2, 4.4)
           -> open loops: candidates, chunks, LLM extraction (4.5 a-d)
           -> goals: candidates, clusters, one LLM request (4.6), in a thread next to the loop chunks

Each stage added here should repair or drop its own bad items (plan 4.7), not rely on the
whole-output fallback in __main__, which throws away every stage's work at once.
"""
import sys
import threading
import time
import traceback

from . import circles, contacts, naive, orgs
from .corpus import build_corpus
from .goals import extract as goals_extract
from .llm_client import Client
from .loops import extract


def build(chats, messages, seed):
    t0 = time.time()                   # the LLM deadline counts from here
    out = naive.build(chats, messages, seed)
    c = build_corpus(chats, messages, seed)
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    decisions = circles.build(c, d, types)
    r = orgs.build(c, d, types, circles.circle_map(decisions), {p: x.rule for p, x in decisions.items()})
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

    # The LLM stages last, each guarded on its own: a failure must not cost the rule stages or the other.
    # One client (one deadline, one usage log); the single goals request runs beside the loop chunks.
    try:
        client = Client.from_env(start=t0)
    except Exception:
        traceback.print_exc(file=sys.stderr)
        client = None
    goals_box = {"goals": []}

    def run_goals():
        try:
            goals_box["goals"], rep = goals_extract.run(c, client=client, start=t0)
            goals_box["report"] = rep
        except Exception:
            print("goals: extraction crashed, writing no goals", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)

    gt = threading.Thread(target=run_goals, name="goals", daemon=True)
    gt.start()
    try:
        loops, report = extract.run(c, circles.circle_map(decisions), client=client, start=t0, types=types)
        print(extract.format_report(report), file=sys.stderr)
    except Exception:
        print("loops: extraction crashed, writing no loops", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        loops = []
    gt.join()
    if "report" in goals_box:
        print("goals: " + goals_extract.format_report(goals_box["report"]).replace("\n", "\ngoals: "), file=sys.stderr)
    out["open_loops"] = loops
    out["goals"] = goals_box["goals"]
    return out
