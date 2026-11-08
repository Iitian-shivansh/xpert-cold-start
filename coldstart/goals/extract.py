"""Goals (plan 4.6): rule candidates -> deterministic clusters -> ONE LLM request -> checked goals.

    goals, report = run(corpus, client=None, start=None)     # output-shaped goals, plus counts for the log

The prompt is coldstart/prompts/goals_extract.md; its few-shot example is invented (neither dev nor the public
Meera example, so the Meera check stays a real test). What is checked here, so a goal never points at something
the model wasn't shown:
  - evidence ids must be lines we showed; others are dropped, and a goal left without evidence is dropped. The
    cluster keys the model names are bookkeeping only: it sometimes names the wrong one for the right ids
    (goals-v1 on dev: a finances goal under a travel key with three finances lines), so an id shown in another
    cluster is kept and counted (evidence_other_cluster), not used to drop the goal;
  - area must be one of the schema's; type and horizon default to milestone / 3mo when invalid;
  - a goal whose evidence overlaps an earlier (more confident) goal's is a duplicate and is dropped;
  - goals the model says are the seed goal are not output (config.GOAL_INCLUDE_SEED, D13).
Then at most GOAL_MAX_GOALS, ranked by confidence and evidence breadth (distinct days).
No LLM, a failed call, the deadline, or garbage (goals came back but none passed the checks): the top
GOAL_FALLBACK_MAX clusters that have an area become goals by rule (fallback_goals, D15), with their best-ranked
shown lines as evidence.

CLI: python -m coldstart.goals.extract data/dev --dry-run [--dump]   (sizes / the full prompt into debug/)
"""
import argparse
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from .. import config, text
from ..llm_client import Client, DeadlineReached, StopCalls
from ..loops.chunks import est_tokens
from ..loops.extract import load_prompt
from . import candidates as cand_mod
from . import clusters as cl_mod

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "goals_extract.md"
AREAS = ("self", "spouse", "kids", "parents", "work", "friends", "experiences", "finances", "health", "home")
TYPES = ("habit", "milestone", "experience")
HORIZONS = ("3mo", "1yr", "3yr", "5yr")
_ID = re.compile(r"[A-Za-z]*\d+")
_KEY = re.compile(r"K\d+", re.I)


def _log(msg):
    print("goals: " + msg, file=sys.stderr)


# --------------------------------------------------------------------------- prompt
def chat_label(c, chat_id):
    ch = c.chats.get(chat_id)
    name = ch.name_clean if ch else ""
    if ch and ch.is_group and len(ch.participants) > 2:
        return '"%s" (group)' % (name or chat_id)
    if not name:
        others = sorted({m.sender_name for m in c.by_chat.get(chat_id, []) if not m.is_me and m.sender_name})
        name = others[0] if others else chat_id
    return '"1:1 with %s"' % text.clean(name)


def _sender(m):
    return "ME" if m.is_me else (text.clean(m.sender_name) or m.sender_id)


def render(c, clusters):
    blocks = []
    for k in clusters:
        head = "=== %s · hint: %s · %d days · %d messages, %d shown" % (
            k.key, k.area or "-", len(k.days), len(k.members), len(k.shown))
        chats = "chats: " + "; ".join("%s %s" % (cid, chat_label(c, cid)) for cid in k.chats)
        lines = []
        for x in k.shown:
            m = x.msg
            body = " ".join(m.text.split())
            if len(body) > config.GOAL_LINE_MAX_CHARS:
                body = body[:config.GOAL_LINE_MAX_CHARS - 1] + "…"
            lines.append("%s | %s | %s | %s: %s" % (m.id, m.dt.strftime("%d %b"), m.chat_id, _sender(m), body))
        blocks.append("\n".join([head, chats] + lines))
    return "\n\n".join(blocks)


def known_goals(seed):
    gs = [g for g in (seed or {}).get("goals", []) or [] if isinstance(g, dict) and g.get("title")]
    return "; ".join('"%s" (%s)' % (g["title"], g.get("area", "?")) for g in gs) or "none"


def end_label(c):
    return datetime.fromtimestamp(c.now_ts, config.IST).strftime("%a %d %b %Y, %H:%M")


def messages_for(prompt, c, clusters):
    user = (prompt["user"].replace("{end}", end_label(c)).replace("{known}", known_goals(c.seed))
            .replace("{clusters}", render(c, clusters)))
    return [
        {"role": "system", "content": prompt["system"]},
        {"role": "user", "content": prompt["example_input"]},
        {"role": "assistant", "content": prompt["example_output"]},
        {"role": "user", "content": user},
    ]


# --------------------------------------------------------------------------- reply
def parse_reply(content):
    """The goals list from a reply. Tolerates code fences and text around the JSON; ValueError if unusable."""
    s = (content or "").strip()
    if not s:
        raise ValueError("empty reply")
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", s)
    try:
        d = json.loads(s)
    except ValueError:
        i, j = s.find("{"), s.rfind("}")
        if i < 0 or j <= i:
            raise ValueError("no JSON object")
        d = json.loads(s[i:j + 1])
    if isinstance(d, list):
        return [x for x in d if isinstance(x, dict)]
    if isinstance(d, dict) and isinstance(d.get("goals"), list):
        return [x for x in d["goals"] if isinstance(x, dict)]
    raise ValueError("no 'goals' list")


