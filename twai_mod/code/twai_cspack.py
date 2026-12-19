"""twai_cspack.py - the rider pack of the cavalry sweep: gather, charge or withdraw as ONE decision for the whole pack
(CS1 fix 15.12. e, owner approved, game test session 20261215_221429; switch CS1_PACK_ON in twai_cavsweep).

Why (village battle, rider fight on open ground): the sweep started on the ARMY ratio (1.89, KU1 bar 1.30) and sent every rider
at once. At contact only 6 of 7 riders were within 120 m, three (two riders and the general) stood 576 to 859 m away and never
fought; the others died piecemeal. A1.6 got orders from CS1, CH1, ESC1 in turn (ping-pong): ESC1 ran it 60 s from equally fast
riders, then it charged them standing, partly in the rear.

What (pure analysis; the writes stay in twai_cavsweep, which calls `plan` once per tick on open ground only):
A. GATHER. The pack members (shock riders the sweep drives, not the general) meet at ONE point G out of his riders' reach: his
   earliest arrival at G (his run speed, the last PK_CHG_M at his charge speed, from the unit json) is later than the last
   member's ride time to G plus the forming time (GE3 turn and start loss plus half the line at the run speed). G is searched on
   the lines from the own riders towards the own foot and straight away from his pack; a point near the own foot wins a tie,
   then the point where the pack forms soonest (on the way of the late riders). The old G stays while it is still as good (no
   churn); it moves back when his pack approaches. The members line up at G facing him (slots in the lateral order of the riders:
   nobody crosses). No rider rides ahead alone: without an enemy rider in sight the same line forms at the ride-ahead point.
   The mounted general goes behind G (CS1_GEN_BEHIND_M) when his GN2 radius allows it.
B. COUNT ONLY WHO IS THERE. The local ratio at G counts own riders that arrive within CH1_WINDOW_S of his first arrival and his
   riders that arrive within the same window (twai_cavhold Ctx.value, the stats ratio). Its bar is the KU1 bar of the mode
   (rider_rider, with the general: general). The army ratio only starts the sweep ("gather"), it never decides "charge".
C. ONE DECISION for the whole pack, kept: gather (default), charge, withdraw. A change needs PK_HOLD_S, except "charge", which
   is a point of no return and latched until his riders are gone. charge: the pack is formed at G and the local ratio reaches the
   bar; or a member cannot get to G because a rider of his catches it first (twai_escape.forecast at his charge speed, the loss
   of the turn and start included: "he reaches a member before the run is safe"); or his riders come on (D). withdraw: the best
   local ratio at G is under PK_HOPE_F of the bar AND every member can really escape to the rear point behind the own foot
   (twai_escape.can_escape) within PK_RUN_MAX_S of riding (a 60 s run from equally fast riders is no escape). Nobody turns its
   back inside the point of no return. The pack members get their orders from the sweep only: `holds` (ids of the pack of the
   last PK_STALE_S) is read by twai_cs1commit.holds (CH1, wingpic, the ARB5 commitment) and by twai_escape._skip (ESC1).
D. MEET HIS CHARGE. When one of his riders is within the run-up plus his charge speed times PK_LAG_S of a member, the pack
   charges NOW (an attack order from there reaches full charge speed at contact; from slots or not, from where it stands).
F. The wide approach (twai_cswide) is not used for a pack: the gather line at G is the formation in front of his pack and the charge
   goes straight to the latched pairs (the wide slots had opposed his nearest rider alone, 8 own riders round 1). A charge by choice
   needs at least as many riders there as he has (fewer: gather or withdraw; forced or meeting charges excepted).
The caller logs the line "pack <gather|charge|withdraw> n of m riders (local r, T t): why" (pk["say"]) once per decision change. PK_* values are chosen, not
owner values. Never raises into the caller (the caller catches; an error: the old CS1 rules).
"""
import math

from twai_unitq import dist_pt as _d
from twai_unitq import mod_const as _val
from twai_unitq import mod_get as _mod
from twai_unitq import xz_float as _p

import twai_cavhold as CH
import twai_cswide as CSWD
import twai_escape as ESC
import twai_linekeep as LK

