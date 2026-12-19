"""twai_rearguard.py - RG1 (owner 16.11., session 20261116_193837 20:09-20:10): rear cover of the street blockades in
the siege defence (E1.1 rode behind the passage A1.2 and the gate block A1.4, both held in melee, and broke them).
A intruder: a free enemy inside behind a blockade (rear arc of a blockade unit, or by street closer to the square).
B foot: the nearest free spear blocks the street to the blockade's rear, faces it, phalanx on (PH1). Never the general
(fix 07.12., critic L4, owner rule general.7; before: "the general last"; switch RG_NO_GENERAL_ON).
C missiles in range shoot it (fire at will). D cavalry: blockade attackers first (prio); a cavalry or general intruder
only by a street way into its rear, the SN5a gate passes it only from its rear or flank (rear_ok); else it lurks.
E a free second blockade unit turns to the intruder. F open rear: a rear guard on the knot and a briefing line (brief).
Hooks: twai_tactics.siege_finish and briefing, twai_phalanx.want (held_by), twai_cavdefence. Switch RG_ON.
Fix 07.12. (critic M4, cty1b S3/S6/S8: halt and fall back alternated, the phalanx toggled): B and E never take a unit
the walls-lost fall back moves (Z13z9 "Fall back <uid>", city.7 by SG1, and SHR1's "SG1 mouth <uid>" holders). By the
claim order (twai_arbclaim.CLASSES) the fall back is a plan task (prio 70) and RG1 a safety reflex (prio 60): the fall
back wins. Switch RG_FB_YIELD_ON.
RG1 fix 09.12. (owner decision 09.12.): also in the village defence (switch RG1_VIL_ON): twai_vilcity.finish lends the
village model and its roles (the VIL1 gap holders "block" or the VIL4e square entry holders "square" are the
blockades, one per post: gap or entry); an enemy at or through any gap (twai_vilcity.View.is_inside) counts, there is no
gate.
RG1 fix 09.12. (switch RG_DOWN_ON, game test 20261209_010139: E1.12 came down a tower inside about 01:30:40, RG1 met it
at 01:33:59 when it was by street closer to the square than the blockade): an enemy seen on the wall (foe_on_wall) at
most RG_DOWN_S before it stands on the ground inside is an intruder at once when a blockade unit is within RG_NEAR_M
(not when he stands within RG_REAR_M in front of one); the episode goes on while he stays that near. Log "came down"."""
import math
import sys

import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_cavapproach as CA
import twai_cavdefence as CD
import twai_cavroute as CR
import twai_streetcav as SC
import twai_streets as STR
import twai_vrider as VR   # VRIDER: a rider's attack is kept (VR.VRIDER_RG_ON)
import twai_rearlend as RGL   # RGL1: a quiet blockade holder is lent when no free spear is there
from twai_unitq import ammo_spent   # owner 12.12.: 0 ammunition is dry (unknown is not)

