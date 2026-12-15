"""twai_vil5.py - VIL5 (owner game test 07.12., session 20261207_221833, village defence 22:36:59 to 22:56).

Step 2 of VIL5 (step 1: VIL3 on, the command chain runs in villages). The general's ride and escape through the shared
pieces, no new rule:
  (a) VIL5_HAMMER_ON: the VIL4h endgame hammer (twai_vildef._pick and the running ride) asks GRP1
      (twai_grpcheck.mover): the forecast over the whole ride (out to the free street's outer point, to the target's
      rear, the fight and the way back) with REPLY1 free_at and GRP1's path joiners; the general needs a ratio of at
      least twai_forecast.FC_ALONE_R (2.0, owner 07.12.). While he rides, the target is checked again until he hits it,
      and an enemy that is not his target and touches him (a blocker, E1.13's spears in the game) must be beaten at
      FC_ALONE_R too, else the ride ends. Battle "lost" keeps VIL4h's hammer until the end (owner rule of VIL4h (d)).
      Game: 22:42:45 "hammers E1.10 from its rear", E1.13 (spears) caught him; the ride ended only at 22:43:51.
  (b) VIL5_ESC_ON: the way out.
      - back(): an ended ride leaves him outside the square; he runs back to the outer point of the street he left
        by (the street, not across houses), then VIL4h's square spot as before.
      - run_out(): the general's square spot move runs while an enemy is within VIL4h's contact distance (35 m; game:
        22:43:53, 78 m to the spot, VIL4h ran only beyond 80 m: he walked at 1.2 m/s, 59 -> 37 men).
      - DG1 (twai_disengage): approach() - the executor's move of an attack (status "flanks <enemy>" of attack_from,
        or a PA1 way round on the way to an enemy) starts no withdraw record in a village or siege (field: DG1_REAL as
        before; game: DG1 repeated the hammer's flank
        move to E1.10's rear for 30 s as a "withdraw from E1.13"); goes_on() - at the 30 s cap a unit that still lost
        men in the last 4 s and is still in contact goes on (a re-check instead of the hard cap, owner 07.12.), but only
        while it gets away (the distance to the nearest contact enemy grew VIL5_GAIN_M in LOSS_S); else (into a wall)
        reaim() gives a new escape along the street net (way() with no fight, to the own square or anchor).
  (c) VIL5_WAY_ON, way(): the shared path decision (owner 07.12., step 3) on the street net of the village map
      (twai_village.VillageModel) or the walled city (tac.city), both with twai_streets.locate/path and twai_route.knots
      (they run on the village map as they are). Options: direct (the shortest street way; every enemy standing on it
      is a blocker the mover must beat over the whole move, twai_grpcheck.mover, at VIL5_BLOCK_R 1.5 or the general at
      twai_forecast.FC_ALONE_R 2.0, owner), detour (twai_streets.path with the blockers' streets left out, at most
      twai_streets.SN_MAX_EXTRA_M longer, SN3a's limit), or stay (neither arrives in time, or REPLY1 leaves_open says
      the place he leaves is needed). The faster arriving way wins. Callers: the VIL4h hammer (start and re-check
      every tick of the ride), the DG1 escape re-aim. Logs "VIL5: way ...".
  (d) Points 2 to 4 (owner 07.12., through the existing pieces):
      - brace() (VIL5_BRACE_ON, point 2): a VIL4e square entry holder of rank pikes, hoplites or spears
        (twai_village.holder_rank 0 to 2; swords keep VIL4e's fight) whose enemy is near, not yet touching it and
        coming at it (WS1b: WS1B_STALL_M closer within WS1B_STALL_S, tac.poshist; standing or passing: fight) halts
        where it stands facing that enemy (executor "halt", no move: VIL4e's M1) and receives the charge; touching
        (twai_noretreat.touching) it fights as before. OS1 never gives a VIL1 attack a field line slot.
        Game: A1.6 (Northwest street, spears) attacked E1.6 at 32 m (22:41:38), RP1x "44 m ahead of its line".
      - os1_takes() (VIL5_SIDE_ON, point 3): OS1 (twai_oneside, one attacker per side unless the holder is losing)
        skipped every "VIL1 " group; now VIL1's reserve and rider attacks ("VIL1 reserve/riders <u> on <e>") pass it.
        H4 reliefs stay outside OS1 (the owner's same-angle exception for the reliever). Game: up to 8 units on E1.6.
      - race() (VIL5_QUIET_ON, point 4): VIL4h's quiet-street test for a lent holder: instead of "every enemy within
        200 m bound, none closing within 250 m" an enemy counts only when it can reach the slot (REPLY1 free_at for a
        bound one, then its run) before the holder could be back (lender: from the enemy it relieves against; a lent
        one: from where it is). The near rules (60 m of the outer point, 30 m of the slot) stay. H4 proposes the
        lender, CMD5b (twai_cmdassign.lend_cost) prices it. Game: A1.7 (Southwest street, 150 men) stood 14 min while
        H4 logged "no reliever free" about 25 times.
      - reserve_pick() (VIL5_KEEP_ON, fix 08.12., game 20261208_005524): VIL1 picked its reserve and rider targets
        anew every tick (nearest enemy inside the ring, a gap outnumbered) and OS1 judged them every tick by a
        holder's "losing" that flips; A1.11 went on slot, OS1 hold, attack E1.12, on slot inside 5 s. Now OS1's verdict
        (twai_oneside.side_for) is asked where VIL1 picks: no free side means the next enemy inside or the reserve
        point; the pick is kept VIL5_KEEP_S and longer while the enemy stays a candidate or in contact; OS1's apply
        leaves the kept group alone ("vil5_kept"). A refused enemy is not asked again for VIL5_KEEP_S.
(e) VIL5 fix 09.12. (owner: every move through a settlement, attack and defence, village and walled city, checks the
    enemies on its way while it walks): roll() runs way() in route mode (the rest of the walked knots, not the shortest
    way, so a way round keeps its arrival) every VIL5_RECHECK_S for a walking unit: blockers it beats -> on; one it does
    not beat -> a detour by the street net to the same arrival, else it holds at the last safe knot (at most
    VIL5_HOLD_MAX_S, then the old walk); a detoured walk goes back to a shorter way only when that is VIL5_HYST_K or
    VIL5_HYST_S faster; no change more than once in VIL5_KEEP_S. Hooks: twai_route.Walker.order (Spread siege and
    village attack, Claude's routes, street net) and twai_route.lead (village and city defence walks). Units in melee
    (NR1), DG1 withdraws and a strike at the target are never touched; SN4's rider replans keep their own check.
    Switch VIL5_WAY_ALL_ON (off: the walks as before). State only in the walk records (keys v5*).
Switch VIL5_ON (owner 17.11.: new switches on); off: VIL4h and DG1 exactly as before. Never raises. State tac._vil5.
Log prefix "VIL5: "."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import zlib
import sys

VIL5_ON = True            # owner 07.12.
VIL5_HAMMER_ON = True     # (a) the general's hammer ride through GRP1 (twai_grpcheck.mover)
VIL5_ESC_ON = True        # (b) back by his street, run out of contact, DG1 approach skip and cap re-check
VIL5_WAY_ON = True        # (c) the shared path decision (way)
VIL5_BLOCK_R = 1.5        # owner 07.12.: a blocker on the way is clearly beatable at this ratio (the general: FC_ALONE_R)
VIL5_GAIN_M = 3.0         # orchestrator guess 07.12.: a withdraw past the cap must gain this much distance in LOSS_S
VIL5_BRACE_ON = True      # (d) point 2: spear holders receive the charge
VIL5_SIDE_ON = True       # (d) point 3: VIL1 reserve and rider attacks pass OS1
VIL5_QUIET_ON = True      # (d) point 4: a quiet street by the race of REPLY1 (enemy there before the holder is back)
VIL5_RUN_K = 1.0          # chosen: the general runs to his square spot with an enemy within this x VIL4h's contact (35 m)
VIL5_SAY_S = 20
VIL5_KEEP_ON = True       # fix 08.12.: VIL1 reserve / rider target judged by OS1 once at the pick and kept
VIL5_KEEP_S = 10          # owner 08.12.: no unit changes attack / hold / slot more than once in 10 s
VIL5_WAY_ALL_ON = True    # (e) fix 09.12.: rolling way check of every settlement walk (off: the walks as before)
VIL5_RECHECK_S = 5        # as twai_cavroute.CR_REPLAN_S: the rest of a walk is checked this often (staggered per unit)
VIL5_HYST_K = 0.15        # guess 09.12.: a detoured walk takes a shorter way back only when it is this much faster ...
VIL5_HYST_S = 20.0        # guess 09.12.: ... or this many seconds faster
VIL5_WAIT_S = 60.0        # guess 09.12.: seconds a blocker it does not beat costs the blocked way (for the detour choice)
VIL5_HOLD_MAX_S = 60      # guess 09.12.: a hold at the last safe knot ends after this; the walk then goes on as before
VIL5_AHEAD_M = 150.0      # guess 09.12.: a walk judges the blockers on this many metres of its way ahead (later ones at
                          # a later check: GRP1's forecast span grows with the way, far blockers would count every joiner)
VIL5_STICK_ON = True      # fix 09.12. (village sim): a way decision is kept between re-checks (VIL5_RECHECK_S, hysteresis)
VIL5_SAME_M = 30.0        # guess 09.12.: an end point moved less than this is the same way (the queue slots step 15-25 m)
VIL5_END_M = 40.0        # guess 09.12.: defence walks: enemies this near the slot are the slot's fight, not blockers

LBL = "VIL5: "


from twai_unitq import mod_get as _m


from twai_unitq import xz_pos as _p


from twai_unitq import dist_pt as _d


def mem(tac):
    m = tac.__dict__.get("_vil5")
    if m is None:
        m = tac.__dict__["_vil5"] = {"said": {}, "back": None, "err": set()}
    return m


def _say(tac, key, text, now):
    s = mem(tac)["said"]
    if key in s and 0 <= now - s[key] < VIL5_SAY_S:
        return
    s[key] = now
    tac.log(LBL + text)


def _err(tac, where, ex):
    try:
        e = mem(tac)["err"]
        if where not in e:
            e.add(where)
            tac.log(LBL + "error in %s (%s: %s), old behaviour" % (where, type(ex).__name__, ex))
    except Exception:  # noqa: BLE001
        pass


def _live(foes):
    return [e for e in foes if not e.get("routing") and (e.get("men") or 0) > 0]


# ---------------------------------------------------------------------------------------------- (a) the hammer ride
def hammer_ok(tac, st, g, e, face, mode):
    """(ok, why) of the general's hammer ride on e over the street outer point face. Off or battle lost: (True, None)."""
    if not (VIL5_ON and VIL5_HAMMER_ON) or mode == "lost":
        return True, None
    try:
        FC, NR = _m("twai_forecast"), _m("twai_noretreat")
        v = NR.speed(tac, g) or 0.0
        extra = 2.0 * _d(_p(g), face) / v if (v and face is not None) else 0.0   # out to the street and back in
        ok, why = _m("twai_grpcheck").mover(tac, st, g, e, min_r=FC.FC_ALONE_R, extra_s=extra)
        if not ok:
            return ok, why
        w = way(tac, st, g, _p(e), target=e["id"], who="hammer")   # (c) the way there: blockers at 2.0, or a detour
        if w is not None and w["how"] == "stay":
            return False, "no way to %s (%s)" % (e["id"], w["why"])
        home = _home(tac, model(tac)) if model(tac) is not None else None
        if home is not None:   # point 5: his way back stays open (no fight on it)
            wb = way(tac, st, dict(g, x=e["x"], z=e["z"]), home, fight=False, who="hammer way back")
            if wb is not None and wb["how"] == "stay":
                return False, "no way back from %s (%s)" % (e["id"], wb["why"])
        return True, None
    except Exception as ex:  # noqa: BLE001
        _err(tac, "hammer_ok", ex)
        return True, None