PK_MIN_RIDERS = CSWD.CSW_MIN_RIDERS   # chosen (as the wide approach: "several", 3): a lone rider or a pair keeps ESC1, CH1 and the old hunt
PK_HOLD_S = 10           # owner: at most one decision change per 10 s (a charge is exempt: point of no return)
PK_CHG_M = CSWD.CSW_STAND_M   # the run-up (HC1c melee from 60 m, CSW_STAND_M): the last stretch is ridden at charge speed
PK_LAG_S = 2.0           # chosen: order and executor lag (one tick plus the walk to the order) in the meet distance
PK_HOPE_F = 0.5          # chosen: withdraw only when the best local ratio is under this share of the bar
PK_RUN_MAX_S = 2 * CH.CH1_WINDOW_S   # a withdraw run longer than this is no escape (a 60 s run from equally fast riders)
PK_RIDE_MAX_S = 2 * CH.CH1_WINDOW_S   # chosen: a rider farther than this from the gather point is help that comes too late (no count)
PK_FORM_M = 30.0         # chosen: a member this close to its slot is formed
PK_STEP_M = 25.0         # chosen: the search for G moves in steps of this
PK_BACK_MAX_M = 700.0    # chosen: G lies at most this far away from the pack
PK_FOOT_M = 200.0        # chosen: G within this of the own foot centre is "near the own foot"
PK_STALE_S = 3           # the pack ids of this long ago still count (holds)
PK_GEN_BEHIND_M = 50.0   # the general's point behind G (as CS1_GEN_BEHIND_M)
PK_ROUND_K = 2.0         # chosen: a way round free spears is at most this many times the straight way (plus the ring)
PK_SAY_S = 10            # a repeated decision line at most this often


def _spd(tac, u):
    """(speed_run, speed_charge) of a unit from the unit json (fallback CH1_SPEED)."""
    d = {}
    try:
        d = tac.db.get(u.get("type")) or {}
    except Exception:  # noqa: BLE001
        pass
    run = float(d.get("speed_run") or CH.CH1_SPEED)
    return run, float(d.get("speed_charge") or run)


def _contact():
    return float(_val("twai_tactics", "CONTACT", 25.0))


def run_s(tac, u, p):
    """Seconds u needs to ride to p at its run speed."""
    return _d(_p(u), p) / max(0.5, _spd(tac, u)[0])


def hit_s(tac, e, p):
    """Seconds an enemy rider e needs to reach contact with a unit standing at p: run speed, the last PK_CHG_M at charge speed."""
    run, chg = _spd(tac, e)
    d = max(0.0, _d(_p(e), p) - _contact())
    far = max(0.0, d - PK_CHG_M)
    return far / max(0.5, run) + (d - far) / max(0.5, chg)


def meet_m(tac, e):
    """Distance (between unit centres) at which his rider e is met by a charge started now."""
    return _contact() + PK_CHG_M + _spd(tac, e)[1] * PK_LAG_S


def holds(tac, uid, now):
    """True when rider uid belongs to the pack of the last PK_STALE_S (the sweep is its only writer). Never raises."""
    try:
        for cs in _mems(tac):   # GT-ATT-1812b: the main pack and the pack of each late part
            s = cs.get("pk")
            if bool(s) and uid in s["ids"] and 0 <= (now or 0) - s["t"] <= PK_STALE_S:
                return True
        return False
    except Exception:  # noqa: BLE001
        return False


def held_ids(tac):
    """Ids of the pack of the last PK_STALE_S (by tac.tick): DD2 and GH2 leave them (twai_detailstrike.busy_riders). Never raises."""
    try:
        out = set()
        for cs in _mems(tac):   # GT-ATT-1812b: the main pack and the pack of each late part
            s = cs.get("pk")
            if s and 0 <= (getattr(tac, "tick", 0) or 0) - s["t"] <= PK_STALE_S:
                out |= set(s["ids"])
        return out
    except Exception:  # noqa: BLE001
        return set()


def _mems(tac):
    """GT-ATT-1812b: the CS1 memories (twai_cavsweep.mems: the main pack, one per late part not yet joined)."""
    m = tac.__dict__.get("_cs1")
    if not isinstance(m, dict):
        return []
    return [m] + [x for _k, x in sorted((m.get("parts") or {}).items())]


def live(m, now):
    """True while the pack is latched in a charge (the sweep does not end on a flickering army ratio then)."""
    s = m.get("pk")
    return bool(s) and s.get("dec") == "charge" and 0 <= now - s.get("t", -10 ** 9) <= PK_STALE_S


