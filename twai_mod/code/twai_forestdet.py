"""twai_forestdet.py - FD1 (design twai_dev/docs/FA_forest_detachment_design.md, phase FA-C; owner 30.11. and 01.12.):
the hidden forest detachment of a plain field battle. The ID FA1 is taken by twai_faceflank, so this package is FD1.

Owner 01.12.: "Claude should also be able to order smarter things like a wing hiding in the forest"; Claude advises,
TWAI executes. Owner facts (design): every unit hides in forest except elephants, running in forest keeps it hidden,
in forest he spots at the tree range (spot_dist_tree of his spotting group x our hiding_scalar), hidden 5 s after
entering, never seen walking in, power ratio decides, riders never frontal into spears, off in night battles.

Rules (plain field battle only, twai_detailstrike.plain; not at night ("Night battle." in tac.battle text); VIS1 on;
the TR1 terrain knows ground types; one detachment per battle; every level):
- Ground truth: the bridge field `visible` of our own units (is_visible_to_alliance of his alliance, cached by the
  bridge and re-read every 5 ticks). A unit counts as unseen after FD1_UNSEEN_S of False in a row; None (no reading,
  twai_noextra.txt) never counts as unseen: no start, log once.
- Model: his known units (VIS1 view, ghosts too) walk from where they stand to our line (his way ends FD1_FRONT_M in
  front of our nearest line 1 unit). A forest cell is safe for our unit when it is farther than his tree range x our
  hiding_scalar + FD1_MARGIN_M from every such way; an open cell needs his open min range instead. Ranges per his
  spotting group from the load order table spotting_and_hiding_values (read once per game folder, no cache file),
  else the guessed FD1_TREE_DEFAULT_M / FD1_MIN_DEFAULT_M.
- Who: own units that can hide in forest (json attribute hide_forest, hide_scrub_and_forest or stalk), never
  elephants, chariots, artillery, the general or missile units, not routing, not in melee, at least FD1_MEN_SHARE of
  their start men, no directive, no PT1 task, free for class "task" (twai_arbclaim), unseen. Without a hint: the
  reserve first, then hammer riders, then line 2 (ROLE_PREF); foot before riders, then the best charge; riders only
  with a forest path of at most FD1_CAV_FOREST_M. Up to FD1_MAX_UNITS while the rest of our army keeps FD1_REST_R
  against his full army (ARMY1 total).
- Claude's hint (no schema change): the plan's ambush_point or a key_terrain point with use "hide" that has a hidden
  wait cell within FD1_HINT_NEAR_M is the preferred forest, and Claude's role "ambush" units are the members (filtered
  by the same rules). A Claude point that is no forest leaves the ambush role units to Tactician.ambush_groups.
- Where: a wait cell deep in forest (FD1_WAIT_RING cells of forest round it), safe, at most FD1_STRIKE_M from our
  line front and at most FD1_BACK_M behind it; each member its own cell (FD1_SPACING_M apart, within FD1_GROUP_M).
- Way: the open walk to the nearest safe forest entry (FD1_PATH_RING clearance) is at most FD1_OPEN_MAX_M and every
  point of it beyond his open min range; then an A* over safe forest cells (8-connected, no corner cuts), waypoints
  every FD1_WP_M at most. The walk is simulated with the executor's waypoint rule (twai_exec.WAYPOINT_REACHED): once
  in forest it never leaves it, else no way. Arrival within FD1_WALK_MAX_S (run speed, forest speed of TR1 effects);
  the walk is given up FD1_WALK_EXTRA_S after the arrival time at walking speed (B1b walks tired units).
- Job: "FD1 walk <uid>" (move, run, remaining waypoints), "FD1 wait <uid>" at the cell, "FD1 strike <uid>" (attack
  from the rear at a run). Arbiter class task (twai_arbiter.OWNERS row "FD1 "), claims written every tick, released
  at the end. Strike when his line is bound (FD1_BOUND_N of his units in melee with ours for FD1_BOUND_S), or at
  once when spotted (visible on the open walk, or FD1_HIDE_S after entering the forest) or his unit comes within his
  detection range, or Claude's ambush_trigger_m is reached: target = his bound units (his general, then missiles,
  then the nearest) or his general or missiles within FD1_HELP_M x 2 of them, reached within FD1_STRIKE_S, local
  ratio (twai_detailstrike.value) of the team plus our units on it at least FD1_STRIKE_R, riders never on a free
  spear and never past a spear front. Spotted or threatened without a strike: abort. Abort too when the rest ratio
  falls under FD1_REST_ABORT_R, the battle is hopeless, the walk or the wait lasts too long. At the end the units go
  back to their role groups (an "ambush" role becomes "reserve" so the old ambush walk does not send them again).
Log "FD1: ...". Never raises ("FD1 error: ..."). No import of twai_tactics or twai_exec. Switch FD1_ON: off, no group,
no claim, no log, no state. All numbers below are guessed (Nachtrag_FD1) unless marked owner.
"""
import heapq
import math
import sys

import twai_enemyview as VI   # VIS1: his known units (visible, hidden shooters, ghosts)

