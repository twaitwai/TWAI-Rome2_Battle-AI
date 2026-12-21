"""twai_withdrawaway.py - WAF1: a unit that gets the withdraw first runs about 100 m away from the enemy, then withdraws.

Owner 21.12. (siege test 20261221_212014): "when withdrawing, first send the units that get the withdraw about 100 m in the
direction that leads best away from my units, and only when they are there, the withdraw. Here they all ran parallel to me,
so my shooters could shoot them for a long time." The game's own withdraw route led ten units along the owner's line.

Rule (switch WAF1_ON), per unit and battle, once:
  1. The first time a unit gets a withdraw group (all callers go through Tactician.wd_group: RW1, hopeless, give-up, SG1 army
     withdraw, Claude's withdraw, the general alone, SP2 spear riders) and it is not in contact (no enemy within
     WAF1_CONTACT_M edge to edge on the same level), it gets a run move to a point WAF1_AWAY_M away instead.
  2. The point is the best of WAF1_DIRS directions: out of reach of his shooters first (range from the unit data), then far
     from his units, no way through or along a body, no pike front crossed (twai_exitpoint.way_bad), inside the map, in a
     siege attack never nearer to the walls and never inside the city, never on ground the terrain map calls impassable.
  3. The withdraw (or rout, as WF1 decides) follows when the unit is within WAF1_ARRIVE_M of the point, after WAF1_MAX_S, or
     when an enemy comes into contact. Until then the group still has the task "withdraw" (no other gate takes the unit), but
     the line is a move: no hands_off, and the WF1 "did not move" timer (twai_withdraw.Forced) starts with the withdraw line.
  4. A unit in contact when it gets the withdraw goes at once, as before. Never a second pre-move for the same unit.
The group carries the point as g["waf1"]; the executor (twai_exec.Executor.unit_order, withdraw branch) turns it into the
move. The tactician hook is in Tactician.wd_group. Never raises: on an error the plain withdraw group (one log line).
"""
import math

from twai_unitq import dist_pt as _d
from twai_unitq import mem_tick as _mem_tick
from twai_unitq import err_mem as _err_mem
from twai_unitq import enemy_range as _enemy_range
from twai_unitq import half_widths as _half_widths
from twai_unitq import terrain_map as _terrain_map

WAF1_ON = True               # owner 21.12.: on
WAF1_AWAY_M = 100.0          # owner: the pre-move is about this long
WAF1_CONTACT_M = 30.0        # chosen: an enemy this close (edge to edge, same level) = contact, withdraw at once
WAF1_ARRIVE_M = 15.0         # chosen: within this of the point = arrived, the withdraw goes out
WAF1_MAX_S = 40              # chosen: the pre-move ends after this long whatever happens
WAF1_STUCK_S = 8             # fix 21.12.: a pre-move that gained less than WAF1_STUCK_M in this long ends (a point off the
WAF1_STUCK_M = 8.0           #   map where map_bounds is unknown, a blocked way): the withdraw goes out instead of standing 40 s
WAF1_DIRS = 24               # candidate bearings every 15 degrees
WAF1_SHOOT_MIN_M = 40.0      # an enemy unit with at least this missile range (db, else state) counts as a shooter
WAF1_REACH_PAD_M = 10.0      # a point this close to the edge of his range counts as in reach
WAF1_CLEAR_M = 150.0         # clearance from his units that still counts (more is not better)
WAF1_WAY_CLEAR_M = 60.0      # the way should keep this far from his units
WAF1_BODY_PEN = 400.0        # cost of a way that goes through a body or crosses a pike front
WAF1_INSIDE_PEN = 2000.0     # cost of a point inside the city walls (siege attack)
WAF1_BLOCKED_PEN = 800.0     # cost of a point the terrain map calls impassable (water, cliff, houses)
WAF1_SHORT_PEN = 4.0         # cost per metre the clamp to the map shortened the way
WAF1_MIN_M = 0.5             # a way shortened below this share of WAF1_AWAY_M is not a candidate


def _alive(e):
    return (e.get("men") or 0) > 0 and not e.get("routing") and e.get("kind") != "ship"


def _enemies(st):
    return [e for e in (st.get("units") or ()) if e.get("side") == "E" and _alive(e) and e.get("visible") is not False]


def _p(u):
    return (float(u["x"]), float(u["z"]))


