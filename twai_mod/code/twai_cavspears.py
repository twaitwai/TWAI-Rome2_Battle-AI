"""twai_cavspears.py - free spear foot supports the rider fight (CS1 fix 16.12. i, owner; switch CS1_SPEARS_ON).

Owner: "when spears are free and can get there in time, they shall support the cavalry when the cavalry ratio falls below 1.5, or
when the enemy has spears near that would turn the rider fight in his favour."

Who calls: twai_gencover.groups (the foot help of CMD3), one line. The riders themselves stay with twai_cavsweep and the pack.
Scene: the rider melee (own riders in contact with his riders), else the gathering or charging pack (tac._cs1["pk"], twai_cspack).
P = the middle of the fighting riders, or the gather point. Counted: own and his riders within SPEARS_AREA_M of P (the pack: its
members against his riders that are free), twai_cavhold Ctx.value, the stats ratio of the sweep.
Need: that ratio under SPEARS_R (kept until SPEARS_R + SPEARS_HYST), or free spear foot of his that reaches P within the window
and would push it under that bar (its strength added to his riders).
Helpers: own spear foot, alive, not in contact, not used by another writer this tick, lendable (CMD5: no hoplite, pike or phalanx
block, not the last reserve, not line 1 with an enemy in front), may_side (LC2), and in time: march time (twai_forecast.eta) up to
SPEARS_TIME_S plus the time his riders need to P, at most twai_cmdreach.REACH_ZERO_S. First one spear per spear unit of his that
comes near (it takes that unit on), then the nearest until the ratio with them reaches SPEARS_R, at most SPEARS_MAX.
Orders: against his spears and against a rider of his that is in the melee an attack; else a march to P (a gathering pack:
SPEARS_BEHIND_M behind its line, so the riders keep their front). A helper stays while the scene lives (no flip).
Fix k (owner 16.12.): the helper is noted and claimed (ARB1 src CS1sp, class task, SPEARS_HOLD_S: LF2, SP3b, ESC1 and the shape
writers yield, emergencies and exits do not); in a rider melee or foot scene up to SPEARS_MAX come whatever the paper ratio; scene
"foot" = his riders in melee with own foot or the own general (or within SPEARS_FOOT_M of them), no own rider needed; a spear unit
near the scene that is not taken logs its reason once ("CS1 spears: A1.x stays (...)"). Spears never chase a rider that rides off:
SW1 (twai_spearwait) turns an attack on a free rider into a halt.
Field and village alike (the gates of CMD3). Never raises into the caller (the caller catches).
"""
import math

from twai_unitq import dist_xz as _d
from twai_unitq import mod_or_none as _mod

CS1_SPEARS_ON = True
SPEARS_R = 1.5            # owner 16.12.
SPEARS_HYST = 0.2         # chosen: the support ends only above SPEARS_R + this
SPEARS_AREA_M = 150.0     # chosen: riders this near to the middle of the melee fight in it
SPEARS_TIME_S = 60.0      # chosen: in time = within this after the riders meet (the rider fights of 15.12. lasted 75 to 180 s)
SPEARS_MAX = 3            # chosen: at most this many spear units leave for one rider fight
SPEARS_BEHIND_M = 40.0    # chosen (as CH1's wait point behind a spear): the spears stand this far behind the gather line
SPEARS_STALE_S = 4        # a scene not seen for this long is over
SPEARS_HOLD_S = 5         # CS1 fix k: claim time of a helper, refreshed every step (class task: LF2, SP3b, ALN1, ML1, ESC1 yield)
SPEARS_FOOT_M = 60.0      # CS1 fix k (owner 16.12.): his rider this near to own foot or the own general is a foot scene
SPEARS_FOOT_S = 15.0      # CS1 fix k: in a foot scene only spears that are there within this long come (no march across the field)
SPEARS_SAY_M = 300.0      # CS1 fix k: a spear unit this near to the scene that is not taken gets one refusal line
SPEARS_SAY_S = 20         # CS1 fix k: the same unit says a changed refusal at most this often
NAME = "Help riders CS1 %s"


def _pt(x, z):
    return {"x": x, "z": z}


def _mem(tac, now):
    m = tac.__dict__.get("_cs1sp")
    if not isinstance(m, dict) or now < m["t"] or now - m["t"] > SPEARS_STALE_S:
        m = tac.__dict__["_cs1sp"] = {"t": now, "ids": {}, "on": False, "sig": None}
    return m


def _foot_scene(ctx, his):
    """CS1 fix k (owner 16.12.: after his general fell the riders were scattered, nobody of ours touched them): his riders in
    melee with own foot or the own general, or within SPEARS_FOOT_M of them, are a scene without own riders. None or
    (P, [], his riders, "foot", None)."""
    tac = ctx.tac
    base = list(ctx.own_nc) + [u for u in ctx.own if tac.is_general(u) and u not in ctx.own_nc]
    base = [u for u in base if (u.get("men") or 0) > 0 and not u.get("routing")]
    es = [e for e in his if not e.get("routing") and any(_d(e, u) <= SPEARS_FOOT_M for u in base)]
    if not es:
        return None
    P = _pt(sum(e["x"] for e in es) / len(es), sum(e["z"] for e in es) / len(es))
    return P, [], es, "foot", None


