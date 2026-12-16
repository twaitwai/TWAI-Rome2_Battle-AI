"""twai_cavjob.py - CMD4 fix 15.12.: the cavalry job book (cavalry leader design steps 4 and 5, parts P11 and P12).

Why: in game test 20261214_224408 the left riders changed their rear target several times a minute (F3, CS1, the hammer
re-pick: nobody owned the rider) and no rider group formed when a free enemy rider came. Owner 14./15.12.: rolling up the
player's rear is one target per rider; when danger comes (enemy cavalry) the riders form ONE pack again to defend; among
rider jobs the best one wins by value (twai_jobvalue v = G x P - R), a switch needs 1.2 x the running value after the hold
time (twai_arb5rider, family rule "ARB5 rider").

The book builds OFFERS and hands them to twai_arb5rider.offer (src "CMD4"); it overrides nothing. Called every tick from
twai_cmdcav._apply (one line, behind CMD4_JOB_ON). Its riders are the wing picture's riders (cavalry formation, not the
general) that are free (in contact with nothing but their own rear target), not wavering, no exit or emergency claim, not
withdrawn, not on a loan; skirmishers (javelin riders with ammunition) are left out: shock and melee riders only. A rider
under a safety group is offered too: the resolver leaves its final group alone. The resolver keeps one record per rider and src, so the book picks the best of its own jobs per rider by value and
offers that one (design said: all offers side by side).

Step 4, rear and pack offers (switch CMD4_JOB_ON)
- Rear offer: the army goal is attack, break the stand-off or hold (the target must be bound anyway), the rider is free (in
  contact with nothing but its own target). Targets: his foot (no rider, no elephant or chariot, no general, not routing)
  bound in melee with an own unit (twai_flankrule.bound) and in his line (twai_hammerside.line_body). One target per rider,
  nearest rear point first (CMD4_REAR_M behind the target); spears and pikes only where twai_cavspear.spear_ok (who "HM")
  says go. The assignment is kept until the target routs, dies, is no longer bound, SP2 refuses it, or IR1_MAX_S (90 s).
  The offer is the tactician's rear job Tactician.free_group(uid, tid, "hammer") (HS1's executor picks the way); when it
  wins, tac.assign[uid] follows it (finish), so the hammer agrees.
- Pack offer: a free enemy rider of the wing picture (twai_wingpic) reaches a rear rider within CH1_WINDOW_S, or the side
  turns "cover": every rear rider of that side is offered a move to the CH1 wait point (twai_cavhold.spear_at), valued as
  cover with the gain = the own power the free enemy riders reach (units not in melee, riders of the pack left out) shared
  over the pack's riders, P = 1 (twai_jobvalue move job with gain). The danger gone CMD4_STATE_S s: the pack ends and the rear
  offers (old targets while valid) are the book's choice again. With a pack and no skirmisher the CMD4 group's core is the
  pack's rider nearest the threat (pack_riders, hook in twai_cmdcav._core), so CMD4's own states (charge at its bars, else
  fall back) lead the pack.
Step 5, chess offers (switch CMD4_CHESS_ON, every CMD4_CHESS_S 5 s, the same rider books):
- "ride <other side>": the free riders of a side ride to the CH1 wait point of another side that has free enemy riders (the
  outnumbered pair to the strong pack, or the strong pack to the enemy riders). "As if they were there" (ride_value): gain =
  (his free riders there + the own power they reach) x the change of that wing's chance with the riders added
  at the fatigue they arrive with (twai_jobvalue.arrival_factor, ride seconds twai_forecast.eta, DeI rate, STR1 q); risk = the
  same for the wing they leave (the uncovered units: the power left behind, twai_reply.leaves_open_units) plus the riders' own
  risk at the destination ((1 - P) x their value, as every job pays it); v = gain - risk, shared over the riders. A winning ride is counted at the side it rides to
  (twai_wingpic.bound_for, fed by finish).
- "hunt <g>": his general when twai_farfoes.exposed, lane_clear (inside _form), not routing, not a "cover" wing, FE1's gang strength
  (_form) says go and no free enemy rider reaches him before our riders (GH2: contact before his help); the value is
  twai_jobvalue.value of the attack (general gain, forecast chance), per rider against its rear job. FE1's, F3's "general" and
  GH2's own shock rider hunts do not start on a general the book offered a hunt on in the last 2 s (chess_owns(tac, gid), the
  narrow gate: otherwise the hunt stays with them). A ride with an eta over twice CH1_WINDOW_S is not made (logged once per side
  and 30 s).
- Per rider the book keeps the better of its jobs: a running job for twai_commit.hold_for("F") seconds, then only 1.2 x better
  (ARB5R_SWITCH_X); the pack takes over at once at that factor. The resolver then weighs it against every other writer.

Log "CMD4: ..." on a change only. State tac._cmd4job. Never raises (an error logs once per minute and the book stands down).
"""
import math

