"""twai_guardhold.py: GE6 (game test 20261130_151845, battle 2 end, A1.8 at t=907-963): a guard of the general that is
in melee is not released, so it never leaves and re-enters the fight (owner: no churn of helpers). Switch GE6_ON.
Why: GE3 (twai_genguard) released its guard when it touched another enemy ("guard over (fights E1.3)"), Line 2 took
it back, DG1 repeated the move out of the melee, then the box or GE4 sent it in again: four owners in 20 s.
Rule: a remembered GE3 guard holds while it is in melee (touching an enemy, twai_noretreat.touching) and either it
stands within GE6_GEN_M of our general or any rider of his (not routing) stands within GE6_RIDER_M of our general.
While it holds, GE3 keeps it in its "Guard general GE3 <uid>" group on the enemy it fights (its own rider when it
touches it, else a touched rider, else the nearest touched enemy); the GE3 release rules "fights E1.x", "rider
routs" and the GE3_MAX_S cap do not apply. H1 level GE3_LEVEL (about to break) still releases it.
DG1 (twai_disengage) never repeats a withdraw of a unit that GE6 held this step or the last (held()).
Hooks: twai_genguard._why_not (3 lines) and twai_disengage._run (3 lines). Field only (GE3's gate). Never raises.
Log: "GE6: A1.8 guard holds on E1.3 (in melee, 75 m from the general, rider E1.6 6 m from him)" once per enemy."""
import math
import sys

GE6_ON = True
GE6_GEN_M = 60.0        # a guard in melee within this of our general holds
GE6_RIDER_M = 60.0      # ... or any guard in melee while a rider of his stands within this of our general
GE6_SEEN_S = 2          # DG1: a unit held within this many steps counts as held (twai_gamespeed.window)


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _rider(tac, e):
    try:
        return bool(_mod("twai_linekeep").is_cav_u(tac, e))
    except Exception:  # noqa
        return e.get("kind") == "cav"


def _mem(tac):
    m = tac.__dict__.get("_ge6")
    if m is None:
        m = tac.__dict__["_ge6"] = {"held": {}, "said": {}}
    return m


def _err(tac, ex):
    m = _mem(tac)
    msg = "%s: %s" % (type(ex).__name__, ex)
    if not m.get("err"):
        m["err"] = msg
        try:
            tac.log("GE6 error: %s" % msg)
        except Exception:  # noqa
            pass


def hold(tac, st, foes, g, u, r, now):
    """GE3 hook (_why_not): the enemy id the guard u keeps fighting, or None (GE3's own rules apply). Sets r["eid"]
    to that enemy. Never raises."""
    if not GE6_ON or g is None or u is None:
        return None
    try:
        GG = _mod("twai_genguard")
        GE = _mod("twai_genescape")
        m = _mem(tac)
        touch = [e for e in _mod("twai_noretreat").touching(u, foes) if _alive(e)]
        dg = _d(u, g)
        near = [e for e in foes if _alive(e) and _rider(tac, e) and _d(e, g) <= GE6_RIDER_M]
        if not touch or (dg > GE6_GEN_M and not near) or GE._level(tac, u["id"]) >= GG.GE3_LEVEL:
            m["said"].pop(u["id"], None)                  # not in melee, far, or about to break: GE3's rules
            return None
        e = next((x for x in touch if x["id"] == r.get("eid")), None) \
            or next((x for x in sorted(touch, key=lambda x: _d(x, u)) if _rider(tac, x)), None) \
            or min(touch, key=lambda x: _d(x, u))
        m["held"][u["id"]] = now
        if m["said"].get(u["id"]) != e["id"]:
            m["said"][u["id"]] = e["id"]
            why = "%.0f m from the general" % dg
            if near:
                c = min(near, key=lambda x: _d(x, g))
                why += ", rider %s %.0f m from him" % (c["id"], _d(c, g))
            tac.log("GE6: %s guard holds on %s (in melee, %s)" % (u["id"], e["id"], why))
        r["eid"] = e["id"]
        return e["id"]
    except Exception as ex:  # noqa
        _err(tac, ex)
        return None


def held(tac, uid, now):
    """DG1 hook: True when GE6 held uid as a guard in melee within the last GE6_SEEN_S steps. Never raises."""
    if not GE6_ON or tac is None:
        return False
    try:
        t = (tac.__dict__.get("_ge6") or {}).get("held", {}).get(uid)
        if t is None:
            return False
        return 0 <= now - t <= _mod("twai_gamespeed").window(tac, GE6_SEEN_S, now)
    except Exception:  # noqa
        return False
