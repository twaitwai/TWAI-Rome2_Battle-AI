"""twai_siegemiss.py - SGM1 (owner game test 21.12., session 20261221_011021): siege attack, own missile units keep out of
tower range unless an assault works.

The existing rule is Z13 (twai_siege): the army stages out of tower range (ATT_TOWER_RANGE_M plus ATT_STAGE_MARGIN_M),
and in the assault, breach and city phases the missiles "cover the assault" (SiegeAttack._other_groups). That block
sent every missile unit to cover_point (ATT_MISSILE_COVER_M = 120 m from the wall) whatever happened at the wall: no ram,
ladder or tower had to be there. 120 m from the wall is inside the 160/190 m of the towers and the wall archers, so the
three missile units walked into the defence fire and were useless (game test 21.12., TWAI attacking a walled settlement).

Rule now (owner approved 21.12.), phases assault, breach and city (the approach phase is unchanged):
- A place WORKS while a ram, ladder or siege tower of ours is at the wall or gate (its carrier within SGM1_NEAR_M of its
  dock or gate, a docked tower with its crew, a vehicle at the wall with a crew), while own men stand on the wall, or
  while a gate is open and own foot is at it or inside (SGM1_GATE_FOOT_M). A place stays valid SGM1_HOLD_S after its
  last working tick (the vehicle lines flicker).
- No working place: a missile unit stays out of tower range (or walks back to its staging slot when it is inside), and
  shoots from where it stands when an enemy on the wall or inside is in its range.
- A working place: the unit takes a spot that covers THAT place (within SGM1_RANGE_K of its range) and is out of tower
  range plus SGM1_MARGIN_M, and shoots the defenders there. When no such spot exists it takes the least exposed covering
  spot, only while the place works; when the place ends it goes back out.
Hook: twai_siege.SiegeAttack._other_groups (missile block), switch SGM1_ON. Logs start with "SGM1: ". Never raises: on an
error the old order is used. No import of twai_siege (its module is found through the object)."""
import math
import sys

import twai_stageslot as STS   # STS1: reach of towers and enemy missiles, slots side by side
from twai_unitq import dist_pt as _d

SGM1_ON = True              # owner approved 21.12.: default ON
SGM1_MARGIN_M = 15.0        # guessed: spots stay this far beyond ATT_TOWER_RANGE_M of every tower
SGM1_NEAR_M = 30.0          # owner: equipment counts as at the wall or gate within about this far of its dock or gate
SGM1_GATE_FOOT_M = 80.0     # guessed: own foot this close to an open gate (or inside the city) is the fight at the gate
SGM1_HOLD_S = 15            # guessed: a place that worked stays valid this long (the vehicle lines flicker)
SGM1_RANGE_K = 0.85         # the spot is within this share of the missile range of the place it covers
SGM1_SPOT_GAP_M = 30.0      # guessed: spots of two missile units at least this far apart
SGM1_ARRIVED_M = 25.0       # guessed: a unit this close to its spot has arrived (shoots instead of walking on)
SGM1_PREFIX = "SGM1: "
SGM1_DUEL_ON = True         # owner 21.12.: waiting missiles stay and shoot enemy missiles when they win that duel
SGM1_WALL_K = 2.0           # owner 21.12.: an enemy missile unit on a wall counts this much in the duel
SGM1_WIN_R = 1.0            # owner 21.12.: the duel is won from this ratio on ...
SGM1_LOSE_R = 0.8           # guessed: ... and given up only below this one


def _mod(sa):
    return sys.modules.get(type(sa).__module__) or __import__("twai_siege")


def mem(sa):
    m = getattr(sa, "_sgm1", None)
    if m is None:
        m = sa._sgm1 = {"places": {}, "tick": None, "taken": [], "spot": {}, "state": {}, "list": []}
    return m


def tower_ok(sa, p):
    """True when no tower reaches p (range from twai_stageslot plus the margin). No tower points: always True."""
    R = STS.tower_range(sa)[0] + SGM1_MARGIN_M     # STS1: the range of the loaded data, destroyed towers do not count
    return all(_d(p, t) >= R for t in STS.towers(sa))


def tower_gap(sa, p):
    """Distance to the nearest tower (a big number without towers)."""
    return min([_d(p, t) for t in STS.towers(sa)] or [1e9])