RG_ON = True              # switch RG1. EXCEPTION (owner 16.11.): on by default for his next game test G-RG1
RG_REAR_M = 80.0          # an enemy this near a blockade unit and more than RG_REAR_DEG off its front is behind it
RG_REAR_DEG = 100.0
RG_NEAR_M = 160.0         # by street closer to the square than a blockade unit: only within this distance of it
RG_BEHIND_M = 20.0        # ... and at least this much closer by street
RG_CLEAR_S = 8            # an episode ends this long after the enemy was last behind a blockade
RG_GROUP_M = 40.0         # blockade units this near each other (or on one knot or street) form one blockade
RG_GAP_M = 30.0           # the block point stands this far behind the blockade unit, on the street towards the intruder
RG_SET_M = 15.0           # an interceptor this near its point halts there facing the intruder (phalanx on)
RG_BRACE_M = 45.0         # ... and so does it when the intruder comes this near (brace)
RG_HIT_M = 30.0           # an intruder this near a blockade unit strikes its rear: the interceptor attacks it
RG_OPEN_MAX_M = 600.0     # open rear: an enemy street way into a blockade's rear of at most this length
RG_ARRIVE_M = 20.0        # a rider passed a knot of its rear ride this near
RG_RIDE_S = 90            # a rear ride ends after this long
RG_REPLAN_S = 4           # ... and its street way is planned anew this often (the intruder moves)
RG_HELD_S = 2             # PH1 keeps the phalanx on this long after the last rear guard halt
RG_FB_YIELD_ON = True     # critic M4 fix 07.12.: B and E leave the units of the walls-lost fall back alone
RG1_VIL_ON = True         # RG1 fix 09.12.: rear cover of the village blockades (hook twai_vilcity.finish)
RG_DOWN_ON = True         # RG1 fix 09.12. (game test 20261209_010139): an enemy that came down from the wall counts at once
RG_DOWN_S = 30            # guessed: seen on the wall at most this many seconds before it stands on the ground inside
RG_CLS = "safety"         # M4: RG1's place in the claim order (twai_arbclaim.CLASSES): a reflex that covers a rear
FB_PREFIX = (("Fall back ", "task"), ("SG1 mouth ", "task"),   # M4: Z13z9 fall back (city.7 by SG1), SHR1 mouths
             ("Rearguard ", "task"))   # critic round 2 M2 fix 07.12.: the fall back's own rearguard (Z13z9) too
RG_NO_GENERAL_ON = True   # critic L4 fix 07.12.: the general is never a street blocker (owner rule general.7)
BLOCK_ROLES = ("block", "choke", "square")
NOT_ROLES = BLOCK_ROLES + ("wall", "artillery", "game_ai", "inner_missile", "cav")
KIND = ("enemy general", "enemy cavalry", "enemy foot")
LBL = "Rear guard: "
pos, dist = STR.pos, STR.dist


def _mem(tac):
    if getattr(tac, "_rg", None) is None:
        tac._rg = {"ep": {}, "job": {}, "held": {}, "ride": {}, "guard": {}, "open": {}, "sig": None, "hot": set()}
    return tac._rg


def _role(tac, u):
    return ((getattr(tac, "siege_roles", None) or {}).get(u["id"]) or (None, None))[0]


def _melee(u, foes):
    return any(dist(pos(u), pos(e)) <= SC.SC_HIT_M for e in foes if e["id"] != u["id"])


def _ground(tac, u):
    return SC._alive(u) and tac.elevated(u) is not True and tac.city.is_inside(u["x"], u["z"]) is True


def _kind(tac, e):
    return 0 if tac.is_general(e) else 1 if SC.is_foe_cav(tac, e) else 2


def held_front(tac, own, e):
    """Own foot in contact with enemy foot (a running episode ignores it); cavalry and the general are never held."""
    return [] if _kind(tac, e) < 2 else SC.pinners(tac, own, e)


def blockades(tac, st):
    """Own melee foot holding a gate block, a passage, the square or the fall back line, grouped: [[unit, ...]]."""
    c, fr, us, out = tac.city, CD.front(tac), [], []
    for u in tac.own(st):
        if u.get("kind") in ("cav", "ship") or not _ground(tac, u):
            continue
        r = _role(tac, u)
        if r in BLOCK_ROLES or (fr is not None and not fr[2] and r not in NOT_ROLES + ("general",)
                                and dist(pos(u), fr[0]) <= RG_GROUP_M):
            us.append(u)
    vil = _vil(tac)   # RG1 fix 09.12.: in a village one blockade per post (gap or square entry), not per knot
    for u in sorted(us, key=lambda x: x["id"]):
        k = STR.locate(c, pos(u))
        if vil:
            g = next((g for g in out if _post(tac, g[0]) == _post(tac, u)), None)
        else:
            g = next((g for g in out if any(dist(pos(u), pos(v)) <= RG_GROUP_M or (k and k == STR.locate(c, pos(v)))
                                            for v in g)), None)
        out.append([u]) if g is None else g.append(u)
    return out


def _vil(tac):
    m = sys.modules.get("twai_vilcity")
    return bool(m and m.inside(tac))


def _post(tac, u):
    """RG1 fix 09.12.: the village post of a holder (its role and gap or entry; the square entries all touch the square
    knot, so the knot would make one blockade of holders on different streets)."""
    return (getattr(tac, "siege_roles", None) or {}).get(u["id"])


