"""twai_cavexit.py - CX1 (owner, game test 20261201_182202, last field battle): a losing rider gets out of the melee,
one exit point per exit, the CS1 ride-ahead point stays out of his spears and riders. Switch CX1_ON.

Owner: "Riders stay too long in melee against spears. Against swords, missiles or cavalry while they win, fine. But
when they lose they must get out, fast." "Riders often try to pull out of melee THROUGH units. Better take the fastest
way away from units, around them." "Riders were too close to my spears with the general and were destroyed."
Session: F5 held the losing A1.4 in the melee with E1.1 ("no back turned"), then SR1, GN1 and SPG1 each sent another
exit point within seconds; CS1 sent A1.4 and the general A1.1 ahead into reach of E1.1 and his spears.
Rules:
1. Losing exit (f5_out, hook in twai_cavcycle._cav after SR1, before "no back turned"): an F5 rider in melee that loses
   (losing(): SPG1's rider measure: H1 level 4+ (wavering), or 3+ men in 10 s and 1.5 times the losses of the enemies
   it touches; SPG1's H1 level 3 only while it loses more men than they do) gets an F5 out record (why "losing") to the exit point, over F5's "no back turned", unless an
   enemy rider it touches is faster (SPG1's ESC1 rule: it stays, logged once). It claims as CX1 (class
   emergency, twai_arbiter.OWNERS); a live SPG1f claim (SPG1's fall back of a losing rider) owns the rider and CX1
   defers. No F5 counter-charge out of a losing exit. Spears keep SP2's 5 s exit (no copy here); a winning rider
   keeps MCAV1, HC1 and the hammer cycle.
   F5T1 (twai_ridertable, owner A4b and A): against an as fast or faster enemy rider in contact the losing rider
   stays unless own free spears on our side are within CX1_CHARGE_M and no help wins together (then out toward
   them, ESC1's spear target); faster: today's rule.
2. One exit point (exit_to, used by F5 time/break outs, SR1, GN1, SPG1 and the losing exit): the first exit of a
   rider in contact fixes the point for the episode. The caller's own point is kept when its straight way passes no
   unit (own or enemy, CX1_PAD_M beyond half its width); else CX1_DIRS directions CX1_OUT_M long are sampled: a clear
   way first, then the most "away" (from the enemies in contact, enemy spears and riders within CX1_THREAT_M), then
   the farthest first block. The episode ends at the point, when no enemy is within CX1_CLEAR_M (after CX1_MIN_S), or
   after CX1_MAX_S. DG1 (twai_disengage) repeats the exit move every 2 s until the rider is free (unchanged there).
3. CS1 ride-ahead point (ahead_back, keep_ok): pulled back in 20 m steps, at most CX1_BACK_MAX_M behind the line
   front, while it lies within CX1_CHARGE_M of an enemy rider (visible or last seen by CS1) or inside the SR1 ring of
   free enemy spears; CS1b keeps no old point that is unsafe.
Memory tac._cx1. Never raises (an error: the caller's own point, one "CX1 error" line per battle).
Logs: "CX1: A1.4 exit to (x, z) for SR1 (SR1 way blocked by E1.9, clear way)", "CX1: A1.4 loses against E1.1 (lost 8
men in 10 s, they lost 2): out to (x, z)", "CX1: A1.4 loses against E1.5 but stays: E1.5 is faster (7.5 vs 7.0 m/s)",
"CX1: ride-ahead point of A1.4 held back to (x, z) (enemy rider E1.1 within 100 m)".
"""
from twai_unitq import away_axis   # P2b T16 M6
import math
import sys

