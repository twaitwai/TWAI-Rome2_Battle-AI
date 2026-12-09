"""twai_lure.py - LURE1: a chaser lured far from its support is struck by free own riders (rebuild night 04.12.2026).

Why: owner question 04.12. "may skirmishers lure a unit out and then fight?". Today only the opposite exists: our line
does not follow his bait (LH1, LA1c). Decision LURE1 (NIGHT_LOG 04.12., conservative start values, owner tunes them).

Rule (field battles only, ARB5 live only):
1. Chaser: a visible enemy unit (alive, not routing, no missile unit, no elephant, no free spear, pike or hoplite unit:
   SR1 ring, twai_spearring.free_spears) that touches no own unit and chases one of our skirmishers or missile riders
   (json role missile_inf, javelin_inf, missile_cav) within LURE1_CHASE_M: an existing chase memory names it (SV1's
   evade record tac._sv1, the executor's "evades <e>" or "lures <e> away" status tac.ex_status, the hammer lure
   tac.chase, CMD4f's bait sortie twai_cmdbait.chase) and it still moves toward that unit at LURE1_CLOSE_MPS or
   more (twai_skirmevade.approach, the SV1 measure; drops stale statuses).
2. Lured: no other enemy unit he knows of (twai_enemyview.known, ghosts included: conservative) within LURE1_ALONE_M of
   the chaser, and the chaser is closer to our support (the nearest own unit that is no skirmisher) than to his own.
3. Strikers: free own shock or melee riders (twai_detailstrike.strikers, DD2's idle test: role default or calm group
   without a target, no CMD4 member, no PT1 task, no directive, may_take at the task class; not DD2's own running
   strikers), the shock or melee riders of a screening CMD4 group (twai_cmdcav; a charging group is busy) and CMD4f's
   strike waiters of this tick (twai_cmdbait.strikers: "Cav group <uid> waits to strike" at the bait); our
   general only when he already rides in that CMD4 group (mode "gen"). No unit in melee starts a strike, and a striker
   in melee with another enemy than the target leaves the strike (A3, A4, A4b: the melee rules decide there). Each
   striker reaches the chaser within twai_cavhold.CH1_WINDOW_S, is not wavering
   (twai_spearring.hunter_ok), rides past no free spear (twai_spearring.path_spear) and has no other free enemy rider
   within CH1_NEAR_M (twai_idlerider.near_free: no back turned). Our skirmishers are never proposed: they keep
   skirmishing (they join only when another writer gives them a melee task, e.g. CMD4's charge).
4. Ratio: CMD4's group value (twai_cmdcav.value, twai_gangpower scores), riders added nearest first until it reaches
   twai_cmdcav.CMD4_SOLO_R (1.5) without the general, else CMD4_GEN_R (2.0) with him. A running strike keeps on down
   to that need minus twai_cmdcav.CMD4_KEEP_D.
5. The strike is a native proposal for ARB5's job resolver (twai_propose.propose, src "LURE1", class task 70, level F,
   job group "LURE1 strike <enemy>": attack at a run, melee, on_target_lost halt). The resolver decides: reflexes
   (CX1, GE1, ARB3 melee claims, ...), exit, emergency and Claude's directive win over it (A2); the ARB7b commitment's
   family rule keeps a held unit out of it. Family "lure" in twai_propose.ARB5_LIVE_FAM.
6. Premise rule (owner 04.12., ARB7b): the strike ends in the same tick when his support comes within LURE1_END_M of the
   chaser, the chaser dies, routs or leaves our sight, the ratio drops under its keep value, no striker is left or
   LURE1_MAX_S ran out. Its proposals leave tac._prop at once (the resolver keeps a native record one tick in view,
   twai_propose.ARB5_LAG), so the riders go back to the Tactician's groups in that tick. A target struck once waits
   LURE1_COOL_S before a new strike.
7. Not started: CMD4 already charges the chaser, or DD2 (twai_detailstrike) already strikes it. A striker whose ride
   would come from the side an own unit already fights the chaser from (twai_oneside._Run.check, OS1, holder not
   losing) gets no proposal that tick.
Logs "LURE1: ..." (start, end, OS1 skip once), "LURE1 error" (once per battle). State tac._lure1. Never raises. No
import of twai_tactics at load time. Switch LURE1_ON (False: no proposal, today's orders).
"""
import math
import sys

