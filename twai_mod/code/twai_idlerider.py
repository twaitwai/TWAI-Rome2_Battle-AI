"""twai_idlerider.py - IR1 (owner report 23.11.): an idle shock or melee rider gets a job.

Why: "In the last fight one cavalry unit stood around a long time instead of starting a hammer cycle or riding to the
other flank (never through enemies, always round them) to help the other cavalry destroy the general or enemy cavalry."

Who: an own shock_cav or melee_cav rider (json role), not the general (GN2 keeps him leashed at 100 m), alive, not
routing, not in melee, SR1 hunter_ok (not wavering, half its men), no BK1 lock, and no running job: no attack task,
no group of Hammer / CH1 / CS1 / SW1 / F5 / SP2 / F3 / FE1 / relief / guard / escape / withdraw (twai_cavhold.EXEMPT
and JOBS below), no Claude directive ("Plan:", "Claude:"), not CH1-exempt (withdrawn, hands off, emergency claim),
no free enemy rider (not in melee) within CH1_NEAR_M 40 m (CH1 cavalry.3 / F5: no back turned).
Idle: the same group (name, task, target) for IR1_IDLE_S while the rider moved less than IR1_MOVE_M.
Job (searched at most every IR1_RETRY_S while idle):
1. hammer: an enemy in melee with an own unit within IR1_HAMMER_M, preferring enemy riders or the enemy general bound
   with own riders. Never a free spear (SR1: no free spear, pike or hoplite within SR1_RING_M of the target, the
   target included), no free spear on the straight path (SR1 path), no enemy elephant. Foot targets need CH1's
   judge (twai_cavhold.judge), rider fights the CH1b local ratio CH1_LOCAL_R 1.5 or the GN1 forecast (FC_GO_R 1.2).
   Group "IR1 hammer <id>": attack from the rear (executor run-up, F5 cycle, PA1 path round blocks).
2. round: an enemy rider in melee with own riders that action 1 did not take. Route behind the own line: waypoint A
   at the rider's lateral place, B at the target's, both IR1_BEHIND_M behind the rearmost line 1 foot unit; every leg
   keeps IR1_CLEAR_M from every enemy (the last leg ignores the fight round the target) and passes no free spear
   (SR1 path). Group "IR1 round <id>" (move over A to B, frozen at the start); within IR1_WP_M of B, or within
   IR1_HAMMER_M of the target with a clear straight leg, it turns in: "IR1 strike <id>" (attack from the rear).
The job lasts at least IR1_KEEP_S; it ends at once on a Claude directive, target dead / routing / hidden, the rider
not hunter_ok, free spears at the target, a BK1 lock, another job taking the rider (an attack, CH1, CS1, ...) or
IR1_MAX_S; after IR1_KEEP_S also when nobody is in melee with the target or (rider target) the local ratio is under
IR1_END_R. F5 and SP2 groups (the cycle out ride) and a free enemy rider within 40 m only pause it. Hook: Tactician.step right after CH1 (last group
writer before ARB0). Logs "IR1: <unit> idle 15 s: hammer on <E> (bound with <own>)", "IR1: <unit> idle 15 s: rides
round behind the line to <E>". Switch IR1_ON (False: the engine exactly as before). State tac._ir1. Never raises.
No import of twai_tactics.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import copy
import math
import sys

import twai_cavhold as CH
import twai_linekeep as LK
import twai_spearring as SR

IR1_ON = True              # owner 17.11.: new switches on; False = the engine exactly as before
IR1_IDLE_S = 15            # guessed (owner brief): a rider idle this long gets a job
IR1_MOVE_M = 15.0          # guessed (owner brief): moved less than this counts as standing
IR1_HAMMER_M = 250.0       # guessed (owner brief, as EL2_REACH_M): hammer targets within this
IR1_CLEAR_M = 60.0         # guessed (owner brief): every leg of the round ride keeps this far from every enemy
IR1_BEHIND_M = 40.0        # guessed (owner brief): the round ride passes this far behind the rearmost line 1 unit
IR1_KEEP_S = 15            # guessed (inv): a job lasts at least this long (soft ends only after it)
IR1_MAX_S = 90             # guessed: a job ends after this long at the latest
IR1_END_R = 1.0            # guessed (inv): a rider fight job ends under this local ratio (after IR1_KEEP_S)
IR1_WP_M = 30.0            # guessed: the round ride turns in this close to its last waypoint
IR1_ROUND_MAX_M = 800.0    # guessed: no round ride longer than this (route length; B3 flanks lay 400 m apart)
IR1_RETRY_S = 5            # guessed: an idle rider without a job looks again after this long
IR1_VIL_ON = True          # IR1 fix 14.12. (owner game test 20261214_005304): in a village attack no hammer on a spear unit that
                           # twai_cavapproach.unfit still refuses (SCV1's gate: own foot pins it long enough); off: as before
IR1_NO_S = 15              # guessed: a target whose job ended softly is not taken again by that rider this long
ROLES = ("shock_cav", "melee_cav")
PREFIX = "IR1 "
CLAUDE = ("Plan:", "Claude:")
JOBS = tuple(CH.EXEMPT) + CLAUDE + ("Hammer ", "F5 ", "F3 ", "SP2 ", "SR1", "Pursuit", "FE1 ", "Relief", "H2b", "BK1", "GN1",
                                    "SU1", PREFIX)
PAUSE = ("F5 ", "SP2 ")    # parts of the charge cycle: the job waits, it is not over
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


def _seg(p, a, b):
    """Distance of point p from the segment a -> b."""
    vx, vz = b[0] - a[0], b[1] - a[1]
    ll = vx * vx + vz * vz
    k = 0.0 if ll <= 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vz) / ll))
    return _d(p, (a[0] + k * vx, a[1] + k * vz))


def _r5(p):
    return [round(p[0] / 5.0) * 5.0, round(p[1] / 5.0) * 5.0]


def _mem(tac, now):
    m = tac.__dict__.get("_ir1")
    if m is None or (m.get("tick") is not None and now is not None and now < m["tick"]):
        m = tac.__dict__["_ir1"] = {"u": {}, "tick": None}
    return m


from twai_unitq import log as _say


def candidate(tac, u):
    """A shock or melee rider (json role), not the general, alive, not routing."""
    if u.get("routing") or (u.get("men") or 0) <= 0 or not CH.rider(tac, u) or CH._general(tac, u):
        return False
    try:
        return tac.db.role_of(u) in ROLES
    except Exception:  # noqa
        return False


def bk1_locked(tac, uid, now):
    """A BK1 break off record of the rider still runs (break off on, turn, or its no re-charge window)."""
    b = ((tac.__dict__.get("_bk1") or {}).get("u") or {}).get(uid)
    if not b:
        return False
    try:
        no_s = float(_mod("twai_cavbreak").BK1_NO_S)
    except Exception:  # noqa
        no_s = 15.0
    return bool(b.get("on") or b.get("turn") or now - (b.get("end") if b.get("end") is not None else -INF) <= no_s)


def near_free(ctx, u, skip=None):
    """A free enemy rider within CH1_NEAR_M of u that is not in melee itself (CH1 cavalry.3, F5: no back turned)."""
    own = [o for o in ctx.own if not o.get("routing") and (o.get("men") or 0) > 0]
    for f in ctx.free:
        if f["id"] != skip and _d(_p(f), _p(u)) <= CH.CH1_NEAR_M and not CH._touch(f, own):
            return f
    return None


def busy(ctx, u, g, now):
    """Reason text when the rider has a running job (no idle counting), else None."""
    tac, st, uid = ctx.tac, ctx.st, u["id"]
    name = str(g.get("name") or "")
    if g.get("task") == "attack":
        return "attack"
    if name.startswith(JOBS) or g.get("task") in CH.NEVER:
        return name.split(" ", 1)[0] or "job"
    if CH.exempt(tac, st, u, g, now):
        return "exempt"
    if CH._touch(u, ctx.fight):
        return "melee"
    if near_free(ctx, u):
        return "free enemy rider near"
    if bk1_locked(tac, uid, now):
        return "BK1"
    ok, why = SR.hunter_ok(tac, st, u, now)
    if not ok:
        return why or "no hunter"
    return None


def idle(ctx, u, g, rec, now):
    """True when the rider had the same group and stood (under IR1_MOVE_M) for IR1_IDLE_S."""
    if busy(ctx, u, g, now) is not None:
        rec.pop("sig", None)
        return False
    sig = (str(g.get("name") or ""), g.get("task"), g.get("target"))
    p = _p(u)
    if rec.get("sig") != sig or rec.get("p0") is None or _d(p, rec["p0"]) >= IR1_MOVE_M or now < rec.get("t0", now):
        rec.update(sig=sig, t0=now, p0=p)
        return False
    return now - rec["t0"] >= IR1_IDLE_S


def _live_own(ctx):
    return [o for o in ctx.own if not o.get("routing") and (o.get("men") or 0) > 0]


def _blocked(rec, eid, now):
    return (rec.get("no") or {}).get(eid, -INF) > now


def worth(ctx, u, e):
    """(ok, why) for joining the rider fight at e: CH1b local ratio CH1_LOCAL_R, else the GN1 forecast (FC_GO_R)."""
    tac, st = ctx.tac, ctx.st
    loc = ctx.local(u, _p(e), e)
    if loc >= CH.CH1_LOCAL_R:
        return True, "local %s" % CH._r(loc)
    try:
        go, r = _mod("twai_forecast").decide(tac, st, u, e, tac.foes(st), tac.own(st), who="IR1")
    except Exception:  # noqa
        go, r = False, 0.0
    if go:
        return True, "forecast %.1f" % r
    return False, "local %s, forecast %.1f" % (CH._r(loc), r)


def _spear_free(ctx, a, b, spears):
    return SR.path_spear(ctx.tac, ctx.st, a, b, spears) is None


def hammer_pick(ctx, u, rec, spears, now):
    """(target, own units in melee with it, why) for action 1, or None."""
    tac, uid = ctx.tac, u["id"]
    own = _live_own(ctx)
    cands = []
    for e in ctx.fight:
        if _blocked(rec, e["id"], now) or CH._role(tac, e) == "elephant" or e.get("visible") is False:
            continue
        dd = _d(_p(u), _p(e))
        if dd > IR1_HAMMER_M:
            continue
        mates = [o for o in CH._touch(e, own) if o["id"] != uid]
        if not mates:
            continue
        mounted = CH.rider(tac, e)
        prio = 0 if (mounted or CH._general(tac, e)) and any(CH.rider(tac, o) for o in mates) else 1
        cands.append((prio, dd, e["id"], e, mates))
    for _, _, _, e, mates in sorted(cands, key=lambda c: c[:3]):
        why_no = _vil_no(tac, ctx.st, e) if IR1_VIL_ON else None   # IR1 fix 14.12.: SCV1's spear gate in a village attack
        if why_no:
            vs = rec.setdefault("vsay", {})
            if now - vs.get(e["id"], -INF) >= 30:   # one line per rider and target every 30 s
                vs[e["id"]] = now
                _say(tac, "IR1: %s does not hammer %s: village attack, a spear unit not pinned yet (%s)" % (
                    uid, e["id"], why_no))
            continue
        if SR.ring(tac, ctx.st, _p(e), 0.0, spears) is not None or not _spear_free(ctx, _p(u), _p(e), spears):
            continue
        if CH.rider(tac, e):
            ok, why = worth(ctx, u, e)
        else:
            if not ctx.bound(e):
                continue   # foot only when bound by own foot, artillery or an elephant (FL1)
            g = {"name": "Hammer %s" % uid, "units": [uid], "task": "attack", "target": e["id"], "attack_from": "rear"}
            ok, why = CH.judge(ctx, u, g, _p(e), e, ("t", e["id"]))[:2]
        if ok:
            return e, mates, why
    return None


def _vil_no(tac, st, e):
    """IR1 fix 14.12.: SCV1's reason why the spear e is no rider target yet in a village attack, or None. Never raises."""
    try:
        SC = sys.modules.get("twai_siegecav") or __import__("twai_siegecav")
        return SC.vil_spear_no(tac, st, e)
    except Exception:  # noqa
        return None