def _conf(v):
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.5


def _seed_like(g, seed):
    """The model returned a known goal anyway: same area and most of its title words."""
    tw = set(re.findall(r"[^\W_]{3,}", text.fold(g["title"])))
    for s in (seed or {}).get("goals", []) or []:
        sw = set(re.findall(r"[^\W_]{3,}", text.fold(str(s.get("title", "")))))
        if sw and s.get("area") == g["area"] and len(tw & sw) >= max(2, 0.5 * len(sw)):
            return True
    return False


def verify(c, raw, clusters, stats):
    """Raw model goals -> checked output goals (with a private _rank), best first, at most GOAL_MAX_GOALS."""
    by_key = {k.key: k for k in clusters}
    shown_in = {i: k.key for k in clusters for i in k.shown_ids}
    kept = []
    for r in raw:
        stats["raw"] += 1
        keys = r.get("clusters")
        keys = keys if isinstance(keys, list) else [keys]
        keys = [k.group(0).upper() for k in (_KEY.search(str(x or "")) for x in keys) if k]
        keys = {k for k in keys if k in by_key}
        ev = []
        for v in r.get("evidence") if isinstance(r.get("evidence"), list) else []:
            m = _ID.search(str(v or "").strip())
            i = m.group(0) if m else None
            if i in shown_in and i in c.by_id and i not in ev:
                ev.append(i)
                if shown_in[i] not in keys:
                    stats["evidence_other_cluster"] += 1
            elif i:
                stats["evidence_removed"] += 1
        if not ev:
            stats["dropped_no_evidence"] += 1
            continue
        area = str(r.get("area") or "").strip().lower()
        if area not in AREAS:
            stats["dropped_bad_area"] += 1
            continue
        title = " ".join(str(r.get("title") or "").split())[:120]
        if not title:
            stats["dropped_no_title"] += 1
            continue
        conf = _conf(r.get("confidence"))
        if config.GOAL_MIN_CONF is not None and conf < config.GOAL_MIN_CONF:
            stats["dropped_low_conf"] += 1
            continue
        g = {"title": title, "area": area,
             "type": r.get("type") if r.get("type") in TYPES else "milestone",
             "horizon": r.get("horizon") if r.get("horizon") in HORIZONS else "3mo",
             "evidence": ev[:config.GOAL_EVIDENCE_MAX]}
        if not config.GOAL_INCLUDE_SEED and _seed_like(g, c.seed):
            stats["dropped_seed"] += 1
            continue
        days = len({c.by_id[i].dt.date() for i in g["evidence"]})
        g["_rank"] = (conf, days, len(g["evidence"]))
        kept.append(g)
    kept.sort(key=lambda g: (-g["_rank"][0], -g["_rank"][1], -g["_rank"][2], g["evidence"][0]))
    out, used = [], set()
    for g in kept:
        if used & set(g["evidence"]):
            stats["dropped_duplicate"] += 1
            continue
        used |= set(g["evidence"])
        out.append(g)
    if len(out) > config.GOAL_MAX_GOALS:
        stats["dropped_over_cap"] += len(out) - config.GOAL_MAX_GOALS
        out = out[:config.GOAL_MAX_GOALS]
    return out


def fallback_goals(c, clusters, n=None):
    """Goals from the rules alone: the best-ranked clusters with an area, best lines as evidence. Deterministic."""
    from collections import Counter
    n = config.GOAL_FALLBACK_MAX if n is None else n
    out = []
    for k in clusters:
        if len(out) >= n:
            break
        if not k.area:
            continue
        ranked = sorted(k.shown, key=lambda x: (-x.rank(k.area), x.msg.ts, x.id))
        ev = [x.id for x in ranked][:config.GOAL_EVIDENCE_MAX]
        if not ev:
            continue
        words = Counter(w for x in k.members for w in x.recurring)
        top = [w for w, _ in sorted(words.items(), key=lambda t: (-t[1], t[0]))[:3]]
        title = "Ongoing %s effort%s" % (k.area, (": " + ", ".join(top)) if top else "")
        out.append({"title": title[:120], "area": k.area, "type": "milestone", "horizon": "3mo", "evidence": ev})
    return out


def to_output(g):
    return {k: g[k] for k in ("title", "area", "type", "horizon", "evidence")}


# --------------------------------------------------------------------------- run
def plan(c):
    """(candidates, clusters sent) without calling anything."""
    cands, idf = cand_mod.find(c)
    return cands, cl_mod.build(c, cands, idf)


STAT_KEYS = ("raw", "evidence_other_cluster", "dropped_no_evidence", "evidence_removed", "dropped_bad_area",
             "dropped_no_title", "dropped_low_conf", "dropped_seed", "dropped_duplicate", "dropped_over_cap")