FD1_ON = True
FD1_CELL_M = 8.0           # grid cell (design: the TERR2 8 m grid)
FD1_PATH_RING = 2          # a path cell needs forest this many cells round it (clearance for the waypoint cut)
FD1_WAIT_RING = 2          # a wait cell needs forest this many cells round it
FD1_MARGIN_M = 40.0        # safe: beyond his detection range by this much
FD1_FRONT_M = 25.0         # his units bind this far in front of our line units (CONTACT)
FD1_STRIKE_M = 320.0       # a wait cell at most this far from our line front
FD1_BACK_M = 60.0          # ... and at most this far behind it
FD1_OPEN_MAX_M = 200.0     # open walk to the forest entry at most this long
FD1_PATH_MAX_M = 1000.0    # forest path at most this long
FD1_CAV_FOREST_M = 250.0   # riders only with a forest path at most this long (design: short, speed 0.7)
FD1_PAD_M = 200.0          # A* box: the bounding box of entry and wait cell plus this
FD1_MAX_CELLS = 40000      # A* box at most this many cells
FD1_WP_M = 45.0            # waypoints at most this far apart (design: 30 to 50 m)
FD1_SIM_STEP_M = 4.0       # walk simulation step
FD1_WALK_MAX_S = 240.0     # arrival (at a run) at most this long after the start
FD1_WALK_EXTRA_S = 30.0    # the walk is given up this long after the arrival at a walk (B1b may slow tired units)
FD1_WAIT_MAX_S = 420.0     # waiting hidden at most this long, then back
FD1_HIDE_S = 10.0          # owner 30.11.: hidden 5 s after entering the forest, plus 5 s bridge lag
FD1_UNSEEN_S = 6.0         # unseen (bridge) at least this long before the start (one read cycle of 5 ticks)
FD1_MAX_UNITS = 3          # design: 1 to 3 units
FD1_MEN_SHARE = 0.6        # a member has at least this share of its start men
FD1_REST_R = 1.0           # the rest of our army against his full army at the start
FD1_REST_ABORT_R = 0.85    # ... below this during the job: the army needs them
FD1_BOUND_N = 2            # his line is bound: this many of his units in melee with ours ...
FD1_BOUND_S = 8.0          # ... for this long
FD1_STRIKE_R = 1.2         # local ratio of the strike
FD1_STRIKE_S = 120.0       # the target reached within this (run speed)
FD1_HELP_M = 40.0          # his units this near the target are its help
FD1_SPACING_M = 40.0       # wait cells of two members at least this far apart
FD1_GROUP_M = 120.0        # ... and at most this far from the first member's
FD1_AT_SPOT_M = 15.0       # at the wait cell
FD1_HINT_NEAR_M = 60.0     # a Claude point this near a hidden wait cell is a forest hint
FD1_PLAN_EVERY_S = 5.0     # planning at most this often
FD1_TRIES = 12             # wait cells tried per member (way, time, simulated walk)
FD1_STRIKE_MAX_S = 120.0   # the strike groups are held at most this long
FD1_TREE_DEFAULT_M = 250.0  # no spotting table: tree range (above every DeI value of the FA-A research)
FD1_MIN_DEFAULT_M = 450.0   # no spotting table: open min range (above every DeI value)
FD1_SAY_S = 30             # a "no detachment" reason at most this often
SRC = "FD1"
NAME_WALK, NAME_WAIT, NAME_STRIKE = "FD1 walk %s", "FD1 wait %s", "FD1 strike %s"
HIDE_ATTRS = ("hide_forest", "hide_scrub_and_forest", "stalk")
NO_ROLES = ("elephant", "chariot", "artillery", "general", "missile_inf", "missile_cav", "javelin_inf")
SELF_ROLES = ("line2", "reserve", "hammer_left", "hammer_right")
ROLE_PREF = {"ambush": 0, "reserve": 0, "hammer_left": 1, "hammer_right": 1, "line2": 2}   # the army spares these first
SIGHT_TABLE = "spotting_and_hiding_values_tables"
_SIGHT = {}   # game folder -> {spotting group: {"tree", "min"}} (read once per process)


# ---------------------------------------------------------------- helpers

def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _now(st):
    return (st or {}).get("tick") or 0


def _alive(u):
    return (u.get("men") or 0) > 0 and not u.get("routing")


def _names(ids):
    return ", ".join(sorted(ids, key=lambda i: (len(i), i)))


def _err(tac, e):
    if not tac.__dict__.get("_fd1_err"):
        tac.__dict__["_fd1_err"] = True
        tac.log("FD1 error: %s" % e)


def _mem(tac, now):
    m = tac.__dict__.get("_fd1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_fd1"] = {"tick": None, "job": None, "jobs": 0, "said": {}, "unseen": {}, "forest": {},
                                    "next": 0}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text, every=None):
    every = FD1_SAY_S if every is None else every
    last = m["said"].get(key)
    if last is None or (every and now - last >= every):
        m["said"][key] = now
        tac.log(text)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _json(tac, u):
    try:
        return tac.db.get(u["type"]) or {}
    except Exception:  # noqa: BLE001
        return {}


