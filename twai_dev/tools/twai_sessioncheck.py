"""twai_sessioncheck.py - IV2: runs the invariant checker (twai_invcheck, IV1) over a real game test session.

Usage: python twai_dev\\tools\\twai_sessioncheck.py [session folder]   (default: newest folder in twai_dev\\sessions)

A tool, not runtime code. Reads twai_trace_log.txt (one line per own unit every 5 s) and twai_general_log.txt line by
line (streaming) and prints a short report (at most 40 lines): per invariant the count or "no data", and examples.
What the logs give:
  trace log    pos, men, routing, task, withdrawn (task starts with "Withdraw"), general (group name "general")
  general log  ARB0 lines (I1, counted as the meter wrote them), "Battle state <LEVEL>" / "Battle hopeless" (verdict),
               "Withdraw: <id> leaves the battlefield" (I12, the unit is the general when the trace names it so),
               "GW2 WARNING: no way to save the general <id>" (I12, GW2: counted apart as "general lost to the AI
               (last resort)", the leave right after it is no violation)
Everything the logs do not carry (melee, enemy facing, targets, posture ...) stays "no data". twai_log.txt and
twai_state.txt are not read.
"""
import bisect
import os
import re
import sys

import twai_invcheck as IC

HERE = os.path.dirname(os.path.abspath(__file__))
SESSIONS = os.path.join(os.path.dirname(HERE), "sessions")
if not os.path.isdir(SESSIONS) and os.path.isdir(os.path.join(os.path.dirname(HERE), "sitzungen")):  # EN1: old folder name
    SESSIONS = os.path.join(os.path.dirname(HERE), "sitzungen")
MAX_LINES = 40

TRACE_RE = re.compile(r"^(\d\d):(\d\d):(\d\d) t=(\d+) (\S+) (\S+) \((-?\d+),(-?\d+)\) .*?men=(\d+)(.*?)\| task: (.*?) \| doing: ")
GEN_RE = re.compile(r"^(\d\d):(\d\d):(\d\d) (.*)$")
OWNERS_RE = re.compile(r"^ARB0: (\S+) (\d+) owners in \d+ s: (.*)$")
PING_RE = re.compile(r"^ARB0: (\S+) ping-pong (.*)$")
STATE_RE = re.compile(r"^Battle state (\w+)")
LEAVES_RE = re.compile(r"^Withdraw: (\S+) leaves the battlefield(.*)$")
LAST_RE = re.compile(r"^GW2 WARNING: no way to save the general (\S+)")


def newest_session():
    if not os.path.isdir(SESSIONS):
        return None
    dirs = sorted(d for d in os.listdir(SESSIONS) if os.path.isdir(os.path.join(SESSIONS, d)))
    return os.path.join(SESSIONS, dirs[-1]) if dirs else None


def _sec(h, m, s):
    return int(h) * 3600 + int(m) * 60 + int(s)


def read_trace(path):
    """-> ({t: {uid: unit}}, [(clock_sec, t)] sorted, general ids)"""
    ticks, clock, gens = {}, [], set()
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = TRACE_RE.match(line)
            if not m:
                continue
            h, mi, s, t, uid, name, x, z, men, flags, task = m.groups()
            t = int(t)
            if not clock or clock[-1][1] != t:
                clock.append((_sec(h, mi, s), t))
            if name == "general":
                gens.add(uid)
            ticks.setdefault(t, {})[uid] = {
                "pos": (int(x), int(z)), "men": int(men), "routing": "ROUTING" in flags,
                "general": name == "general", "withdrawn": task.lower().startswith("withdraw")}
    clock.sort()
    return ticks, clock, gens


