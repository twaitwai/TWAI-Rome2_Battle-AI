"""twai_pursuit2.py - PU2 (owner 24.11., game test 20261124_000650): the cavalry leader rides down routers longer.

Why: "The riders were great, but they could have ridden down the fleeing troops a bit longer, prioritised by their
remaining men and nearness." In the log A1.5 was held by guard and F5 jobs from 00:19:23, chased E1.2 at 00:20:18
(it rallied by 00:20:28), then E1.4 (gone by 00:21:06), and was back on its hammer arc at 00:21:13; E1.2 and E1.3
rallied and had to be fought again. The old pursuit picks the nearest router anew every tick.

Owner order: routers with MORE men left first (they can rally), then the nearer ones (eta).

Rules (called by twai_cmdcav.apply after CMD4's own pass, field only, switch PU2_ON; never raises):
- Pursuers: twai_cmdcav.candidates (cavalry formation riders, not the general, not routing, CH1 men share, not
  wavering, no Claude or Plan group, no CH1-exempt group: exits, escapes, guards, CS1, withdraw; no exit or emergency
  claim, not in melee with enemy foot), minus keep members (F5 cycle, SV evades, melee with an enemy rider, guard
  jobs), minus running CMD4 members (an enemy rider threat the group answers), minus PROTECT jobs. SR1's hunter test
  applies except its ammunition clause: a missile rider without javelins is a melee rider against routers.
- The general is never ordered here: he keeps his own rules (GN1, GE, CMD4b, "General pursues"). His pursuit and any
  other own attack on a router counts as that router's pursuer.
- Outside phase pursuit (and goal not pursue) a rider is taken only with no standing enemy within PU2_NEAR_M and a
  hammer only once it started (tac.hammer_go), as hammer_groups. Goal "save the army": no pursuit.
- Prey: routing, men left, visible, no non-missile enemy rider within PU2_CAV_M of it (routing_prey), not within
  twai_spearring's 80 m ring of free spears, pikes or hoplites and no hunt path past one (no ride into a spear front).
- New pick: within PU2_PICK_FWD_M ahead of the line anchor and PU2_PICK_M of the rider (the old limits). A running
  chase holds to PU2_LEASH_FWD_M and PU2_KEEP_M (longer). Order: men left (more first), then the eta of the nearest
  free rider. One pursuer per router; a second only for riders left over and a router with more men than its pursuer (PU2_MANY_R).
- A chase is sticky until its router is destroyed, out of sight or off the map, rallied, out of the leash, or covered
  by enemy riders or spears; then the rider takes the next router by the same order. A rallied router is a normal
  enemy at once: no pursuit order on it is written again.
- Orders: the old pursuit group shape ("Pursuit <uid>", attack, run, pursue, on_target_lost halt), so ARB, front2,
  pikes, IR1, linekeep and F3 treat it as before; CH1, IR1, WR1 and ESC1 still judge it after CMD4. Claims go into
  F3's claim table (tac._f3["claim"]) so hammer_groups and the general skip these routers next tick.
- Log: "PU2: cavalry A1.5 rides down E1.2 (75 men left, 120 m), next E1.3", "PU2: cavalry A1.5 leaves E1.2 (rallied)".
- PU2b (switch PU2B_ON): an enemy rider that CMD4 answers (fix 24.11.: any worth, the leader has taken it on)
  (twai_gangpower.strength), or a routing one, does not cover a router; an unanswered fresh shock rider still does. chase_for lets
  twai_genguard release a guard rider to a router with at least PU2B_MEN men left.
"""
import math
import sys
import types

import twai_cavhold as CH