def free_ok():
    """Point 5: with the GRP1 check and the way decision on, VIL4h's "every enemy bound" rule of the normal battle
    state gives way to them (the forecast over the whole ride counts free enemies as joiners)."""
    return bool(VIL5_ON and VIL5_HAMMER_ON and VIL5_WAY_ON)


def ride_plan(tac, st, g, e):
    """{"to", "wps"} of a street detour to e (way() says detour), else {} (VIL4h's exit street as before)."""
    try:
        if not (VIL5_ON and VIL5_HAMMER_ON):
            return {}
        w = way(tac, st, g, _p(e), target=e["id"], who="hammer")
        if not w or w["how"] != "detour" or len(w["pts"]) < 3:
            return {}
        return {"to": tuple(w["pts"][-2]), "wps": [tuple(p) for p in w["pts"][1:-2]]}
    except Exception as ex:  # noqa: BLE001
        _err(tac, "ride_plan", ex)
        return {}


def ride_check(tac, st, g, t, job, foes, mode, face):
    """Why the running ride ends, or None: a blocker touching him that he does not beat at FC_ALONE_R, or (before the
    hit) the target no longer passes hammer_ok."""
    if not (VIL5_ON and VIL5_HAMMER_ON) or mode == "lost":
        return None
    try:
        FC, NR = _m("twai_forecast"), _m("twai_noretreat")
        for b in NR.touching(g, [f for f in _live(foes) if f["id"] != t["id"]]):
            ok, why = _m("twai_grpcheck").mover(tac, st, g, b, min_r=FC.FC_ALONE_R)
            if not ok:
                return "%s blocks his way (%s)" % (b["id"], why)
        if job.get("hit") is None:
            ok, why = hammer_ok(tac, st, g, t, face, mode)
            if not ok:
                return "the whole ride no longer passes (%s)" % why
        return None
    except Exception as ex:  # noqa: BLE001
        _err(tac, "ride_check", ex)
        return None


