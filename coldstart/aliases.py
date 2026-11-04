"""Aliases for ME's own organisations (plan 4.2 step 1), used by group typing and later by orgs.

From a seed name such as "QuillMarkPro" or "Brightside Design":
  - the folded name                         quillmarkpro, brightside design
  - the name with spaces removed            brightsidedesign
  - CamelCase split into words, >= 3 parts  quill mark pro (a contact saved as "Ravi Quill Mark Pro";
                                            2 parts are skipped: "BlueSky" -> "blue sky" is a phrase)
  - initials of CamelCase / multi-word      qmp, bd (only if >= 3 letters, or the name is 2 words)
  - the first token, if distinctive         brightside (>= 4 letters, not in alias_stopwords)
  - the part before a domain suffix         quillmark.io -> quillmark

Aliases of length 2 are kept only as whole words, and every alias is matched as a whole word.
"""
import re

from . import lexicon, text

_CAMEL = re.compile(r"[A-Z][a-z0-9]*|[a-z0-9]+")
_DOMAIN = re.compile(r"\.(?:com|in|co|io|ai|net|org|app)\b.*$", re.IGNORECASE)


def for_name(name):
    lex = lexicon.load("org_names")
    stop = {text.fold(w) for w in lex.get("alias_stopwords", [])}
    clean = _DOMAIN.sub("", text.clean(name))
    if not clean:
        return []
    out = [text.fold(clean)]
    words = clean.split()
    if len(words) > 1:
        out.append(text.fold("".join(words)))
    parts = [p for w in words for p in ([w] if w.isupper() else _CAMEL.findall(w))]
    if len(words) == 1 and len(parts) >= 3:
        out.append(text.fold(" ".join(parts)))
    initials = "".join(p[0] for p in parts if p[0].isalpha()).lower()
    if len(initials) >= 3 or (len(initials) == 2 and len(words) == 2):
        out.append(initials)
    first = text.fold(words[0])
    if len(words) > 1 and len(first) >= 4 and first not in stop:
        out.append(first)
    return [a for a in dict.fromkeys(out) if a and a not in stop]


def seed_aliases(seed):
    """{folded seed org name: [aliases]} for every seeded organisation."""
    orgs = (seed or {}).get("organisations") or []
    out = {}
    for o in orgs:
        name = o if isinstance(o, str) else (o or {}).get("name", "")
        if text.clean(name):
            out[text.clean(name)] = for_name(name)
    return out


def find(aliases_by_org, folded):
    """[(org, alias)] for every alias found as a whole word in an already-folded string."""
    hits = []
    for org, aliases in aliases_by_org.items():
        for a in aliases:
            if lexicon.find([a], folded):
                hits.append((org, a))
                break
    return hits
