"""Every threshold in one place (plan 3.1), so a live correction is a one-line change."""
from datetime import timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))   # not datetime.UTC-style APIs: Python 3.9

# --- turns (plan 4.0) ---------------------------------------------------------
# Consecutive messages from one sender merge when each is at most TURN_GAP_S after the previous
# one and the turn spans at most TURN_MAX_SPAN_S. Dev: 1257 of 2182 same-sender pairs are
# <= 60 s apart, 1393 <= 180 s, 1461 <= 300 s, so 180 s catches the "Pls" + "pay 1200" bursts.
TURN_GAP_S = 180
TURN_MAX_SPAN_S = 600

# --- @handle resolution (coldstart/handles.py) --------------------------------
HANDLE_REPLY_WINDOW_S = 600   # someone speaking this soon after being @-mentioned counts as a reply
HANDLE_REPLY_FIRST_K = 2      # only the first K distinct speakers after a mention get reply credit
HANDLE_REPLY_WEIGHT = 0.5     # a reply is worth half a chat of coverage
HANDLE_SELF_PENALTY = 1.0     # people rarely @ themselves: each self-mention costs this much
HANDLE_MIN_MARGIN = 1.0       # the winner must beat the runner-up by this, otherwise unresolved
HANDLE_MIN_MENTIONS = 2       # one mention is never enough evidence