PU2_ON = True              # owner 24.11.: new switches on; False = the engine exactly as before
PU2_PICK_FWD_M = 350.0     # as Tactician.routing_prey: a new chase only on a router this far ahead of the line anchor
PU2_PICK_M = 300.0         # as routing_prey (250 hammer, 300 general): a new chase only this close to the rider
PU2_LEASH_FWD_M = 500.0    # guessed (owner 24.11. "ride them down longer"): a running chase holds this far ahead ...
PU2_KEEP_M = 400.0         # guessed: ... while its router stays this close to the rider
PU2_CAV_M = 250.0          # as routing_prey: no non-missile enemy rider this close to the router
PU2_NEAR_M = 150.0         # as hammer_groups standing_near: outside phase pursuit no standing enemy this close
PU2_MANY_R = 1.0           # guessed: a router with more men than this times its pursuer's men may get a second one
PU2_MAX = 2                # at most this many pursuers per router
PU2B_ON = True             # PU2b (owner 24.11.): an enemy rider CMD4 answers and weak (gangpower) blocks no router;
                           # GE3 lets a guard rider go to a big router (chase_for); False = PU2 as before
PU2B_MEN = 40              # PU2b (owner): a guard gives way only to a router with at least this many men left
PU2_PLAYER_HOPELESS_ON = True   # owner 14.12.: no rider chases a ROUTER before the battle is hopeless for the PLAYER (his own
                                # hopeless rules H6 verdict and LOST1 with the sides swapped, chase_ok); False = as before
PU2_PH_GAP_S = 10          # chosen by us: the hold clocks of chase_ok restart after this many seconds without a check
PU2_PH_SAY_S = 30          # chosen by us: the "no chase of routers" line at most this often
PU2_ENGINE_REORDER_ON = True   # owner 14.12./15.12.: a rider that runs after routers on its own (the game engine pursues after a
                               # won melee, no TWAI order) gets its order again (engine_step); False = as before
PU2E_GAP_S = 6             # chosen by us: a rider gets a fresh order for this at most every this many seconds
PU2E_CONFIRM_S = 2         # chosen by us: the signs must hold this many seconds in a row (no one-tick noise)
PU2E_WIN_S = 3             # chosen by us: speed and heading come from the position this many seconds back
PU2E_SPEED_MS = 4.0        # chosen by us: slower than this (m/s) is not a ride, the engine's melee shuffle
PU2E_NEAR_M = 100.0        # chosen by us: the router this close ahead of the rider
PU2E_FOE_M = 60.0          # chosen by us: a standing enemy this close = the rider fights it, untouched
PU2E_COS = 0.6             # chosen by us: heading within about 53 degrees counts as "toward"
PU2E_SAY_S = 10            # owner 15.12.: the log line per rider at most this often
PROTECT = ("Cover MC1", "F3 gang", "FE1 ", "Relief")   # rider threat answers and emergencies keep their riders
AMMO = "missile cavalry without ammunition"            # twai_spearring.hunter_ok reason PU2 ignores
HAMMERS = ("hammer_left", "hammer_right")              # outside pursuit a hammer pursues only once it started
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


from twai_unitq import group_name as _name
from twai_unitq import err_mem as _err_mem   # P2b B err


def _mem(tac, now):
    m = tac.__dict__.get("_pu2")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # new battle: time went backwards
        m = tac.__dict__["_pu2"] = {"tick": None, "job": {}, "err": False}
    return m


def _err(tac, m, e):
    _err_mem(tac, m, "PU2 error: %s: %s", e)


def chase_ok(tac, st):
    """Owner 14.12.: may a rider chase a ROUTING enemy? Only when the battle is hopeless for the player: (A) his H6
    verdict with the sides swapped says lost for twai_verdict.HOLD_S in a row, or (B) LOST1 with the sides swapped
    (twai_lostcheck.mirror_lost). Sticky for the battle. Once per tick (tac._pu2["ph"]). Never raises: an error logs once
    and closes the gate (False). Switch off: always True."""
    if not PU2_PLAYER_HOPELESS_ON:
        return True
    m = None
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        ph = m.get("ph")
        if ph is None or (ph["tick"] is not None and now < ph["tick"]):   # first call or a new battle
            ph = m["ph"] = {"tick": None, "open": False, "t6": None, "lost": {}, "said": None}
        if not ph["open"] and ph["tick"] != now:
            _ph_eval(tac, st, now, ph)
        ph["tick"] = now
        return ph["open"]
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
        return False