LURE1_ON = True            # owner 04.12. (NIGHT_LOG decision LURE1): False = no proposal, today's orders
LURE1_CHASE_M = 150.0      # start value: a chaser this close to one of our skirmishers (as SV1/WR1 150 m sight)
LURE1_CLOSE_MPS = 1.5      # start value: the chaser moves toward that skirmisher at least this fast (SV1_CLOSE_MPS)
LURE1_ALONE_M = 150.0      # owner decision 04.12.: lured = no other enemy unit within this of the chaser ...
LURE1_END_M = 100.0        # owner decision 04.12.: ... the strike ends in the same tick when his support is this close
LURE1_MAX_S = 60           # start value: a strike ends after this long at the latest
LURE1_COOL_S = 20          # start value: a target struck once waits this long before a new strike
LURE1_CLASS = "task"       # brief 04.12.: the strike is a task job (class 70) for the ARB5 resolver
LURE1_LEVEL = "F"          # formation job (several riders, one group)
SRC = "LURE1"
FAMILY = "lure"            # twai_propose.fam / ARB5_LIVE_FAM name
NAME = "LURE1 strike %s"
SKIRM_ROLES = ("missile_inf", "javelin_inf", "missile_cav")
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def _role(tac, u):
    try:
        return tac.eff_role(u)
    except Exception:  # noqa: BLE001
        try:
            return tac.db.role_of(u)
        except Exception:  # noqa: BLE001
            return None


