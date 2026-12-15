"""twai_churnfix.py - FX1: owner churn fixes, switches FX1_GE_ON and FX1_DRY_ON.
Found by the churn audit of the iv3 scenes with Claude's hints on (DUP1, ADV45). The other two FX1 fixes live where
their rule lives (twai_advhint.cmd4_yields, twai_advhint.box_free).

1. General evade hysteresis (gen_evade(), hook in Tactician.general_groups before the rescue and strike branches).
   "General evades" starts when an enemy within GENERAL_DANGER is uncovered (no own unit nearer to it, none in melee
   with it). As he rides off, an own unit becomes nearer to it, the threat counts as covered and the next tick he rides
   back to his slot: one-tick ping-pong (iv3 scenes 2, 4 and 6). Now a started evade goes on while a threat of the
   start is alive, not routing and not in melee with an own unit, for at least FX1_GE_HOLD_S and then while it stays
   within its start distance + FX1_GE_CLEAR_M, at most FX1_GE_MAX_S (afterwards the old rule decides again).
2. Dry missile flank loop (dry_hold(), hook in Tactician.missile_groups before the Z13z6 free flank call). See there.
State tac._fx1, log prefix "FX1:". Never raises: on an error the old value is returned."""
import math

FX1_GE_ON = True        # FX1: the general's evade has a hysteresis (no one-tick evade and slot ping-pong)
FX1_GE_HOLD_S = 4       # guessed: a started evade lasts at least this long
FX1_GE_CLEAR_M = 20.0   # guessed: ... and then until the threat is this much farther than at the start
FX1_GE_MAX_S = 15       # guessed: ... at most this long, then the old rule decides again
FX1_DRY_ON = True       # FX1: a dry missile unit does not loop between a flank job and its no ammunition spot
FX1_DRY_HAMMER_ON = True   # fix 14.12. (owner): a dry missile unit hammers into the back of a bound enemy at once (see dry_hammer)
FX1_DRY_FRONT_R = 1.0   # ... and hits a free enemy frontally only when twai_gangpower.strength is above this (stronger than it)
FX1_DRY_HOLD_S = 20     # guessed: after its flank job ends a dry missile unit holds its spot this long (Z13z6 waits 8 s)
FX1_ERR_S = 60          # an error is logged at most once per this many seconds


from twai_unitq import dist_xz as _d


def _mem(tac):
    m = tac.__dict__.get("_fx1")
    if m is None:
        m = tac._fx1 = {"ev": None, "dry": {}}
    return m


def _err(tac, what, ex):
    try:
        m = _mem(tac)
        now = getattr(tac, "tick", 0) or 0
        if now - m.get("err_t", -10 ** 9) >= FX1_ERR_S:
            m["err_t"] = now
            tac.log("FX1 error: %s: %s" % (what, ex))
    except Exception:  # noqa
        pass


def gen_evade(tac, st, g, foes, shield, uncovered, now):
    """The threats the general evades this tick: uncovered itself while it is not empty (an evade starts or goes on),
    else the threats of a running evade under the hysteresis, else []. Off: uncovered unchanged."""
    if not FX1_GE_ON:
        return uncovered
    try:
        m = _mem(tac)
        ev = m["ev"]
        if ev is not None and (ev["gen"] != g["id"] or now - ev["last"] > 2):
            ev = m["ev"] = None   # the evade was not running last tick (another rule had him): a fresh start
        if uncovered:
            if ev is None:
                m["ev"] = {"gen": g["id"], "t0": now, "last": now,
                           "d0": {e["id"]: _d(e, g) for e in uncovered}}
            else:
                ev["last"] = now
                for e in uncovered:
                    ev["d0"].setdefault(e["id"], _d(e, g))
            return uncovered
        if ev is None:
            return uncovered
        by = {e["id"]: e for e in foes}
        live = [by[i] for i in ev["d0"] if i in by and not by[i].get("routing") and not tac.contacts(by[i], shield)]
        near = [e for e in live if _d(e, g) < ev["d0"][e["id"]] + FX1_GE_CLEAR_M]
        keep = live if now - ev["t0"] < FX1_GE_HOLD_S else near
        if not keep or now - ev["t0"] >= FX1_GE_MAX_S:
            m["ev"] = None
            return uncovered
        if not ev.get("said"):
            ev["said"] = True
            tac.log("FX1: general %s keeps evading %s (hysteresis: at least %d s, then until %.0f m farther than at "
                    "the start, at most %d s)" % (g["id"], ", ".join(e["id"] for e in keep), FX1_GE_HOLD_S,
                                                  FX1_GE_CLEAR_M, FX1_GE_MAX_S))
        ev["last"] = now
        return keep
    except Exception as ex:  # noqa
        _err(tac, "gen_evade", ex)
        return uncovered


