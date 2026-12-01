"""twai_faceline.py - FA2 (23.11., game test 20261123_014110): FA1 also turns holders in groups with a facing.

Finding: FA1 (twai_faceflank) never logged in 28 sessions. Its candidates skip every group with g["face"], and many
field modules set one (PR1 "Line 1", LH1 slot returns, other slot groups). So no holder ever turned to a flank threat.

FA2 adds units of such groups to FA1's candidates. All of FA1's rules stay (radius, closing speed, danger with H1 and
strength, spears vs cavalry, front ratio, H2b and attack cover, 8 s hold and hysteresis, the 28 m melee guard).
A unit of a face group is added when:
1. its group is a "move" group (the executor turns a unit on its slot with FFL.face), or a "halt" group whose face is
   not a 2-point (the executor's plain halt branch, FFL.face). A halt with a fixed 2-point face (H2b hold, SW1 spear
   wait, wall) keeps its facing: the executor ignores the FA1 angle there (FA1 test E4). pure, free_form and
   keep_range_m groups stay out, as in FA1.
2. it is not a PKW1/PHX1 block member (twai_pikewall.block_ids, the set CO2 uses) and not a phalanx unit with its
   phalanx on (PH1 belief "on"): the line stays intact (LH1), a phalanx keeps still (NR1d).
3. it holds when the turn starts: not moving, and in a move group within twai_exec.SLOT_REACHED of its slot. A unit
   already turned by FA1 keeps the turn while it rotates (moving may read True then); the block and phalanx rules
   drop it at any time.
Not in melee: FA1's own guard (no enemy within FA1_MELEE_M 28 m) covers the NR1 measure (an enemy within T.CONTACT
25 m and fighting). TP1 (twai_turnchaser) changes the orders after the executor, on a pursuer within 20 m, so it is
not overridden; a threat an attack already takes is left alone by FA1's cover rule.
Log: FA1's line with " (FA2)" for the added units. Hook: twai_faceflank.apply (one call, cand.update). Never raises.
Switch FA2_ON (False: FA1 exactly as before).
"""
import math

FA2_ON = True   # owner wish (new switches on)


def _p(u):
    return (u["x"], u["z"])


def _block(tac, st):
    try:
        import twai_pikewall as PKW
        return PKW.block_ids(tac, st)
    except Exception:  # noqa
        return set()


def phalanx_on(tac, u):
    """A phalanx unit (PH1 phalanx keys) whose phalanx PH1 believes on."""
    S = tac.__dict__.get("_ph1") if hasattr(tac, "__dict__") else None
    if S is None or getattr(S, "belief", {}).get(u["id"]) != "on":
        return False
    try:
        import twai_phalanx as PH
        return bool(PH.phal_keys(tac.db, u["type"]))
    except Exception:  # noqa
        return False


def _slot(g, uid):
    for p in g.get("positions") or ():
        if p.get("unit") == uid:
            return (float(p["x"]), float(p["z"]))
    to = g.get("to")
    if to and len(to) == 2 and len(g.get("units") or ()) == 1:
        return (float(to[0]), float(to[1]))
    return None


def _holds(u, g):
    if u.get("moving"):
        return False
    if g.get("task") != "move":
        return True
    s = _slot(g, u["id"])
    if s is None:
        return True
    import twai_exec as X
    return math.hypot(u["x"] - s[0], u["z"] - s[1]) < X.SLOT_REACHED


def _face_group(g):
    fc = g.get("face")
    if not fc or g.get("pure") or g.get("free_form") or g.get("keep_range_m"):
        return False
    if g.get("task") == "move":
        return True
    return g.get("task") == "halt" and not (isinstance(fc, (list, tuple)) and len(fc) == 2)


def extra(tac, st, groups, cand, cur):
    """{uid: group} of face group holders FA2 adds to FA1's candidates `cand`; `cur` = FA1's running turns."""
    if not FA2_ON:
        return {}
    try:
        return _extra(tac, st, groups, cand, cur)
    except Exception:  # noqa
        return {}


def _extra(tac, st, groups, cand, cur):
    by_id = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    block = None
    out = {}
    for g in groups:
        if not _face_group(g):
            continue
        for uid in g.get("units") or ():
            u = by_id.get(uid)
            if uid in cand or uid in out or not u:
                continue
            if block is None:
                block = _block(tac, st)
            if uid in block or phalanx_on(tac, u):
                continue
            if uid not in cur and not _holds(u, g):
                continue
            out[uid] = g
    return out