CX1_ON = True             # owner 01.12. (new switches on); False = F5, SR1, GN1, SPG1 and CS1 exactly as before
CX1_OUT_M = 80.0          # as twai_cavcycle.F5_OUT_M (owner): a sampled exit point lies this far away
CX1_DIRS = 24             # chosen by us: directions sampled (15 deg apart)
CX1_PAD_M = 8.0           # chosen by us: a unit blocks a way passing closer than half its width plus this
CX1_UNIT_R = 15.0         # chosen by us: half width of a unit without a width
CX1_THREAT_M = 150.0      # as twai_cavcycle.F5_CAV_SEE_M: enemy spears and riders this close push the way off
CX1_REACHED_M = 15.0      # as twai_cavcycle.F5_REACHED_M: the episode ends this close to its point
CX1_CLEAR_M = 50.0        # owner brief "clear 40-60 m off": no enemy this close (minus half widths) ends the episode
CX1_MIN_S = 3             # ... but not before this long
CX1_MAX_S = 30            # as twai_disengage.CAP_S: an episode ends after this long
CX1_CHARGE_M = 100.0      # guessed (owner to confirm): his cavalry's charge distance for the CS1 ahead point
CX1_BACK_MAX_M = 200.0    # chosen by us: the ahead point goes at most this far behind the line front
CX1_STEP_M = 20.0         # as twai_cavsweep.ahead_point: pull back step
CX1_ESC_RATIO_ON = True   # owner 14.12.: a losing rider rides out of a rider melee only when ESC1's much faster rule holds
#                         (NR_FASTER, 1.4 x the fastest enemy rider in contact); False = the plain faster test as before
CX1_HELP_ON = True        # owner 01.12.2026: a losing rider stays while help is there or comes (own units in contact
#                           with its enemies, units sent to them, free units that reach them in time) and together
#                           they win; out only without such help
CX1_HELP_R = 1.2          # as twai_forecast.FC_GO_R: "together they win" = own power / enemy power at least this
CX1_HELP_S = 25.0         # as twai_forecast.FC_WINDOW_S: a helper counts when it arrives within this long
CX1_FREE_ON = True        # owner 01.12.2026: the CS1 ahead point keeps off his riders only while they are not bound in
#                           melee with one of ours (his spears: SR1's free spears already)
INF = float("inf")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d
from twai_unitq import err_mem as _err_mem   # P2b B err
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_cx1", now, lambda: {"tick": None, "ep": {}, "said": set(), "err": False})


def _err(tac, e):
    _err_mem(tac, tac.__dict__.get("_cx1") or {}, "CX1 error: %s: %s", e)


from twai_unitq import say_once_m as _say


def _half(u):
    try:
        w = float(u.get("width") or 0.0)
    except (TypeError, ValueError):
        w = 0.0
    return w / 2.0 if w > 0 else CX1_UNIT_R


from twai_unitq import role as _role


def _blockers(st, u):
    """Every other unit on the field (own and enemy, alive, no ship, enemies seen)."""
    out = []
    for o in st.get("units") or ():
        if o["id"] == u["id"] or (o.get("men") or 0) <= 0 or o.get("kind") == "ship":
            continue
        if o.get("side") != u.get("side") and o.get("visible") is False:
            continue
        out.append(o)
    return out


def first_block(p, to, blockers):
    """(distance along the way, unit) of the first unit the straight way p -> to passes through, else None."""
    L = _d(p, to)
    if L < 1e-6:
        return None
    dx, dz = (to[0] - p[0]) / L, (to[1] - p[1]) / L
    best = None
    for o in blockers:
        vx, vz = o["x"] - p[0], o["z"] - p[1]
        t = vx * dx + vz * dz
        r = _half(o) + CX1_PAD_M
        if t <= 0 or t > L + r:
            continue
        if abs(vx * dz - vz * dx) < r and (best is None or t < best[0]):
            best = (t, o)
    return best


def _away(tac, st, u, foes, near):
    """Unit vector away from the enemies in contact, enemy spears and riders within CX1_THREAT_M (or None)."""
    SPG, T = _mod("twai_spearguard"), _mod("twai_tactics")
    p, q = _p(u), [0.0, 0.0]
    ids = {e["id"] for e in near}
    for e in foes:
        d = _d(p, _p(e))
        if e.get("routing") or d < 1e-6:
            continue
        w = 0.0
        if e["id"] in ids:
            w = 1.0
        elif d <= CX1_THREAT_M:
            if SPG.spear_db(tac, e):
                w = 1.5
            elif T.is_cav(_role(tac, e)):
                w = 1.0
        if w:
            q[0] += w * (p[0] - e["x"]) / d
            q[1] += w * (p[1] - e["z"]) / d
    n = math.hypot(q[0], q[1])
    return (q[0] / n, q[1] / n) if n > 1e-6 else None


def _clamp(tac, to):
    try:
        to = tac.clamp_to_map(to)
    except Exception:  # noqa: BLE001
        pass
    return (float(to[0]), float(to[1]))


def sample(tac, st, u, foes, blockers=None):
    """(point, first block or None): the exit point of rule 2 (sampled directions)."""
    NR = _mod("twai_noretreat")
    p = _p(u)
    blockers = _blockers(st, u) if blockers is None else blockers
    a = _away(tac, st, u, foes, NR.touching(u, foes))
    if a is None:
        a = away_axis(tac)   # P2b T16 M6
    best = None
    for k in range(CX1_DIRS):
        ang = 2.0 * math.pi * k / CX1_DIRS
        d = (math.cos(ang), math.sin(ang))
        to = _clamp(tac, (p[0] + d[0] * CX1_OUT_M, p[1] + d[1] * CX1_OUT_M))
        hit = first_block(p, to, blockers)
        s = d[0] * a[0] + d[1] * a[1] - (1.0 if _d(p, to) < 0.5 * CX1_OUT_M else 0.0)   # the map edge
        key = (1, s, 0.0) if hit is None else (0, hit[0], s)   # a clear way first, then the farthest first block
        if best is None or key > best[0]:
            best = (key, to, hit)
    return best[1], best[2]