def _busy_job(ctx, u, g):
    """CS1 fix 16.12.: why the rider keeps its running job and does not gather by itself, or "": "held" = it covers a chased
    missile rider (CS1e) or is lent (CMD5a); "hammer" = it attacks an enemy that is no rider while no enemy rider reaches it
    within CH1_WINDOW_S. A hammer still comes when the pack needs it (needed). Any error: ""."""
    tac = ctx.tac
    try:
        CSW = _mod("twai_cavsweep")
        if CSW._covering(tac, u["id"]) or _mod("twai_cmdhelp").refuse(tac, ctx.st, u, "CS1"):
            return "held"
        t = ctx.by.get(g.get("target") or "")
        if g.get("task") != "attack" or t is None or t.get("routing") or (t.get("men") or 0) <= 0 or CH.rider(tac, t):
            return ""
        return "" if any(ctx.eta(e, _p(u)) <= CH.CH1_WINDOW_S for e in ctx.free) else "hammer"
    except Exception:  # noqa: BLE001
        return ""


def needed(ctx, us, gens, hammers, bar):
    """Owner 16.12.: beating his riders goes before hammering. The hammer riders that leave their foot target for the pack: the
    nearest first, only those that ride to the pack within PK_RIDE_MAX_S, and only as many as it takes to reach the bar with at
    least as many riders as his. [] when the pack is enough without them or not enough even with all of them."""
    es = [e for e in ctx.free if CH._share_ok(ctx.tac, e)]
    if not hammers or not es:
        return []
    c = _cen([_p(u) for u in (us or hammers)])
    pool = sorted((h for h in hammers if run_s(ctx.tac, h, c) <= PK_RIDE_MAX_S), key=lambda h: (_d(_p(h), c), h["id"]))
    take = []

    def enough():
        own = list(us) + take
        return len(own) >= max(len(es), PK_MIN_RIDERS) and ctx.value(own + list(gens), es) >= bar
    while not enough():
        if not pool:
            return []
        take.append(pool.pop(0))
    return take


def way_round(tac, st, u, e, spears, ring, blocked, old=None):
    """Owner 16.12.: on open ground a rider rides ROUND free spears on its way and keeps its enemy. (point, spear id) of the
    waypoint beside the first spear in the way, on the shorter side whose two legs are free of spears and which lies on open
    ground, or None (no way round within PK_ROUND_K). old: the point of the last tick, kept while its legs stay free.
    blocked(a, b) -> the first free spear near the straight way or None."""
    a, b = _p(u), _p(e)
    s = blocked(a, b)
    if s is None:
        return None
    if old is not None and _d(a, old) > CSWD.CSW_REACH_M and blocked(a, old) is None and blocked(old, b) is None:
        return old, s["id"]
    L = _d(a, b)
    if L < 1.0:
        return None
    n, best = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L), None
    for k in (1.0, 1.5, 2.0, 3.0):
        for sg in (1.0, -1.0):
            w = (s["x"] + n[0] * ring * k * sg, s["z"] + n[1] * ring * k * sg)
            t = _d(a, w) + _d(w, b)
            if t <= PK_ROUND_K * L + ring and blocked(a, w) is None and blocked(w, b) is None and CSWD.open_ground(tac, st, [w]) \
                    and (best is None or t < best[0]):
                best = (t, w)
        if best is not None:
            break
    return (best[1], s["id"]) if best is not None else None


def members(ctx, groups, join, now, hunter_ok, hammers=None):
    """The pack members of this tick: shock riders the sweep may drive (not the general, not routing, not in melee, not in a
    held melee's join, not in a Claude or plan group, not of an emergency writer, not in another job's exempt group). Riders that
    hammer foot go into the list hammers (when given) instead: the caller takes the ones the pack needs."""
    tac, st = ctx.tac, ctx.st
    out = []
    for u in ctx.own:
        uid = u["id"]
        if not CH.rider(tac, u) or u.get("routing") or not CH._share_ok(tac, u) or CH._general(tac, u) \
                or not CSWD.shock(tac, u) or CH._touch(u, ctx.fight) or uid in join:
            continue
        g = next((x for x in groups if uid in (x.get("units") or ())), None) or {}
        name = str(g.get("name") or "")
        if name.startswith(CH.CLAUDE):
            continue
        if g and CH.exempt(tac, st, u, g, now) and not name.startswith("CS1 "):
            continue
        try:
            if name and _mod("twai_arbiter").owner_of(name)[1] == "emergency":
                continue
        except Exception:  # noqa: BLE001
            pass
        if not hunter_ok(tac, st, u, now)[0]:
            continue
        job = "" if name.startswith("CS1 ") else _busy_job(ctx, u, g)
        if job:
            if job == "hammer" and hammers is not None:
                hammers.append(u)
            continue
        out.append(u)
    return out