def _gen(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa: BLE001
        return bool(u.get("general"))


def _rider(tac, u):
    try:
        return bool(_mod("twai_linekeep").is_cav_u(tac, u))
    except Exception:  # noqa: BLE001
        return u.get("kind") == "cav"


def _spear(tac, u):
    try:
        return bool(_mod("twai_linekeep").spear_type(tac, u))
    except Exception:  # noqa: BLE001
        return False


def _missile(tac, u):
    return _role(tac, u) in ("missile_inf", "javelin_inf", "missile_cav", "artillery")


def _pw(tac, u):
    try:
        return max(0.0, float(tac.power(u)))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def _hs(tac, u):
    v = _num(_json(tac, u).get("hiding_scalar"))
    return v if v and v > 0 else 1.0


def _speed(tac, u, walk=False):
    d = _json(tac, u)
    v = (_num(d.get("speed_walk")) or _num(d.get("speed_run"))) if walk else         (_num(d.get("speed_run")) or _num(d.get("speed_walk")))
    return v if v and v > 0 else 3.0


def _forest_speed(tac, u):
    """Speed factor of the unit in forest from the TR1 ground effects (1.0 when unknown)."""
    try:
        GX, TM = _mod("twai_groundfx"), _mod("twai_terrainmap")
        f = float(GX.speed(TM.effects(tac), GX.category(tac, u), "forest"))
        return f if 0.05 <= f <= 1.5 else 1.0
    except Exception:  # noqa: BLE001
        return 1.0


def _acl():
    return _mod("twai_arbclaim")


def _melee(u, others):
    return bool(_mod("twai_linekeep").melee(u, others))


def _reach():
    return float(getattr(sys.modules.get("twai_exec"), "WAYPOINT_REACHED", 25.0))


# ---------------------------------------------------------------- spotting ranges of the load order

def sight(tac):
    """{his spotting group: {"tree": m, "min": m}} of the load order; tests inject tac._fd1_sight. {} when unknown."""
    inj = tac.__dict__.get("_fd1_sight")
    if inj is not None:
        return inj
    g = getattr(tac, "game_dir", None)
    if not g:
        return {}
    if g not in _SIGHT:
        _SIGHT[g] = _read_sight(g)
    return _SIGHT[g]


def _read_sight(g):
    try:
        M, TD = _mod("twai_mapfiles"), _mod("twai_db")
        schema = TD.load_schema(M.schema_path(g))
        src = []
        for name, pack in M.active_db_packs(g):
            files = {i.rsplit("\\", 1)[-1]: M.read_pack_file(pack, i)
                     for i in M.pack_files(pack, "db\\%s\\" % SIGHT_TABLE)}
            if files:
                src.append((name, files))
        out = {}
        for r in (M.merge_rows(src, SIGHT_TABLE, schema) if src else []):
            if r.get("key"):
                out[r["key"]] = {"tree": _num(r.get("spot_dist_tree")), "min": _num(r.get("visibility_min_spot_range"))}
        return out
    except Exception:  # noqa: BLE001
        return {}


def ranges(tac, e):
    """(tree range, open min range) in metres of his unit e: its spotting group (json "spot") in the table."""
    row = sight(tac).get(_json(tac, e).get("spot")) or {}
    return (row.get("tree") or FD1_TREE_DEFAULT_M, row.get("min") or FD1_MIN_DEFAULT_M)


# ---------------------------------------------------------------- terrain grid

def _terrain(tac):
    TM = sys.modules.get("twai_terrainmap")
    if TM is None or not getattr(TM, "TR1_ON", False):
        return None
    try:
        bt = TM.terrain(tac)
        return bt if bt is not None and bt.features() else None
    except Exception:  # noqa: BLE001
        return None


def _key(p):
    return (int(math.floor(p[0] / FD1_CELL_M)), int(math.floor(p[1] / FD1_CELL_M)))


def _cen(k):
    return ((k[0] + 0.5) * FD1_CELL_M, (k[1] + 0.5) * FD1_CELL_M)


class Grid:
    """Forest cells of the battle terrain on the FD1 lattice (memo per battle) and the safety of a cell."""

    def __init__(self, bt, memo):
        self.bt, self.memo = bt, memo

    def forest(self, k):
        v = self.memo.get(k)
        if v is None:
            c = _cen(k)
            try:
                v = bool(self.bt.forest(*c)) and bool(self.bt.passable(*c))
            except Exception:  # noqa: BLE001
                v = False
            self.memo[k] = v
        return v

    def at(self, p):
        return self.forest(_key(p))

    def deep(self, k, ring):
        return all(self.forest((k[0] + i, k[1] + j)) for i in range(-ring, ring + 1) for j in range(-ring, ring + 1))


def _seg_d(p, a, b):
    ax, az = b[0] - a[0], b[1] - a[1]
    L2 = ax * ax + az * az
    k = 0.0 if L2 <= 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * az) / L2))
    return _d(p, (a[0] + k * ax, a[1] + k * az))


def ways(tac, his, front, horizon=None):
    """His predicted ways: (from, to, tree range, open min range) per known unit; he walks to our nearest line unit
    (with horizon: only as far as he runs in that many seconds)."""
    out = []
    for e in his:
        a = _p(e)
        b = a
        if front:
            f = min(front, key=lambda q: _d(q, a))
            L = _d(a, f)
            if L > FD1_FRONT_M:
                k = (L - FD1_FRONT_M) / L
                if horizon is not None:
                    k = min(k, _speed(tac, e) * horizon / L)
                b = (a[0] + (f[0] - a[0]) * k, a[1] + (f[1] - a[1]) * k)
        tree, mn = ranges(tac, e)
        out.append((a, b, tree, mn))
    return out


def safe(p, wys, hs, open_=False):
    """True when the point is beyond his detection (tree range in forest, min range in the open) on every way."""
    for a, b, tree, mn in wys:
        if _seg_d(p, a, b) <= (mn if open_ else tree) * hs + FD1_MARGIN_M:
            return False
    return True


# ---------------------------------------------------------------- planning

def _front(tac, st):
    """Our line front points: line 1 units, else our foot, else every own unit."""
    own = [u for u in tac.own(st) if _alive(u)]
    pts = [_p(u) for u in own if tac.roles.get(u["id"]) == "line1"]
    if not pts:
        pts = [_p(u) for u in own if not _rider(tac, u)] or [_p(u) for u in own]
    return pts


