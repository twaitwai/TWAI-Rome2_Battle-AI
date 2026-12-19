"""twai_cavcycle.py - F5 + H3 merged: cavalry cycle charge and disengage, foot back to its line spot (switch F5_ON in
twai_tactics.py). Owner rules 17.11. (twai_dev/docs/Entscheidungen_BlockA.md "F5 + H3 merged").

1. Chasers (open finding "the hammer cycle attacks only about 27 % of the time", session 20261111_143422): the old
   Tactician.chaser_threat made every free foot unit within CHASER_IN that faced the hammer a chaser. All 65 lure
   readings of that battle were slow foot (Greek Citizens 4.0 m/s, archers) against riders of 6 to 7.5 m/s; each lure
   ran its 20 s, fed the guard counter (target blocked 60 s) and forced a new arc. chaser_threat() replaces it: enemy
   cavalry is always a chaser, missile foot never (it is prey), other foot only when it is faster than the rider
   (json speed_run, unknown = no chaser; the NR1c rule).
2. Cavalry cycle (shock, melee and javelin cavalry by json role; not the general, H5 leads him): in contact (NR1
   touching) for F5_CONTACT_S or with an own H1 break score of F5_BREAK or more, the rider runs F5_OUT_M away from the
   enemy, bent toward the own foot when that lies on its side (a hammer in the enemy rear runs straight away); CYC1
   (twai_strikecycle): after a flank or rear charge back the way it came, the out move resent every 2 s. It
   recharges when the point is reached or after F5_OUT_MAX_S; after a break score pull out it rests there until the
   score is under F5_BREAK (at most F5_REST_MAX_S). The executor's own 8 s / 100 m cycle (twai_exec.cycle_order) is
   switched off for these groups ("cycle": False), so there is one clock.
3. Enemy cavalry: a free enemy rider (not javelin cavalry) within F5_CAV_SEE_M that closes in (twai_noretreat.closing)
   pulls an own rider in melee out early, F5_SPEAR_BACK_M behind the nearest free own spears (else own foot), seen from
   the enemy rider. Any enemy rider within F5_CAV_NEAR_M: no back is turned. In melee the rider stays; riding out or
   on a move away from it (a hammer lure too) it counter-charges.
4. Foot (melee foot, twai_relief2.is_foot): it leaves a melee only by NR1/H4 relief (not here) or when every enemy it
   touched broke (routing, gone or H1 level 5). Then for F5_FOOT_MAX_S an attack on a target farther than
   F5_FOOT_NEAR_M becomes a walk back to the spot where its melee began (engage reflex F5_FOOT_NEAR_M). A move or halt
   of its own group stays. The NR1 gate (Commander.tick) runs after the executor and keeps the last word.
MCAV1 (twai_meleecav, owner 29.11.): melee cavalry (melee_cav) skips the F5_CONTACT_S pull out, it stays in the melee.
F5T1 (twai_ridertable): the contact rows (SP2 5 s, F5_CONTACT_S, MCAV1) come from the rider table; the 15 s contact
time ends only F5's own jobs (a task, safety or higher claim or group of another writer, CMD4 and CS1 too, keeps it).
ARB2 (F5_ARB_ON): every F5 move (counter, out, back) asks twai_arbclaim.may_take as F5 (class cycle 40) first. A unit
held by a higher claim of another module keeps its job (its running pull out is dropped, it stays led, so the executor
cycle stays off). A move writes F5's claim (why: the group name); F5's claims of units it no longer moves are released.
One call per tick on the final field groups (apply, before H2). State in tac._f5. Never raises.
"""
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_noretreat as NR
import twai_relief2 as R2
import twai_tactics as T
import twai_cavspear as CSP   # SP2: 5 s contact with spears or pikes
import twai_hammercharge as HC   # HC1: F5 early pull out only for an enemy rider aiming at the rider (HC.HC1_ON)
import twai_genplus as GNP   # GN1 rule e: on spears or pikes SP2's 5 s win over "no back turned"
import twai_spearring as SR   # SR1: free enemy spears close in on a rider in melee: out at once (SR.SR1_ON)
import twai_strikecycle as CY   # CYC1: out the way it came, the out move every 2 s (CY.CYC1_ON)
import twai_pikefront as PF   # PIKE1: an out move off a pike front is a safety claim (PF.PIKE1_ON)
import twai_meleecav as MCV   # MCAV1: melee cavalry stays in the melee, no "time" pull out (MCV.MCAV1_ON)
import twai_cavexit as CX   # CX1: a losing rider gets out, one exit point per exit (CX.CX1_ON)
import twai_riderexit as RX   # RX1: after a hammer the way in, else a free way (RX.RX1_ON)
import twai_ridertable as RT   # F5T1: the rider melee policy table (RT.F5T1_ON)
import twai_recharge as RCH   # RCH1: Attila riders wait for the charge recharge before the next charge (RCH.RCH1_ON)

