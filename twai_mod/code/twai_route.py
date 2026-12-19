"""twai_route.py - package RT (routes through the street net, leg by leg), 2026-11-11 evening.
Owner 11.11. 19:59 after session 20261111_193814: "the units still go straight at the nearest enemy. A move order behind
an enemy unit does not make the unit take the long way: the game always takes the shortest. So order short stretches, and
shortly before the unit arrives order the next one. Remember where it wants to go and the knots on the way, walk them one
after the other, on the way attack only what stands in that way, and at the end the unit that was planned from the start,
from behind. That must work with the tactician alone (level 1)."
Cause found in the trace of that session (A1.7, 19:44:23): the old order was "move to the enemy's position, waypoints,
engage_within_m 30". The executor measures engage_within_m from the unit's TARGET point; the target point was the enemy, so
the reflex "defends slot" fired in the first second and sent a plain attack order = the game's shortest way.
This module:
- knots(): the street points of a way (points along each street's centre line every RT_KNOT_MAX_M at most, then the centre
  of the area it leads to), never nearer than RT_KNOT_MIN_M to each other.
- Walker: one record per unit (target enemy, knots, index). Every tick ONE order: move to the next knot only (point only, no
  facing, no engage reflex); RT_ARRIVE_S before the unit arrives the next knot is ordered. Enemies standing in the way of
  this stretch are attacked, nothing else. After the last knot: attack the planned enemy. A unit that does not move gets the
  order again (executor), then the next knot, then the route is given up (the caller falls back to the old orders).
- directive(): Claude (level 2 and 3) orders a route: action attack with attack_from rear/flank (the way round is found
  here) or with "via": [{"x", "z"}, ...] (street knots in the order to walk). text(): the street net for Claude's briefing.
Switch: twai_siege.ATT_SPREAD (the street net package SN uses the Walker for its ways round). No import of twai_tactics /
twai_siege (no cycle); twai_streets imports this module only inside Spread.__init__."""
import math

import twai_streets as STR

RT_KNOT_MAX_M = 60.0      # a street longer than this gets points in between (short stretches, owner)
RT_KNOT_MIN_M = 32.0      # knots nearer than this to the one before are left out (the executor resends from 25 m on)
RT_ARRIVE_S = 3.0         # the next knot is ordered this many seconds of running before the unit reaches the current one
RT_ARRIVE_MIN_M = 14.0    # ... but at least / at most this far from it
RT_ARRIVE_MAX_M = 26.0
RT_BLOCK_AHEAD_M = 45.0   # an enemy in the way: this near to the unit ...
RT_BLOCK_SIDE_M = 16.0    # ... and this near to the line of the stretch it walks (or the next one)
RT_BLOCK_KEEP_M = 60.0    # ... it is fought until it routs or is this far away
RT_TOUCH_M = 14.0         # an enemy this near is fought in any case (it is in the unit already)
RT_STRIKE_M = 40.0        # the planned enemy is attacked from this distance when it stands in the way of the stretch
RT_STUCK_S = 9            # no RT_STUCK_M of way in this time without an enemy near: the order did not work
RT_STUCK_M = 5.0
RT_HELD_M = 30.0          # ... with an enemy this near it is held in a fight: that enemy is fought, the route stays
RT_STUCK_MAX = 4          # ... 1: same knot again, 2: the next knot, RT_STUCK_MAX: the route is given up
RT_VIA_NEAR_M = 120.0     # Claude's "via" point belongs to the street knot within this distance
RT_VIA_MAX = 8


from twai_unitq import dist_pt as dist


from twai_unitq import xz_pos as pos


def _line_pts(line, step):
    """Points along a polyline every `step` metres at most, without its two ends."""
    L = sum(dist(line[k], line[k + 1]) for k in range(len(line) - 1))
    n = max(1, int(math.ceil(L / step)))
    out = []
    for i in range(1, n):
        s = L * i / n
        for k in range(len(line) - 1):
            d = dist(line[k], line[k + 1])
            if s <= d or k == len(line) - 2:
                t = 0.0 if d <= 0 else min(1.0, s / d)
                out.append((line[k][0] + (line[k + 1][0] - line[k][0]) * t, line[k][1] + (line[k + 1][1] - line[k][1]) * t))
                break
            s -= d
    return out