def scene(ctx, now):
    """(P, own riders, his riders, "melee" | "gather" | "charge" | "foot", line direction) or None."""
    tac = ctx.tac
    CH = _mod("twai_cavhold")
    his = [e for e in ctx.fight if CH.rider(tac, e)]
    hot = [u for u in ctx.riders if any(CH.rider(tac, e) for e in CH._touch(u, ctx.fight))]
    if hot:
        P = _pt(sum(u["x"] for u in hot) / len(hot), sum(u["z"] for u in hot) / len(hot))
        es = [e for e in his if _d(e, P) <= SPEARS_AREA_M]
        return (P, [u for u in ctx.riders if _d(u, P) <= SPEARS_AREA_M], es, "melee", None) if es else None
    pk = (tac.__dict__.get("_cs1") or {}).get("pk")
    if isinstance(pk, dict) and 0 <= now - pk.get("t", -99) <= SPEARS_STALE_S and ctx.free:
        own = [u for u in ctx.riders if u["id"] in pk["ids"]]
        if own and pk["dec"] != "withdraw":
            if pk["dec"] == "charge":
                P = _pt(sum(u["x"] for u in own) / len(own), sum(u["z"] for u in own) / len(own))
            else:
                P = _pt(*pk["g"])
            c = _pt(sum(e["x"] for e in ctx.free) / len(ctx.free), sum(e["z"] for e in ctx.free) / len(ctx.free))
            L = math.hypot(P["x"] - c["x"], P["z"] - c["z"])
            f = ((P["x"] - c["x"]) / L, (P["z"] - c["z"]) / L) if L > 1.0 else (0.0, 0.0)   # from him to us
            return P, own, list(ctx.free), pk["dec"], f
    return _foot_scene(ctx, his)


def _refuse(tac, u, why, now):
    """CS1 fix k: one log line per spear unit near the scene that is not taken, again only when the reason changes."""
    try:
        sd = tac.__dict__.setdefault("_cs1sp_said", {})
        old = sd.get(u["id"])
        if old is not None and (old[0] == why or now - old[1] < SPEARS_SAY_S):
            return
        if len(sd) > 200:
            sd.clear()
        sd[u["id"]] = (why, now)
        tac.log("CS1 spears: %s stays (%s)" % (u["id"], why))
    except Exception:  # noqa: BLE001
        pass


def _claim(tac, uid, g, why, now):
    """CS1 fix k: the helper group is noted for the ARB5b resolver and claimed (class task, SPEARS_HOLD_S, refreshed every
    step): LF2, SP3b, ALN1, ML1 and ESC1 do not take it, an emergency (GE1/GE3) or an exit still does."""
    try:
        _mod("twai_arb5b").note(tac, uid, "CS1sp", g, now)
        _mod("twai_arbclaim").write(tac, uid, "CS1sp", why, now, now + SPEARS_HOLD_S)
    except Exception:  # noqa: BLE001
        pass


def _may(tac, uid, now):
    try:
        ACL = _mod("twai_arbclaim")
        return not getattr(ACL, "ARB1_ON", False) or ACL.may_take(tac, uid, "CS1sp", now)
    except Exception:  # noqa: BLE001
        return True


