"""Cue lists live in coldstart/lexicons/*.json, not in code, so they can be edited live.

    lexicon.load("group_names")     -> dict, validated, cached
    lexicon.reload()                -> drop the cache (tests, or after editing a file in a REPL)

COLDSTART_LEXICONS=<dir> reads the files from another folder instead (same file names).
Keys starting with "_" are comments. A bad file raises LexiconError naming the file and the key,
because a typo made during a live edit should fail loudly, not silently type everything "other".
"""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from . import text

GROUP_TYPES = ("family", "friends", "work_internal", "work_client", "community", "home_ops", "other")
DEFAULT_DIR = Path(__file__).resolve().parent / "lexicons"


class LexiconError(ValueError):
    pass


def lexicon_dir():
    return Path(os.environ.get("COLDSTART_LEXICONS") or DEFAULT_DIR)


@lru_cache(maxsize=None)
def load(name):
    path = lexicon_dir() / (name + ".json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LexiconError("%s: %s" % (path, e))
    data = {k: v for k, v in data.items() if not k.startswith("_")}
    _VALIDATE.get(name, lambda p, d: None)(path, data)
    return data


def reload():
    load.cache_clear()
    _phrase_re.cache_clear()


# --------------------------------------------------------------------------
# Matching helpers shared by every lexicon
# --------------------------------------------------------------------------
@lru_cache(maxsize=4096)
def _phrase_re(cue):
    cue = text.fold(cue)
    if not re.search(r"\w", cue):
        return re.compile(re.escape(cue))             # emoji: substring
    # whole words, optional plural s, tolerant of extra spaces inside the phrase
    body = r"\s+".join(re.escape(w) for w in cue.split())
    return re.compile(r"(?<![^\W_])" + body + r"(?:e?s)?(?![^\W_])")


def find(cues, folded):
    """The cues (in list order, no repeats) that occur in an already-folded string."""
    return [c for c in dict.fromkeys(cues) if c and _phrase_re(c).search(folded)]


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------
def _fail(path, key, msg):
    raise LexiconError("%s [%s]: %s" % (path.name, key, msg))


def _str_list(path, key, v):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        _fail(path, key, "must be a list of strings")


def _regexes(path, key, v):
    _str_list(path, key, v)
    for p in v:
        try:
            re.compile(p)
        except re.error as e:
            _fail(path, key, "bad regex %r: %s" % (p, e))


def _v_group_names(path, d):
    for t, spec in d.items():
        if t not in GROUP_TYPES:
            _fail(path, t, "unknown group type (allowed: %s)" % ", ".join(GROUP_TYPES))
        if not isinstance(spec, dict):
            _fail(path, t, "must be an object with strong / weak / patterns")
        for k in spec:
            if k not in ("strong", "weak", "patterns"):
                _fail(path, t + "." + k, "unknown key (allowed: strong, weak, patterns)")
        _str_list(path, t + ".strong", spec.get("strong", []))
        _str_list(path, t + ".weak", spec.get("weak", []))
        _regexes(path, t + ".patterns", spec.get("patterns", []))


def _v_person_cues(path, d):
    for t, v in d.items():
        if t == "seed_circle_to_type":
            if not isinstance(v, dict):
                _fail(path, t, "must map circle -> group type or null")
            for circle, gt in v.items():
                if gt is not None and gt not in GROUP_TYPES:
                    _fail(path, t + "." + circle, "unknown group type %r" % gt)
        elif t in GROUP_TYPES:
            _str_list(path, t, v)
        else:
            _fail(path, t, "unknown group type")


def _v_org_names(path, d):
    for k in ("service_words", "alias_stopwords", "generic_brand_words"):
        _str_list(path, k, d.get(k, []))
    _regexes(path, "separators", [d.get("separators", ":")])


_VALIDATE = {"group_names": _v_group_names, "person_cues": _v_person_cues, "org_names": _v_org_names}
