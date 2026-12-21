"""twai_siegegenbox.py - SGB1: in a siege attack the flank guard riders help the general (owner siege test 20261221_195615).

Owner: "our riders totally ignored my riders when they crossed the river and came to them across the river again; our
general was then all alone against my general". Only the defender's general came out. The flank guard riders of the
staging line stood 135 to 209 m away and never moved: their engage distance is 120 m from the slot (twai_siegecav.guard_m)
and the sally rule only picks units within 120 m of the enemy. The field rule for this (Z13z7 general_guard_groups, GE1
help_groups) is never reached in a siege attack (Tactician.step returns into siege_attack_finish before it).

Owner decisions 21.12.: (1) the flank guard riders leave their posts to help the general; (2) the general rides toward his
helpers while he is not in melee, in melee he holds and fights until they arrive; (3) the riders react at 200 m.

Rule (switch SGB1_ON), one hook in twai_siege.SiegeAttack.step right after the sally loop:
- Threat: a known enemy (twai_enemyview: seen, or a ghost at its last seen spot for at most SGB1_SEEN_S) that is not
  routing, not inside the walls and not on a wall, within SGB1_THREAT_M of our general or of a flank guard rider's slot, or
  in melee with our general (that one counts everywhere).
- Helpers: free riders (no job, not carrying, not riding with the gate pack, not routing, not in melee with something else),
  nearest to the threat first, added one at a time until the force check (twai_forecast.decide, as SCV1 sally and guard)
  says our side wins; at most SGB1_MAX. Our general counts as a mate when he is within SGB1_GEN_MATE_M of the threat. They
  attack it with run (a ghost: they gather at the general). Even all helpers losing the force check: they still go when the
  threat is in melee with the general (he must not fight alone), else none and the general rides to the nearest own unit.
- Never chase into danger: no helper goes at a threat in range of a live tower (twai_stageslot.tower_range, the loaded
  data) or inside the walls, unless it is in melee with our general.
- General (not in melee, threat within SGB1_THREAT_M): rides (run) toward the nearest helper; holds his place once a
  helper is within SGB1_HELP_M of him or at the threat. In melee he gets no order here (his own reflex holds the fight).
- End: the threat routs, dies, goes inside the walls, is out of sight for good or more than SGB1_THREAT_M + SGB1_KEEP_M
  from the general and every slot: the helpers are free again (the flank guard takes them back to their slots) and the
  general goes back to his slot by the old rules.
- Not in phase "city" (the riders are in the gate queue or inside).
SGB1b (switch SGB1B_ON, owner 21.12.): waiting foot helps too. Spears and pikes first, then heavy melee foot (armour_ref
>= 40; the Z13z7 general_guard_groups ranking), from the foot that waits outside (no job, no equipment, no TW1 escort, not
on or inside the wall, not in a gate march), only at a threat within SGB1_FOOT_M of the foot unit. One shared pool with the
riders, ordered by arrival time (distance / run speed); against a rider threat a spear counts SGB1_EQUAL_S nearer. The
helper leaves busy when the threat is gone and the siege code gives it its old order (the staging line) the next tick.
Log prefix "SGB1: ", one line per change. State on the SiegeAttack object: sa._sgb1. Never raises: on an error no groups.
"""
import twai_enemyview as VI
import twai_forecast as FC
import twai_siegecav as SCV
import twai_stageslot as STS
from twai_unitq import dist_pt as _d
from twai_unitq import xz_pos as _p

SGB1_ON = True            # switch (owner 21.12.)
SGB1_THREAT_M = 200.0     # owner 21.12.: the riders react when an enemy is this near the general or a flank guard slot
SGB1_MAX = 3              # chosen: at most this many helpers per threat
SGB1_SEEN_S = 30          # chosen: an enemy out of sight counts at its last seen spot this long
SGB1_KEEP_M = 50.0        # chosen: a threat ends this far beyond SGB1_THREAT_M (no flicker on the border)
SGB1_GEN_MATE_M = 60.0    # per the brief: our general counts in the force check when this near the threat
SGB1_HELP_M = 40.0        # per the brief: the general holds when a helper is this near him
SGB1_RECHECK_S = 10       # chosen: the force check is asked again this often per threat (it logs every call)
SGB1_MAX_THREATS = 3      # chosen: at most this many threats at a time
SGB1B_ON = True           # switch (owner 21.12.): waiting foot (spears, pikes, heavy foot) helps the general too
SGB1_FOOT_M = 150.0       # chosen, owner OK 21.12.: a foot unit helps only at a threat this near to it (foot is slow)
SGB1_EQUAL_S = 10.0       # owner: against a rider threat a spear counts this many seconds nearer than other helpers
SGB1_RUN_FOOT = 5.5       # chosen: run speed (m/s) of a foot unit without unit data (arrival time)
SGB1_RUN_RIDER = 9.0      # chosen: run speed (m/s) of a rider without unit data
SGB1_HEAVY_ARMOUR = 40    # as Z13z7 general_guard_groups: heavy foot has armour_ref >= 40
LBL = "SGB1: "


