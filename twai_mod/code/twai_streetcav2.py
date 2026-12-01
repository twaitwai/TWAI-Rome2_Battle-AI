"""twai_streetcav2.py - package SN3c (street cavalry repeats), 2026-11-16. Follow-up of SN3a (twai_streetcav.py).
A. No fixed cap of SC_CYCLES_MAX charges: a street rider cycles (8 s melee, out to the last knot, again) until a stop
   rule fires. When its target breaks it rides on to a new target (same SN3a/SN4/SN4b/SN5a/RG1 target list and route
   planner); losses still count from the start of the first ride.
B. Stop rules (below): many enemies near the rider, enemies on two sides, every street exit of its knot held by enemy
   foot, no further target. After a stop the rider holds at CD.safe_knot (SN5a lurk) and tries again after SC_RETRY_S.
   Fatigue (start < 4, stop at 5) and losses (30 % of the ride start) stay the SN3a rules in twai_streetcav._rider.
C. Endgame general (settlement / city defence, GU1 hold profile, NG1: no general = nothing): when the fall back reached
   the square (last line), the general leaves the square by an SN3a street route into the rear or flank of an enemy that
   our foot pins and does the same hammer cycle until the battle ends. He may be risked (no loss or crowd stop), but he
   never charges a spear front (same route, SN4b final approach and SN5a charge check); without such a way he holds the
   square. Riders on a sally (tac.sally, SN5b) and units under a Claude directive are never taken.
Hooks: twai_streetcav._step (general record, endgame start) and _rider (stop, new target, cap). Switch SN3C_ON."""
import math

import twai_cavdefence as CD
import twai_cavroute as CR
import twai_genfind as GN
import twai_giveup as GU
import twai_streets as STR

SN3C_ON = True          # switch SN3c. EXCEPTION (owner 16.11.): built ON for his next game test (G-SN3c).
SC2_CROWD_M = 40.0      # stop: this many enemies (SC2_CROWD_N) this near the rider, its own target not counted ...
SC2_CROWD_N = 3         # ... (a rear charge into a line has the target plus one or two neighbours: that goes on)
SC2_SIDE_M = 50.0       # stop: two enemies this near (its target or enemies our foot does not pin; pinned neighbours of
#                         the target in their line do not count) ...
SC2_SIDE_DEG = 120.0    # ... at least this far apart as seen from the rider: enemies on two sides, it gets surrounded
SC2_EXIT_M = 30.0       # an exit of the rider's knot is held when free enemy foot (not pinned by our foot, as SN3a
#                         closed(): pinned enemies only cost extra) stands this near its mouth; every exit held: shut in
SC2_NEAR_M = 60.0       # a new target this near without a street between (same open area) is charged straight, only
#                         from its rear or flank (SC_BEHIND_COS from its pinner); SN4b/SN5a still check a spear front
SC2_HOLD_M = 40.0       # endgame general: farther than this from the square centre he rides back to it, else he halts
SC2_GEN_RIDE_S = 120    # endgame general: no first hit this long after the ride start (90 s ride + 30 s SN4b hold):
#                         no rear or flank charge, back to the square
SC2_LOG_S = 20          # the same "holds the square" reason is logged at most this often
LBL = "Street cav: "


def _sc():
    import twai_streetcav as SC    # here, not at the top: twai_streetcav imports this module
    return SC


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def pos(u):
    return (u["x"], u["z"])


# ---------------------------------------------------------------- A: no cap
def capped(tac, u, r):
    """SC._rider after SC_MELEE_S s of melee: True = the old cap of SC_CYCLES_MAX charges ends the ride (switch off)."""
    SC = _sc()
    if r["cyc"] < SC.SC_CYCLES_MAX:
        return False
    if not SN3C_ON:
        return True
    tac.log(LBL + "%s cycle %d on %s (no cap)" % (u["id"], r["cyc"] + 1, r["tid"]))
    return False