def _over(tac, st, u, foes, ep, now):
    if _d(_p(u), ep["to"]) <= CX1_REACHED_M or now - ep["t0"] > CX1_MAX_S:
        return True
    if now - ep["t0"] < CX1_MIN_S:
        return False
    return all(_d(_p(u), _p(e)) - _half(e) >= CX1_CLEAR_M for e in foes if not e.get("routing"))


def active(tac, uid, now=None):
    """The running exit episode of uid ({"to", "t0", "src"}) or None."""
    m = tac.__dict__.get("_cx1") or {}
    return (m.get("ep") or {}).get(uid)


def exit_to(tac, st, u, foes, default, now, src):
    """Rule 2: the one exit point of rider u (its running episode, else a new one while it touches an enemy), else
    default. default None: always the sampled point. Never raises."""
    if not CX1_ON or u is None:
        return default
    try:
        m = _mem(tac, now)
        uid = u["id"]
        ep = m["ep"].get(uid)
        if ep is not None and _over(tac, st, u, foes, ep, now):
            m["ep"].pop(uid, None)
            ep = None
            _mod("twai_ladder").note(tac, uid, "CX1", "exit", now - 1)   # LAD1: the exit episode ended (record only)
        if ep is not None:
            return ep["to"]
        if not _mod("twai_noretreat").touching(u, foes):
            return default
        bl = _blockers(st, u)
        x7 = _mod("twai_exitpoint").rider(tac, st, u, foes, default, now, src, bl)   # ARB7c live: the shared point
        hit = first_block(_p(u), default, bl) if default is not None and x7 is None else None
        if x7 is not None:
            to, why, hit = x7
        elif default is not None and hit is None:
            to, why = (float(default[0]), float(default[1])), "%s way clear" % src
        else:
            to, h2 = sample(tac, st, u, foes, bl)
            why = ("%s way blocked by %s, " % (src, hit[1]["id"]) if hit else "") + (
                "clear way" if h2 is None else "least blocked way, %s at %.0f m" % (h2[1]["id"], h2[0]))
        m["ep"][uid] = {"to": to, "t0": now, "src": src}
        _mod("twai_ladder").note(tac, uid, "CX1", "exit", now + CX1_MAX_S)   # LAD1: plan-time R row (record only)
        if default is None or hit is not None:   # an adopted caller point (clear way) is no new line
            tac.log("CX1: %s exit to (%.0f, %.0f) for %s (%s)" % (uid, to[0], to[1], src, why))
        return to
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return default


def losing(tac, u, near, now):
    """SPG1's rider measure (twai_spearsongen): H1 level SR1_WAVER_LEVEL+ (wavering), or SPG1_LOSE_MEN+ men lost in
    10 s and SPG1_LOSE_RATIO times the losses of the enemies it touches; SPG1's H1 level SPG1_LOSE_LEVEL counts only
    while it loses more men than they do (a hammer that out-kills its enemy is no loser)."""
    SPG = _mod("twai_spearsongen")
    lv = SPG._level(tac, u["id"]) or 0
    if lv >= getattr(_mod("twai_spearring"), "SR1_WAVER_LEVEL", 4):
        return True
    try:
        mine = tac.losses(u["id"], now, 10)
        theirs = sum(tac.losses(e["id"], now, 10) for e in near)
    except Exception:  # noqa: BLE001
        return False
    if mine >= SPG.SPG1_LOSE_MEN and mine >= SPG.SPG1_LOSE_RATIO * max(theirs, 1):
        return True
    return lv >= SPG.SPG1_LOSE_LEVEL and mine > theirs