def _fwd(tac):
    try:
        f = tac.axes()[0]
        return f if f != (0.0, 0.0) else (0.0, 1.0)
    except Exception:  # noqa: BLE001
        return (0.0, 1.0)


def _wait_cells(grid, wys, hs, front, fwd, pref):
    """Hidden wait cells, best first: near Claude's point (within FD1_HINT_NEAR_M) first, then nearest to our front."""
    xs, zs = [p[0] for p in front], [p[1] for p in front]
    c = (sum(xs) / len(xs), sum(zs) / len(zs))
    fc = sum((p[0] - c[0]) * fwd[0] + (p[1] - c[1]) * fwd[1] for p in front) / len(front)
    k0, k1 = _key((min(xs) - FD1_STRIKE_M, min(zs) - FD1_STRIKE_M)), _key((max(xs) + FD1_STRIKE_M,
                                                                            max(zs) + FD1_STRIKE_M))
    out = []
    for i in range(k0[0], k1[0] + 1):
        for j in range(k0[1], k1[1] + 1):
            k = (i, j)
            if not grid.forest(k):
                continue
            p = _cen(k)
            df = min(_d(p, f) for f in front)
            if df > FD1_STRIKE_M or (p[0] - c[0]) * fwd[0] + (p[1] - c[1]) * fwd[1] < fc - FD1_BACK_M:
                continue
            if not grid.deep(k, FD1_WAIT_RING) or not safe(p, wys, hs):
                continue
            dp = _d(p, pref) if pref is not None else None
            out.append(((0, dp) if dp is not None and dp <= FD1_HINT_NEAR_M else (1, df), k))
    out.sort()
    return [(k, key[0] == 0) for key, k in out]


def _path_ok(grid, wys, hs):
    memo = {}

    def ok(k):
        v = memo.get(k)
        if v is None:
            v = memo[k] = grid.deep(k, FD1_PATH_RING) and safe(_cen(k), wys, hs)
        return v
    return ok


def _entry(tac, grid, ok, u, his, front, hs):
    """(entry cell, open length) nearest to the unit within FD1_OPEN_MAX_M; the walk there (done now) is beyond his
    min range in the open and his tree range in forest, his units moved on as far as they run until it is hidden."""
    here = _p(u)
    k0 = _key(here)
    n = int(FD1_OPEN_MAX_M / FD1_CELL_M) + 1
    cells = []
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            k = (k0[0] + i, k0[1] + j)
            dd = _d(_cen(k), here)
            if dd <= FD1_OPEN_MAX_M:
                cells.append((dd, k))
    cells.sort()
    seen_dd = None
    for dd, k in cells:
        if not ok(k):
            continue
        p = _cen(k)
        steps = max(1, int(dd / FD1_CELL_M))
        pts = [(here[0] + (p[0] - here[0]) * s / steps, here[1] + (p[1] - here[1]) * s / steps) for s in range(steps + 1)]
        wys = ways(tac, his, front, horizon=dd / _speed(tac, u) + FD1_HIDE_S)
        if all(safe(q, wys, hs, not grid.at(q)) for q in pts):   # in forest his tree range, in the open his min range
            return k, dd
        seen_dd = dd if seen_dd is None else seen_dd
    return None, seen_dd


def reachable(ok, s):
    """Cells reachable from s over ok cells (8-connected, no corner cut), at most FD1_MAX_CELLS."""
    out, q = {s}, [s]
    while q and len(out) < FD1_MAX_CELLS:
        k = q.pop()
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                n = (k[0] + di, k[1] + dj)
                if n in out or not ok(n) or (di and dj and not (ok((k[0] + di, k[1])) and ok((k[0], k[1] + dj)))):
                    continue
                out.add(n)
                q.append(n)
    return out


def astar(ok, s, t):
    """Cell path s -> t over ok cells (8-connected, no corner cut), None when there is none."""
    x0, z0 = min(s[0], t[0]), min(s[1], t[1])
    x1, z1 = max(s[0], t[0]), max(s[1], t[1])
    pad = int(FD1_PAD_M / FD1_CELL_M)
    x0, z0, x1, z1 = x0 - pad, z0 - pad, x1 + pad, z1 + pad
    if (x1 - x0 + 1) * (z1 - z0 + 1) > FD1_MAX_CELLS:
        return None
    best, prev, q = {s: 0.0}, {}, [(0.0, s)]
    while q:
        f, k = heapq.heappop(q)
        if k == t:
            break
        g0 = best[k]
        if f - math.hypot(t[0] - k[0], t[1] - k[1]) > g0 + 1e-9:
            continue
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                if not di and not dj:
                    continue
                n = (k[0] + di, k[1] + dj)
                if not (x0 <= n[0] <= x1 and z0 <= n[1] <= z1) or not ok(n):
                    continue
                if di and dj and not (ok((k[0] + di, k[1])) and ok((k[0], k[1] + dj))):
                    continue
                g1 = g0 + math.hypot(di, dj)
                if g1 < best.get(n, 1e18):
                    best[n], prev[n] = g1, k
                    heapq.heappush(q, (g1 + math.hypot(t[0] - n[0], t[1] - n[1]), n))
    if t not in best:
        return None
    out, k = [t], t
    while k != s:
        k = prev[k]
        out.append(k)
    out.reverse()
    return out


def _clear(a, b, ok):
    n = max(1, int(_d(a, b) / (FD1_CELL_M / 2.0)))
    return all(ok(_key((a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n))) for i in range(n + 1))