from twai_unitq import mod_get as _m, xz_float as _p, dist_pt as _d

CMD4_JOB_ON = True       # CMD4 fix 15.12.: the job book (rear and pack offers); False = today
CMD4_REAR_M = 40.0       # guessed (= twai_cavhold.CH1_WAIT_M): the rear point of a target, this far behind it from our side
CMD4_GOALS = ("attack", "break the stand-off", "hold")   # army goals (twai_cmdgoal) in which the book offers
CMD4_UNBOUND_S = 4       # guessed: a rear target that is not bound for this long (s) ends the assignment (no flicker)
CMD4_OWNED_M = 60.0      # = the tactician's hammer "busy" radius: a rider this close to its own assigned target is not re-targeted
CMD4_ERR_S = 60          # an error is logged at most once per this many seconds
CMD4_CHESS_ON = False    # CMD4 fix 15.12. step 5: ride over to the other wing and hunt the general (False = step 4 only); owner 15.12. evening: off for the next game test, the ride value outbids other jobs too often (10 old scene pins), tune after the test
CMD4_CHESS_S = 5         # the chess offers are built this often (s); between builds the last ones stand
SRC = "CMD4"
PACK = "pack"
REAR = "rear"
RIDE = "ride"
HUNT = "hunt"
INF = float("inf")


def _mem(tac, now):
    m = tac.__dict__.get("_cmd4job")
    if not isinstance(m, dict) or (now is not None and m.get("t") is not None and now < m["t"]):   # a new battle
        m = tac.__dict__["_cmd4job"] = {"t": now, "rear": {}, "pack": {}, "said": {}, "err": None, "pids": {}, "pt": None, "pick": {}, "ride": {}, "cx": None, "live": False, "hunted": {},
                                        "n": {"rear": 0, "pack": 0, "offer": 0}}
    m["t"] = now
    return m


def _err(tac, e):
    try:
        now = getattr(tac, "tick", 0) or 0
        m = tac.__dict__.get("_cmd4job") or {}
        if m.get("err") is None or now - m["err"] >= CMD4_ERR_S or now < m["err"]:
            m["err"] = now
            _m("twai_diag").swallow(getattr(tac, "log", None), "CMD4", e, None)
    except Exception:  # noqa: BLE001
        pass


def on(tac=None):
    """The switch and the ARB5 rider owner (offers go nowhere without it)."""
    try:
        return bool(CMD4_JOB_ON and _m("twai_arb5rider").on_all())
    except Exception:  # noqa: BLE001
        return False


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _goal(tac):
    return ((getattr(tac, "board", None) or {}).get("goal") or {}).get("army")


# ---------------------------------------------------------------- the rear targets
def _foot_targets(tac, st, foes):
    """His foot in his line that is bound in melee with an own unit: the rear job's targets."""
    FL, HS, CH, T = _m("twai_flankrule"), _m("twai_hammerside"), _m("twai_cavhold"), _m("twai_tactics")
    foot = []
    for e in foes:
        if e.get("kind") == "ship" or not _alive(e) or e.get("visible") is False or CH.rider(tac, e) or tac.is_general(e):
            continue
        if tac.db.role_of(e) in ("elephant", "chariot"):
            continue
        foot.append(e)
    line = {x["id"] for x in (HS.line_body(tac, st, foot) if HS.HS1_ON else foot)}   # HS1 off: no line end rule, no state
    JV = _m("twai_jobvalue")
    return [e for e in foot if e["id"] in line and FL.bound(st, e, "") and not JV.own_edge(tac, st, e)]   # his foot on our
    # general is CMD3's cover job (twai_gencover), not a rear target


HELD = ("Guard general", "General", "Escape", "Elephant", "EL2", "DW1 ", "SW1 ", "Withdraw", "Retreat", "Last stand", "Hopeless",
        "Rearguard", "Fall back", "EL3 ", "FORT1 ")   # twai_cavhold.EXEMPT without the rider jobs the resolver weighs (CS1, CH1, CMD4)


