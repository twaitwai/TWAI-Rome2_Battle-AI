"""twai_cavkeep.py - CS2: two fixes in the CS1 cavalry sweep (twai_cavsweep.py), owner game test 01.12.

1. Prey keep. Battle 4 (ambush): A1.10 charged the owner's velites E1.10 (missile foot, out of ammunition) as the EL3
   backup of elephant A1.9. When EL2 gave E1.10 up, the backup job ended and in the same second CS1 (no enemy rider
   free: no prey) sent A1.10 ahead, out of its charge, 15 m from E1.10. CS1 only skips riders in contact or exempt.
   Now a rider (not the general) that charged or touched a soft enemy (missile foot, or a unit under 0.45 of its
   starting men, as Tactician soft()) within the last CS2_RECENT_S keeps that attack while the target is within
   CS2_KEEP_M, alive, not routing; CS1 leaves its group alone or re-issues the attack as "CS1 keep <id>".
   A kept attack ends after CS2_MAX_S on the same target (no endless chase of an unreachable target).
2. GN2 re-check for the general. Battle 3: the general rode ahead in mode B (m["gen"] == "ride"); a new hunt on E1.1
   302 m away was never checked by GN2 start_ok (only end_why ran), GN2 ended it at 133 m. Now each new hunt target
   (ahead to hunt, or one hunt target to another) is checked by GN2 start_ok once; a running hunt keeps the GN2
   end rule (its 30 m slack, no flip-flop at the radius). A refusal makes CS1 treat the general as not riding.
Hooks in twai_cavsweep: track() at the top of _apply, keep() before the ride-ahead branch, gen_ok()/gen_seen() in
_gen_may_ride. State tac._cs2, log prefix "CS2:". Switch CS2_ON."""
import math
import sys

CS2_ON = True
CS2_RECENT_S = 5      # a charge or a touch this recent is kept
CS2_KEEP_M = 80.0     # only on a target this near
CS2_MAX_S = 30        # a kept attack on one target lasts at most this long
PREFIX = "CS1 "       # CS1 group names (not recorded as a charge of another module)
F5 = "F5 "            # FX2: F5 cycle groups (pull out, back, counter): CS2 yields, no "CS1 keep" on them
F5_YIELD = {"id": None}   # FX2: keep() result for a rider in an F5 group: CS1 leaves its group alone


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac, now):
    m = tac.__dict__.get("_cs2")
    if m is None or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_cs2"] = {"k": {}, "first": {}, "gt": None, "said": {}, "tick": None}
    m["tick"] = now
    return m


def _say(tac, m, uid, key, text):
    if m["said"].get(uid) == key:
        return
    m["said"][uid] = key
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def soft(tac, e):
    """Missile foot (no rider) or weakened under twai_tactics.WEAK_F of its starting men (FX2: one shared value)."""
    if _missile(tac, e):
        return True
    try:
        m0 = (getattr(tac, "init_men", None) or {}).get(e["id"], e["men"]) or e["men"]
        return float(e["men"]) < _mod("twai_tactics").WEAK_F * float(m0)
    except Exception:  # noqa
        return False


def track(ctx, groups):
    """Every CS1 step: remember (target, time) of riders that attack (not by CS1) or touch a soft enemy."""
    CH = _mod("twai_cavhold")
    tac, now = ctx.tac, ctx.now
    m = _mem(tac, now)
    by = {e["id"]: e for e in ctx.fight}
    for u in ctx.own:
        if not CH.rider(tac, u) or u.get("routing"):
            continue
        g = next((x for x in groups if u["id"] in (x.get("units") or ())), None) or {}
        hit = None
        if g.get("task") == "attack" and not str(g.get("name") or "").startswith(PREFIX):
            e = by.get(g.get("target"))
            hit = e if e is not None and soft(tac, e) else None
        if hit is None:
            hit = next((e for e in CH._touch(u, ctx.fight) if soft(tac, e)), None)
        if hit is not None:
            _hold(m, u["id"], hit["id"], now)


def _hold(m, uid, eid, now):
    old = m["k"].get(uid)
    if old is None or old[0] != eid or now - old[1] > CS2_RECENT_S:
        m["first"][uid] = now
    m["k"][uid] = (eid, now)


def attacks(g, eid):
    return (g or {}).get("task") == "attack" and (g or {}).get("target") == eid


def keep(ctx, u, g):
    """The soft enemy whose attack u keeps (CS1 leaves u alone), F5_YIELD for a rider in an F5 group (CS1 leaves
    it alone too, FX2), or None."""
    tac, now = ctx.tac, ctx.now
    m = _mem(tac, now)
    uid = u["id"]
    rec = m["k"].get(uid)
    if rec is None or now - rec[1] > CS2_RECENT_S:
        return None
    f5 = ((tac.__dict__.get("_f5") or {}).get("out") or {})   # FX2: F5 pull outs (also one ARB2 held)
    if str((g or {}).get("name") or "").startswith(F5) or uid in f5:   # FX2: F5 pulls it out or recharges
        m["k"].pop(uid, None)
        m["first"].pop(uid, None)
        _say(tac, m, uid, ("f5", rec[0]), "CS2: %s yields to F5 (%s), no CS1 keep on %s" % (
            uid, (g or {}).get("name"), rec[0]))
        return F5_YIELD
    e = next((x for x in ctx.fight if x["id"] == rec[0]), None)
    if e is None or e.get("routing") or not soft(tac, e):
        return None
    d = _d(_p(u), _p(e))
    if d > CS2_KEEP_M:
        return None
    if now - m["first"].get(uid, now) > CS2_MAX_S:
        _say(tac, m, uid, ("max", e["id"]), "CS2: %s lets %s go (kept %d s), CS1 takes it" % (uid, e["id"], CS2_MAX_S))
        return None
    _hold(m, uid, e["id"], now)   # the kept attack refreshes itself until CS2_MAX_S
    _say(tac, m, uid, ("keep", e["id"]), "CS2: %s keeps its attack on %s (%s, %.0f m), no CS1 ride ahead" % (
        uid, e["id"], "missile foot" if _missile(tac, e) else "weakened", d))
    return e


def _missile(tac, e):
    T = _mod("twai_tactics")
    try:
        r = tac.db.role_of(e)
    except Exception:  # noqa
        r = None
    return (T.is_missile(r) and not T.is_cav(r)) or (r is None and e.get("kind") == "ranged")


def gen_seen(tac, now, skip):
    """GN2 start_ok passed for the general on this target (None = the ride-ahead point)."""
    _mem(tac, now)["gt"] = skip


def gen_ok(ctx, u, pt, skip, who):
    """A riding general: a new hunt target is checked once with GN2 start_ok. True = he may go on."""
    tac, st, now = ctx.tac, ctx.st, ctx.now
    m = _mem(tac, now)
    if skip is None:
        m["gt"] = None
        return True
    if skip == m["gt"]:
        return True
    if not _mod("twai_genradius").start_ok(tac, st, u, pt, ctx.enemy, who, skip):
        _say(tac, m, u["id"], ("gn2", skip), "CS2: general %s may not hunt %s (GN2 start check on the new target)"
             % (u["id"], skip))
        return False
    m["gt"] = skip
    return True
