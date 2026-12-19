"""twai_cs1commit.py - riders stay in a rider melee together (the commitment of the cavalry sweep, CS1 fix 15.12.).

Why (game test 20261215_012707, battle 4, 01:57:52): the CS1 sweep switched on at 2.05 and off at 1.53 in the same second as
the first rider contact (no losses): the sweep's own full ratio (twai_gangpower.ratio) fell because its riders rode
downhill (TR1 height factor), got charge fatigue and contact flank points (H1 break discount) while his hidden riders
counted fresh. CS1 skips riders in melee, so 4 riders stayed in and the 3 free mates fell back to "Hammer waits"; the
engaged lost 4 to 5 against 7 and routed. All 8 would have been 8 against 7.

What this module decides (pure analysis, the writes stay in twai_cavsweep, switch CS1_COMMIT_ON there):
- engaged: own riders in contact with enemy riders (twai_noretreat.touching), grouped to rider melees (single linkage
  within CM_LINK_M);
- local ratio of a melee: own engaged riders plus free own mates that reach it within CH1_WINDOW_S against the enemy
  riders in it plus the free ones that reach it in time, with the STATIC ratio (twai_gangpower.ratio static=True: no TR1
  height or ground factor, no own break discount);
- holding: local static ratio at least CM_HOLD_R 1.0 and no enemy foot near. Then the sweep does not end, the free mates
  within reach join the melee (spread over the enemy riders in it, nearest first), at most CM_CYCLE_MAX 2 javelin riders
  with ammunition keep their keep range hunt (the cycle), and CH1 does not break a committed rider off;
- ending, for all together ("CS1 out <id>" rides for CM_OUT_S): enemy foot within CM_FOOT_M 60 m of the melee or arriving
  within CM_FOOT_S 15 s, or local static ratio under 1.0 while every engaged rider can escape (twai_escape.can_escape;
  no pursuer counts as able). Under 1.0 and not all can escape: no new joins, the engaged stay as today.
State: tac._cs1["commit"] (the committed ids of the last tick) and tac._cs1["cmo"] (the out rides), no new Tactician
attribute. Readers: twai_cavhold._apply (a committed rider is no CH1 subject), twai_wingpic (a wing with a committed
rider is not "cover"). The CM_* values are chosen, not owner values. Never raises (an error: no commitment).
"""
import copy

from twai_unitq import mod_get as _mod
from twai_unitq import xz_float as _p
from twai_unitq import dist_pt as _d
from twai_unitq import bearing_deg as _bearing
from twai_unitq import off_deg as _off

import twai_cavhold as CH
import twai_linekeep as LK

CM_LINK_M = 100.0     # chosen: riders and enemy riders in contact within this distance of each other are one melee
CM_HOLD_R = 1.0       # brief: the local static ratio at or over which the commitment holds
CM_CYCLE_MAX = 2      # brief: at most this many riders keep cycling instead of staying in
CM_FOOT_M = 60.0      # brief (CS1_FOOT_M of the fix): enemy foot this close to the melee ends the commitment
CM_FOOT_S = 15.0      # brief (CS1_FOOT_S): ... or arriving within this long
CM_HEAD_DEG = 90.0    # chosen: foot "arrives" only when it heads toward the melee within this angle
CM_OUT_S = 10         # chosen (CH1_HOLD_S): the out ride lasts this long
CM_STALE_S = 3        # chosen: committed ids older than this many ticks count for nobody
CM_WRAP_LOAD = 1      # CS1 fix 15.12. (wrap): own riders already on an enemy rider (in contact or joining head-on) at or over
#                       this many: the next joiner rides round to his rear (res["wrap"]) instead of into his front


def _mem(m):
    return m.setdefault("cmo", {"until": -1e9, "ids": ()})


def ids(tac, now):
    """The committed rider ids (engaged, joining, cycling) of the last CS1 pass, if not older than CM_STALE_S."""
    try:
        m = tac.__dict__.get("_cs1") or {}
        if not m.get("parts"):   # one pack (as before)
            c = m.get("commit")
            return c["ids"] if c and 0 <= (now or 0) - c["tick"] <= CM_STALE_S else ()
        out = ()
        for cs in [m] + [x for _k, x in sorted((m.get("parts") or {}).items())]:   # GT-ATT-1812b: per army part
            c = cs.get("commit")
            if c and 0 <= (now or 0) - c["tick"] <= CM_STALE_S:
                out = tuple(out) + tuple(c["ids"])
        return out
    except Exception:  # noqa
        pass
    return ()


