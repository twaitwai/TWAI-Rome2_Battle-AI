"""twai_cswide.py - wide approach of the sweep riders: the own riders spread over the front, the flanks and the rear of his pack before
they hit it (see Nachtrag_CS1, fix 15.12., game test 20261215_193043, 19:38:52: all riders rode as ONE CLUMP at his pack, two turned away).

Owner 15.12.: "better would be WIDE, maybe even with small gaps between them, and then an attack from ALL SIDES before
hammering." Pure analysis (the writes stay in twai_cavsweep, switch CS1_SPREAD_ON there):
- pack: the cluster of free enemy riders (single linkage within twai_cs1commit.CM_LINK_M) nearest to the own riders;
- start: the nearest own rider is within CSW_FROM_M of it and not yet in contact distance (CSW_MIN_M); own riders within CSW_NEAR_M
  of the pack centre take part (at least CSW_MIN_RIDERS);
- slots: each rider its own slot, spaced by its unit width (twai_linekeep.width, the slot arithmetic of the executor) plus the
  executor's DEFAULT_GAP plus CSW_GAP_M. Own riders at most as many as his: one front line facing the pack (no envelopment).
  More than his: flank_total = max(spare, n // 3) riders leave the line, left and right, and (from CSW_REAR_FROM, 3) one rides
  to the rear of his pack. The outermost rider takes the rear, so no way crosses an own rider;
- way: a flank or rear slot is reached over a waypoint beside the pack (outside its reach, at the depth where the rider is), a
  rear slot over a second one at its depth, so the outer riders are led round wide and never through the line;
- open ground only (owner 15.12.): never inside a village ring or in a house, in a city siege or on its walls: `open_ground`;
- not only rider against rider: `foot_pack` finds several own riders (any writer's attack group) that go for the same pack of
  enemy foot or missiles on open ground; spears and pikes (SP2 / HS1 own their front and rear way), a pack bound by own foot
  (the pin gate) and missile skirmisher groups (keep_range_m) are left alone;
- charge: every rider reached its slot (CSW_REACH_M), or an enemy rider of the pack is within CSW_GO_M of an own rider ("he
  moves to contact"), or CSW_MAX_S passed: state "charge", from then on the normal CS1 hunt (each rider its own target, nearest
  first, all at once). The state is latched until the sweep state changes.
CSW_* values are chosen, not owner values. Never raises (an error: no wide approach, the old hunt).
"""
import math

from twai_unitq import xz_float as _p
from twai_unitq import dist_pt as _d

import twai_cavhold as CH
import twai_cs1commit as CMT
import twai_linekeep as LK

CSW_FROM_M = 200.0     # chosen: the wide approach starts when the nearest own rider is this close to his pack
CSW_MIN_M = 60.0       # chosen (HC1c melee from 60 m): closer than this no new approach starts (it is a charge already)
CSW_NEAR_M = 350.0     # chosen: own riders within this of the pack centre take part
CSW_MIN_RIDERS = 3     # chosen: "several": at least this many riders spread (two riders are a pair, no line)
CSW_GAP_M = 6.0        # chosen: extra gap on top of the executor's DEFAULT_GAP (small gaps between the riders)
CSW_STAND_M = 55.0     # chosen: stand-off of a front slot from the pack edge (charge run, as HC1c)
CSW_FLANK_M = 50.0     # chosen: a flank slot lies this far beside the pack edge
CSW_WAY_M = 30.0       # chosen: a waypoint lies this far outside the flank lane
CSW_REAR_FROM = 3      # chosen: one rider rides round to the rear only when this many leave the line
CSW_REACH_M = 20.0     # chosen: a slot counts as reached (executor SLOT_REACHED 12 m plus the stop distance)
CSW_GO_M = 45.0        # chosen: an enemy rider this close to an own rider: he moves to contact, everybody charges
CSW_WALL_M = 60.0      # chosen: siege: the wide approach only this far outside the wall line (towers, gates, wall archers)
CSW_MAX_S = 60         # chosen: the approach ends in a charge after this long at the latest (the rear way is the longest)


def _width(u):
    return float(LK.width(u))


def _gap():
    return float(__import__("twai_exec").DEFAULT_GAP) + CSW_GAP_M


