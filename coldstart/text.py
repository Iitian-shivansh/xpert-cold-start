"""Text normalisation for matching. The original string is always kept for prompts.

clean(s): NFKC, invisible characters removed, whitespace collapsed (case kept).
fold(s):  clean(s) lower-cased, for rule matching.
"""
import re
import unicodedata

# Zero-width and bidi/format controls that WhatsApp sprinkles into names and mentions:
# ZWSP/ZWNJ/ZWJ/LRM/RLM, LRE..RLO, word joiner and invisible operators, LRI..PDI, BOM, soft hyphen.
_INVISIBLE = re.compile("[­​-‏‪-‮⁠-⁤⁦-⁩﻿]")
_SPACE = re.compile(r"\s+")

# @ followed by 6-15 digits, not glued to a preceding word (so emails don't count).
_MENTION = re.compile(r"(?<![\w.@])@(\d{6,15})(?!\d)")
_PLACEHOLDER = re.compile(r"^\[([a-z_]+)\]$")


def clean(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKC", s)
    s = _INVISIBLE.sub("", s)
    return _SPACE.sub(" ", s).strip()


def fold(s):
    return clean(s).lower()


def mentions(s):
    """Digit @handles in order of appearance, e.g. '@9198...' -> '9198...'."""
    return _MENTION.findall(clean(s))


def media_placeholder(s):
    """'photo' for a bare '[photo]' body, None if the body has any real text."""
    m = _PLACEHOLDER.match(fold(s))
    return m.group(1) if m else None
