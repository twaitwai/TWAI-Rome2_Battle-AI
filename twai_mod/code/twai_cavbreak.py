"""twai_cavbreak.py - BK1 (owner report 23.11., game test 20261123_014110 battle 3): a rider leaves a melee with enemy
riders only when much faster, relieved or hopeless; no straight re-charge after a break off.

Why: B3 GL1230 "F5: A1.5 stays in the melee: enemy cavalry E1.6 is 19 m away (no back turned)" and in the same second
GL1233 "CH1: A1.5 breaks off from E1.6 (local 0.25)". CH1 R3 overrode F5 with no speed check. A1.5 (Greek javelin
cavalry, 7.0 to 7.5 m/s) ran from E1.6 and E1.1 (6.5) and was hit on the run (DG1 repeats 13 m from them); after
"break off over" the hammer's "confronts chaser E1.6" sent it straight back in. 75 to 31 men, routed. A1.4 the same.

Rules (all inside twai_cavhold._unit; CH1 is the last field group writer, so hammer, F5 counters and HC1 are seen):
1. keep (R3 hook, right before CH1's break off), the owner's NR1 rule "never leave a melee unless relieved or much
   faster": CH1 may break a rider off only when (a) its json speed_run is at least twai_noretreat.NR_FASTER times that
   of every enemy rider of the melee (in contact or free within CH1_NEAR_M 40 m; an unknown speed is no "much faster",
   as NR1), or (b) every enemy rider in contact has an own reliever (twai_noretreat.relievers, NR1 relief), or (c) the
   hold is hopeless: under BK1_HOPE_MEN of its starting men or H1 level BK1_HOPE_LEVEL or worse; then it breaks off to
   the F5 early out point (twai_cavcycle.spear_point: behind the nearest free own spears). Otherwise it keeps fighting,
   its group stays (F5 "no back turned"). Log "BK1: <unit> keeps fighting <E> (rider within <d> m, not 1.4 x faster)".
2. caught (CH1's running break off): an enemy rider at least BK1_FASTER as fast within BK1_CATCH_M (TP1's turn gap,
   twai_turnchaser.TP1_TURN_M) behind the run ends the break off; "CH1 <id> turns" attacks the closest such rider.
   Log "BK1: <unit> turns on <E> (as fast rider <d> m behind)".
3. lock (before CH1's out of melee branches): for BK1_NO_S after the break off is over, an attack of that rider on an
   enemy rider it broke off from (any group CH1 judges: hammer "confronts chaser", F5 counter, HC1) becomes a CH1 wait
   behind the nearest own spear without engage reflex, unless the local ratio (twai_cavhold.Ctx.local, CH1b) is now at
   least CH1_LOCAL_R. In contact again: rules 1 and R3 judge. Log "BK1: <unit> no re-charge into <E> for 15 s".
Switch BK1_ON (False: CH1 exactly as before). State tac._bk1. Never raises ("BK1 error: ..."). No import of
twai_tactics (twai_noretreat, twai_cavcycle and twai_turnchaser only inside functions).
BK2 (game test 07.12., battle C, A1.10): rule 3 also after a losing exit. CX1's losing out (twai_cavexit.f5_out) and
SPG1's losing rider fall back (twai_spearsongen) call note_exit; the lock starts when the exit is over (no F5 losing
out record and no SPG1 fall back left) and then works as rule 3 (BK1_NO_S, CH1_LOCAL_R, spear wait). Before BK2 the
hammer's "confronts chaser E1.10" sent the wavering rider straight back in the moment SPG1's 30 s fall back ended.
Switch BK2_ON (False: only CH1 break offs lock). Log "BK2: <unit> no re-charge into <E> for 15 s after its losing exit".
"""
import math
import sys

import twai_cavhold as CH
import twai_linekeep as LK

BK1_ON = True           # owner 23.11.: new switches on; False = CH1 R3 and the hammer re-charge exactly as before
BK1_FASTER = 1.0        # owner report: an enemy rider "as fast or faster" (speed_run ratio) catches a running rider
BK1_CATCH_M = 20.0      # coordinator: TP1's turn gap (read from twai_turnchaser.TP1_TURN_M when loaded)
BK1_HOPE_MEN = 0.35     # guessed: a rider under this share of its starting men holds hopeless (runs to own spears)
BK1_HOPE_LEVEL = 5      # guessed: H1 combat state 5 "broken" (twai_combatstate.LABELS) or worse holds hopeless
BK1_NO_S = 15           # guessed (owner brief): no re-charge into the broken off melee this long after the break off
BK1_FAST_DEF = 1.4      # fallback only when twai_noretreat cannot be loaded (the owner value is NR_FASTER there)
BK2_ON = True           # game test 07.12.: the rule 3 lock also after a losing exit (CX1, SPG1); False = CH1 only


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac, now):
    m = tac.__dict__.get("_bk1")
    if m is None or (m.get("tick") is not None and now is not None and now < m["tick"]):
        m = tac.__dict__["_bk1"] = {"u": {}, "said": {}, "tick": None}
    m["tick"] = now
    return m