F5_CONTACT_S = 15        # owner: cavalry pulls out of a melee after this long in contact ...
F5_BREAK = 60            # ... or at once when its own H1 break score is at or above this
F5_OUT_M = 80.0          # owner: run this far away from the enemy, toward own lines
F5_OUT_MAX_S = 15        # recharge when the point is reached or after this long (as twai_exec.CYCLE_OUT_MAX)
F5_REST_MAX_S = 30       # after a break score pull out: stay out while the score is F5_BREAK+, at most this long
F5_GAP_S = 3             # a contact gap longer than this ends the contact episode
F5_REACHED_M = 15.0      # the out point counts as reached this close
F5_CAV_SEE_M = 150.0     # owner: free enemy cavalry this close and closing: pull out early toward own spears
F5_CAV_NEAR_M = 40.0     # owner: enemy cavalry this close: never turn the back (stay or counter-charge)
F5_SPEAR_BACK_M = 40.0   # the early pull out ends this far behind the own spears, seen from the enemy rider
F5_SPEAR_MAX_S = 25      # ... or after this long
F5_FOOT_NEAR_M = 40.0    # foot after its enemy broke: a new target this close is no chase (the line engage range)
F5_FOOT_MAX_S = 30       # ... the walk back to the line spot lasts this long after the break
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav")
NEVER = ("withdraw", "rout", "keep", "release", "occupy", "assault", "attack_building")   # NR1 NEVER + siege jobs
F5_ARB_ON = True         # ARB2 (Plan_ARB.md): F5 asks twai_arbclaim.may_take (class cycle) before it moves a unit and
                         # writes its claim (src F5); False = as before


from twai_unitq import xz_pos as _p


from twai_unitq import role as _role


def _h1(tac, what, uid):
    """H1 value (score or level) or None (H1 off, stub without the method, unknown unit)."""
    f = getattr(getattr(tac, "h1", None), what, None)
    try:
        return f(uid) if f else None
    except Exception:  # noqa
        return None


def _mem(tac):
    m = tac.__dict__.get("_f5")
    if m is None:
        m = tac._f5 = {"c": {}, "out": {}, "f": {}, "ret": {}, "said": set(), "tick": None}
    return m


from twai_unitq import say_once_mem as _say


def chaser_threat(tac, e, u, cur_t=None):
    """Replaces Tactician.chaser_threat under F5_ON: is the free enemy e near the hammer u a chaser?"""
    r = _role(tac, e)
    if T.is_cav(r):
        return True
    if T.is_missile(r):
        return False
    mine, theirs = NR.speed(tac, u), NR.speed(tac, e)
    return bool(mine and theirs and theirs > mine)


def cav_ok(tac, u):
    """A rider this module leads: shock, melee or javelin cavalry by json role, not the general."""
    return _role(tac, u) in CAV_ROLES and not tac.is_general(u)


def _group_of(groups):
    out = {}
    for g in groups:
        for uid in g.get("units") or []:
            out[uid] = g
    return out


def _put(groups, gof, uid, new):
    """Takes uid out of its group (an empty group is dropped) and adds the new single unit group."""
    g = gof.get(uid)
    if g is not None:
        g["units"] = [x for x in g["units"] if x != uid]
        if g.get("positions"):
            g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
        if not g["units"]:
            groups[:] = [x for x in groups if x is not g]
    groups.append(new)
    gof[uid] = new


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _arb_put(tac, groups, gof, uid, new, mem, now):
    """ARB2: _put when F5 may move uid (twai_arbclaim.may_take as F5, class cycle; a refusal is logged), then F5's claim
    is written. Refused: no change, the running pull out of uid is dropped, False. Switch off or an error: _put."""
    src = PF.out_src(tac, uid, new, now) if PF.PIKE1_ON else "F5"   # PIKE1: off a pike front as PIKE1 (safety)
    if CX.is_losing_out(mem["out"].get(uid)):   # CX1: a losing exit claims as CX1 (emergency)
        src = "CX1"
    if F5_ARB_ON:
        try:
            A = _acl()
            if not A.may_take(tac, uid, src, now, log=True):   # PIKE1: src
                mem["out"].pop(uid, None)
                return False
        except Exception:  # noqa
            pass
    _put(groups, gof, uid, new)
    if F5_ARB_ON:
        try:
            if _acl().write(tac, uid, src, str(new.get("name") or "F5"), now) is not None:   # PIKE1: src
                mem.setdefault("arb", set()).add(uid)
        except Exception:  # noqa
            pass
    return True