def waypoints(cells, ok):
    """Points along the cell path, at most FD1_WP_M apart, every straight leg over ok cells."""
    pts = [_cen(k) for k in cells]
    out, i = [pts[0]], 0
    while i < len(pts) - 1:
        j = i + 1
        while j + 1 < len(pts) and _d(pts[i], pts[j + 1]) <= FD1_WP_M and _clear(pts[i], pts[j + 1], ok):
            j += 1
        out.append(pts[j])
        i = j
    return out


def simulate(here, path, reach=None):
    """The executor's walk: straight to route[0], a waypoint is passed within WAYPOINT_REACHED (twai_exec). Points
    every FD1_SIM_STEP_M from here to the last point."""
    reach = _reach() if reach is None else reach
    route, p, out = list(path), here, [here]
    for _ in range(5000):
        while len(route) > 1 and _d(p, route[0]) < reach:
            route.pop(0)
        t = route[0]
        dd = _d(p, t)
        if dd <= FD1_SIM_STEP_M:
            out.append(t)
            if len(route) == 1:
                break
            route.pop(0)
            p = t
            continue
        p = (p[0] + (t[0] - p[0]) * FD1_SIM_STEP_M / dd, p[1] + (t[1] - p[1]) * FD1_SIM_STEP_M / dd)
        out.append(p)
    return out


def walk_hidden(grid, here, path):
    """True when the simulated walk, once in forest, never leaves it."""
    inside = False
    for q in simulate(here, path):
        f = grid.at(q)
        if f:
            inside = True
        elif inside:
            return False
    return inside


def _hint(tac, st, grid):
    """(Claude's forest point or None, its name, Claude's non-forest points, role "ambush" units)."""
    plan = getattr(tac, "plan", None) or {}
    pts = []
    ap = plan.get("ambush_point")
    if isinstance(ap, (list, tuple)) and len(ap) == 2 and _num(ap[0]) is not None and _num(ap[1]) is not None:
        pts.append(("ambush point", (float(ap[0]), float(ap[1]))))
    for kt in plan.get("key_terrain") or ():
        if isinstance(kt, dict) and kt.get("use") == "hide" and _num(kt.get("x")) is not None \
                and _num(kt.get("z")) is not None:
            pts.append((str(kt.get("name") or "hide"), (float(kt["x"]), float(kt["z"]))))
    units = [u for u in tac.own(st) if tac.roles.get(u["id"]) == "ambush"]
    n = int(FD1_HINT_NEAR_M / FD1_CELL_M) + 1
    nonf = []
    for name, p in pts:
        k0 = _key(p)
        if any(grid.forest((k0[0] + i, k0[1] + j)) and _d(_cen((k0[0] + i, k0[1] + j)), p) <= FD1_HINT_NEAR_M
               for i in range(-n, n + 1) for j in range(-n, n + 1)):
            return p, name, nonf, units
        nonf.append((name, p))
    return None, None, nonf, units


def can_hide(tac, u):
    """Hides in forest by the unit data: a hide attribute, never an elephant (owner), no chariot, artillery, general."""
    d = _json(tac, u)
    if _role(tac, u) in NO_ROLES or _gen(tac, u):
        return False
    return any(a in HIDE_ATTRS for a in (d.get("attributes") or ()))


def _free(tac, st, u, used, foes, now, m):
    """A member candidate by the rules of the module text (without the role)."""
    uid = u["id"]
    if uid in used or not _alive(u) or not can_hide(tac, u):
        return False
    off = set(getattr(tac, "directives", None) or {}) | set(getattr(tac, "retreating", None) or {}) \
        | set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    if uid in off or (u.get("men") or 0) < FD1_MEN_SHARE * max(1, (getattr(tac, "init_men", None) or {}).get(uid)
                                                               or u.get("men") or 1):
        return False
    if _melee(u, foes):
        return False
    since = m["unseen"].get(uid)
    if since is None or now - since < FD1_UNSEEN_S:
        return False
    try:
        if _acl().pt1_locked(tac, uid, st) or not _acl().may_take(tac, uid, SRC, now):
            return False
    except Exception:  # noqa: BLE001
        return False
    return True


def _rest(tac, st, own, his, take):
    """Rest ratio: our power without `take` against his full army."""
    O = sum(_pw(tac, u) for u in own)
    try:
        P = _mod("twai_fullarmy").total(tac, his, lambda e: _pw(tac, e), st)
    except Exception:  # noqa: BLE001
        P = sum(_pw(tac, e) for e in his)
    return (O - sum(_pw(tac, u) for u in take)) / P if P > 0 else 9.9