def _mem(tac, now):
    m = tac.__dict__.get("_lure1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle: time went backwards
        m = tac.__dict__["_lure1"] = {"tick": None, "s": {}, "cool": {}, "said": {}, "err": False, "n": 0}
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _say_once(tac, m, key, text):
    if key not in m["said"]:
        m["said"][key] = True
        _log(tac, text)


def _ids(us):
    return ", ".join(u["id"] for u in us) or "none"


def _r(v):
    return "none" if v is None or v == INF else "%.2f" % v


# ---------------------------------------------------------------- facts
def skirmishers(tac, st):
    """Own skirmishers and missile riders (json role), alive, not routing."""
    return [u for u in tac.own(st) if _alive(u) and u.get("kind") != "ship" and _role(tac, u) in SKIRM_ROLES]


def chase_signals(tac, s):
    """{enemy id: why} the existing chase memories name for own skirmisher s (SV1 evade, executor evade or lure,
    hammer lure)."""
    out = {}
    rec = (((tac.__dict__.get("_sv1") or {}).get("ev")) or {}).get(s["id"])
    if rec and rec.get("e"):
        out.setdefault(rec["e"], "SV1 evades it")
    txt = str((getattr(tac, "ex_status", None) or {}).get(s["id"]) or "")
    w = txt.split()
    if len(w) >= 2 and w[0] in ("evades", "lures"):
        out.setdefault(w[1], "executor: %s" % txt)
    ch = (getattr(tac, "chase", None) or {}).get(s["id"])
    if ch and ch[0] == "lure" and len(ch) > 1:
        out.setdefault(ch[1], "hammer lure")
    bt = _mod("twai_cmdbait").chase(tac, s["id"])   # CMD4f: the bait target of a baiter's sortie (CMD4F_ON)
    if bt:
        out.setdefault(bt, "CMD4f bait")
    return out


def _chaser_ok(tac, st, e, own, spears):
    """A visible, living melee enemy that touches no own unit, no elephant, no free spear (SR1 ring)."""
    if not _alive(e) or e.get("side") != "E" or e.get("visible") is False or e.get("kind") == "ship":
        return False
    r = _role(tac, e)
    if r in ("missile_inf", "missile_cav", "javelin_inf", "artillery", "elephant"):
        return False
    if _mod("twai_cavhold")._touch(e, own):
        return False
    return _mod("twai_spearring").ring(tac, st, _p(e), 0.0, spears) is None


def chasers(tac, st, now, spears=None):
    """[(chaser, skirmisher, why)] of this tick, nearest pair first per chaser."""
    by = st.get("by_id") or {}
    own = [u for u in tac.own(st) if _alive(u) and u.get("kind") != "ship"]
    SV = _mod("twai_skirmevade")
    out, seen = [], set()
    for s in skirmishers(tac, st):
        for eid, why in sorted(chase_signals(tac, s).items()):
            e = by.get(eid)
            if e is None or eid in seen or _d(_p(e), _p(s)) > LURE1_CHASE_M:
                continue
            v = SV.approach(tac, e, s, now)
            if v is None or v < LURE1_CLOSE_MPS:
                continue
            if spears is None:
                spears = _mod("twai_spearring").free_spears(tac, st)
            if not _chaser_ok(tac, st, e, own, spears):
                continue
            seen.add(eid)
            out.append((e, s, "%s, closes on it at %.1f m/s" % (why, v)))
    return out


def his_support(tac, st, e):
    """(distance, unit) of the nearest other enemy unit he has near the chaser (known view, ghosts included)."""
    best = (INF, None)
    for x in _mod("twai_enemyview").known(tac, st):
        if x.get("id") == e["id"] or x.get("kind") == "ship" or not _alive(x):
            continue
        dd = _d(_p(x), _p(e))
        if dd < best[0]:
            best = (dd, x)
    return best


def our_support(tac, st, e):
    """(distance, unit) of the nearest own unit that is no skirmisher (alive, not routing)."""
    best = (INF, None)
    for u in tac.own(st):
        if not _alive(u) or u.get("kind") == "ship" or _role(tac, u) in SKIRM_ROLES:
            continue
        dd = _d(_p(u), _p(e))
        if dd < best[0]:
            best = (dd, u)
    return best


def lured(tac, st, e):
    """(True, why) when the chaser stands far from his support and closer to ours, else (False, why)."""
    dh, h = his_support(tac, st, e)
    do, o = our_support(tac, st, e)
    if dh <= LURE1_ALONE_M:
        return False, "his support %s %.0f m away" % (h["id"], dh)
    if not do < dh:
        return False, "closer to his support (%s m) than to ours (%s m)" % (_r(dh), _r(do))
    return True, "%s m from his support, %s m from ours (%s)" % (
        "%.0f" % dh if dh != INF else "far", "%.0f" % do, o["id"] if o else "-")


# ---------------------------------------------------------------- strikers and ratio
def _cmd4(tac, now):
    """CMD4's running group memory (screen or charge, fresh) or None."""
    C4 = _mod("twai_cmdcav")
    m4 = tac.__dict__.get("_cmd4")
    if not getattr(C4, "CMD4_ON", False) or not m4 or not C4._fresh(m4, now) or m4.get("state") not in C4.ACTIVE:
        return None
    return m4


def _fit(ctx, u, e, spears, now):
    """None when u may ride the strike on e now, else why not (in melee, reach, wavering, spear on the way, rider
    near). A unit in melee never starts a strike (A3, A4, A4b: it leaves a melee only by the melee rules)."""
    tac, st = ctx.tac, ctx.st
    CH, SR, IR = _mod("twai_cavhold"), _mod("twai_spearring"), _mod("twai_idlerider")
    if not _alive(u):
        return "gone"
    if CH._touch(u, ctx.fight):
        return "in melee"
    if ctx.eta(u, _p(e)) > CH.CH1_WINDOW_S:
        return "out of reach"
    ok, why = SR.hunter_ok(tac, st, u, now)
    if not ok:
        return why or "no hunter"
    if SR.path_spear(tac, st, _p(u), _p(e), spears) is not None:
        return "spear on the way"
    if IR.near_free(ctx, u, skip=e["id"]) is not None:
        return "free enemy rider near"
    if _mod("twai_cmdcav")._claim_cls(tac, u["id"], now) in ("exit", "emergency"):
        return "exit or emergency claim"
    return None


def pool(ctx, groups, foes, e, now, used=(), spears=None):
    """(riders, general or None): free shock or melee riders (DD2's idle test, not DD2's own running strikers) and the
    melee riders of a screening CMD4 group (a charging group is busy) that may strike e, nearest first; the general
    only from that CMD4 group in mode "gen"."""
    tac, st = ctx.tac, ctx.st
    CH, IR = _mod("twai_cavhold"), _mod("twai_idlerider")
    if spears is None:
        spears = _mod("twai_spearring").free_spears(tac, st)
    dd2 = set(((tac.__dict__.get("_dd2") or {}).get("job") or {}).get("ids") or ())
    cand = {u["id"]: u for u in _mod("twai_detailstrike").strikers(tac, st, groups, foes, now) if u["id"] not in dd2}
    m4 = _cmd4(tac, now)
    gen = None
    if m4 is not None and m4.get("state") == "screen":
        for uid in m4.get("ids") or ():
            u = ctx.by.get(uid)
            if u is None:
                continue
            if IR.candidate(tac, u):
                cand.setdefault(uid, u)
            elif CH._general(tac, u) and m4.get("mode") == "gen" and uid == m4.get("gen") and _alive(u):
                gen = u
    for uid in _mod("twai_cmdbait").strikers(tac, groups, now):   # CMD4f: the bait's strike waiters (CMD4F_ON)
        u = ctx.by.get(uid)
        if u is not None and IR.candidate(tac, u):
            cand.setdefault(uid, u)
    out = [u for uid, u in sorted(cand.items()) if uid not in used and _fit(ctx, u, e, spears, now) is None]
    if gen is not None and (gen["id"] in used or _fit(ctx, gen, e, spears, now) is not None):
        gen = None
    out.sort(key=lambda u: (_d(_p(u), _p(e)), u["id"]))
    return out, gen


def team_for(ctx, riders, gen, e):
    """(team, with_general, ratio, need) or None: riders nearest first until the CMD4 solo ratio holds, else all riders
    and the general at the CMD4 general ratio."""
    C4 = _mod("twai_cmdcav")
    team = []
    for u in riders:
        team.append(u)
        r = C4.value(ctx, team, [e])
        if r >= C4.CMD4_SOLO_R:
            return team, False, r, C4.CMD4_SOLO_R
    if gen is not None and riders is not None:
        r = C4.value(ctx, list(riders) + [gen], [e])
        if r >= C4.CMD4_GEN_R:
            return list(riders) + [gen], True, r, C4.CMD4_GEN_R
    return None


def ratio_now(ctx, team, e, with_gen):
    """(ratio, keep value) of a running strike (CMD4 keep band)."""
    C4 = _mod("twai_cmdcav")
    need = C4.CMD4_GEN_R if with_gen else C4.CMD4_SOLO_R
    return C4.value(ctx, team, [e]), need - C4.CMD4_KEEP_D


# ---------------------------------------------------------------- the pass
def on(tac, st):
    """LURE1 acts this tick: switch on, field battle, ARB5 resolver live, a real Tactician."""
    if not LURE1_ON or not st or not st.get("pa1_field"):
        return False
    PRO = sys.modules.get("twai_propose")
    if PRO is None or PRO.mode() != "live":
        return False
    return hasattr(tac, "own") and hasattr(tac, "db")


def apply(tac, st, groups, foes):
    """ARB5 resolver slot (twai_propose.resolve, before the job resolver): end broken strikes, start new ones, propose
    the strike jobs. Never raises; on an error the strike proposals of this tick are withdrawn."""
    if not on(tac, st):
        return
    now = st.get("tick") or 0
    m = None
    try:
        m = _mem(tac, now)
        if not _mod("twai_cavhold").field(tac, st):
            _end_all(tac, m, "no field battle")
        else:
            _apply(tac, st, groups, foes, m, now)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        if m is not None:
            try:
                for rec in list(m["s"].values()):
                    _withdraw(tac, rec.get("ids") or ())
                m["s"] = {}
            except Exception:  # noqa: BLE001
                pass
            if not m.get("err"):
                m["err"] = True
                _log(tac, "LURE1 error: %s: %s (no strike this tick)" % (type(e).__name__, e))


def _withdraw(tac, ids):
    """The strike's records leave tac._prop at once (premise rule: no stale record wins the next resolve)."""
    reg = tac.__dict__.get("_prop") or {}
    for uid in ids:
        d = (reg.get(uid) or {}).get("job")
        if d:
            d.pop(SRC, None)


def _end(tac, m, eid, why, now):
    rec = m["s"].pop(eid, None)
    if rec is None:
        return
    _withdraw(tac, rec.get("ids") or ())
    m["cool"][eid] = now
    _log(tac, "LURE1: strike on %s ends (%s): %s back to their jobs" % (eid, why, ", ".join(rec.get("ids") or ())))


def _end_all(tac, m, why):
    for eid in list(m["s"]):
        _end(tac, m, eid, why, m.get("tick") or 0)


def _premise(tac, st, ctx, m, eid, rec, now):
    """None while the strike may go on, else why it ends (same tick)."""
    e = (st.get("by_id") or {}).get(eid)
    if not _alive(e):
        return "target gone or routing"
    if e.get("visible") is False:
        return "target out of sight"
    dh, h = his_support(tac, st, e)
    if dh <= LURE1_END_M:
        return "his support %s %.0f m away" % (h["id"], dh)
    if now - rec["t0"] >= LURE1_MAX_S:
        return "%d s over" % LURE1_MAX_S
    team = [ctx.by[x] for x in rec["ids"] if _alive(ctx.by.get(x))]
    team = [u for u in team if _keeps(tac, st, u, now, e, ctx)]
    if not team or all(u["id"] == rec.get("gen") for u in team):
        return "no striker left"
    r, keep = ratio_now(ctx, team, e, rec.get("gen") in {u["id"] for u in team})
    if r < keep:
        return "ratio %s under %.1f" % (_r(r), keep)
    kept = [u["id"] for u in team]
    _withdraw(tac, [x for x in rec["ids"] if x not in kept])   # a dropped striker's record goes at once too
    rec["ids"], rec["r"] = kept, r
    return None


def _keeps(tac, st, u, now, e, ctx):
    """A running striker stays in the strike: not in melee with another enemy than the target (the melee rules
    decide there), not wavering, no directive, not withdrawn, no exit or emergency claim."""
    uid = u["id"]
    if _mod("twai_cavhold")._touch(u, [x for x in ctx.fight if x["id"] != e["id"]]):
        return False
    for k in ("directives", "retreating", "withdrawn", "hands_off"):
        if uid in (getattr(tac, k, None) or ()):
            return False
    if not _mod("twai_spearring").hunter_ok(tac, st, u, now)[0]:
        return False
    return _mod("twai_cmdcav")._claim_cls(tac, uid, now) not in ("exit", "emergency")


def _taken(tac, now):
    """Enemy ids CMD4 charges or DD2 strikes now (their strike runs, LURE1 does not start a second one)."""
    out = set()
    m4 = _cmd4(tac, now)
    if m4 is not None and m4.get("state") == "charge" and m4.get("tgt"):
        out.add(m4["tgt"])
    job = (tac.__dict__.get("_dd2") or {}).get("job") or {}
    if job.get("tgt"):
        out.add(job["tgt"])
    return out


def _apply(tac, st, groups, foes, m, now):
    CH = _mod("twai_cavhold")
    ctx = None
    if m["s"]:
        ctx = CH.Ctx(tac, st)
        for eid in sorted(m["s"]):
            why = _premise(tac, st, ctx, m, eid, m["s"][eid], now)
            if why:
                _end(tac, m, eid, why, now)
    spears = None
    found = chasers(tac, st, now)
    if found:
        taken = _taken(tac, now)
        used = {x for rec in m["s"].values() for x in rec["ids"]}
        for e, s, cwhy in found:
            eid = e["id"]
            if eid in m["s"] or eid in taken or now - m["cool"].get(eid, -INF) < LURE1_COOL_S:
                continue
            ok, lwhy = lured(tac, st, e)
            if not ok:
                continue
            if ctx is None:
                ctx = CH.Ctx(tac, st)
            if spears is None:
                spears = _mod("twai_spearring").free_spears(tac, st)
            riders, gen = pool(ctx, groups, foes, e, now, used, spears)
            t = team_for(ctx, riders, gen, e) if riders else None
            if t is None:
                continue
            team, wg, r, need = t
            m["s"][eid] = {"t0": now, "ids": [u["id"] for u in team], "gen": gen["id"] if wg else None, "r": r,
                           "s": s["id"]}
            m["n"] += 1
            used |= {u["id"] for u in team}
            _log(tac, "LURE1: %s chases %s (%s) and is lured %s: %s strike (ratio %s, needs %.1f%s)" % (
                eid, s["id"], cwhy, lwhy, _ids(team), _r(r), need, ", with the general" if wg else ""))
    for eid in sorted(m["s"]):
        _propose(tac, st, groups, foes, m, eid, m["s"][eid], now)


def _os1_block(tac, st, groups, foes, u, e, run):
    """OS1 (owner rule): the striker would come from the side an own unit already fights e from (holder not losing)."""
    OS = _mod("twai_oneside")
    if not getattr(OS, "OS1_ON", False):
        return None, run
    if run is None:
        run = OS._Run(tac, st, groups, foes or ())
    ck = run.check(u, e, None)
    return ((ck[1][0][0]["id"]) if ck and ck[1] else None), run


def _propose(tac, st, groups, foes, m, eid, rec, now):
    PRO, ARB = _mod("twai_propose"), _mod("twai_arbiter")
    by = st.get("by_id") or {}
    e = by.get(eid)
    name = NAME % eid
    grp = ARB.tag({"name": name, "units": [], "task": "attack", "target": eid, "run": True, "melee": True,
                   "on_target_lost": "halt"}, SRC)
    own = [u for u in tac.own(st) if _alive(u) and u["id"] not in rec["ids"]]
    held = bool(_mod("twai_cavhold")._touch(e, own))
    run = None
    for uid in rec["ids"]:
        u = by.get(uid)
        if u is None:
            continue
        if held:
            h, run = _os1_block(tac, st, groups, foes, u, e, run)
            if h is not None:
                _withdraw(tac, [uid])
                _say_once(tac, m, (eid, uid, "os1", rec["t0"]), "LURE1: %s waits on %s: %s already fights it from "
                          "that side (OS1)" % (uid, eid, h))
                continue
        g = dict(grp, units=[uid])
        PRO.propose(tac, uid, "job", ("attack", eid), SRC, cls=LURE1_CLASS, level=LURE1_LEVEL,
                    why="lured %s (ratio %s)" % (eid, _r(rec.get("r"))), urgency=float(rec.get("r") or 0.0),
                    group=g, label=name, now=now)