def _cen(pts):
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def _form_s():
    """Forming time after the ride: the GE3 turn and start loss (twai_genguard values); the ride goes to each member's own slot."""
    return float(_val("twai_genguard", "GE3_TURN_S", ESC.ESC1_TURN_S)) + float(_val("twai_genguard", "GE3_START_S", ESC.ESC1_START_S))


def _eval(tac, ctx, us, gens, F, P, form, f):
    """(T_G, in-ids, team, enemies) at point P: his first arrival, the members formed before it (ride to their slot of the line
    at P plus the forming time), the own riders and his riders that arrive within CH1_WINDOW_S of it (the local pack)."""
    tg = min((hit_s(tac, e, P) for e in F), default=float("inf"))
    slot = _line(tac, us, P, f)
    eta = {u["id"]: run_s(tac, u, slot[u["id"]]) for u in us}
    inn = [u for u in us if eta[u["id"]] + form <= tg and eta[u["id"]] <= PK_RIDE_MAX_S]
    w = CH.CH1_WINDOW_S
    team = [u for u in us if eta[u["id"]] <= min(tg + w, PK_RIDE_MAX_S)] + [g for g in gens if run_s(tac, g, P) <= min(tg + w, PK_RIDE_MAX_S)]
    es = [e for e in F if hit_s(tac, e, P) <= tg + w]
    return tg, inn, team, es


