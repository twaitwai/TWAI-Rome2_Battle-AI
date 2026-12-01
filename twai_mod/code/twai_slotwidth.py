"""twai_slotwidth.py - WS1 (game test 20261130_000308, battle 2): the phalanx wall slots use the DP1 order width.

Why: W2a battle 2 (ticks 78 to 191): A1.3, A1.2 and A1.6 stood "on slot" with their centres 14 to 15 m apart, they
needed 25 to 26 m. Claude's plan 1 came while the bridge still reported 12 and 13 m widths, so the executor put the
slots 14.5 m apart (bridge width + 2 m gap). DP1 then ordered the units 28, 22 and 21 m wide (twai_depth) and they
widened onto each other. The slots were never computed again (the plan signature has no widths), and a slot that
moved by 11 m was never sent (resend only beyond 25 m, "on slot" within 12 m, stuck resend beyond 15 m).

Rule (switch WS1_ON):
- width(u, st): the width of a unit for the slot arithmetic is its DP1 order width (st["dp1_width"], field battles
  only) when DP1 gave one, else the bridge width. Used by twai_exec.compute_slots and resolve_overlaps; LK.width (PKW1
  wall, BA2 and LH1 lanes, BO1 slot laterals) reads the mark u["width_dp1"] that mark() sets right after DP1 in
  Tactician.step. Sieges and streets have no DP1 width: nothing changes there.
- sig(): the rounded DP1 widths join the tactician's plan signature, so a new DP1 width sends the plan again and the
  executor computes the slots anew.
- Tight groups (gap at most WS1_GAP_M, the PKW1 wall with 2 m): a slot order that moved by more than WS1_RESEND_M goes
  out again (resend()), and the unit counts as "on slot" only within WS1_SLOT_M (reach()). Other groups unchanged.
- Log (throttled, only when a slot of a phalanx block member moved by more than WS1_LOG_M, at most once per
  WS1_LOG_S game seconds): "WS1: slots A1.2 30,150 A1.3 55,150 A1.6 80,150 | widths A1.2 21.5 A1.3 28 A1.6 20.6".
No import of twai_tactics or twai_exec at load (both import this module). Never raises.
"""
import json
import math
import sys

WS1_ON = True            # owner 17.11.: new switches on (the owner turns it off if his game test shows a problem)
WS1_GAP_M = 3.0          # a group with a gap this small is a closed wall (PKW1_GAP_M is 2 m)
WS1_RESEND_M = 3.0       # guessed: a wall slot that moved more than this goes out again (was RESEND_MOVE 25 m)
WS1_SLOT_M = 4.0         # guessed: a wall member counts as on its slot within this (was SLOT_REACHED 12 m)
WS1_LOG_M = 2.0          # a slot log line only when a member's slot moved more than this
WS1_LOG_S = 3            # ... and at most one line per this many game seconds
WALL = "Line 1 pike wall"   # name prefix of the PKW1 wall groups (twai_pikewall.WALL)
BO2 = "Line 1 BO2"          # name prefix of the BO2 swap groups (twai_blockswap)


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def width(u, st=None):
    """Width in metres for the slot arithmetic: the DP1 order width when DP1 gave one, else the bridge width (None
    when neither is known; the caller takes its default)."""
    try:
        if WS1_ON:
            w = _num(((st or {}).get("dp1_width") or {}).get(u.get("id"))) if st is not None else None
            if w is None:
                w = _num(u.get("width_dp1"))
            if w is not None:
                return w
        return _num(u.get("width"))
    except Exception:  # noqa
        return None


def lk_width(u):
    """LK.width hook: the DP1 mark of the unit, or None (then the bridge width)."""
    if not WS1_ON:
        return None
    try:
        return _num(u.get("width_dp1"))
    except Exception:  # noqa
        return None


def mark(st):
    """Tactician.step hook right after DP1: every unit with a DP1 width carries it as u["width_dp1"]. Returns the
    number of marked units."""
    if not WS1_ON:
        return 0
    n = 0
    try:
        by = st.get("by_id") or {}
        for uid, w in (st.get("dp1_width") or {}).items():
            u = by.get(uid)
            if u is not None and _num(w) is not None:
                u["width_dp1"] = float(w)
                n += 1
    except Exception:  # noqa
        pass
    return n