def _may(ctx, m, u, foes, now, g=None):
    """The rider may be offered a job: a shock or melee rider (no skirmisher), not wavering, no exit or emergency claim,
    not withdrawn, not on a loan, no live ADV45 hint (Claude's target: Claude's rear order or missile focus), not held by a guard, escape, elephant, withdraw
    or fort group (HELD: the existing holds are respected), free (in contact with nothing but its own rear target)."""
    tac, uid = ctx.tac, u["id"]
    if str((g or {}).get("name") or "").startswith(HELD) or _m("twai_advhint")._rec(tac, uid) is not None:   # a live ADV45 hint of this tick (Claude's target, focus or rear job)
        return False
    CMDC, CH = _m("twai_cmdcav"), _m("twai_cavhold")
    lv = CMDC._level(tac, uid)
    if CMDC._skirm(tac, u) or (lv is not None and lv >= _m("twai_spearring").SR1_WAVER_LEVEL) \
            or CMDC._claim_cls(tac, uid, now) in ("exit", "emergency") or CMDC.CMDH.lent(tac, uid, "CMD4") \
            or uid in (getattr(tac, "withdrawn", None) or ()) or uid in (getattr(tac, "hands_off", None) or ()) \
            or not CH._share_ok(tac, u):
        return False
    cont = tac.contacts(u, foes)
    rec = m["rear"].get(uid)
    return not cont or bool(rec and all(c["id"] == rec["tid"] for c in cont))


def _rear_pt(ctx, t):
    return (t["x"] + ctx.fwd[0] * CMD4_REAR_M, t["z"] + ctx.fwd[1] * CMD4_REAR_M)


def _spear_ok(tac, st, u, t):
    try:
        return _m("twai_cavspear").spear_ok(tac, st, u, t, who="HM")[0]
    except Exception:  # noqa: BLE001
        return True


def _valid(tac, st, u, t, rec, now, max_s):
    """The kept assignment still stands: the target lives, is no router, is bound (not unbound for CMD4_UNBOUND_S: the
    melee line breathes), SP2 lets the spear be charged, 90 s."""
    if t is None or not _alive(t) or now - rec["t0"] >= max_s or not _spear_ok(tac, st, u, t):
        return False
    if _m("twai_flankrule").bound(st, t, u["id"]):
        rec.pop("ub", None)
        return True
    rec.setdefault("ub", now)
    return now - rec["ub"] < CMD4_UNBOUND_S


def _owned(ctx, u, tid=None):
    """The tactician's own pairing of the rider (tac.assign) is on a live target other than tid within CMD4_OWNED_M (its hammer
    rule calls that busy): it is closing on it, the book leaves it."""
    a = ctx.tac.assign.get(u["id"])
    t = ctx.by.get(a[0]) if a else None
    return t is not None and _alive(t) and t["id"] != tid and _d(_p(u), _p(t)) < CMD4_OWNED_M


def _assign(ctx, m, riders, targets, now):
    """{uid: tid}: the kept assignments, then the nearest free (rider, rear point) pair first, one target per rider."""
    tac, st = ctx.tac, ctx.st
    max_s = float(_m("twai_idlerider").IR1_MAX_S)
    by_t = {t["id"]: t for t in targets}
    keep, taken = {}, set()
    for uid, rec in list(m["rear"].items()):
        u = riders.get(uid)
        t = ctx.by.get(rec["tid"])
        if u is None or t is None or rec["tid"] in taken or _owned(ctx, u, rec["tid"]) \
                or not _valid(tac, st, u, t, rec, now, max_s):
            m["rear"].pop(uid, None)
            continue
        keep[uid] = rec["tid"]
        taken.add(rec["tid"])
    pairs = sorted(((_d(_p(u), _rear_pt(ctx, t)), uid, t["id"]) for uid, u in riders.items()
                    if uid not in keep and not _owned(ctx, u) for t in targets if t["id"] not in taken), key=lambda x: x[:3])
    for _dist, uid, tid in pairs:
        if uid in keep or tid in taken or not _spear_ok(tac, st, riders[uid], by_t[tid]):
            continue
        keep[uid] = tid
        taken.add(tid)
        m["rear"][uid] = {"tid": tid, "t0": now}
        m["n"]["rear"] += 1
        _m("twai_unitq").log(tac, "CMD4: rear %s -> %s (bound foot, nearest rear point %.0f m)" % (
            uid, tid, _dist))
    return keep