def _clear(ctx, a, b, skip_at=None):
    """Smallest distance of an enemy from the leg a -> b (enemies within IR1_CLEAR_M of skip_at ignored)."""
    best = INF
    for f in ctx.fight:
        if f.get("visible") is False:
            continue
        if skip_at is not None and _d(_p(f), skip_at) <= IR1_CLEAR_M:
            continue
        best = min(best, _seg(_p(f), a, b))
    return best


def route(ctx, u, e, spears):
    """([A, B] rounded waypoints, min clearance, length) behind the own line to e, or None."""
    tac, st = ctx.tac, ctx.st
    line = [o for o in tac.with_role(st, "line1") if LK.foot(tac, o) and not TRIP.rt(o, "T01-275", "twai_idlerider.route")
            and (o.get("men") or 0) > 0]
    if not line:
        return None
    fwd, lat = ctx.fwd, ctx.lat
    pu, pt = _p(u), _p(e)
    depth = min(min(LK.dot(_p(o), fwd) for o in line) - IR1_BEHIND_M, LK.dot(pu, fwd))
    lo, hi = sorted((LK.dot(pu, lat), LK.dot(pt, lat)))
    for f in ctx.fight:   # an enemy at the line front over the lateral span: the leg passes IR1_CLEAR_M behind it
        lf, df = LK.dot(_p(f), lat), LK.dot(_p(f), fwd)
        if lo - IR1_CLEAR_M <= lf <= hi + IR1_CLEAR_M and df >= depth and _d(_p(f), pt) > IR1_CLEAR_M:
            depth = min(depth, df - IR1_CLEAR_M - 5.0)

    def at(lv):
        return (fwd[0] * depth + lat[0] * lv, fwd[1] * depth + lat[1] * lv)
    a = tuple(_r5(at(LK.dot(pu, lat))))
    b = tuple(_r5(at(LK.dot(pt, lat))))
    pts = ([] if _d(pu, a) < 5.0 else [a]) + [b]
    legs = list(zip([pu] + pts, pts + [pt]))
    clear, length = INF, 0.0
    for i, (p, q) in enumerate(legs):
        last = i == len(legs) - 1
        c = _clear(ctx, p, q, pt if last else None)
        if c < IR1_CLEAR_M or not _spear_free(ctx, p, q, spears):
            return None
        clear, length = min(clear, c), length + _d(p, q)
    if length > IR1_ROUND_MAX_M:
        return None
    return [list(x) for x in pts], clear, length