def _mem(sa, now):
    m = getattr(sa, "_sgb1", None)
    if m is None or now < m.get("t", now):   # a new battle: the tick went back
        m = sa._sgb1 = {"act": {}, "hold": None, "gen": None, "t": now}
    m["t"] = now
    return m


def _slots(sa, riders):
    """Flank guard slot points: the STS1 slot of each rider (else where the rider stands)."""
    sl = STS.mem(sa).get("slots") or {}
    out = []
    for u in riders:
        s = sl.get(u["id"])
        out.append(tuple(s["pos"]) if s and s.get("what", "riders") == "riders" else _p(u))
    return out


def _free_riders(sa, st, cav, busy, foes):
    """Riders that may help: no job, not carrying, not in the gate pack, not routing, outside the walls."""
    tac, c = sa.tac, sa.tac.city
    try:
        locked = sa.locked(st)
    except Exception:  # noqa
        locked = set()
    out = []
    for u in cav:
        uid = u["id"]
        if (uid in busy or uid in sa.jobs or uid in locked or uid in getattr(sa, "reocc", {}) or u.get("routing")
                or (u.get("men") or 0) <= 0 or SCV.burner(sa, uid) or SCV._riding(sa, uid)
                or c.is_inside(u["x"], u["z"]) is True or tac.elevated(u) is True):
            continue
        out.append(u)
    return out


def _foot_kind(tac, u):
    """SGB1b: 'spear' (spear or pike), 'heavy' (melee foot, armour_ref >= 40) or None (the Z13z7 general_guard_groups ranking)."""
    from twai_tactics import UnitDB, is_cav, is_missile, is_spear   # lazy: twai_siege imports this module at load time
    d, r = tac.db.get(u["type"]), tac.db.role_of(u)
    if is_cav(r) or is_missile(r):
        return None
    if is_spear(d, r):
        return "spear"
    return "heavy" if UnitDB.armour_ref(d) >= SGB1_HEAVY_ARMOUR else None


def _free_foot(sa, st, foot, busy, fk):
    """SGB1b: the foot that waits outside and may help (fk gets {id: 'spear' | 'heavy'}). Not in the siege jobs, not a
    carrier or crew, not a TW1 escort, not in a gate march, not locked, not routing, not inside the walls or on a wall, and
    not in range of a tower. The waiting foot of SiegeAttack.step (rest) is built after this hook, so the state of the
    last tick is used."""
    tac, c = sa.tac, sa.tac.city
    q = getattr(sa, "_gq1", None)
    if not foot or getattr(sa, "open_gates", None) or (q is not None and getattr(q, "fwd", None)):
        return []   # a gate is open or about to break: the foot marches, it does not wait
    import twai_towerwalk as TW1
    try:
        locked = sa.locked(st)
    except Exception:  # noqa
        locked = set()
    no = set(locked) | set(busy) | set(TW1._carriers(sa, foot)) | set(getattr(sa, "_tw1", None) or ())
    no |= set(getattr(sa, "reocc", None) or ()) | set(getattr(sa, "follow", None) or ()) | set(getattr(sa, "pincer", None) or ())
    no |= set((getattr(sa, "burn", None) or {}).get("units") or ()) | set(getattr(tac, "hands_off", None) or ())
    no |= {g.get("uid") for g in (getattr(sa, "gal", None) or {}).values()}
    no |= {i for i, k in (getattr(sa, "kinds", None) or {}).items() if k and i not in (getattr(sa, "no_equip", None) or ())}
    r = STS.tower_range(sa)[0]
    tw = [tuple(t) for t in STS.towers(sa)]
    out = []
    for u in foot:
        uid = u["id"]
        if (uid in no or u.get("routing") or (u.get("men") or 0) <= 0 or SCV._riding(sa, uid)
                or c.is_inside(u["x"], u["z"]) is True or tac.elevated(u) is True
                or any(_d(t, _p(u)) <= r for t in tw)):
            continue
        k = _foot_kind(tac, u)
        if k:
            fk[uid] = k
            out.append(u)
    return out