def net_d(tac, p):
    """Street metres from p to the square knot (None off the street net)."""
    c = tac.city
    n0 = c.node_at(c.plaza[0], c.plaza[1], near_m=STR.SN_NODE_NEAR_M)
    src = SC._src(c, p)[1]
    r = STR.path(c, src, n0) if src and n0 is not None else None
    return r[0] if r else None


def behind(tac, e, blocks):
    """(blockade unit, metres) when e is behind that blockade unit, else None."""
    best, mem = None, [u for b in blocks for u in b]
    for u in mem:
        d, g = dist(pos(u), pos(e)), CR.off_front(u, pos(e))
        if d <= RG_REAR_M and g is not None and g > RG_REAR_DEG and (best is None or d < best[1]):
            best = (u, d)
    de = net_d(tac, pos(e)) if best is None and any(dist(pos(u), pos(e)) <= RG_NEAR_M for u in mem) else None
    for u in (mem if de is not None else []):
        du, d = net_d(tac, pos(u)), dist(pos(u), pos(e))
        if du is not None and de + RG_BEHIND_M < du and d <= RG_NEAR_M and (best is None or d < best[1]):
            best = (u, d)
    return best


def _wall_seen(tac, st, m, now):
    """RG1 fix 09.12.: {enemy id: last tick seen on the wall (Tactician.foe_on_wall)}, city only, kept in tac._rg."""
    up = m.setdefault("up", {})
    if not RG_DOWN_ON or _vil(tac):
        return up
    for e in st.get("units") or ():
        if e.get("side") == "E" and e.get("kind") != "ship" and SC._alive(e):
            try:
                if tac.foe_on_wall(e) is True:
                    up[e["id"]] = now
            except Exception:  # noqa
                pass
    return up


def down(tac, e, blocks):
    """RG1 fix 09.12.: (nearest blockade unit, metres) within RG_NEAR_M of an enemy that came down from the wall, else
    None; None when he stands within RG_REAR_M in the front half of a blockade unit (that block meets him itself)."""
    mem = [u for b in blocks for u in b]
    for u in mem:
        g = CR.off_front(u, pos(e))
        if dist(pos(u), pos(e)) <= RG_REAR_M and g is not None and g <= 90.0:
            return None
    c = [(u, dist(pos(u), pos(e))) for u in mem if dist(pos(u), pos(e)) <= RG_NEAR_M]
    return min(c, key=lambda x: (x[1], x[0]["id"])) if c else None


def scan(tac, st, blocks, own):
    """A: the intruder episodes {enemy id: {"b", "d", "since", "seen", ...}}, sorted by priority."""
    m, now, by = _mem(tac), st["tick"], st["by_id"]
    ep = m["ep"]
    up = _wall_seen(tac, st, m, now)   # RG1 fix 09.12.: enemies on the wall (tower decks, stairs) by tick
    for e in SC.live(tac, st):
        old = ep.get(e["id"])
        hit = None if old is None and held_front(tac, own, e) else behind(tac, e, blocks)
        if RG_DOWN_ON and hit is None and old is None and now - up.get(e["id"], -1e9) <= RG_DOWN_S \
                and not held_front(tac, own, e):
            hit = down(tac, e, blocks)   # RG1 fix 09.12.: he came down from the wall: an intruder at once
            if hit is not None:
                tac.log(LBL + "%s came down from the wall inside, %.0f m from the blockade %s" % (
                    e["id"], hit[1], hit[0]["id"]))
                hit = (hit[0], hit[1], True)
        elif RG_DOWN_ON and hit is None and old is not None and old.get("down"):
            hit = down(tac, e, blocks)   # the episode of a descended enemy goes on while he stays near a blockade
        if hit is None:
            continue
        if old is None:
            old = ep[e["id"]] = {"since": now, "shoot": set(), "said": set()}
            k = _kind(tac, e)
            tac.log(LBL + "%s (%s) is behind the blockade at (%.0f, %.0f), %.0f m from %s's rear" % (
                e["id"], "enemy general, cavalry" if k == 0 and SC.is_foe_cav(tac, e) else KIND[k][6:] if k else KIND[0],
                hit[0]["x"], hit[0]["z"], hit[1], hit[0]["id"]))
        old.update(seen=now, b=hit[0]["id"], d=hit[1])
        if len(hit) > 2:
            old["down"] = True
    for eid in list(ep):
        if by.get(eid) is None or not SC._alive(by[eid]) or now - ep[eid]["seen"] > RG_CLEAR_S:
            ep.pop(eid)
            m["job"].pop(eid, None)
    return sorted(((by[k], v) for k, v in ep.items()), key=lambda x: (_kind(tac, x[0]), x[1]["d"], x[0]["id"]))


