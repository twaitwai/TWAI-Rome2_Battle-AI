"""twai_strikecycle.py - CYC1 (owner 25.11.): a rider pulls out of a rear or flank charge exactly the way it came in,
and the pull out move goes out again every 2 s until the out point is reached.

Owner rules:
1. The general's GEN3 strike cycles: GEN3_STRIKE_S (10 s) fight after the impact, out, GEN3_REST_S (10 s) pause at the
   out point, then in again (GEN3's checks run before each new strike). twai_genrear holds the cycle, this module the
   out point and the resend.
2. The out point lies on the line of the approach, on the far side from the target (reverse of the charge direction),
   so the rider does not run along the enemy front or into other enemies. The approach is the last CYC1_LOOK_S s of
   motion before the contact (tac.poshist, filled by Tactician.observe), stored once when the contact begins (mark).
   Out point = contact position + CYC1_OUT_M along the reversed approach, clamped to the map. Less than CYC1_MIN_M of
   motion, no history, or another enemy (not in the melee) within CYC1_CLEAR_M of the out point or of the middle of
   the way out: no out point, the old rule decides (F5 away_point, GEN3 back to his place).
   Only after a rear or flank charge: an F5 charge head-on (CYC1_FRONT_DEG) into the front of the enemy it hits keeps
   the old out point. Used by F5 (twai_cavcycle, the "time" and "break" pull out instead of away_point) and GEN3.
   Exceptions kept: an enemy rider chasing (F5 spear_point "cav", GN1 f5_leave, SR1, GEN3 ends caused by a rider,
   the general's evade and GE1 legs) go as before.
3. A pull out move has the same point every tick, so the executor (Executor.changed, 25 m filter) sends it once. kick()
   puts the unit into tac.kick every CYC1_RESEND_S game seconds (raw ticks, as RP1), the commander drops ex.last and the
   same move goes out again.
Memory: tac.__dict__["cyc1"] = {"a": {uid: (contact pos, unit direction of the approach, tick)}}.
Switch CYC1_ON (False: today's out points, no resend, GEN3 rest counted from the end of the strike).
Never raises: on an error the callers get None (the old rule).
"""
import math

CYC1_ON = True
CYC1_OUT_M = 80.0         # guessed: F5_OUT_M, also for the general
CYC1_LOOK_S = 3           # owner: the last 3 s of motion before the contact
CYC1_MIN_M = 10.0         # less motion than this in the look window: no approach line
CYC1_RESEND_S = 2         # owner: the pull out move goes out every 2 s, not more often
CYC1_REACHED_M = 15.0     # as F5_REACHED_M: out point reached
CYC1_CLEAR_M = 40.0       # guessed (GEN3_CLEAR_M): another enemy this close to the out point or the middle of the way
CYC1_FRONT_DEG = 45.0     # guessed: a charge within this of head-on into the target's front is no flank or rear charge


def _mem(tac):
    m = tac.__dict__.get("cyc1")
    if m is None:
        m = tac.__dict__["cyc1"] = {"a": {}}
    return m


def _xy(u):
    return (float(u["x"]), float(u["z"]))


def approach(tac, uid, here, now):
    """Unit direction of the approach (from the position CYC1_LOOK_S s before now to here), or None."""
    ph = (getattr(tac, "poshist", None) or {}).get(uid) or []
    old = [p for p in ph if p[0] <= now - CYC1_LOOK_S]
    if not old:
        return None
    p = old[-1]
    dx, dz = here[0] - p[1], here[1] - p[2]
    d = math.hypot(dx, dz)
    if d < CYC1_MIN_M:
        return None
    return (dx / d, dz / d)


def _front(a, here, near):
    """True when the approach a runs into the front of the nearest enemy in contact (head-on within CYC1_FRONT_DEG)."""
    e = min(near, key=lambda x: math.hypot(x["x"] - here[0], x["z"] - here[1]))
    b = e.get("bearing")
    if b is None:
        return False
    f = (math.sin(math.radians(b)), math.cos(math.radians(b)))
    return -(a[0] * f[0] + a[1] * f[1]) >= math.cos(math.radians(CYC1_FRONT_DEG))


def mark(tac, u, now, near=None):
    """Contact begins: store the contact position and the approach direction of u (CYC1_ON only). near = the enemies
    in contact (F5): a head-on charge into the front of the nearest one stores nothing (the old out point)."""
    if not CYC1_ON:
        return None
    try:
        here = _xy(u)
        a = approach(tac, u["id"], here, now)
        m = _mem(tac)["a"]
        if a is not None and near and _front(a, here, near):
            a = None
        if a is None:
            m.pop(u["id"], None)
            return None
        m[u["id"]] = (here, a, now)
        return m[u["id"]]
    except Exception:  # noqa: BLE001
        return None


def forget(tac, uid):
    _mem(tac)["a"].pop(uid, None)


def _blocked(p, mid, foes, skip):
    """An enemy (not routing, not in skip) within CYC1_CLEAR_M of the out point or of the middle of the way out."""
    for e in foes or ():
        if e["id"] in skip or e.get("routing") or (e.get("men") or 0) <= 0:
            continue
        if min(math.hypot(e["x"] - q[0], e["z"] - q[1]) for q in (p, mid)) < CYC1_CLEAR_M:
            return e
    return None


def out_point(tac, uid, dist=None, here=None, foes=None, skip=()):
    """The out point on the reversed approach line behind the contact position, or None (no approach stored, or the
    way back leads into other enemies: foes except skip within CYC1_CLEAR_M of the point or the middle of the way)."""
    if not CYC1_ON:
        return None
    try:
        rec = _mem(tac)["a"].get(uid)
        if rec is None:
            return None
        (hx, hz), (ax, az), _t = rec
        d = CYC1_OUT_M if dist is None else dist
        p = (hx - ax * d, hz - az * d)
        cl = getattr(tac, "clamp_to_map", None)
        if cl is not None:
            p = cl(p)
        h = here or (hx, hz)
        if _blocked(p, ((h[0] + p[0]) / 2.0, (h[1] + p[1]) / 2.0), foes, set(skip)) is not None:
            return None
        return (float(p[0]), float(p[1]))
    except Exception:  # noqa: BLE001
        return None


def kick(tac, uid, rec, now):
    """Resend the pull out move every CYC1_RESEND_S s (rec: the out record with "t0", keeps "k" = last resend).
    True when the unit was put into tac.kick this tick."""
    if not CYC1_ON:
        return False
    try:
        last = rec.get("k", rec.get("t0", now))
        if now - last >= CYC1_RESEND_S:
            tac.kick.add(uid)
            rec["k"] = now
            return True
    except Exception:  # noqa: BLE001
        pass
    return False
