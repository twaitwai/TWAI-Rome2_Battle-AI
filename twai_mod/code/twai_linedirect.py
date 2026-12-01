"""twai_linedirect.py - PA2 (owner 30.11., found by RT1): a closed line member attacking the enemy in front of its slot
walks there directly and never runs round his whole line.

Why: test_twai_iv3 scene 2 with WS1 off. Pike A1.5 (LH1 line member) attacked E1.5 58 m straight ahead, only 8 m
beside its lane. Neighbour E1.4 stood inside PA1's corridor (its half width 45 + the mover's half width 61 + the spear
margin 15 = 121 m > its lateral offset), so twai_patharound sent A1.5 round the whole enemy line to x -336.

Rule (`mark`, hook in Tactician.step after the last group writer, VIS1c): for every attack group (not keep_range)
whose target is a living, not routing enemy, every unit of it that is a closed line member (LH1 line, st["lh1_line"],
or a PKW1 phalanx block member, twai_pikewall.block_ids) gets st["pa2_direct"][uid] = target when the target stands
ahead of it along the army's facing (Tactician.axes) and its lateral offset from the unit is at most the unit's half
width (PA1's half_width: the target is in front of its own frontage).
PA1 (`direct`, hook in twai_patharound._route, so PA1's attack path and FL1's frontal path): such a walk skips the
enemy blockers of PA1's corridor (own units still block; nothing blocks, so PIKE1's side rule is not reached). Run-ups
to a flank point (goal not at the target), moves and slots are unchanged. Log "PA2: <unit> on <enemy>: line member,
direct path (<off> m beside its lane, <ahead> m ahead)" once per PA2_SAY_S for the same unit and target. State
tac._pa2. Never raises. Switch PA2_ON. No import of twai_tactics.
"""
import sys

PA2_ON = True      # owner 30.11.: a closed line member never walks round his line to the enemy in front of its slot
PA2_SAY_S = 30     # the same log line again after this long at the earliest
KEY = "pa2_direct"
GOAL_M = 2.0       # the walk goal is the target itself (PA1 attack and FL1 frontal paths), not a flank point


def _m(name):
    return sys.modules.get(name) or __import__(name)


def members(tac, st):
    """Closed line members: the LH1 line (only set while it is closed) and the PKW1 phalanx block."""
    out = set(st.get("lh1_line") or ())
    try:
        out |= set(_m("twai_pikewall").block_ids(tac, st))
    except Exception:  # noqa
        pass
    return out


def in_front(tac, u, e):
    """(lateral offset, distance ahead) of enemy e from unit u along the army axes, or None when e is not in front of
    u's frontage (behind, or more than u's half width beside it)."""
    fwd, lat = _m("twai_linekeep").axes(tac)
    dx, dz = float(e["x"]) - float(u["x"]), float(e["z"]) - float(u["z"])
    ahead, off = dx * fwd[0] + dz * fwd[1], abs(dx * lat[0] + dz * lat[1])
    if ahead <= 0.0 or off > _m("twai_patharound").half_width(u):
        return None
    return off, ahead


def mark(tac, st, groups, foes):
    """Tactician.step hook after OS1: st["pa2_direct"] = {uid: target} for line members attacking straight ahead."""
    st.pop(KEY, None)
    if not PA2_ON or not foes or st.get("phase") == "deploy":
        return
    try:
        _mark(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        st.pop(KEY, None)
        if not tac.__dict__.get("pa2_broken"):
            tac.pa2_broken = True
            tac.log("PA2: error (%s: %s), PA1 decides as before this tick" % (type(e).__name__, e))


def _mark(tac, st, groups, foes):
    line = members(tac, st)
    if not line:
        return
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    fo = {e["id"]: e for e in foes}
    now = st.get("tick") or 0
    mem = tac.__dict__.get("_pa2")
    if mem is None or now < mem.get("tick", now):   # a new battle
        mem = tac.__dict__["_pa2"] = {"said": {}}
    mem["tick"] = now
    out = {}
    for g in groups:
        e = fo.get(g.get("target"))
        if g.get("task") != "attack" or e is None or e.get("routing") or g.get("keep_range_m"):
            continue
        for uid in g.get("units") or ():
            u = by.get(uid)
            if uid not in line or u is None or u.get("side") != "A":
                continue
            f = in_front(tac, u, e)
            if f is None:
                continue
            out[uid] = e["id"]
            k = (uid, e["id"])
            if mem["said"].get(k) is None or now - mem["said"][k] >= PA2_SAY_S:
                mem["said"][k] = now
                tac.log("PA2: %s on %s: line member, direct path (%d m beside its lane, %d m ahead)"
                        % (uid, e["id"], round(f[0]), round(f[1])))
    if out:
        st[KEY] = out


def direct(st, u, tid, goal):
    """twai_patharound._route hook: True when PA1 lets u walk straight past enemy blockers to its attack target tid
    (goal at the target, not a run-up point beside it)."""
    try:
        t = ((st or {}).get("by_id") or {}).get(tid)
        return (PA2_ON and t is not None and ((st or {}).get(KEY) or {}).get(u["id"]) == tid
                and abs(float(goal[0]) - float(t["x"])) + abs(float(goal[1]) - float(t["z"])) <= GOAL_M)
    except Exception:  # noqa
        return False