def knots(c, es, first=None, last_node=True):
    """Street points of a way es ([edge dicts with frm, to] from twai_streets.path): `first` (a start point or None), then
    for every edge the points along its centre line and the centre of the area it leads to. last_node False: the way ends
    on the last edge (the enemy stands in the area behind it). Thinned to RT_KNOT_MIN_M."""
    pts = [tuple(first)] if first is not None else []
    for i, e in enumerate(es):
        ln = [tuple(p) for p in (e.get("line") or [])]
        if e.get("kind") == "street" and len(ln) >= 2:
            if dist(ln[0], c.nodes[e["frm"]]["c"]) > dist(ln[-1], c.nodes[e["frm"]]["c"]):
                ln = ln[::-1]
            mid = _line_pts(ln, RT_KNOT_MAX_M) or [tuple(e["pt"])]
        else:
            mid = [tuple(e["pt"])]            # connection edge: the middle of the passage
        pts += mid
        if last_node or i < len(es) - 1:
            pts.append(tuple(c.nodes[e["to"]]["c"]))
    out = []
    for i, p in enumerate(pts):
        if out and dist(out[-1], p) < RT_KNOT_MIN_M:
            if i == len(pts) - 1:
                out[-1] = p                   # the end of the way stays
            continue
        out.append(p)
    return out