def _near(u, e, p):
    """A new target within SC2_NEAR_M in the rider's own open area (no street between): charged straight when the rider
    stands behind or beside it as seen from its pinner p (SC_BEHIND_COS, as the arrival of an SN3a route)."""
    SC, me, tp = _sc(), pos(u), pos(e)
    v1, v2 = (me[0] - tp[0], me[1] - tp[1]), (p["x"] - tp[0], p["z"] - tp[1])
    n1, n2 = math.hypot(*v1), math.hypot(*v2)
    if n1 > SC2_NEAR_M or n1 < 1.0 or n2 < 1.0:
        return False
    return (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2) <= SC.SC_BEHIND_COS


def retarget(tac, st, m, u, r, own, foes_in):
    """SC._rider: the target routs or is gone. Switch on: a route to the next target (losses still from the first ride
    start); none: stop (general: back to the square). Switch off: the old end (new plan next tick)."""
    SC, uid, now, old = _sc(), u["id"], st["tick"], r["tid"]
    if not SN3C_ON:
        SC._end(tac, m, uid, now, "target %s routs or is gone, new plan" % old, home=None)
        return None
    taken = {x.get("tid") for k, x in m["rec"].items() if k != uid}
    tg = [x for x in CD.targets(tac, st, own, SC.targets(tac, st, own)) if x[0]["id"] not in taken]
    pre = r.get("pre", []) + list(r["knots"][:max(0, min(r.get("k", 0), len(r["knots"])))])  # way home
    for e, p in tg[:SC.SC_TRY_N]:
        rt, w = SC.plan_route(tac, st, u, e, p)
        if rt is None and not _near(u, e, p):
            continue
        n = {"ph": "ride" if rt else "fight", "tid": e["id"], "pin": p["id"], "knots": rt["knots"] if rt else
             r["knots"], "k": 0 if rt else len(r["knots"]), "t": now, "men0": r["men0"], "cyc": 1, "hit": None,
             "start": r["start"], "pre": pre if rt else r.get("pre", [])}
        if r.get("gen"):
            n["gen"] = True
        m["rec"][uid] = n
        m["walker"].drop(uid)
        if rt:
            m["walker"].start(uid, e["id"], rt["knots"], now)
            CR.note(tac, uid, e, rt)
        tac.log(LBL + "%s new target %s after %s broke (%s)" % (
            uid, e["id"], old, "%s, %.0f m" % (rt["names"], rt["L"]) if rt else "near, from its rear or flank"))
        return SC._rider(tac, st, m, u, n, own, foes_in)
    if r.get("gen"):
        SC._end(tac, m, uid, now, "endgame: %s broke, no further target, rides back to the square" % old, home=True)
        return SC._rider(tac, st, m, u, m["rec"][uid], own, foes_in) if uid in m["rec"] else None
    return _back(tac, st, m, u, own, foes_in, "%s broke and no other target has a way" % old)


# ---------------------------------------------------------------- B: stop rules
def _exits(tac, u, foes, tid=None, own=()):
    """(knot id, held?) of the rider's knot: every street leaving it has free enemy foot (not tid, not pinned by own
    foot) within SC2_EXIT_M of its mouth."""
    c = tac.city
    k = STR.locate(c, pos(u))
    if k is None:
        return None, False
    es = STR.edges(c)
    if k[0] == "e":
        e = next((x for x in es if x["id"] == k[1]), None)
        if e is None:
            return None, False
        n = min((e["a"], e["b"]), key=lambda i: dist(pos(u), c.nodes[i]["c"]))
    else:
        n = k[1]
    o = c.nodes[n]["c"]
    mouths = []
    for e in es:
        if n not in (e["a"], e["b"]):
            continue
        q = c.nodes[e["b"] if e["a"] == n else e["a"]]["c"]
        L = dist(o, q)
        f = min(SC2_EXIT_M, 0.5 * L) / L if L > 1.0 else 0.0
        mouths.append((o[0] + (q[0] - o[0]) * f, o[1] + (q[1] - o[1]) * f))
    SC = _sc()
    ft = [f for f in foes if f["id"] != tid and not SC.is_foe_cav(tac, f) and not SC.pinners(tac, own, f)]
    held = bool(mouths) and all(any(dist(p, pos(f)) <= SC2_EXIT_M for f in ft) for p in mouths)
    return n, held