def _run(tac, u, foot):
    """Run speed (m/s) for the arrival time: the unit data, else a fixed value per kind."""
    try:
        v = float(tac.db.get(u["type"])["speed_run"])
        if v > 0:
            return v
    except Exception:  # noqa
        pass
    return SGB1_RUN_FOOT if foot else SGB1_RUN_RIDER


def _rank(sa, e, pool, fk, keep):
    """The pool in the order of going: SGB1B off: by distance to e. On: by arrival time, a spear counts SGB1_EQUAL_S nearer
    against a rider threat; a foot unit only within SGB1_FOOT_M of e (SGB1_KEEP_M more for a helper it already is)."""
    if not SGB1B_ON:
        return sorted(pool, key=lambda u: _d(_p(u), _p(e)))
    tac, ee = sa.tac, _p(e)
    out = []
    for u in pool:
        d, ft = _d(_p(u), ee), u["id"] in fk
        if ft and d > SGB1_FOOT_M + (SGB1_KEEP_M if u["id"] in keep else 0.0):
            continue
        t = d / _run(tac, u, ft)
        if fk.get(u["id"]) == "spear" and e.get("kind") == "cav":
            t -= SGB1_EQUAL_S
        out.append((t, u))
    return [u for _t, u in sorted(out, key=lambda x: x[0])]


def _who(ids, fk):
    """Helper names for the log: with the kind (spear, heavy, rider) once a foot unit is among them."""
    if not [i for i in ids if i in fk]:
        return _names(ids)
    return " + ".join("%s (%s)" % (i, fk.get(i, "rider")) for i in ids)


def _danger(sa, e):
    """Why no helper may go at e (inside the walls, or in range of a live tower), else None."""
    c = sa.tac.city
    if c.is_inside(e["x"], e["z"]) is True:
        return "inside the walls"
    r = STS.tower_range(sa)[0]
    near = [t for t in STS.towers(sa) if _d(tuple(t), _p(e)) <= r]
    if near:
        return "in range of a tower (%d m)" % _d(tuple(near[0]), _p(e))
    return None


def _why_gone(sa, st, eid):
    u = (st.get("by_id") or {}).get(eid)
    if u is None or (u.get("men") or 0) <= 0:
        return "is dead"
    if u.get("routing"):
        return "routs"
    if sa.tac.city.is_inside(u["x"], u["z"]) is True:
        return "is back inside the walls"
    if u.get("visible") is False:
        return "is out of sight"
    return "is out of reach"


def _names(ids):
    return ", ".join(ids)


def _candidates(sa, st, foes, gen, slots, now):
    """{enemy id: {e, d, melee}}: the known enemies that count as a threat now (d: nearest of general and slots)."""
    tac, c = sa.tac, sa.tac.city
    out = {}
    try:
        known = VI.known(tac, st) if VI.VIS1_ON else list(foes)
    except Exception:  # noqa
        known = list(foes)
    for e in known:
        if e.get("kind") == "ship" or (e.get("men") or 0) <= 0 or e.get("routing"):
            continue
        if e.get("ghost") and now - e.get("seen_tick", now) > SGB1_SEEN_S:
            continue
        melee = bool(gen is not None and not e.get("ghost") and tac.contacts(gen, [e]))
        if not melee and (c.is_inside(e["x"], e["z"]) is True or tac.elevated(e) is True):
            continue
        ds = [_d(_p(e), s) for s in slots] + ([_d(_p(e), _p(gen))] if gen is not None else [])
        if not ds and not melee:
            continue
        out[e["id"]] = {"e": e, "d": min(ds) if ds else 0.0, "melee": melee,
                        "dg": _d(_p(e), _p(gen)) if gen is not None else None}
    return out