def round_pick(ctx, u, rec, spears, now):
    """(target, own riders in melee with it, waypoints, clearance, why) for action 2, or None."""
    tac, uid = ctx.tac, u["id"]
    riders = [o for o in _live_own(ctx) if CH.rider(tac, o) and o["id"] != uid]
    cands = []
    for e in ctx.fight:
        if not CH.rider(tac, e) or _blocked(rec, e["id"], now) or e.get("visible") is False:
            continue
        mates = CH._touch(e, riders)
        if not mates or SR.ring(tac, ctx.st, _p(e), 0.0, spears) is not None:
            continue
        r = route(ctx, u, e, spears)
        if r is None:
            continue
        cands.append((0 if CH._general(tac, e) else 1, r[2], e["id"], e, mates, r))
    for _, _, _, e, mates, r in sorted(cands, key=lambda c: c[:3]):
        ok, why = worth(ctx, u, e)
        if ok:
            return e, mates, r[0], r[1], why
    return None


def _attack(name, uid, eid):
    return {"name": name % uid, "units": [uid], "task": "attack", "target": eid, "attack_from": "rear", "run": True,
            "on_target_lost": "halt"}


def _round_group(uid, wps, face):
    to = wps[-1]
    return {"name": "IR1 round %s" % uid, "units": [uid], "task": "move", "to": list(to), "waypoints":
            [list(w) for w in wps[:-1]], "shape": "free", "positions": [{"unit": uid, "x": to[0], "z": to[1]}],
            "face": list(face), "run": True}


