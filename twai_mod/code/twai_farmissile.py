"""twai_farmissile.py - FE1 fix 15.12.: one rider hunts an enemy missile or artillery unit that stands alone.

Owner 15.12. (game test 20261215_083702, village roman_minor_city_c): enemy artillery (Rom_Ballista, state kind "ranged")
counts like missile units in every "attack it?" question, and a missile or artillery unit that stands ALONE (no enemy cover
near it) should be attacked, in the village too. One rider is enough. In that battle E1.26 and E1.27 (ballistas, 40 men)
stood alone west of the village the whole battle while all AI riders sat in VIL1 jobs east and north: FE1 (twai_farfoes)
hunted only the enemy general, and only with riders of the free groups (Hammer, Flank, others), never a VIL1 rider.

Rules (called from twai_farfoes.hunt, so the same hook, the same switch FE1_ON, the same phase gate):
1. Target: a live enemy unit whose role is missile_inf, javelin_inf or artillery (never missile cavalry: that is a rider
   fight), not routing, not in contact with an own unit, with no enemy cover within FE1_ESCORT_M (twai_farfoes: another
   enemy unit that is not a missile or artillery unit, not routing, not a ship). A second ballista beside it is no cover.
2. Rider: a free shock or melee rider (not the general, not in melee, not riding out of F5, no chaser near, H1 level below
   FE1_ABORT_LEVEL) in a free group (Hammer, Flank, others, F3 gang) or a VIL1 rider group, that reaches the target within
   FE1_HUNT_REACH_S at its run speed with a clear lane (twai_farfoes.lane_clear without missile and artillery units: no other enemy within FE1_LANE_M of
   the straight ride, so no spear on the way). A rider a claim of another job writer holds (not VIL1 or an own job source) is left alone.
3. The best rider by value: twai_jobvalue.value (read only, one offer of job "attack") of the FE1M_EVAL nearest riders; the
   best one with value above 0 and a strength ratio at the KU1 bar of kind "missile_hunt" (twai_judge.threshold) is sent.
4. It is an OFFER: the rider's attack group goes into the groups and twai_arb5rider.offer (src FE1, kind "hunt") gives it
   to the ARB5 rider owner, which weighs it against the job the rider runs (the VIL1 job in a village attack): the best job
   wins, a running job is replaced only by an offer worth 1.2 times its value. No second weighing here.
5. A hunt holds until the target dies or routs, gets cover, is in melee, the rider is worn (H1 level 4), the lane is blocked or
   FE1M_HUNT_S s. One rider per target, at most FE1M_MAX_HUNTS targets at a time. twai_farfoes.hunting(eid) is true for these
   targets (F3 forms no gang on them).
Switch FE1M_ON. Log prefix "FE1: ". State tac._fe1m. Never raises."""
import twai_farfoes as FE
import twai_front2 as F2
import twai_gangup as GNG
import twai_tactics as T
from twai_unitq import mod_get as _mod
from twai_unitq import xz_pos as _p

FE1M_ON = True            # FE1 fix 15.12.: a lone missile or artillery unit is hunted by one rider
MIS_ROLES = ("missile_inf", "javelin_inf", "artillery")
FE1M_MAX_HUNTS = 2        # guessed: at most this many lone units are hunted at once (the army is not stripped of riders)
FE1M_EVAL = 4             # guessed: the value is read for the nearest riders only (the forecast is costly)
FE1M_PICK_S = 3           # a new pick for a target at most this often (the forecast again)
FE1M_HUNT_S = 120         # a hunt holds at most this long (the general's FE1_HUNT_S is 60, these units stand farther off)
VIL1_GROUP = "VIL1 riders "   # the name of a village rider group (twai_village)
JOB_CLAIM_SRC = ("VIL1", "F3", "CS1", "FE1", "HS1", "ADV45", "CH1")   # claims of rider job writers: the owner weighs them


def _mem(tac, now):
    m = tac.__dict__.get("_fe1m")
    if m is None or now < m.get("tick", -1):
        m = tac._fe1m = {"hunt": {}, "said": {}, "tick": now, "pick": {}}
    m["tick"] = now
    return m


def hunting(tac, eid):
    """True while this module hunts enemy eid."""
    return eid in ((tac.__dict__.get("_fe1m") or {}).get("hunt") or {})


