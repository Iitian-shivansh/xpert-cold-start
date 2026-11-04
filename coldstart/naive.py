"""The starter kit's naive solution, kept as the baseline and as the last-resort fallback.

Every person is a friend, every group is its own organisation, every 1:1 chat is tied to the
other person, and there are no goals or loops. It scores ~5.4/56 on dev.

It must never crash, whatever the chats look like, because it is what we write when everything
else fails. It only needs the chats, and it tolerates missing fields, duplicate chat ids, 1:1 chats
with no other participant (tied to a per-chat organisation instead) and 1:1 chats with several.
"""


def _participants(chat):
    ps = chat.get("participants")
    if not isinstance(ps, list):
        return []
    return [p for p in ps if isinstance(p, str) and p and p != "ME"]


def build(chats, messages=None, seed=None):
    chats = [c for c in (chats or []) if isinstance(c, dict) and isinstance(c.get("chat_id"), str) and c.get("chat_id")]
    people = sorted({p for c in chats for p in _participants(c)})
    organisations, ties, seen = [], [], set()
    for c in chats:
        cid = c["chat_id"]
        if cid in seen:  # tie each chat once, even if the input repeats it
            continue
        seen.add(cid)
        others = _participants(c)
        if not c.get("is_group") and others:
            ties.append({"chat_id": cid, "person": others[0]})
            continue
        # Groups, and any 1:1 chat with nobody but ME in it, get an organisation of their own.
        org_id = "org_" + cid
        name = c.get("name") if isinstance(c.get("name"), str) and c.get("name").strip() else cid
        organisations.append({"id": org_id, "name": name, "type": "other", "side": "work", "role": "member"})
        ties.append({"chat_id": cid, "organisation": org_id})

    return {
        "people": [{"id": p, "circle": "friend"} for p in people],
        "organisations": organisations,
        "chats": ties,
        "goals": [],
        "open_loops": [],
    }