def _assign(sa, st, foes, e, melee, gen, pool, fk=None, keep=()):
    """(helpers, ratio, danger): helper units for threat e from pool, by the force check."""
    tac = sa.tac
    dg = _danger(sa, e)
    if dg and not melee:
        return [], 0.0, dg
    srt = _rank(sa, e, pool, fk or {}, keep)
    srt = [u for u in srt if not [x for x in tac.contacts(u, foes) if x["id"] != e["id"]]]
    mate_gen = gen is not None and _d(_p(gen), _p(e)) <= SGB1_GEN_MATE_M
    r = 0.0
    for k in range(1, min(SGB1_MAX, len(srt)) + 1):
        hs = srt[:k]
        mates = tuple(u["id"] for u in hs[1:]) + ((gen["id"],) if mate_gen else ())
        go, r = FC.decide(tac, st, hs[0], e, foes, tac.own(st), mates=mates, who="SGB1")
        if go:
            return hs, r, None
    if melee:
        return srt[:SGB1_MAX], r, None   # he must not fight alone
    return [], r, None


def _end(sa, m, eid, st, now):
    a = m["act"].pop(eid)
    why = _why_gone(sa, st, eid)
    ft = set(a.get("foot") or ())
    hs, fs = [i for i in a["helpers"] if i not in ft], [i for i in a["helpers"] if i in ft]
    back = ([("%s back to the flank guard" % _names(hs))] if hs else []) + ([("%s back to the siege order" % _names(fs))] if fs else [])
    sa.tac.log(LBL + "%s is gone (%s)%s" % (eid, why, (": " + ", ".join(back)) if back else ""))


def groups(sa, st, foes, cav, busy, now, general=()):
    """Hook in SiegeAttack.step (after the sally loop): [(group, why)] for the helpers and the general; the used units are
    added to busy. Switch off: []."""
    if not SGB1_ON:
        return []
    try:
        return _groups(sa, st, foes, cav, busy, now, general, getattr(sa, "_sgb1_foot", None) or ())
    except Exception as ex:  # noqa
        sa.tac.log(LBL + "error %r, no help orders" % (ex,))
        return []


def _groups(sa, st, foes, cav, busy, now, general, foot=()):
    tac = sa.tac
    m = _mem(sa, now)
    out = []
    gens = [u for u in general if not u.get("routing") and (u.get("men") or 0) > 0]
    gen = gens[0] if gens else None
    if sa.phase == "city":
        for eid in list(m["act"]):
            _end(sa, m, eid, st, now)
        m["hold"], m["gen"] = None, None
        return out
    STS.note(sa, st)
    riders = _free_riders(sa, st, cav, busy, foes)
    slots = _slots(sa, riders)
    fk = {}   # SGB1b: waiting foot that may help, {id: kind}; it is no threat source (slots, candidates stay riders)
    allp = riders + (_free_foot(sa, st, foot, busy, fk) if SGB1B_ON and foot else [])
    cand = _candidates(sa, st, foes, gen, slots, now)
    act = m["act"]
    for eid in list(act):   # ends: gone, or farther than the keep distance (a melee with the general keeps it)
        c = cand.get(eid)
        if c is None or not (c["melee"] or c["d"] <= SGB1_THREAT_M + SGB1_KEEP_M):
            _end(sa, m, eid, st, now)
    new = sorted([k for k, c in cand.items() if k not in act and (c["melee"] or c["d"] <= SGB1_THREAT_M)],
                 key=lambda k: cand[k]["d"])
    for k in new:
        if len(act) < SGB1_MAX_THREATS:
            act[k] = {"helpers": [], "chk": None, "said": None, "t0": now}
    taken = set()
    for eid in sorted(act, key=lambda k: cand[k]["d"]):
        a, c = act[eid], cand[eid]
        e, by = c["e"], {u["id"]: u for u in allp}
        pool = [u for u in allp if u["id"] not in taken]
        hs = [by[i] for i in a["helpers"] if i in by and i not in taken]
        if a["chk"] is None or now - a["chk"] >= SGB1_RECHECK_S or (a["helpers"] and not hs):
            hs, r, dg = _assign(sa, st, foes, e, c["melee"], gen, pool, fk, set(a["helpers"]))
            a["chk"], a["ratio"], a["danger"] = now, r, dg
        ids = [u["id"] for u in hs]
        a["foot"] = [i for i in ids if i in fk]
        if a["said"] != ids:
            who = ("general %s (%d m)" % (gen["id"], c["dg"])) if gen is not None and c["dg"] is not None \
                and c["dg"] <= SGB1_THREAT_M else "the flank guard (%d m from a slot)" % c["d"]
            if a.get("danger"):
                tac.log(LBL + "%s rides at %s but stands %s: nobody goes out" % (eid, who, a["danger"]))
            elif ids:
                tac.log(LBL + "%s rides at %s: %s help (force check %.1f%s)" % (
                    eid, who, _who(ids, fk), a.get("ratio", 0.0), ", in melee with the general" if c["melee"] else ""))
            else:
                tac.log(LBL + "%s rides at %s: no helper (force check %.1f), the general rides away" % (
                    eid, who, a.get("ratio", 0.0)))
            a["said"] = ids
        a["helpers"] = ids
        for u in hs:
            taken.add(u["id"])
            busy.add(u["id"])
            if e.get("ghost"):
                if gen is None:
                    continue
                g = {"name": "SGB1 help %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(_p(gen)),
                     "shape": "free", "positions": [{"unit": u["id"], "x": gen["x"], "z": gen["z"]}], "run": True,
                     "engage_within_m": 40}
                why = "rides to the general: %s was lost out of sight" % eid
            else:
                g = {"name": "SGB1 help %s" % u["id"], "units": [u["id"]], "task": "attack", "target": eid,
                     "run": True, "on_target_lost": "halt"}
                why = "helps the general against %s (flank guard leaves its post)" % eid if u["id"] not in fk else \
                    "helps the general against %s (waiting %s foot leaves the staging line)" % (eid, fk[u["id"]])
            out.append((g, why))
    out += _general(sa, st, foes, m, gen, cand, busy, allp)
    return out