def _say(tac, m, uid, key, text):
    if m["said"].get(uid) == key:
        return
    m["said"][uid] = key
    try:
        tac.log(text)
    except Exception:  # noqa
        pass


def hopeless(tac, u):
    """Why text when the hold of rider u is hopeless (men share, H1 level), else None."""
    m0 = (getattr(tac, "init_men", None) or {}).get(u["id"]) or u.get("men") or 1
    if (u.get("men") or 0) < BK1_HOPE_MEN * m0:
        return "%d/%d men" % (u.get("men") or 0, m0)
    f = getattr(getattr(tac, "h1", None), "level", None)
    try:
        lv = f(u["id"]) if f else None
    except Exception:  # noqa
        lv = None
    if lv is not None and lv >= BK1_HOPE_LEVEL:
        return "H1 level %d" % lv
    return None


def _nr_faster():
    try:
        return float(_mod("twai_noretreat").NR_FASTER)
    except Exception:  # noqa
        return BK1_FAST_DEF


def _catch_m():
    try:
        return float(_mod("twai_turnchaser").TP1_TURN_M)
    except Exception:  # noqa
        return BK1_CATCH_M


def _relieved(ctx, u, es):
    """NR1 relief: every enemy rider in contact with u has its own reliever (twai_noretreat.relievers)."""
    near = [e for e in es if CH._touch(u, [e])]
    if not near:
        return None
    try:
        NR = _mod("twai_noretreat")
        return NR.relievers(NR._mem(ctx.tac), ctx.own, u, near, ctx.now, {}, ctx.fight, set())
    except Exception:  # noqa
        return None


def check(ctx, u, es, rec):
    """R3 hook. "keep" (no break off, the group stays), (point, spear unit) for a hopeless hold (F5 early out) or None
    (CH1 breaks off as before: much faster or relieved). Never raises (None)."""
    try:
        tac, uid = ctx.tac, u["id"]
        m = _mem(tac, ctx.now)
        m["u"][uid] = {"on": True, "es": [e["id"] for e in es], "end": None}   # a break off follows unless "keep"
        NR, k = _mod("twai_noretreat"), _nr_faster()
        own = NR.speed(tac, u)
        slow = [e for e in es if not (own and NR.speed(tac, e) and own >= k * NR.speed(tac, e))]
        if not slow:
            return None   # (a) much faster than every enemy rider of the melee
        rl = _relieved(ctx, u, es)
        if rl:
            _say(tac, m, uid, ("relief", tuple(rl)), "BK1: %s may break off (relieved by %s)" % (uid, ", ".join(rl)))
            return None   # (b) NR1 relief
        e = min(slow, key=lambda f: (_d(_p(f), _p(u)), f["id"]))
        why = hopeless(tac, u)
        if why is None:
            m["u"].pop(uid, None)
            _say(tac, m, uid, ("keep", e["id"]), "BK1: %s keeps fighting %s (rider within %d m, not %s x faster)" % (
                uid, e["id"], round(_d(_p(u), _p(e))), k))
            LK.note(tac, uid, "BK1: keeps fighting %s (not much faster)" % e["id"])
            return "keep"
        pt, sid = _mod("twai_cavcycle").spear_point(tac, ctx.st, u, e, ctx.fight)
        s = ctx.by.get(sid) if sid else None
        if pt is None:
            return None
        _say(tac, m, uid, ("hope", e["id"]), "BK1: %s hold hopeless (%s): runs to own spears %s" % (
            uid, why, sid or "the line"))
        return (float(pt[0]), float(pt[1])), s
    except Exception as ex:  # noqa: BLE001
        LK.err(ctx.tac, "BK1", ex)
        return None


