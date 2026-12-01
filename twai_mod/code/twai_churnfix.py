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
FX1_DRY_HOLD_S = 20     # guessed: after its flank job ends a dry missile unit holds its spot this long (Z13z6 waits 8 s)
FX1_ERR_S = 60          # an error is logged at most once per this many seconds


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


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