def _foot_ids(sa, st, mids):
    """Own foot that fights at a gate: not missiles, not riders, not artillery."""
    tac = sa.tac
    out = []
    for u in tac.own(st):
        if u["id"] in mids or u.get("kind") != "inf":
            continue
        out.append(u)
    return out


def working(sa, st, opened, mids):
    """Places where an assault works now: list of (point, why)."""
    tac, c, mod = sa.tac, sa.tac.city, _mod(sa)
    own = {u["id"]: u for u in tac.own(st)}
    out = []

    def at(uid, p):
        u = own.get(uid)
        return u is not None and _d((u["x"], u["z"]), p) <= SGM1_NEAR_M
    for uid, j in sa.jobs.items():
        if j.get("pos") is not None and at(uid, j["pos"]):
            out.append((tuple(j["pos"]), "%s at %s" % (sa.kinds.get(uid) or "equipment", j.get("what") or "the wall")))
    for k, d in sa.docked.items():
        if at(d.get("by"), d["pos"]):
            out.append((tuple(d["pos"]), "docked piece %s" % k))
    foot = _foot_ids(sa, st, mids)
    for i, v in (st.get("vehicles") or {}).items():
        p = (v["x"], v["z"])
        wp = mod.nearest_wall_point(c, p)
        gate = [g["pos"] for g in c.gates if _d(p, g["pos"]) <= SGM1_NEAR_M]
        spot = tuple(gate[0]) if gate else (tuple(wp) if wp is not None and _d(p, wp) <= SGM1_NEAR_M else None)
        if spot is not None and any(_d((u["x"], u["z"]), p) <= SGM1_NEAR_M for u in foot):
            out.append((spot, "vehicle %s at the wall" % i))
    for u in sa.on_wall(st):
        if u["id"] not in mids:
            out.append(((u["x"], u["z"]), "own men on the wall"))
    for g in opened:
        if any(_d((u["x"], u["z"]), g["pos"]) <= SGM1_GATE_FOOT_M or c.is_inside(u["x"], u["z"]) is True for u in foot):
            out.append((tuple(g["pos"]), "open %s with own foot" % g.get("name", "gate")))
    return out