# ---------------------------------------------------------------- the pack
def _enemy_riders(ctx, pic):
    """{id: unit} of the free enemy riders of the wing picture (every side)."""
    out = {}
    for rec in pic["side"].values():
        for eid in rec["enemy"]:
            e = ctx.by.get(eid)
            if _alive(e):
                out[eid] = e
    return out


def _danger(ctx, enemy, pic, riders_of):
    """{side: [free enemy rider ids that reach a rear rider of the side within CH1_WINDOW_S] or ["cover"]}."""
    tac = ctx.tac
    RP, W = _m("twai_reply"), float(_m("twai_cavhold").CH1_WINDOW_S)
    out = {}
    army_r = float(_m("twai_cavhold").CH1_ARMY_R)
    for s, us in riders_of.items():
        hit = sorted(eid for eid, e in enemy.items() if any(RP._reach(tac, e, (u["x"], u["z"]), W) for u in us))
        if hit and ((pic["side"].get(s) or {}).get("ratio") or 0.0) >= army_r:
            hit = []   # the wing is free to attack (CH1_ARMY_R times the free enemy riders): CH1 and CS1 hunt them, no pack
        if hit:
            out[s] = hit
        elif (pic["side"].get(s) or {}).get("state") == "cover":
            out[s] = ["cover"]
    return out


def pack_gain(tac, st, enemy_ids, enemy, pack_ids):
    """The own power the free enemy riders reach within CH1_WINDOW_S (units not in melee, the pack's riders left out)."""
    RP, W = _m("twai_reply"), float(_m("twai_cavhold").CH1_WINDOW_S)
    STR, NR = _m("twai_strength"), _m("twai_noretreat")
    es = [enemy[i] for i in enemy_ids if i in enemy]
    if not es:
        return 0.0
    foes = [e for e in tac.foes(st)]
    return sum(STR.unit_value(tac, a) for a in tac.own(st) if a["id"] not in pack_ids and _alive(a)
               and not NR.touching(a, foes) and any(RP._reach(tac, e, (a["x"], a["z"]), W) for e in es))


def _pack_group(ctx, u):
    CH, CMDC = _m("twai_cavhold"), _m("twai_cmdcav")
    pt, _s = CH.spear_at(ctx, u, {})
    return CMDC._move(ctx.tac, u, pt, (pt[0] + ctx.fwd[0] * 100.0, pt[1] + ctx.fwd[1] * 100.0), "pack at the wait point")


def pack_riders(tac, units, now):
    """twai_cmdcav._core hook: the units among `units` that carry a pack offer of the last tick (CMD4_STALE_S fresh)."""
    try:
        m = tac.__dict__.get("_cmd4job")
        if not CMD4_JOB_ON or not m or now is None or m.get("t") is None or not (0 <= now - m["t"] <= 2):
            return []
        ids = set(m["pids"])
        return [u for u in units if u["id"] in ids]
    except Exception:  # noqa: BLE001
        return []