def _ph_eval(tac, st, now, ph):
    """One check per tick: mirror the verdict indicators to the player's view, test H6 and LOST1, log, set ph["open"]."""
    VD, GU, LC = _mod("twai_verdict"), _mod("twai_giveup"), _mod("twai_lostcheck")
    if ph["tick"] is not None and now - ph["tick"] > PU2_PH_GAP_S:   # not checked for a while: the hold clocks restart
        ph["t6"], ph["lost"] = None, {}
    v = getattr(tac, "verdict", None)
    ind = getattr(v, "ind", None)
    if v is None or getattr(v, "broken", False) or not ind or "rate_own" not in ind:
        ph["t6"], ph["lost"] = None, {}
        return
    b = dict(getattr(tac, "battle", None) or {})
    b["ai"] = {"attacker": "defender", "defender": "attacker"}.get(b.get("ai"))
    prof = GU.battle_profile(b)[2]   # the player's give-up profile (the sides swapped)
    mi = dict(ind)
    mi.update({"own": ind["foe"], "foe": ind["own"], "balance": 100.0 - ind["balance"], "rate_own": ind["rate_foe"],
               "rate_foe": ind["rate_own"], "trend": -(ind.get("trend") or 0.0)})
    cok = getattr(v, "contact_ok", True)
    lvl = VD.Verdict.judge(types.SimpleNamespace(giveup=prof, contact_ok=cok), mi)[0]   # H6 for him
    ph["t6"] = (now if ph["t6"] is None else ph["t6"]) if lvl == "lost" else None
    why = "H6 lost" if ph["t6"] is not None and now - ph["t6"] >= VD.HOLD_S else None
    gate = (cok and getattr(tac, "phase", None) in ("engage", "pursuit") and prof.get("after") != "hold"
            and bool(getattr(LC, "LOST1_ON", False)))   # the CMD5c gates for him
    if gate:
        t = LC.mirror_lost(tac, st, mi, ph["lost"], now)
        why = why or (("LOST1 " + t) if t else None)
    else:
        ph["lost"] = {}
    loss = GU.own_losses(mi) if mi.get("own") else 0.0
    if why:
        ph["open"] = True
        tac.log("PU2: player hopeless (%s, his balance %d, his losses %d %%): cavalry may chase routers" % (
            why, round(mi["balance"]), round(loss)))
    elif ph["said"] is None or now - ph["said"] >= PU2_PH_SAY_S:
        if any(u.get("side") == "E" and u.get("routing") and (u.get("men") or 0) > 0 and u.get("visible") is not False
               for u in st.get("units") or ()):
            ph["said"] = now
            tac.log("PU2: no chase of routers: player not hopeless (his balance %d, his losses %d %%, his level %s)" % (
                round(mi["balance"]), round(loss), lvl))


def apply(tac, st, groups, foes=None):
    """twai_cmdcav.apply hook (field, after CMD4): free riders ride down routers. Never raises."""
    if not PU2_ON:
        return
    m = None
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        chase_ok(tac, st)   # PU2 fix 14.12.: the player-hopeless clocks run every tick
        _apply(tac, st, groups, foes if foes is not None else tac.foes(st), m, now)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)


def pursuer(tac, uid):
    """The router uid chases under PU2, or None."""
    return ((tac.__dict__.get("_pu2") or {}).get("job") or {}).get(uid)