def in_contact(u, foes):
    """The enemies in contact with u: edge to edge within WAF1_CONTACT_M and on the same level (not on a wall above)."""
    out = []
    for e in foes:
        try:
            if _d(_p(u), _p(e)) - _half_widths(u, e) > WAF1_CONTACT_M:
                continue
            if u.get("alt") is not None and e.get("alt") is not None and abs(u["alt"] - e["alt"]) > 6.0:
                continue
            out.append(e)
        except (KeyError, TypeError, ValueError):
            continue
    return out


def shooters(tac, foes):
    """[(enemy, range)] of the enemy units that can shoot (range from the unit data, ammunition not spent)."""
    out = []
    for e in foes:
        try:
            r = _enemy_range(tac, e)
            if r >= WAF1_SHOOT_MIN_M and e.get("ammo") != 0:
                out.append((e, r))
        except Exception:  # noqa: BLE001
            continue
    return out


def _pen(q, sh):
    """Metres by which q lies inside the reach of his shooters, summed."""
    return sum(max(0.0, r + WAF1_REACH_PAD_M - _d(q, _p(e))) for e, r in sh)


def _clear(q, foes):
    return min((_d(q, _p(e)) - _half_widths({}, e) for e in foes), default=WAF1_CLEAR_M)


def _seg_clear(a, q, foes, n=4):
    """The smallest clearance from his units over n points on the way a -> q."""
    return min(_clear((a[0] + (q[0] - a[0]) * k / n, a[1] + (q[1] - a[1]) * k / n), foes) for k in range(1, n + 1))


def _terrain_blocked(tac, q):
    try:
        tm = _terrain_map(tac)
        return tm is not None and not tm.passable(q[0], q[1])
    except Exception:  # noqa: BLE001
        return False


def _way_bad(tac, st, u, here, q):
    """twai_exitpoint's way rules (a body crossed, an own fighter passed, a pike front crossed); None = fine."""
    import twai_exitpoint as EP
    c = _way_bad.ctx
    if c is None or c[0] is not st or c[1] != u["id"]:
        c = _way_bad.ctx = (st, u["id"], EP._ctx(tac, st, u))
    return EP.way_bad(c[2], here, q)


_way_bad.ctx = None


def _wall(tac):
    """The city model when this is a siege attack on a walled city, else None."""
    try:
        if tac.siege_att() and tac.city is not None:
            return tac.city
    except Exception:  # noqa: BLE001
        pass
    return None


def pick(tac, st, u, foes):
    """(point, info) of the best away point, or (None, reason). info: dict with bearing, shooter distance, nearest enemies."""
    here = _p(u)
    sh = shooters(tac, foes)
    city = _wall(tac)
    wd0 = city.wall_dist(here[0], here[1]) if city is not None else None
    cen = (sum(e["x"] for e in foes) / len(foes), sum(e["z"] for e in foes) / len(foes))
    best = None
    for k in range(int(WAF1_DIRS)):
        ang = 2.0 * math.pi * k / WAF1_DIRS
        d = (math.sin(ang), math.cos(ang))   # bearing 0 = north (high z), 90 = east (high x)
        q = (here[0] + d[0] * WAF1_AWAY_M, here[1] + d[1] * WAF1_AWAY_M)
        try:
            q = tuple(float(x) for x in tac.clamp_to_map(q))
        except Exception:  # noqa: BLE001
            pass
        run = _d(here, q)
        if run < WAF1_MIN_M * WAF1_AWAY_M:
            continue
        pts = [(here[0] + (q[0] - here[0]) * f, here[1] + (q[1] - here[1]) * f) for f in (0.25, 0.5, 0.75)]
        shoot = (sum(_pen(p, sh) for p in pts) + 2.0 * _pen(q, sh)) / 5.0
        clr_end, clr_way = _clear(q, foes), _seg_clear(here, q, foes)
        wall = 0.0
        if city is not None:
            wd = city.wall_dist(q[0], q[1])
            clr_end = min(clr_end, wd)
            clr_way = min(clr_way, wd)
            wall = 3.0 * max(0.0, wd0 - wd)
            if city.is_inside(q[0], q[1]):
                wall += WAF1_INSIDE_PEN
        bad = None
        try:
            bad = _way_bad(tac, st, u, here, q)
        except Exception:  # noqa: BLE001
            bad = None
        cost = (3.0 * shoot + max(0.0, WAF1_CLEAR_M - clr_end) + 0.7 * max(0.0, WAF1_WAY_CLEAR_M - clr_way) + wall
                + (WAF1_BODY_PEN if bad else 0.0) + (WAF1_BLOCKED_PEN if _terrain_blocked(tac, q) else 0.0)
                + WAF1_SHORT_PEN * max(0.0, WAF1_AWAY_M - run) - 0.1 * _d(q, cen))
        if best is None or cost < best[0]:
            best = (cost, q, k, bad)
    if best is None:
        return None, "no free direction"
    q = best[1]
    near = sorted(foes, key=lambda e: _d(here, _p(e)))[:2]
    info = {"bearing": int(round(best[2] * 360.0 / WAF1_DIRS)) % 360, "ids": "/".join(e["id"] for e in near),
            "shoot_m": min((_d(q, _p(e)) for e, _r in sh), default=None), "cost": best[0], "bad": best[3]}
    return q, info