# ---------------------------------------------------------------- the book
def step(ctx, cand, groups, now):
    """twai_cmdcav._apply, right after the candidates: this tick's offers of the book. Never raises."""
    tac, st = ctx.tac, ctx.st
    if not CMD4_JOB_ON:
        return
    try:
        m = _mem(tac, now)
        m["pids"], m["live"] = {}, False
        WP = _m("twai_wingpic")
        pic = WP.picture(tac, st) if on(tac) else None
        if pic is None or _goal(tac) not in CMD4_GOALS:
            m["rear"].clear()
            m["pack"].clear()
            m["pick"] = {}
            return
        m["live"] = True
        foes = tac.foes(st)
        gof = {x: g for g in groups for x in g.get("units") or ()}
        riders = {}
        for rec in pic["side"].values():
            for uid in rec["own"]:
                u = ctx.by.get(uid)
                if u is not None and uid not in riders and _may(ctx, m, u, foes, now, gof.get(uid)):
                    riders[uid] = u
        guard = tac.loose_cav_near_general(st, foes, _m("twai_tactics").FREE_CAV_GEN_M)   # Z13z7: free enemy riders near our general
        targets = _foot_targets(tac, st, foes) if riders and not guard else []   # keep the cavalry with him: no rear job
        if guard:
            m["rear"].clear()
        mine = _assign(ctx, m, riders, targets, now)
        sides = {}
        for uid in mine:
            s = WP.side_of(tac, st, riders[uid])
            if s is not None:
                sides.setdefault(s, []).append(riders[uid])
        enemy = _enemy_riders(ctx, pic)
        danger = _danger(ctx, enemy, pic, sides) if sides else {}
        for s in list(m["pack"]):
            if s not in sides or (s not in danger and now - m["pack"][s]["t"] > _m("twai_cmdcav").CMD4_STATE_S):
                _m("twai_unitq").log(tac, "CMD4: pack %s ends (%s)" % (s, "no rear rider left" if s not in sides
                                                                      else "no danger for %d s" % _m("twai_cmdcav").CMD4_STATE_S))
                m["pack"].pop(s, None)
        share = {}
        for s, us in sides.items():
            if s in danger:
                if s not in m["pack"]:
                    m["n"]["pack"] += 1
                    _m("twai_unitq").log(tac, "CMD4: pack %s: %s to the wait point (%s)" % (
                        s, "+".join(sorted(u["id"] for u in us)), "wing cover" if danger[s] == ["cover"]
                        else "+".join(danger[s]) + " reach(es) them within %d s" % _m("twai_cavhold").CH1_WINDOW_S))
                m["pack"][s] = {"t": now, "ids": [u["id"] for u in us], "why": danger[s]}
            if s in m["pack"]:
                share.update(_pack_share(ctx, m, s, us, enemy))
        cx = _chess(ctx, pic, riders, enemy, groups, now, m) if chess_on() else {"ride": {}, "hunt": {}}
        if guard:
            cx["ride"] = {}   # the same hold: no ride away from the general while free enemy riders stand near him
        AR, VAL = _m("twai_arb5rider"), _m("twai_jobvalue")
        for h in cx["hunt"].values():
            m["hunted"][h["gid"]] = now   # the narrow gate of FE1, F3 and GH2: only a general the book hunts is theirs no more
        live = set(riders)
        for uid in [k for k in m["pick"] if k not in live]:
            m["pick"].pop(uid, None)
        for uid, u in riders.items():
            opts = {}
            if uid in share:
                opts[PACK] = share[uid]
            if uid in cx["ride"]:
                opts[RIDE] = cx["ride"][uid]["v"]
            if uid in cx["hunt"]:
                opts[HUNT] = cx["hunt"][uid]["v"]
            if uid in mine and opts:   # the rear job is valued only when it has a rival
                opts[REAR] = VAL.value(tac, st, uid, {"src": SRC, "job": "attack", "tid": mine[uid], "mates": ()})[0]
            how = _choose(m, uid, opts, now) if opts else (REAR if uid in mine else None)
            if how == REAR:
                AR.offer(tac, uid, SRC, tac.free_group(uid, mine[uid], "hammer"), REAR, mine[uid], now)
            elif how == PACK:
                s = WP.side_of(tac, st, u)
                AR.offer(tac, uid, SRC, _pack_group(ctx, u), PACK, None, now, m["pack"][s]["ids"], gain=share[uid], risk=0.0)
                m["pids"][uid] = s
            elif how == RIDE:
                r = cx["ride"][uid]
                if m["pick"][uid]["t0"] == now:
                    _m("twai_unitq").log(tac, "CMD4: %s ride %s v %.2f (G %.2f P 1.00 R %.2f, left open %s, eta %.0f s, fatigue %.2f)" % (
                        uid, r["to"], r["v"], r["gain"], r["risk"], "+".join(r["open"]) or "none", r["eta"], r["f"]))
                AR.offer(tac, uid, SRC, _ride_group(ctx, u, r), RIDE, None, now, (), gain=r["gain"], risk=r["risk"])
            elif how == HUNT:
                h = cx["hunt"][uid]
                if m["pick"][uid]["t0"] == now:
                    _m("twai_unitq").log(tac, "CMD4: %s hunt %s v %.2f (with %s)" % (uid, h["gid"], h["v"], "+".join(h["ids"])))
                AR.offer(tac, uid, SRC, _hunt_group(uid, h), HUNT, h["gid"], now, h["ids"])
            else:
                continue
            m["n"]["offer"] += 1
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _choose(m, uid, opts, now):
    """The rider's job among its options by value. A running job is kept for the hold time (twai_commit.hold_for "F") and
    replaced after it only by 1.2 x its value (ARB5R_SWITCH_X); the pack (danger) takes over at once at that factor, and a
    job whose option is gone is left."""
    X, pick = float(_m("twai_arb5rider").ARB5R_SWITCH_X), m["pick"]
    cur = pick.get(uid)
    best = max(opts, key=lambda k: (opts[k], cur is not None and k == cur["how"]))
    if cur is not None and cur["how"] in opts and best != cur["how"]:
        old = opts[cur["how"]]
        beats = opts[best] >= old * X if old > 0 else opts[best] > old
        if not beats or (now - cur["t0"] < _m("twai_commit").hold_for("F") and best != PACK):
            best = cur["how"]
    if cur is None or cur["how"] != best:
        pick[uid] = {"how": best, "t0": now}
    return best