# ---------------------------------------------------------------------------------------------- (b) the way out
def ended(tac, g, x, plaza, now):
    """Note the street he left by when a ride ends outside the square (back() runs him in by it)."""
    if not (VIL5_ON and VIL5_ESC_ON) or x is None:
        return
    if _d(_p(g), plaza) > _d(x["face"], plaza) - 10.0:
        mem(tac)["back"] = {"exit": x["e"], "t0": now}


def back(tac, st, g, ents, plaza, foes, now):
    """Group dict (move, run) to the outer point of the street he left by, or None (inside, or nothing noted)."""
    if not (VIL5_ON and VIL5_ESC_ON):
        return None
    try:
        lm = mem(tac)
        b = lm.get("back")
        if b is None:
            return None
        x = next((y for y in ents if y["e"] == b["exit"]), None)
        if x is None or _d(_p(g), x["face"]) < _m("twai_vildef").VIL4H_OUT_M or _d(_p(g), plaza) <= _d(x["face"], plaza) - 10.0:
            lm["back"] = None
            return None
        _say(tac, ("back", g["id"]), "general %s runs back to the square by the %s (its outer point first, not across "
                                     "the houses)" % (g["id"], x["name"]), now)
        return {"_name": "general back %s" % g["id"], "task": "move", "to": list(x["face"]), "face": list(plaza),
                "run": True}
    except Exception as ex:  # noqa: BLE001
        _err(tac, "back", ex)
        return None


def run_out(tac, g, foes, cm):
    """True: the general's square spot move runs (an enemy within VIL5_RUN_K x VIL4h contact (cm) of him)."""
    if not (VIL5_ON and VIL5_ESC_ON):
        return False
    try:
        return any(_d(_p(e), _p(g)) < VIL5_RUN_K * cm for e in _live(foes))
    except Exception as ex:  # noqa: BLE001
        _err(tac, "run_out", ex)
        return False


def approach(com, uid):
    """DG1 start skip (village or siege only; the field keeps DG1_REAL): the executor's move of an attack
    (attack_from flank move or a PA1 way round to an enemy)."""
    if not (VIL5_ON and VIL5_ESC_ON):
        return False
    try:
        if ((getattr(getattr(com, "tac", None), "battle", None) or {}).get("kind")) != "siege":
            return False   # field: DG1_REAL as before (a village counts as DG1 field: kind siege, no walled model)
        s = str(((getattr(com.ex, "status", None) or {}).get(uid)) or "")
        return s.startswith("flanks ") or (s.startswith("PA1:") and " on the way to E" in s)
    except Exception:  # noqa: BLE001
        return False


def _gain(tac, uid, nd, now):
    """Metres the unit gained from its nearest contact enemy over the last LOSS_S seconds (None: no history yet)."""
    h = mem(tac).setdefault("dist", {}).setdefault(uid, [])
    if nd is not None:
        h.append((now, nd))
    LS = _m("twai_disengage").LOSS_S
    del h[:max(0, len(h) - 12)]
    old = [d for t, d in h if now - t >= LS]
    return (nd - old[-1]) if (old and nd is not None) else None


def goes_on(com, uid, men_lost, margin, now, nd=None):
    """DG1 cap re-check: True while the unit still lost men in the last 4 s, is still in contact (margin < 0) and gets
    away (gained VIL5_GAIN_M from its nearest contact enemy in LOSS_S; no history yet counts as getting away)."""
    if not (VIL5_ON and VIL5_ESC_ON):
        return False
    try:
        tac = getattr(com, "tac", None)
        g = _gain(tac, uid, nd, now) if tac is not None else None
        if men_lost > 0 and margin < 0 and g is not None and g < VIL5_GAIN_M:
            return False   # no way out on this line (a wall): the cap ends it, reaim() gives a new escape
        if men_lost > 0 and margin < 0:
            tac = getattr(com, "tac", None)
            if tac is not None:
                _say(tac, ("dg1", uid), "DG1 cap: %s still loses men in contact, the withdraw goes on (re-check every "
                                        "2 s instead of the 30 s cap)" % uid, now)
            return True
        return False
    except Exception:  # noqa: BLE001
        return False