class _Ctx:
    def __init__(self, tac, st, foes):
        self.tac, self.st = tac, st
        self.ch = CH.Ctx(tac, st, {"u": {}})
        self.by = self.ch.by
        self.fwd = tac.axes()[0]
        self.anchor = tuple(tac.anchor)
        T = _mod("twai_tactics")
        self.cav = [c for c in foes if not c.get("routing") and (c.get("men") or 0) > 0
                    and T.is_cav(tac.db.role_of(c)) and tac.db.role_of(c) != "missile_cav"]
        self.stand = [e for e in foes if not e.get("routing") and (e.get("men") or 0) > 0]
        SR = _mod("twai_spearring")
        self.SR = SR
        self.sp = SR.free_spears(tac, st)

    def ahead(self, e):
        return (e["x"] - self.anchor[0]) * self.fwd[0] + (e["z"] - self.anchor[1]) * self.fwd[1]

    def bad(self, e, u, keep):
        """Why u may not (keep) chase e, or None."""
        if e is None or (e.get("men") or 0) <= 0:
            return "destroyed"
        if e.get("visible") is False:
            return "out of sight or off the map"
        if not e.get("routing"):
            return "rallied"
        fwd = PU2_LEASH_FWD_M if keep else PU2_PICK_FWD_M
        if self.ahead(e) > fwd:
            return "more than %d m ahead of the line" % fwd
        reach = PU2_KEEP_M if keep else PU2_PICK_M
        if _d(_p(u), _p(e)) > reach:
            return "more than %d m away" % reach
        c = next((c for c in self.cav if _d(_p(c), _p(e)) < PU2_CAV_M and not self.harmless(c, u)), None)
        if c is not None:
            return "enemy rider %s within %d m" % (c["id"], PU2_CAV_M)
        s = self.SR.ring(self.tac, self.st, _p(e), 0.0, self.sp)
        if s is not None:
            return "free spears %s within %d m" % (s["id"], self.SR.SR1_RING_M)
        s = self.SR.path_spear(self.tac, self.st, _p(u), _p(e), self.sp)
        if s is not None:
            return "way past free spears %s" % s["id"]
        return None

    def harmless(self, c, u):
        """PU2b: the enemy rider c blocks no router while CMD4 answers it (the cavalry leader has taken it on; a routing
        rider is not in self.cav). An unanswered fresh rider keeps its block."""
        if not PU2B_ON:
            return False
        try:
            return bool(_mod("twai_cmdcav").answers(self.tac, c["id"], self.st.get("tick")))
        except Exception:  # noqa
            return False

    def eta(self, u, e):
        return self.ch.eta(u, _p(e))


def chase_for(tac, st, uid, foes=None):
    """PU2b (twai_genguard hook): the router with at least PU2B_MEN men left that PU2 would let rider uid ride down now
    (phase pursuit or goal pursue, SR1 hunter test, PU2's prey veto), more men first, then eta; else None."""
    if not (PU2_ON and PU2B_ON) or not chase_ok(tac, st):   # owner 14.12.: not before the player is hopeless
        return None
    goal = (((getattr(tac, "board", None) or {}).get("goal") or {}).get("army"))
    if goal == "save the army" or not (getattr(tac, "phase", None) == "pursuit" or goal == "pursue"):
        return None
    c = _Ctx(tac, st, foes if foes is not None else tac.foes(st))
    u = c.by.get(uid)
    if u is None or u.get("routing") or not CH.rider(tac, u):
        return None
    now = st.get("tick") or 0
    ok, why = c.SR.hunter_ok(tac, st, u, now)
    if not ok and not (why == AMMO and not c.SR.locked(tac, uid, now)):
        return None
    es = [e for e in c.ch.enemy if e.get("routing") and (e.get("men") or 0) >= PU2B_MEN
          and c.bad(e, u, False) is None]
    return min(es, key=lambda e: (-(e.get("men") or 0), c.eta(u, e), e["id"])) if es else None


def _riders(c, groups, now, pursue):
    """{uid: unit} of the free riders, {uid: why} of the riders that may not pursue."""
    tac, st = c.tac, c.st
    C4 = _mod("twai_cmdcav")
    out, no = {}, {}
    for uid, (u, g, keep) in C4.candidates(c.ch, groups, now).items():
        if keep or C4.member(tac, uid, now) or _name(g).startswith(PROTECT):
            no[uid] = _name(g)
            continue
        ok, why = c.SR.hunter_ok(tac, st, u, now)
        if not ok and not (why == AMMO and not c.SR.locked(tac, uid, now)):
            no[uid] = why
            continue
        if not pursue and any(_d(_p(e), _p(u)) < PU2_NEAR_M for e in c.stand):
            no[uid] = "standing enemy within %d m" % PU2_NEAR_M
            continue
        role = (getattr(tac, "roles", None) or {}).get(uid)
        if not pursue and role in HAMMERS and not (getattr(tac, "hammer_go", None) or {}).get(role):
            no[uid] = "hammer waits for contact"
            continue
        out[uid] = u
    return out, no