def helped(tac, st, u, near, foes, own, now):
    """CX1_HELP_ON: (ratio, helper ids) when help is there or comes and together they win (ratio >= CX1_HELP_R), else
    None. Own side: u, own units in contact with an enemy of near, own units whose last group attacks one of near,
    free own units (twai_forecast._free_own) that reach the nearest enemy within CX1_HELP_S. Enemy side: near."""
    if not CX1_HELP_ON:
        return None
    FC, NR = _mod("twai_forecast"), _mod("twai_noretreat")
    ids = {e["id"] for e in near}
    x = min(near, key=lambda e: _d(_p(u), _p(e)))
    live = [m for m in own if m["id"] != u["id"] and not m.get("routing") and (m.get("men") or 0) > 0]
    sent = {m for grp in (getattr(tac, "last_groups", None) or []) if grp.get("target") in ids
            for m in (grp.get("units") or ())}
    free = {m["id"] for m in FC._free_own(tac, st, u, foes, own, x)}
    help_ = []
    for m in live:
        if NR.touching(m, near):
            help_.append(m)
        elif m["id"] in sent or m["id"] in free:
            t = FC.eta(tac, m, x, foes)
            if t is not None and t <= CX1_HELP_S:
                help_.append(m)
    if not help_:
        return None
    r = FC.power(tac, [u] + help_) / max(1e-6, FC.power(tac, near))
    return (r, [m["id"] for m in help_]) if r >= CX1_HELP_R else None


def slow_exit(tac, u, near, su):
    """Owner 14.12. (test 20261214_005304, A1.10 7.5 vs 6.5 m/s caught on its way out): the enemy riders in contact
    that a ride out cannot escape, [] when it may leave. ESC1 says a rider in contact escapes only when much faster
    (twai_noretreat.much_faster, NR_FASTER); CX1 uses the same test. Unknown speed or switch off: []. Never raises."""
    try:
        if not CX1_ESC_RATIO_ON or not su:
            return []
        NR, T = _mod("twai_noretreat"), _mod("twai_tactics")
        cav = [e for e in near if T.is_cav(_role(tac, e))]
        if not cav or any(NR.speed(tac, e) is None for e in cav):
            return []
        return [] if NR.much_faster(tac, u, cav)[0] else cav
    except Exception:  # noqa: BLE001
        return []


def is_losing_out(o):
    """twai_cavcycle hook: True for F5's out record of a losing exit (src CX1, no counter-charge)."""
    return bool(CX1_ON and o and o.get("why") == "losing")