def reaim(com, st, u, rec, now):
    """DG1: a new escape move (order tuple) along the street net away from the contact enemies, or None. Used when
    the withdraw makes no way (goes_on False with men still dropping in contact)."""
    if not (VIL5_ON and VIL5_ESC_ON and VIL5_WAY_ON):
        return None
    try:
        tac = getattr(com, "tac", None)
        c = model(tac)
        if c is None:
            return None
        home = _home(tac, c)
        if home is None:
            return None
        w = way(tac, st, u, home, fight=False, who="DG1 escape")
        if not w or w["how"] == "stay" or len(w["pts"]) < 2:
            return None
        p = w["pts"][1]
        _say(tac, ("reaim", u["id"]), "DG1 escape of %s makes no way (into a wall?): re-aimed along the street net "
                                      "to (%d, %d) (%s)" % (u["id"], round(p[0]), round(p[1]), w["how"]), now)
        return ("move", float(p[0]), float(p[1]), "run", 0.0, None)
    except Exception as ex:  # noqa: BLE001
        _err(tac, "reaim", ex)
        return None


# ---------------------------------------------------------------------------------------------- (c) the way decision
def model(tac):
    """The street net map: the village map in a VIL1 battle, else the walled city map, else None."""
    try:
        vs = _m("twai_village").state(tac)
        m = vs.get("model") if isinstance(vs, dict) else None
        if m is not None and getattr(m, "nodes", None):
            return m
    except Exception:  # noqa: BLE001
        pass
    c = getattr(tac, "city", None)
    return c if c is not None and getattr(c, "nodes", None) else None


def _home(tac, c):
    p = getattr(c, "plaza", None)
    if p is not None:
        return (float(p[0]), float(p[1]))
    a = getattr(tac, "anchor", None)
    return (float(a[0]), float(a[1])) if a else None


def _src(c, p):
    """Start nodes {node: metres} of a point (its node, the two ends of its street, or None)."""
    STR = _m("twai_streets")
    loc = STR.locate(c, p)
    if loc is None:
        return None
    if loc[0] == "n":
        return {loc[1]: 0.0}
    e = next((x for x in STR.edges(c) if x["id"] == loc[1]), None)
    if e is None:
        return None
    return {n: _d(p, tuple(c.nodes[n]["c"])) for n in (e["a"], e["b"]) if n in c.nodes}


def _dst(c, p):
    STR = _m("twai_streets")
    loc = STR.locate(c, p)
    if loc is None:
        return None
    if loc[0] == "n":
        return loc[1]
    e = next((x for x in STR.edges(c) if x["id"] == loc[1]), None)
    if e is None:
        return None
    return min((e["a"], e["b"]), key=lambda n: _d(p, tuple(c.nodes[n]["c"])) if n in c.nodes else 1e9)


def _on(e, f):
    STR, RT = _m("twai_streets"), _m("twai_route")
    return STR.edge_dist(e, _p(f)) <= max(RT.RT_BLOCK_SIDE_M, (e.get("width") or 0.0) / 2.0)


def way(tac, st, u, dst, deadline=None, fight=True, leave=False, who="", target=None, route=None, c=None, excl=(),
        back=False, quiet=False, pull=False):
    """The shared path decision (see _way1). VIL5 fix 09.12. (village sim Beneventum, A1.6 t=321..338): the VIL4d queue
    asks every tick, and a unit on the border of a street and an area was located on the one and the other in turn,
    so the shortest way flipped every tick between a direct way and a 300 m way round. Now (VIL5_STICK_ON) a way to
    the same end (within VIL5_SAME_M, same caller, fight and target) is kept while the fresh decision says the same
    (how, blockers): between re-checks (every VIL5_RECHECK_S) its rest is returned; at a re-check the kept rest is judged in route mode (its blockers, a
    way round when blocked) and a new way replaces it only when VIL5_HYST_K / VIL5_HYST_S faster. Route mode (roll)
    and a "stay" are never kept. Off: every call as before."""
    kw = dict(deadline=deadline, fight=fight, leave=leave, who=who, target=target, c=c, excl=excl, quiet=quiet, pull=pull)
    if route is not None or not (VIL5_ON and VIL5_WAY_ON and VIL5_STICK_ON):
        return _way1(tac, st, u, dst, route=route, back=back, **kw)
    try:
        return _sticky(tac, st, u, dst, kw)
    except Exception as ex:  # noqa: BLE001
        _err(tac, "way keep", ex)
        return _way1(tac, st, u, dst, **kw)


def _rest(u, pts, dst):
    """The rest of a kept way from the unit: knots it reached (within RT_KNOT_MIN_M, a little more than the executor's
    25 m, so a knot at 25 m is never reached and lost in turn) or passed left out, the unit first, the new end last."""
    p, K, near = _p(u), [tuple(q) for q in pts[1:-1]], _m("twai_route").RT_KNOT_MIN_M
    while K and (_d(p, K[0]) <= near or len(K) == 1 and _d(p, tuple(dst)) < _d(K[0], tuple(dst))
                 or len(K) > 1 and _d(p, K[1]) < _d(K[0], K[1])):
        K.pop(0)
    return [p] + K + [tuple(dst)]