class Walker:
    """rec: uid -> {eid, knots, k, t, chk (tick, x, z), tries, blk, strike}. One per SiegeAttack (twai_streets.Spread)."""

    def __init__(self):
        self.rec = {}

    def start(self, uid, eid, pts, now, alt=()):
        """New route for uid: walk pts, then attack eid (alt: other enemies of the same front if eid is gone)."""
        self.rec[uid] = {"eid": eid, "alt": list(alt), "knots": [tuple(p) for p in pts], "k": 0, "t": now, "chk": None,
                         "tries": 0, "blk": None, "strike": False}
        return self.rec[uid]

    def drop(self, uid):
        self.rec.pop(uid, None)

    def left(self, uid):
        """Knots still ahead of uid (for the briefing and the tests)."""
        r = self.rec.get(uid)
        return [] if r is None else list(r["knots"][r["k"]:])

    @staticmethod
    def arrive_m(speed):
        return max(RT_ARRIVE_MIN_M, min(RT_ARRIVE_MAX_M, (speed or 3.0) * RT_ARRIVE_S))

    def order(self, tac, st, u, foes, add, name, speed=3.0, label="street net", shun=None, final=None, guard=None,
              roll=True):
        """One order for u this tick. foes: enemies that fight on the ground inside. Returns "walk", "block", "strike",
        "gone" (no target left: record dropped) or "stuck" (given up: record dropped, the caller gives the old orders).
        shun(f) True: an enemy this unit must not attack when it stands in the way (cavalry and spears): route given up.
        roll (VIL5 fix 09.12., twai_vil5.walk_check): the rolling way check; False: off (SN4 replans the ride), "hold":
        no detour (Claude's "via" knots)."""
        uid, now, here = u["id"], st["tick"], pos(u)
        r = self.rec.get(uid)
        if r is None:
            return "gone"
        by = {f["id"]: f for f in foes}
        e = by.get(r["eid"]) or next((by[i] for i in r["alt"] if i in by), None)
        if e is None:
            self.rec.pop(uid)
            return "gone"
        K, arr = r["knots"], self.arrive_m(speed)
        for j in range(min(len(K), r["k"] + 3) - 1, r["k"] - 1, -1):
            if dist(here, K[j]) <= arr:       # shortly before it arrives (also at one of the next two knots, when the
                r["k"] = j + 1                # game cut a corner): the next stretch
                r["chk"], r["tries"] = None, 0
                break
        h = _mod("twai_vil5").walk_check(tac, st, u, r, e, roll)   # VIL5 fix 09.12.: rolling way check (detour or hold)
        if h is not None:
            add({"name": name, "units": [uid], "task": "move", "to": [h[0], h[1]], "shape": "free", "run": True,
                 "positions": [{"unit": uid, "x": h[0], "z": h[1]}], "free_form": True},
                "%s: holds at (%.0f, %.0f), a blocker it does not beat stands on its way to %s" % (label, h[0], h[1], e["id"]))
            return "walk"
        K = r["knots"]
        k = r["k"]
        nxt = K[k] if k < len(K) else None
        d_e = dist(here, pos(e))
        hit = nxt is None or d_e <= RT_TOUCH_M or (d_e <= RT_STRIKE_M and STR._seg_d(pos(e), here, nxt) <= RT_BLOCK_SIDE_M)
        if guard is not None and hit and not r["strike"]:    # SCV1 (twai_siegecav.strike): strike only near and in force
            g = guard(tac, st, u, e, r, add, name, d_e, nxt is None, foes)
            if g:
                return g
        if final is not None and d_e > RT_TOUCH_M and (hit or r["strike"]):    # SN4b: no strike into a spear front
            g = final(tac, st, u, e, r, add, name, label)                      # (twai_cavapproach.final)
            if g:
                return g
        if hit:
            if not r["strike"]:
                tac.log("Siege attack: %s: %s is %s, attacks %s (%.0f m away) as planned" % (
                    label, uid, "at the end of its way" if nxt is None else "at its target on the way", e["id"], d_e))
            r["strike"] = True
        if r["strike"]:
            add({"name": name, "units": [uid], "task": "attack", "target": e["id"], "run": True, "on_target_lost": "halt"},
                "%s: attacks %s from the side it walked round to" % (label, e["id"]))
            return "strike"
        # enemies in the way of this stretch (and of the next one when the knot is near): only those are fought
        legs = [(here, nxt)] + ([(nxt, K[k + 1])] if k + 1 < len(K) and dist(here, nxt) < RT_BLOCK_AHEAD_M else [])
        b = by.get(r["blk"] or "")
        if b is not None and dist(here, pos(b)) > RT_BLOCK_KEEP_M:
            b = None
        if b is None:
            inway = [f for f in foes if dist(here, pos(f)) <= RT_TOUCH_M or (
                dist(here, pos(f)) <= RT_BLOCK_AHEAD_M and any(STR._seg_d(pos(f), p, q) <= RT_BLOCK_SIDE_M for p, q in legs))]
            b = min(inway, key=lambda f: dist(here, pos(f))) if inway else None
            if b is not None:
                tac.log("Siege attack: %s: %s on its way: %s stands in the way (%.0f m), attacks it first, then on to "
                        "knot %d of %d" % (label, uid, b["id"], dist(here, pos(b)), k + 1, len(K)))
        r["blk"] = b["id"] if b is not None else None
        if b is not None and shun is not None and shun(b):
            tac.log("Siege attack: %s: %s: %s stands in its way and must not be attacked from the front, route given up"
                    % (label, uid, b["id"]))
            self.rec.pop(uid)
            return "stuck"
        if b is not None:
            r["chk"] = None
            add({"name": name, "units": [uid], "task": "attack", "target": b["id"], "run": True, "on_target_lost": "halt"},
                "%s: fights %s that stands in its way to %s (knot %d of %d)" % (label, b["id"], e["id"], k + 1, len(K)))
            return "block"
        # the order did not work? (owner rule: then a new one)
        if r["chk"] is None:
            r["chk"] = (now, here[0], here[1])
        elif now - r["chk"][0] >= RT_STUCK_S:
            if dist(here, r["chk"][1:]) < RT_STUCK_M:
                held = [f for f in foes if dist(here, pos(f)) <= RT_HELD_M]
                if held:                      # it stands because an enemy beside the way holds it: fight that one
                    b = min(held, key=lambda f: dist(here, pos(f)))
                    r["blk"], r["chk"] = b["id"], None
                    tac.log("Siege attack: %s: %s is held on its way by %s (%.0f m), fights it first" % (
                        label, uid, b["id"], dist(here, pos(b))))
                    add({"name": name, "units": [uid], "task": "attack", "target": b["id"], "run": True,
                         "on_target_lost": "halt"}, "%s: fights %s that holds it on its way to %s" % (label, b["id"], e["id"]))
                    return "block"
                r["tries"] += 1
                if r["tries"] >= RT_STUCK_MAX:
                    tac.log("Siege attack: %s: %s does not move on its way to %s (knot %d of %d at (%.0f, %.0f), %d "
                            "tries), route given up" % (label, uid, e["id"], k + 1, len(K), nxt[0], nxt[1], r["tries"]))
                    self.rec.pop(uid)
                    return "stuck"
                if r["tries"] >= 2 and k + 1 < len(K):
                    tac.log("Siege attack: %s: %s does not move towards knot %d at (%.0f, %.0f), the next knot is ordered"
                            % (label, uid, k + 1, nxt[0], nxt[1]))
                    r["k"] = k = k + 1
                    nxt = K[k]
                else:
                    tac.log("Siege attack: %s: %s does not move towards knot %d at (%.0f, %.0f), the order is sent again"
                            % (label, uid, k + 1, nxt[0], nxt[1]))
            else:
                r["tries"] = 0
            r["chk"] = (now, here[0], here[1])
        # the executor sends a march order again by itself while the unit stands (STUCK_TICKS); a new knot is a new order
        add({"name": name, "units": [uid], "task": "move", "to": [nxt[0], nxt[1]], "shape": "free",
             "positions": [{"unit": uid, "x": nxt[0], "z": nxt[1]}], "run": True, "free_form": True},
            "%s: walks to street knot %d of %d at (%.0f, %.0f) on its way round to %s" % (
                label, k + 1, len(K), nxt[0], nxt[1], e["id"]))
        return "walk"