def free_foot(tac, st, u, foes, skip):
    """B, F: a spear or pike unit on the ground, not in melee, not holding a blockade, no directive, no other job."""
    d = (tac.db.get(u["type"]) if u.get("type") is not None else None) or {}
    if u["id"] in skip or u.get("kind") in ("cav", "ship") or not _ground(tac, u) or not (
            tac.eff_role(u) in ("spear_inf", "pike_inf") or d.get("spear") or _cw(tac, "rear_melee", u)):
        return False   # SG1 fix 08.12. (3): in the walled city any melee foot (twai_citywall2.rear_melee)
    if _role(tac, u) in NOT_ROLES or any(u["id"] in (getattr(tac, k, None) or ()) for k in ("withdrawn", "hands_off")):
        return False
    d = (getattr(tac, "directives", None) or {}).get(u["id"])
    return not (d and len(d) > 1 and d[1] is not None and d[1] >= st["tick"]) and not _melee(u, foes)


def _cw(tac, fn, *a):
    """SG1 fix 08.12. (3) hook: twai_citywall2.<fn>(tac, *a) when that module is loaded (no import cycle), else None."""
    cw = sys.modules.get("twai_citywall2")
    return getattr(cw, fn)(tac, *a) if cw is not None else None


def _pick(tac, st, own, foes, skip, pt, gen_ok):
    c = [u for u in own if free_foot(tac, st, u, foes, skip) and (gen_ok or not tac.is_general(u))]
    best = _cw(tac, "rear_pick", st, c, pt) if c else None   # SG1 fix 08.12. (3): city.4 class order
    if best is not None:
        return best
    return min(c, key=lambda u: (dist(pos(u), pt), u["id"])) if c else None


def rear_point(tac, b, e):
    """B: RG_GAP_M behind the blockade unit b on its street way to the intruder e (straight when there is none)."""
    c = tac.city
    src, se = SC._src(c, pos(b))[1], SC._src(c, pos(e))[1]
    rs = [r for r in (STR.path(c, src, n) for n in se) if r] if src else []
    r = min(rs, key=lambda x: x[0]) if rs else None
    K, left = [pos(b)] + ([tuple(c.nodes[x["to"]]["c"]) for x in r[1]] if r else []) + [pos(e)], RG_GAP_M
    for a, z in zip(K, K[1:]):
        L = dist(a, z)
        if L >= left and L > 0.0:
            return (a[0] + (z[0] - a[0]) * left / L, a[1] + (z[1] - a[1]) * left / L)
        left -= L
    n = max(1.0, dist(pos(b), pos(e)))
    return (b["x"] + (e["x"] - b["x"]) * min(RG_GAP_M, n / 2.0) / n, b["z"] + (e["z"] - b["z"]) * min(RG_GAP_M, n / 2.0) / n)


def _g(uid, task, **kw):
    return dict({"name": "Rear guard %s" % uid, "units": [uid], "task": task}, **kw)


def _hold(m, uid, eid, face, now):
    m["held"][uid] = (eid, now)
    return _g(uid, "halt", face=[face[0], face[1]])


def _say(tac, v, key, text):
    if key not in v["said"]:
        v["said"].add(key)
        tac.log(LBL + text)