def _pack_share(ctx, m, s, us, enemy):
    """{uid: gain} of side s: the own power the danger reaches, shared over the pack's riders (P 1, no risk)."""
    ids = [u["id"] for u in us]
    rec = m["pack"][s]
    g = pack_gain(ctx.tac, ctx.st, [e for e in rec["why"] if e != "cover"] or list(enemy), enemy, set(ids)) / max(1, len(ids))
    return {uid: g for uid in ids}


# ---------------------------------------------------------------- step 5: the chess offers (switch CMD4_CHESS_ON)
def chess_on(tac=None):
    return bool(CMD4_CHESS_ON and CMD4_JOB_ON)


def chess_owns(tac, gid=None):
    """FE1, F3 "general" and GH2 start no shock rider hunt of their own on the general gid (None: any general) while the book
    offered a hunt on him in the last 2 s (CMD4_CHESS_ON). Otherwise the general hunt stays with them."""
    try:
        m = tac.__dict__.get("_cmd4job")
        now = getattr(tac, "tick", None)
        if not (chess_on() and m and m.get("live") and now is not None):
            return False
        return any(0 <= now - t <= 2 for g, t in (m.get("hunted") or {}).items() if gid is None or g == gid)
    except Exception:  # noqa: BLE001
        return False


def riding(tac, now):
    """{uid: side} of the riders whose ride-over offer won within the last 3 s (twai_wingpic.bound_for counts them)."""
    m = tac.__dict__.get("_cmd4job") or {}
    if not chess_on():
        return {}
    return {u: r["to"] for u, r in (m.get("ride") or {}).items() if now is not None and 0 <= now - r["seen"] <= 3}


def _p_of(r):
    return 1.0 if r == INF else r / (1.0 + r)


def _units(ctx, ids):
    return [ctx.by[i] for i in ids if i in ctx.by and _alive(ctx.by[i])]


def _centre(us):
    return (sum(u["x"] for u in us) / len(us), sum(u["z"] for u in us) / len(us)) if us else None