def start(ctx, u, rec, spears, now):
    """A new job for the idle rider u: its group, or None."""
    tac, uid = ctx.tac, u["id"]
    idle_s = now - rec.get("t0", now)
    h = hammer_pick(ctx, u, rec, spears, now)
    if h is not None:
        e, mates, why = h
        rec["job"] = {"kind": "hammer", "tgt": e["id"], "t0": now}
        _say(tac, "IR1: %s idle %d s: hammer on %s (bound with %s; %s)" % (
            uid, idle_s, e["id"], ", ".join(o["id"] for o in mates), why))
        LK.note(tac, uid, "IR1: hammer on %s (idle %d s)" % (e["id"], idle_s))
        return _attack("IR1 hammer %s", uid, e["id"])
    r = round_pick(ctx, u, rec, spears, now)
    if r is not None:
        e, mates, wps, clear, why = r
        g = _round_group(uid, wps, _r5(_p(e)))
        rec["job"] = {"kind": "round", "tgt": e["id"], "t0": now, "g": g, "b": tuple(wps[-1])}
        _say(tac, "IR1: %s idle %d s: rides round behind the line to %s (in melee with %s, min %d m to enemies; %s)" % (
            uid, idle_s, e["id"], ", ".join(o["id"] for o in mates), clear, why))
        LK.note(tac, uid, "IR1: rides round behind the line to %s" % e["id"])
        return copy.deepcopy(g)
    rec["next"] = now + IR1_RETRY_S
    return None


