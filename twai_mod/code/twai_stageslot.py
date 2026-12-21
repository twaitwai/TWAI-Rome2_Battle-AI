"""twai_stageslot.py - STS1 (owner siege test 21.12. 07:06): waiting places of the siege attack, side by side and out of reach.

Owner: "the archers were inside the range" and "the cavalry bunched up on two spots instead of standing side by side".

The existing rule is Z13 (twai_siege: the army stages out of tower range) with SGM1 for the missiles. Why it failed:
- Reach: ATT_TOWER_RANGE_M is the owner's Rome II value (190 m). The stone towers of MK1212 shoot 220 m
  (att_arrow_tower_stone_normal in 'proj' of the mod set's twai_ammo_<SET>.json). A1.6 stood 209 m from a tower. Only the
  centre of a unit was looked at, never its ends (78 m wide), and the missile slots lay 15 m in FRONT of the checked point.
- Places: every second rider got the same point (side = i % 2, one point per flank), the missiles stood 35 m apart with
  78 m wide units.

Rule (switch STS1_ON), used by twai_siege.stage_point, _foot_groups, _other_groups, twai_siegemiss and twai_siegecav.spot:
- tower_range(): the longest wall tower arrow of the loaded data, never below ATT_TOWER_RANGE_M; no data: STS1_TOWER_M.
- clear(): the whole front of a unit is out of reach of every live tower and of every enemy missile unit it knows
  (twai_unitq.enemy_range, as twai_genfire), plus a margin. Enemy artillery and bastions are left out: they shoot 320 m
  and more, no staging line can stay out of that.
- place(): one slot per unit. The free place nearest to its old one that is clear, walkable along the whole front, outside
  the city and not on the slot of another unit. A rider side fills outwards, then gets a second row. The slot is kept while
  it stays good, so orders do not flicker.
- Nothing clear: the enemy missiles are dropped from the check first, then the towers (the least exposed place), never the
  "one slot per unit" part.
Log prefix "STS1: ". Never raises: on an error the old point is used.
"""
import math
import sys

from twai_unitq import dist_pt as _d
from twai_unitq import enemy_range as _erange   # as twai_genfire._reach

STS1_ON = True            # owner 17.11.: new switches on (the owner turns it off if his game test shows a problem)
STS1_TOWER_M = 220.0      # guessed: tower range when the data has no tower arrow (the MK1212 stone tower)
STS1_MARGIN_M = 15.0      # guessed: a new place stays this far beyond every range (as SGM1_MARGIN_M)
STS1_KEEP_M = 5.0         # guessed: a place that is held stays good down to this margin
STS1_GAP_M = 8.0          # guessed: gap between two neighbours (twai_exec.DEFAULT_GAP is 6)
STS1_DEPTH_FOOT_M = 14.0  # guessed: rows of foot and missiles this far apart in depth do not touch (old: 15 m)
STS1_DEPTH_CAV_M = 40.0   # guessed: ... with a rider unit in the pair
STS1_CAV_EDGE_M = 100.0   # guessed: riders never start nearer to the staging point than this (centre line of the foot)
STS1_CAV_ROW_M = 45.0     # second rider row this far behind the first (as the foot rows)
STS1_CAV_SPAN_M = 140.0   # guessed: a rider goes this far out (three units abreast) before it takes the second row
STS1_BACK_M = 200.0       # a place moves back at most this far to get out of reach
STS1_OUT_M = 400.0        # ... and sideways at most this far
STS1_SLACK_M = 5.0        # a held slot may overlap its neighbour by this much before it moves (widths change)
STS1_RETRY_S = 10         # a place that is not clear is searched again after this many game seconds
STS1_PREFIX = "STS1: "


def _mod(sa):
    return sys.modules.get("twai_siege") or __import__("twai_siege")


def _p(u):
    return (u["x"], u["z"])


def mem(sa):
    m = getattr(sa, "_sts1", None)
    if m is None:
        m = sa._sts1 = {"slots": {}, "w": {}, "side": {}, "back": {}, "said": {}, "foot": [], "body": [], "stage": None, "dead": set(), "step": {}}
    return m


def _say(sa, key, val, text):
    s = mem(sa)["said"]
    if s.get(key) != val:
        s[key] = val
        sa.tac.log(STS1_PREFIX + text)


# ---------------------------------------------------------------- reach
_RANGE = [None, None]     # the ammo table last looked at and its tower range