def is_target_kind(tac, e):
    """A missile or artillery unit (kind ranged: javelin and bow foot, ballistas, onagers), never a rider."""
    try:
        return (not e.get("routing") and (e.get("men") or 0) > 0 and e.get("kind") != "ship"
                and tac.foe_role(e) in MIS_ROLES)
    except Exception:  # noqa
        return False


def cover_of(tac, c, e):
    """The enemy unit that covers e (another unit within FE1_ESCORT_M that is not a missile or artillery unit), or None."""
    for x in c.foes_list:
        if x["id"] == e["id"] or x.get("routing") or (x.get("men") or 0) <= 0 or x.get("kind") == "ship":
            continue
        if tac.foe_role(x) in MIS_ROLES:
            continue
        if T.dist(_p(x), _p(e)) < FE.FE1_ESCORT_M:
            return x
    return None


def lone(tac, c, e):
    """e is a hunt target now: missile or artillery, not in melee, no cover."""
    return is_target_kind(tac, e) and not tac.contacts(e, c.own) and cover_of(tac, c, e) is None


def _held(tac, c, uid):
    """A claim of another (non job) writer holds the rider: the hunt leaves it alone."""
    try:
        if GNG._arb_ok(c, uid):
            return False
        cl = __import__("twai_arbclaim").claim_of(tac, uid, c.now)
        return not (cl and cl.get("src") in JOB_CLAIM_SRC)
    except Exception:  # noqa
        return False


def _skip(tac):
    """The units no field rule may touch (withdrawn, hands off, retreating, in relief) as twai_front2._Ctx.skip, but
    WITHOUT the units of the village plan (VIL4f plan_owned): a VIL1 rider job is exactly what the rider owner weighs."""
    return (set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "hands_off", ()) or ())
            | set(getattr(tac, "retreating", {}) or {}) | set((getattr(tac, "relief", {}) or {}).values()))


def _pool(tac, c, gof, taken):
    """Free riders that may be offered: see rule 2 (without reach and lane, which depend on the target)."""
    out = []
    f5_out = (tac.__dict__.get("_f5") or {}).get("out") or {}
    names = tuple(GNG.FREE_GROUPS) + (VIL1_GROUP,)
    skip = _skip(tac)
    for u in c.own:
        g = gof.get(u["id"])
        if (u["id"] in taken or u["id"] in skip or tac.is_general(u) or c.role(u) not in GNG.GANG_ROLES
                or c.touch.get(u["id"]) or u["id"] in f5_out or g is None or not g["name"].startswith(names)
                or "waits" in g["name"] or g.get("pursue") or FE._level(tac, u["id"]) >= FE.FE1_ABORT_LEVEL
                or _held(tac, c, u["id"])):
            continue
        if any(not tac.contacts(x, c.own) and T.dist(_p(x), _p(u)) < T.CHASER_IN and tac.chaser_threat(x, u)
               for x in c.foes_list):
            continue
        out.append(u)
    return out


def _say(tac, m, key, now, text):
    FE._say(tac, m, key, now, text)


def lane_clear(tac, c, u, e):
    """twai_farfoes.lane_clear without the missile and artillery units (a second ballista beside the target or archers on
    the way are no block, rule 1): no other enemy (not routing) within FE1_LANE_M of the straight ride u to e. Spears,
    pikes and melee foot stay blockers: the rider does not ride into enemy spears on the way."""
    return not any(x["id"] != e["id"] and not x.get("routing") and tac.foe_role(x) not in MIS_ROLES
                   and FE._seg_d(_p(x), _p(u), _p(e)) < FE.FE1_LANE_M for x in c.foes_list)


def _value(tac, st, u, e):
    """(v, ratio) of u against e by twai_jobvalue (read only), or None."""
    JV = _mod("twai_jobvalue")
    v, g, p, r = JV.value(tac, st, u["id"], {"job": "attack", "tid": e["id"], "mates": (), "src": "FE1"})
    ratio = float("inf") if p >= 1.0 else p / max(1e-9, 1.0 - p)
    return v, ratio


def _pick(tac, st, c, e, pool, now):
    """The best rider by value for e: (unit, v, ratio) or None. The KU1 bar of kind missile_hunt is the ratio bar."""
    bar = _mod("twai_judge").threshold(tac, "missile_hunt")
    cand = [u for u in pool if T.dist(_p(u), _p(e)) <= FE._speed(tac, u) * FE.FE1_HUNT_REACH_S
            and lane_clear(tac, c, u, e)]
    cand.sort(key=lambda u: (T.dist(_p(u), _p(e)), u["id"]))
    best = None
    for u in cand[:FE1M_EVAL]:
        v, ratio = _value(tac, st, u, e)
        if v > 0.0 and ratio >= bar and (best is None or v > best[1]):
            best = (u, v, ratio)
    return best