def _end(tac, u, rec, why, now, soft):
    job = rec.pop("job", None) or {}
    if soft and job.get("tgt"):
        rec.setdefault("no", {})[job["tgt"]] = now + IR1_NO_S
    rec.pop("sig", None)
    _say(tac, "IR1: %s job on %s ends (%s)" % (u["id"], job.get("tgt"), why))


def run(ctx, u, g, rec, spears, now):
    """The job group of this tick, or None (the job paused or ended: the current group stays)."""
    tac, st, uid = ctx.tac, ctx.st, u["id"]
    job = rec["job"]
    e = ctx.by.get(job["tgt"])
    name = str(g.get("name") or "")
    age = now - job["t0"]
    hard = None
    if name.startswith(CLAUDE):
        hard = "Claude directive"
    elif e is None or (e.get("men") or 0) <= 0 or e.get("routing") or e.get("visible") is False:
        hard = "target gone or routing"
    elif not SR.hunter_ok(tac, st, u, now)[0]:
        hard = SR.hunter_ok(tac, st, u, now)[1] or "no hunter"
    elif SR.ring(tac, st, _p(e), 0.0, spears) is not None:
        hard = "free spears at the target"
    elif age >= IR1_MAX_S:
        hard = "%d s" % IR1_MAX_S
    elif bk1_locked(tac, uid, now):
        hard = "BK1 lock"
    elif name.startswith(PAUSE) or near_free(ctx, u, job["tgt"]) is not None:
        return None   # F5 / SP2 out ride, or a free enemy rider within 40 m (no back turned): the job waits
    elif g.get("task") == "attack" or name.startswith(JOBS) or g.get("task") in CH.NEVER \
            or CH.exempt(tac, st, u, g, now):
        hard = "taken by %s" % (name.split(" ", 1)[0] or "another job")
    if hard is not None:
        _end(tac, u, rec, hard, now, hard == "free spears at the target")
        return None
    if age >= IR1_KEEP_S:
        me = CH._touch(u, [e])
        held = me or [o for o in CH._touch(e, _live_own(ctx)) if o["id"] != uid]
        soft = None
        if not held:
            soft = "nobody in melee with it"
        elif CH.rider(tac, e):
            loc = ctx.local(u, _p(e), e)
            if loc < IR1_END_R:
                soft = "local %s" % CH._r(loc)
        if soft is not None:
            _end(tac, u, rec, soft, now, True)
            return None
    if job["kind"] == "hammer":
        return _attack("IR1 hammer %s", uid, e["id"])
    if job.get("stage") != "strike":
        pu, pt = _p(u), _p(e)
        turn = _d(pu, job["b"]) <= IR1_WP_M or (_d(pu, pt) <= IR1_HAMMER_M and _clear(ctx, pu, pt, pt) >= IR1_CLEAR_M
                                               and _spear_free(ctx, pu, pt, spears))
        if not turn:
            return copy.deepcopy(job["g"])
        job["stage"] = "strike"
        _say(tac, "IR1: %s turns in on %s (behind the line, %d m)" % (uid, e["id"], _d(pu, pt)))
    return _attack("IR1 strike %s", uid, e["id"])