def groups(tac, st, foes, used, now):
    """The spear groups of this tick (adds their units to used)."""
    if not CS1_SPEARS_ON:
        return []
    CH, LK, FC, NR = _mod("twai_cavhold"), _mod("twai_linekeep"), _mod("twai_forecast"), _mod("twai_noretreat")
    HP, SR, RC, STR = _mod("twai_cmdhelp"), _mod("twai_spearring"), _mod("twai_cmdreach"), _mod("twai_strength")
    m = _mem(tac, now)
    ctx = CH.Ctx(tac, st)
    sc = scene(ctx, now)
    if sc is None:
        return []   # m["t"] stays: the memory goes after SPEARS_STALE_S
    m["t"] = now
    P, own, es, kind, f = sc
    come = 0.0 if kind in ("melee", "foot") else min([x for x in (FC.eta(tac, e, P, []) for e in es) if x is not None] or [0.0])
    window = min(float(RC.REACH_ZERO_S), SPEARS_FOOT_S if kind == "foot" else SPEARS_TIME_S + come)
    r = ctx.value(own, es) if own else 0.0
    near = []   # his free spears that can reach the rider fight
    for s in SR.free_spears(tac, st):
        t = FC.eta(tac, s, P, [])
        if t is not None and t <= window and (s.get("moving") or _d(s, P) <= SPEARS_AREA_M):
            near.append((t, s))
    near = [s for _t, s in sorted(near, key=lambda x: (x[0], x[1]["id"]))]
    val = lambda us: sum(STR.unit_value(tac, x) for x in us)   # noqa: E731
    his_v, lim = max(1e-6, val(es)), SPEARS_R + (SPEARS_HYST if m["on"] else 0.0)
    r2 = ctx.value(own, es + near) if own and near else r   # with his spears (matchup against riders included)
    if near and r2 >= lim:
        near = []   # they come, but the rider fight stays clearly ours even with them
    m["on"] = r < lim or bool(near)
    if not m["on"]:
        m["ids"], m["sig"] = {}, None
        return []
    board, cm, cands = getattr(tac, "board", None) or {}, tac.__dict__.get("_cmd5"), []
    nearby = {}   # CS1 fix k: spear units near the scene that are not taken, with the reason
    for u in tac.own(st):
        if (u.get("men") or 0) <= 0 or u.get("routing") or tac.is_general(u) or not LK.foot(tac, u) \
                or not LK.spear_type(tac, u) or LK.is_pike(tac, u):
            continue
        close = _d(u, P) <= SPEARS_SAY_M
        if u["id"] in used:
            if close:
                nearby[u["id"]] = (u, "used by another writer this tick")
            continue
        if NR.touching(u, foes):
            if close:
                nearby[u["id"]] = (u, "in contact")
            continue
        t = FC.eta(tac, u, P, [])
        if u["id"] not in m["ids"]:
            if cm is not None and HP.CMD5A_ON and HP.lendable(tac, st, u, board, cm, now):
                if close:
                    nearby[u["id"]] = (u, "not lendable (CMD5: line, block or last reserve)")
                continue
            if not LK.may_side(tac, st, u, min(es, key=lambda e: _d(u, e))):
                if close:
                    nearby[u["id"]] = (u, "may_side refuses (LC2)")
                continue
            if t is None or t > window:
                if close:
                    nearby[u["id"]] = (u, "too late (%s s, window %.0f s)" % ("?" if t is None else "%.0f" % t, window))
                continue
        if not _may(tac, u["id"], now):
            c = (_mod("twai_arbclaim").claim_of(tac, u["id"], now) or {})
            if close:
                nearby[u["id"]] = (u, "held by %s (%s)" % (c.get("src"), c.get("cls")))
            continue
        cands.append((u["id"] not in m["ids"], t if t is not None else 999.0, u))
    cands.sort(key=lambda c: (c[0], c[1], c[2]["id"]))
    take = []
    for new, t, u in cands:
        if len(take) >= SPEARS_MAX:
            nearby[u["id"]] = (u, "cap SPEARS_MAX %d reached" % SPEARS_MAX)
            continue
        # CS1 fix k (owner 16.12.): in a rider melee under the bar the spears decide the duel: up to SPEARS_MAX, whatever the paper ratio
        if new and len(take) >= len(near) and kind not in ("melee", "foot") \
                and r + val([x for x, _t in take]) / his_v >= SPEARS_R:
            nearby[u["id"]] = (u, "ratio %.2f with the helpers reaches the bar" % r)
            continue
        take.append((u, t))
    m["ids"] = {u["id"]: now for u, _t in take}
    out, open_sp = [], list(near)
    # a rider of his that rides off is no target to run after: SW1 (twai_spearwait, last field writer) turns an attack on a
    # rider that no other own unit holds into a halt facing it; the helper stays and never follows (owner 16.12.)
    hot = [e for e in es if any(CH._touch(o, [e]) for o in own)] if kind == "melee" else (list(es) if kind == "foot" else [])
    for u, _t in take:
        g = {"name": NAME % u["id"], "units": [u["id"]], "run": True, "on_target_lost": "halt"}
        if open_sp:
            s = min(open_sp, key=lambda e: _d(u, e))
            open_sp.remove(s)
            g.update(task="attack", target=s["id"])
            why = "takes on the spears %s" % s["id"]
        elif hot:
            e = min(hot, key=lambda x: _d(u, x))
            g.update(task="attack", target=e["id"])
            why = "joins the rider fight against %s" % e["id"]
        else:
            k = SPEARS_BEHIND_M if kind == "gather" else 0.0
            x, z = P["x"] + (f or (0, 0))[0] * k, P["z"] + (f or (0, 0))[1] * k
            g.update(task="move", to=[x, z], shape="free", positions=[{"unit": u["id"], "x": x, "z": z}])
            why = "marches to the riders"
        used.add(u["id"])
        tac.notes[u["id"]] = "CS1 fix: %s" % why
        _claim(tac, u["id"], g, "helps the riders: %s" % why, now)
        out.append(g)
    taken = {u["id"] for u, _t in take}
    for uid, (u, why) in nearby.items():
        if uid not in taken:
            _refuse(tac, u, why, now)
    sig = (kind, tuple(sorted(u["id"] for u, _t in take)))
    if take and sig != m["sig"]:
        m["sig"] = sig
        tac.log("CS1 spears: support the riders (%s, ratio %.2f, bar %.1f%s): %s" % (
            kind, r, SPEARS_R, (", his spears near: %s, with them %.2f" % (", ".join(s["id"] for s in near), r2)) if near else "",
            ", ".join("%s %.0f s" % (u["id"], t) for u, t in take)))
    return out
