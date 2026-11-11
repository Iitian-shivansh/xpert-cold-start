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


ORG_TYPES = ("company", "residence", "vacation home", "workspace", "society", "school", "other")
ORG_SIDES = ("home", "work")
ORG_ROLES = ("owner", "partner", "helper", "resident", "parent", "member", "other")


def _v_org_names(path, d):
    for k in ("service_words", "alias_stopwords", "generic_brand_words", "company_words",
              "community_token_stopwords"):
        _str_list(path, k, d.get(k, []))
    _regexes(path, "separators", [d.get("separators", ":")])
    places = d.get("places", {})
    if not isinstance(places, dict):
        _fail(path, "places", "must map an organisation type to its settings")
    for t, spec in places.items():
        key = "places." + t
        if t not in ORG_TYPES or t == "company":
            _fail(path, key, "unknown place type (allowed: %s)" % ", ".join(x for x in ORG_TYPES if x != "company"))
        if not isinstance(spec, dict):
            _fail(path, key, "must be an object")
        allowed = ("name", "side", "role", "always", "group_types", "group_cues", "group_patterns", "person_cues",
                   "whole_names")
        for k in spec:
            if k not in allowed:
                _fail(path, key + "." + k, "unknown key (allowed: %s)" % ", ".join(allowed))
        if not isinstance(spec.get("name"), str) or not spec["name"].strip():
            _fail(path, key + ".name", "must be a non-empty string")
        if spec.get("side") not in ORG_SIDES:
            _fail(path, key + ".side", "must be one of %s" % ", ".join(ORG_SIDES))
        if spec.get("role") not in ORG_ROLES:
            _fail(path, key + ".role", "must be one of %s" % ", ".join(ORG_ROLES))
        if not isinstance(spec.get("always", False), bool):
            _fail(path, key + ".always", "must be true or false")
        _str_list(path, key + ".group_types", spec.get("group_types", []))
        for gt in spec.get("group_types", []):
            if gt not in GROUP_TYPES:
                _fail(path, key + ".group_types", "unknown group type %r" % gt)
        _str_list(path, key + ".group_cues", spec.get("group_cues", []))
        _str_list(path, key + ".person_cues", spec.get("person_cues", []))
        _str_list(path, key + ".whole_names", spec.get("whole_names", []))
        _regexes(path, key + ".group_patterns", spec.get("group_patterns", []))


CIRCLES = ("spouse", "child", "parent", "in-law", "sibling", "relative", "friend", "colleague", "client",
           "vendor", "partner", "staff")
_CIRCLE_LISTS = ("name_staff", "name_staff_suffix", "name_vendor", "vocab_vendor_strong", "vocab_vendor_weak",
                 "vocab_client", "vocab_partner", "vocab_colleague", "vocab_staff", "vocab_childcare",
                 "vocab_spouse", "address_openers", "vocab_work")


def _v_circle_cues(path, d):
    for k, v in d.items():
        if k in _CIRCLE_LISTS:
            _str_list(path, k, v)
        elif k == "partner_patterns":
            _regexes(path, k, v)
        elif k == "kin_terms":
            if not isinstance(v, dict):
                _fail(path, k, "must map a circle to a list of words")
            for circle, words in v.items():
                if circle not in CIRCLES:
                    _fail(path, k + "." + circle, "unknown circle (allowed: %s)" % ", ".join(CIRCLES))
                _str_list(path, k + "." + circle, words)
        elif k == "kin_need_me_surname":
            _str_list(path, k, v)
            for circle in v:
                if circle not in CIRCLES:
                    _fail(path, k, "unknown circle %r" % circle)
        else:
            _fail(path, k, "unknown key (allowed: %s, partner_patterns, kin_terms, kin_need_me_surname)"
                  % ", ".join(_CIRCLE_LISTS))


LOOP_CATEGORIES = ("request", "commitment", "deadline", "deadline_needs_date", "question", "time", "money",
                   "occasion", "skip_forward", "skip_ack")


def _v_loop_cues(path, d):
    for cat, spec in d.items():
        if cat not in LOOP_CATEGORIES:
            _fail(path, cat, "unknown category (allowed: %s)" % ", ".join(LOOP_CATEGORIES))
        if not isinstance(spec, dict):
            _fail(path, cat, "must map a language tag (en, hi, bn...) or 'patterns' to a list")
        for lang, v in spec.items():
            (_regexes if lang == "patterns" else _str_list)(path, cat + "." + lang, v)


STATUS_CATEGORIES = ("done", "not_yet", "dropped", "defer", "pay_send", "personal", "assist", "outward", "talk", "chase")


def _v_loop_status(path, d):
    for cat, spec in d.items():
        if cat not in STATUS_CATEGORIES:
            _fail(path, cat, "unknown category (allowed: %s)" % ", ".join(STATUS_CATEGORIES))
        if not isinstance(spec, dict):
            _fail(path, cat, "must map a language tag (en, hi, bn...) or 'patterns' to a list")
        for lang, v in spec.items():
            (_regexes if lang == "patterns" else _str_list)(path, cat + "." + lang, v)


GOAL_AREAS = ("self", "spouse", "kids", "parents", "work", "friends", "experiences", "finances", "health", "home")


def _v_goal_cues(path, d):
    for k in d:
        if k not in ("aspiration", "topics", "stopwords"):
            _fail(path, k, "unknown key (allowed: aspiration, topics, stopwords)")
    asp = d.get("aspiration", {})
    if not isinstance(asp, dict):
        _fail(path, "aspiration", "must map a language tag or 'patterns' to a list")
    for lang, v in asp.items():
        (_regexes if lang == "patterns" else _str_list)(path, "aspiration." + lang, v)
    topics = d.get("topics", {})
    if not isinstance(topics, dict):
        _fail(path, "topics", "must map a goal area to a list of words")
    for area, v in topics.items():
        if area not in GOAL_AREAS:
            _fail(path, "topics." + area, "unknown area (allowed: %s)" % ", ".join(GOAL_AREAS))
        _str_list(path, "topics." + area, v)
    _str_list(path, "stopwords", d.get("stopwords", []))


_VALIDATE = {"group_names": _v_group_names, "person_cues": _v_person_cues, "org_names": _v_org_names,
             "circle_cues": _v_circle_cues, "loop_cues": _v_loop_cues, "loop_status": _v_loop_status,
             "goal_cues": _v_goal_cues}