def apply(tac, st, groups, foes=None):
    """Tactician.step hook (field, right after CH1, before ARB0): IR1 job groups. Never raises."""
    if not IR1_ON:
        return
    try:
        now = st.get("tick") or 0
        m = _mem(tac, now)
        if not CH.field(tac, st):
            m["u"] = {}
            m["tick"] = now
            return
        _apply(tac, st, groups, m, now)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "IR1", e)


def _apply(tac, st, groups, m, now):
    ctx = CH.Ctx(tac, st, tac.__dict__.get("_ch1"))
    spears = None
    seen = set()
    for u in ctx.own:
        uid = u["id"]
        if not candidate(tac, u):
            continue
        g = next((x for x in groups if uid in (x.get("units") or ())), None)
        if g is None:
            continue
        seen.add(uid)
        rec = m["u"].setdefault(uid, {})
        if rec.get("job"):
            if spears is None:
                spears = SR.free_spears(tac, st)
            new = run(ctx, u, g, rec, spears, now)
        elif idle(ctx, u, g, rec, now) and now >= rec.get("next", -INF):
            if spears is None:
                spears = SR.free_spears(tac, st)
            new = start(ctx, u, rec, spears, now)
        else:
            new = None
        if new is not None:
            at = next((i for i, x in enumerate(groups) if x is g), None)
            LK.put(groups, uid, new, at)
    for uid in [k for k in m["u"] if k not in seen]:
        m["u"].pop(uid, None)


# ---------------------------------------------------------------- SPV1 (PLR3 item 2, owner 07.12.: "evade")
# A shock or melee rider (candidate above, not the general; missile riders: SV3) that is not in melee, not on a
# committed charge (an attack on a target within SPV1_COMMIT_M), not in a CH1-exempt, Claude, F5, SP2, BK1 or
# withdraw group and not BK1-locked, with free enemy spear, pike or hoplite foot (SP1 spear_db / pike_db, not bound
# in melee) within SPV1_NEAR_M closing on it (SV1 approach >= SPV1_CLOSE_MPS, heading within SPV1_CONE_DEG of the
# bearing to it) evades: sideways to the SP1 side point of that block on the rider's own side, at the rider's depth
# (never across its front), if no other enemy spear or pike is near that point or on the leg; else behind the
# nearest own spears or foot (twai_cavcycle.spear_point, as F5 and ESC1). From the side point it strikes the flank
# when SP1 allows it (twai_spearguard.no_charge false: more than 70 deg off a spear front, 90 off a pike front).
# A decision holds SPV1_HOLD_S. The move groups are "move" runs, so ESC1 (after this hook) still turns a run it
# cannot win into its counter or face. Hook: Tactician.step after GH2, before WR1 and ESC1. State tac._spv1.
SPV1_ON = True          # owner 07.12. (PLR3 item 2, "evade"); False = the groups exactly as before
SPV1_NEAR_M = 60.0      # owner brief: free enemy spears closing within about this distance
SPV1_CONE_DEG = 45.0    # owner brief: heading within this angle of the bearing to the rider
SPV1_CLOSE_MPS = 1.0    # closing at least this fast (as SV3_CLOSE_MPS)
SPV1_COMMIT_M = 50.0    # guessed: an attack on a target this close is a committed charge (no evade)
SPV1_HOLD_S = 5         # owner brief: a decision holds at least this long
SPV1_FREE_M = 60.0      # other enemy spears or pikes this near the side point block that side (as SV3_FRONT_M)
SPV1_CLEAR_M = 35.0     # the leg to the side point passes no other spear or pike this close (as SP1_BLOCK_CLEAR_M)
SPV1_REACHED_M = 25.0   # the side point counts as reached (as SP1_REACHED_M)
SPV1_SIDE_S = 15        # guessed: a side move ends after this long at the latest (then a new decision)
SPV1_STRIKE_S = 30      # guessed: a flank strike without contact ends after this long
SPV1_SKIP = tuple(CH.EXEMPT) + CLAUDE + ("F5 ", "SP2 ", "BK1", "SU1", "GN1")
SPV1_NAME = "SPV1 %s %s"