def dry_free(tac, u, now):
    """Hook in Tactician.missile_groups: False while a dry missile unit (ammunition 0) holds its no ammunition spot.
    Its Z13z6 flank job (Free flank, kind "missile") ends when the target is no longer in melee with an own unit; the
    general's melees end within seconds (evade, GE1), and after FREE_IDLE_S["missile"] (8 s) the next job started: the
    unit took turns between "Flank" and "no ammunition" (iv3 scene 4, ADV45 on: 20 flips). Now after a job ends the
    unit holds the no ammunition spot FX1_DRY_HOLD_S before a new flank job. A running job is never cut. Off: True."""
    if not FX1_DRY_ON:
        return True
    try:
        uid = u["id"]
        r = _mem(tac)["dry"].setdefault(uid, {"job": None, "hold": None})
        if uid in (getattr(tac, "free_job", None) or {}):
            r["job"] = now
            return True
        if r["job"] is not None and now - r["job"] <= 2:
            r["hold"] = now + FX1_DRY_HOLD_S
            tac.log("FX1: %s has no ammunition, its flank job ended: it holds its spot behind the line %d s before "
                    "a new flank job" % (uid, FX1_DRY_HOLD_S))
        r["job"] = None
        return r["hold"] is None or now >= r["hold"]
    except Exception as ex:  # noqa
        _err(tac, "dry_free", ex)
        return True


def _bound(tac, own, e, but):
    from twai_tactics import CONTACT
    return any(a["id"] != but and _d(e, a) < CONTACT * 1.4 for a in own)


def dry_hammer(tac, st, foes, u, used):
    """Hook in Tactician.missile_groups (fix 14.12., owner game test 20261214_005304): a missile unit without ammunition
    is a melee unit that hammers into the back of the enemy. Z13z6 (free_flank_groups) already sends it into the side of
    an enemy bound in melee with own units, but only after FREE_IDLE_S["missile"] s and never while any free enemy is
    within FREE_FRONT_M. Here, when Z13z6 gave no job (the hook sits after it, the FX1 hold of dry_free is respected):
      1. a bound enemy within FREE_REACH_M (OS1 side rule, one flanker per enemy) gets a flank job at once, the same job
         (tac.free_job, free_group kind "missile") that free_flank_groups then keeps, unless a free enemy within
         FREE_FRONT_M is stronger than the unit (twai_gangpower.strength not above FX1_DRY_FRONT_R): then it keeps its spot;
      2. no bound enemy: the nearest free enemy within FREE_FRONT_M that the unit beats (strength above FX1_DRY_FRONT_R,
         with its free helpers) is attacked frontally; a stronger or even free enemy is never attacked.
    No target: [] and the caller keeps today's no ammunition spot. Field only. Off or error: []."""
    if not FX1_DRY_HAMMER_ON:
        return []
    try:
        T = __import__("twai_tactics")
        if tac.phase not in ("engage", "pursuit") or not foes or u["id"] in used or tac.is_general(u) \
                or T.is_cav(tac.eff_role(u)) or tac.contacts(u, foes) or tac.siege_def() or tac.siege_att() \
                or not dry_free(tac, u, st["tick"]):
            return []
        GP = __import__("twai_gangpower")
        own, uid, now = tac.own(st), u["id"], st["tick"]
        live = [e for e in foes if tac.alive(e) and not e.get("routing")]
        free = [e for e in live if not _bound(tac, own, e, uid)]

        def power(e):
            helpers = [f for f in free if f["id"] != e["id"] and _d(f, e) < T.CONTACT * 1.4]
            return GP.strength(tac, u, e, helpers)

        near = [e for e in free if _d(e, u) < T.FREE_FRONT_M]
        taken = {}
        for k, (eid, _t) in tac.free_job.items():
            if k != uid:
                taken[eid] = taken.get(eid, 0) + 1
        pool = [e for e in live if e not in free and _d(e, u) <= T.FREE_REACH_M and taken.get(e["id"], 0) < T.FREE_PER_TARGET]
        if pool and T.OS.OS1_ON:
            pool = T.OS.flank_pool(tac, st, u, pool, foes, "flank")
        if pool and all(power(e) > FX1_DRY_FRONT_R for e in near):
            t = min(pool, key=lambda e: _d(e, u))
            tac.free_job[uid] = (t["id"], now)
            tac.log("FX1: %s has no ammunition and falls into the side of %s (in melee with own units)" % (uid, t["id"]))
            tac.notes[uid] = "no ammunition: hammers into the side of %s" % t["id"]
            used.add(uid)
            return [tac.free_group(uid, t["id"], "missile")]
        strong = [e for e in near if power(e) > FX1_DRY_FRONT_R]
        if strong and not pool:
            t = min(strong, key=lambda e: _d(e, u))
            g = tac.free_group(uid, t["id"], "missile")
            g.pop("attack_from", None)
            g["name"] = "Flank front %s" % uid
            note = "no ammunition, stronger than %s: attacks it" % t["id"]
            if tac.notes.get(uid) != note:   # the frontal job is made anew each tick: log only when it changes
                tac.log("FX1: %s has no ammunition and is stronger than %s: it attacks it frontally" % (uid, t["id"]))
            tac.notes[uid] = note
            used.add(uid)
            return [g]
        return []
    except Exception as ex:  # noqa
        _err(tac, "dry_hammer", ex)
        return []