def _others(c, groups, riders):
    """{router id: [uid]} of own units outside PU2's riders that attack a router (the general's pursuit too)."""
    n = {}
    for g in groups:
        e = c.by.get(g.get("target") or "")
        if g.get("task") != "attack" or e is None or not e.get("routing"):
            continue
        for uid in g.get("units") or ():
            if uid not in riders:
                n.setdefault(e["id"], []).append(uid)
    return n


def _many(c, e, uids):
    """The router has more men than PU2_MANY_R times the men of its pursuers: a second rider may come."""
    return (e.get("men") or 0) > PU2_MANY_R * sum((c.by.get(x) or {}).get("men") or 0 for x in uids)


def _apply(tac, st, groups, foes, m, now):
    job = m["job"]
    goal = (((getattr(tac, "board", None) or {}).get("goal") or {}).get("army"))
    phase = getattr(tac, "phase", None)
    ph_closed = not chase_ok(tac, st)   # owner 14.12.: the player is not hopeless yet
    if goal == "save the army" or ph_closed or (phase not in ("engage", "pursuit") and goal != "pursue"):
        for uid, eid in sorted(job.items()):
            tac.log("PU2: cavalry %s leaves %s (%s)" % (uid, eid, "goal save the army" if goal == "save the army"
                                                         else "player not hopeless" if ph_closed else "phase %s" % phase))
        job.clear()
        return
    c = _Ctx(tac, st, foes)
    pursue = phase == "pursuit" or goal == "pursue"
    riders, no = _riders(c, groups, now, pursue)
    have = {}
    for uid, eid in sorted(job.items()):
        u = riders.get(uid)
        why = c.bad(c.by.get(eid), u, True) if u is not None else "busy: %s" % no.get(uid, "not a free rider")
        if why is None:
            have[uid] = eid
        else:
            tac.log("PU2: cavalry %s leaves %s (%s)" % (uid, eid, why))
    on = _others(c, groups, riders)
    for uid, eid in sorted(have.items()):
        on.setdefault(eid, []).append(uid)
    prey = [e for e in c.ch.enemy if e.get("routing") and (e.get("men") or 0) > 0 and e.get("visible") is not False]
    free = [riders[uid] for uid in sorted(riders) if uid not in have]
    new = []
    for rnd in (1, 2):
        while free:
            opts = []
            for e in prey:
                n = len(on.get(e["id"]) or ())
                if (rnd == 1 and n > 0) or (rnd == 2 and (n != 1 or n >= PU2_MAX or not _many(c, e, on[e["id"]]))):
                    continue
                us = [u for u in free if c.bad(e, u, False) is None]
                if us:
                    u = min(us, key=lambda x: (c.eta(x, e), x["id"]))
                    opts.append(((-(e.get("men") or 0), c.eta(u, e), e["id"]), e, u))
            if not opts:
                break
            _k, e, u = min(opts, key=lambda o: o[0])
            have[u["id"]] = e["id"]
            on.setdefault(e["id"], []).append(u["id"])
            free.remove(u)
            new.append((u, e))
    for u, e in new:
        rest = sorted((x for x in prey if x["id"] != e["id"] and c.bad(x, u, False) is None),
                      key=lambda x: (-(x.get("men") or 0), c.eta(u, x), x["id"]))
        tac.log("PU2: cavalry %s rides down %s (%d men left, %d m), next %s" % (
            u["id"], e["id"], e.get("men") or 0, round(_d(_p(u), _p(e))), rest[0]["id"] if rest else "none"))
    m["job"] = have
    put = {}
    for uid, eid in have.items():
        put[uid] = {"name": "Pursuit %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
                    "pursue": True, "on_target_lost": "halt"}
        try:
            tac.notes[uid] = "PU2: rides down %s" % eid
        except Exception:  # noqa
            pass
    if put:
        _mod("twai_cmdcav")._put(groups, put)
    f3 = tac.__dict__.get("_f3")
    if isinstance(f3, dict) and isinstance(f3.get("claim"), dict):   # F3: hammer_groups and the general skip them
        for uid, eid in have.items():
            f3["claim"][eid] = uid