def _data_range(mod):
    """Longest range of the arrows of a wall tower in the loaded ammo table (load order of this PC), None without data.
    Wall towers only: no siege towers ("fighting"), ships ("nav") or bastion engines."""
    try:
        proj = mod.ammo_json().get("proj") or {}
        if _RANGE[0] is not proj:
            r = [float(v[0]) for k, v in proj.items() if "arrow_tower" in k and v and v[0]]
            _RANGE[:] = [proj, max(r) if r else None]
        return _RANGE[1]
    except Exception:  # noqa
        return None


def tower_range(sa):
    """(range in metres, where it comes from)."""
    mod = _mod(sa)
    if not STS1_ON:
        return mod.ATT_TOWER_RANGE_M, "constant"
    r = _data_range(mod)
    if r is None:
        return max(mod.ATT_TOWER_RANGE_M, STS1_TOWER_M), "guessed"
    return max(mod.ATT_TOWER_RANGE_M, r), "unit data"


def note(sa, st):
    """Once per tick: which towers are destroyed (b= health of the bridge). A tower without a health value lives."""
    m, c = mem(sa), sa.tac.city
    dead = set()
    blds = st.get("buildings") or {}
    if blds:
        for q in getattr(c, "pieces", None) or []:
            h = (blds.get(q.get("k")) or {}).get("health")
            if q.get("cat") == "fort_tower" and isinstance(h, (int, float)) and h <= _mod(sa).ATT_GATE_OPEN_HEALTH:
                dead.add(tuple(q["pos"]))
    m["dead"] = dead


def towers(sa):
    dead = mem(sa)["dead"]
    return [t for t in (getattr(sa.tac.city, "tower_pts", None) or []) if tuple(t) not in dead]


def shooters(sa, foes):
    """[(point, range)] of the enemy missile units he knows: seen, not routing, not out of ammunition, no artillery."""
    tac, out = sa.tac, []
    for e in foes or ():
        if e.get("routing") or e.get("visible") is False or e.get("ammo") == 0:
            continue
        r = _erange(tac, e)
        if r <= 0:
            continue
        try:
            if tac.foe_role(e) == "artillery":
                continue
        except Exception:  # noqa
            pass
        out.append((_p(e), r))
    return out


def _seg_d(q, a, b):
    vx, vz = b[0] - a[0], b[1] - a[1]
    n = vx * vx + vz * vz
    t = 0.0 if n < 1e-9 else max(0.0, min(1.0, ((q[0] - a[0]) * vx + (q[1] - a[1]) * vz) / n))
    return math.hypot(q[0] - a[0] - t * vx, q[1] - a[1] - t * vz)


def _front(p, hw, face):
    """The two ends of the front of a unit at p that looks at face."""
    fx, fz = face[0] - p[0], face[1] - p[1]
    n = math.hypot(fx, fz)
    if n < 1.0 or hw <= 0:
        return p, p
    lx, lz = -fz / n * hw, fx / n * hw
    return (p[0] - lx, p[1] - lz), (p[0] + lx, p[1] + lz)


def zones(sa, foes=()):
    """[(point, range)] of everything that shoots: live towers and the enemy missile units he knows."""
    R = tower_range(sa)[0]
    return [(t, R) for t in towers(sa)] + shooters(sa, foes)


def _slack(p, hw, face, zs):
    a, b = _front(p, hw, face)
    return min([_seg_d(q, a, b) - r for q, r in zs] or [1e9])


def slack(sa, p, hw, face, foes=()):
    """Metres between the front of the unit and the nearest edge of any reach (negative: something reaches it)."""
    return _slack(p, hw, face, zones(sa, foes))


def clear(sa, p, hw, face, foes=(), margin=None):
    return slack(sa, p, hw, face, foes) >= (STS1_MARGIN_M if margin is None else margin)


# ---------------------------------------------------------------- slots
def half(sa, u):
    """Half the width of a unit: the largest the bridge reported so far (a marching unit is narrower than it stands)."""
    from twai_patharound import half_width
    w = mem(sa)["w"]
    w[u["id"]] = max(w.get(u["id"], 0.0), half_width(u))
    return w[u["id"]]


def _ground(sa, p, hw, face):
    """Outside the city and walkable (no houses, no water) at the middle and both ends, inside the map."""
    c, mod = sa.tac.city, _mod(sa)
    a, b = _front(p, hw, face)
    for q in (p, a, b):
        if abs(q[0]) >= 1000 or abs(q[1]) >= 1000 or c.is_inside(q[0], q[1]) is True or not mod.walkable(c, q):
            return False
    return True