def spv1_spear(tac, e):
    """Enemy spear, pike or hoplite foot (SP1 spear_db, D1 pike_db), never a rider."""
    if CH.rider(tac, e):
        return False
    SPG = _mod("twai_spearguard")
    return bool(SPG.spear_db(tac, e) or SPG.pike_db(tac, e))


def spv1_threat(tac, u, ctx, now):
    """(enemy, distance) of the nearest free enemy spear, pike or hoplite foot closing on u, else None."""
    SV = _mod("twai_skirmevade")
    here, best = _p(u), None
    for e in ctx.fight:
        d = _d(here, _p(e))
        if d > SPV1_NEAR_M or not spv1_spear(tac, e) or CH._touch(e, ctx.own):
            continue
        v = SV.approach(tac, e, u, now)
        if v is None or v < SPV1_CLOSE_MPS or not tac.approaching(e, u, cone=SPV1_CONE_DEG):
            continue
        if best is None or d < best[1]:
            best = (e, d)
    return best


def spv1_side(tac, u, e, ctx):
    """The SP1 side point of e on the rider's side, moved forward to the rider's depth (a pure side step, never
    across e's front), or None when another enemy spear or pike is near that point or on the leg."""
    SPG = _mod("twai_spearguard")
    f = SPG._face(e)
    p = SPG._side_point(e, u)
    if f is not None:
        depth = max(0.0, (u["x"] - e["x"]) * f[0] + (u["z"] - e["z"]) * f[1])
        p = (p[0] + f[0] * depth, p[1] + f[1] * depth)
    here = _p(u)
    for x in ctx.fight:
        if x["id"] == e["id"] or not spv1_spear(tac, x):
            continue
        if _d(_p(x), p) <= SPV1_FREE_M or _seg(_p(x), here, p) <= 0.5 * float(x.get("width") or 30.0) + SPV1_CLEAR_M:
            return None
    return p


def spv1_back(tac, st, u, e, foes):
    """Behind the nearest own spears or foot seen from e (twai_cavcycle.spear_point), else straight away from e."""
    try:
        pt, _sid = _mod("twai_cavcycle").spear_point(tac, st, u, e, foes)
    except Exception:  # noqa
        pt = None
    if pt is not None:
        return (float(pt[0]), float(pt[1]))
    v = (u["x"] - e["x"], u["z"] - e["z"])
    n = math.hypot(v[0], v[1]) or 1.0
    return (u["x"] + v[0] / n * SPV1_NEAR_M, u["z"] + v[1] / n * SPV1_NEAR_M)


def spv1_angle(e, u):
    """Degrees of u off e's front (SP1 geometry)."""
    SPG = _mod("twai_spearguard")
    return SPG._angle(SPG._face(e), (u["x"] - e["x"], u["z"] - e["z"]))


def spv1_blocked(tac, st, ctx, u, g, now):
    """Reason text when SPV1 must leave the rider to its group, else None."""
    name = str(g.get("name") or "")
    if g.get("task") in CH.NEVER or name.startswith(SPV1_SKIP):
        return name.split(" ", 1)[0] or "job"
    if CH.exempt(tac, st, u, g, now):
        return "exempt"
    if bk1_locked(tac, u["id"], now):
        return "BK1"
    if g.get("task") == "attack":
        t = ctx.by.get(g.get("target"))
        if t is not None and _d(_p(u), _p(t)) <= SPV1_COMMIT_M:
            return "charge"
    return None


def _spv1_group(rec, uid, e):
    if rec["job"] == "strike":
        return {"name": SPV1_NAME % (uid, "strike"), "units": [uid], "task": "attack", "target": e["id"], "run": True,
                "on_target_lost": "halt"}
    p = rec["to"]
    return {"name": SPV1_NAME % (uid, rec["job"]), "units": [uid], "task": "move", "to": [p[0], p[1]],
            "shape": "free", "positions": [{"unit": uid, "x": p[0], "z": p[1]}],
            "face": [float(e["x"]), float(e["z"])], "run": True}