def foot(tac, st, m, e, v, blocks, own, foes, taken, out, yf=frozenset()):
    """B and E for one intruder. yf (M4): units the fall back moves, never taken."""
    now, by = st["tick"], st["by_id"]
    B = next((g for g in blocks if any(x["id"] == v["b"] for x in g)), [by[v["b"]]] if v["b"] in by else [])
    if not B:
        return
    b = min(B, key=lambda x: dist(pos(x), pos(e)))            # the rearmost blockade unit seen from the intruder
    fr = [x for x in B if not _melee(x, foes) and x["id"] not in taken and x["id"] not in yf] if len(B) >= 2 else []
    if fr:                                                    # E: a free second unit turns to the intruder
        t = min(fr, key=lambda x: dist(pos(x), pos(e)))
        out[t["id"]] = _hold(m, t["id"], e["id"], pos(e), now)
        taken.add(t["id"])
        _say(tac, v, ("turn", t["id"]), "%s (second unit of the blockade) turns to %s, phalanx on" % (t["id"], e["id"]))
    j = m["job"].get(e["id"])
    u = by.get(j) if j else None
    skip = taken | {x["id"] for g in blocks for x in g} | set(yf)
    pt = rear_point(tac, b, e)
    if u is None or not SC._alive(u) or u["id"] in yf or (RG_NO_GENERAL_ON and tac.is_general(u)) or not (
            _melee(u, foes) or free_foot(tac, st, u, foes, skip - {u["id"]})
            or (RGL.RGL1_ON and RGL.keeps(tac, st, u, e, foes))):
        u = _pick(tac, st, own, foes, skip, pt, False) or (RGL.pick(tac, st, e, B, own, foes, taken | set(yf), pt)
                                                           if RGL.RGL1_ON else None) or _pick(tac, st, own, foes, skip, pt,
                                                                                              not RG_NO_GENERAL_ON)
        if u is None:
            return _say(tac, v, "none", "no free spear or pike unit to block the way of %s" % e["id"])
        m["job"][e["id"]] = u["id"]
        tac.log(LBL + "%s blocks the street at %s (%.0f, %.0f) facing %s, phalanx on" % (
            u["id"], SC.place(tac.city, pt), pt[0], pt[1], e["id"]))
    uid = u["id"]
    if _melee(u, [f for f in foes if f["id"] != e["id"]]):
        return                                                # fights another enemy: NR1 keeps it there
    if RGL.RGL1_ON and RGL.strike(tac, st, u, e, own, out):   # RGL1: a lent holder attacks the intruder
        return taken.add(uid)
    hy = 20.0 if now - m["held"].get(uid, (None, -99))[1] <= SPD.window(tac, RG_HELD_S) else 0.0   # braced: stays braced (no flip)
    if dist(pos(e), pos(b)) <= RG_HIT_M and not tac.is_general(u):
        out[uid] = _g(uid, "attack", target=e["id"], run=True, on_target_lost="halt")
        tac.notes[uid] = "Rear guard: attacks %s in the rear of %s" % (e["id"], b["id"])
    elif dist(pos(u), pt) <= RG_SET_M + hy or dist(pos(u), pos(e)) <= RG_BRACE_M + hy:
        out[uid] = _hold(m, uid, e["id"], pos(e), now)
        tac.notes[uid] = "Rear guard: blocks the way of %s, faces it (phalanx)" % e["id"]
    else:
        out[uid] = _g(uid, "move", to=[pt[0], pt[1]], shape="line", face=[e["x"], e["z"]], run=True)
        tac.notes[uid] = "Rear guard: to (%.0f, %.0f) between %s and the rear of %s" % (pt[0], pt[1], e["id"], b["id"])
    taken.add(uid)