def holds(tac, uid, now):
    """True when rider uid is committed to a rider melee (CH1 leaves it alone). Never raises."""
    if uid in ids(tac, now):
        return True
    try:
        return bool(_mod("twai_cspack").holds(tac, uid, now))   # CS1 fix 15.12. e: a member of the rider pack is the sweep's alone
    except Exception:  # noqa
        return False


def wing_held(tac, now, own_ids):
    """True when one of the wing's riders is committed (the wing picture is then not "cover"). Never raises."""
    c = ids(tac, now)
    return any(i in c for i in own_ids)


def _engaged(ctx):
    out = {}
    for u in ctx.own:
        if u.get("routing") or (u.get("men") or 0) <= 0 or not CH.rider(ctx.tac, u):
            continue
        es = [e for e in CH._touch(u, ctx.fight) if CH.rider(ctx.tac, e) and not e.get("routing")]
        if es:
            out[u["id"]] = es
    return out


def _clusters(ctx, eng):
    """Rider melees: lists of own engaged units, single linkage over own and enemy members within CM_LINK_M."""
    by = {u["id"]: u for u in ctx.own}
    nodes = []   # (id, unit, own?)
    seen = set()
    for uid, es in eng.items():
        nodes.append((uid, by[uid], True))
        for e in es:
            if e["id"] not in seen:
                seen.add(e["id"])
                nodes.append((e["id"], e, False))
    par = list(range(len(nodes)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    for i in range(len(nodes)):
        for j in range(i + 1, len(nodes)):
            if _d(_p(nodes[i][1]), _p(nodes[j][1])) <= CM_LINK_M:
                par[find(i)] = find(j)
    groups = {}
    for i, (nid, un, own) in enumerate(nodes):
        groups.setdefault(find(i), []).append((nid, un, own))
    out = []
    for g in groups.values():
        mine = [un for nid, un, own in g if own]
        if mine:
            out.append({"own": mine, "enemy": [un for nid, un, own in g if not own]})
    return sorted(out, key=lambda c: sorted(u["id"] for u in c["own"])[0])


def _centre(us):
    return (sum(float(u["x"]) for u in us) / len(us), sum(float(u["z"]) for u in us) / len(us))


def _mates(ctx, cl, eng, c):
    """Free own riders (not the general, not in any contact) that reach the melee centre within CH1_WINDOW_S."""
    out = []
    for o in ctx.riders:
        if o["id"] in eng or CH._general(ctx.tac, o) or o.get("routing") or CH._touch(o, ctx.fight):
            continue
        if ctx.eta(o, c) <= CH.CH1_WINDOW_S:
            out.append(o)
    return sorted(out, key=lambda o: (_d(_p(o), c), o["id"]))


def _foot(ctx, cl, c):
    """(enemy foot unit, why) near the melee: within CM_FOOT_M of a member, or arriving within CM_FOOT_S, else None."""
    members = cl["own"] + cl["enemy"]
    for e in ctx.fight:
        if not LK.foot(ctx.tac, e) or e.get("routing") or ctx.bound(e):
            continue
        d = min(_d(_p(e), _p(u)) for u in members)
        if d <= CM_FOOT_M:
            return e, "%s %d m" % (e["id"], round(d))
        b = e.get("bearing")
        if b is not None and _off(float(b), _bearing(_p(e), c)) > CM_HEAD_DEG:
            continue
        if (d - CM_FOOT_M) / max(0.5, CH._speed(ctx.tac, e)) <= CM_FOOT_S:
            return e, "%s %d m, arriving within %d s" % (e["id"], round(d), CM_FOOT_S)
    return None


def out_point(ctx, u):
    """Where an out ride goes: behind the nearest own spear (CH1's wait point), a throwaway slot."""
    old, ctx.slot = ctx.slot, {}
    try:
        return CH._spear_at(ctx, u, {})[0]
    finally:
        ctx.slot = old


def _can_escape(ctx, cl, foes):
    """True when every engaged rider of the melee can ride out (twai_escape.can_escape; no pursuer: able)."""
    ESC = _mod("twai_escape")
    for u in cl["own"]:
        if CH._general(ctx.tac, u):
            continue   # his ride out is GE1's, not the sweep's
        try:
            res = ESC.can_escape(ctx.tac, ctx.st, u, out_point(ctx, u), foes if foes is not None else ctx.tac.foes(ctx.st),
                                 own=ctx.own, now=ctx.now)
        except Exception:  # noqa
            return False
        if res is not None and not res[0]:
            return False
    return True


def plan(ctx, m, foes=None, pledged=False):
    """The commitment of this tick. Returns {"state": "none" | "hold" | "idle" | "end", "why", "clusters", "engaged",
    "join": {uid: enemy id}, "wrap": {uid: [own ids on his target]}, "cyc": [uid], "local": lowest local static ratio,
    "end_ids": [uid]}. "end" wins over "hold"
    (all together), "hold" over "idle" (a melee that is lost and cannot leave: no new joins to it). pledged (CS1 fix 16.12.): a
    latched pack charge is under way; a melee around the first contact counts his riders that come on but not the own riders
    that ride at them, so its ratio never calls the charge off (one decision, no turning back); his foot still ends it."""
    tac = ctx.tac
    res = {"state": "none", "why": "", "clusters": [], "engaged": [], "join": {}, "wrap": {}, "cyc": [],
           "local": None, "end_ids": []}
    eng = _engaged(ctx)
    if not eng:
        return res
    sctx = copy.copy(ctx)
    sctx.static, sctx.rc = True, {}
    res["engaged"] = sorted(k for k in eng if not CH._general(tac, ctx.by[k]))   # the general is no committed rider
    fids = {f["id"] for f in ctx.free}
    busy = {x["id"] for es2 in eng.values() for x in es2}   # CS1 fix 16.12.: an enemy rider in the melee of other own riders does not come here
    states, whys, load = [], [], {}
    for cl in _clusters(ctx, eng):
        if all(CH._general(tac, u) for u in cl["own"]):
            continue   # a melee of the general alone is his (GE1 to GE5, GN1), not a rider commitment
        c = _centre(cl["own"])
        mates = _mates(ctx, cl, eng, c)
        es = [e for e in cl["enemy"] if e["id"] in fids]   # an enemy rider bound by own foot is not a rider opponent
        have = {e["id"] for e in es}
        es += [f for f in ctx.free if f["id"] not in have and f["id"] not in busy and ctx.eta(f, c) <= CH.CH1_WINDOW_S]
        if not es:
            continue   # only enemy riders bound by own foot (or none): no rider opponent, no rider commitment
        local = sctx.value(cl["own"] + mates, es)
        res["local"] = local if res["local"] is None else min(res["local"], local)
        cl.update(centre=c, mates=mates, local=local)
        res["clusters"].append(cl)
        foot = _foot(ctx, cl, c)
        if foot is not None:
            states.append("end")
            whys.append("enemy foot %s" % foot[1])
        elif local < CM_HOLD_R and pledged:
            states.append("idle")
            whys.append("local static ratio %s under %.1f, the pack charge goes on" % (CH._r(local), CM_HOLD_R))
        elif local < CM_HOLD_R and _can_escape(ctx, cl, foes):
            states.append("end")
            whys.append("local static ratio %s under %.1f, the engaged can escape" % (CH._r(local), CM_HOLD_R))
        elif local < CM_HOLD_R:
            states.append("idle")
            whys.append("local static ratio %s under %.1f, the engaged cannot escape: no new joins" % (
                CH._r(local), CM_HOLD_R))
        else:
            states.append("hold")
            whys.append("")
            skirm = [o for o in mates if CH._javelin(tac, o) and not CH._ammo_spent(o)]
            res["cyc"] += [o["id"] for o in skirm[:max(0, CM_CYCLE_MAX - len(res["cyc"]))]]
            on = {}   # CS1 fix 15.12. (wrap): the own riders on each enemy rider of the melee (in contact, then joining)
            for e in cl["enemy"]:   # the load of an enemy rider: own riders already in contact with it
                on[e["id"]] = [k for k, es2 in eng.items() if any(x["id"] == e["id"] for x in es2)]
                load[e["id"]] = len(on[e["id"]])
            for o in mates:   # nearest first, each to the enemy rider of the melee with the fewest own riders on it
                if cl["enemy"]:
                    e = min(cl["enemy"], key=lambda x: (load.get(x["id"], 0), _d(_p(o), _p(x)), x["id"]))
                    if load.get(e["id"], 0) >= CM_WRAP_LOAD:   # bound by own riders already: the rear way
                        res["wrap"][o["id"]] = list(on.get(e["id"], ()))
                    on.setdefault(e["id"], []).append(o["id"])
                    load[e["id"]] = load.get(e["id"], 0) + 1
                    res["join"][o["id"]] = e["id"]
        if states[-1] == "end":
            res["end_ids"] += [u["id"] for u in cl["own"] + mates if not CH._general(tac, u)]
    for st_ in ("end", "hold", "idle"):
        if st_ in states:
            res["state"] = st_
            res["why"] = "; ".join(w for s_, w in zip(states, whys) if s_ == st_ and w)
            break
    res["end_ids"] = sorted(set(res["end_ids"]))
    return res