def _hit(p, hw, cav, others, fwd, lat, slk=0.0):
    """True when the place p touches one of others [(point, half width, is_rider)]."""
    for q, h2, cav2 in others:
        dx, dz = p[0] - q[0], p[1] - q[1]
        if (abs(dx * lat[0] + dz * lat[1]) < hw + h2 + STS1_GAP_M - slk
                and abs(dx * fwd[0] + dz * fwd[1]) < (STS1_DEPTH_CAV_M if cav or cav2 else STS1_DEPTH_FOOT_M) - slk):
            return True
    return False


def begin(sa, st, groups, placed, stage):
    try:
        if STS1_ON:
            _begin(sa, st, groups, placed, stage)
    except Exception as ex:  # noqa
        sa.tac.log(STS1_PREFIX + "error %r (own units), the places are searched without them" % (ex,))


def _begin(sa, st, groups, placed, stage):
    """Before the places of a tick: destroyed towers, dead units, and where the other own units stand or go (the foot line,
    siege equipment, artillery). placed: ids that get their place here (missiles, riders, general)."""
    m, tac = mem(sa), sa.tac
    note(sa, st)
    if m["stage"] is None or _d(m["stage"], stage) > 1.0:
        m["stage"], m["slots"], m["side"] = tuple(stage), {}, {}
    own = {u["id"]: u for u in tac.own(st)}
    for k in [k for k in m["slots"] if k not in own]:
        m["slots"].pop(k)
    from twai_exec import compute_slots, DEFAULT_GAP
    m["foot"], done = [], set()
    st2 = {"by_id": own, "dp1_width": st.get("dp1_width")}
    for g in groups:
        ids = [i for i in g.get("units") or [] if i in own and i not in placed]
        if g.get("task") != "move" or not ids:
            continue
        try:
            sl = compute_slots(dict(g, units=ids, gap=g.get("gap", DEFAULT_GAP), shape=g.get("shape", "line")), st2)
        except Exception:  # noqa
            sl = {}
        for i, p in sl.items():
            m["foot"].append((tuple(p), half(sa, own[i]), own[i].get("kind") == "cav"))
            done.add(i)
    m["body"] = []      # units that stand (or fight) somewhere without a march order
    for i, u in own.items():
        if i not in placed and i not in done and sa.tac.city.is_inside(u["x"], u["z"]) is not True:
            m["body"].append((_p(u), half(sa, u), u.get("kind") == "cav"))


def _others(sa, uid, held=False):
    """What a slot must not touch. A held slot does not give way to a unit that only passes (a ram on its way)."""
    m = mem(sa)
    return m["foot"] + ([] if held else m["body"]) + [(s["pos"], s["hw"], s["cav"]) for i, s in m["slots"].items() if i != uid]


def place(sa, st, u, cands, face, fwd, lat, foes, what):
    """The slot of u: the held one while it is good, else the first good one of cands (sorted by how much they are liked)."""
    m, now, uid = mem(sa), st["tick"], u["id"]
    hw, cav = half(sa, u), u.get("kind") == "cav"
    oth = _others(sa, uid)
    s = m["slots"].get(uid)
    if s is not None and s["what"] == what:
        s["hw"] = hw
        if not _hit(s["pos"], hw, cav, _others(sa, uid, True), fwd, lat, STS1_SLACK_M):
            if clear(sa, s["pos"], hw, face, foes, STS1_KEEP_M) or now - s["t"] < STS1_RETRY_S:
                return s["pos"]
    good = lambda p: not _hit(p, hw, cav, oth, fwd, lat) and _ground(sa, p, hw, face)  # noqa: E731
    zs, zt = zones(sa, foes), zones(sa)
    kind = "out of reach"
    best = next((p for p in cands if _slack(p, hw, face, zs) >= STS1_MARGIN_M and good(p)), None)
    if best is None:
        best = next((p for p in cands if _slack(p, hw, face, zt) >= STS1_MARGIN_M and good(p)), None)
        kind = "out of tower range, an enemy missile unit reaches it"
    if best is None:
        best = max((p for p in cands if good(p)), key=lambda p: _slack(p, hw, face, zs), default=None)
        kind = "no place out of reach, the least exposed one"
    if best is None:
        best = next((p for p in cands if not _hit(p, hw, cav, oth, fwd, lat)), cands[0])
        kind = "no free ground, own place kept apart"
    m["slots"][uid] = {"pos": best, "hw": hw, "cav": cav, "what": what, "t": now}
    _say(sa, uid, (round(best[0]), round(best[1]), kind), "%s %s waits at (%.0f, %.0f), %.0f m wide, %s (towers %.0f m, %s)" % (
        what, uid, best[0], best[1], 2 * hw, kind, tower_range(sa)[0], tower_range(sa)[1]))
    return best


