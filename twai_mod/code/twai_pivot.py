"""twai_pivot.py - PV1 (game test 20261130_000308, battle 1): a turn of the plan face pivots the line on itself.

Why: W1b battle 1 (ticks 189 to 250): A1.3 crossed 12 to 18 m in front of A1.2. The BO2 swap had started at 393 m;
then FACE1 turned the face 180 -> 206 and 206 -> 224 about the anchor (55, 90), about 90 m ahead of the block
(34, 180) / (52, 179) / (71, 179). The slot laterals are measured from the anchor, so a turn about a far anchor
swung every slot 40 to 60 m sideways: A1.6's detour flipped from west to east, the swap timed out and the members
walked across each other to their new places.

Rule (field battle, twai_linekeep.gate; phases advance and hold; switch PV1_ON):
- save() keeps (anchor, face) right before FC1, FACE1 and RF1 in Tactician.step; pivot() runs right after RF1.
- When the face turned by more than PV1_MIN_DEG while the anchor stayed (a turn about the anchor: FC1, FACE1; RF1
  moves the anchor to the line 1 centre itself, so its new front already turns on the line), no line 1 unit is in
  melee, and the line 1 centre c stands more than PV1_BEHIND_M and at most PV1_MAX_M behind the anchor (depth d along
  the old face): the anchor turns with the face about c (new anchor = c + d x new forward + l x new lateral, l = the
  old lateral offset of the anchor from c), the face keeps its new direction from the new anchor. So the slots keep
  their places relative to the line, which turns where it stands.
- Not in the form phase (the anchor is the planned place the army walks to), not while TERR2b holds a hill, not when
  the line stands at the anchor (d at most PV1_BEHIND_M).
- A running BO2 swap gets the new anchor and face in its record (the swap keeps them, the anchor still waits).
Log at most once per PV1_LOG_S: "PV1: the line pivots on itself: anchor (55, 90) -> (16, 99), face 180 -> 206 (line
89 m behind the anchor)". No import of twai_tactics. Never raises.
"""
import math
import sys

PV1_ON = True            # owner 17.11.: new switches on (the owner turns it off if his game test shows a problem)
PV1_BEHIND_M = 20.0      # guessed (findings): the line 1 centre this far or less behind the anchor stands at it
PV1_MAX_M = 150.0        # guessed: an anchor further ahead is a place to walk to, not the line's frame (no pivot)
PV1_MIN_DEG = 1.0        # a face turn below this is no turn (BO2 uses about 1 deg too)
PV1_SAME_M = 1.0         # the anchor counts as unchanged within this (RF1 and others that move it are left alone)
PV1_LOG_S = 10           # at most one log line per this many game seconds (FC1 turns a little every second)
PHASES = ("advance", "hold")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-9 else None


def _lat(f):
    return (f[1], -f[0])   # as Tactician.axes: right when looking along the face


def _brg(v):
    try:
        return _mod("twai_exec").bearing_of(v[0], v[1])
    except Exception:  # noqa
        return 0.0


def save(tac):
    """Tactician.step hook before FC1: (anchor, face) as tuples, or None."""
    try:
        if not PV1_ON or tac.anchor is None or tac.face is None:
            return None
        return (tuple(tac.anchor), tuple(tac.face))
    except Exception:  # noqa
        return None


def _hill(tac, st):
    """True while TERR2b holds the anchor on a hill (twai_attackpos state mode take, not done)."""
    try:
        s = _mod("twai_attackpos")._state(tac, st)
        return bool(s and s.get("mode") == "take" and not s.get("done"))
    except Exception:  # noqa
        return False


def pivot(tac, st, line1, foes, saved):
    """Tactician.step hook right after RF1. Returns the new anchor on a pivot, else None. Never raises."""
    if not PV1_ON or not saved:
        return None
    try:
        return _pivot(tac, st, line1, foes, saved)
    except Exception as e:  # noqa: BLE001
        try:
            if not tac.__dict__.get("_pv1_err"):
                tac.__dict__["_pv1_err"] = True
                tac.log("PV1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass
        return None


def _pivot(tac, st, line1, foes, saved):
    LK = _mod("twai_linekeep")
    a0, f0p = saved
    if tac.anchor is None or tac.face is None or getattr(tac, "phase", None) not in PHASES:
        return None
    if not LK.gate(tac, st) or ((getattr(tac, "battle", None) or {}).get("kind") == "naval"):
        return None
    a1, f1p = tuple(tac.anchor), tuple(tac.face)
    if math.hypot(a1[0] - a0[0], a1[1] - a0[1]) > PV1_SAME_M:
        return None   # the anchor moved (RF1 puts it on the line 1 centre): that writer chose the place
    f0 = _unit(f0p[0] - a0[0], f0p[1] - a0[1])
    f1 = _unit(f1p[0] - a1[0], f1p[1] - a1[1])
    if f0 is None or f1 is None:
        return None
    turn = math.degrees(math.acos(max(-1.0, min(1.0, f0[0] * f1[0] + f0[1] * f1[1]))))
    if turn <= PV1_MIN_DEG:
        return None
    l1 = [u for u in line1 or () if (u.get("men") or 0) > 0 and not u.get("routing")]
    if not l1 or any(LK.melee(u, foes) for u in l1) or _hill(tac, st):
        return None
    c = (sum(float(u["x"]) for u in l1) / len(l1), sum(float(u["z"]) for u in l1) / len(l1))
    rel = (a0[0] - c[0], a0[1] - c[1])
    d = rel[0] * f0[0] + rel[1] * f0[1]
    if d <= PV1_BEHIND_M or d > PV1_MAX_M:
        return None
    lo0, lo1 = _lat(f0), _lat(f1)
    off = rel[0] * lo0[0] + rel[1] * lo0[1]
    new = (round(c[0] + f1[0] * d + lo1[0] * off, 1), round(c[1] + f1[1] * d + lo1[1] * off, 1))
    reach = math.hypot(f1p[0] - a1[0], f1p[1] - a1[1])
    tac.anchor = new
    tac.face = (new[0] + f1[0] * reach, new[1] + f1[1] * reach)
    bo2 = (tac.__dict__.get("_bo2") or {}).get("swap")
    if bo2 and bo2.get("anchor") is not None:   # BO2: the waiting anchor is the pivoted one, the face its new one
        bo2["anchor"], bo2["face"] = tuple(tac.anchor), tuple(tac.face)
    now = int(st.get("tick") or 0)
    m = tac.__dict__.setdefault("_pv1", {"last": None, "n": 0})
    if m["last"] is not None and now < m["last"]:   # a new battle
        m["last"], m["n"] = None, 0
    m["n"] += 1
    if m["last"] is None or now - m["last"] >= PV1_LOG_S:
        m["last"] = now
        tac.log("PV1: the line pivots on itself: anchor (%d, %d) -> (%d, %d), face %d -> %d (line %d m behind the "
                "anchor)" % (round(a0[0]), round(a0[1]), round(new[0]), round(new[1]), round(_brg(f0)),
                             round(_brg(f1)), round(d)))
    return new