def caught(ctx, u, rec):
    """Break off hook (running break off): True when an enemy rider at least BK1_FASTER as fast is within BK1_CATCH_M
    behind the run (no_recharge gives the turn in the same tick). Never raises (False)."""
    try:
        tac, uid = ctx.tac, u["id"]
        pt, here, own = rec.get("pt"), _p(u), CH._speed(tac, u)
        if pt is None:
            return False
        way, gap = (pt[0] - here[0], pt[1] - here[1]), _catch_m()
        cs = [e for e in ctx.fight if CH.rider(tac, e) and _d(_p(e), here) <= gap
              and CH._speed(tac, e) >= BK1_FASTER * own
              and way[0] * (e["x"] - here[0]) + way[1] * (e["z"] - here[1]) < 0]
        if not cs:
            return False
        e = min(cs, key=lambda f: (_d(_p(f), here), f["id"]))
        m = _mem(tac, ctx.now)
        m["u"][uid] = {"turn": e["id"]}
        _say(tac, m, uid, ("turn", e["id"], rec.get("t0")), "BK1: %s turns on %s (as fast rider %d m behind)" % (
            uid, e["id"], round(_d(_p(e), here))))
        return True
    except Exception as ex:  # noqa: BLE001
        LK.err(ctx.tac, "BK1", ex)
        return False


def note_exit(tac, uid, es, now):
    """BK2 hook (CX1 losing out, SPG1 fall back): rider uid leaves its melee with the enemies es (ids) because it
    loses; the rule 3 lock follows once the exit is over. Never raises."""
    if not (BK1_ON and BK2_ON):
        return
    try:
        m = _mem(tac, now)
        b = m["u"].get(uid) or {}
        ids = set(es) | (set(b.get("es") or ()) if b.get("exit") and b.get("on") else set())
        m["u"][uid] = {"on": True, "es": sorted(ids), "end": None, "exit": True}
    except Exception as ex:  # noqa: BLE001
        LK.err(tac, "BK1", ex)


def _exiting(tac, uid):
    """BK2: the losing exit of uid still runs (F5's losing out record or SPG1's fall back)."""
    o = ((tac.__dict__.get("_f5") or {}).get("out") or {}).get(uid)
    if o and o.get("why") == "losing":
        return True
    return uid in ((tac.__dict__.get("_spg1") or {}).get("fall") or {})


def no_recharge(ctx, u, g, rec, near):
    """Lock hook (after CH1's break off block, before its out of melee branches): a CH1 wait group instead of an
    attack on an enemy rider it broke off from within BK1_NO_S after the break off, else None. Never raises (None)."""
    try:
        tac, uid, now = ctx.tac, u["id"], ctx.now
        m = _mem(tac, now)
        b = m["u"].get(uid)
        if b is None or rec.get("st") == "brk":
            return None
        if b.get("turn"):   # caught on the run: turn on the pursuer
            m["u"].pop(uid, None)
            LK.note(tac, uid, "BK1: turns on %s (caught on the run)" % b["turn"])
            return {"name": "CH1 %s turns" % uid, "units": [uid], "task": "attack", "target": b["turn"], "run": True,
                    "on_target_lost": "nearest", "cycle": False}
        if b.get("on") and b.get("exit") and _exiting(tac, uid):
            return None   # BK2: the losing exit still runs (F5 or SPG1 lead the rider)
        if b.get("on"):
            b.update(on=False, end=now)   # the break off is over this tick
        if now - b["end"] > BK1_NO_S:
            m["u"].pop(uid, None)
            return None
        if near or (g or {}).get("task") != "attack" or g.get("target") not in b["es"]:
            return None
        t = ctx.by.get(g.get("target"))
        if t is None or t.get("routing") or (t.get("men") or 0) <= 0:
            return None
        if ctx.local(u, _p(t), t) >= CH.CH1_LOCAL_R:
            return None
        pt, s = CH.spear_at(ctx, u, rec)
        rec["sp"] = s["id"] if s else None
        new = CH._group(ctx, u, pt, False)
        new.pop("engage_within_m", None)   # no engage reflex: that would be the re-charge
        _say(tac, m, uid, ("lock", t["id"], b["end"]), "%s: %s no re-charge into %s for %d s%s" % (
            "BK2" if b.get("exit") else "BK1", uid, t["id"], BK1_NO_S, " after its losing exit" if b.get("exit") else ""))
        LK.note(tac, uid, "BK1: no re-charge into %s (waits behind %s)" % (t["id"], rec["sp"] or "the line"))
        return new
    except Exception as ex:  # noqa: BLE001
        LK.err(ctx.tac, "BK1", ex)
        return None