def missiles(tac, st, v, e, own, foes, taken, out):
    """C: missiles on the ground in range shoot the intruder (fire at will)."""
    new = []
    for u in own:
        uid = u["id"]
        if uid in taken or u.get("kind") in ("cav", "ship") or not _ground(tac, u) or _melee(u, foes):
            continue
        if tac.eff_role(u) not in CD.MISSILE_ROLES or _role(tac, u) in ("wall", "game_ai") or ammo_spent(u)                 or uid in (getattr(tac, "hands_off", None) or ()) or dist(pos(u), pos(e)) > tac.unit_range(u):
            continue
        out[uid] = _g(uid, "attack", target=e["id"], on_target_lost="halt")
        tac.notes[uid] = "Rear guard: shoots %s" % e["id"]
        taken.add(uid)
        if uid not in v["shoot"]:
            v["shoot"].add(uid)
            new.append(uid)
            if tac.cap("fire"):
                tac.extra_lines.append("o=%s,fire,1" % uid)
    if new:
        tac.log(LBL + "%s shoot%s %s" % (", ".join(new), "" if len(new) > 1 else "s", e["id"]))


def cavalry(tac, st, m, e, v, own, foes, taken, out):
    """D: riders at a cavalry or general intruder only by a street way into its rear; else they lurk as before."""
    if _kind(tac, e) == 2:
        return
    now, scm, b = st["tick"], SC._mem(tac), st["by_id"].get(v["b"])
    r = math.radians(e["bearing"]) if e.get("bearing") is not None else None   # its front: facing, else the blockade
    fv = (math.sin(r), math.cos(r)) if r is not None else (b["x"] - e["x"], b["z"] - e["z"]) if b else (0.0, 1.0)
    n = math.hypot(*fv) or 1.0
    front = {"id": "front", "x": e["x"] + 50.0 * fv[0] / n, "z": e["z"] + 50.0 * fv[1] / n}   # SN3a "pinner": arrive behind
    for u in sorted(own, key=lambda x: x["id"]):
        uid, rd = u["id"], m["ride"].get(u["id"])
        if uid not in taken and VR.VRIDER_RG_ON and VR.holds(tac, st, uid):   # VRIDER: the attack it wrote goes on, no route move
            out[uid] = VR.attack_group(tac, uid)
            taken.add(uid)
            continue
        if uid in taken or (rd and rd["tid"] != e["id"] and rd["tid"] in m["ep"]):
            continue
        sr = scm["rec"].get(uid)
        if not CD.is_rider(tac, u) or not SC.rider_ok(tac, st, u, riding=rd is not None) or (
                rd and (rd["tid"] != e["id"] or now - rd["t0"] > RG_RIDE_S)):
            m["ride"].pop(uid, None)
            continue
        if (sr and sr.get("ph") in ("fight", "out")) or _melee(u, [f for f in foes if f["id"] != e["id"]]):
            continue
        if rd is None or now - rd["plan"] >= RG_REPLAN_S:
            rt = SC.plan_route(tac, st, u, e, front)[0]
            if rt is None:
                m["ride"].pop(uid, None)
                _say(tac, v, ("lurk", uid), "cavalry %s lurks: no rear way to %s" % (uid, e["id"]))
                continue
            if rd is None:
                tac.log(LBL + "cavalry %s rides at %s from its rear via %s" % (uid, e["id"], rt["names"]))
                if sr:
                    SC._end(tac, scm, uid, now, "leaves its ride for the intruder %s (RG1)" % e["id"], home=None)
            rd = m["ride"][uid] = {"tid": e["id"], "t0": rd["t0"] if rd else now, "plan": now, "knots": rt["knots"], "k": 0}
        scm["bad"][uid] = now + 2                             # SN3a starts no ride of its own meanwhile
        K = rd["knots"]
        while rd["k"] < len(K) and dist(pos(u), K[rd["k"]]) <= RG_ARRIVE_M:
            rd["k"] += 1
        g, name = CR.off_front(e, pos(u)), "Rear guard cav %s" % uid
        if rd["k"] < len(K) and dist(pos(u), pos(e)) > CA.CA_FINAL_M:
            out[uid] = dict(SC._move(uid, K[rd["k"]]), name=name)
            tac.notes[uid] = "Rear guard: rides by street into the rear of %s" % e["id"]
        elif g is not None and g > CA.CA_SIDE_DEG:
            out[uid] = _g(uid, "attack", name=name, target=e["id"], run=True, on_target_lost="halt", cycle=False)
            VR.start(tac, st, uid, e["id"], out[uid])   # VRIDER: a started charge, kept until contact plus the melee time
            tac.notes[uid] = "Rear guard: charges %s from its rear (%.0f deg)" % (e["id"], g)
        else:
            out[uid] = dict(SC._move(uid, CA.side_pt(e, pos(u)) if g is not None and g < CA.CA_SIDE_DEG else CA.rear_pt(e)),
                            name=name)
            tac.notes[uid] = "Rear guard: rides round %s to its rear" % e["id"]
        taken.add(uid)


