"""twai_chaserun.py - WR1 (orchestrator 23.11., game test 20261123_151227 battle 1): a rider that moves away from an
enemy rider runs, it does not walk.

Finding: A1.5 (javelin riders, json walk 7.0 / run 10.0) evaded E1.1 at 15:16:41. One step later SV1 ended the evade
("ammunition spent", fixed by SV1c) and A1.5 went back to its role group "Hammer right waits" (Tactician.line_group,
"run": False). It walked 50 m in 24 game seconds (about 2 m/s) toward its wait slot with E1.1 behind it. At 35 m F5
turned it on E1.1 (no back turned) and it routed at 15:16:53. No module turned the walk into a run. SV1 starts no new
evade for a rider without ammunition (not_rider), so after an evade ended the same walk can happen again.

Rule (field step; switch WR1_ON): an own rider (kind cav, not routing) in a move group whose "run" is not True runs when
its destination lies more than WR1_DEST_M away and not toward (angle over WR1_AWAY_DEG) an enemy rider (any cavalry
role, chariots, the enemy general) that is free (Tactician.is_free_cav), visible and either within WR1_NEAR_M or within
WR1_SEE_M and closing in on the rider at WR1_CLOSE_MPS or more (twai_skirmevade.approach, game ticks, every battle
speed). Only groups of riders: a group with foot or missile foot stays as it is (foot cannot outrun riders, the line
keeps its pace). Halts, attacks and exit jobs are not touched. Hook: Tactician.step after IR1, before ARB0 (2 lines).
Log "WR1: A1.5 runs (Hammer right waits): enemy rider E1.1 62 m behind, closes in at 3.0 m/s" once per rider and
episode (an episode ends after WR1_QUIET_S without a trigger). Never raises; switch off: the groups exactly as before.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

WR1_ON = True            # owner go 23.11. (new switches on); False = the groups exactly as before
WR1_SEE_M = 150.0        # as F5_CAV_SEE_M: an enemy rider this close that closes in makes the walk a run
WR1_NEAR_M = 80.0        # guessed: an enemy rider this close needs no closing rate (it charges from a stand)
WR1_CLOSE_MPS = 1.5      # as SV1_CLOSE_MPS: the enemy rider's own speed toward the rider
WR1_DEST_M = 12.0        # as NR_LEAVE_M: a destination this close is no march away
WR1_AWAY_DEG = 60.0      # the move counts as "not toward" the enemy rider when it is more than this off its bearing
WR1_QUIET_S = 6          # an episode (one log line) ends after this many game seconds without a trigger


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _mem(tac, now):
    m = tac.__dict__.get("_wr1")
    if m is None or now < m.get("tick", now):   # a new battle
        m = tac.__dict__["_wr1"] = {"tick": now, "on": {}}
    m["tick"] = now
    return m


def _dest(g, uid):
    for p in g.get("positions") or []:
        if p.get("unit") == uid:
            return (float(p["x"]), float(p["z"]))
    to = g.get("to")
    return (float(to[0]), float(to[1])) if to else None


def _rider_cav(tac, e):
    try:
        import twai_tactics as T
        return T.is_cav(tac.db.role_of(e)) or e.get("kind") == "cav"
    except Exception:  # noqa: BLE001
        return e.get("kind") == "cav"


def chaser(tac, st, u, dest, foes, own, now):
    """(enemy, distance, closing speed or None) of the nearest enemy rider that makes the move of u to dest a run,
    or None."""
    import twai_skirmevade as SV
    here = _p(u)
    way = (dest[0] - here[0], dest[1] - here[1])
    nw = math.hypot(*way)
    if nw <= WR1_DEST_M:
        return None
    best = None
    for e in foes or ():
        if e.get("side") == u.get("side") or TRIP.rt(e, "T01-058", "twai_chaserun.chaser") or (e.get("men") or 0) <= 0 \
                or e.get("visible") is False or e.get("kind") == "ship" or not _rider_cav(tac, e):
            continue
        d = _d(here, _p(e))
        if d > WR1_SEE_M or not tac.is_free_cav(e, own):
            continue
        to_e = (e["x"] - here[0], e["z"] - here[1])
        ne = math.hypot(*to_e)
        if ne > 1e-6 and (way[0] * to_e[0] + way[1] * to_e[1]) / (nw * ne) > math.cos(math.radians(WR1_AWAY_DEG)):
            continue   # the move leads toward this rider: not a march away from it
        v = SV.approach(tac, e, u, now)
        if d > WR1_NEAR_M and (v is None or v < WR1_CLOSE_MPS):
            continue
        if best is None or d < best[1]:
            best = (e, d, v)
    return best


def apply(tac, st, groups, foes):
    """Tactician.step hook after IR1 (last group writer before ARB0). Never raises."""
    if not WR1_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("WR1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


def _apply(tac, st, groups, foes):
    if st.get("phase") == "deploy" or not groups:
        return
    now = st.get("tick") or 0
    m = _mem(tac, now)
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    own = list(tac.own(st))
    hit = set()
    for g in groups:
        if g.get("task") != "move" or g.get("run") is True:
            continue
        us = [by.get(x) for x in g.get("units") or ()]
        if not us or any(u is None or u.get("kind") != "cav" for u in us):
            continue   # foot in the group, or a unit not in the state: the group keeps its pace
        why = None
        for u in us:
            if u.get("routing") or (u.get("men") or 0) <= 0:
                continue
            dest = _dest(g, u["id"])
            if dest is None:
                continue
            c = chaser(tac, st, u, dest, foes, own, now)
            if c is not None:
                why = (u, c)
                break
        if why is None:
            continue
        g["run"] = True
        u, (e, d, v) = why
        for x in g.get("units") or ():
            hit.add(x)
            if now - m["on"].get(x, -9999) > WR1_QUIET_S:
                tac.log("WR1: %s runs (%s): enemy rider %s %.0f m away, %s" % (
                    x, g.get("name") or "move", e["id"], d,
                    "closes in at %.1f m/s" % v if v is not None and v >= WR1_CLOSE_MPS else "within %d m" % WR1_NEAR_M))
            m["on"][x] = now
    for x in [k for k, t in m["on"].items() if k not in hit and now - t > WR1_QUIET_S]:
        m["on"].pop(x, None)