def _clusters(prey):
    par = list(range(len(prey)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    for i in range(len(prey)):
        for j in range(i + 1, len(prey)):
            if _d(_p(prey[i]), _p(prey[j])) <= CMT.CM_LINK_M:
                par[find(i)] = find(j)
    out = {}
    for i, e in enumerate(prey):
        out.setdefault(find(i), []).append(e)
    return list(out.values())


def sides(n, m_enemy):
    """(front, left, right, rear) rider counts for n own riders against m_enemy riders in his pack."""
    if n <= m_enemy:
        return n, 0, 0, 0
    ft = min(max(n - m_enemy, n // 3), n - 2)
    rear = 1 if ft >= CSW_REAR_FROM else 0
    rest = ft - rear
    left = rest // 2 + rest % 2
    return n - ft, left, rest - left, rear


def open_ground(tac, st, pts, siege=False):
    """True when every point lies on open ground: no city siege (tac.city), none inside the gap ring of a village (the village
    model st["vil1_model"], published by a village tick) and none in a house. A field battle: always open. Never raises."""
    try:
        city = getattr(tac, "city", None)
        if city is not None:   # a city map: only with siege=True (CS1_SIEGE_WIDE_ON) and only OUTSIDE the walls, off the wall line
            return bool(siege) and bool(getattr(city, "walled", False)) and all(
                city.is_inside(p[0], p[1]) is False and city.wall_dist(p[0], p[1]) >= CSW_WALL_M for p in pts)
        vm = (st or {}).get("vil1_model") if (st or {}).get("vil1") else None
        if vm is None:
            return True
        for p in pts:
            if vm.is_inside(p[0], p[1]) is True or vm.in_house(p[0], p[1]):
                return False
        return True
    except Exception:  # noqa
        return False


def held(ctx, e):
    """An enemy unit already bound in melee with own units (foot, artillery, elephant, or any own unit in contact): the riders go
    in at once (the wrap rides round where it applies), no wide approach to it."""
    return bool(ctx.bound(e) or CH._touch(e, ctx.own))


def shock(tac, u):
    """A rider that charges: not missile cavalry (their skirmish sorties, CMD4e / CMD8a rides and keep ranges are not touched)."""
    return not CH._javelin(tac, u)


def foot_pack(ctx, groups, siege=False):
    """(pack, riders) for the CS1 foot pass: the pack of enemy foot or missile units that at least two free own riders go for
    with an attack group of any writer but Claude's, CS1's own, the exempt ones and the missile skirmishers, or (None, []).
    Packs with spears or pikes, packs bound by own foot and general targets are not taken."""
    tac = ctx.tac
    by = ctx.by
    us = {}
    for g in groups:
        nm = str(g.get("name") or "")
        if siege and (g.get("via") or g.get("route") or g.get("free_form") or g.get("pure") or g.get("melee")):
            continue   # siege: street net, pure and directed groups of the siege chain stay as they are
        if g.get("task") != "attack" or g.get("keep_range_m") or g.get("attack_from") or g.get("cycle") or nm.startswith(CH.CLAUDE) \
                or nm.startswith("CS1 ") or nm.startswith(tuple(CH.EXEMPT)):
            continue
        t = by.get(g.get("target") or "")
        if t is None or t.get("routing") or t.get("side") != "E" or (CH.rider(tac, t) and not siege) or tac.is_general(t) \
                or (t.get("men") or 0) <= 0 or held(ctx, t):
            continue
        for uid in g.get("units") or ():
            u = by.get(uid)
            if u is not None and not u.get("routing") and CH.rider(tac, u) and not CH._general(tac, u) and shock(tac, u) \
                    and CH._share_ok(tac, u) and not CH._touch(u, ctx.fight) and not CMT.holds(tac, uid, ctx.now) \
                    and (not siege or (uid not in (getattr(tac, "sally", None) or ())
                                       and open_ground(tac, ctx.st, [(u["x"], u["z"])], True))):
                us[uid] = t
    if len(us) < CSW_MIN_RIDERS:
        return None, []
    ts = {t["id"]: t for t in us.values()}
    best = None
    for cl in _clusters(list(ts.values())):
        ids = {e["id"] for e in cl}
        rs = [by[uid] for uid, t in us.items() if t["id"] in ids]
        if len(rs) < CSW_MIN_RIDERS:
            continue
        pack = [e for e in ctx.fight if not e.get("routing") and (siege or not CH.rider(tac, e))
                and min(_d(_p(e), _p(x)) for x in cl) <= CMT.CM_LINK_M]
        if any(_spear(tac, e) or held(ctx, e) for e in pack):
            continue
        if best is None or len(rs) > len(best[1]):
            best = (pack, rs)
    return best if best else (None, [])


def _spear(tac, e):
    """A spear, pike or hoplite unit (its front is SP2's and HS1's)."""
    try:
        import twai_pikes as PK
        return bool(e.get("spear") or PK.pike(tac.db, e.get("type")) or tac.db.role_of(e) in ("spear_inf", "pike_inf"))
    except Exception:  # noqa
        return bool(e.get("spear"))


def plan(ctx, m, cands, prey, now, key="r", siege=False):
    """The wide approach of this tick, or None (no approach: the old hunt). Returns {"tid", "pack", "state": "approach",
    "slot": {uid: (x, z)}, "side": {uid: front|left|right|rear}, "stage": {uid: slot|way}}; a charge (all slots reached,
    contact, time) sets m["wide"]["state"] = "charge" and returns None."""
    ws = m.get("wide")
    if not isinstance(ws, dict):
        ws = m["wide"] = {}
    w = ws.get(key)
    if not prey:
        ws[key] = None   # no enemy left in sight: the next pack gets its own wide approach
        return None
    if w is not None and w.get("state") == "charge":
        return None
    if len(cands) < CSW_MIN_RIDERS:
        return None
    oc = (sum(float(u["x"]) for u in cands) / len(cands), sum(float(u["z"]) for u in cands) / len(cands))
    pack = min(_clusters(prey), key=lambda cl: (min(_d(_p(e), oc) for e in cl), sorted(e["id"] for e in cl)[0]))
    pc = (sum(float(e["x"]) for e in pack) / len(pack), sum(float(e["z"]) for e in pack) / len(pack))
    mine = (w or {}).get("side") or {}   # a rider that has its side stays in, however far its way round leads
    near = [u for u in cands if _d(_p(u), pc) <= CSW_NEAR_M or u["id"] in mine]
    if len(near) < CSW_MIN_RIDERS:
        return None
    dmin = min(_d(_p(u), _p(e)) for u in near for e in pack)
    started = w is not None
    if not started and (dmin > CSW_FROM_M or dmin < CSW_MIN_M):
        return None
    if not open_ground(ctx.tac, ctx.st, [pc, oc], siege):
        return None   # inside a village ring, in a house or in a city: no room, the old way
    if not started:
        w = ws[key] = {"state": "approach", "t0": now}
    if any(_d(_p(u), _p(e)) <= CSW_GO_M for u in near for e in pack) or now - w["t0"] >= CSW_MAX_S:
        return _charge(w, now, "contact" if now - w["t0"] < CSW_MAX_S else "time")
    ax = (oc[0] - pc[0], oc[1] - pc[1])
    n_ax = math.hypot(*ax)
    f = (ax[0] / n_ax, ax[1] / n_ax) if n_ax > 1.0 else (-ctx.fwd[0], -ctx.fwd[1])   # from his pack towards us
    lat = (-f[1], f[0])

    def ab(p):
        return (p[0] - pc[0]) * lat[0] + (p[1] - pc[1]) * lat[1], (p[0] - pc[0]) * f[0] + (p[1] - pc[1]) * f[1]

    half = max(_width(e) for e in pack) / 2.0
    ext = max(max(abs(ab(_p(e))[0]) for e in pack), 0.0) + half   # lateral half extent of the pack
    dep = max(max(abs(ab(_p(e))[1]) for e in pack), 0.0) + half   # depth half extent
    order = sorted(near, key=lambda u: (ab(_p(u))[0], u["id"]))   # by the lateral place: left (negative) to right
    nf, nl, nr, nrear = sides(len(order), len(pack))
    side = _sides(order, w, ab, nl, nr, nrear)
    gp = _gap()
    slot, stage = {}, {}
    fr = [u for u in order if side[u["id"]] == "front"]
    for i, u in enumerate(fr):   # the line, centred on the pack, in the lateral order of the riders (no crossing)
        off = (i - (len(fr) - 1) / 2.0) * (max(_width(x) for x in fr) + gp)
        slot[u["id"]] = (pc[0] + lat[0] * off + f[0] * (dep + CSW_STAND_M), pc[1] + lat[1] * off + f[1] * (dep + CSW_STAND_M))
    for sd, sgn in (("left", -1.0), ("right", 1.0)):
        us = [u for u in order if side[u["id"]] == sd]
        for i, u in enumerate(us):   # a column beside the pack, level with it, spaced by width plus gap
            b = (i - (len(us) - 1) / 2.0) * (_width(u) + gp)
            a = sgn * (ext + CSW_FLANK_M)
            slot[u["id"]] = (pc[0] + lat[0] * a + f[0] * b, pc[1] + lat[1] * a + f[1] * b)
    for u in order:
        if side[u["id"]] == "rear":
            a = ab(_p(u))[0]
            slot[u["id"]] = (pc[0] - f[0] * (dep + CSW_STAND_M), pc[1] - f[1] * (dep + CSW_STAND_M))
    way = {}
    for u in order:
        uid, sd = u["id"], side[u["id"]]
        if sd == "front":
            way[uid] = slot[uid]
            continue
        a, b = ab(_p(u))
        lane = ext + CSW_FLANK_M + CSW_WAY_M
        if sd == "rear":
            sg = side["rear_side"]
            sa, sb = ab(slot[uid])
            if b > 0 and abs(a) < lane - 40.0:   # still in front: round the flank at the depth he has
                bw = max(b, dep + CSW_STAND_M + CSW_WAY_M)
                way[uid] = (pc[0] + lat[0] * sg * lane + f[0] * bw, pc[1] + lat[1] * sg * lane + f[1] * bw)
            elif b > sb + 40.0:   # beside him: along the flank to the depth of the rear slot
                way[uid] = (pc[0] + lat[0] * sg * lane + f[0] * sb, pc[1] + lat[1] * sg * lane + f[1] * sb)
            else:
                way[uid] = slot[uid]
        else:
            sa, sb = ab(slot[uid])
            if b > dep + CSW_STAND_M and abs(a) < abs(sa) - 40.0:   # still in front: sideways at the depth he has
                bw = max(b, dep + CSW_STAND_M + CSW_WAY_M)
                way[uid] = (pc[0] + lat[0] * sa + f[0] * bw, pc[1] + lat[1] * sa + f[1] * bw)
            else:
                way[uid] = slot[uid]
        stage[uid] = "slot" if way[uid] == slot[uid] else "way"
    for u in order:
        stage.setdefault(u["id"], "slot")
    if all(stage[u["id"]] == "slot" and _d(_p(u), slot[u["id"]]) <= CSW_REACH_M for u in order):
        return _charge(w, now, "all slots reached")
    if not all(open_ground(ctx.tac, ctx.st, [slot[u["id"]], way[u["id"]]], siege) for u in order):
        ws[key] = None   # a slot or waypoint lies in a house or inside the ring: no wide approach (the old way)
        return None
    side.pop("rear_side", None)
    tid = min(pack, key=lambda e: (_d(_p(e), oc), e["id"]))["id"]
    return {"tid": tid, "pack": sorted(e["id"] for e in pack), "state": "approach", "slot": slot, "way": way, "side": side,
            "stage": stage, "centre": pc, "n": len(order)}


def _sides(order, w, ab, nl, nr, nrear):
    """Side of each rider (front, left, right, rear), fixed when the approach starts (a rider that moves round does not change
    its side because the lateral order shifts); riders that come later are front. The outermost rider takes the rear, so no
    way crosses an own rider; "rear_side" (+1 / -1) is the flank it rides round."""
    old = w.get("side")
    if old is None:
        side = {}
        rest = list(order)
        if nrear:
            r0 = rest.pop(0) if abs(ab(_p(rest[0]))[0]) >= abs(ab(_p(rest[-1]))[0]) else rest.pop()
            side[r0["id"]] = "rear"
            side["rear_side"] = -1.0 if ab(_p(r0))[0] < 0 else 1.0
        for u in rest[:nl]:
            side[u["id"]] = "left"
        for u in (rest[len(rest) - nr:] if nr else ()):
            side[u["id"]] = "right"
        w["side"] = side
    side = {u["id"]: w["side"].get(u["id"], "front") for u in order}
    side["rear_side"] = w["side"].get("rear_side", 1.0)
    return side


def _charge(w, now, why):
    w.update(state="charge", t1=now, why=why)
    return None


def text(wp):
    """The log line text of a plan: 'wide approach <n> riders on <tid pack>: front ..., left ..., right ..., rear ...'."""
    by = {}
    for uid, sd in sorted(wp["side"].items()):
        by.setdefault(sd, []).append(uid)
    return "wide approach %d riders on %s (pack %s): %s" % (
        wp["n"], wp["tid"], ", ".join(wp["pack"]),
        ", ".join("%s %s" % (sd, " ".join(by.get(sd, ())) or "none") for sd in ("front", "left", "right", "rear")))
