"""Deterministic relative-date resolution in IST (English, Hinglish, a little Bengali).

    resolve(text, ref)      -> datetime.date or None   (first date expression in the text)
    resolve_all(text, ref)  -> [Hit(start, end, date, kind)] in text order

`ref` is the moment the message was sent: unix seconds, an aware datetime (converted to IST),
a naive datetime (taken as IST) or a date. Nothing reads the wall clock.

Conventions (each one is a choice; tests pin them down):
  - "kal" and "parso" mean tomorrow / day after, or yesterday / day before when the clause has
    more past-tense markers ("tha", "kiya", "gaya", "was", "gelam") than future ones. With no
    markers at all the future reading wins, since chats talk about plans more than history.
  - A bare weekday is the next occurrence, strictly after today ("wednesday" said on a Wednesday
    is next week). "this <day>" allows today. "next <day>" is that day of next week (Mon-Sun
    weeks), so on a Wednesday "next friday" skips the Friday two days away.
  - Weekday abbreviations (fri, sat, sun, mon...) count only after a cue word (by, on, till...),
    because "sat", "sun", "wed" and Bengali "mon" are ordinary words.
  - "next week" is that week's Monday (the earliest reading, which is the safer one for
    reminders); "weekend" is the coming Saturday; "next month" is the 1st.
  - Numeric dates are day/month (Indian order). Without a year they need '/' and either a
    two-digit month or a day above 12, so "1/2 kg", "3/4 log" and "score 2/3" are not dates.
    '-' and '.' need a year, so "5-6 days" and "10.30" are not dates.
  - A date without a year takes the year that puts it closest to ref, where days in the past
    count double (dates in chats are usually upcoming).
"""
import re
from collections import namedtuple
from datetime import date, datetime, timedelta

from . import config
from .text import fold

Hit = namedtuple("Hit", "start end date kind")

_L = r"(?<![\wऀ-෿])"   # word boundaries that also respect Indic combining marks
_R = r"(?![\wऀ-෿])"


def _w(alts):
    return _L + "(?:" + "|".join(alts) + ")" + _R


# ---------------------------------------------------------------------------- vocabulary
TODAY = ["today", "tonight", "tonite", "tdy", "aaj", "aj", "eod", "this evening",
         "this morning", "this afternoon", "आज", "আজ"]
TOMORROW = ["tomorrow", "tomorow", "tmrw", "tmrrw", "tmr", "tomo", "2moro", "2mrw"]
YESTERDAY = ["yesterday", "yday", "ystrdy"]
KAL = ["kal", "kl", "kaal", "kalke", "kalk", "कल", "কাল", "কালকে"]
PARSO = ["parso", "parson", "parsoo", "parsun", "porshu", "porsu", "porshudin", "परसों", "পরশু"]

PAST_WORDS = set("""
tha thi the thay gaya gayi gai gaye gya gyi gye kiya kia kiye kiyaa hua hui hue huye liya lia
diya dia diye aaya aya aayi ayi aaye dekha dekhi bola boli kaha suna socha bheja bheji pahuncha
yesterday was were went did had came saw met told said
chilo chhilo chilam chhilam gelam gelo gechilo gechhilo korlam korechi korechilo dilam dilo elo
eshechilo holo hoyechilo hoyechhilo bollam bollo khelam
था थी थे गया गई गए किया हुआ हुई ছিল ছিলো গেলাম করলাম
""".split()) - {"the"}        # English "the" would swamp the Hindi "the" (= were)
FUTURE_WORDS = set("""
will shall gonna going i'll we'll you'll he'll she'll they'll it'll
hoga hogi honge dena lena karna aana jana jaana milna bhejna
""".split())
FUTURE_SUFFIX = ("unga", "ungi", "enge", "engi", "egi", "ega", "oge", "ogi", "oga",
                 "ूंगा", "ूँगा", "ूंगी", "ेगा", "ेगी", "ेंगे", "বো", "বে")
BENGALI_FUTURE = re.compile(r"^[a-z]{2,}(?:bo|be|bi)$")      # korbo, debo, pathabo, asbe, hobe
BENGALI_FUTURE_STOP = {"tobe", "abe", "babe", "vibe", "tube", "globe", "maybe"}

WEEKDAYS = {}
for i, names in enumerate([
        "monday somvar somwar sombar",
        "tuesday mangalvar mangalwar mongolbar",
        "wednesday budhvar budhwar budhbar",
        "thursday guruvar guruwar brihaspativar veervar brihoshpotibar",
        "friday shukravar shukrawar shukrobar",
        "saturday shanivar shaniwar shonibar",
        "sunday ravivar raviwar itvaar itwar robibar"]):
    for n in names.split():
        WEEKDAYS[n] = (i, False)