# ---------------------------------------------------------------------------------------------- PU2 fix 15.12. (b)
def engine_step(tac, ex, st, orders):
    """Commander hook (twai_general2, every tick, all battle types, after the order gates, before the executor writes
    lines). (1) chase_ok runs here once per tick, so its hold clocks never restart for lack of a caller. (2) Engine
    pursuit (owner 14.12.): the game lets a rider run down fleeing units after a won melee without our order. The signs,
    all from the state and the executor's memory (the bridge sends no per-unit target): while the battle is not hopeless
    for the player (chase_ok False) a rider (cavalry or the general) of ours moves faster than PU2E_SPEED_MS, heads at
    a ROUTING enemy within PU2E_NEAR_M, has no standing enemy within PU2E_FOE_M, and its order does not name a router and
    does not lead where it goes. After PU2E_CONFIRM_S such seconds it gets an order again: its group's order (the final
    one of this tick, else the last one sent), else a hold at the place it came from. At most every PU2E_GAP_S per
    rider. Returns orders (changed in place). Never raises."""
    m = None
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        ok = chase_ok(tac, st)
        ex.pu2_closed = not ok   # PU2 fix 15.12. (c): the executor's drift check ignores routers for riders while closed
        if not PU2_ENGINE_REORDER_ON or ok:
            return orders
        _engine(tac, ex, st, orders, m, now)
    except Exception as e:  # noqa: BLE001
        _err(tac, m, e)
    return orders


def _engine(tac, ex, st, orders, m, now):
    e = m.get("eng")
    if e is None or (e["tick"] is not None and now < e["tick"]):   # first call or a new battle
        e = m["eng"] = {"tick": None, "pos": {}, "run": {}, "gap": {}, "say": {}, "home": {}, "hold": {}}
    e["tick"] = now
    foes = [f for f in st["units"] if f.get("side") == "E" and f.get("kind") != "ship" and (f.get("men") or 0) > 0
            and f.get("visible") is not False and not f.get("ghost")]   # tac.foes drops routers (alive), so not used here
    routers = [f for f in foes if f.get("routing")]
    if not routers:
        e["run"].clear()
        e["pos"].clear()
        return
    stand = [f for f in foes if not f.get("routing")]
    by_id = st.get("by_id") or {f["id"]: f for f in foes}
    skip = getattr(tac, "hands_off", None) or ()
    job = m.get("job") or {}
    for u in st["units"]:
        uid = u["id"]
        if (u.get("side") != "A" or u.get("routing") or (u.get("men") or 0) <= 0 or u.get("kind") == "ship"
                or not (u.get("kind") == "cav" or u.get("general")) or uid in skip):
            continue
        h = e["hold"].get(uid)
        if h is not None:   # a hold put in for a stale attack on a router stays for PU2E_GAP_S, the group's attack must not undo it
            o_now = orders.get(uid)
            if now - h[0] >= PU2E_GAP_S or o_now is None or o_now[0] != "attack" or o_now[1] != h[2]:
                e["hold"].pop(uid, None)
            else:
                orders[uid] = h[1]
        hist = e["pos"].setdefault(uid, [])
        hist.append((now, float(u["x"]), float(u["z"])))
        while hist and now - hist[0][0] > PU2E_WIN_S + 2:
            hist.pop(0)
        bad = _engine_signs(tac, ex, u, hist, now, routers, stand, by_id, orders, job, e)
        if bad is None:
            e["run"].pop(uid, None)
            e["home"][uid] = (float(u["x"]), float(u["z"]))
            continue
        t0 = e["run"].setdefault(uid, now)
        if now - t0 < PU2E_CONFIRM_S or now - e["gap"].get(uid, -999) < PU2E_GAP_S:
            continue
        _engine_fire(tac, ex, u, bad, orders, e, now)