def why_stop(tac, st, u, r, foes_in):
    """The stop rule that fires for a street rider (text) or None."""
    me, tid = pos(u), r.get("tid")
    near = [e for e in foes_in if e["id"] != tid and dist(me, pos(e)) <= SC2_CROWD_M]
    if len(near) >= SC2_CROWD_N:
        return "%d enemies within %.0f m" % (len(near), SC2_CROWD_M)
    own = tac.own(st)
    side = [e for e in foes_in if 1.0 < dist(me, pos(e)) <= SC2_SIDE_M
            and (e["id"] == tid or not _sc().pinners(tac, own, e))]
    for i, a in enumerate(side):
        for b in side[i + 1:]:
            va, vb = (a["x"] - me[0], a["z"] - me[1]), (b["x"] - me[0], b["z"] - me[1])
            cos = (va[0] * vb[0] + va[1] * vb[1]) / (math.hypot(*va) * math.hypot(*vb))
            if cos <= math.cos(math.radians(SC2_SIDE_DEG)):
                return "enemies on two sides within %.0f m (%s, %s)" % (SC2_SIDE_M, a["id"], b["id"])
    n, held = _exits(tac, u, foes_in, tid, own)
    if held:
        return "every street exit of knot %d held by enemy foot" % n
    return None


def stop(tac, st, m, u, r, own, foes_in):
    """SC._rider after the loss and fatigue check: False = ride on; else the order after the stop (or None)."""
    if not SN3C_ON or r.get("gen") or r["ph"] == "home":
        return False
    why = why_stop(tac, st, u, r, foes_in)
    return False if why is None else _back(tac, st, m, u, own, foes_in, why)


def _back(tac, st, m, u, own, foes_in, why):
    """End the ride: hold at the nearest safe knot (SN5a lurk) until the SN3a retry time is over; no safe knot (or SN5a
    off): back by street to the ride start."""
    SC, uid, now = _sc(), u["id"], st["tick"]
    p, kn = CD.safe_knot(tac, st, u, CD.enemies(st)) if CD.CD_ON else (None, None)
    if p is None:
        SC._end(tac, m, uid, now, "stops: %s, back by street" % why, home=True)
        return SC._rider(tac, st, m, u, m["rec"][uid], own, foes_in) if uid in m["rec"] else None
    SC._end(tac, m, uid, now)
    CD._mem(tac)["lurk"][uid] = {"pt": p, "kn": kn}
    tac.log(LBL + "%s stops: %s, back to knot %s" % (uid, why, kn if kn is not None else "(%.0f, %.0f)" % p))
    tac.notes[uid] = "Street cav: stopped (%s), holds at knot %s" % (why, kn)
    return CD._hold(uid, p)


# ---------------------------------------------------------------- C: endgame general
def gen_ok(tac, st, u):
    """The general may hammer: switch on, GU1 hold profile, NG1 has a general, the fall back reached the square, he is
    inside on the ground, not on a sally, withdrawn or hands off, no Claude directive."""
    if not SN3C_ON or u is None or not tac.is_general(u) or not _sc()._alive(u):
        return False
    if not GU.hold_profile(tac) or GN.no_general(tac, st):
        return False
    fr = CD.front(tac)
    if fr is None or not fr[2]:
        return False
    if tac.city.is_inside(u["x"], u["z"]) is not True or tac.elevated(u) is True:
        return False
    if any(u["id"] in (getattr(tac, k, None) or ()) for k in ("sally", "withdrawn", "hands_off")):
        return False
    d = getattr(tac, "directives", {}).get(u["id"])
    return not (d and len(d) > 1 and d[1] is not None and d[1] >= st["tick"])