def spv1_decide(tac, st, ctx, u, rec, foes, now):
    """New record (job side / back / strike) or None (no evade). rec: the running record or None."""
    uid = u["id"]
    SPG = _mod("twai_spearguard")
    if rec is not None:
        e = ctx.by.get(rec["eid"])
        if e is not None and not e.get("routing") and (e.get("men") or 0) > 0:
            ang = spv1_angle(e, u)
            if rec["job"] == "strike":
                if CH._touch(u, ctx.fight) or (now - rec["t0"] < SPV1_STRIKE_S and not SPG.no_charge(tac, e, ang)):
                    return dict(rec, t=now)
            elif rec["job"] == "side" and not SPG.no_charge(tac, e, ang) and not CH._touch(u, ctx.fight):
                _say(tac, "SPV1: %s strikes the flank of %s (%d deg off its front)" % (uid, e["id"], ang))
                return {"job": "strike", "eid": e["id"], "to": None, "t": now, "t0": now}
            elif rec["job"] == "side" and now - rec["t0"] < SPV1_SIDE_S and _d(_p(u), rec["to"]) > SPV1_REACHED_M:
                return dict(rec, t=now)
    th = spv1_threat(tac, u, ctx, now)
    if th is None:
        if rec is not None:
            _say(tac, "SPV1: %s ends (%s gone or no longer closing)" % (uid, rec["eid"]))
        return None
    e, d = th
    p = spv1_side(tac, u, e, ctx)
    job = "side" if p is not None else "back"
    if p is None:
        p = spv1_back(tac, st, u, e, foes)
    if rec is None or rec["job"] != job or rec["eid"] != e["id"]:
        _say(tac, "SPV1: %s evades the closing spears of %s (%d m): %s" % (
            uid, e["id"], d, "sideways round its flank" if job == "side" else "falls back behind own foot"))
    t0 = rec["t0"] if rec is not None and rec["job"] == job and rec["eid"] == e["id"] else now
    return {"job": job, "eid": e["id"], "to": (float(p[0]), float(p[1])), "t": now, "t0": t0}


def spv1_apply(tac, st, groups, foes=None):
    """Tactician.step hook (field, after GH2, before WR1 and ESC1): SPV1 evade groups. Never raises."""
    if not SPV1_ON:
        return
    try:
        now = st.get("tick") or 0
        m = tac.__dict__.get("_spv1")
        if m is None or (m.get("tick") is not None and now < m["tick"]):
            m = tac.__dict__["_spv1"] = {"u": {}, "tick": None}
        if not CH.field(tac, st):
            m["u"] = {}
            m["tick"] = now
            return
        _spv1(tac, st, groups, foes or [], m, now)
        m["tick"] = now
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "SPV1", e)


def _spv1(tac, st, groups, foes, m, now):
    ctx = CH.Ctx(tac, st, tac.__dict__.get("_ch1"))
    seen = set()
    for u in ctx.own:
        uid = u["id"]
        if not candidate(tac, u):
            continue
        g = next((x for x in groups if uid in (x.get("units") or ())), None)
        if g is None:
            continue
        seen.add(uid)
        rec = m["u"].get(uid)
        why = spv1_blocked(tac, st, ctx, u, g, now)
        if why is None and rec is None and CH._touch(u, ctx.fight):
            why = "melee"
        if why is not None:
            if rec is not None:
                _say(tac, "SPV1: %s ends (%s)" % (uid, why))
                m["u"].pop(uid, None)
            continue
        if rec is not None and rec["job"] != "strike" and CH._touch(u, ctx.fight):
            _say(tac, "SPV1: %s ends (melee)" % uid)
            m["u"].pop(uid, None)
            continue
        e = ctx.by.get(rec["eid"]) if rec is not None else None
        if rec is not None and e is not None and now - rec["t"] < SPV1_HOLD_S:
            new = rec
        else:
            new = spv1_decide(tac, st, ctx, u, rec, foes, now)
        if new is None:
            m["u"].pop(uid, None)
            continue
        m["u"][uid] = new
        e = ctx.by.get(new["eid"])
        if e is None:
            continue
        at = next((i for i, x in enumerate(groups) if x is g), None)
        LK.put(groups, uid, _spv1_group(new, uid, e), at)
    for uid in [k for k in m["u"] if k not in seen]:
        m["u"].pop(uid, None)