# ---------------------------------------------------------------- Claude (level 2 and 3)

def _spread(tac):
    sa = getattr(tac, "siege_attack", None)
    if sa is None:
        return None, None
    if getattr(sa, "spread", None) is None:
        sa.spread = STR.Spread()
    return sa, sa.spread


def via_way(c, src, via, t_key, fr):
    """Way over Claude's via points: every point is the street knot (area) nearest to it; shortest street way from knot to
    knot, then to the end of the target's street nearest to the last one (without walking through the target's street).
    Returns (metres, [edges]) or None."""
    nodes = []
    for p in via[:RT_VIA_MAX]:
        n = c.node_at(p[0], p[1], near_m=RT_VIA_NEAR_M)
        if n is not None and (not nodes or nodes[-1] != n):
            nodes.append(n)
    if not nodes:
        return None
    av = STR.front_edges(c, fr) if fr["edge"] is not None else set()
    L, es, cur = 0.0, [], src
    for n in nodes:
        if cur.get(n) == 0.0:
            continue
        r = STR.path(c, cur, n, av)
        if r is None:
            return None
        L, es, cur = L + r[0], es + r[1], {n: 0.0}
    ends = [fr["node"]] if fr["edge"] is None else [fr["edge"]["a"], fr["edge"]["b"]]
    rs = [r for r in (STR.path(c, cur, n, av) for n in ends) if r is not None]
    if not rs:
        return None
    r = min(rs, key=lambda x: x[0])
    return L + r[0], es + r[1]