def run(c, client=None, start=None):
    """Goals for the output and a report dict. Never raises for a failed call (returns no goals)."""
    t0 = time.time()
    report = {"prompt_version": None, "candidates": 0, "clusters": 0, "lines": 0, "goals": 0, "ok": False,
              "fallback": None}
    if not c.messages:
        return [], report
    prompt = load_prompt(PROMPT_PATH)
    report["prompt_version"] = prompt["version"]
    cands, clusters = plan(c)
    report.update(candidates=len(cands), clusters=len(clusters), lines=sum(len(k.shown) for k in clusters))
    if not clusters:
        return [], report
    msgs = messages_for(prompt, c, clusters)
    report["est_tokens"] = sum(est_tokens(m["content"]) for m in msgs)

    def fall(why):
        goals = fallback_goals(c, clusters)
        report.update(fallback=why, goals=len(goals), seconds=round(time.time() - t0, 1))
        _log("%s: %d goals from the rules instead" % (why, len(goals)))
        return goals, report

    if client is None:
        client = Client.from_env(start=start)
    if client is None:
        return fall("no LLM")
    try:
        res = client.chat(msgs, max_tokens=config.GOAL_MAX_TOKENS, check=parse_reply,
                          tag="goals/%s" % prompt["version"])
    except (DeadlineReached, StopCalls) as e:
        return fall("not called (%s)" % e)
    except Exception as e:                 # LLMError and anything unexpected: rule goals, rule stages untouched
        return fall("call failed (%s)" % e)
    if res.finish_reason == "length":
        _log("hit max_tokens: the reply may be cut short")
    stats = {k: 0 for k in STAT_KEYS}
    goals = verify(c, res.parsed, clusters, stats)
    report.update(stats)
    report.update(ok=True, goals=len(goals), cached=res.cached, seconds=round(time.time() - t0, 1))
    if stats["raw"] and not goals:
        return fall("garbage reply (%d goals, none passed the checks)" % stats["raw"])
    return [to_output(g) for g in goals], report


def format_report(r):
    s = ("prompt %s: %d candidates -> %d clusters, %d lines, ~%d est. prompt tokens; %s"
         % (r.get("prompt_version"), r.get("candidates", 0), r.get("clusters", 0), r.get("lines", 0),
            r.get("est_tokens", 0), "1 request%s" % (" (cache)" if r.get("cached") else "") if r.get("ok") else "no reply"))
    if "raw" in r:
        s += ("\n%d from the model -> %d kept; dropped: no evidence %d, bad area %d, no title %d, low conf %d, "
              "seed %d, duplicate %d, over cap %d; evidence ids removed (never shown) %d, kept from a cluster the "
              "goal didn't name %d"
              % (r["raw"], r["goals"], r["dropped_no_evidence"], r["dropped_bad_area"], r["dropped_no_title"],
                 r["dropped_low_conf"], r["dropped_seed"], r["dropped_duplicate"], r["dropped_over_cap"],
                 r["evidence_removed"], r["evidence_other_cluster"]))
    if r.get("fallback"):
        s += "\nfallback (%s): %d goals from the top clusters" % (r["fallback"], r.get("goals", 0))
    return s


# --------------------------------------------------------------------------- CLI
def main(argv=None):
    from ..corpus import build_corpus
    from ..io import load_input

    ap = argparse.ArgumentParser(description="Goal extraction: dry-run sizes, dump the prompt, or run it.")
    ap.add_argument("input_dir")
    ap.add_argument("--dry-run", action="store_true", help="cluster sizes and prompt size only; no call")
    ap.add_argument("--dump", action="store_true", help="write the full prompt to debug/ (gitignored)")
    args = ap.parse_args(argv)
    c = build_corpus(*load_input(args.input_dir))
    prompt = load_prompt(PROMPT_PATH)
    cands, clusters = plan(c)
    msgs = messages_for(prompt, c, clusters)
    print("prompt %s: %d candidates -> %d clusters, %d lines; est. prompt tokens %d" % (
        prompt["version"], len(cands), len(clusters), sum(len(k.shown) for k in clusters),
        sum(est_tokens(m["content"]) for m in msgs)))
    for row in cl_mod.summary(clusters):
        print("  %(key)s %(area)-11s members %(members)3d shown %(shown)2d days %(days)2d score %(score)5.1f" % dict(
            row, area=row["area"] or "-") + "  " + ",".join(row["chats"][:4]))
    if args.dump:
        out = Path("debug") / ("goals-%s.txt" % prompt["version"])
        out.parent.mkdir(exist_ok=True)
        out.write_text("\n\n".join("##### %s\n%s" % (m["role"], m["content"]) for m in msgs), encoding="utf-8")
        print("wrote", out)
    if args.dry_run or args.dump:
        return 0
    goals, rep = run(c)
    print(format_report(rep))
    print("%d goals" % len(goals))
    return 0


if __name__ == "__main__":
    sys.exit(main())