def read_general(path):
    """-> list of events (clock_sec, kind, data)"""
    ev = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = GEN_RE.match(line)
            if not m:
                continue
            sec, text = _sec(*m.groups()[:3]), m.group(4)
            if text.startswith("ARB0"):
                mo, mp = OWNERS_RE.match(text), PING_RE.match(text)
                if mo:
                    ev.append((sec, "arb", {"kind": "owners", "unit": mo.group(1), "text": "%s owners: %s (%02d:%02d:%02d)" % (
                        mo.group(2), mo.group(3), sec // 3600, sec // 60 % 60, sec % 60)}))
                elif mp:
                    ev.append((sec, "arb", {"kind": "pingpong", "unit": mp.group(1), "text": "%s (%02d:%02d:%02d)" % (
                        mp.group(2), sec // 3600, sec // 60 % 60, sec % 60)}))
                else:
                    ev.append((sec, "arbseen", None))
                continue
            ms = STATE_RE.match(text)
            if ms:
                ev.append((sec, "verdict", ms.group(1).lower()))
            elif text.startswith("Battle hopeless"):
                ev.append((sec, "verdict", "lost"))
            mw = LAST_RE.match(text)
            if mw:
                ev.append((sec, "last", {"unit": mw.group(1)}))
            ml = LEAVES_RE.match(text)
            if ml:
                ev.append((sec, "leaves", {"unit": ml.group(1), "hopeless": "hopeless" in ml.group(2)}))
            for tag in ("GE", "GW"):
                if re.match(r"^%s\d*[a-z]*:" % tag, text):
                    ev.append((sec, "info", tag))
    return ev


def build_timeline(folder):
    """-> (Timeline, info dict). Missing logs give an empty source, which the checker reports as no data."""
    info = {"trace": False, "general": False, "units": 0, "GE": 0, "GW": 0, "verdicts": 0, "leaves": 0, "arb": 0,
            "last": 0}
    tp, gp = os.path.join(folder, "twai_trace_log.txt"), os.path.join(folder, "twai_general_log.txt")
    ticks, clock, gens = {}, [], set()
    if os.path.isfile(tp):
        ticks, clock, gens = read_trace(tp)
        info["trace"] = True
        info["units"] = len({u for d in ticks.values() for u in d})
    events = []
    if os.path.isfile(gp):
        events = read_general(gp)
        info["general"] = True
    ckeys = [c for c, _ in clock]

    def to_t(sec):
        if not clock:
            return float(sec)
        i = bisect.bisect_right(ckeys, sec) - 1
        return clock[max(i, 0)][1]      # snaps to the trace tick at or before the event

    tl = IC.Timeline()
    if not ticks and events:
        for t in sorted({to_t(s) for s, _, _ in events}):
            ticks[t] = {}
    arb = {t: [] for t in ticks}
    verdicts, leaves = [], {}
    for sec, kind, data in events:
        t = to_t(sec)
        if kind == "arb":
            arb.setdefault(t, []).append(data)
            info["arb"] += 1
        elif kind == "verdict":
            verdicts.append((t, data))
            info["verdicts"] += 1
        elif kind == "leaves":
            leaves.setdefault(t, []).append(data)
            info["leaves"] += 1
        elif kind == "last":            # GW2 WARNING: he leaves as the last resort
            leaves.setdefault(t, []).append(dict(data, last=True))
            info["last"] += 1
        elif kind == "info":
            info[data] += 1
    verdicts.sort(key=lambda v: v[0])
    vi, level = 0, None
    for t in sorted(ticks):
        while vi < len(verdicts) and verdicts[vi][0] <= t:
            level = verdicts[vi][1]
            vi += 1
        units = ticks[t]
        for lv in leaves.get(t, []):
            u = units.setdefault(lv["unit"], {})
            u["leaves"] = True
            if lv.get("last"):
                u["last_resort"] = True
            u["general"] = u.get("general") or lv["unit"] in gens or (not gens and lv["unit"] == "A1.1")
        extra = {}
        if arb.get(t):
            extra["arb_events"] = arb[t]
        if level:
            extra["verdict"] = level
        tl.tick(t, units=units, **extra)
    if any(k == "arbseen" for _, k, _ in events) or info["arb"]:
        tl.declare("arb_events")
    if info["general"]:
        tl.declare("leaves")        # the Withdraw lines are logged, an empty list is a real zero
    return tl, info


def report_lines(folder):
    tl, info = build_timeline(folder)
    res = IC.run(tl)
    head = ["Session %s: %d ticks, %d units; logs: trace %s, general %s; %d verdict lines, %d ARB0 events, "
            "%d GE, %d GW lines, %d GW2 WARNING" % (os.path.basename(os.path.normpath(folder)), len(tl.ticks),
                                                    info["units"], "yes" if info["trace"] else "MISSING",
                                                    "yes" if info["general"] else "MISSING", info["verdicts"],
                                                    info["arb"], info["GE"], info["GW"], info["last"])]
    rows = [IC.row(r) for r in res.values()]
    tail = ["Failed (active): %s" % (", ".join(IC.failed(res)) or "none") + "; pending (I9 to I11) never fail"]
    out = head + rows + tail
    # examples round-robin while the 40-line budget allows
    budget = MAX_LINES - len(out)
    ex = {inv: r.examples(3) for inv, r in res.items() if r.hits}
    shown = {inv: [] for inv in ex}
    for rnd in range(3):
        for inv in ex:
            if budget > 0 and rnd < len(ex[inv]):
                shown[inv].append(ex[inv][rnd])
                budget -= 1
    final = list(head)
    for r, inv in zip(rows, res):
        final.append(r)
        final.extend("    " + e for e in shown.get(inv, []))
    return final + tail


def main(argv):
    folder = argv[1] if len(argv) > 1 else newest_session()
    if not folder or not os.path.isdir(folder):
        print("twai_sessioncheck: no session folder (%s)" % (folder,))
        return 2
    for line in report_lines(folder):
        print(line[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