def directive(tac, st, u, d, foes):
    """Claude's attack directive inside the town as a route (group dict), or None = the plain attack order.
    attack_from rear / flank: the way round to the other side of the target's street; via: Claude's own knots."""
    sa, sp = _spread(tac)
    c = getattr(tac, "city", None)
    if sa is None or not getattr(c, "nodes", None) or not (d.get("via") or d.get("attack_from")):
        return None
    uid, now = u["id"], st["tick"]
    t = st["by_id"].get(d.get("target") or "")
    if t is None or tac.elevated(u) is True or tac.elevated(t) is True or c.is_inside(t["x"], t["z"]) is not True:
        return None
    live = sp.live(sa, foes)
    via = [(float(p["x"]), float(p["z"])) if isinstance(p, dict) else (float(p[0]), float(p[1])) for p in (d.get("via") or [])
           if (isinstance(p, dict) and p.get("x") is not None and p.get("z") is not None)
           or (isinstance(p, (list, tuple)) and len(p) == 2)]
    sig = (t["id"], d.get("attack_from"), tuple(via))
    r = sp.plan.get(uid)
    if r is None or r.get("claude") != sig:
        if sp.cl_bad.get(uid) == sig:
            return None
        entry = next((g for g in c.gates if g["name"] in getattr(sa, "open_gates", ())), None)
        k0, src, pre, ref = sp.start(sa, u, entry)
        fr = STR.fronts(c, [f for f in live if f["id"] == t["id"]] or [t]).get(STR.locate(c, pos(t)))
        way, why = None, ""
        if k0 is None or fr is None:
            why = "the unit or the target has no place on the street net (or no gate is open)"
        elif via:
            w = via_way(c, src, via, k0, fr)
            if w is not None:
                way = (w[0], w[1], fr["edge"] is not None)
            else:
                why = "no street way over the via points"
        else:
            w = STR.round_way(c, fr, ref, src, k0)
            if w is not None:
                way, src = (w["L2"], w["es"], w["last"]), w["src"]
            else:
                why = "no way round to the other side"
        if way is None:
            sp.cl_bad[uid] = sig
            tac.log("Siege attack: route for Claude's directive %s attack %s not possible (%s): plain attack order" % (
                uid, t["id"], why))
            return None
        first = c.nodes[way[1][0]["frm"]]["c"] if way[1] and src.get(way[1][0]["frm"], 0.0) > RT_KNOT_MIN_M else None
        K = [tuple(q) for q in pre] + knots(c, way[1], first, last_node=way[2])
        sp.walker.start(uid, t["id"], K, now)
        r = sp.plan[uid] = {"key": fr["key"], "end": None, "eids": [t["id"]], "t": now, "claude": sig,
                            "limit": int(way[0] / max(1.0, sp.speed(tac, u)) * STR.SN_SLACK + 20)}
        tac.log("Siege attack: route (Claude): %s walks %.0f m over %d street knots to attack %s%s: %s" % (
            uid, way[0], len(K), t["id"], " from the %s" % d["attack_from"] if d.get("attack_from") else "",
            " ".join("(%.0f,%.0f)" % q for q in K)))
    r["seen"] = now
    out = []
    res = sp.walker.order(tac, st, u, live, lambda g, why: out.append((g, why)), "Claude: %s" % uid, sp.speed(tac, u),
                          "route (Claude)", roll="hold" if via else True)   # VIL5 fix: Claude's via knots stay
    if res in ("gone", "stuck") or not out:
        sp.plan.pop(uid, None)
        if res == "stuck":
            sp.cl_bad[uid] = sig
        return None
    tac.notes[uid] = "Directive: " + out[0][1]
    return out[0][0]


def text(sa, st):
    """The street net for Claude: knots, streets, where the enemy stands on it, routes that run, and how to order one."""
    try:
        tac, c = sa.tac, sa.tac.city
        if not getattr(c, "nodes", None):
            return ""
        sp = getattr(sa, "spread", None)
        L = [" STREET NET inside (the game's own layout; units can walk only along it). Knots (areas): " + ", ".join(
            "n%d (%.0f,%.0f)" % (i, n["c"][0], n["c"][1]) for i, n in sorted(c.nodes.items())) + ". Streets: " + ", ".join(
            "n%d-n%d %.0f m%s" % (e["a"], e["b"], e["len"], (" (%.0f m wide)" % e["width"]) if e.get("width") else "")
            for e in STR.edges(c)) + "."]
        live = STR.Spread.live(sa, tac.foes(st))
        F = STR.fronts(c, live)
        if F:
            L.append(" Enemy on the net: " + "; ".join("%s %s" % (", ".join(f["id"] for f in fr["foes"]), (
                "on the street n%d-n%d" % (fr["edge"]["a"], fr["edge"]["b"])) if fr["edge"] is not None else
                "in area n%d" % fr["node"]) for fr in F.values()) + ".")
        if sp is not None and sp.walker.rec:
            L.append(" Routes that run: " + "; ".join("%s to %s, %d knots left" % (uid, r["eid"], len(r["knots"]) - r["k"])
                                                      for uid, r in sorted(sp.walker.rec.items())) + ".")
        L.append(" A plain attack order makes a unit take the SHORTEST way, straight into the enemy's front. To hit an enemy "
                 "from behind or the side give the directive action \"attack\" with \"attack_from\": \"rear\" (the engine "
                 "finds the way round by other streets), or with \"via\": [{\"x\": .., \"z\": ..}, ...] = the knots to walk in that order "
                 "(coordinates of knots from the list above; the engine orders one short stretch after the other, fights "
                 "only what stands in that way and attacks the target at the end). Hold an enemy in front with one or two "
                 "units and send others round; a way round of 300 to 450 m is fine. Not for units on the wall.")
        return "".join(L)
    except Exception as ex:  # noqa
        return " (street net text failed: %r)" % (ex,)