def _sticky(tac, st, u, dst, kw):
    now = st.get("tick") or 0
    keep = mem(tac).setdefault("keep", {})
    key = (u["id"], kw["who"], bool(kw["fight"]), kw["target"])
    r = keep.get(key)
    new = _way1(tac, st, u, dst, **kw)
    sig = None if new is None else (new["how"], tuple(sorted(new.get("blk0") or ())))
    if r is not None and (_d(r["dst"], dst) > VIL5_SAME_M or not 0 <= now - r["t"] <= 3 * VIL5_RECHECK_S
                          or sig != r["sig"]):
        r = keep.pop(key, None) and None   # another end, an old memory or a real change (how, blockers): fresh
    if new is None or new["how"] == "stay" or r is None:
        if new is not None and new["how"] != "stay":
            keep[key] = {"dst": tuple(dst), "t": now, "sig": sig, "out": new}
        else:
            keep.pop(key, None)
        return new
    rest = _rest(u, r["out"]["pts"], dst)
    r["out"] = dict(r["out"], pts=rest)                     # a reached knot stays left out
    if now - r["t"] < VIL5_RECHECK_S:                       # between re-checks: the kept way, its rest
        return dict(r["out"])
    old = _way1(tac, st, u, dst, route=rest[1:], back=True, **dict(kw, quiet=True))
    same = [tuple(map(round, q)) for q in new["pts"][1:2]] == [tuple(map(round, q)) for q in rest[1:2]]
    if old is not None and old["how"] != "stay" and not same and not (
            new["t"] <= old["t"] * (1.0 - VIL5_HYST_K) or new["t"] <= old["t"] - VIL5_HYST_S):
        new = old                                           # the kept way stays (hysteresis, no flip-flop)
    keep[key] = {"dst": tuple(dst), "t": now, "sig": sig, "out": new}
    return new