def _end(tac, m, eid, now, why):
    h = m["hunt"].pop(eid, None)
    if h is not None:
        _say(tac, m, ("e", eid), now, "FE1: hunt on the lone missile unit %s ends (%s)" % (eid, why))


def hunt(tac, st, groups, foes):
    """Called by twai_farfoes.hunt on the final field groups. Changes groups in place; never raises."""
    if not FE1M_ON:
        return
    now = st["tick"]
    m = _mem(tac, now)
    if getattr(tac, "hopeless", False) or tac.phase not in ("engage", "pursuit") or not foes:
        m["hunt"].clear()
        return
    c = F2._Ctx(tac, st, groups, foes)
    c.foes_list = list(foes)
    gof = GNG.CC._group_of(c.groups)
    own = {u["id"]: u for u in c.own}
    keep = {}
    for eid, h in list(m["hunt"].items()):     # the running hunts first
        e, u = c.foes.get(eid), own.get(h["uid"])
        if e is None or not is_target_kind(tac, e):
            _end(tac, m, eid, now, "it is dead, routs or is out of sight")
        elif u is None or u["id"] in _skip(tac) or u.get("routing") or FE._level(tac, u["id"]) >= FE.FE1_ABORT_LEVEL:
            _end(tac, m, eid, now, "the rider is worn or gone")
        elif now - h["t0"] >= FE1M_HUNT_S:
            _end(tac, m, eid, now, "%d s" % FE1M_HUNT_S)
        elif tac.contacts(e, c.own) and e["id"] not in {x["id"] for x in c.touch.get(u["id"], [])}:
            _end(tac, m, eid, now, "it is in melee with other own units")
        elif cover_of(tac, c, e) is not None:
            _end(tac, m, eid, now, "it got cover")
        elif e["id"] not in {x["id"] for x in c.touch.get(u["id"], [])} and not lane_clear(tac, c, u, e):
            _end(tac, m, eid, now, "an enemy block stands in the way")
        else:
            keep[eid] = u
    taken = {u["id"] for u in keep.values()}
    gen_hunt = (tac.__dict__.get("_fe1h") or {}).get("hunt") or {}
    taken |= set(gen_hunt.get("units") or ())      # the riders of the general hunt are not used here
    if len(m["hunt"]) < FE1M_MAX_HUNTS:
        pool = None
        for e in sorted(c.foes_list, key=lambda x: x["id"]):
            if len(m["hunt"]) >= FE1M_MAX_HUNTS:
                break
            if e["id"] in m["hunt"] or not lone(tac, c, e):
                continue
            if now - m["pick"].get(e["id"], -10 ** 9) < FE1M_PICK_S and now >= m["pick"].get(e["id"], 0):
                continue
            m["pick"][e["id"]] = now
            if pool is None:
                pool = _pool(tac, c, gof, taken)
            got = _pick(tac, st, c, e, [u for u in pool if u["id"] not in taken], now)
            if got is None:
                continue
            u, v, ratio = got
            m["hunt"][e["id"]] = {"uid": u["id"], "t0": now}
            keep[e["id"]] = u
            taken.add(u["id"])
            _say(tac, m, ("s", e["id"]), now, "FE1: %s hunts the lone %s unit %s (no cover within %.0f m): value %.0f, "
                 "ratio %.1f" % (u["id"], "artillery" if tac.foe_role(e) == "artillery" else "missile", e["id"],
                                 FE.FE1_ESCORT_M, v, ratio))
    for eid, u in keep.items():
        e = c.foes[eid]
        g = {"name": "FE1 hunt %s" % u["id"], "units": [u["id"]], "task": "attack", "target": eid, "run": True,
             "on_target_lost": "halt"}
        GNG._single(c, u["id"], g)
        _mod("twai_arb5rider").offer(tac, u["id"], "FE1", g, "hunt", eid, now, [])
        tac.notes[u["id"]] = "FE1: hunts the lone %s unit %s" % (
            "artillery" if tac.foe_role(e) == "artillery" else "missile", eid)
