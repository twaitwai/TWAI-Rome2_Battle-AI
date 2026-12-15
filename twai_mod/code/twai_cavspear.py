"""twai_cavspear.py - SP2 (owner decisions part 4, 17.11.): AI cavalry against spear and pike units.

1. A cavalry charge on a spear or pike unit goes in only when that unit is already in melee with another own unit, or
   from its rear. SP1 keeps the front (twai_spearguard.guard); guard() here adds the flank: while the spear unit is not
   in melee, a charge from its side becomes a ride round to its rear (PA1 via, as the executor's attack_from rear).
2. Contact with a spear or pike unit lasts at most SP2_CONTACT_S, then the rider pulls out and recharges:
   spear_out() in F5 (twai_cavcycle, instead of its 15 s), melee_s() in the executor cycle (twai_exec.cycle_order, the
   general and riders F5 does not lead). apply() gives the executor cycle back to cavalry attack groups on a spear
   target that turned it off (committed general strike, H5), so the 5 s clock runs for them too. F3 gangs and the FE1
   hunt are F5 riders and end in Executor.attack_order, so both rules hold for them.
3. Endgame: only own cavalry left against only enemy spears and pikes: a rider charges only where a rear chance
   exists (the target does not face it, its rear is not covered by other spears, a free lane), never frontal; else it
   waits SP2_WAIT_M beyond the enemy (out of its charge reach), the riders spread round it, for a rear chance.
4. One own rider left, no rear chance for SP2_HOPE_S: it withdraws (twai_retreat.request, then WF1 in twai_withdraw),
   log "SP2: withdraw". Not in the hold profile (GU1: nobody leaves a settlement or city defence), then it waits.
Spear or pike: twai_spearguard (spear_db on the tactician side, spear() with st["sp1_spears"] in the executor).
Hooks: twai_tactics (import, apply before F5), twai_cavcycle (import, 5 s check), twai_exec (import, cycle limit,
attack return). This module imports neither twai_tactics nor twai_exec. Never raises.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_hammercharge as HC   # HC1: weighted rear cover in the endgame (HC.HC1_ON)
import twai_pikepin as PP
import twai_spearguard as SPG
import twai_spearring as SR   # SR1: a rider leaves free spears at once (SR.SR1_ON)

SP2_ON = True             # SP2 (owner 17.11.: new switches on): cavalry against spears and pikes
SP2_CONTACT_S = 5         # owner: contact with a spear or pike unit lasts at most this long, then out and recharge
SP2_GAP_S = 3             # a contact gap longer than this ends the contact episode (as twai_cavcycle.F5_GAP_S)
SP2_MELEE_M = 35.0        # another own unit this close: the spear unit is in melee (as Tactician.contacts, CONTACT x 1.4)
SP2_REAR_DEG = 110.0      # the rider this far from the spear front's direction: rear (as twai_tactics.REAR_CONE)
SP2_REAR_M = 45.0         # rear point this far behind the target (as twai_exec.FLANK_OFFSET)
SP2_WAIT_M = 150.0        # endgame: wait this far beyond the enemy (out of its charge reach)
SP2_SPREAD_DEG = 70.0     # endgame: the wait points of several riders lie this far apart round the enemy
SP2_COVER_M = 60.0        # another spear unit this close to a rear point covers it
SP2_LANE_M = 30.0         # the ride to the rear point keeps this far (plus half its width) from other spear units
SP2_COMMIT_M = 60.0       # endgame: a rider this close to its target keeps the charge (SP1 and guard keep the sides)
SP2_HOPE_S = 20           # rule 4: no rear chance this long in a row: the last rider withdraws
SP2_SET_ON = True         # SP2 fix 09.12. (owner, session 20261209_103058): in a settlement no recharge into a spear front
SP2_SET_S = 30            # ... for this long after SP2 pulled the rider out of those spears (owner 15.12.: 30 s, was 60)
SP2_FIELD_ON = True       # SP2 fix 15.12. (CAV step 1): spear_ok is the one spear gate for riders in the field too


from twai_unitq import xz_pos as _p


from twai_unitq import dist_pt as _d


from twai_unitq import seg_dist as _seg   # P2b T11 M1
from twai_unitq import say_once_m as _say_once_m   # P2b B say


def _mem(tac):
    m = tac.__dict__.get("_sp2")
    if m is None:
        m = tac._sp2 = {"c": {}, "tgt": {}, "hope": None, "said": set(), "tick": None}
    return m


def _say(tac, key, text):
    _say_once_m(tac, _mem(tac), key, text)


# ---------------------------------------------------------------- geometry (bearing as SP1)

def rear(t, u):
    """The rider u stands in the rear of t (bearing unknown: any side counts as rear)."""
    f = SPG._face(t)
    return SPG._angle(f, (u["x"] - t["x"], u["z"] - t["z"])) >= SP2_REAR_DEG


def rear_point(t):
    f = SPG._face(t) or (0.0, 1.0)
    return (t["x"] - f[0] * SP2_REAR_M, t["z"] - f[1] * SP2_REAR_M)


def engaged(t, u, st, mates=()):
    """The spear unit t is in melee with another own unit (not the rider u); a unit of the rider's own group (mates)
    counts only in contact (SP1_CONTACT_M), not while it rides in beside the rider. PK2 (owner 18.11.): also when t
    is pinned (st["pk1_pinned"], twai_pikepin) by a unit that is neither u nor one of its mates."""
    pin = (st.get("pk1_pinned") or {}).get(t["id"]) if PP.PK2_ON else None
    if pin is not None and pin != u["id"] and pin not in mates:
        return True
    return any(x.get("side") == "A" and x["id"] != u["id"] and x.get("kind") != "ship" and x["men"] > 0
               and not x.get("routing") and _d(_p(x), _p(t)) < (SPG.SP1_CONTACT_M if x["id"] in mates else SP2_MELEE_M)
               for x in (st.get("units") or ()))


def _throws(u, g):
    """PJ1 would send this attack in fire mode (javelin cavalry skirmishing): no charge, no guard."""
    import twai_throwfirst as TF    # lazy: twai_throwfirst imports twai_spearguard only
    if not TF.PJ1_ON or g.get("melee") or SPG.charge(u, g):
        return False
    return (TF._ammo(u) or 0.0) > 0.0


# ---------------------------------------------------------------- rule 2: 5 s contact

def spear_out(tac, st, u, near, now):
    """F5 hook (twai_cavcycle._cav, rider in contact): True when the rider touched a spear or pike unit for
    SP2_CONTACT_S. Then F5 pulls it out and it recharges."""
    if not SP2_ON:
        return False
    try:
        c = _mem(tac)["c"]
        uid = u["id"]
        rec = c.get(uid)
        sp = [e for e in near if not e.get("routing") and SPG.spear_db(tac, e)]
        if not sp:
            if rec is not None and now - rec[1] > SPD.window(tac, SP2_GAP_S):   # SPD1
                c.pop(uid, None)
            return False
        if rec is None or now < rec[1] or now - rec[1] > SPD.window(tac, SP2_GAP_S):   # SPD1
            rec = c[uid] = [now, now]
        rec[1] = now
        if SR.SR1_ON and SR.sp2_now(tac, st, u, sp, now):   # SR1: free spears (not pinned by own foot, not its rear)
            c.pop(uid, None)
            _set_mark(tac, uid, sp, now)
            return True
        if now - rec[0] < SP2_CONTACT_S:
            return False
        c.pop(uid, None)
        _set_mark(tac, uid, sp, now)
        tac.log("SP2: %s leaves the melee with the spears or pikes %s after %d s (then recharges)" % (
            uid, ", ".join(e["id"] for e in sp), SP2_CONTACT_S))
        return True
    except Exception:  # noqa
        return False


from twai_unitq import settle_battle as _settle


def _set_mark(tac, uid, sp, now):
    """SP2 fix 09.12.: remember the spears a rider was pulled out of (settlement). SP2 fix 15.12. (field): also per
    spear unit mem["thrown"][eid] = (now, rider), read by spear_ok. Never writes tac.block (it would forbid the rear)."""
    if SP2_SET_ON and _settle(tac):
        _mem(tac).setdefault("set", {})[uid] = (now, {e["id"] for e in sp})
    elif SP2_FIELD_ON and not _settle(tac):
        th = _mem(tac).setdefault("thrown", {})
        for k in [k for k, v in th.items() if now < v[0] or now - v[0] > SP2_SET_S]:
            th.pop(k, None)
        for e in sp:
            th[e["id"]] = (now, uid)


# ---------------------------------------------------------------- the one spear gate (CAV step 1)

def _rider(tac, u):
    """A charging rider: shock or melee cavalry (not the general, elephants, chariots, javelin cavalry)."""
    return tac.db.role_of(u) in ("shock_cav", "melee_cav")


def spear_ok(tac, st, u, e, mates=(), who=""):
    """(ok, why): may the rider u charge the enemy e now? Not a spear or pike, not a rider, a settlement battle or
    SP2_FIELD_ON off: ok. Else (1) free spears (not twai_flankrule.bound, only with FL1b on; who "HM" skips it, the
    hammer has its own FL1 handling): no. (2) SP2 pulled a rider out of e within SP2_SET_S and u is not in the rear of
    e: no. (3) who "LR1": the GN1 forecast with the mates (GP flank) must say go. u None (F3 target pick): any rider.
    Logs "SP2: <uid> no charge on <eid> (<why>)" once per reason. Never raises (an error means ok)."""
    if not SP2_FIELD_ON or e is None or _settle(tac):
        return True, ""
    try:
        if e.get("routing") or not (SPG.spear_db(tac, e) or SPG.pike_db(tac, e)):
            return True, ""
        if u is not None and not _rider(tac, u):
            return True, ""
        import twai_flankrule as FL   # lazy: twai_flankrule imports no SP2
        now, why = st.get("tick") or 0, None
        if who != "HM" and FL.FL1B_ON and not FL.bound(st, e, u if u is not None else "", mates):
            why = "free spears (FL1)"
        th = _mem(tac).get("thrown", {}).get(e["id"])
        if why is None and th is not None and 0 <= now - th[0] <= SP2_SET_S and (u is None or not rear(e, u)):
            why = "threw out %s %d s ago" % (th[1], now - th[0])
        if why is None and who == "LR1" and u is not None:
            import twai_forecast as FC
            go, r = FC.decide(tac, st, u, e, tac.foes(st), tac.own(st), mates=tuple(mates), who="LR1")
            why = None if go else "LR1 forecast no go (ratio %.1f)" % r
        if why is None:
            return True, ""
        _say(tac, ("nochg", u["id"] if u is not None else "F3", e["id"], why[:10], (th or (0,))[0]),
             "SP2: %s no charge on %s (%s)" % (u["id"] if u is not None else "F3 gang", e["id"], why))
        return False, why
    except Exception:  # noqa
        return True, ""


def no_recharge(tac, st, groups, now):
    """SP2 fix 09.12. (apply, before F5): in a settlement a rider SP2 pulled out of spears or pikes in the last
    SP2_SET_S s gets no new melee attack on a spear or pike unit it does not stand behind: with javelins the attack
    becomes a fire job (keep_range_m, as GEN4 F4), else it holds. Changes groups in place."""
    if not SP2_SET_ON or not _settle(tac):
        return
    s = _mem(tac).setdefault("set", {})
    for k in [k for k, v in s.items() if now < v[0] or now - v[0] > SP2_SET_S]:
        s.pop(k, None)
    if not s:
        return
    by = st.get("by_id") or {x["id"]: x for x in st.get("units") or ()}
    for g in list(groups):
        t = by.get(g.get("target"))
        if g.get("task") != "attack" or g.get("keep_range_m") or t is None or t.get("routing") or not (
                SPG.spear_db(tac, t) or SPG.pike_db(tac, t)):
            continue
        for uid in [x for x in (g.get("units") or []) if x in s and by.get(x) is not None]:
            u = by[uid]
            if rear(t, u):
                continue   # behind the spears: a rear charge is no recharge into the front
            import twai_throwfirst as TF   # lazy (as _throws)
            if (TF._ammo(u) or 0.0) > 0.0 and len(g.get("units") or []) == 1:
                g["keep_range_m"] = (sys.modules.get("twai_cmdcav") or __import__("twai_cmdcav"))._keep_range(tac, st, u)
                g.pop("melee", None)
                _say(tac, ("setfire", uid, t["id"], s[uid][0]), "SP2: %s fires at %s (keep range %.0f m): no recharge "
                     "into the spears in a settlement" % (uid, t["id"], g["keep_range_m"]))
                continue
            g["units"] = [x for x in g["units"] if x != uid]
            if not g["units"]:
                groups.remove(g)
            groups.append({"name": "SP2 hold %s" % uid, "units": [uid], "task": "halt"})
            _say(tac, ("sethold", uid, t["id"], s[uid][0]), "SP2: %s does not recharge %s (spears or pikes it was "
                 "pulled out of %d s ago, settlement): holds" % (uid, t["id"], now - s[uid][0]))


def melee_s(t, st, base):
    """Executor cycle hook (twai_exec.cycle_order): its melee time against target t."""
    if SP2_ON and t is not None and not t.get("routing") and SPG.spear(t, st):
        return min(base, SP2_CONTACT_S)
    return base


# ---------------------------------------------------------------- rule 1: flank only while the spears are in melee

def guard(ex, u, m, t, foes, st, g):
    """Executor.attack_order, after SP1's guard: a cavalry charge at the side of a spear or pike unit that is not in
    melee becomes a ride round to its rear (PA1 via, else a straight run), or None (the attack goes out)."""
    if not SP2_ON:
        return None
    try:
        g = g or {}
        if u.get("kind") != "cav" or g.get("keep_range_m") or t is None or t.get("routing") or not SPG.spear(t, st):
            return None
        if _d(_p(u), _p(t)) < SPG.SP1_CONTACT_M or _throws(u, g):
            return None
        if SPG.front(t, u) or rear(t, u) or engaged(t, u, st, set(g.get("units") or ())):
            return None   # the front is SP1's (side point), the rear and a spear unit in melee may be charged
        p = rear_point(t)
        ex.status[u["id"]] = "SP2: rides round to the rear of %s (spears not in melee, no flank charge)" % t["id"]
        import twai_patharound as PA    # lazy: the executor side only
        return PA.via(ex, u, m, p, t, foes, st, "run") or ("move", p[0], p[1], "run", SPG._bearing_to(p, _p(t)))
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- tactician side (before F5, on the final groups)

def _put(groups, uid, new):
    for g in groups:
        if uid in (g.get("units") or ()):
            g["units"] = [x for x in g["units"] if x != uid]
            if g.get("positions"):
                g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
    groups[:] = [g for g in groups if g.get("units")]
    groups.append(new)


def _cycle_back(tac, st, groups):
    """Rule 2 for riders F5 does not lead (the general): the executor cycle (5 s on spears) back on."""
    for g in groups:
        t = st["by_id"].get(g.get("target") or "")
        if g.get("task") != "attack" or g.get("cycle") is not False or g.get("pursue") or g.get("keep_range_m") \
                or t is None or t.get("routing") or not SPG.spear_db(tac, t):
            continue
        if all((st["by_id"].get(x) or {}).get("kind") == "cav" for x in g.get("units") or ()):
            g.pop("cycle", None)
            _say(tac, ("cyc", tuple(g["units"]), t["id"]), "SP2: %s on the spears %s keeps the %d s cycle" % (
                ", ".join(g["units"]), t["id"], SP2_CONTACT_S))


def endgame(tac, st, foes):
    """(own riders, enemy spears) when only own cavalry is left against only enemy spears and pikes, else None."""
    out = set(getattr(tac, "withdrawn", None) or ())
    own = [u for u in st["units"] if u.get("side") == "A" and u.get("kind") != "ship" and u["men"] > 0
           and not u.get("routing") and u["id"] not in out]
    live = [e for e in foes if e["men"] > 0 and not TRIP.rt(e, "T01-054", "twai_cavspear.endgame")]
    if not own or not live or any(u.get("kind") != "cav" for u in own):
        return None
    if not all(SPG.spear_db(tac, e) for e in live):
        return None
    return own, live


def chance(st, u, live):
    """Rule 3: the nearest spear or pike unit the rider may charge now (in melee with another own unit, or its rear
    free: it does not face the rider, no other spear unit covers its rear, a free lane to it), or None."""
    best = None
    for e in live:
        if not engaged(e, u, st):
            if SPG.front(e, u):
                continue
            rp = rear_point(e)
            others = [x for x in live if x["id"] != e["id"]]
            if HC.covered(st, u, e, [x for x in others if _d(_p(x), rp) < SP2_COVER_M]):
                continue   # HC1 18.11.: busy, pinned or far side covers weigh 0.3 (PK2 forecast weights)
            if any(_seg(_p(x), _p(u), rp) < 0.5 * float(x.get("width") or 30.0) + SP2_LANE_M for x in others):
                continue
        if best is None or _d(_p(u), _p(e)) < _d(_p(u), _p(best)):
            best = e
    return best


def _wait_points(tac, riders, live):
    """Wait points SP2_WAIT_M beyond the enemy, each on its rider's own side of it (no ride through the spears);
    riders closer than SP2_SPREAD_DEG round the enemy are spread apart round their mean angle."""
    c = (sum(e["x"] for e in live) / len(live), sum(e["z"] for e in live) / len(live))
    r = SP2_WAIT_M + max(_d(c, _p(e)) for e in live)
    ang = sorted((math.degrees(math.atan2(u["x"] - c[0], u["z"] - c[1])), u["id"]) for u in riders)
    groups, out = [], {}
    for a, uid in ang:
        if groups and a - groups[-1][-1][0] < SP2_SPREAD_DEG:
            groups[-1].append((a, uid))
        else:
            groups.append([(a, uid)])
    for grp in groups:
        mid = sum(a for a, _ in grp) / len(grp)
        for i, (_a, uid) in enumerate(grp):
            a = math.radians(mid + (i - 0.5 * (len(grp) - 1)) * SP2_SPREAD_DEG)
            p = (c[0] + math.sin(a) * r, c[1] + math.cos(a) * r)
            if hasattr(tac, "clamp_to_map"):
                p = tac.clamp_to_map(p)
            out[uid] = (p, c)
    return out


def skirmisher(tac, u):
    """Javelin cavalry (json role missile_cav) with ammunition skirmishes the spears from range (its own keep_range or
    PJ1 fire path, owner rule in SP1); rules 3 and 4 take it only once its ammunition is 0."""
    import twai_throwfirst as TF    # lazy, as _throws
    try:
        return (TF._ammo(u) or 0.0) > 0.0 and tac.db.role_of(u) == "missile_cav"
    except Exception:  # noqa
        return False


def _withdraw(tac, st, u, foes, groups, now, mem):
    import twai_retreat as RW    # lazy: the existing withdraw path (RW1), WF1 follows in Tactician.wd_group
    if RW.no_leave(tac):
        _say(tac, ("hold", u["id"]), "SP2: %s is the last rider, no rear chance, but the hold profile keeps it on the "
                                     "field: it waits" % u["id"])
        return False
    why = "SP2: last rider against only spears and pikes, no rear chance"
    if not RW.request(tac, u, why):
        return False
    tac.log("SP2: withdraw %s: the last rider against only spears and pikes, no rear attack without being caught for "
            "%d s" % (u["id"], now - mem["hope"]))
    _put(groups, u["id"], tac.wd_group(st, u, foes, why))
    return True


def _riders(tac, st, groups, own, live, foes, mem, now):
    skip = set(getattr(tac, "hands_off", None) or ()) | set(getattr(tac, "retreating", None) or {}) \
        | set(getattr(tac, "directives", None) or {})
    f5out = set(((tac.__dict__.get("_f5") or {}).get("out") or {}).keys())
    riders = [u for u in own if u["id"] not in skip and not skirmisher(tac, u)]   # javelins left: SP1 owner rule
    if not riders:
        mem["hope"] = None    # a skirmishing last rider is no "no chance"
        return
    _say(tac, ("end", tuple(sorted(u["id"] for u in own))), "SP2: only cavalry (%s) against only spears and pikes (%s):"
         " rear attacks only, else wait out of reach" % (", ".join(u["id"] for u in own), ", ".join(e["id"] for e in live)))
    waits = _wait_points(tac, riders, live)
    lone = len(own) == 1
    hopeless = False
    for u in riders:
        uid = u["id"]
        if uid in f5out:
            continue   # F5 leads its ride out, the recharge comes after
        cur = st["by_id"].get(mem["tgt"].get(uid) or "")
        if cur is not None and cur["id"] in {x["id"] for x in live} and _d(_p(u), _p(cur)) < SP2_COMMIT_M:
            e, how = cur, "keeps the charge on"
        else:
            e, how = chance(st, u, live), "charges"
        if e is not None:
            mem["tgt"][uid] = e["id"]
            _put(groups, uid, {"name": "SP2 charge %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                               "run": True, "on_target_lost": "halt", "melee": True})
            tac.notes[uid] = "SP2: %s %s (rear or in melee), never the front" % (how, e["id"])
            _say(tac, ("ch", uid, e["id"], now // 30), "SP2: %s %s %s from the rear or in melee" % (uid, how, e["id"]))
            continue
        mem["tgt"].pop(uid, None)
        hopeless = lone
        p, c = waits[uid]
        _put(groups, uid, {"name": "SP2 wait %s" % uid, "units": [uid], "task": "move", "to": [p[0], p[1]],
                           "shape": "free", "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "face": [c[0], c[1]],
                           "run": True})
        tac.notes[uid] = "SP2: waits out of reach for a rear chance"
        _say(tac, ("wait", uid, now // 30), "SP2: %s waits at (%.0f, %.0f), %d m beyond the spears, for a rear chance" % (
            uid, p[0], p[1], SP2_WAIT_M))
    if not hopeless:
        mem["hope"] = None
        return
    if mem["hope"] is None:
        mem["hope"] = now
    if now - mem["hope"] >= SP2_HOPE_S:
        _withdraw(tac, st, riders[0], foes, groups, now, mem)


def apply(tac, st, groups, foes):
    """SP2 hook (Tactician.step, after F3, before F5): the 5 s cycle for led riders the executor cycles, and the
    endgame against only spears and pikes. Changes groups in place; never raises."""
    if not SP2_ON:
        return
    keep = [dict(g) for g in groups]
    PP.publish(tac, st)   # PK2: st["pk1_pinned"] already before twai_pikes.apply (same positions); never raises
    try:
        mem = _mem(tac)
        now = st["tick"]
        if mem["tick"] is not None and now < mem["tick"]:
            mem["c"], mem["tgt"], mem["hope"] = {}, {}, None    # a new battle
            mem.pop("set", None)
        mem["tick"] = now
        no_recharge(tac, st, groups, now)   # SP2 fix 09.12.: settlement, no recharge into spears after a pull out
        _cycle_back(tac, st, groups)
        late = getattr(tac, "phase", None) in ("engage", "pursuit") and not getattr(tac, "hopeless", False)
        eg = endgame(tac, st, foes) if late else None
        if eg is None:
            mem["hope"] = None
            return
        _riders(tac, st, groups, eg[0], eg[1], foes, mem, now)
    except Exception as e:      # a running battle must not stop because of one rule
        groups[:] = keep
        if not tac.__dict__.get("sp2_broken"):
            tac.sp2_broken = True
            tac.log("SP2: error (%s: %s), the groups stay as they were this tick" % (type(e).__name__, e))