def plan(tac, st, foes, used, m, now):
    """(job, None) or (None, reason): who walks where on which way. Pure check, no orders."""
    grid = Grid(_terrain(tac), m["forest"])
    his = [e for e in VI.known(tac, st) if e.get("kind") != "ship" and _alive(e)]
    if not his:
        return None, "no enemy known"
    front = _front(tac, st)
    if not front:
        return None, "no own line"
    fwd = _fwd(tac)
    pref, pname, nonf, hint_units = _hint(tac, st, grid)
    for name, p in nonf:
        if hint_units:
            _say(tac, m, "nonforest " + name, now, "FD1: Claude's %s (%.0f, %.0f) is no forest: its ambush role units "
                 "are left to the ambush rule" % (name, p[0], p[1]), every=0)
    own = [u for u in tac.own(st) if _alive(u)]
    if pref is not None and hint_units:
        pool = [u for u in hint_units if _free(tac, st, u, used, foes, now, m)]
        for u in hint_units:
            if not can_hide(tac, u):
                _say(tac, m, "nohide " + u["id"], now, "FD1: %s cannot hide in forest (%s): not in the detachment" % (
                    u["id"], _role(tac, u)), every=0)
    else:
        pool = [u for u in own if tac.roles.get(u["id"]) in SELF_ROLES and _free(tac, st, u, used, foes, now, m)]
    if not pool:
        return None, "no unseen unit that can hide in forest"
    pool.sort(key=lambda u: (ROLE_PREF.get(tac.roles.get(u["id"]), 3), _rider(tac, u),
                             -(_num(_json(tac, u).get("charge")) or 0.0), len(u["id"]), u["id"]))
    wys = ways(tac, his, front)
    team, taken = [], []
    why_not = None
    cache = {}   # hiding scalar -> (path test, wait cells)
    for u in pool:
        if len(team) >= FD1_MAX_UNITS:
            break
        if _rest(tac, st, own, his, taken + [u]) < FD1_REST_R:
            why_not = why_not or "the army needs %s (rest ratio under %.1f)" % (u["id"], FD1_REST_R)
            continue
        hs = _hs(tac, u)
        if hs not in cache:
            cache[hs] = (_path_ok(grid, wys, hs), _wait_cells(grid, wys, hs, front, fwd, pref))
        ok, cells_w = cache[hs]
        ent, open_m = _entry(tac, grid, ok, u, his, front, hs)
        if ent is None:
            why_not = why_not or ("%s: no hidden forest entry within %d m" % (u["id"], FD1_OPEN_MAX_M) if open_m is None
                                  else "%s: every forest entry is in his sight" % u["id"])
            continue
        first = team[0]["spot"] if team else None
        got, tries, reach_set = None, 0, reachable(ok, ent)
        for k, near in cells_w:
            p = _cen(k)
            if k not in reach_set or any(_d(p, t["spot"]) < FD1_SPACING_M for t in team) \
                    or (first and _d(p, first) > FD1_GROUP_M):
                continue
            tries += 1
            if tries > FD1_TRIES:
                break
            cells = astar(ok, ent, k)
            if not cells:
                continue
            path = waypoints(cells, ok)
            flen = sum(_d(path[i], path[i + 1]) for i in range(len(path) - 1))
            if flen > FD1_PATH_MAX_M or (_rider(tac, u) and flen > FD1_CAV_FOREST_M):
                continue
            eta = open_m / _speed(tac, u) + flen / (_speed(tac, u) * _forest_speed(tac, u))
            if eta > FD1_WALK_MAX_S or not walk_hidden(grid, _p(u), path):
                continue
            eta_w = open_m / _speed(tac, u, True) + flen / (_speed(tac, u, True) * _forest_speed(tac, u))
            got = {"uid": u["id"], "path": path, "spot": p, "open": open_m, "forest": flen, "eta": eta, "eta_w": eta_w,
                   "hint": near, "idx": 0, "in_forest": None, "said": False}
            break
        if got is None:
            why_not = why_not or "%s: no hidden way to a wait spot within %d m of our line" % (u["id"], FD1_STRIKE_M)
            continue
        team.append(got)
        taken.append(u)
    if not team:
        return None, why_not or "no member"
    near_e = min(_d(_p(e), t["spot"]) for e in his for t in team)
    job = {"state": "walk", "t0": now, "since": now, "members": {t["uid"]: t for t in team},
           "deadline": now + max(t["eta_w"] for t in team) + FD1_WALK_EXTRA_S,
           "hint": bool(pref is not None and any(t["hint"] for t in team)), "pref": pref, "pname": pname,
           "bound_since": None, "target": None, "front": front}
    why = ("Claude's %s (%.0f, %.0f)" % (pname, pref[0], pref[1])) if job["hint"] else "TWAI's choice"
    tac.log("FD1: %s walk hidden through forest to (%.0f, %.0f) (%s): forest way %d m, open %d m, there in %d s, his "
            "nearest unit %d m, rest ratio %.2f" % (
                _names(job["members"]), team[0]["spot"][0], team[0]["spot"][1], why, round(team[0]["forest"]),
                round(team[0]["open"]), round(max(t["eta"] for t in team)), round(near_e),
                _rest(tac, st, own, his, taken)))
    return job, None


# ---------------------------------------------------------------- the job

def _bound(tac, foes, own):
    """His units in melee with ours (his line is bound)."""
    return [e for e in foes if _alive(e) and _melee(e, own)]


def target(tac, st, job, foes, own):
    """(his unit, local ratio) for the strike, or (None, why)."""
    DS = _mod("twai_detailstrike")
    mem = [st["by_id"][uid] for uid in job["members"]]
    others = [u for u in own if u["id"] not in job["members"]]
    bound = _bound(tac, foes, others)
    ids = {e["id"] for e in bound}
    cands = list(bound) + [e for e in foes if e["id"] not in ids and _alive(e) and (_gen(tac, e) or _missile(tac, e))
                           and any(_d(_p(e), _p(b)) <= 2 * FD1_HELP_M for b in bound)]
    if not cands and job.get("forced"):
        cands = [e for e in foes if _alive(e)]
    best, why_not = None, "no bound enemy"
    for e in cands:
        free_spear = _spear(tac, e) and e["id"] not in ids
        if any(_rider(tac, u) and (free_spear or DS.spear_front(tac, u, e, [x for x in foes if x is not e]))
               for u in mem):
            why_not = "riders and the spear front of %s" % e["id"]
            continue
        eta = max(_d(_p(u), _p(e)) / _speed(tac, u) for u in mem)
        if eta > FD1_STRIKE_S:
            why_not = "%s %d s away" % (e["id"], eta)
            continue
        helpers = [u for u in others if _melee(u, [e])]
        his = [e] + [x for x in foes if x is not e and _alive(x) and _d(_p(x), _p(e)) <= FD1_HELP_M]
        r = DS.value(tac, mem + helpers, his)
        if r < FD1_STRIKE_R:
            why_not = "ratio %.2f on %s" % (r, e["id"])
            continue
        key = (not _gen(tac, e), not _missile(tac, e), eta, e["id"])
        if best is None or key < best[0]:
            best = (key, e, r)
    return (best[1], best[2]) if best else (None, why_not)