def ride_value(ctx, pic, a, b, us, enemy):
    """What if the riders `us` of side a were on side b (decided 15.12. c, d)? (v, gain, risk, eta, fatigue f, left open ids).
    gain = his threat there (own power his free riders reach there + the riders of b) x the change of the chance of b with them
    added at the fatigue they arrive with; risk = the same of side a without them (the uncovered wing: the power left, the
    units twai_reply.leaves_open_units names) and the riders' own risk at the destination ((1 - P) x their value, as every job pays it). Never raises (None)."""
    tac, st = ctx.tac, ctx.st
    RP, JV, FC, STR = _m("twai_reply"), _m("twai_jobvalue"), _m("twai_forecast"), _m("twai_strength")
    W = float(_m("twai_cavhold").CH1_WINDOW_S)
    pb, pa = pic["side"].get(b) or {}, pic["side"].get(a) or {}
    own_b, own_a = _units(ctx, pb.get("own") or ()), _units(ctx, pa.get("own") or ())
    en_b, en_a = [enemy[i] for i in pb.get("enemy") or () if i in enemy], [enemy[i] for i in pa.get("enemy") or () if i in enemy]
    if not en_b or RP.wing_ratio(tac, [u for u in own_b if u["id"] not in {x["id"] for x in us}], en_b) >= float(_m("twai_cavhold").CH1_ARMY_R):
        return None   # nothing to answer there, or that wing is free to attack already (CH1_ARMY_R)
    mine = {u["id"] for u in us}
    own_b = [u for u in own_b if u["id"] not in mine]   # riders already riding over are counted there by the picture: not twice
    cb = _centre(own_b) or _centre(en_b)
    foes = tac.foes(st)
    etas = [FC.eta(tac, u, {"id": "pt", "x": cb[0], "z": cb[1]}, foes) for u in us]
    etas = [e for e in etas if e is not None]
    eta = sum(etas) / len(etas) if etas else 0.0
    f = sum(JV.arrival_factor(tac, u, eta) for u in us) / len(us)
    r0 = RP.wing_ratio(tac, own_b, en_b)
    r1 = RP.wing_ratio(tac, own_b + list(us), en_b)
    if eta > 2 * W:   # the picture is stale before they arrive: a chess move must be timely (dropped, logged once per side and 30 s)
        mm = tac.__dict__.get("_cmd4job") or {}
        now_ = st.get("tick") or 0
        key = ("cap", a)
        if mm.get("said") is not None and (key not in mm["said"] or now_ - mm["said"][key] >= 30 or now_ < mm["said"][key]):
            mm["said"][key] = now_
            _m("twai_unitq").log(tac, "CMD4: ride %s to %s dropped (eta %.0f s over %d s)" % (a, b, eta, 2 * W))
        return None
    t_in = min(1.0, W / eta) if eta and eta > 0 else 1.0   # the fight there is now: riders later than CH1_WINDOW_S count that share
    r1 = r1 if r0 == INF or r1 == INF else r0 + (r1 - r0) * f * t_in   # the added strength arrives tired and late
    # the best offer of that wing (twai_jobvalue: v = G x P - (1 - P) x the riders' value), before and with the riders added:
    # G = the enemy riders there plus the own power they reach (the threat averted)
    gb = sum(STR.unit_value(tac, e) for e in en_b) + pack_gain(tac, st, [e["id"] for e in en_b], {e["id"]: e for e in en_b},
                                                              mine | {u["id"] for u in own_b})
    v_us, v_b = sum(STR.unit_value(tac, u) for u in us), sum(STR.unit_value(tac, u) for u in own_b)
    gain = gb * max(0.0, _p_of(r1) - _p_of(r0))
    dr = (1.0 - _p_of(r1)) * (v_b + v_us * f) - (1.0 - _p_of(r0)) * v_b   # what the riders at risk there cost more
    gain, risk = gain + max(0.0, -dr), max(0.0, dr)
    left = [u for u in own_a if u["id"] not in mine]
    risk, pa0, pa1 = 0.0, 1.0, 1.0
    if en_a:
        pa0 = _p_of(RP.wing_ratio(tac, own_a, en_a))
        pa1 = _p_of(RP.wing_ratio(tac, left, en_a))
        ga = pack_gain(tac, st, [e["id"] for e in en_a], {e["id"]: e for e in en_a}, {u["id"] for u in own_a}) \
            + sum(STR.unit_value(tac, u) for u in left)
        risk = ga * max(0.0, pa0 - pa1)
    open_ids = []
    for u in us:
        why, stay = RP.leaves_open_units(tac, st, u, st.get("tick") or 0)
        if why:
            risk += sum(STR.unit_value(tac, x) for x in stay)
            open_ids += [x["id"] for x in stay]
    return gain - risk, gain, risk, eta, f, sorted(set(open_ids)), cb


def _ride_group(ctx, u, r):
    CH, CMDC = _m("twai_cavhold"), _m("twai_cmdcav")
    pt, _s = CH.spear_at(ctx, {"id": u["id"], "x": r["pt"][0], "z": r["pt"][1]}, {})
    return CMDC._move(ctx.tac, u, pt, (pt[0] + ctx.fwd[0] * 100.0, pt[1] + ctx.fwd[1] * 100.0), "ride %s" % r["to"], run=True)


def _hunt_group(uid, h):
    return {"name": "CMD4 hunt %s" % uid, "units": [uid], "task": "attack", "target": h["gid"], "run": True,
            "on_target_lost": "halt"}


def _chess(ctx, pic, riders, enemy, groups, now, m):
    """The chess offers {"ride": {uid: ...}, "hunt": {uid: ...}}, built every CMD4_CHESS_S s and kept between builds."""
    cx = m.get("cx")
    if cx is None or now < cx["t"] or now - cx["t"] >= CMD4_CHESS_S:
        cx = m["cx"] = {"t": now, "ride": _ride_eval(ctx, pic, riders, enemy, now), "hunt": _hunt_eval(ctx, riders, enemy, groups, now)}
    live = set(riders)
    ride = {u: r for u, r in cx["ride"].items() if u in live}
    hunt = {}
    for u, h in cx["hunt"].items():
        g = ctx.by.get(h["gid"])
        if u in live and _alive(g):
            hunt[u] = h
    return {"ride": ride, "hunt": hunt}


