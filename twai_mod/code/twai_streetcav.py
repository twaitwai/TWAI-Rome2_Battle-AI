"""twai_streetcav.py - package SN3a (street cavalry), 2026-11-12. Siege defence: own cavalry rides over the game's street
net (twai_stadt.CityModel, ai_hint_polyline lines) into the rear or flank of enemy foot that our foot pins, fights 8 s,
pulls out to the previous street knot (not straight into the houses) and charges again (hit and run). Owner 12.11.
(Brundisium): "the cavalry could have used the streets in the north to hit the flank of my troops that fought the
phalanx". Old rule (twai_tactics.siege_step): siege cavalry never attacks spears, so it waited at the square.
Rules: a pinned spear or pike is a target only from behind or the flank; a free spear is never charged and its street is
never ridden; streets with enemy cavalry are not ridden; a free enemy cavalry unit within SC_CATCH_M ends the ride.
Hook: twai_tactics.Tactician.siege_finish, switch twai_tactics.STREETCAV_ON. No import of twai_tactics (no cycle).
plan_route(tac, st, u, t, pinner=None) is the planner SN3b (Claude street-net text and via directives) can reuse.
Fix 07.12. (battle A 20261207_011840, A1.2 54 order changes, ARB0b "move (110, 215), move (95, 35)" every 10 s): a
lurking rider (SN5a) whose retry found no route got no group on that one tick, so the old order ("Cavalry wait at the
square") went out, then the lurk hold again; now it keeps its lurk hold on that tick too (switch SC_LURK_KEEP_ON).
SN3a fix 09.12. (owner decision 09.12.): also in the village defence (switch SN3A_VIL_ON, hook twai_vilcity.finish):
riders inside the village or at a gap ride its street net into the rear of enemy foot our foot pins; a rider without a
route keeps its VIL1 order. SN3c's endgame general ride stays off there (VIL4h (d) and VIL5 own the general's hammer)."""
import math
import sys

import twai_cavdefence as CD   # SN5a: fall back reset, SN4b approach and lurk (switch CD.CD_ON)
import twai_cavroute as CR
import twai_dplthru as DT   # DPL6: a rider-heavy army with no way round the traps rides through them (switch DT.DPL6_ON)
import twai_meleecav as MCV   # MCAV1: melee cavalry stays in the melee (switch MCV.MCAV1_ON)
import twai_recharge as RCH   # RCH1: Attila riders wait for the charge recharge before the next charge (RCH.RCH1_ON)
import twai_route as RT
import twai_streetcav2 as SC2   # SN3c: no cap, stop rules, new targets, endgame general (switch SC2.SN3C_ON)
import twai_streets as STR
import twai_vrider as VR   # VRIDER: the melee time of a spear target is the SP2 5 s (VR.VRIDER_SPEAR_ON)