def tight(g):
    """True for a closed wall group: a line move group with a gap of at most WS1_GAP_M."""
    try:
        if not g or g.get("task") != "move" or g.get("shape") in ("free", "column"):
            return False
        gap = _num(g.get("gap"))
        return gap is not None and gap <= WS1_GAP_M
    except Exception:  # noqa
        return False


def reach(g, default):
    """Distance within which the unit counts as on its slot: WS1_SLOT_M for a wall group, else default."""
    return WS1_SLOT_M if WS1_ON and tight(g) else default


def resend(m, prev, o):
    """Executor.changed hook: True when a wall member's slot order moved by more than WS1_RESEND_M (the order goes
    to the slot itself, not to a waypoint or a PA1 detour point)."""
    try:
        if not WS1_ON or not m or not prev or prev[0] != "move" or o[0] != "move" or not tight(m.get("group")):
            return False
        home = m.get("home")
        if not home or math.hypot(o[1] - home[0], o[2] - home[1]) > 0.5:
            return False
        return math.hypot(prev[1] - o[1], prev[2] - o[2]) > WS1_RESEND_M
    except Exception:  # noqa
        return False


def _mem(tac, now):
    m = tac.__dict__.get("_ws1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_ws1"] = {"tick": None, "slots": {}, "last": None}
    m["tick"] = now
    return m


def block_slots(st, groups):
    """{uid: (x, z)} of the members of the wall groups (the executor's slots) and the BO2 swap groups (their points),
    in group order."""
    X = _mod("twai_exec")
    out = {}
    for g in groups or ():
        name = str(g.get("name") or "")
        if not (name.startswith(WALL) or name.startswith(BO2)) or g.get("task") != "move":
            continue
        if g.get("shape") == "free":
            for q in g.get("positions") or ():
                if q.get("unit"):
                    out[q["unit"]] = (float(q["x"]), float(q["z"]))
            continue
        gg = dict(g)
        gg["units"] = [u for u in g.get("units") or () if u in (st.get("by_id") or {})]
        gg.setdefault("shape", "line")
        gg["gap"] = float(g.get("gap") or X.DEFAULT_GAP)
        if not gg["units"] or not gg.get("to"):
            continue
        sl = X.compute_slots(gg, st)
        out.update((u, sl[u]) for u in gg["units"] if u in sl)   # in the group's order (the block order)
    return out


def log_slots(tac, st, groups):
    """The throttled "WS1: slots ..." line. Returns True when a line was written."""
    now = int(st.get("tick") or 0)
    m = _mem(tac, now)
    cur = block_slots(st, groups)
    if not cur:
        return False
    old = m["slots"]
    moved = set(cur) != set(old) or any(math.hypot(p[0] - old[u][0], p[1] - old[u][1]) > WS1_LOG_M
                                        for u, p in cur.items())
    if not moved or (m["last"] is not None and now - m["last"] < WS1_LOG_S):
        return False
    by = st.get("by_id") or {}
    ws = " ".join("%s %s" % (u, "%g" % round(width(by[u], st), 1) if u in by and width(by[u], st) else "?")
                  for u in cur)
    tac.log("WS1: slots %s | widths %s" % (" ".join("%s %d,%d" % (u, round(p[0]), round(p[1]))
                                                    for u, p in cur.items()), ws))
    m["slots"], m["last"] = dict(cur), now
    return True


def sig(tac, st, groups):
    """Tactician.step hook at the plan signature: the slot log, and the rounded DP1 widths as an extra signature
    part ("" with the switch off or without DP1 widths)."""
    if not WS1_ON:
        return ""
    try:
        log_slots(tac, st, groups)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_ws1_err"):
                tac.__dict__["_ws1_err"] = True
                tac.log("WS1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass
    try:
        w = {k: int(round(float(v))) for k, v in (st.get("dp1_width") or {}).items() if _num(v) is not None}
        return "|WS1 " + json.dumps(w, sort_keys=True) if w else ""
    except Exception:  # noqa
        return ""