def places(sa, st, opened, mids):
    """The valid places of this tick (hold time applied), cached per tick."""
    m, now = mem(sa), st["tick"]
    if m["tick"] == now:
        return m["list"]
    m["tick"], m["taken"] = now, []
    for p, why in working(sa, st, opened, mids):
        m["places"][(int(p[0] // 10), int(p[1] // 10))] = {"pos": tuple(p), "why": why, "t": now}
    for k in [k for k, v in m["places"].items() if now - v["t"] > SGM1_HOLD_S]:
        m["places"].pop(k)
    m["list"] = [(k, v) for k, v in sorted(m["places"].items())]
    return m["list"]


def _cands(sa, place, rng, stage):
    mod, c = _mod(sa), sa.tac.city
    wp = mod.nearest_wall_point(c, place) or tuple(place)
    n = mod.wall_normal_out(c, wp) or mod.norm(stage[0] - wp[0], stage[1] - wp[1])
    base = math.atan2(n[1], n[0])
    out = []
    for dk in (SGM1_RANGE_K, 0.7, 0.55):
        for da in (0, 10, -10, 20, -20, 30, -30, 45, -45, 60, -60, 80, -80):
            a = base + math.radians(da)
            p = (wp[0] + dk * rng * math.cos(a), wp[1] + dk * rng * math.sin(a))
            if _d(p, place) > 0.9 * rng or abs(p[0]) >= 1000 or abs(p[1]) >= 1000:
                continue
            if c.is_inside(p[0], p[1]) is True or not mod.walkable(c, p):
                continue
            out.append(p)
    return out, wp, n


def spot_for(sa, place, rng, here, stage, taken, gap=SGM1_SPOT_GAP_M):
    """(spot, out_of_tower_range). Nearest free spot out of tower range that covers the place; else the least exposed one."""
    cands, wp, n = _cands(sa, place, rng, stage)
    free = ([p for p in cands if all(_d(p, t) >= gap for t in taken)]     # STS1: the width of the unit, else the old gap
            or [p for p in cands if all(_d(p, t) >= SGM1_SPOT_GAP_M for t in taken)])
    safe = [p for p in free if tower_ok(sa, p)]
    if safe:
        return min(safe, key=lambda p: _d(p, here)), True
    if free:
        return max(free, key=lambda p: (tower_gap(sa, p), -_d(p, here))), False
    mod = _mod(sa)
    r = min(mod.ATT_MISSILE_COVER_M, SGM1_RANGE_K * rng)
    p = (wp[0] + n[0] * r, wp[1] + n[1] * r)
    while STS.STS1_ON and any(_d(p, t) < gap - 1.0 for t in taken):     # STS1: beside the others, not on the same point
        p = (p[0] - n[1] * gap, p[1] + n[0] * gap)
    return p, False


def _say(sa, uid, key, text):
    m = mem(sa)
    if m["state"].get(uid) != key:
        m["state"][uid] = key
        sa.tac.log(SGM1_PREFIX + text)


def duel(sa, st, miss, gate, foes):
    """Ids of the enemy missile units the waiting ones stay and shoot at (owner 21.12.), else an empty set. Own side: the
    waiting missile units that reach one of them; enemy side: every known missile unit that reaches a waiting unit. The
    ratio is MD1's loss forecast (twai_missileduel.forecast, unit data), enemies on a wall count SGM1_WALL_K times."""
    m, now = mem(sa), st["tick"]
    if not (SGM1_ON and SGM1_DUEL_ON and STS.STS1_ON):
        return set()
    if m.get("duel_t") == now:
        return m["duel"]
    m["duel_t"], m["duel"] = now, set()
    try:
        MD = sys.modules.get("twai_missileduel") or __import__("twai_missileduel")
        tac, c = sa.tac, sa.tac.city
        own = tac.own(st)
        wait = [u for u in miss if c.is_inside(u["x"], u["z"]) is not True and MD._free(u, foes) and MD._shooter(tac, u)]
        near = lambda e, r: any(STS._slack((u["x"], u["z"]), STS.half(sa, u), gate["pos"], [((e["x"], e["z"]), r)])   # noqa: E731
                                < STS.STS1_MARGIN_M for u in wait)
        shots = [e for e in foes if MD._free(e, own) and MD._shooter(tac, e) and near(e, MD._rng(tac, e))]
        team = [u for u in wait if any(_d((u["x"], u["z"]), (e["x"], e["z"])) <= MD._rng(tac, u) for e in shots)]
        if not team:
            m["duel_won"] = False
            return m["duel"]
        men = float(sum(u.get("men") or 0 for u in team)) or 1.0
        lose = sum((u.get("men") or 0) / men * MD.forecast(tac, u, team, [e])[0] * (SGM1_WALL_K if tac.elevated(e) is True else 1.0)
                   for u in team for e in shots)
        r = MD.forecast(tac, team[0], team, shots)[1] / max(lose, 1e-9)
        won = r >= (SGM1_LOSE_R if m.get("duel_won") else SGM1_WIN_R)
        m["duel_won"] = won
        _say(sa, "duel", (won, tuple(sorted(e["id"] for e in shots))), "missile duel %s against %s: ratio %.2f (on a wall x%.0f), %s" % (
            ", ".join(u["id"] for u in team), ", ".join(e["id"] for e in shots), r, SGM1_WALL_K,
            "they stay and shoot" if won else "they go out of its range"))
        if won:
            m["duel"] = {e["id"] for e in shots}
    except Exception as ex:  # noqa
        sa.tac.log(SGM1_PREFIX + "error %r (missile duel), they keep out of range" % (ex,))
    return m["duel"]


def duel_order(sa, st, u, miss, gate, foes):
    """(foes without the beaten missile units, order or None): u shoots the nearest beaten one in its range, never from
    inside the range of a live tower."""
    beat = duel(sa, st, miss, gate, foes)
    if not beat:
        return foes, None
    rest, here = [e for e in foes if e["id"] not in beat], (u["x"], u["z"])
    rng = (sa.tac.db.get(u["type"]).get("missile") or {}).get("range") or u.get("range") or 120
    tg = [e for e in foes if e["id"] in beat and _d((e["x"], e["z"]), here) <= rng]
    if not tg or sa.tac.city.is_inside(*here) is True or not STS.clear(sa, here, STS.half(sa, u), gate["pos"], (), STS.STS1_KEEP_M):
        return rest, None
    e = min(tg, key=lambda f: _d((f["x"], f["z"]), here))
    return rest, ({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                   "on_target_lost": "halt"}, "wins the missile duel against %s, shoots it" % e["id"])


def missile_order(sa, st, u, i, miss, stage, fwd, lat, gate, foes, opened):
    """One missile unit of the siege attack in the assault, breach or city phase: (group, why) or None (old behaviour)."""
    try:
        if not SGM1_ON:
            return None
        tac, c, m = sa.tac, sa.tac.city, mem(sa)
        mids = {x["id"] for x in miss}
        pl = places(sa, st, opened, mids)
        rng = (tac.db.get(u["type"]).get("missile") or {}).get("range") or u.get("range") or 120
        here = (u["x"], u["z"])
        exposed = not tower_ok(sa, here)
        if STS.STS1_ON:      # the whole front counts
            exposed = not STS.clear(sa, here, STS.half(sa, u), gate["pos"], (), STS.STS1_KEEP_M)
        tg = [e for e in [e for e in foes if tac.elevated(e) is True] + [e for e in foes if c.is_inside(e["x"], e["z"]) is True]
              if _d((e["x"], e["z"]), here) <= rng]

        def attack(e, why):
            return ({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                     "on_target_lost": "halt"}, why)

        def move(p, face, why):
            return ({"name": "Missiles %s" % u["id"], "units": [u["id"]], "task": "move", "to": list(p), "shape": "free",
                     "positions": [{"unit": u["id"], "x": p[0], "z": p[1]}], "face": list(face)}, why)
        if not pl:
            m["spot"].pop(u["id"], None)
            fo, o = duel_order(sa, st, u, miss, gate, foes)     # owner 21.12.: a duel they win keeps them there
            if o is not None:
                return o
            if STS.STS1_ON:      # waiting: also out of reach of the enemy missile units they do not beat
                exposed = not STS.clear(sa, here, STS.half(sa, u), gate["pos"], fo, STS.STS1_KEEP_M)
            if tg and not exposed:
                _say(sa, u["id"], "idle-shoot", "%s shoots from out of tower range, no assault works at the wall" % u["id"])
                e = min(tg, key=lambda f: _d((f["x"], f["z"]), here))
                return attack(e, "shoots %s from out of tower range" % e["id"])
            p = STS.missiles(sa, st, u, miss, stage, fwd, lat, gate, fo)
            _say(sa, u["id"], "rest", "%s stays out of tower range (no ram, ladder or tower works at the wall)" % u["id"])
            return move(p, gate["pos"], "waits out of tower range until an assault works at the wall")
        sp = m["spot"].get(u["id"])
        keys = {k for k, _v in pl}
        if sp is None or sp["key"] not in keys:
            load = {}
            for o in m["spot"].values():
                load[o["key"]] = load.get(o["key"], 0) + 1
            k, v = min(pl, key=lambda kv: (load.get(kv[0], 0), _d(kv[1]["pos"], here), kv[0]))
            p, safe = spot_for(sa, v["pos"], rng, here, stage, m["taken"] + [o["pos"] for k_, o in m["spot"].items() if k_ != u["id"] and k_ in mids],
                               STS.gate_step(sa, [u], SGM1_SPOT_GAP_M, cav=False))
            sp = m["spot"][u["id"]] = {"key": k, "pos": p, "safe": safe, "place": v["pos"], "why": v["why"]}
            _say(sa, u["id"], "spot%s%s" % (k, safe), ("%s covers %s from (%.0f, %.0f), out of tower range" if safe else
                 "%s covers %s from (%.0f, %.0f), the nearest tower reaches it: no spot out of range covers the place, "
                 "only while it works") % (u["id"], v["why"], p[0], p[1]))
        m["taken"].append(sp["pos"])
        arrived = _d(here, sp["pos"]) <= SGM1_ARRIVED_M
        if tg and (not exposed or arrived):
            e = min(tg, key=lambda f: _d((f["x"], f["z"]), sp["place"]))
            return attack(e, "covers the assault, shoots %s" % e["id"])
        return move(sp["pos"], sp["place"], "moves up to cover %s (%s)" % (sp["why"], "out of tower range" if sp["safe"]
                                                                          else "in tower range, only while it works"))
    except Exception as ex:  # noqa
        sa.tac.log(SGM1_PREFIX + "error %r (missile cover), the old order is used" % (ex,))
        return None