# ---------------------------------------------------------------- RT fix 09.12.: defenders walk the street net
# Owner 09.12. (village defence 20261208_140208, roman_minor_port_b): TWAI sent the defenders straight to their square posts
# with one move order each; the game's own path took nearly every unit from the north to the west entry (-179, -152) and back
# east along the street to the square. "Can't TWAI lead the units, one waypoint after another?" lead(): in village and city
# DEFENCE a plain move of a land unit that is longer than RT_DEF_MIN_M and whose straight line crosses houses (village) or
# blocked cells of the walk grid (city) walks the shortest street way knot by knot: one stretch per order, the next knot
# shortly before arrival (Walker.arrive_m, as twai_sally does), the last stretch is the original order with its facing.
# The walk ends when the unit's slot moves (RT_DEF_SAME_M), its order is no move any more, or after the way's time (given up).
RT_DEF_ON = True          # owner 09.12.: new behaviour on by default (one hook in twai_general2 before the order lines)
RT_DEF_MIN_M = 80.0       # chosen: only moves this long (other street walkers order stretches of RT_KNOT_MAX_M at most)
RT_DEF_HOUSE_M = 8.0      # chosen: the straight line crosses at least this much house (village) or blocked cell (city)
RT_DEF_STEP_M = 4.0       # sample step along the straight line (one city grid cell)
RT_DEF_END_M = 12.0       # the first and last metres of the straight line are not sampled (a slot next to a house or wall)
RT_DEF_WALL_M = 20.0      # city: a target this near the wall line is the wall's business (WS1, SD1), not walked
RT_DEF_SAME_M = 25.0      # the unit's slot moved less than this: the same walk (the executor's RESEND_MOVE)
RT_DEF_NODE_M = 150.0     # a start or end off the street net uses the nearest node within this distance
RT_DEF_MAX_K = 2.5        # chosen: a street way longer than this times the straight line is not walked (bad map)
RT_DEF_STUCK_T = 15       # guessed (about 5 s): no RT_DEF_STUCK_M of way in this many ticks, no enemy within RT_HELD_M: the next knot
RT_DEF_STUCK_M = 4.0      # guessed: (game 20261208_164130: A1.8 stood 60 s, 27 m short of its knot, until the total give-up)
RT_DEF_POINT_M = 2.0      # this tick's order point further than this from the slot: another module steers (PA1), as it is


def _mod(name):
    import sys
    return sys.modules.get(name) or __import__(name)


def def_model(tac):
    """The street net map of a settlement TWAI defends: the VIL1 village map (battle ai defender) or the walled city map
    (tac.siege_def()), else None."""
    b = getattr(tac, "battle", None) or {}
    if b.get("ai") != "defender":
        return None
    s = (getattr(tac, "__dict__", None) or {}).get("_vil1") or {}
    m = s.get("model") if isinstance(s, dict) else None
    if m is not None and getattr(m, "nodes", None):
        return m
    try:
        ok = bool(tac.siege_def())
    except Exception:  # noqa: BLE001
        ok = False
    c = getattr(tac, "city", None)
    return c if ok and c is not None and getattr(c, "nodes", None) else None


def _blocked(c, p):
    if hasattr(c, "in_house"):                      # village map: house blocks
        return bool(c.in_house(p[0], p[1]))
    free = getattr(c, "free", None)                 # city map: the walk grid
    if free is None:
        return False
    col, row = c._cell(*_mod("twai_stadt").to_map(p[0], p[1]))
    return not bool(free[row, col])


def house_m(c, a, b):
    """Metres of the straight line a-b inside houses (village) or blocked cells (city), its two ends left out."""
    D = dist(a, b)
    if D <= 2 * RT_DEF_END_M:
        return 0.0
    n = int((D - 2 * RT_DEF_END_M) / RT_DEF_STEP_M) + 1
    hit = 0
    for i in range(n):
        t = (RT_DEF_END_M + i * RT_DEF_STEP_M) / D
        if _blocked(c, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)):
            hit += 1
    return hit * RT_DEF_STEP_M


def _area_m(c):
    """{street id: metres} the knots walk inside the two areas of a street (to the area centre and back out): knots()
    ends each street in the centre of the area it leads to, the street length does not count that (game 20261208_140208:
    the big area 43 east of the square made A1.6's street way 765 m instead of 655 m)."""
    out = {}
    for e in STR.edges(c):
        ln = e.get("line") or []
        if e.get("kind") == "street" and len(ln) >= 2 and e["a"] in c.nodes and e["b"] in c.nodes:
            A, B = tuple(c.nodes[e["a"]]["c"]), tuple(c.nodes[e["b"]]["c"])
            out[e["id"]] = min(dist(ln[0], A) + dist(ln[-1], B), dist(ln[-1], A) + dist(ln[0], B))
    return out


