"""The loop window (plan 4.5 a).

The hidden key scores loops only from `loops_scored_from`, which the organisers fixed (FAQ, 4 Nov) as
midnight IST at the start of the day LOOP_SCORED_DAYS (14) days before the data ends. The code never
sees that value, so it is computed here from the last message:

    scored_from(now_ts)   = 00:00 IST of (IST date of now_ts - days)
    window_start(now_ts)  = scored_from - LOOP_WINDOW_MARGIN_DAYS days

Loops are extracted only from sources at or after window_start. The margin day costs a little and
guards against an off-by-one in how "the day the data ends" is read. Earlier messages are context only.
eval/window_sim.py uses scored_from() too (with 7 days on dev), so the dev view matches hidden scoring.
"""
from datetime import datetime, time, timedelta

from .. import config


def scored_from(now_ts, days=None):
    """Unix seconds of 00:00 IST on (IST date of now_ts) minus `days` days."""
    days = config.LOOP_SCORED_DAYS if days is None else days
    day = datetime.fromtimestamp(int(now_ts), config.IST).date() - timedelta(days=days)
    return int(datetime.combine(day, time(0), config.IST).timestamp())


def window_start(now_ts, days=None, margin_days=None):
    margin = config.LOOP_WINDOW_MARGIN_DAYS if margin_days is None else margin_days
    return scored_from(now_ts, days) - int(round(margin * 86400))
