"""twai_gamespeed.py - SPD1 (owner 22.11.): TWAI works at every battle speed (pause, slow, normal, fast, very fast).

What a tick is: the Lua bridge (twai_battle4f.lua) runs bm:register_repeating_timer("twai_bridge_tick", 1000). The
battle manager timer counts battle (game) time, so one tick = 1 s of game time. Fast-forward fires it more often per
real second, a pause stops it (no new state, the same tick stays in twai_state.txt).

How Python steps: twai_general2.main sleeps 1.0 s of real time, reads the state and skips it when the tick did not
change (X.BattleWatch "old_tick"). So Python steps at most once per tick and at most once per real second plus its
own run time. Slow motion: 1 tick per step. Fast-forward: several ticks per step (session 20261122_194728 battle 3:
30 ticks in 7 to 13 s, about 4 to 5 ticks per step). Pause: no step at all.

Rules written as "seen within 2 ticks" or "a contact gap longer than 3 s" meant "the last one or two Python steps" at
1 tick per step. With 4 ticks per step they never see the previous step and restart every step. This module measures
the ticks of the recent Python steps (Tactician.step hook, update) and gives:
- window(tac, n, now): the ticks spanned by the last n Python steps, at least n (n at 1 tick per step, so the old
  behaviour is unchanged at normal speed and in tests that step one tick at a time).
- dt(tac, now): game seconds since the previous Python step (at least 1), for per-step distances and counters.
- repeated(tac): the last step came on the same tick again (a double step; the game loop never does it).
A jump of more than SPD1_MAX_STEP ticks between two steps (a stall, a new scene in a test) restarts the history.
Sites without the tactician (executor modules) pass tac None and get the history of the last tactician step when
that step is `now` (the executor runs right after Tactician.step). Never raises: on any error the plain n (or 1) comes back. Switch SPD1_ON.

SPD2 (owner 22.11., Lua go): pause or battle end. The bridge (cap end) writes the line end=1 into a final state when the
game's phase event "Complete" comes. twai_general2.main calls battle_end(st) on every parsed state: it remembers whether
the bridge has the cap and returns the end value when the battle is over (the commander closes at once, no 300 s wait).
paused(): the last state came from a bridge with the cap and had no end line, so a stale state is a pause (no E202, the
commander waits). Without the cap (old pack) or with SPD2_ON off: the SPD1 behaviour. Switch SPD2_ON.

SPD3 (owner 22.11.): the start plan hold counts game seconds. twai_general2.Commander.hold_s held the army SP.WAIT_S
(25) REAL seconds; at 4x that is about 100 game seconds of a standing army. hold_in_time(cmd, st, limit) counts the
ticks since the first hold step instead (same limit value, so normal speed is unchanged, 4x waits 25 game s, a pause
runs no ticks so the hold does not run out). Real-time timers of the Claude call (answer timeout, map wait) are not
touched, they guard the Claude process, not the army. Switch SPD3_ON off: the old real-time rule.
"""
import math
import time

SPD1_ON = True
SPD1_HIST_N = 8          # remembered Python step ticks
SPD1_MAX_STEP = 20       # a tick jump above this between two steps is no game speed (stall, test scene): history restarts
SPD2_ON = True
SPD3_ON = True
SPD2_CAP = "end"         # cap token of a bridge that writes end=1 when the battle is over

_LAST = {"ticks": []}    # the history of the last updated tactician (for sites without tac)
_BRIDGE = {"cap": False, "end": None}   # SPD2: what the last parsed state said (a stale file is that same state)


def battle_end(st):
    """SPD2: called with every parsed state. Remembers the cap and the end line; returns the end value ("1",
    "1,victory", ...) when a bridge with the cap end says the battle is over, else None (also with SPD2_ON off)."""
    try:
        cap = SPD2_CAP in (st.get("caps") or ())
        end = st.get("end") if cap else None
        end = end if end and str(end).split(",")[0].strip() == "1" else None
        _BRIDGE.update(cap=cap, end=end)
        return end if SPD2_ON else None
    except Exception:  # noqa
        return None