SC_CONTACT_M = STR.SN_CONTACT_M   # own foot this close to an enemy pins it (30 m)
SC_MAX_EXTRA_M = 450.0       # a ride may be this much longer than the straight line to the target
SC_MAX_RIDE_S = 90.0         # ... and take at most this long at run speed
SC_BEHIND_COS = 0.3          # arrival point seen from the target: at least ~73 deg away from the pinning own unit
SC_MOUTH_M = 30.0            # a free enemy in an open area closes the streets whose mouth is this close to it
SC_OWN_BLOCK_W = 40.0        # own foot on a street narrower than this (or in a narrow passage) closes it for the ride
SC_FOE_COST_M = STR.SN_FOE_COST_M  # a street with pinned enemies on it counts this much longer
SC_MELEE_S = 8               # seconds in melee, then pull out (as twai_exec.CYCLE_MELEE)
SC_HIT_M = 25.0              # this close to the target: melee has begun (as twai_exec.CYCLE_CONTACT)
SC_OUT_MAX_S = 15            # charge again at the latest this long after pulling out (as twai_exec.CYCLE_OUT_MAX)
SC_BACK_MIN_M = 40.0         # the pull-out knot is at least this far from the target
SC_CYCLES_MAX = 4            # charges per target, then back to the square (only with SN3c off: twai_streetcav2)
SC_CATCH_M = 60.0            # free enemy cavalry this close: the ride ends (old orders)
SC_LOSS_MAX = 0.3            # share of the men lost since the start of the ride: back to the square
SC_MEN_MIN = 0.5             # a rider needs at least this share of its first men
SC_TIRED = 4.0               # fatigue level (twai_fatigue 0..5) from which a unit does not start a ride
SC_TIRED_RIDE = 5.0          # fatigue level that ends a ride already under way (game test 110005: 4.0 ended every ride)
SC_RETRY_S = 30              # after an aborted or ended ride no new ride for this long
SC_REPLAN_S = 5              # an idle rider looks for a route this often
SC_LURK_KEEP_ON = True       # fix 07.12. (battle A): a lurking rider with no route keeps its lurk hold (no 1-tick flip)
SN3A_VIL_ON = True           # SN3a fix 09.12.: street cavalry in the village defence too (hook twai_vilcity.finish)
SC_VIL_MISSILE_PASS_ON = True  # SN3a fix 17.12. (owner): in a village own missile units on a street or ramp are no plug for own riders (only melee holders)
SC_TRY_N = 4                 # targets tried per rider and plan
RIDER_ROLES = ("shock_cav", "melee_cav", "missile_cav")   # roles of the unit json (no general, chariot, elephant)
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
dist, pos, is_spear = STR.dist, STR.pos, STR.Spread.spear   # is_spear(tac, e): spears or pikes (unit json, role)


def ename(e):
    return ("S%d" if e.get("kind") == "street" else "L%d") % e["id"]


def place(c, p):
    """Name of a point on the street net: n<node>, S<street> or L<passage>."""
    k = STR.locate(c, p)
    if k is None:
        return "(%.0f, %.0f)" % tuple(p)
    if k[0] == "n":
        return "n%d" % k[1]
    e = next((x for x in STR.edges(c) if x["id"] == k[1]), None)
    return ename(e) if e else "e%d" % k[1]


def _mem(tac):
    if getattr(tac, "_streetcav", None) is None:    # rec: uid -> ride; bad: uid -> no new ride before; why: last no-route
        tac._streetcav = {"rec": {}, "walker": RT.Walker(), "bad": {}, "why": {}}
    return tac._streetcav


def _alive(u):
    return u.get("men", 0) > 0 and not u.get("routing")


def live(tac, st):
    """Enemies inside the walls on the ground that fight."""
    c = tac.city
    return [e for e in st["units"] if e["side"] == "E" and _alive(e) and e.get("visible") is not False
            and e.get("kind") != "ship" and c.is_inside(e["x"], e["z"]) is True and tac.elevated(e) is not True]


def foot(tac, u):
    """Own melee or missile foot (no cavalry, general, elephant, ship)."""
    r = tac.db.role_of(u)
    return (u.get("kind") != "cav" and r not in CAV_ROLES + ("elephant", "artillery", "ship")
            and not tac.is_general(u) and _alive(u))


def pinners(tac, own, e):
    return [a for a in own if foot(tac, a) and tac.elevated(a) is not True and dist(pos(a), pos(e)) <= SC_CONTACT_M]


def is_foe_cav(tac, e):
    return e.get("kind") == "cav" or tac.foe_role(e) in CAV_ROLES


def free_spear(tac, own, e):
    return is_spear(tac, e) and not is_foe_cav(tac, e) and not pinners(tac, own, e)


def free_cav(tac, own, e):
    return is_foe_cav(tac, e) and tac.is_free_cav(e, own)