def _way1(tac, st, u, dst, deadline=None, fight=True, leave=False, who="", target=None, route=None, c=None, excl=(),
          back=False, quiet=False, pull=False):
    """The shared path decision for u to the point dst: {"how": "direct"|"detour"|"stay", "pts": street points
    (twai_route.knots from u's spot), "L": metres, "t": seconds, "blk": blocker ids, "why": text}, or None (no street
    net map, switch off, an error: the caller as before). fight False: blockers are never fought (escapes).
    target: the enemy the move goes for (never a blocker).
    VIL5 fix 09.12. (roll): route = the points u still walks (the last one dst): "direct" is that route (its blockers
    on the walked lines), a detour must reach the same end and costs less than the blocked route with VIL5_WAIT_S per
    blocker not beaten; back True (a walk detoured before): a free shorter way is taken when VIL5_HYST_K / VIL5_HYST_S
    faster. Extra keys "bad" (not beaten), "r" {blocker: ratio}, "via" (a node of the new way), "es" (its edges).
    c: the street map of the walk (default model(tac)); excl: enemy ids that are no blockers; quiet: no log line;
    pull: a new way is cut short where the straight line is free (twai_route._pull, the defence walks)."""
    if not (VIL5_ON and VIL5_WAY_ON):
        return None
    try:
        c = c if c is not None else model(tac)
        if c is None:
            return None
        STR, RT, NR, FC = _m("twai_streets"), _m("twai_route"), _m("twai_noretreat"), _m("twai_forecast")
        T = _m("twai_tactics")
        src, dn = _src(c, _p(u)), _dst(c, dst)
        if route is not None:       # a walk may start or end a little off the net (as twai_route.def_way)
            if not src:
                n = c.node_at(_p(u)[0], _p(u)[1], near_m=RT.RT_DEF_NODE_M)
                src = {n: _d(_p(u), tuple(c.nodes[n]["c"]))} if n is not None else None
            if dn is None:
                dn = c.node_at(dst[0], dst[1], near_m=RT.RT_DEF_NODE_M)
        if not src or dn is None:
            return None
        v = NR.speed(tac, u) or 3.0
        now = st.get("tick") or 0
        skip = set(excl or ()) | {target or ""}
        foes = [f for f in _live(tac.foes(st)) if f.get("visible") is not False and f["id"] not in skip]
        gen = bool(tac.is_general(u))
        need = FC.FC_ALONE_R if gen else VIL5_BLOCK_R
        rider = T.is_cav(tac.db.role_of(u))

        def plan(r):
            if r is None:
                return None
            L, es = r
            if es and es[0].get("frm") in c.nodes:
                L += _d(_p(u), tuple(c.nodes[es[0]["frm"]]["c"]))   # from the unit to the first node
            blk = sorted({f["id"] for f in foes for e in es if _on(e, f)})
            return L, es, blk

        if route is not None:
            P = [_p(u)] + [tuple(q) for q in route]
            L1, es1 = sum(_d(a, b) for a, b in zip(P, P[1:])), None
            near, run = [], 0.0
            for a, b in zip(P, P[1:]):          # the lines within VIL5_AHEAD_M of the way ahead
                if run > VIL5_AHEAD_M:
                    break
                near.append((a, b))
                run += _d(a, b)
            blk1 = sorted({f["id"] for f in foes for a, b in near if STR._seg_d(_p(f), a, b) <= RT.RT_BLOCK_SIDE_M})
        else:
            d = plan(STR.path(c, src, dn))
            if d is None:
                return None
            L1, es1, blk1 = d
        by = {f["id"]: f for f in foes}
        bad, rr = [], {}
        if blk1:
            if not fight:
                bad = list(blk1)
            else:
                for b in blk1:
                    o = {}
                    ok, why = _m("twai_grpcheck").mover(tac, st, u, by[b], min_r=need, rider=rider, out=o)
                    rr[b] = o.get("r")
                    if not ok:
                        bad.append(b)
        t1 = L1 / v + (FC.FC_FIGHT_S * len(blk1) if (blk1 and fight) else 0.0)
        opts = []
        if not bad and (deadline is None or t1 <= deadline):
            opts.append(("direct", L1, t1, es1, blk1))
        if blk1 or (route is not None and back):
            if route is None:
                avoid = {e["id"] for e in STR.edges(c) for f in foes if f["id"] in blk1 and _on(e, f)}
            else:           # a new way of a walk passes no enemy, the target's front included (a way round), but
                last = STR.locate(c, tuple(route[-2])) if len(route) >= 2 else None    # its front on the arrival street
                keep = {last[1]} if last is not None and last[0] == "e" else set()
                avoid = {e["id"] for e in STR.edges(c) for f in _live(tac.foes(st)) if f.get("visible") is not False
                         and _on(e, f) and not (e["id"] in keep and f["id"] in skip)}
            r2 = plan(STR.path(c, src, dn, avoid=avoid))
            if r2 is not None and route is not None:    # a walk is measured on its knots (area centres included)
                q2 = RT.knots(c, r2[1], first=_p(u))[1:] + [tuple(dst)]
                q2 = [_p(u)] + (RT._pull(c, _p(u), q2) if pull else q2)
                r2 = (sum(_d(a, b) for a, b in zip(q2, q2[1:])),) + tuple(r2[1:])
            if r2 is not None and not r2[2] and r2[0] - L1 <= STR.SN_MAX_EXTRA_M:
                t2 = r2[0] / v
                if route is None:
                    ok2 = deadline is None or t2 <= deadline
                elif bad:           # away from a blocker it does not beat: cheaper than waiting it out
                    ok2 = t2 < L1 / v + VIL5_WAIT_S * len(bad)
                else:               # back to a shorter way only when clearly faster (hysteresis, no flip-flop)
                    ok2 = back and bool(opts) and (t2 <= t1 * (1.0 - VIL5_HYST_K) or t2 <= t1 - VIL5_HYST_S)
                if ok2:
                    opts.append(("detour", r2[0], t2, r2[1], []))
        lv = _m("twai_reply").leaves_open(tac, st, u, now) if leave else None
        if lv or not opts:
            why = lv or ("blockers %s not beaten at %.1f%s" % ("+".join(bad), need, "" if fight else " (no fight)")
                         if bad else "too late (%.0f s over %.0f s)" % (t1, deadline or 0.0))
            out = {"how": "stay", "pts": [], "L": L1, "t": t1, "blk": blk1, "why": why}
        else:
            how, L, t, es, blk = min(opts, key=lambda o: o[2])
            if how == "direct" and route is not None:
                pts = list(P)
            elif route is not None:
                pts = list(q2)
            else:
                pts = RT.knots(c, es, first=_p(u)) + [tuple(dst)]
            out = {"how": how, "pts": pts, "L": L, "t": t, "blk": blk, "why": "", "es": es}
            if how == "detour" and es:
                out["via"] = es[len(es) // 2]["frm"]
        out["bad"], out["r"], out["blk0"], out["L0"] = bad, rr, blk1, L1
        if not quiet:
            _say(tac, ("way", u["id"], out["how"], tuple(out["blk"])), "way %s%s to (%d, %d): %s, %.0f m, %.0f s%s%s" % (
                u["id"], " (%s)" % who if who else "", round(dst[0]), round(dst[1]), out["how"], out["L"], out["t"],
                " over %s" % "+".join(out["blk"]) if out["blk"] and out["how"] == "direct" else "",
                " (%s)" % out["why"] if out["why"] else ""), now)
        return out
    except Exception as ex:  # noqa: BLE001
        _err(tac, "way", ex)
        return None


# ---------------------------------------------------------------------------------------------- (d) points 2 to 4
def brace(tac, u, e, x, now):
    """Point 2: group fields that make the spear holder u receive e (hold, facing e), or None (as before)."""
    if not (VIL5_ON and VIL5_BRACE_ON) or e is None:
        return None
    try:
        V, NR = _m("twai_village"), _m("twai_noretreat")
        rk = V.holder_rank(tac, u)
        if rk is None or rk > 2 or NR.touching(u, [e]):
            return None
        BR = _m("twai_brace")   # WS1b's closing rule: the enemy came WS1B_STALL_M closer within WS1B_STALL_S
        ph = [q for q in ((getattr(tac, "poshist", None) or {}).get(e["id"]) or []) if now - q[0] <= BR.WS1B_STALL_S]
        if not ph or _d((ph[0][1], ph[0][2]), _p(u)) - _d(_p(e), _p(u)) < BR.WS1B_STALL_M:
            return None   # not coming at it (standing or passing by): VIL4e's fight as before
        _say(tac, ("brace", u["id"], e["id"]), "%s (%s) holds the %s and receives %s (%.0f m) instead of charging" % (
            u["id"], V.HOLDER_WORD[rk], x["name"], e["id"], _d(_p(u), _p(e))), now)
        return {"task": "halt", "face": [float(e["x"]), float(e["z"])]}   # the executor's hold where it stands (M1)
    except Exception as ex:  # noqa: BLE001
        _err(tac, "brace", ex)
        return None


def os1_takes(g):
    """Point 3: True when OS1 judges this VIL1 group (a reserve or rider attack on an enemy)."""
    if not (VIL5_ON and VIL5_SIDE_ON):
        return False
    n = str(g.get("name") or "")
    return n.startswith(("VIL1 reserve ", "VIL1 riders ")) and " on " in n and not g.get("vil5_kept")


def race(tac, st, x, foes, own, back_s):
    """Point 4: (enemy, text) of an enemy that reaches the slot of entry x before the holder could be back (back_s
    seconds), or None. Bound enemies start at REPLY1 free_at (never: skipped)."""
    NR, RP = _m("twai_noretreat"), _m("twai_reply")
    live = [o for o in own if not TRIP.rt(o, "T01-582", "twai_vil5.race")]
    for f in _live(foes):
        if f.get("visible") is False:
            continue
        vf = NR.speed(tac, f)
        if not vf:
            continue
        fa = 0.0
        if NR.touching(f, live):
            fa = RP.free_at(tac, st, f, live) if RP.REPLY1_ON else None
            if fa is None or fa >= RP.REPLY1_BOUND_S:
                continue
        eta = fa + _d(_p(f), x["slot"]) / vf
        if eta <= back_s:
            return f, "%s can reach it in %.0f s, the holder needs %.0f s back" % (f["id"], eta, back_s)
    return None


def quiet_on():
    return bool(VIL5_ON and VIL5_QUIET_ON)


def keep_on():
    return bool(VIL5_ON and VIL5_SIDE_ON and VIL5_KEEP_ON)


def reserve_pick(tac, st, s, u, prop, inside, foes, how, ok, now):
    """Fix 08.12. (VIL5_KEEP_ON): the target of a VIL1 reserve or rider, decided once with OS1 and kept.
    prop: VIL1's own pick (or None), inside: VIL1's enemies inside the ring, how: its attack_from, ok(e): VIL3's
    rider check for another enemy. Returns (enemy or None, attack_from); None: the reserve point (a real hold)."""
    try:
        OS = _m("twai_oneside")
        uid = u["id"]
        keep, refused = s.setdefault("v5keep", {}), s.setdefault("v5refused", {})
        live = {e["id"]: e for e in foes if not e.get("routing") and (e.get("men") or 0) > 0}
        if s.get("v5now") != now:   # a new tick (the game may skip seconds at a higher speed)
            s["v5prev"], s["v5now"] = s.get("v5now"), now
        rec = keep.get(uid)
        if rec and rec["seen"] in (now, s["v5prev"]) and rec["e"] in live:   # a reserve last tick too, enemy alive
            e = live[rec["e"]]
            cand = {x["id"] for x in inside} | ({prop["id"]} if prop else set())
            tch = _m("twai_noretreat").touching(u, foes)
            if (not tch or e in tch) and (now - rec["t"] < VIL5_KEEP_S or e["id"] in cand or e in tch):
                # contact with another enemy is a real change (never walk out of melee: VIL4e M1): a new pick
                rec["seen"] = now
                OS.note(tac, st, u, e, rec["how"], foes)
                return e, rec["how"]
        cands = [prop] if prop else []
        if prop:
            cands += sorted((x for x in inside if x["id"] != prop["id"] and x["id"] in live),
                            key=lambda x: _d(_p(x), _p(u)))
        for e in cands:
            r = refused.get((uid, e["id"]))
            if r is not None and 0 <= now - r < VIL5_KEEP_S or (e is not prop and not ok(e)):
                continue
            go, h2 = OS.side_for(tac, st, u, e, how, foes)
            if go:
                keep[uid] = {"e": e["id"], "how": h2, "t": now, "seen": now}
                return e, h2
            refused[(uid, e["id"])] = now
            _say(tac, ("keep", uid, e["id"]), "%s is not sent at %s (OS1: no free side, its holder is not losing), "
                 "decided for %d s" % (uid, e["id"], VIL5_KEEP_S), now)
        keep.pop(uid, None)
        return None, None
    except Exception as ex:  # noqa: BLE001
        _err(tac, "reserve_pick", ex)
        return prop, how


# ---------------------------------------------------------------------------------------------- (e) rolling way check
def _name(c, p):
    """A short place for the log: n<node>, s<street> or (x, z)."""
    try:
        loc = _m("twai_streets").locate(c, p)
    except Exception:  # noqa: BLE001
        loc = None
    if loc is not None and loc[1] is not None:
        return ("n%s" if loc[0] == "n" else "s%s") % (loc[1],)
    return "(%d, %d)" % (round(p[0]), round(p[1]))


def _due(rec, uid, now):
    t = rec.get("v5t")
    if t is None:           # staggered per unit: 20 walkers do not all check on one tick (first check in 1 to 5 s)
        t = rec["v5t"] = now - zlib.crc32(str(uid).encode()) % VIL5_RECHECK_S - 0.5   # .5: never a check's tick
    if now - t < VIL5_RECHECK_S:
        return False
    rec["v5t"] = now
    return True


def _hold_pt(here, pts, bad, prev):
    """The last safe knot: the start of the first walked line a blocker it does not beat stands on, when that is
    RT_BLOCK_AHEAD_M clear of it; else where it stands, or the knot before when that is farther from the blocker."""
    STR, RT = _m("twai_streets"), _m("twai_route")
    P = [tuple(here)] + [tuple(q) for q in pts]
    i = next((j for j, (a, b) in enumerate(zip(P, P[1:]))
              if any(STR._seg_d(f, a, b) <= RT.RT_BLOCK_SIDE_M for f in bad)), 0)

    def gap(p):
        return min(_d(p, f) for f in bad) if bad else 1e9
    hp = P[i]
    if gap(hp) < RT.RT_BLOCK_AHEAD_M:
        hp = P[0]
        if prev is not None and gap(tuple(prev)) > gap(hp):
            hp = tuple(prev)
    return hp


def roll(tac, st, u, pts, rec, c, target=None, excl=(), prev=None, to="", detour=True, pull=False):
    """(e) The rolling way check of walking unit u (rec: the record of its walk; pts: the points it still walks, the
    last one its end; c: the street map). None = walk on; ("detour", points without u's spot, True); ("hold", point,
    new: True on the tick the hold starts). detour False: a blocked way only holds (Claude's "via" routes)."""
    if not (VIL5_ON and VIL5_WAY_ALL_ON) or c is None or not pts or rec.get("v5off"):
        return None
    now, uid, here = st.get("tick") or 0, u["id"], _p(u)
    hold = rec.get("v5hold")
    if hold is not None and now - hold[1] > VIL5_HOLD_MAX_S:
        rec["v5hold"], rec["v5off"], rec["v5chg"] = None, True, now
        _say(tac, ("roll", uid, "cap"), "%s way to %s: held %d s at %s, the walk goes on as before" % (
            uid, to, now - hold[1], _name(c, hold[0])), now)
        return None
    foes = [f for f in _live(tac.foes(st)) if f.get("visible") is not False]
    if hold is not None and not any(f["id"] in hold[2] for f in foes):
        rec["v5hold"], hold = None, None         # the blockers it held for are gone (routed, dead, unseen): on at once
        _say(tac, ("roll", uid, "free"), "%s way to %s: its blockers are gone -> on" % (uid, to), now)
    if not _due(rec, uid, now):
        return ("hold", hold[0], False) if hold is not None else None
    T, RT = _m("twai_tactics"), _m("twai_route")
    near = any(_d(here, _p(f)) <= T.CONTACT for f in foes)
    hit = target is not None and _d(here, _p(target)) <= RT.RT_STRIKE_M
    if near or hit or uid in _m("twai_disengage").withdrawing(tac, now):
        rec["v5hold"] = None     # melee (NR1), the strike at its target, a DG1 withdraw: not this check's business
        return None
    w = way(tac, st, u, tuple(pts[-1]), target=target["id"] if target else None, route=pts, c=c, excl=excl,
            back=bool(rec.get("v5det")), quiet=True, pull=pull)
    if w is None:
        rec["v5hold"] = None
        return None
    how, by = w["how"], {f["id"]: f for f in foes}
    if how == "detour" and not detour:
        how = "stay" if w["bad"] else "direct"
    ok_chg = now - rec.get("v5chg", -10 ** 6) >= VIL5_KEEP_S
    bt = ", ".join("blocker %s %s %.1f" % (b, "not beaten" if b in w["bad"] else "beaten", w["r"].get(b) or 0.0)
                   for b in w["blk0"]) or "way free"
    if how == "direct":
        if hold is not None:
            if not ok_chg:
                return ("hold", hold[0], False)
            rec["v5hold"], rec["v5chg"] = None, now
            _say(tac, ("roll", uid, "on"), "%s way to %s: %s -> on (hold at %s ends)" % (
                uid, to, bt, _name(c, hold[0])), now)
        elif w["blk0"]:
            _say(tac, ("roll", uid, "on", tuple(w["blk0"])), "%s way to %s: %s -> on" % (uid, to, bt), now)
        return None
    if not ok_chg:
        return ("hold", hold[0], False) if hold is not None else None
    if how == "detour":
        new = [tuple(q) for q in w["pts"][1:]]
        if len(new) >= 2 and _d(new[-2], new[-1]) < RT.RT_KNOT_MIN_M:
            new.pop(-2)                              # the end node and the end point: one knot
        rec["v5det"], rec["v5hold"], rec["v5chg"] = True, None, now
        _say(tac, ("roll", uid, "detour"), "%s way to %s: %s -> %s via %s (%+.0f m)" % (
            uid, to, bt, "detour" if w["bad"] else "shorter way", _name(c, tuple(c.nodes[w["via"]]["c"]))
            if w.get("via") in c.nodes else "the street net", w["L"] - w["L0"]), now)
        return ("detour", new, True)
    if hold is not None:
        return ("hold", hold[0], False)
    hp = _hold_pt(here, pts, [_p(by[b]) for b in w["bad"] if b in by], prev)
    rec["v5hold"], rec["v5chg"] = (hp, now, set(w["bad"])), now
    _say(tac, ("roll", uid, "hold"), "%s way to %s: %s -> holds at %s" % (uid, to, bt, _name(c, hp)), now)
    return ("hold", hp, True)


def walk_check(tac, st, u, r, e, mode=True):
    """(e) Hook of twai_route.Walker.order after the knot step (r: the walker record, e: its target): None = walk on (a
    detour already replaced r["knots"]), else the point to hold at. mode False: off (SN4's replan rides); "hold": no
    detour (Claude's "via" route)."""
    if not (VIL5_ON and VIL5_WAY_ALL_ON) or not mode or r.get("strike"):
        return None
    try:
        c = getattr(tac, "city", None)        # the walker's map (a village attack: the village through _TacView)
        c = c if c is not None and getattr(c, "nodes", None) else model(tac)
        K, k = r["knots"], r["k"]
        if k >= len(K):
            return None
        res = roll(tac, st, u, [tuple(q) for q in K[k:]], r, c, target=e, excl=set(r.get("alt") or ()) | {r["eid"]},
                   prev=K[k - 1] if k > 0 else None, to=e["id"], detour=mode is True)
        if res is None:
            return None
        if res[0] == "detour":
            r["knots"], r["k"], r["chk"], r["tries"], r["blk"] = res[1], 0, None, 0, None
            return None
        r["chk"], r["blk"] = None, None
        return res[1]
    except Exception as ex:  # noqa: BLE001
        _err(tac, "walk_check", ex)
        return None


def lead_check(tac, st, u, r, k, c):
    """(e) Hook of twai_route.lead (r: the defence walk record of tac._rtdef, k its knot, c the map): None = walk on,
    ("hold", point, new) or ("new", None, True) after a detour replaced r["pts"] (knot 0)."""
    if not (VIL5_ON and VIL5_WAY_ALL_ON):
        return None
    try:
        K = r.get("pts") or []
        rest = [tuple(q) for q in K[k:]]
        if not rest:
            return None
        dst, now = rest[-1], st.get("tick") or 0
        excl = {f["id"] for f in tac.foes(st) if _d(_p(f), dst) <= VIL5_END_M}
        res = roll(tac, st, u, rest, r, c, excl=excl, prev=tuple(K[k - 1]) if k > 0 else None,
                   to="(%d, %d)" % (round(dst[0]), round(dst[1])), pull=True)
        if res is None:
            return None
        if res[0] == "hold":
            r["chk"], r["end"] = None, max(r["end"], now + 20)     # a hold does not use up the walk's time
            return res
        pts = list(res[1])
        L = sum(_d(a, b) for a, b in zip([_p(u)] + pts[:-1], pts))
        r["pts"], r["k"], r["L"], r["chk"] = pts, 0, L, None
        r["end"] = max(r["end"], now + L / (_m("twai_noretreat").speed(tac, u) or 3.0) * _m("twai_streets").SN_SLACK + 20)
        return ("new", None, True)
    except Exception as ex:  # noqa: BLE001
        _err(tac, "lead_check", ex)
        return None