def paused():
    """SPD2: True when the last parsed state came from a bridge with the cap end and had no end line: a stale state
    is then a pause, not the end of the battle."""
    try:
        return bool(SPD2_ON and _BRIDGE["cap"] and not _BRIDGE["end"])
    except Exception:  # noqa
        return False


def reset_bridge():
    """SPD2: forget the last state (tests)."""
    _BRIDGE.update(cap=False, end=None)


def _mem(tac):
    m = tac.__dict__.get("_spd1")
    if m is None:
        m = tac.__dict__["_spd1"] = {"ticks": [], "same": 0}
    return m


def update(tac, st):
    """Tactician.step hook: remember the tick of this Python step. Same tick again: counted, nothing measured."""
    global _LAST
    try:
        now = st.get("tick")
        if now is None:
            return
        m = _mem(tac)
        h = m["ticks"]
        if h and now == h[-1]:
            m["same"] += 1
            _LAST = m
            return
        if h and (now < h[-1] or now - h[-1] > SPD1_MAX_STEP):
            del h[:]
        h.append(now)
        if len(h) > SPD1_HIST_N:
            del h[:len(h) - SPD1_HIST_N]
        m["same"] = 0
        _LAST = m
    except Exception:  # noqa
        pass


def _ticks(tac, now):
    """The step ticks to measure with; [] when unknown. Without tac: the last tactician's ticks, only when its last
    step is this very tick (the executor runs right after Tactician.step)."""
    if tac is not None:
        return (tac.__dict__.get("_spd1") or {}).get("ticks") or []
    h = _LAST.get("ticks") or []
    return h if h and now is not None and now == h[-1] else []


def window(tac, n, now=None):
    """Ticks spanned by the last n Python steps, at least n. A rule written for n ticks at 1 tick per step."""
    if not SPD1_ON:
        return n
    try:
        h = _ticks(tac, now)
        if len(h) < 2:
            return n
        k = max(1, int(math.ceil(n)))
        if len(h) > k:
            span = h[-1] - h[-1 - k]
        else:
            span = (h[-1] - h[0]) * k / float(len(h) - 1)
        return max(n, span)
    except Exception:  # noqa
        return n


def dt(tac, now=None):
    """Game seconds since the previous Python step (at least 1; 1 without history or with the switch off)."""
    if not SPD1_ON:
        return 1
    try:
        h = _ticks(tac, now)
        return max(1, h[-1] - h[-2]) if len(h) >= 2 else 1
    except Exception:  # noqa
        return 1


def repeated(tac):
    """True when the last tactician step came on the same tick as the one before (pause-like double step)."""
    try:
        return bool(SPD1_ON and (tac.__dict__.get("_spd1") or {}).get("same"))
    except Exception:  # noqa
        return False


def hold_in_time(cmd, st, limit):
    """SPD3: True while the start plan hold is within `limit` seconds: game seconds (ticks since the first hold step)
    with SPD3_ON, else real seconds since cmd.sp_t0 (the old rule). Never raises (falls back to the real clock)."""
    try:
        if SPD3_ON and st.get("tick") is not None:
            m = cmd.__dict__.setdefault("_spd3", {})
            if "tick0" not in m:
                m["tick0"], m["real0"] = st["tick"], time.time()
            m["tick"] = st["tick"]
            if st["tick"] < m["tick0"]:   # a tick going back: a new scene, restart the count
                m["tick0"] = st["tick"]
            return st["tick"] - m["tick0"] < limit
    except Exception:  # noqa
        pass
    return time.time() - cmd.sp_t0 < limit


def hold_log(cmd, st):
    """SPD3: log once when the start hold ends: game seconds and real seconds it lasted. Never raises."""
    try:
        m = (cmd.__dict__.get("_spd3") or {})
        if not SPD3_ON or "tick0" not in m or m.get("said"):
            return
        m["said"] = True
        cmd.log("SPD3: start hold ends after %d game s (%.0f real s)" % (
            (st.get("tick") if st.get("tick") is not None else m["tick"]) - m["tick0"], time.time() - m["real0"]))
    except Exception:  # noqa
        pass