def open_rear(tac, st, blocks, own, foes):
    """F: on a new blockade or fall back: a free enemy with a street way into a blockade's rear past no own unit."""
    m, c, es = _mem(tac), tac.city, STR.edges(tac.city)
    sig = ((getattr(tac, "bb", None) or (None,))[0], (getattr(tac, "fb", None) or {}).get("n"),
           tuple(sorted(u["id"] for b in blocks for u in b)))
    if sig == m["sig"]:
        return
    m["sig"], m["guard"], m["open"] = sig, {}, {}
    mine = [u for u in own if _ground(tac, u)]
    occ = {c.node_at(u["x"], u["z"]) for u in mine} - {None}
    shut = {e["id"] for e in es if e["a"] in occ or e["b"] in occ or any(
        STR.edge_dist(e, pos(u)) <= max(8.0, (e.get("width") or 0.0) / 2.0) for u in mine)}
    en = sorted((e for e in SC.live(tac, st) if not held_front(tac, own, e)),   # inside only (outside: nearest knot)
                key=lambda e: (_kind(tac, e), e["id"]))
    skip = {x["id"] for b in blocks for x in b}
    for B in blocks:
        best = None
        for u in B:
            k = STR.locate(c, pos(u))
            near = [x for x in es if k and (k[1] in (x["a"], x["b"]) if k[0] == "n" else x["id"] == k[1])]
            for n in sorted({n for x in near for n in (x["a"], x["b"])} - occ - {k[1] if k and k[0] == "n" else None}):
                if (CR.off_front(u, tuple(c.nodes[n]["c"])) or 180.0) <= 90.0:
                    continue
                for e in en:
                    src = SC._src(c, pos(e))[1]
                    r = STR.path(c, src, n, shut) if src and not set(src) & occ else None
                    if r and r[0] <= RG_OPEN_MAX_M and (best is None or (_kind(tac, e), r[0]) < best[0]):
                        best = ((_kind(tac, e), r[0]), u, e, n, r[1])
        if best is None:
            continue
        (k, _L), u, e, n, way = best
        frm = way[-1]["frm"] if way else None
        via = ("n%d-n%d" % (frm, n)) if way else "n%d" % n
        g = _pick(tac, st, own, foes, skip, tuple(c.nodes[n]["c"]), False)
        what = {"choke": "the passage", "block": "the gate block", "square": "the square"}.get(_role(tac, u), "the line")
        if g is not None:
            skip.add(g["id"])
            m["guard"][g["id"]] = (e["id"], tuple(c.nodes[n]["c"]), tuple(c.nodes[frm]["c"]) if way else pos(e), n)
        tac.log(LBL + "open rear at %s %s: %s can %s in via %s; %s" % (
            what, u["id"], e["id"], "ride" if k < 2 else "walk", via,
            ("%s guards n%d" % (g["id"], n)) if g else "no free spear or pike unit to guard it"))
        m["open"][u["id"]] = "Open rear: %s %s can reach the rear of %s %s via %s; %s." % (
            KIND[k], e["id"], what, u["id"], via, ("rear guard %s at n%d" % (g["id"], n)) if g else "no rear guard free")