for i, names in enumerate(["mon", "tue tues", "wed", "thu thur thurs", "fri", "sat", "sun"]):
    for n in names.split():
        WEEKDAYS[n] = (i, True)          # abbreviation: needs a cue

MONTHS = {}
for i, names in enumerate([
        "jan january", "feb february", "mar march", "apr april", "may", "jun june",
        "jul july", "aug august", "sep sept september", "oct october", "nov november",
        "dec december"], 1):
    for n in names.split():
        MONTHS[n] = i

_MON = "(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\.?"
_ORD = r"(?:st|nd|rd|th)?"
# A year after a month name must look like one: "2026" or "'26". A bare "10" is a time
# ("15 sep 10 baje") and "1500" an amount.
_YEAR = r"(?:[,\s\-/]*(20\d\d|'\d\d))?"

# ---------------------------------------------------------------------------- patterns
P_DAY_AFTER = re.compile(_w([r"day after (?:tomorrow|tmrw|tmr)"]))
P_DAY_BEFORE = re.compile(_w([r"day before yesterday"]))
P_TODAY = re.compile(_w([re.escape(x) for x in TODAY]))
P_TOMORROW = re.compile(_w(TOMORROW))
P_YESTERDAY = re.compile(_w(YESTERDAY))
P_KAL = re.compile(_w(KAL))
P_PARSO = re.compile(_w(PARSO))
P_IN_DAYS = re.compile(_L + r"(?:(?:in|after|within)\s+(\d{1,2})\s+days?|(\d{1,2})\s+days?\s+later"
                       r"|(\d{1,2})\s+din\s+(?:me|mein|mai|baad|bad))" + _R)
P_NEXT_WEEK = re.compile(_w([r"next\s+(?:week|wk)", r"agle\s+(?:hafte|hapte|week|wk)"]))
P_WEEKEND = re.compile(_L + r"(?:(next|this|coming)\s+)?weekend" + _R)
P_NEXT_MONTH = re.compile(_w([r"next\s+month", r"agle\s+(?:mahine|month)"]))
P_MONTH_END = re.compile(_w([r"end of (?:the )?month", r"month[\s-]end", r"mahine ke end"]))
P_WEEKDAY = re.compile(
    _L + r"(?:(by|on|till|until|before|from|upto|this|next|coming|last|agle|pichhle|is)\s+)?"
    "(" + "|".join(sorted(WEEKDAYS, key=len, reverse=True)) + ")" + _R)
P_DAY_MON = re.compile(_L + r"(\d{1,2})" + _ORD + r"[\s\-/]*(?:of\s+)?" + _MON + _YEAR + r"(?![\w])")
P_MON_DAY = re.compile(_L + _MON + r"[\s\-]*(\d{1,2})(st|nd|rd|th)?(?!\d)" + _YEAR + r"(?![\w])")
P_NUM_YEAR = re.compile(r"(?<![\d/.\-])(\d{1,2})([/.\-])(\d{1,2})\2(\d{4}|\d{2})(?![\d/.\-])")
P_NUM = re.compile(r"(?<![\d/.,:\-])(\d{1,2})/(\d{1,2})(?![\d/])")


# ---------------------------------------------------------------------------- helpers
def _ref_date(ref):
    if isinstance(ref, datetime):
        return (ref.astimezone(config.IST) if ref.tzinfo else ref).date()
    if isinstance(ref, date):
        return ref
    return datetime.fromtimestamp(float(ref), config.IST).date()


def _clause(t, start, end):
    a = max(t.rfind(ch, 0, start) for ch in ".!?;,\n") + 1
    ends = [i for i in (t.find(ch, end) for ch in ".!?;,\n") if i != -1]
    return t[a:min(ends) if ends else len(t)]


def _is_past(clause):
    past = future = 0
    for w in re.findall(r"[\w'ऀ-෿]+", clause):
        if w in PAST_WORDS:
            past += 1
        elif (w in FUTURE_WORDS or w.endswith(FUTURE_SUFFIX)
              or (BENGALI_FUTURE.match(w) and w not in BENGALI_FUTURE_STOP)):
            future += 1
    return past > future


def _monday(d):
    return d - timedelta(days=d.weekday())