def _engine_signs(tac, ex, u, hist, now, routers, stand, by_id, orders, job, e):
    """(router, order, goal) when the signs hold for this rider, else None."""
    uid = u["id"]
    ref = next((h for h in hist if 2 <= now - h[0] <= PU2E_WIN_S), None)
    if ref is None or uid in job:
        return None
    dx, dz = float(u["x"]) - ref[1], float(u["z"]) - ref[2]
    dd = math.hypot(dx, dz)
    if dd / float(now - ref[0]) < PU2E_SPEED_MS:
        return None
    pos = (float(u["x"]), float(u["z"]))
    near = min(routers, key=lambda f: _d(pos, (f["x"], f["z"])))
    if _d(pos, (near["x"], near["z"])) > PU2E_NEAR_M or _cos((dx, dz), pos, (near["x"], near["z"])) < PU2E_COS:
        return None
    if any(_d(pos, (f["x"], f["z"])) <= PU2E_FOE_M for f in stand):
        return None
    o = orders.get(uid)
    if o is not None and o[0] == "keep":
        return None   # another module has the unit (a zone, the planner): not ours to correct
    if o is None:
        o = ex.last.get(uid)
    goal = None
    if o is not None:
        if o[0] not in ("move", "halt", "attack", "zone", "defend"):
            return None   # release, assault, occupy, withdraw ...: not ours to correct
        if o[0] == "attack":
            tgt = by_id.get(o[1])   # st["by_id"]: a hidden target is still there
            if tgt is not None and tgt.get("routing") and (((getattr(ex, "mem", None) or {}).get(uid) or {}).get("group")
                                                          or {}).get("pursue"):
                return None   # our own pursuit group names a router (F3, hammer pursuit, PU2): not the engine
            if tgt is not None and (tgt.get("men") or 0) > 0 and not tgt.get("routing"):
                goal = (tgt["x"], tgt["z"])   # else: gone, or a stale attack on a router that routed (the engine runs on
                #                               after it, repeating it would go on with the chase): goal None, a hold at home
        elif len(o) > 2:   # move, zone, defend, halt with a place
            goal = (getattr(ex, "walk", None) or {}).get(uid) or (o[1], o[2])   # a street walk: its current knot
    if goal is not None and _d(pos, goal) > 20.0 and _cos((dx, dz), pos, goal) >= PU2E_COS:
        return None   # it goes where it was told
    return near, o, goal


def _cos(v, a, b):
    """Cosine between the vector v and the direction a to b (1.0 when a and b coincide)."""
    n = math.hypot(b[0] - a[0], b[1] - a[1])
    k = math.hypot(v[0], v[1])
    if n < 1e-6 or k < 1e-6:
        return 1.0
    return (v[0] * (b[0] - a[0]) + v[1] * (b[1] - a[1])) / (n * k)


def _engine_fire(tac, ex, u, bad, orders, e, now):
    uid = u["id"]
    near, o, goal = bad
    new = o
    if o is None or (o[0] == "attack" and goal is None):   # nothing to repeat, or its target is gone
        hx, hz = e["home"].get(uid) or (float(u["x"]), float(u["z"]))
        new = ("halt", float(hx), float(hz))   # no group order to repeat: back to where it came from
        if o is not None:
            e["hold"][uid] = (now, new, o[1])   # the attack order of the group would come again next tick
    ex.last.pop(uid, None)
    orders[uid] = new
    e["gap"][uid] = now
    e["run"].pop(uid, None)
    if now - e["say"].get(uid, -999) >= PU2E_SAY_S:
        e["say"][uid] = now
        tac.log("PU2: %s ran after routing %s on its own (engine): new order %s" % (uid, near["id"], _odesc(new)))


def _odesc(o):
    if o[0] == "attack":
        return "attack %s" % o[1]
    if len(o) > 2 and o[0] in ("move", "halt", "zone", "defend"):
        return "%s (%.0f, %.0f)" % ({"halt": "hold at", "move": "move to"}.get(o[0], o[0] + " at"), o[1], o[2])
    return o[0]