def _general(sa, st, foes, m, gen, cand, busy, riders):
    """The general's order while a threat is within SGB1_THREAT_M of him: ride to the nearest helper, hold when one is
    near; in melee none (his own reflex fights)."""
    tac, act = sa.tac, m["act"]
    if gen is None or not act:
        m["hold"], m["gen"] = None, None
        return []
    near = [k for k in act if cand[k]["dg"] is not None and cand[k]["dg"] <= SGB1_THREAT_M]
    if not near or tac.contacts(gen, foes):
        m["hold"], m["gen"] = None, None   # no threat at him, or in melee: the old rules and his reflex
        return []
    te = min(near, key=lambda k: cand[k]["dg"])
    by = {u["id"]: u for u in riders}
    hs = [by[i] for i in act[te]["helpers"] if i in by]
    gp = _p(gen)
    busy.add(gen["id"])

    def order(p, run, why, key):
        if m["gen"] != key:
            m["gen"] = key
            tac.log(LBL + why)
        return [({"name": "SGB1 general %s" % gen["id"], "units": [gen["id"]], "task": "move", "to": list(p),
                  "shape": "free", "positions": [{"unit": gen["id"], "x": p[0], "z": p[1]}], "run": run,
                  "engage_within_m": 40}, "SGB1: threat %s near the general" % te)]
    if m["hold"] is None and hs:
        h = min(hs, key=lambda u: _d(_p(u), gp))
        if _d(_p(h), gp) <= SGB1_HELP_M or _d(_p(h), _p(cand[te]["e"])) <= SGB1_HELP_M:
            m["hold"] = gp   # a helper is here or already at the threat: he stays
    if m["hold"] is not None:
        return order(m["hold"], False, "%s holds (helper near, %s at %d m)" % (gen["id"], te, cand[te]["dg"]), "hold")
    if hs:
        h = min(hs, key=lambda u: _d(_p(u), gp))
        return order(_p(h), True, "%s rides to %s (no helper near, not in melee)" % (gen["id"], h["id"]), "ride " + h["id"])
    mates = [u for u in tac.own(st) if u["id"] != gen["id"] and not u.get("routing") and (u.get("men") or 0) > 0
             and tac.city.is_inside(u["x"], u["z"]) is not True and u["id"] not in busy and u.get("kind") != "ship"]
    if not mates:
        return []
    h = min(mates, key=lambda u: _d(_p(u), gp))
    if _d(_p(h), gp) <= SGB1_HELP_M:
        return []
    return order(_p(h), True, "%s rides to %s (no helper, not in melee)" % (gen["id"], h["id"]), "ride " + h["id"])