def _arb_free(tac, mem, prev):
    """ARB2: drops F5's own claims of the units in prev that F5 did not move this tick. Never raises."""
    try:
        A = _acl()
        for uid in prev - mem.get("arb", set()):
            if (A.claim_of(tac, uid) or {}).get("src") in ("F5", "CX1"):   # CX1: its losing exit too
                A.release(tac, uid)
    except Exception:  # noqa
        pass


def _move(name, uid, to, face, run, engage=None):
    g = {"name": "%s %s" % (name, uid), "units": [uid], "task": "move", "to": [to[0], to[1]], "shape": "free",
         "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "face": [face[0], face[1]], "run": run}
    if engage:
        g["engage_within_m"] = engage
    return g


def _counter(uid, e):
    return {"name": "F5 counter %s" % uid, "units": [uid], "task": "attack", "target": e["id"], "run": True,
            "on_target_lost": "nearest", "cycle": False}


def _dest(g, uid):
    for p in g.get("positions") or []:
        if p.get("unit") == uid:
            return (p["x"], p["z"])
    return tuple(g["to"][:2]) if g.get("to") else None


def turns_back(u, g, e):
    """True when group g sends u away from the enemy e (destination more than 12 m away, over 90 deg from e)."""
    if g is None or g.get("task") not in ("move", "zone", "defend"):
        return False
    d = _dest(g, u["id"])
    if d is None or T.dist(d, _p(u)) <= NR.NR_LEAVE_M:
        return False
    way, to_e = (d[0] - u["x"], d[1] - u["z"]), (e["x"] - u["x"], e["z"] - u["z"])
    return T.dot(way, to_e) < 0


def near_cav(u, foes, own, tac):
    """Nearest enemy rider (any cavalry role) within F5_CAV_NEAR_M that is free or fights u itself, or None."""
    c = [e for e in foes if T.is_cav(_role(tac, e)) and T.dist(_p(e), _p(u)) <= F5_CAV_NEAR_M
         and (tac.is_free_cav(e, own) or T.dist(_p(e), _p(u)) <= T.CONTACT * 1.4)]
    return min(c, key=lambda e: T.dist(_p(e), _p(u))) if c else None


def closing_cav(tac, u, foes, own, now):
    """Nearest free enemy rider (not javelin cavalry) within F5_CAV_SEE_M that closes in on u, or None."""
    c = [e for e in foes if _role(tac, e) in ("shock_cav", "melee_cav", "chariot", "general")
         and F5_CAV_NEAR_M < T.dist(_p(e), _p(u)) <= F5_CAV_SEE_M and tac.is_free_cav(e, own)
         and NR.closing(tac, e, _p(u), now) and HC.closing_ok(tac, e, u)]   # HC1: aims at u or within 80 m
    return min(c, key=lambda e: T.dist(_p(e), _p(u))) if c else None


def away_point(tac, st, u, near):
    """F5_OUT_M away from the enemies in contact, bent toward the own foot when it lies on the unit's side."""
    here = _p(u)
    ec = T.centroid(_p(e) for e in near) if near else T.add(here, tac.axes()[0], 10.0)
    a = T.norm(here[0] - ec[0], here[1] - ec[1])
    if a == (0.0, 0.0):
        a = T.norm(-tac.axes()[0][0], -tac.axes()[0][1])
    foot = [x for x in tac.own(st) if x["id"] != u["id"] and R2.is_foot(tac, x)]
    ref = T.centroid(_p(x) for x in foot) if foot else tac.anchor
    b = T.norm(ref[0] - here[0], ref[1] - here[1])
    d = T.norm(a[0] + b[0], a[1] + b[1]) if T.dot(a, b) > 0 else a
    return T.add(here, d, F5_OUT_M), ec


def spear_point(tac, st, u, e, foes):
    """F5_SPEAR_BACK_M behind the nearest free own spears (else own foot), seen from the enemy rider e."""
    own = [x for x in tac.own(st) if x["id"] != u["id"]]
    sp = [x for x in own if T.is_spear(tac.db.get(x["type"]) or {}, _role(tac, x)) and not NR.touching(x, foes)]
    sp = sp or [x for x in own if R2.is_foot(tac, x)]
    if not sp:
        return None, None
    h = min(sp, key=lambda x: T.dist(_p(x), _p(u)))
    back = T.norm(h["x"] - e["x"], h["z"] - e["z"])
    if back == (0.0, 0.0):
        back = T.norm(-tac.axes()[0][0], -tac.axes()[0][1])
    return T.add(_p(h), back, F5_SPEAR_BACK_M), h["id"]


def _out_group(uid, o):
    return _move("F5 out", uid, o["to"], o["face"], True)


def _sv1_skip(tac, st, u, g):
    """SV1 (twai_skirmevade, owner 19.11. D): no F5 counter-charge and no "stays in the melee" for a missile rider with
    ammunition outside an ordered charge; SV1 gets it away instead. False while SV1 is not loaded or off."""
    SV = sys.modules.get("twai_skirmevade")
    return bool(SV is not None and SV.f5_skip(tac, st, u, g))


def _cav(tac, st, groups, gof, foes, own, mem, now, skip):
    """Cycle, early pull out and no back to enemy cavalry. Returns the riders it leads."""
    led = set()
    for u in own:
        uid = u["id"]
        g = gof.get(uid)
        if not cav_ok(tac, u) or uid in skip or g is None or g.get("task") in NEVER or g.get("pursue") \
                or _sv1_skip(tac, st, u, g):   # SV1: a missile rider with ammunition outside an ordered charge
            mem["c"].pop(uid, None)
            mem["out"].pop(uid, None)
            continue
        led.add(uid)
        near = NR.touching(u, foes)
        rec = mem["c"].get(uid)
        if near:
            if rec is None or now - rec[1] > SPD.window(tac, F5_GAP_S):   # SPD1
                rec = mem["c"][uid] = [now, now]
                CY.mark(tac, u, now, near)   # CYC1: the approach of a flank or rear charge
            rec[1] = now
        nc = near_cav(u, foes, own, tac)
        o = mem["out"].get(uid)
        if o is not None:
            if nc is not None and not CX.is_losing_out(o) and GNP.counter_ok(tac, st, o, u, nc, foes, own):   # CX1
                mem["out"].pop(uid, None)
                mem["c"].pop(uid, None)
                if not _arb_put(tac, groups, gof, uid, _counter(uid, nc), mem, now):   # ARB2: held
                    continue
                tac.notes[uid] = "F5: counter-charges %s, no back to cavalry" % nc["id"]
                _say(tac, mem, (uid, "counter", o["t0"]), "F5: %s turns on enemy cavalry %s (%.0f m) instead of riding "
                     "out (no back turned)" % (uid, nc["id"], T.dist(_p(u), _p(nc))))
                continue
            took = now - o["t0"]
            done = T.dist(_p(u), o["to"]) <= F5_REACHED_M or took >= (F5_SPEAR_MAX_S if o["why"] == "cav"
                                                                           else F5_OUT_MAX_S)
            if done and o["why"] == "break" and took < F5_REST_MAX_S:
                sc = _h1(tac, "score", uid)
                done = sc is None or sc < F5_BREAK
            if done and not near and not RCH.ready(o["t0"], now):   # RCH1: out, but the charge bonus is not back: it waits
                done = False
                _say(tac, mem, (uid, "rch1", o["t0"]), RCH.line(uid, o["t0"], now, "(F5 out point)"))
            if not done:
                if not _arb_put(tac, groups, gof, uid, _out_group(uid, o), mem, now):   # ARB2: held
                    continue
                CY.kick(tac, uid, o, now)   # CYC1: the same out move goes out again every 2 s
                tac.notes[uid] = "F5: rides out (%s) for a new charge" % o["why"]
                continue
            mem["out"].pop(uid, None)
            mem["c"].pop(uid, None)
            _say(tac, mem, (uid, "in", o["t0"]), "F5: %s rides in again after %d s out (cycle charge)" % (uid, took))
            continue
        o = SR.f5_out(tac, st, u, near, foes, now) if near and SR.SR1_ON else None   # SR1: free spears close in
        if o is not None:   # out at once, over "no back turned" and SP2's 5 s (why "spears": no counter-charge)
            mem["out"][uid] = o
            if not _arb_put(tac, groups, gof, uid, _out_group(uid, o), mem, now):   # ARB2: held
                continue
            tac.notes[uid] = "SR1: breaks off, free enemy spears close in"
            continue
        o = CX.f5_out(tac, st, u, near, foes, own, now) if near else None   # CX1: a losing rider gets out
        if o is not None:   # over "no back turned" when ESC1 lets it run, before SP2, MCAV1 and the cycle
            mem["out"][uid] = o
            if _arb_put(tac, groups, gof, uid, _out_group(uid, o), mem, now):   # ARB2: held: no move
                tac.notes[uid] = "CX1: losing, gets out of the melee"
            continue
        if near and nc is not None:
            o = GNP.f5_leave(tac, st, u, near, nc, now)   # GN1 rule e: SP2's 5 s on spears or pikes, away from nc
            if o is not None:
                mem["out"][uid] = o
                _arb_put(tac, groups, gof, uid, _out_group(uid, o), mem, now)   # ARB2: held: no move
                continue
            tac.notes[uid] = "F5: stays in the melee, enemy cavalry %s within %d m" % (nc["id"], F5_CAV_NEAR_M)
            _say(tac, mem, (uid, "stay", rec[0]), "F5: %s stays in the melee: enemy cavalry %s is %.0f m away (no back "
                 "turned)" % (uid, nc["id"], T.dist(_p(u), _p(nc))))
            continue
        if near:
            ec = closing_cav(tac, u, foes, own, now)
            sc = _h1(tac, "score", uid)
            why, to, face, extra = None, None, None, ""
            if ec is not None:
                to, h = spear_point(tac, st, u, ec, foes)
                if to is not None:
                    why, face, extra = "cav", _p(ec), "enemy cavalry %s closes in at %.0f m, to %s" % (
                        ec["id"], T.dist(_p(u), _p(ec)), h)
            r5 = RT.contact_out(tac, st, u, near, rec[0], now, g) if why is None else RT.OLD   # F5T1: contact rows
            if r5 is not RT.OLD:   # F5T1: night rule 2 (only F5's own jobs), SP2 5 s, hammer 15 s, MCAV1
                why, extra = r5 or (None, extra)
            if why is None and r5 is RT.OLD and CSP.spear_out(tac, st, u, near, now):   # SP2: 5 s on spears or pikes
                why, extra = "time", "%d s in contact with spears or pikes" % CSP.SP2_CONTACT_S
            if why is None and r5 is RT.OLD and now - rec[0] >= F5_CONTACT_S and not MCV.holds(
                    tac, u, near, now - rec[0], rec[0]):
                why, extra = "time", "%d s in contact" % (now - rec[0])
            if why is None and sc is not None and sc >= F5_BREAK:
                why, extra = "break", "break score %d" % sc
            if why is not None:
                if to is None:
                    to = CY.out_point(tac, uid, F5_OUT_M, _p(u), foes, [e["id"] for e in near])   # CYC1: the way in
                    face = T.centroid(_p(e) for e in near)
                    rx = RX.f5_exit(tac, st, u, foes, near, to)   # RX1: the way in, else a free way (no own fighters)
                    if rx is not None:
                        to, extra = rx[0], extra + rx[1]
                    elif to is None:
                        to, face = away_point(tac, st, u, near)
                    else:
                        extra += ", out the way it came"
                    to = CX.exit_to(tac, st, u, foes, to, now, "F5")   # CX1: one exit point, around units
                o = mem["out"][uid] = {"why": why, "to": (to[0], to[1]), "face": (face[0], face[1]), "t0": now}
                if not _arb_put(tac, groups, gof, uid, _out_group(uid, o), mem, now):   # ARB2: held
                    continue
                tac.notes[uid] = "F5: rides out (%s) for a new charge" % why
                tac.log("F5: %s pulls out of the melee with %s (%s): runs to (%.0f, %.0f)" % (
                    uid, ", ".join(e["id"] for e in near), extra, to[0], to[1]))
            continue
        if nc is not None and turns_back(u, g, nc):
            RP = sys.modules.get("twai_reply") or __import__("twai_reply")   # REPLY1 (c): a safe ESC1 run stays
            if RP.REPLY1_ON and RP.run_holds(tac, st, u, g, nc, foes, own, now):
                continue
            if not _arb_put(tac, groups, gof, uid, _counter(uid, nc), mem, now):   # ARB2: held
                continue
            tac.notes[uid] = "F5: counter-charges %s, no back to cavalry" % nc["id"]
            _say(tac, mem, (uid, "counter", nc["id"], now // 30), "F5: %s counter-charges enemy cavalry %s (%.0f m) "
                 "instead of riding away (no back turned)" % (uid, nc["id"], T.dist(_p(u), _p(nc))))
    return led


def _no_exec_cycle(groups, st, led):
    """The executor's cycle off for attack groups whose riders are all led here (one cycle clock)."""
    for g in groups:
        if g.get("task") != "attack" or g.get("keep_range_m") or g.get("pursue") or g.get("cycle") is False:
            continue
        cav = [uid for uid in g["units"] if (st["by_id"].get(uid) or {}).get("kind") == "cav"]
        if cav and all(uid in led for uid in cav):
            g["cycle"] = False


def broken(tac, st, eid):
    """The enemy broke: routing, gone (no men, not in the state) or H1 level 5."""
    e = st["by_id"].get(eid)
    if e is None or e["men"] <= 0 or e["routing"]:
        return True
    return _h1(tac, "level", eid) == 5


def _foot(tac, st, groups, gof, foes, own, mem, now, skip):
    fwd = tac.axes()[0]
    for u in own:
        uid = u["id"]
        if not R2.is_foot(tac, u):
            continue
        near = NR.touching(u, foes)
        rec = mem["f"].get(uid)
        if near:
            if rec is None or now - rec["last"] > SPD.window(tac, F5_GAP_S):   # SPD1
                rec = mem["f"][uid] = {"spot": _p(u), "ids": {}, "last": now}
            rec["ids"].update((e["id"], now) for e in near)
            rec["last"] = now
            mem["ret"].pop(uid, None)
            continue
        if rec is not None:
            last = [i for i, t in rec["ids"].items() if rec["last"] - t <= SPD.window(tac, F5_GAP_S)]   # touched at the end
            if last and all(broken(tac, st, i) for i in last):
                mem["ret"][uid] = {"spot": rec["spot"], "t0": now, "ids": sorted(last)}
                mem["f"].pop(uid, None)
            elif now - rec["last"] > SPD.window(tac, F5_GAP_S):   # SPD1
                mem["f"].pop(uid, None)
        r = mem["ret"].get(uid)
        if r is None:
            continue
        g = gof.get(uid)
        if now - r["t0"] > F5_FOOT_MAX_S or uid in skip or uid in (getattr(tac, "directives", None) or {}):
            mem["ret"].pop(uid, None)
            continue
        if g is None or g.get("task") != "attack":
            continue
        t = st["by_id"].get(g.get("target") or "")
        if t is not None and not t["routing"] and T.dist(_p(t), _p(u)) <= F5_FOOT_NEAR_M:
            continue
        spot = r["spot"]
        back = _move("F5 back", uid, spot, T.add(spot, fwd, 100.0), False, F5_FOOT_NEAR_M)
        if not _arb_put(tac, groups, gof, uid, back, mem, now):   # ARB2: held by a higher claim
            continue
        tac.notes[uid] = "F5: back to its line spot, %s broke" % ", ".join(r["ids"])
        _say(tac, mem, (uid, "back", r["t0"]), "F5: %s goes back to its line spot (%.0f, %.0f): %s broke, no chase to "
             "%s" % (uid, spot[0], spot[1], ", ".join(r["ids"]), (t or {}).get("id", "?")))


def apply(tac, st, groups, foes):
    """F5 hook (Tactician.step, on the final field groups before H2). Changes groups in place; never raises."""
    keep = [dict(g) for g in groups]
    try:
        now = st["tick"]
        mem = _mem(tac)
        if mem["tick"] is not None and (now < mem["tick"] or now - mem["tick"] > SPD.window(tac, F5_GAP_S)):   # SPD1
            mem["c"], mem["f"] = {}, {}      # a new battle or a gap (siege path): contact clocks restart
        mem["tick"] = now
        if getattr(tac, "hopeless", False):
            return
        own = tac.own(st)
        skip = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ()) \
            | set(getattr(tac, "retreating", None) or {})
        gof = _group_of(groups)
        prev, mem["arb"] = mem.get("arb") or set(), set()   # ARB2: F5's claims of the last tick
        led = _cav(tac, st, groups, gof, foes, own, mem, now, skip)
        _no_exec_cycle(groups, st, led)
        _foot(tac, st, groups, gof, foes, own, mem, now, skip)
        _arb_free(tac, mem, prev)   # ARB2: units F5 no longer moves lose F5's claim
    except Exception as e:      # a running battle must not stop because of one rule
        groups[:] = keep
        if not tac.__dict__.get("f5_broken"):
            tac.f5_broken = True
            tac.log("F5: error (%s: %s), the groups stay as they were this tick" % (type(e).__name__, e))
