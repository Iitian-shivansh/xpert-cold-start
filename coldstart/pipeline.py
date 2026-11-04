"""The real pipeline. Stages replace the naive solution one part at a time.

    corpus -> dossiers + group types (4.1) -> organisations, links, chat ties (4.2, 4.4)

Still naive: circles (everyone "friend"), goals and loops.

Each stage added here should repair or drop its own bad items (plan 4.7), not rely on the
whole-output fallback in __main__, which throws away every stage's work at once.
"""
from . import contacts, naive, orgs
from .corpus import build_corpus


def circles_for_links(c):
    """Circles used to decide org links. Only the seed for now; plan 4.3 will replace this."""
    return dict((c.seed or {}).get("circles") or {})


def build(chats, messages, seed):
    out = naive.build(chats, messages, seed)
    c = build_corpus(chats, messages, seed)
    d = contacts.build_dossiers(c)
    types = contacts.type_groups(c, d)
    r = orgs.build(c, d, types, circles_for_links(c))
    out["organisations"], out["chats"], links = orgs.to_output(r)

    people = {p["id"]: p for p in out["people"]}
    for pid, ls in links.items():
        if pid not in people:
            people[pid] = {"id": pid, "circle": "friend"}
            out["people"].append(people[pid])
        people[pid]["links"] = ls
    return out