def _mem(tac, now):
    return _mem_tick(tac, "_waf1", now, lambda: {"tick": None, "u": {}, "err": False})


def pre(tac, st, u, foes, why, wd):
    """Tactician.wd_group hook: the group with the pre-move point (wd plus g["waf1"]), or None = go on as today (the
    withdraw group of WF1). Never raises."""
    if not WAF1_ON:
        return None
    now = st["tick"]
    m = _mem(tac, now)
    try:
        return _pre(tac, st, u, why, wd, m, now)
    except Exception as e:  # noqa: BLE001
        _err_mem(tac, m, "WAF1 error: %s: %s", e)
        m["u"][u["id"]] = {"state": "done"}
        return None


def _pre(tac, st, u, why, wd, m, now):
    uid = u["id"]
    r = m["u"].get(uid)
    if r is not None and r["state"] == "done":
        return None
    if (u.get("routing") or u.get("kind") == "ship" or uid in (getattr(getattr(tac, "wdf", None), "rec", None) or ())
            or uid in (getattr(tac, "hands_off", None) or ())):   # routing, or the withdraw line already went out
        m["u"][uid] = {"state": "done"}
        return None
    foes = _enemies(st)
    contact = in_contact(u, foes)
    if r is None:
        city = _wall(tac)
        if city is not None and (city.is_inside(u["x"], u["z"]) or tac.elevated(u)):
            m["u"][uid] = {"state": "done"}   # fix 21.12.: inside the walls or on them the game's own way out (the gate)
            tac.log("WAF1: %s is inside or on the walls: withdraw at once" % uid)
            return None
        if contact:
            m["u"][uid] = {"state": "done"}
            tac.log("WAF1: %s enemy in contact (%s): withdraw at once" % (uid, contact[0]["id"]))
            return None
        if not foes:
            m["u"][uid] = {"state": "done"}
            tac.log("WAF1: %s no enemy known: withdraw at once" % uid)
            return None
        q, info = pick(tac, st, u, foes)
        if q is None:
            m["u"][uid] = {"state": "done"}
            tac.log("WAF1: %s %s: withdraw at once" % (uid, info))
            return None
        m["u"][uid] = r = {"state": "pre", "to": q, "t0": now, "d0": _d(_p(u), q)}
        sm = info["shoot_m"]
        tac.log("WAF1: %s moves %d m away from %s (bearing %d, his shooters %s) before it withdraws%s" % (
            uid, int(WAF1_AWAY_M), info["ids"], info["bearing"], ("%d m off" % sm) if sm is not None else "none",
            (", way not free: %s" % info["bad"]) if info["bad"] else ""))
    else:
        left = _d(_p(u), r["to"])
        end = None
        if contact:
            end = "enemy in contact (%s): withdraw at once" % contact[0]["id"]
        elif left <= WAF1_ARRIVE_M:
            end = "at its point: withdraw"
        elif now - r["t0"] >= WAF1_MAX_S:
            end = "after %d s: withdraw" % WAF1_MAX_S
        elif now - r["t0"] >= WAF1_STUCK_S and r.get("d0", left) - left < WAF1_STUCK_M:
            end = "did not move in %d s: withdraw" % WAF1_STUCK_S
        if end:
            r["state"] = "done"
            tac.log("WAF1: %s %s" % (uid, end))
            return None
    g = dict(wd)
    g["waf1"] = (float(r["to"][0]), float(r["to"][1]))
    tac.notes[uid] = "runs away from the enemy before it withdraws (%s)" % why
    return g