def keeps(tac, st, u, r):
    """SC._step: a running record of the general stays while gen_ok holds. A ride without a hit after SC2_GEN_RIDE_S
    (SN4b holds before a spear front, no rear point on the streets) turns into the way back: he holds the square."""
    if not (r.get("gen") and gen_ok(tac, st, u)):
        return False
    SC, now = _sc(), st["tick"]
    if r["ph"] in ("ride", "fight") and r.get("hit") is None and r.get("cyc", 1) == 1 and now - r["t"] > SC2_GEN_RIDE_S:
        m, tid = SC._mem(tac), r["tid"]
        SC._end(tac, m, u["id"], now, "endgame: no rear or flank charge on %s in %d s, rides back to the square" % (
            tid, SC2_GEN_RIDE_S), home=True)
        h = m["rec"].get(u["id"])
        if h is None:
            return False
        r.clear()                  # SC._step goes on with this record object: it becomes the way home
        r.update(h)
        m["rec"][u["id"]] = r
    return True


def _hold_square(tac, st, m, g, why):
    SC, c, uid, now = _sc(), tac.city, g["id"], st["tick"]
    said = m.setdefault("gsaid", {})
    if said.get("why") != why or now - said.get("t", -99) >= SC2_LOG_S:
        said.update(why=why, t=now)
        tac.log(LBL + "endgame: general %s holds the square (%s)" % (uid, why))
    tac.notes[uid] = "Street cav: endgame, holds the square (%s)" % why
    pl = tuple(c.plaza)
    if dist(pos(g), pl) > SC2_HOLD_M:
        return SC._move(uid, pl)
    return {"name": "Street cav %s" % uid, "units": [uid], "task": "halt"}


def endgame(tac, st, m, own, foes_in, mine):
    """SC._step, last: start the general's hammer ride (or hold the square). Returns mine (uid -> group)."""
    SC = _sc()
    g = next((u for u in own if tac.is_general(u)), None)
    if g is None or g["id"] in m["rec"] or g["id"] in mine or not gen_ok(tac, st, g):
        return mine
    uid, now = g["id"], st["tick"]
    if any(dist(pos(g), pos(e)) <= SC.SC_HIT_M * 1.4 for e in foes_in):
        return mine                                  # in melee at the square: his old orders, he fights
    if m["bad"].get(uid, -1) > now:
        mine[uid] = _hold_square(tac, st, m, g, m.get("gsaid", {}).get("why") or "waits for the next ride")
        return mine
    lv = tac.fatigue.level(uid) if getattr(tac, "fatigue", None) is not None else None
    if lv is not None and lv >= SC.SC_TIRED:
        mine[uid] = _hold_square(tac, st, m, g, "too tired to ride")
        return mine
    taken = {r.get("tid") for r in m["rec"].values()}
    tg = CD.targets(tac, st, own, SC.targets(tac, st, own))
    tg = [x for x in tg if x[0]["id"] not in taken] + [x for x in tg if x[0]["id"] in taken]
    why = "no enemy pinned by our foot and fit for a cavalry charge" if not tg else None
    for e, p in tg[:SC.SC_TRY_N]:
        rt, w = SC.plan_route(tac, st, g, e, p)
        if rt is not None:
            break
        why = why or "no rear or flank way: %s for %s" % (w, e["id"])
    else:
        m["bad"][uid] = now + SC.SC_REPLAN_S
        mine[uid] = _hold_square(tac, st, m, g, why)
        return mine
    m["walker"].start(uid, e["id"], rt["knots"], now)
    m["rec"][uid] = r = {"ph": "ride", "tid": e["id"], "pin": p["id"], "knots": rt["knots"], "k": 0, "t": now,
                         "men0": 0, "cyc": 1, "hit": None, "start": pos(g), "gen": True}   # men0 0: no loss stop
    tac.log(LBL + "endgame: general %s leaves the square via %s, hammer %s from its rear" % (uid, rt["names"], e["id"]))
    CR.note(tac, uid, e, rt)
    o = SC._rider(tac, st, m, g, r, own, foes_in)
    if o is not None:
        mine[uid] = o
    return mine