def _at(stage, fwd, lat, a, b):
    """The point a metres sideways and b metres towards the gate from the staging point."""
    return (stage[0] + lat[0] * a + fwd[0] * b, stage[1] + lat[1] * a + fwd[1] * b)


def _lat_of(u, stage, lat):
    return (u["x"] - stage[0]) * lat[0] + (u["z"] - stage[1]) * lat[1]


def _around(stage, fwd, lat, a0, b0):
    """Places around (a0, b0), nearest first: back up to STS1_BACK_M, sideways up to STS1_OUT_M."""
    off = [(s * k, b) for k in range(0, int(STS1_OUT_M) + 1, 10) for s in ((1, -1) if k else (1,))
           for b in range(0, int(STS1_BACK_M) + 1, 10)]
    off.sort(key=lambda o: (abs(o[0]) + o[1], o[1]))
    return [_at(stage, fwd, lat, a0 + a, b0 - b) for a, b in off]


def missiles(sa, st, u, miss, stage, fwd, lat, gate, foes, used=()):
    """Slot of a missile unit in front of (or, when a tower reaches that, behind) the staging line, side by side."""
    try:
        if STS1_ON:
            if u["id"] not in mem(sa)["slots"]:      # all at once, from the middle outwards, in the order they stand
                row = sorted(miss, key=lambda v: _lat_of(v, stage, lat))
                tot = sum(2 * half(sa, v) for v in row) + STS1_GAP_M * (len(row) - 1)
                a, base = -tot / 2.0, {}
                for v in row:
                    base[v["id"]] = a + half(sa, v)
                    a += 2 * half(sa, v) + STS1_GAP_M
                for v in sorted(row, key=lambda v: abs(base[v["id"]])):
                    if v["id"] == u["id"] or (v["id"] not in mem(sa)["slots"] and v["id"] not in used):
                        place(sa, st, v, _around(stage, fwd, lat, base[v["id"]], 15.0), gate["pos"], fwd, lat, foes, "missiles")
            return place(sa, st, u, _around(stage, fwd, lat, _lat0(sa, u, stage, lat), 15.0), gate["pos"], fwd, lat, foes,
                         "missiles")
    except Exception as ex:  # noqa
        sa.tac.log(STS1_PREFIX + "error %r (missiles), the old slot is used" % (ex,))
    i = next((k for k, v in enumerate(miss) if v["id"] == u["id"]), 0)
    return _at(stage, fwd, lat, (i - len(miss) / 2.0) * 35.0, 15.0)


def _lat0(sa, u, stage, lat):
    """Sideways offset of the held slot of u (a new search starts there), else of the unit."""
    s = mem(sa)["slots"].get(u["id"])
    p = s["pos"] if s else _p(u)
    return (p[0] - stage[0]) * lat[0] + (p[1] - stage[1]) * lat[1]


def _cav_cands(sa, u, side, stage, fwd, lat):
    """Places of a rider on its flank: beside everything that stands there, outwards, then the next row behind."""
    hw = half(sa, u)
    edge = STS1_CAV_EDGE_M - 0.5 * STS1_GAP_M
    for q, h2, cav in mem(sa)["foot"] + mem(sa)["body"] + [(s["pos"], s["hw"], s["cav"]) for s in mem(sa)["slots"].values()]:
        a = ((q[0] - stage[0]) * lat[0] + (q[1] - stage[1]) * lat[1]) * side
        b = (q[0] - stage[0]) * fwd[0] + (q[1] - stage[1]) * fwd[1]
        if not cav and a > 0 and -90.0 < b < 60.0:     # the staging line, not a ram that is far ahead
            edge = max(edge, a + h2)
    a0 = edge + STS1_GAP_M + hw
    out = [(k + b * STS1_CAV_SPAN_M / STS1_CAV_ROW_M, k, b) for k in range(0, int(STS1_OUT_M) + 1, 5)
           for b in range(0, int(STS1_BACK_M) + 1, 15)]
    out.sort()
    return [_at(stage, fwd, lat, side * (a0 + k), -30.0 - b) for _c, k, b in out]