def f5_out(tac, st, u, near, foes, own, now):
    """Rule 1 (twai_cavcycle._cav, rider in contact): an F5 out record (why "losing") or None. Never raises."""
    if not CX1_ON or not near:
        return None
    try:
        uid = u["id"]
        if not losing(tac, u, near, now):
            return None
        if _mod("twai_cs1commit").holds(tac, uid, now):   # CS1 fix k: a held commitment or the pack ends all out together
            return None
        c = _mod("twai_arbclaim").claim_of(tac, uid, now) or {}
        if c.get("src") == "SPG1f":   # SPG1's fall back owns a losing rider (it takes the same exit point)
            return None
        m = _mem(tac, now)
        NR, T = _mod("twai_noretreat"), _mod("twai_tactics")
        su = NR.speed(tac, u) or 0.0
        rr = _mod("twai_ridertable").rider_rule(tac, st, u, near, foes, own, now)   # F5T1: owner A4b and A
        if rr[0] == "stay":   # an as fast or faster rider in contact, no own spears near or help that wins
            _say(tac, m, (uid, "stay", rr[2], now // 30), "CX1: %s loses against %s but stays: %s" % (
                uid, rr[2], rr[1]))
            return None
        fast = [e for e in near if rr[0] == "old" and T.is_cav(_role(tac, e)) and (NR.speed(tac, e) or 0.0) > su]
        if not fast and rr[0] == "old":
            fast = slow_exit(tac, u, near, su)   # owner 14.12.: below ESC1's 1.4 rule it cannot outrun, no ride out
        if fast:   # SPG1's rule (ESC1): no back turned to a faster rider in contact
            _say(tac, m, (uid, "stay", fast[0]["id"], now // 30), "CX1: %s loses against %s but stays: %s is faster "
                 "(%.1f vs %.1f m/s)" % (uid, fast[0]["id"], fast[0]["id"], NR.speed(tac, fast[0]) or 0.0, su))
            return None
        wav = (_mod("twai_spearsongen")._level(tac, uid) or 0) >= getattr(_mod("twai_spearring"), "SR1_WAVER_LEVEL", 4)
        hp = None if wav or rr[0] == "out" else helped(tac, st, u, near, foes, own, now)   # F5T1 out: help judged
        if hp is not None:   # owner 01.12.: help is there or comes and together they win: stays
            _say(tac, m, (uid, "help", tuple(hp[1]), now // 30), "CX1: %s loses against %s but stays: help %s, "
                 "together ratio %.1f" % (uid, ", ".join(e["id"] for e in near), "+".join(hp[1]), hp[0]))
            return None
        RX, ids = _mod("twai_riderexit"), [e["id"] for e in near]   # RX1 (owner 02.12.): a losing rider, melee
        rx = RX.f5_exit(tac, st, u, foes, near, _mod("twai_strikecycle").out_point(   # cavalry too, after a hammer:
            tac, uid, RX.RX1_OUT_M, _p(u), foes, ids)) if RX.RX1_ON and rr[0] != "out" else None   # way in, or free
        rx = (rr[3], "") if rr[0] == "out" else rx   # F5T1 (owner A2b): own spears near: ESC1's spear target
        to = exit_to(tac, st, u, foes, rx[0] if rx else None, now, "CX1")
        if to is None:   # exit_to failed (logged): F5 as before
            return None
        ep = m["ep"].get(uid) or {}
        try:
            mine, theirs = tac.losses(uid, now, 10), sum(tac.losses(e["id"], now, 10) for e in near)
        except Exception:  # noqa: BLE001
            mine, theirs = "?", "?"
        _say(tac, m, (uid, "lose", ep.get("t0")), "CX1: %s loses against %s (lost %s men in 10 s, they lost %s): out "
             "to (%.0f, %.0f)" % (uid, ", ".join(e["id"] for e in near), mine, theirs, to[0], to[1]))
        face = (sum(e["x"] for e in near) / len(near), sum(e["z"] for e in near) / len(near))
        _mod("twai_cavbreak").note_exit(tac, uid, ids, now)   # BK2: no straight re-charge after the exit
        return {"why": "losing", "to": (to[0], to[1]), "face": face, "t0": now}
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- 3. CS1 ride-ahead point
def cs1_riders(ctx, m):
    """Enemy rider places for the CS1 ahead test: visible ones and those CS1 saw last (alive, not routing)."""
    CH = _mod("twai_cavhold")
    out = [(e["id"], _p(e)) for e in ctx.fight if CH.rider(ctx.tac, e)]
    seen = {i for i, _q in out}
    for k, v in (m.get("seen") or {}).items():
        e = ctx.by.get(k)
        if k not in seen and e is not None and (e.get("men") or 0) > 0 and not e.get("routing"):
            out.append((k, (float(v[0]), float(v[1]))))
    return out


def unsafe(tac, st, p, riders):
    """Why point p is no stand-off point (text), or None. CX1_FREE_ON: a rider bound in melee with one of ours
    (twai_flankrule.bound) is no threat to keep off (owner 01.12.)."""
    by = st.get("by_id") or {}
    FL = _mod("twai_flankrule") if CX1_FREE_ON else None
    for rid, q in riders:
        if FL is not None and by.get(rid) is not None and FL.bound(st, by[rid], None):
            continue
        if _d(p, q) < CX1_CHARGE_M:
            return "enemy rider %s within %.0f m" % (rid, CX1_CHARGE_M)
    SR = _mod("twai_spearring")
    if SR.SR1_ON:
        s = SR.ring(tac, st, p)
        if s is not None:
            return "free spears %s within %.0f m" % (s["id"], SR.SR1_RING_M)
    return None


def ahead_back(ctx, m, u, pt, a):
    """twai_cavsweep.ahead_point hook: (a, point) pulled back while the point is unsafe. Never raises."""
    p = pt(a)
    if not CX1_ON:
        return a, p
    try:
        riders = cs1_riders(ctx, m)
        why = first = unsafe(ctx.tac, ctx.st, p, riders)
        while why and a > -CX1_BACK_MAX_M:
            a = max(-CX1_BACK_MAX_M, a - CX1_STEP_M)
            p = pt(a)
            why = unsafe(ctx.tac, ctx.st, p, riders)
        if first:
            mm = _mem(ctx.tac, ctx.now)
            _say(ctx.tac, mm, (u["id"], "ahead", round(p[0] / 50.0), round(p[1] / 50.0)), "CX1: ride-ahead point of %s "
                 "held back to (%.0f, %.0f) (%s)" % (u["id"], p[0], p[1], first))
        return a, p
    except Exception as e:  # noqa: BLE001
        _err(ctx.tac, e)
        return a, p


def keep_ok(ctx, m, p):
    """twai_cavsweep._keep_ahead hook: False when the old ahead point is unsafe now. Never raises."""
    if not CX1_ON:
        return True
    try:
        return unsafe(ctx.tac, ctx.st, p, cs1_riders(ctx, m)) is None
    except Exception as e:  # noqa: BLE001
        _err(ctx.tac, e)
        return True