def _claim(tac, job, now, why):
    for uid in job["members"]:
        try:
            _acl().write(tac, uid, SRC, why, now)
        except Exception:  # noqa: BLE001
            pass


def _end(tac, m, job, why):
    for uid in job["members"]:
        try:
            _acl().release(tac, uid)
        except Exception:  # noqa: BLE001
            pass
        if tac.roles.get(uid) == "ambush":
            tac.roles[uid] = "reserve"   # the old ambush walk must not send it out again
    tac.log("FD1: %s (%s): %s back to the army" % ("strike over" if job["state"] == "strike" else "abort", why,
                                                    _names(job["members"]) or "none"))
    m["job"] = None


def _drop(tac, job, uid, why):
    job["members"].pop(uid, None)
    try:
        _acl().release(tac, uid)
    except Exception:  # noqa: BLE001
        pass
    tac.log("FD1: %s leaves the detachment (%s)" % (uid, why))


def _taken_late(tac, uid):
    """The unit's final group of the last step was no FD1 group (a later rule took it)."""
    for g in getattr(tac, "last_groups", None) or ():
        if uid in (g.get("units") or ()):
            return not str(g.get("name") or "").startswith("FD1 ")
    return False


def _face(job, p):
    f = min(job["front"], key=lambda q: _d(q, p))
    return [f[0], f[1]]


def _orders(tac, st, job, now):
    groups = []
    if job["state"] == "strike":
        for uid in job["members"]:
            groups.append({"name": NAME_STRIKE % uid, "units": [uid], "task": "attack", "target": job["target"],
                           "run": True, "attack_from": "rear", "on_target_lost": "nearest"})
            tac.notes[uid] = "FD1: strikes %s from the forest" % job["target"]
        return groups
    reach = _reach()
    for uid, t in job["members"].items():
        here, path = _p(st["by_id"][uid]), t["path"]
        i = t["idx"]
        for j in range(len(path) - 2, i - 1, -1):   # the farthest waypoint already within reach is passed
            if _d(here, path[j]) < reach:
                i = j + 1
                break
        t["idx"] = i
        spot = path[-1]
        at = _d(here, spot) <= FD1_AT_SPOT_M
        g = {"name": (NAME_WAIT if at else NAME_WALK) % uid, "units": [uid], "task": "move", "to": [spot[0], spot[1]],
             "shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}], "face": _face(job, spot),
             "run": not at}
        if not at and path[i:-1]:
            g["waypoints"] = [[q[0], q[1]] for q in path[i:-1]]
        groups.append(g)
        if at and not t["said"]:
            t["said"] = True
            tac.log("FD1: %s waits hidden at (%.0f, %.0f)" % (uid, spot[0], spot[1]))
        tac.notes[uid] = "FD1: %s" % ("waits hidden in the forest" if at else "walks hidden through the forest")
    if job["members"] and all(_d(_p(st["by_id"][u]), t["path"][-1]) <= FD1_AT_SPOT_M for u, t in job["members"].items()):
        if job["state"] == "walk":
            job["state"], job["since"] = "wait", now
    return groups


def _seen(tac, st, job, foes, grid, now):
    """(why) when the detachment is spotted (bridge) or his unit is within his detection range, else None."""
    for uid, t in job["members"].items():
        u = st["by_id"][uid]
        inside = grid.at(_p(u))
        if inside and t["in_forest"] is None:
            t["in_forest"] = now
        elif not inside:
            t["in_forest"] = None
        if u.get("visible") is True and (t["in_forest"] is None or now - t["in_forest"] >= FD1_HIDE_S):
            return "%s spotted%s" % (uid, "" if t["in_forest"] is not None else " walking in")
        hs = _hs(tac, u)
        for e in foes:
            tree, mn = ranges(tac, e)
            if _alive(e) and _d(_p(e), _p(u)) <= (tree if inside else mn) * hs:
                return "%s within %d m of %s" % (e["id"], round(_d(_p(e), _p(u))), uid)
    return None