def _ride_eval(ctx, pic, riders, enemy, now):
    """{uid: {to, v, gain, risk, eta, f, open, pt}}: per side the best other side to ride to, shared over the free riders."""
    tac, st = ctx.tac, ctx.st
    WP, SEC = _m("twai_wingpic"), _m("twai_command").SECTORS
    foes = tac.foes(st)
    by_side = {}
    for uid, u in riders.items():
        if not tac.contacts(u, foes):
            s = WP.side_of(tac, st, u)
            if s is not None:
                by_side.setdefault(s, []).append(u)
    out = {}
    for a, us in by_side.items():
        best = None
        for b in SEC:
            r = ride_value(ctx, pic, a, b, us, enemy) if b != a else None
            if r is not None and r[0] > 0 and (best is None or r[0] > best[1][0]):
                best = (b, r)
        if best is None:
            continue
        b, (v, gain, risk, eta, f, open_ids, pt) = best
        n = len(us)
        for u in us:
            out[u["id"]] = {"to": b, "v": v / n, "gain": gain / n, "risk": risk / n, "eta": eta, "f": f, "open": open_ids,
                            "pt": pt}
    return out


def _hunt_eval(ctx, riders, enemy, groups, now):
    """{uid: {gid, v, ids}}: his general when he is uncovered (twai_farfoes.exposed), the lane is clear, he does not rout, no
    free enemy rider reaches him before our riders, and FE1's gang strength (_form) says go; v by twai_jobvalue.value."""
    tac, st = ctx.tac, ctx.st
    if getattr(tac, "hopeless", False) or getattr(tac, "phase", None) not in ("engage", "pursuit"):
        return {}
    FE, F2, FC, JV, WP = _m("twai_farfoes"), _m("twai_front2"), _m("twai_forecast"), _m("twai_jobvalue"), _m("twai_wingpic")
    foes = tac.foes(st)
    gen = next((e for e in foes if tac.is_general(e) and _alive(e)), None)
    if gen is None or WP.veto(tac, st, None, gen):
        return {}
    c = F2._Ctx(tac, st, groups, foes)
    c.foes_list = list(foes)
    if not FE.exposed(c, gen):
        return {}
    got = FE._form(c, gen)
    if not got or any(u["id"] not in riders for u in got[0]):
        return {}
    team = got[0]
    eta = min(e for e in (FC.eta(tac, u, gen, foes) for u in team) if e is not None) if team else None
    if eta is None:
        return {}
    for e in enemy.values():   # GH2: contact before his help
        t = FC.eta(tac, e, gen, foes) if e["id"] != gen["id"] else None
        if t is not None and t < eta:
            return {}
    ids = [u["id"] for u in team]
    return {uid: {"gid": gen["id"], "ids": ids,
                  "v": JV.value(tac, st, uid, {"src": SRC, "job": "attack", "tid": gen["id"], "mates": ids})[0]} for uid in ids}



# ---------------------------------------------------------------- the winner: tac.assign follows it
def finish(tac, st, groups):
    """twai_arb5rider.finish: a rider whose final group attacks its assigned rear target takes the hammer's assignment
    (tac.assign[uid] = (target, since)), so the hammer and the idle logic agree with the book. Never raises."""
    if not CMD4_JOB_ON:
        return
    try:
        m = tac.__dict__.get("_cmd4job")
        now = st.get("tick") or 0
        if not m or m.get("t") != now or not (m["rear"] or m["ride"] or m["live"]):
            return
        for g in groups or ():
            nm = str(g.get("name") or "")
            if nm.startswith("Cav group ") and " ride " in nm and g.get("units"):   # step 5: a ride-over that won
                uid = g["units"][0]
                old = m["ride"].get(uid)
                m["ride"][uid] = {"to": nm.rsplit(" ", 1)[1], "seen": now, "t0": old["t0"] if old and old["to"] == nm.rsplit(" ", 1)[1] else now}
            if g.get("task") != "attack" or not g.get("target"):
                continue
            for uid in g.get("units") or ():
                rec = m["rear"].get(uid)
                if rec is not None and rec["tid"] == g["target"]:
                    cur = tac.assign.get(uid)
                    tac.assign[uid] = (rec["tid"], cur[1] if cur and cur[0] == rec["tid"] else now)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def summary(tac):
    """The counters {rear, pack, offer} of the battle (tools and tests)."""
    return dict((tac.__dict__.get("_cmd4job") or {}).get("n") or {})