def _weekday(ref, wd, mod):
    if mod == "last":
        return ref - timedelta(days=(ref.weekday() - wd) % 7 or 7)
    ahead = (wd - ref.weekday()) % 7
    if mod == "this":
        return ref + timedelta(days=ahead)
    d = ref + timedelta(days=ahead or 7)
    if mod == "next" and _monday(d) == _monday(ref):
        d += timedelta(days=7)
    return d


def _make(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _year(y):
    if y is None:
        return None
    y = int(y.lstrip("'"))
    return y + 2000 if y < 100 else y


def _nearest(ref, m, d):
    best = None
    for y in (ref.year - 1, ref.year, ref.year + 1):
        c = _make(y, m, d)
        if c is None:
            continue
        cost = (ref - c).days * 2 if c < ref else (c - ref).days
        if best is None or cost < best[0]:
            best = (cost, c)
    return best[1] if best else None


def _dated(ref, y, m, d):
    y = _year(y)
    return _make(y, m, d) if y else _nearest(ref, m, d)


# ---------------------------------------------------------------------------- main
def resolve_all(text, ref):
    t = fold(text)
    if not t:
        return []
    r = _ref_date(ref)
    hits = []

    def add(mo, d, kind):
        if d is not None:
            hits.append(Hit(mo.start(), mo.end(), d, kind))

    for mo in P_DAY_AFTER.finditer(t):
        add(mo, r + timedelta(days=2), "relative")
    for mo in P_DAY_BEFORE.finditer(t):
        add(mo, r - timedelta(days=2), "relative")
    for mo in P_TODAY.finditer(t):
        add(mo, r, "relative")
    for mo in P_TOMORROW.finditer(t):
        add(mo, r + timedelta(days=1), "relative")
    for mo in P_YESTERDAY.finditer(t):
        add(mo, r - timedelta(days=1), "relative")
    for pat, n in ((P_KAL, 1), (P_PARSO, 2)):
        for mo in pat.finditer(t):
            sign = -1 if _is_past(_clause(t, mo.start(), mo.end())) else 1
            add(mo, r + timedelta(days=sign * n), "relative")
    for mo in P_IN_DAYS.finditer(t):
        n = int(next(g for g in mo.groups() if g))
        add(mo, r + timedelta(days=n), "relative")
    for mo in P_NEXT_WEEK.finditer(t):
        add(mo, _monday(r) + timedelta(days=7), "week")
    for mo in P_WEEKEND.finditer(t):
        if r.weekday() >= 5 and mo.group(1) != "next":
            add(mo, r, "week")
        else:
            sat = r + timedelta(days=(5 - r.weekday()) % 7)
            add(mo, sat + timedelta(days=7) if mo.group(1) == "next" else sat, "week")
    for mo in P_NEXT_MONTH.finditer(t):
        add(mo, date(r.year + (r.month == 12), r.month % 12 + 1, 1), "month")
    for mo in P_MONTH_END.finditer(t):
        nxt = date(r.year + (r.month == 12), r.month % 12 + 1, 1)
        add(mo, nxt - timedelta(days=1), "month")
    for mo in P_WEEKDAY.finditer(t):
        cue, name = mo.group(1), mo.group(2)
        wd, abbrev = WEEKDAYS[name]
        if abbrev and not cue:
            continue
        mod = {"next": "next", "agle": "next", "this": "this", "coming": "this", "is": "this",
               "last": "last", "pichhle": "last"}.get(cue, "plain")
        add(mo, _weekday(r, wd, mod), "weekday")
    for mo in P_DAY_MON.finditer(t):
        add(mo, _dated(r, mo.group(3), MONTHS[mo.group(2)], int(mo.group(1))), "date")
    for mo in P_MON_DAY.finditer(t):
        if mo.group(1) == "may" and not mo.group(3):
            continue                     # "may 5 people come"
        add(mo, _dated(r, mo.group(4), MONTHS[mo.group(1)], int(mo.group(2))), "date")
    for mo in P_NUM_YEAR.finditer(t):
        add(mo, _dated(r, mo.group(4), int(mo.group(3)), int(mo.group(1))), "date")
    for mo in P_NUM.finditer(t):
        d, m = int(mo.group(1)), int(mo.group(2))
        if len(mo.group(2)) == 2 or d > 12:
            add(mo, _dated(r, None, m, d), "date")

    # Keep the longest of overlapping hits, then report in text order.
    hits.sort(key=lambda h: (h.start, -(h.end - h.start)))
    out = []
    for h in hits:
        if out and h.start < out[-1].end:
            continue
        out.append(h)
    return out


def resolve(text, ref):
    hits = resolve_all(text, ref)
    return hits[0].date if hits else None