def rider_ok(tac, st, u, riding=False):
    """Non-general cavalry with enough men, not tired, inside on the ground, not withdrawn, no Claude directive.
    riding: a unit already on its ride (losses and fatigue are checked by the ride itself: then it rides back)."""
    if u.get("side") != "A" or not _alive(u) or tac.is_general(u) or tac.eff_role(u) not in RIDER_ROLES:
        return False
    if not riding and u["men"] < SC_MEN_MIN * max(u["men"], tac.init_men.get(u["id"], 0)):
        return False
    lv = tac.fatigue.level(u["id"]) if getattr(tac, "fatigue", None) is not None else None
    if not riding and lv is not None and lv >= SC_TIRED:
        return False
    if tac.city.is_inside(u["x"], u["z"]) is not True or tac.elevated(u) is True:
        return False
    if u["id"] in getattr(tac, "withdrawn", ()) or u["id"] in getattr(tac, "sally", ()):
        return False
    d = getattr(tac, "directives", {}).get(u["id"])
    return not (d and len(d) > 1 and d[1] is not None and d[1] >= st["tick"])


def _src(c, p):
    k = STR.locate(c, p)
    if k is None:
        return None, {}
    if k[0] == "n":
        return k, {k[1]: 0.0}
    e = next(x for x in STR.edges(c) if x["id"] == k[1])
    return k, {e["a"]: dist(p, c.nodes[e["a"]]["c"]), e["b"]: dist(p, c.nodes[e["b"]]["c"])}


def _village(tac):
    m = sys.modules.get("twai_vilcity")
    return bool(m and m.inside(tac))


def own_plugs(tac, own, c, skip_missiles=False):
    """{edge id: "own foot"}: the narrow streets and passages (under SC_OWN_BLOCK_W) where own foot stands. skip_missiles
    (SC_VIL_MISSILE_PASS_ON, village only): missile foot is no plug, only the melee holders (they step aside, owner 17.12.)."""
    mf = ("missile_inf", "javelin_inf")
    mine = {}
    for a in (x for x in own if foot(tac, x) and not (skip_missiles and tac.db.role_of(x) in mf)):
        for e in STR.edges(c):
            w = e.get("width") or 0.0
            if (e.get("kind") != "street" or w < SC_OWN_BLOCK_W) and STR.edge_dist(e, pos(a)) <= max(8.0, w / 2.0):
                mine[e["id"]] = "own foot"
    return mine


def closed(tac, st, t):
    """(edge ids not ridden {id: why}, extra metres {id: m}): free enemy spears and enemy cavalry close their street (or
    the street mouths next to them in an open area), own foot closes a narrow street, pinned enemies cost extra."""
    c, own = tac.city, tac.own(st)
    es, bad, extra = STR.edges(c), {}, {}

    def mark(f, why, into):
        k = STR.locate(c, pos(f))
        if k is None:
            return
        if k[0] == "e":
            into[k[1]] = why
            return
        for e in es:
            if k[1] in (e["a"], e["b"]) and STR.edge_dist(e, pos(f)) <= SC_MOUTH_M:
                into[e["id"]] = why
    for f in live(tac, st):
        if f["id"] == t["id"]:
            continue
        if free_cav(tac, own, f):
            mark(f, "enemy cavalry", bad)
        elif free_spear(tac, own, f):
            mark(f, "free spear", bad)
        else:
            k = STR.locate(c, pos(f))
            if k is not None and k[0] == "e":
                extra[k[1]] = SC_FOE_COST_M
    mine = own_plugs(tac, own, c, SC_VIL_MISSILE_PASS_ON and _village(tac))   # SN3a fix 17.12.: missile foot passes in a village
    return bad, mine, extra


def _ways(c, src, t, avoid, extra):     # SN4: moved to twai_cavroute.ways
    return CR.ways(c, src, STR.locate(c, pos(t)), avoid, extra)


def plan_route(tac, st, u, t, pinner=None):
    """Street route for own unit u into the rear or flank of enemy t (pinner: the own unit that holds t; None = any side).
    Returns (route, why): route {"knots" [(x, z)], "nodes" [node ids], "names" "n35-n23-n40-n20", "edges" [S/L names],
    "L" metres, "direct" metres, "ride_s", "arrive" (x, z)} or None with the reason ("free spear on S1", ...).
    DPL6 (owner 21.12.): no route for a rider of a rider-heavy army with the trap streets closed: once more with them open, the
    way with the fewest trap items (route["thru"] = their ids), logged and marked so that replan does not end the ride."""
    best, why = _plan_route(tac, st, u, t, pinner)
    if best is None and DT.heavy(tac, st) and tac.eff_role(u) in CAV_ROLES:
        with CR.DPC.lift():
            b2, w2 = _plan_route(tac, st, u, t, pinner)
        if b2 is not None and b2.get("thru"):
            DT.note(tac, st, u["id"], tac.city, None, b2["thru"])
            return b2, w2
    return best, why