def guards(tac, st, m, foes, taken, out):
    """F: the posted rear guards go to their knot and face out along the open street."""
    by, now = st["by_id"], st["tick"]
    for uid, (eid, pt, face, n) in sorted(m["guard"].items()):
        u = by.get(uid)
        if uid in taken or u is None or not SC._alive(u):
            continue
        if _melee(u, foes):
            if _vil(tac):   # RG1 fix 09.12.: a village guard fights where it stands as rear guard (no owner flip with VIL1)
                f = min((f for f in foes if f["id"] != uid), key=lambda f: (dist(pos(u), pos(f)), f["id"]))
                out[uid] = _g(uid, "attack", target=f["id"], on_target_lost="halt")
                taken.add(uid)
            continue
        out[uid] = _hold(m, uid, eid, face, now) if dist(pos(u), pt) <= RG_SET_M else _g(
            uid, "move", to=[pt[0], pt[1]], shape="line", face=[face[0], face[1]], run=True)
        tac.notes[uid] = "Rear guard: guards the open rear at n%d against %s" % (n, eid)
        taken.add(uid)


def groups(tac, st, foes, groups, used):
    """Hook twai_tactics.siege_finish (siege defence, after SN3a): rear guard orders replace the old ones."""
    if not RG_ON or getattr(tac, "city", None) is None:
        return groups
    try:
        mine = _step(tac, st, [e for e in foes if SC._alive(e)], yields(groups))   # M4: the fall back wins
    except Exception as ex:                    # never break the siege defence
        tac.log(LBL + "error %r, old orders" % (ex,))
        return groups
    if not mine:
        return groups
    out = [dict(g, units=[x for x in g["units"] if x not in mine]) for g in groups]
    used |= set(mine)
    return [g for g in out if g["units"]] + [mine[k] for k in sorted(mine)]


def yields(groups):
    """M4: ids of the units whose group outranks RG1 in the claim order (twai_arbclaim.CLASSES): the walls-lost fall
    back and SHR1's mouth holders (FB_PREFIX). Empty with RG_FB_YIELD_ON off. Never raises."""
    if not RG_FB_YIELD_ON:
        return set()
    try:
        import twai_arbclaim as ACL
        mine = ACL.CLASSES[RG_CLS][0]
        return {x for g in groups or () for pre, cls in FB_PREFIX if str(g.get("name") or "").startswith(pre)
                and ACL.CLASSES[cls][0] > mine for x in g.get("units") or ()}
    except Exception:  # noqa
        return set()


def _step(tac, st, foes, yf=frozenset()):
    m, own, out, taken = _mem(tac), tac.own(st), {}, set()
    blocks = blockades(tac, st)
    act = scan(tac, st, blocks, own)
    m["hot"] = {x["id"] for _e, v in act for g in blocks if any(y["id"] == v["b"] for y in g) for x in g}
    open_rear(tac, st, blocks, own, foes)
    for e, v in act:
        foot(tac, st, m, e, v, blocks, own, foes, taken, out, yf)
    if RGL.RGL1_ON:
        RGL.tidy(tac, st)                                     # RGL1: loans whose RG1 job ended go back
    for e, v in act:
        missiles(tac, st, v, e, own, foes, taken, out)
        cavalry(tac, st, m, e, v, own, foes, taken, out)
    guards(tac, st, m, foes, taken, out)
    return out


def held_by(tac, uid, now):
    """PH1 (twai_phalanx.want): the enemy uid faces as rear guard this tick (phalanx on at once), else None."""
    h = (getattr(tac, "_rg", None) or {}).get("held", {}).get(uid)
    return h[0] if RG_ON and h and now - h[1] <= SPD.window(tac, RG_HELD_S) else None   # SPD1


def rear_ok(tac, u, e):
    """SN5a gate (CD.blocked): a cavalry or general intruder may be charged from more than CA_SIDE_DEG off its front."""
    g = CR.off_front(e, pos(u)) if RG_ON and e["id"] in ((getattr(tac, "_rg", None) or {}).get("ep") or {}) else None
    return g is not None and g > CA.CA_SIDE_DEG


def prio(tac, tg):
    """CD.targets: the attackers of a threatened blockade first."""
    hot = (getattr(tac, "_rg", None) or {}).get("hot") if RG_ON else None
    return [x for x in tg if x[1]["id"] in hot] + [x for x in tg if x[1]["id"] not in hot] if hot and tg else tg


def brief(tac):
    """Lines for Claude's briefing (siege defence): every open blockade rear."""
    return list(((getattr(tac, "_rg", None) or {}).get("open") or {}).values()) if RG_ON else []