def _clear(c, a, b):
    D = dist(a, b)
    n = max(1, int(D / RT_DEF_STEP_M))
    return not any(_blocked(c, (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)) for i in range(1, n))


def _pull(c, here, pts):
    """Knots left out where the straight line to a later knot is free of houses (blocked cells): from each point the
    farthest knot it sees, that line cut into stretches of RT_KNOT_MAX_M at most. The last point (the target) stays."""
    out, cur, i = [], here, 0
    while i < len(pts):
        j = len(pts) - 1
        while j > i and not _clear(c, cur, pts[j]):
            j -= 1
        out += _line_pts([cur, pts[j]], RT_KNOT_MAX_M) + [pts[j]]   # short stretches again (owner 11.11.)
        cur, i = pts[j], j + 1
    return out


def def_way(c, here, dst):
    """The street way from here to dst: (points to walk, the last one dst; metres of the walk) or None. Reuses
    twai_vil5's start and end nodes, twai_streets.path and knots(); a start off the net uses the nearest node."""
    V5 = _mod("twai_vil5")
    src = V5._src(c, here)
    if not src:
        n = c.node_at(here[0], here[1], near_m=RT_DEF_NODE_M)
        if n is None:
            return None
        src = {n: dist(here, c.nodes[n]["c"])}
    dn = V5._dst(c, dst)
    if dn is None:
        dn = c.node_at(dst[0], dst[1], near_m=RT_DEF_NODE_M)
    if dn is None:
        return None
    r = STR.path(c, src, dn, extra=_mod("twai_dplroute").foot_extra(c, _area_m(c)))   # DPL3c: barricade break time
    if r is None:
        return None
    K = knots(c, r[1], first=here)
    while len(K) > 1 and dist(K[-1], dst) < RT_KNOT_MIN_M:
        K.pop()                                     # the last stretch is a real order change (executor resends from 25 m)
    pts = _pull(c, tuple(here), [tuple(p) for p in K[1:]] + [tuple(dst)])
    if len(pts) < 2:
        return None
    L = sum(dist(p, q) for p, q in zip([tuple(here)] + pts[:-1], pts))
    return pts, L


def _city_ok(c, here, dst):
    if hasattr(c, "in_house"):
        return True
    try:
        return c.is_inside(*here) is True and c.is_inside(*dst) is True and c.wall_dist(*dst) > RT_DEF_WALL_M
    except Exception:  # noqa: BLE001
        return False