def _plan_route(tac, st, u, t, pinner=None):
    c = tac.city
    key, src = _src(c, pos(u))
    if not src:
        return None, "not on the street net"
    bad, mine, extra = closed(tac, st, t)
    spd = STR.Spread.speed(tac, u)
    direct, tp = dist(pos(u), pos(t)), pos(t)
    cands, why, beh = [], "no street to %s" % t["id"], []
    for cost, es, last in sorted(_ways(c, src, t, set(bad) | set(mine), extra), key=lambda w: w[0]):
        first = c.nodes[es[0]["frm"]]["c"] if es and src.get(es[0]["frm"], 0.0) > RT.RT_KNOT_MIN_M else None
        K = RT.knots(c, es, first, last_node=last) if es else []
        if not K:
            n = next(iter(src))
            K = [tuple(c.nodes[n]["c"])]
        a = K[-1]
        if pinner is not None:
            v1, v2 = (a[0] - tp[0], a[1] - tp[1]), (pinner["x"] - tp[0], pinner["z"] - tp[1])
            n1, n2 = math.hypot(*v1), math.hypot(*v2)
            if n1 > 1.0 and n2 > 1.0 and (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2) > SC_BEHIND_COS:
                why = "no street behind %s" % t["id"]
                beh.append(why)
                continue
        L = dist(pos(u), K[0]) + sum(dist(K[i], K[i + 1]) for i in range(len(K) - 1)) + dist(a, tp)
        L += CR.DPC.way_m(c, es, spd)   # DPL3c: barricade break time as metres of ride (before the length limits)
        if L - direct > SC_MAX_EXTRA_M or L / max(1.0, spd) > SC_MAX_RIDE_S:
            why = "too long (%.0f m, %.0f s)" % (L, L / max(1.0, spd))
            continue
        nodes = ([es[0]["frm"]] + [e["to"] for e in es]) if es else list(src)[:1]
        cands.append({"knots": K, "nodes": nodes, "names": "-".join("n%d" % n for n in nodes),
                      "edges": [ename(e) for e in es], "L": L, "direct": direct, "ride_s": L / max(1.0, spd),
                      "arrive": a, "cost": cost, "thru": CR.DPC.thru_ids(c, es)})
    best, why = CR.pick(tac, st, t, cands, why)     # SN4: lowest score (switch off: the shortest)
    if best is None and not cands and (bad or mine or beh):    # name what closes the shortest way (SN3a fix 17.12.: own plugs and the behind rule too)
        free = sorted(_ways(c, src, t, set(mine), extra), key=lambda w: w[0])   # the shortest way round the own plugs: what the enemy closes
        hit = [bad[e["id"]] + " on " + ename(e) for e in (free[0][1] if free else []) if e["id"] in bad]
        free0 = sorted(_ways(c, src, t, set(), extra), key=lambda w: w[0])   # the shortest way at all: which own plugs sit on it
        hit += [mine[e["id"]] + " on " + ename(e) for e in (free0[0][1] if free0 else []) if e["id"] in mine]
        if beh:
            hit.append("behind rule on %d way(s)" % len(beh))
        if hit:
            why = ", ".join(hit) + ("; " + why if why.startswith("too long") else "")
    return best, why