def _candidates(us, F, foot, home, old):
    """Points for G: from the forward riders, the centre and the late riders towards the foot or the rear point, straight away
    from his pack in steps, the rear point itself and the old G."""
    S = _cen([_p(u) for u in us])
    Ec = _cen([_p(e) for e in F])
    far = sorted(us, key=lambda u: _d(_p(u), Ec))
    k = max(1, len(us) // 2)
    A = [_cen([_p(u) for u in far[:k]]), S, _cen([_p(u) for u in far[k:]] or [S])]
    tgt = [home] + ([foot] if foot is not None else [])
    pts = []
    for a in A:
        for t in tgt:
            for i in range(0, 9):
                pts.append((a[0] + (t[0] - a[0]) * i / 8.0, a[1] + (t[1] - a[1]) * i / 8.0))
    dx, dz = S[0] - Ec[0], S[1] - Ec[1]
    n = math.hypot(dx, dz) or 1.0
    for i in range(0, int(PK_BACK_MAX_M / PK_STEP_M) + 1):
        pts.append((S[0] + dx / n * PK_STEP_M * i, S[1] + dz / n * PK_STEP_M * i))
    pts.append(home)
    if old is not None:
        pts.append(old)
    return pts


def _line(tac, us, G, f):
    """Slots of a line at G across the axis (f: unit vector from his pack towards us), in the lateral order of the riders."""
    lat = (-f[1], f[0])
    order = sorted(us, key=lambda u: ((_p(u)[0] - G[0]) * lat[0] + (_p(u)[1] - G[1]) * lat[1], u["id"]))
    wd = max(CSWD._width(u) for u in us) + CSWD._gap()
    slot = {}
    for i, u in enumerate(order):
        off = (i - (len(order) - 1) / 2.0) * wd
        slot[u["id"]] = (G[0] + lat[0] * off, G[1] + lat[1] * off)
    return slot


def _caught(tac, u, to, F):
    """The enemy rider that catches u on its straight run to `to`, or None. Run speeds on both sides, the loss of the turn and
    start in front (twai_escape.loss); he catches it when he gets within contact plus the stretch his charge speed gains over the
    last PK_CHG_M (so equally fast riders never catch a runner, but they are on it when it stops)."""
    run = _spd(tac, u)[0]
    turn = ESC.loss(u, to)
    here, L = _p(u), _d(_p(u), to)
    if L < 1e-6:
        return None
    ux, uz = (to[0] - here[0]) / L, (to[1] - here[1]) / L
    for e in F:
        if _d(_p(e), here) > 400.0:
            continue
        er, ec = _spd(tac, e)
        reach = _contact() + PK_CHG_M * (1.0 - er / max(er, ec))
        ep, t, end = _p(e), 0.0, turn + L / max(0.5, run)
        while t <= end:
            s = min(max(0.0, t - turn) * run, L)
            if _d((here[0] + ux * s, here[1] + uz * s), ep) - reach <= er * t:
                return e
            t += ESC.ESC1_STEP_S
    return None


def _can_withdraw(ctx, us, H, F, now):
    """True when every member may ride to H: twai_escape.can_escape (None: no pursuer) and a ride within PK_RUN_MAX_S."""
    tac, st = ctx.tac, ctx.st
    for u in us:
        if run_s(tac, u, H) > PK_RUN_MAX_S:
            return False
        r = ESC.can_escape(tac, st, u, H, F, list(ctx.own), now)
        if r is not None and not r[0]:
            return False
    return True


def plan(ctx, m, us, gens, bar, home, foot, ahead, now):
    """The pack decision of this tick or None (no pack: the old sweep rules). us: members (members()); gens: the general in
    mode B (counted, not ordered here); bar: the KU1 bar of the mode; home: the rear
    point behind the own foot; foot: the own foot centre or None; ahead: callable, the ride-ahead point without enemy in sight.
    Returns {"dec", "why", "g", "slot", "face", "ids", "team", "late", "forced", "meet", "r", "bar", "n", "m", "tid",
    "gen_pt", "es", "changed"}."""
    tac = ctx.tac
    s = m.get("pk")
    if not isinstance(s, dict) or now < s.get("t", now) or now - s.get("t", now) > PK_STALE_S + 1:
        s = m["pk"] = None
    F = list(ctx.free)
    if len(us) < PK_MIN_RIDERS or not ctx.fwd:
        m["pk"] = None
        return None
    S = _cen([_p(u) for u in us])
    form = _form_s()
    if not F and any(CH.rider(tac, e) and CH._share_ok(tac, e) for e in ctx.fight):   # his riders are bound or in a melee: the old rules
        m["pk"] = None
        return None
    if not F:   # nobody in sight: one common point (no rider rides ahead alone), the same line
        G = ahead()
        f = (-ctx.fwd[0], -ctx.fwd[1])
        slot = _line(tac, us, G, f)
        if not CSWD.open_ground(tac, ctx.st, [S, G] + list(slot.values())):
            m["pk"] = None
            return None
        return _out(m, s, now, "gather", "no enemy rider in sight: one ride-ahead point", G, slot, f, us, us, [], False, False,
                    INF, bar, 0, None, gens, ctx, tac, [])
    Ec = _cen([_p(e) for e in F])
    dx, dz = S[0] - Ec[0], S[1] - Ec[1]
    n = math.hypot(dx, dz)
    f = (dx / n, dz / n) if n > 1.0 else (-ctx.fwd[0], -ctx.fwd[1])
    cands = _candidates(us, F, foot, home, (s or {}).get("g"))
    scored = []
    front = min(us, key=lambda u: _d(_p(u), Ec))   # the rider nearest to him must reach G within PK_RIDE_MAX_S
    for P in cands:
        if P != home and run_s(tac, front, P) > PK_RIDE_MAX_S:
            continue
        tg, inn, team, es = _eval(tac, ctx, us, gens, F, P, form, f)
        near = foot is not None and _d(P, foot) <= PK_FOOT_M
        mx = max(run_s(tac, u, P) for u in inn) if inn else 1e9
        scored.append(((len(inn), 1 if near else 0, -mx), P, tg, inn, team, es))
    top = max(sc[0][0] for sc in scored)
    best = max((sc for sc in scored if sc[0][0] == top), key=lambda sc: sc[0])
    old = (s or {}).get("g")
    if old is not None:
        keep = next((sc for sc in scored if sc[1] == old and sc[0][0] == top), None)
        if keep is not None:
            best = keep
    _k, G, tg, inn, team, es = best
    slot = _line(tac, us, G, f)
    if not CSWD.open_ground(tac, ctx.st, [S, Ec, G] + list(slot.values())):
        m["pk"] = None
        return None
    r = ctx.value(team, es) if es else INF
    team_ids = {u["id"] for u in team}
    formed = all(_d(_p(u), slot[u["id"]]) <= PK_FORM_M for u in us if u["id"] in team_ids and u["id"] in slot)
    meet = next((e for e in F if any(_d(_p(u), _p(e)) <= meet_m(tac, e) for u in us)), None)
    prev = (s or {}).get("dec")
    dec, why, forced = "gather", "the pack forms at G, out of his riders' reach", False
    if prev == "charge":
        dec, why = "charge", "latched: the charge goes on"
    else:
        hit = None
        for u in us:
            if _d(_p(u), slot[u["id"]]) > 3.0:
                hit = _caught(tac, u, slot[u["id"]], F)
                if hit is not None:
                    hit = (u, hit)
                    break
        if hit is not None:
            dec, forced = "charge", True
            why = "%s is caught by %s before the run to G is safe (point of no return)" % (hit[0]["id"], hit[1]["id"])
        elif meet is not None:
            dec, why = "charge", "%s comes on at %d m: meet his charge at full speed" % (meet["id"], round(min(_d(_p(meet), _p(u)) for u in us)))
        elif formed and r >= bar and len(team) >= max(PK_MIN_RIDERS, len(es)):   # E: fewer own riders than his: no charge by choice
            dec, why = "charge", "pack formed with %d riders, local ratio over the bar" % len(team)
        elif r < bar * PK_HOPE_F and _can_withdraw(ctx, [u for u in us if u["id"] in team_ids], home, F, now):
            dec, why = "withdraw", "hopeless (local %s under %s of the bar) and the run to the foot is safe" % (
                CH._r(r), PK_HOPE_F)
        elif r < bar * PK_HOPE_F:
            why = "hopeless, no safe run: the pack forms and takes his charge"
    if prev in ("gather", "withdraw") and dec in ("gather", "withdraw") and dec != prev \
            and now - (s or {}).get("since", now) < PK_HOLD_S:
        dec, why = prev, "decision kept %d s" % PK_HOLD_S
    if dec == "withdraw":
        slot = _line(tac, us, home, f)
        G = home
    tid = min(F, key=lambda e: _d(_p(e), S))["id"]
    return _out(m, s, now, dec, why, G, slot, f, us, team, [e for e in us if e["id"] not in team_ids], forced,
                meet is not None and dec == "charge", r, bar, len(es), tid, gens, ctx, tac, [e["id"] for e in es])


INF = float("inf")


def _out(m, s, now, dec, why, G, slot, f, us, team, late, forced, meet, r, bar, nm, tid, gens, ctx, tac, es_ids):
    """Build the result, keep the state m["pk"] and log a decision change."""
    changed = s is None or s.get("dec") != dec
    since = now if changed else s.get("since", now)
    gen_pt = None
    for g in gens:
        h = ctx.home_of(g)
        pt = (G[0] - f[0] * PK_GEN_BEHIND_M, G[1] - f[1] * PK_GEN_BEHIND_M)
        if h is None or _d(h, pt) <= float(_val("twai_genradius", "GN2_RADIUS_M", 100.0)):
            gen_pt = pt
    m["pk"] = {"dec": dec, "since": since, "g": G, "t": now, "ids": [u["id"] for u in us], "said": (s or {}).get("said", -10 ** 9),
               "why": why}
    pk = {"dec": dec, "why": why, "g": G, "slot": slot, "face": (G[0] - f[0] * 100.0, G[1] - f[1] * 100.0), "ids": [u["id"] for u in us],
          "team": {u["id"] for u in team}, "late": {u["id"] for u in late}, "forced": forced, "meet": meet, "r": r, "bar": bar,
          "n": len(team), "m": nm, "tid": tid, "gen_pt": gen_pt, "es": es_ids, "changed": changed, "f": f, "say": None}
    if changed or (m["pk"]["why"] != (s or {}).get("why") and now - m["pk"]["said"] >= PK_SAY_S):
        m["pk"]["said"] = now
        if changed:
            pk["say"] = "pack %s %d of %d riders (local %s, T %s): %s" % (dec, len(team), len(us), CH._r(r), CH._r(bar), why)
    return pk