def rider(sa, st, u, cav, stage, fwd, lat, gate, foes, used=()):
    """Slot of a rider on the flank of the staging line. The riders are split over both flanks by where they stand."""
    i = next((k for k, v in enumerate(cav) if v["id"] == u["id"]), 0)
    try:
        if STS1_ON:
            m = mem(sa)
            new = [v for v in cav if v["id"] not in m["side"] and (v["id"] not in used or v["id"] == u["id"])]
            if new:
                row = sorted(new, key=lambda v: _lat_of(v, stage, lat))
                n = {s: sum(1 for x in cav if m["side"].get(x["id"]) == s) for s in (1, -1)}
                left = max(0, min(len(row), (len(row) + n[1] - n[-1] + (1 if _lat_of(row[len(row) // 2], stage, lat) < 0
                                                                     else 0)) // 2))
                for k, v in enumerate(row):
                    m["side"][v["id"]] = -1 if k < left else 1
                for v in sorted(new, key=lambda v: m["side"][v["id"]] * _lat_of(v, stage, lat)):   # the inner riders take the inner places
                    place(sa, st, v, _cav_cands(sa, v, m["side"][v["id"]], stage, fwd, lat), gate["pos"], fwd, lat, foes,
                          "riders")
            return place(sa, st, u, _cav_cands(sa, u, m["side"][u["id"]], stage, fwd, lat), gate["pos"], fwd, lat, foes,
                         "riders")
    except Exception as ex:  # noqa
        sa.tac.log(STS1_PREFIX + "error %r (riders), the old slot is used" % (ex,))
    return _at(stage, fwd, lat, (1 if i % 2 == 0 else -1) * 140.0, -30.0)


def general(sa, st, u, stage, fwd, lat, gate, foes):
    """Slot of the general behind the staging line."""
    try:
        if STS1_ON:
            return place(sa, st, u, _around(stage, fwd, lat, 0.0, -70.0), gate["pos"], fwd, lat, foes, "general")
    except Exception as ex:  # noqa
        sa.tac.log(STS1_PREFIX + "error %r (general), the old slot is used" % (ex,))
    return _at(stage, fwd, lat, 0.0, -70.0)


def foot_row(sa, st, row, p, fwd, gate, foes, k=0):
    """Centre of a foot row at the staging line, moved back until no tower and no known enemy missile unit reaches any of
    its units. The shift only grows (no to and fro)."""
    try:
        if not STS1_ON or not row:
            return p
        m = mem(sa)
        note(sa, st)
        lat = (-fwd[1], fwd[0])
        tot = sum(2 * half(sa, v) for v in row) + 6.0 * (len(row) - 1)
        ok = lambda q, foes_: clear(sa, q, tot / 2.0, (q[0] + fwd[0] * 100, q[1] + fwd[1] * 100), foes_, STS1_KEEP_M)  # noqa: E731
        s0 = m["back"].get(k, 0)
        for fo in (foes, ()):
            for s in range(int(s0), int(STS1_BACK_M) + 1, 10):
                q = (p[0] - fwd[0] * s, p[1] - fwd[1] * s)
                if not _ground(sa, q, 0.0, _at(q, fwd, lat, 0, 100)):
                    break
                if ok(q, fo):
                    if s != s0:
                        m["back"][k] = s
                        _say(sa, ("foot", k), s, "foot row %d of the staging line stands %d m farther back (out of reach)" % (k + 1, s))
                    return q
        return (p[0] - fwd[0] * s0, p[1] - fwd[1] * s0)
    except Exception as ex:  # noqa
        sa.tac.log(STS1_PREFIX + "error %r (foot row), the old place is used" % (ex,))
        return p


def gate_step(sa, units, old, cav=True):
    """Distance between two spots of riders outside a gate (cav) or of missile units that cover an assault: the widest unit
    the bridge reported plus the gap, never under `old`. It only grows. Units without a width: old."""
    m = mem(sa)["step"]
    if STS1_ON:
        for u in units:
            if u.get("width"):
                m[cav] = max(m.get(cav, 0.0), 2 * half(sa, u) + STS1_GAP_M)
    return max(old, m.get(cav, 0.0)) if STS1_ON else old


def gate_spot(sa, i, base, out, side, step):
    """The i-th spot outside a gate: rows beside the base, the next row STS1_CAV_ROW_M farther out. out: unit vector away
    from the gate. side: unit vector of the free side, or None (then both sides in turn). Points inside the city or on
    unwalkable ground are left out (before, all of them fell back to the base: the riders stood on one point)."""
    c, mod, n = sa.tac.city, _mod(sa), 0
    per = int(STS1_CAV_SPAN_M / step) + 1
    for j in range(40 * per):
        r, k = j // per, j % per
        if side is None:
            k, sd = (k + 1) // 2 * (1 if k % 2 else -1), (-out[1], out[0])
        else:
            sd = side
        p = (base[0] + sd[0] * k * step + out[0] * r * STS1_CAV_ROW_M, base[1] + sd[1] * k * step + out[1] * r * STS1_CAV_ROW_M)
        if j and (c.is_inside(p[0], p[1]) is True or not mod.walkable(c, p)):
            continue
        if n == i:
            return p
        n += 1
    return (base[0] + out[0] * i * step, base[1] + out[1] * i * step)