def _run(tac, st, foes, used, m, job, now):
    for uid in list(job["members"]):
        u = st["by_id"].get(uid)
        if u is None or not _alive(u):
            _drop(tac, job, uid, "lost")
        elif uid in used:
            _drop(tac, job, uid, "taken by an earlier rule")
        elif job["t0"] < now and _taken_late(tac, uid):
            _drop(tac, job, uid, "taken by a later rule")
    if not job["members"]:
        _end(tac, m, job, "no member left")
        return []
    own = [u for u in tac.own(st) if _alive(u)]
    if job["state"] == "strike":
        t = st["by_id"].get(job["target"])
        if t is None or not _alive(t):
            _end(tac, m, job, "target %s gone" % job["target"])
            return []
        if now - job["since"] > FD1_STRIKE_MAX_S:
            _end(tac, m, job, "strike time over")
            return []
        _claim(tac, job, now, "FD1 strike")
        return _orders(tac, st, job, now)
    if getattr(tac, "hopeless", False):
        _end(tac, m, job, "battle hopeless")
        return []
    his = [e for e in VI.known(tac, st) if e.get("kind") != "ship" and _alive(e)]
    mem = [st["by_id"][uid] for uid in job["members"]]
    rest = _rest(tac, st, own, his, mem)
    if rest < FD1_REST_ABORT_R:
        _end(tac, m, job, "the army needs them, rest ratio %.2f" % rest)
        return []
    grid = Grid(_terrain(tac), m["forest"]) if _terrain(tac) is not None else None
    seen = _seen(tac, st, job, foes, grid, now) if grid is not None else None
    others = [u for u in own if u["id"] not in job["members"]]
    nb = len(_bound(tac, foes, others))
    if nb >= FD1_BOUND_N:
        job["bound_since"] = now if job["bound_since"] is None else job["bound_since"]
    else:
        job["bound_since"] = None
    bound_s = now - job["bound_since"] if job["bound_since"] is not None else -1
    trig = None
    if job["state"] == "wait" and bound_s >= FD1_BOUND_S:
        trig = "his line bound %d s" % bound_s
    trig_m = _num((getattr(tac, "plan", None) or {}).get("ambush_trigger_m"))
    if trig is None and job["hint"] and trig_m and foes:
        c = job["pref"] or _p(mem[0])
        e = min(foes, key=lambda x: _d(_p(x), c))
        if _d(_p(e), c) <= trig_m:
            trig = "Claude's trigger: %s within %d m" % (e["id"], trig_m)
    if trig is None and seen:
        trig = seen
    if trig is not None:
        job["forced"] = bool(seen) and trig == seen
        tgt, r = target(tac, st, job, foes, own)
        if tgt is not None:
            job["state"], job["since"], job["target"] = "strike", now, tgt["id"]
            tac.log("FD1: strike on %s from the forest: %s (%s, ratio %.2f)" % (tgt["id"], _names(job["members"]),
                                                                              trig, r))
            _claim(tac, job, now, "FD1 strike")
            return _orders(tac, st, job, now)
        if seen:
            _end(tac, m, job, "%s, no strike: %s" % (seen, r))
            return []
    if job["state"] == "walk" and now > job["deadline"]:
        _end(tac, m, job, "the walk took more than %d s" % (job["deadline"] - job["t0"]))
        return []
    if job["state"] == "wait" and now - job["since"] > FD1_WAIT_MAX_S:
        _end(tac, m, job, "waited %d s" % FD1_WAIT_MAX_S)
        return []
    _claim(tac, job, now, "FD1 %s" % job["state"])
    return _orders(tac, st, job, now)


# ---------------------------------------------------------------- entry from Tactician.step

def _gate(tac, st, m, now):
    """(True, "") when FD1 may plan a detachment in this battle now, else (False, reason)."""
    if not _mod("twai_detailstrike").plain(tac, st):
        return False, None   # no plain field battle: silent
    if "Night battle" in str((getattr(tac, "battle", None) or {}).get("text") or ""):
        _say(tac, m, "night", now, "FD1: night battle, off until tested (owner 30.11.)", every=0)
        return False, None
    if not VI.VIS1_ON:
        return False, None
    if _terrain(tac) is None:
        _say(tac, m, "terrain", now, "FD1: the terrain knows no ground types (no forest), no detachment", every=0)
        return False, None
    if getattr(tac, "phase", None) in ("engage", "pursuit"):
        return False, None
    if not sight(tac):
        _say(tac, m, "sight", now, "FD1: no spotting table of the load order, guessed tree range %d m, open min range "
             "%d m" % (FD1_TREE_DEFAULT_M, FD1_MIN_DEFAULT_M), every=0)
    return True, ""


def groups(tac, st, foes, used):
    """Groups of the forest detachment (units added to used). Hook in Tactician.step after AM1."""
    if not FD1_ON:
        return []
    try:
        now = _now(st)
        m = _mem(tac, now)
        own = [u for u in tac.own(st) if _alive(u)]
        for u in own:   # the bridge ground truth: since when each own unit is unseen
            if u.get("visible") is False:
                m["unseen"].setdefault(u["id"], now)
            else:
                m["unseen"].pop(u["id"], None)
        F2 = sys.modules.get("twai_forestdeploy")   # FD2: teleported into forest in the deployment, waits hidden
        if F2 is not None and F2.FD2_ON and m["job"] is None and m["jobs"] < 1:
            m["job"] = F2.handover(tac, st, foes, used, now)
            m["jobs"] += m["job"] is not None
        out = []
        if m["job"] is not None:
            out = _run(tac, st, foes, used, m, m["job"], now)
        elif m["jobs"] < 1 and now >= m["next"]:
            ok, why = _gate(tac, st, m, now)
            if ok:
                m["next"] = now + FD1_PLAN_EVERY_S
                if own and all(u.get("visible") is None for u in own):
                    _say(tac, m, "novis", now, "FD1: no visibility reading of our units (bridge extra fields off?), "
                         "no detachment", every=0)
                elif not any(_melee(u, foes) for u in own):
                    job, why = plan(tac, st, foes, used, m, now)
                    if job is not None:
                        m["job"], m["jobs"] = job, m["jobs"] + 1
                        _claim(tac, job, now, "FD1 walk")
                        out = _orders(tac, st, job, now)
                    else:
                        _say(tac, m, "no " + "".join(c for c in why if not c.isdigit()), now,
                             "FD1: no detachment: %s" % why)
        for g in out:
            used.update(g["units"])
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return []
