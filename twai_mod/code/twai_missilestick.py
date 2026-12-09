"""twai_missilestick.py - MS3 (inv_riders point 2, B3/B1 23.11.): a flank-shot missile unit keeps its target.

Why: twai_tactics.missile_groups takes the nearest flank-shot target every tick (B3 A1.10: E1.5, E1.9, E1.4 within
20 s), so the firing place jumps and ML1 rule 3 alternates with the flank shot.
Rule: the flank-shot target chosen for a unit is kept for MS3_KEEP_S while it is alive and visible (in foes), not
routing, and in range (within the unit's missile range, or the tactician's own acceptance from the flank spot:
spot range + 60 m, with MISSILE_FLANK_FREE unit range + 120 m). Earlier switch only when the unit is threatened: a
free enemy rider (not routing, visible) within MS3_THREAT_M that closes in (its distance shrank since the last tick
by MS3_CLOSE_M or more, or it moves and heads at the unit within MS3_HEAD_DEG). After MS3_KEEP_S the tactician's pick
counts again (the same target simply goes on). A gap of more than MS3_GAP_S without a flank shot starts afresh.
Hook: twai_tactics.missile_groups right after the flank-shot pick (t = MS.keep(...)). Log once per kept switch
"MS3: <unit> keeps target <E> (<s> s)" (s = seconds held so far). Switch MS3_ON (False: exactly as before).
State tac._ms3. Never raises (returns the tactician's pick). No import of twai_tactics.
"""
import math

MS3_ON = True             # owner 17.11.: new switches on; False = missile_groups exactly as before
MS3_KEEP_S = 10           # guessed (owner brief): a chosen flank-shot target is kept this long
MS3_THREAT_M = 80.0       # guessed (owner brief): enemy cavalry this close and closing frees the switch
MS3_CLOSE_M = 1.0         # guessed: closing = the distance shrank by at least this since the last tick ...
MS3_HEAD_DEG = 45.0       # guessed: ... or a moving rider heads at the unit within this angle
MS3_GAP_S = 2             # guessed: no flank shot for longer than this: the record starts afresh
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")


def _mod(name):
    import sys
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _off(a, b):
    return abs((b - a + 180.0) % 360.0 - 180.0)


def _bearing(a, b):
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def _mem(tac, now):
    m = tac.__dict__.get("_ms3")
    if m is None or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_ms3"] = {"u": {}, "d": {}, "tick": None}
    m["tick"] = now
    return m


def _rider(tac, e):
    try:
        r = tac.db.role_of(e)
    except Exception:  # noqa
        r = None
    return e.get("kind") == "cav" and r != "elephant" or r in CAV_ROLES


def threat(tac, m, u, foes, now):
    """The closing enemy rider within MS3_THREAT_M of u, or None (distances kept per tick for the next call)."""
    uid, pu, hit = u["id"], _p(u), None
    for e in foes:
        if e.get("routing") or not _rider(tac, e):
            continue
        dd = _d(pu, _p(e))
        key = (uid, e["id"])
        last = m["d"].get(key)
        if last is None or last[0] != now:
            prev = last[1] if last is not None and last[0] < now else (last[2] if last is not None else None)
            m["d"][key] = (now, dd, prev)
        else:
            prev = last[2]
        if dd > MS3_THREAT_M:
            continue
        closing = prev is not None and prev - dd >= MS3_CLOSE_M
        b = e.get("bearing")
        if not closing and e.get("moving") and b is not None:
            closing = _off(float(b), _bearing(_p(e), pu)) <= MS3_HEAD_DEG
        if closing and (hit is None or dd < _d(pu, _p(hit))):
            hit = e
    return hit


def in_range(u, t, rng, spot, flank_free):
    if _d(_p(u), _p(t)) <= rng:
        return True
    if spot is not None and _d(_p(t), spot) < rng + 60:
        return True
    return bool(flank_free) and _d(_p(t), _p(u)) < rng + 120


def keep(tac, st, u, t, foes, rng, spot=None, flank_free=False):
    """Hook (missile_groups, flank shot): the target to shoot this tick (the kept one or the pick t). Never raises."""
    if not MS3_ON:
        return t
    try:
        return _keep(tac, st, u, t, foes, float(rng or 120), spot, flank_free)
    except Exception as ex:  # noqa: BLE001
        try:
            tac.log("MS3 error: %s: %s" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass
        return t


def _keep(tac, st, u, t, foes, rng, spot, flank_free):
    now = st.get("tick") or 0
    m = _mem(tac, now)
    uid = u["id"]
    rec = m["u"].get(uid)
    if rec is not None and now - rec["seen"] > MS3_GAP_S:
        rec = None
    by = {e["id"]: e for e in foes}
    old = by.get(rec["tgt"]) if rec is not None else None
    if old is not None and (old.get("routing") or not in_range(u, old, rng, spot, flank_free)):
        old = None
    if old is not None and _mod("twai_missiletarget").kite(tac, u, old, rng):
        old = None   # MTP1 fix 06.12.: a missile rider is kept only in range (no walk after a kiting rider)
    hot = threat(tac, m, u, foes, now)
    if old is not None and t is not None and old["id"] != t["id"] and now - rec["t0"] < MS3_KEEP_S and hot is None:
        rec["seen"] = now
        if rec.get("said") != t["id"]:
            rec["said"] = t["id"]
            try:
                tac.log("MS3: %s keeps target %s (%d s)" % (uid, old["id"], now - rec["t0"]))
            except Exception:  # noqa
                pass
        return old
    if t is None:
        m["u"].pop(uid, None)
        return t
    if old is None or old["id"] != t["id"]:
        m["u"][uid] = {"tgt": t["id"], "t0": now, "seen": now}
    else:
        rec["seen"] = now
    return t
