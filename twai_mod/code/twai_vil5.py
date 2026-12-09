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
Switch VIL5_ON (owner 17.11.: new switches on); off: VIL4h and DG1 exactly as before. Never raises. State tac._vil5.
Log prefix "VIL5: "."""
import math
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

LBL = "VIL5: "


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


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


def way(tac, st, u, dst, deadline=None, fight=True, leave=False, who="", target=None):
    """The shared path decision for u to the point dst: {"how": "direct"|"detour"|"stay", "pts": street points
    (twai_route.knots from u's spot), "L": metres, "t": seconds, "blk": blocker ids, "why": text}, or None (no street
    net map, switch off, an error: the caller as before). fight False: blockers are never fought (escapes).
    target: the enemy the move goes for (never a blocker)."""
    if not (VIL5_ON and VIL5_WAY_ON):
        return None
    try:
        c = model(tac)
        if c is None:
            return None
        STR, RT, NR, FC = _m("twai_streets"), _m("twai_route"), _m("twai_noretreat"), _m("twai_forecast")
        T = _m("twai_tactics")
        src, dn = _src(c, _p(u)), _dst(c, dst)
        if not src or dn is None:
            return None
        v = NR.speed(tac, u) or 3.0
        now = st.get("tick") or 0
        foes = [f for f in _live(tac.foes(st)) if f.get("visible") is not False and f["id"] != (target or "")]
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

        d = plan(STR.path(c, src, dn))
        if d is None:
            return None
        L1, es1, blk1 = d
        by = {f["id"]: f for f in foes}
        bad = []
        if blk1:
            if not fight:
                bad = list(blk1)
            else:
                for b in blk1:
                    ok, why = _m("twai_grpcheck").mover(tac, st, u, by[b], min_r=need, rider=rider)
                    if not ok:
                        bad.append(b)
        t1 = L1 / v + (FC.FC_FIGHT_S * len(blk1) if (blk1 and fight) else 0.0)
        opts = []
        if not bad and (deadline is None or t1 <= deadline):
            opts.append(("direct", L1, t1, es1, blk1))
        if blk1:
            avoid = {e["id"] for e in STR.edges(c) for f in foes if f["id"] in blk1 and _on(e, f)}
            r2 = plan(STR.path(c, src, dn, avoid=avoid))
            if r2 is not None and not r2[2] and r2[0] - L1 <= STR.SN_MAX_EXTRA_M:
                t2 = r2[0] / v
                if deadline is None or t2 <= deadline:
                    opts.append(("detour", r2[0], t2, r2[1], []))
        lv = _m("twai_reply").leaves_open(tac, st, u, now) if leave else None
        if lv or not opts:
            why = lv or ("blockers %s not beaten at %.1f%s" % ("+".join(bad), need, "" if fight else " (no fight)")
                         if bad else "too late (%.0f s over %.0f s)" % (t1, deadline or 0.0))
            out = {"how": "stay", "pts": [], "L": L1, "t": t1, "blk": blk1, "why": why}
        else:
            how, L, t, es, blk = min(opts, key=lambda o: o[2])
            pts = RT.knots(c, es, first=_p(u)) + [tuple(dst)]
            out = {"how": how, "pts": pts, "L": L, "t": t, "blk": blk, "why": ""}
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
    live = [o for o in own if not o.get("routing")]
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