def lead(tac, ex, st, orders):
    """RT fix 09.12.: the hook (twai_general2, after the gates, before the order lines). Returns orders with the current
    knot of every walking unit instead of its long move. Memory tac._rtdef {uid: {to, pts, k, end, L}}; ex.walk {uid: knot}
    tells E503R's drift check the leg the unit walks."""
    if not RT_DEF_ON:
        return orders
    mem = tac.__dict__.setdefault("_rtdef", {})
    walk = getattr(ex, "walk", None)
    if walk is None:
        walk = {}
    try:
        c = def_model(tac)
        if c is None:
            mem.clear()
            walk.clear()
            return orders
        X = _mod("twai_exec")
        now = st.get("tick") or 0
        for uid in [k for k in mem if k not in orders]:
            mem.pop(uid, None)
            walk.pop(uid, None)
        said = tac.__dict__.setdefault("_rtdef_said", set())
        for uid, o in list(orders.items()):
            u = st["by_id"].get(uid)
            m = ex.mem.get(uid) or {}
            g = m.get("group") or {}
            home = m.get("home")
            r = mem.get(uid)
            plain = bool(u is not None and u.get("kind") != "ship" and o[0] == "move" and g.get("task") == "move"
                         and not g.get("waypoints") and home is not None)
            if r is not None and (not plain or dist(r["to"], home) > RT_DEF_SAME_M):
                mem.pop(uid, None)                  # the order target changed (or no plain move): the walk ends
                walk.pop(uid, None)
                r = None
            if not plain or dist((o[1], o[2]), home) > RT_DEF_POINT_M:
                walk.pop(uid, None)
                continue
            here, dst = pos(u), (o[1], o[2])
            v = _mod("twai_noretreat").speed(tac, u) or 3.0
            if r is None:
                D = dist(here, dst)
                if D <= RT_DEF_MIN_M or not _city_ok(c, here, dst) or house_m(c, here, dst) < RT_DEF_HOUSE_M:
                    continue                        # the straight way is free: the game walks it
                w = def_way(c, here, dst)
                if w is None or w[1] > D * RT_DEF_MAX_K or not all(_city_ok(c, p, dst) for p in w[0][:-1]):
                    continue                        # no way, a bad map, or a city way that leaves the walls
                slack = STR.SN_SLACK * (2.0 if o[3] == "walk" else 1.0)
                r = mem[uid] = {"to": tuple(home), "pts": w[0], "k": -1, "L": w[1], "t0": now,
                                "end": now + w[1] / v * slack + 20}
                key = (uid, int(round(home[0] / RT_DEF_SAME_M)), int(round(home[1] / RT_DEF_SAME_M)))
                if key not in said:
                    said.add(key)
                    tac.log("RT: %s walks the street net from (%d, %d) to (%d, %d): %d knots, street %.0f m, straight %.0f m"
                            % (uid, round(here[0]), round(here[1]), round(dst[0]), round(dst[1]), len(w[0]) - 1, w[1], D))
            if r.get("pts") is None:
                continue                            # given up: the original order
            K = r["pts"]
            K[-1] = tuple(dst)                      # the slot may move a little (less than RT_DEF_SAME_M)
            k = max(r["k"], 0)
            arr = Walker.arrive_m(v)
            for j in range(min(len(K) - 2, k + 2), k - 1, -1):
                if dist(here, K[j]) <= arr:         # shortly before it arrives (also at one of the next two knots)
                    k = j + 1
                    break
            if k != r["k"]:
                r["k"] = k
                ex.last.pop(uid, None)              # the new stretch goes out at once (even within RESEND_MOVE)
            v5 = _mod("twai_vil5").lead_check(tac, st, u, r, k, c)   # VIL5 fix 09.12.: rolling way check
            if v5 is not None:
                if v5[2]:
                    ex.last.pop(uid, None)          # the hold or the new way goes out at once
                if v5[0] == "hold":
                    orders[uid], walk[uid] = ("move", v5[1][0], v5[1][1], o[3], X._get(o, 4), X._get(o, 5)), v5[1]
                    continue
                K, k = r["pts"], r["k"]
            if k < len(K) - 1:                      # stands still short of its knot (blocked by units or houses): the next knot
                ck = r.get("chk")
                if ck is None or ck[3] != k or dist(here, ck[1:3]) >= RT_DEF_STUCK_M:
                    r["chk"] = (now, here[0], here[1], k)
                elif now - ck[0] >= RT_DEF_STUCK_T and not any(
                        e["side"] != u["side"] and not e.get("routing") and dist(here, pos(e)) <= RT_HELD_M
                        for e in st.get("units", ())):
                    tac.log("RT: %s stands still %d ticks short of knot %d of %d at (%d, %d), %s" % (
                        uid, now - ck[0], k + 1, len(K) - 1, round(K[k][0]), round(K[k][1]),
                        "the direct order" if k + 1 >= len(K) - 1 else "the next knot"))
                    k += 1
                    r["k"], r["chk"] = k, None
                    ex.last.pop(uid, None)
            if now > r["end"]:
                r["pts"] = None
                walk.pop(uid, None)
                ex.last.pop(uid, None)
                tac.log("RT: %s street walk to (%d, %d) given up after %d s, the direct order"
                        % (uid, round(dst[0]), round(dst[1]), now - r["t0"]))
                continue
            if k >= len(K) - 1:
                walk.pop(uid, None)                 # the last stretch: the original order with its facing
                continue
            nx = K[k]
            orders[uid] = ("move", nx[0], nx[1], o[3], X.bearing_towards(nx, K[k + 1]), X._get(o, 5))
            walk[uid] = nx
        return orders
    except Exception as e:  # noqa: BLE001
        key = ("err", type(e).__name__)
        said = tac.__dict__.setdefault("_rtdef_said", set())
        if key not in said:
            said.add(key)
            tac.log("RT: street walk error %r, the direct orders" % (e,))
        return orders