def targets(tac, st, own):
    """Enemy foot inside that own foot pins: [(enemy, pinner)], first those that fight our phalanx (pikes, spears), then
    other line foot, then missiles; within that where we lose most (own share of men minus the enemy's)."""
    out = []
    for e in live(tac, st):
        if is_foe_cav(tac, e) or e.get("general") or tac.foe_role(e) in ("elephant", "artillery"):
            continue
        ps = pinners(tac, own, e)
        if not ps:
            continue
        p = min(ps, key=lambda a: dist(pos(a), pos(e)))
        r = tac.db.role_of(p)
        rank = 0 if r in ("pike_inf", "spear_inf") else (2 if r in ("missile_inf", "javelin_inf") else 1)
        share = lambda x: x["men"] / float(max(1, x["men"], tac.init_men.get(x["id"], 0)))
        out.append((rank, share(p) - share(e), e, p))
    out.sort(key=lambda x: (x[0], x[1], x[2]["id"]))
    tg = [(e, p) for _r, _s, e, p in out]
    cb = sys.modules.get("twai_citycounter")   # CTY1b: the city board's counter-attack target first (lazy, no cycle)
    return cb.prefer(tac, st, tg) if cb is not None and cb.CTY1B_ON else tg


def _move(uid, p):   # a free move (one street stretch per order, as twai_route.Walker)
    return {"name": "Street cav %s" % uid, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": True, "free_form": True}


def _attack(uid, tid):
    return {"name": "Street cav %s" % uid, "units": [uid], "task": "attack", "target": tid, "run": True,
            "on_target_lost": "halt", "cycle": False}


def groups(tac, st, foes, groups, used):
    """Hook (siege defence, after the fall back override): orders of the street riders replace their old orders."""
    try:
        mine = _step(tac, st)
    except Exception as ex:                    # never break the siege defence
        tac.log("Street cav: error %r, old orders" % (ex,))
        return groups
    if not mine:
        return groups
    out = [dict(g, units=[x for x in g["units"] if x not in mine]) for g in groups]
    out = [g for g in out if g["units"]] + list(mine.values())
    used |= set(mine)
    return out


def _end(tac, m, uid, now, text=None, home=False):
    r = m["rec"].pop(uid, None)
    m["walker"].drop(uid)
    m["bad"][uid] = now + (0 if home is None else SC_RETRY_S)
    if text:
        tac.log("Street cav: %s %s" % (uid, text))
    if home and r:
        k = max(0, r.get("k", len(r["knots"])))
        back = list(reversed(r.get("pre", []) + r["knots"][:k])) + [tuple(r["start"])]   # pre: SN4 replan
        m["rec"][uid] = {"ph": "home", "knots": back, "k": 0, "t": now, "tid": None}


def _step(tac, st):
    m, c, now = _mem(tac), tac.city, st["tick"]
    own, by = tac.own(st), st["by_id"]
    foes_in = live(tac, st)
    mine = {}
    CD.tick(tac, st, m)                          # SN5a: a new fall back line resets the rides
    for uid, r in list(m["rec"].items()):
        u = by.get(uid)
        if u is None or not (rider_ok(tac, st, u, riding=True) or SC2.keeps(tac, st, u, r)):   # SN3c: the general
            _end(tac, m, uid, now, "is no rider any more (gone, withdrawn, on the wall or a directive), ride ended")
            continue
        g = _rider(tac, st, m, u, r, own, foes_in)
        if g is not None:
            mine[uid] = g
    taken = {r.get("tid") for r in m["rec"].values()}
    tg0 = None
    for u in sorted(own, key=lambda x: x["id"]):
        uid = u["id"]
        if uid in m["rec"] or m["bad"].get(uid, -1) > now or not rider_ok(tac, st, u):
            g = None if uid in m["rec"] else CD.lurk(tac, st, m, u)     # SN5a: a lurking rider holds
            if g is not None:
                mine[uid] = g
            continue
        if any(dist(pos(u), pos(e)) <= SC_HIT_M * 1.4 for e in foes_in):
            continue                            # already in melee: the old orders
        tg0 = CD.targets(tac, st, own, targets(tac, st, own)) if tg0 is None else tg0   # SN5a: front, SN4b fit
        if not tg0:
            continue
        tg = [x for x in tg0 if x[0]["id"] not in taken] + [x for x in tg0 if x[0]["id"] in taken]
        why = None
        for e, p in tg[:SC_TRY_N]:
            rt, w = plan_route(tac, st, u, e, p)
            if rt is not None:
                break
            why = why or "%s for %s" % (w, e["id"])
        else:
            m["bad"][uid] = now + SC_REPLAN_S
            if why and m["why"].get(uid) != why:
                m["why"][uid] = why
                tac.log("Street cav: %s no route (%s)" % (uid, why))
            g = CD.lurk(tac, st, m, u) if SC_LURK_KEEP_ON else None   # fix 07.12.: a lurk holds on (no old order)
            if g is not None:
                mine[uid] = g
            continue
        m["why"].pop(uid, None)
        taken.add(e["id"])
        m["walker"].start(uid, e["id"], rt["knots"], now)
        m["rec"][uid] = r = {"ph": "ride", "tid": e["id"], "pin": p["id"], "knots": rt["knots"], "k": 0, "t": now,
                             "men0": u["men"], "cyc": 1, "hit": None, "start": pos(u)}
        tac.log("Street cav: %s rides %s (%.0f m, %.0f s, straight %.0f m) into the rear of %s (fights %s)" % (
            uid, rt["names"], rt["L"], rt["ride_s"], rt["direct"], e["id"], p["id"]))
        CR.note(tac, uid, e, rt)
        g = _rider(tac, st, m, u, r, own, foes_in)
        if g is not None:
            mine[uid] = g
    if sys.modules.get("twai_vilcity") and sys.modules["twai_vilcity"].inside(tac):
        return mine   # SN3a fix 09.12.: in a village VIL4h (d) and VIL5 own the general's endgame hammer
    return SC2.endgame(tac, st, m, own, foes_in, mine)   # SN3c: endgame general


def _rider(tac, st, m, u, r, own, foes_in):
    """One order for a rider with a record (ride, fight, out, home); None: the record ended (old orders)."""
    uid, now, by, c = u["id"], st["tick"], st["by_id"], tac.city
    if r["ph"] == "home":
        K = r["knots"]
        while r["k"] < len(K) and dist(pos(u), K[r["k"]]) <= RT.Walker.arrive_m(STR.Spread.speed(tac, u)):
            r["k"] += 1
        if r["k"] >= len(K) or now - r["t"] > SC_MAX_RIDE_S:
            m["rec"].pop(uid, None)
            return None
        tac.notes[uid] = "Street cav: rides back by street to (%.0f, %.0f)" % K[-1]
        return _move(uid, K[r["k"]])
    cat = [e for e in foes_in if free_cav(tac, own, e) and dist(pos(u), pos(e)) <= SC_CATCH_M]
    if cat:
        _end(tac, m, uid, now, "breaks off: free enemy cavalry %s %.0f m away, old orders" % (
            cat[0]["id"], dist(pos(u), pos(cat[0]))))
        return None
    lv = tac.fatigue.level(uid) if getattr(tac, "fatigue", None) is not None else None
    if u["men"] < (1.0 - SC_LOSS_MAX) * r["men0"] or (lv is not None and lv >= SC_TIRED_RIDE):
        _end(tac, m, uid, now, "rides back by street (%s)" % ("fatigue" if u["men"] >= (1.0 - SC_LOSS_MAX) * r["men0"] else "losses"), home=True)
        return _rider(tac, st, m, u, m["rec"][uid], own, foes_in) if uid in m["rec"] else None
    s = SC2.stop(tac, st, m, u, r, own, foes_in)   # SN3c: crowd, two sides, exits closed
    if s is not False:
        return s
    t = by.get(r["tid"])
    if t is None or not _alive(t):
        return SC2.retarget(tac, st, m, u, r, own, foes_in)   # SN3c: next target (switch off: new plan)
    if not pinners(tac, own, t) and dist(pos(u), pos(t)) > SC_HIT_M:
        _end(tac, m, uid, now, "target %s is no longer pinned, no charge (%s)" % (
            t["id"], "free spear" if is_spear(tac, t) else "free"), home=None)
        return None
    if r["ph"] == "ride":
        if CR.replan(tac, st, u, t, r, m["walker"]) == "end":        # SN4: forbidden arrival, no allowed way
            return CD.lurk_start(tac, st, m, u, r) if CD.CD_ON else _end(tac, m, uid, now)   # SN5a: lurk
        got, fl = [], (foes_in if any(f["id"] == t["id"] for f in foes_in) else foes_in + [t])  # target in a gate
        res = m["walker"].order(tac, st, u, fl, lambda g, why: got.append(dict(g, cycle=False)),
                                "Street cav %s" % uid, STR.Spread.speed(tac, u), label="Street cav",
                                shun=lambda f: free_spear(tac, own, f) or is_foe_cav(tac, f),
                                final=CD.final if CD.CD_ON else None,   # SN5a: SN4b final approach
                                roll=not CR.CR_ON)                      # VIL5 fix: SN4 replans this ride
        r["k"] = (m["walker"].rec.get(uid) or r)["k"]
        if res in ("stuck", "gone"):
            _end(tac, m, uid, now, "ride given up (%s), old orders" % res)
            return None
        if res == "strike":
            r["ph"], r["k"] = "fight", len(r["knots"])
            m["walker"].drop(uid)
        tac.notes[uid] = "Street cav: rides to the rear of %s" % t["id"]
        return got[-1] if got else _attack(uid, t["id"])
    d = dist(pos(u), pos(t))
    if r["ph"] == "out":
        done = dist(pos(u), r["out"]) <= RT.Walker.arrive_m(STR.Spread.speed(tac, u)) or now - r["out_t"] > SC_OUT_MAX_S
        if done and not RCH.ready(r["out_t"], now):   # RCH1: at the out point, the charge bonus is not back: it waits
            if r.get("rch_said") != r["out_t"]:
                r["rch_said"] = r["out_t"]
                tac.log(RCH.line(uid, r["out_t"], now, "(street out point)"))
            tac.notes[uid] = "Street cav: waits at %s for the charge bonus" % place(c, r["out"])
            return _move(uid, r["out"])
        if done:
            r["ph"], r["hit"] = "fight", None
            tac.log("Street cav: %s charges %s again from %s (cycle %d)" % (uid, t["id"], place(c, pos(u)), r["cyc"]))
        else:
            tac.notes[uid] = "Street cav: pulls out to %s for a new charge on %s" % (place(c, r["out"]), t["id"])
            return _move(uid, r["out"])
    if d <= SC_HIT_M:
        if r["hit"] is None:
            r["hit"] = now
        elif now - r["hit"] >= VR.sc_melee_s(tac, st, t, SC_MELEE_S) and not MCV.stays(tac, u):   # MCAV1: melee cavalry stays in the melee
            if SC2.capped(tac, u, r):        # SN3c: no cap (switch off: SC_CYCLES_MAX)
                _end(tac, m, uid, now, "%d charges on %s done, rides back by street" % (r["cyc"], t["id"]), home=True)
                return _rider(tac, st, m, u, m["rec"][uid], own, foes_in) if uid in m["rec"] else None
            K = r["knots"]
            r["out"] = next((k for k in reversed(K) if dist(k, pos(t)) >= SC_BACK_MIN_M), K[0])
            r["ph"], r["out_t"], r["cyc"] = "out", now, r["cyc"] + 1
            tac.log("Street cav: %s pulls out to %s at (%.0f, %.0f) (cycle %d)" % (
                uid, place(c, r["out"]), r["out"][0], r["out"][1], r["cyc"]))
            tac.notes[uid] = "Street cav: pulls out to %s" % place(c, r["out"])
            return _move(uid, r["out"])
    g = CD.charge(tac, st, u, t, r)              # SN5a: no charge into a spear front (SN4b rear point)
    if g is not None:
        return g
    tac.notes[uid] = "Street cav: charges %s from the rear (cycle %d)" % (t["id"], r["cyc"])
    return _attack(uid, t["id"])
