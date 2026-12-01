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
PROTECT = ("Cover MC1", "F3 gang", "FE1 ", "Relief")   # rider threat answers and emergencies keep their riders
AMMO = "missile cavalry without ammunition"            # twai_spearring.hunter_ok reason PU2 ignores
HAMMERS = ("hammer_left", "hammer_right")              # outside pursuit a hammer pursues only once it started
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _name(g):
    return str((g or {}).get("name") or "")


def _mem(tac, now):
    m = tac.__dict__.get("_pu2")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # new battle: time went backwards
        m = tac.__dict__["_pu2"] = {"tick": None, "job": {}, "err": False}
    return m


def _err(tac, m, e):
    if m is not None and m.get("err"):
        return
    if m is not None:
        m["err"] = True
    try:
        tac.log("PU2 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa
        pass


def apply(tac, st, groups, foes=None):
    """twai_cmdcav.apply hook (field, after CMD4): free riders ride down routers. Never raises."""
    if not PU2_ON:
        return
    m = None
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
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
    if not (PU2_ON and PU2B_ON):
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
    if goal == "save the army" or (phase not in ("engage", "pursuit") and goal != "pursue"):
        for uid, eid in sorted(job.items()):
            tac.log("PU2: cavalry %s leaves %s (%s)" % (uid, eid, "goal save the army" if goal == "save the army"
                                                         else "phase %s" % phase))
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
