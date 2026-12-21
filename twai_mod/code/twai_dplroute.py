"""twai_dplroute.py - DPL3c: routes round deployables (traps and barricades) seen by the memory reader.

Owner rules 19.12.:
- Traps have no side once the battle runs: stakes, spike pits, caltrops, sharp stones (and brimstone) hurt everyone,
  the AI's own traps too.
- Riders never ride through a trap: in the field PA1 (twai_patharound) goes round it like a unit block, also on the
  last metres of an attack (stakes stand right in front of their unit); in a town the street with a trap is never
  chosen, in both directions (like the "free spear" closure of SN3a/SN4, twai_streetcav.closed / twai_cavroute).
- Barricades must be broken by units first, which takes long. A barricade is a block for every unit in the field (PA1
  goes round it) and costs its break time on the street net (metres = seconds times the mover's speed), so a detour
  that is shorter in time wins.
- Foot and traps (chosen): no change, foot still walks through traps as before.

Input: twai_deployables_mem.json (DPL3b reader twai_dplmem.py, written into the folder fatmem got with --dir) read from
the folder twai_general2 reads twai_state.txt from (DIR, set from its --dir: the exchange folder when the game uses
one, XDIR1), else from the game folder (twai_paths.game_dir). Used only with "v" 1, status "ok", "t" not older than STALE_S, items with gone false. Else
every function returns "no effect" (empty lists, the inputs unchanged). Kinds: twai_deployables.json (DPL2) through
twai_deployables.load. Footprints are circles (the rotation cos/sin is not trusted yet).

Hooks (each at most a few lines, switch DPL3C_ON):
- twai_general2.main: DIR = args.dir (the input folder).
- twai_patharound._route: blockers() join PA1's blockers, ahead() keeps the last metres free of traps.
- twai_cavroute.ways: cav_net() (trap streets left out, barricade metres added) for street cavalry and siege riders.
- twai_cavroute.replan: knots_trap() a running ride whose rest passes a trap counts as forbidden.
- twai_streetcav.plan_route: way_m() adds the barricade metres at the rider's speed to the scored length.
- twai_streets.Spread._cav_step: trap_ids() join the closed streets (siege riders, round ways).
- twai_route.def_way: foot_extra() barricade metres for the village defence street walk.
- DPL6 (owner 21.12.): lift() / trap_on() / thru_ids() / thru_mark() / thru_ok(), used by twai_dplthru (a rider-heavy army that
  finds no way round the traps rides through them: the way with the fewest trap items, else the shortest).
No orders are written here: the existing systems choose (arbitration unchanged). Never raises."""
import contextlib
import math
import os
import time

TRAP_KEEP_ON = True         # DPL5 (owner 21.12.): a trap seen placed stays for the whole battle (its damage is not
#                             tracked yet); barricades still go when the reader says gone. The memory clears when the
#                             file is not "ok" (between battles) or goes stale
DPL3C_ON = True             # DPL3c (owner 19.12.): riders round traps, everyone round / through barricades by time
FILE_NAME = "twai_deployables_mem.json"
FILE_OVERRIDE = None        # tests: full path of the json file (else DIR, else the game folder)
DIR = None                  # the folder of twai_state.txt (twai_general2 sets it from --dir; exchange folder or game)
clock = time.time           # tests replace it with a fake clock
STALE_S = 15.0              # brief 19.12.: a file whose "t" is older than this is ignored
READ_S = 1.0                # wall clock seconds between two looks at the file (mtime)
BARR_BREAK_S_PER_1000HP = 20.0   # guessed (ask owner): seconds one unit needs per 1000 hit points (4000 hp: 80 s)
REF_FOOT_MS = 4.0           # chosen: foot speed (m/s) for barricade metres where the mover is not known (def_way)
REF_CAV_MS = 8.0            # chosen: rider speed (m/s) for barricade metres in the street search (cavroute.ways)
CELL_M = 8.0                # guessed (ask owner): metres per placement column (DPL2's min_columns); fix 19.12.: was 6
MIN_R_M = 5.0               # smallest half line length
MARGIN_M = 5.0              # fix 19.12. (game test 20261219_163739): added to every footprint radius (lines, more ranks)
CHAIN_GAP_M = 30.0          # fix 19.12.: items of one kind whose circles are less than this apart form one chain ...
CHAIN_STEP_M = 0.75         # ... covered by filler circles every CHAIN_STEP_M radius along the segment between them
GOAL_OUT_M = 3.0            # fix 19.12.: a slot inside a footprint moves out to its edge plus the mover's half width plus this
MOUTH_M = 30.0              # an item in an open area closes the street mouths this near (as twai_streetcav.SC_MOUTH_M)
THRU_EXTRA_M = 100.0        # DPL6 (owner 21.12.): metres added per trap item on a street while the closure is lifted (fewest traps first)
THRU_KEEP_S = 120           # DPL6: a ride planned through traps may pass them this long (replan does not call it "trap on the way")
TRAP_WORDS = ("stake", "spike", "caltrop", "sharp_stone", "brimstone")   # trap kinds (deployable keys)
BARR_WORDS = ("barricade",)  # barricade kinds; other kinds (fireball: not a ground item) are left out
DEF_HP = {"barricade": 4000.0}   # hit points when neither the item nor DPL2's table has them

_F = {"chk": None, "mtime": None, "t": None, "items": [], "tab": None, "kept": {}}
_CITY = {}
_LIFT = {"on": False}       # DPL6: True inside lift(): trap streets are not closed, they cost THRU_EXTRA_M per item
_THRU = {}                  # DPL6: unit id -> tick of its last ride planned through traps
_SAID = set()               # DPL6: (unit id, trap ids) already logged
_FQ = []                    # DPL6: field ride-throughs waiting for the tactician's log (unit id, trap ids)


def _num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def file_path():
    """FILE_OVERRIDE, else twai_deployables_mem.json in DIR (the --dir folder twai_general2 reads twai_state.txt from:
    the exchange folder when the game uses one, XDIR1), else in the game folder (twai_paths.game_dir)."""
    if FILE_OVERRIDE:
        return FILE_OVERRIDE
    d = DIR
    if not d:
        import twai_paths
        d = twai_paths.game_dir()
    return os.path.join(d, FILE_NAME) if d else None


def _table():
    if _F["tab"] is None:
        try:
            import twai_deployables as DP2
            import twai_paths
            _F["tab"] = (DP2.load(twai_paths.game_dir()) or {}).get("deployables") or {}
        except Exception:  # noqa
            _F["tab"] = {}
    return _F["tab"]


def cls_of(kind):
    """"trap", "barricade" or None (left out) for a deployable key."""
    k = str(kind or "").lower()
    if any(w in k for w in BARR_WORDS):
        return "barricade"
    if any(w in k for w in TRAP_WORDS):
        return "trap"
    return None


def radius(kind):
    """Footprint circle radius (m): half the line length CELL_M x min_columns of DPL2's table (at least MIN_R_M), plus
    MARGIN_M (fix 19.12.: stakes and barricades are lines, a wider placement has more ranks; the rotation is unknown)."""
    row = _table().get(kind) or {}
    n = _num(row.get("min_columns")) or 0.0
    return max(MIN_R_M, CELL_M * n / 2.0) + MARGIN_M


def break_s(kind, hp):
    """Seconds to break a barricade: its hit points (the item's, else DPL2's table) times BARR_BREAK_S_PER_1000HP."""
    h = _num(hp)
    if h is None or h <= 0:
        h = _num((_table().get(kind) or {}).get("hitpoints"))
    if h is None or h <= 0:
        h = DEF_HP["barricade"]
    return h / 1000.0 * BARR_BREAK_S_PER_1000HP


def parse(text):
    """(items, file time) or (None, None). items: [{"id", "kind", "cls", "x", "z", "r", "hp"}] (gone ones left out)."""
    import json
    try:
        d = json.loads(text)
    except (ValueError, TypeError):
        return None, None
    if not isinstance(d, dict) or d.get("v") != 1 or d.get("status") != "ok":
        return None, None
    t = _num(d.get("t"))
    if t is None or not isinstance(d.get("items"), list):
        return None, None
    out = []
    for e in d["items"]:
        if not isinstance(e, dict) or (e.get("gone") is not False and not (
                TRAP_KEEP_ON and "dpl %s %s" % (str(e.get("kind")).replace("deployable_", ""), e.get("id")) in _F["kept"])):
            continue   # DPL5: a gone trap stays only when it was seen placed before
        x, z, c = _num(e.get("x")), _num(e.get("z")), cls_of(e.get("kind"))
        if x is None or z is None or c is None or (x == 0 and z == 0):
            continue   # fix 19.12.: (0, 0) is an unplaced pool item (safety net, the reader leaves them out)
        out.append({"id": "dpl %s %s" % (str(e.get("kind")).replace("deployable_", ""), e.get("id")),
                    "kind": e.get("kind"), "cls": c, "x": x, "z": z, "r": radius(e.get("kind")), "hp": e.get("hp")})
    if TRAP_KEEP_ON:   # DPL5: traps seen before stay, also after the reader dropped them
        ids = {o["id"] for o in out}
        for o in out:
            if o["cls"] == "trap":
                _F["kept"][o["id"]] = o
        out += [o for k, o in _F["kept"].items() if k not in ids]
    return out + chain(out), t


def chain(its):
    """Fix 19.12.: filler circles between items of one kind closer than CHAIN_GAP_M edge to edge (one chain, no
    threading between the pieces). Fillers carry "fill" True (no break time of their own)."""
    out = []
    for i, a in enumerate(its):
        for b in its[i + 1:]:
            if a["kind"] != b["kind"]:
                continue
            L = math.hypot(b["x"] - a["x"], b["z"] - a["z"])
            r = min(a["r"], b["r"])
            if L - a["r"] - b["r"] >= CHAIN_GAP_M or L <= r:
                continue
            n = int(L // (CHAIN_STEP_M * r))
            for k in range(1, n + 1):
                f = k / float(n + 1)
                out.append(dict(a, id="%s+%s %d" % (a["id"], b["id"].split()[-1], k), x=a["x"] + f * (b["x"] - a["x"]),
                                z=a["z"] + f * (b["z"] - a["z"]), r=r, fill=True))
    return out


def items():
    """The live items of a fresh file, else []. Re-reads by mtime at most every READ_S; the age is checked on every call."""
    if not DPL3C_ON:
        return []
    now = clock()
    if _F["chk"] is None or now - _F["chk"] >= READ_S or now < _F["chk"]:
        _F["chk"] = now
        try:
            path = file_path()
            mt = os.stat(path).st_mtime_ns if path and os.path.isfile(path) else None
            if mt is None:
                _F.update(mtime=None, t=None, items=[])
            elif mt != _F["mtime"]:
                with open(path, encoding="utf-8-sig", errors="replace") as f:
                    its, t = parse(f.read())
                if t is None:
                    _F["kept"] = {}   # DPL5: no battle in the file: forget the kept traps
                _F.update(mtime=mt, t=t, items=its or [])
        except Exception:  # noqa
            _F.update(mtime=None, t=None, items=[])
    if _F["t"] is None or now - _F["t"] > STALE_S:
        _F["kept"] = {}   # DPL5: stale file: the next battle starts without old traps
        return []
    return _F["items"]


def reset():
    """Forget the file and the city caches (tests, a new battle)."""
    _F.update(chk=None, mtime=None, t=None, items=[], tab=None, kept={})
    _CITY.clear()
    _LIFT["on"] = False
    _THRU.clear()
    _SAID.clear()
    del _FQ[:]


# ---------------------------------------------------------------- field (PA1)

def mounted(u):
    return (u or {}).get("kind") == "cav"


def blockers(st, u):
    """PA1 blockers for mover u: barricades for everyone, traps for riders only. Same keys as PA1's unit blockers
    (own False: no side, no velocity, no spear) plus "dpl" = the class."""
    try:
        ride = mounted(u)
        return [{"id": i["id"], "x": i["x"], "z": i["z"], "r": i["r"], "own": False, "v": None, "spear": False,
                 "dpl": i["cls"]} for i in items() if ride or i["cls"] == "barricade"]
    except Exception:  # noqa
        return []


def out_goal(st, u, goal):
    """Fix 19.12. (owner bug, A1.13 in the barricade): a move goal (slot or waypoint) inside a footprint that blocks u
    (its radius plus u's half width) moves out of it toward the mover, to the edge plus GOAL_OUT_M. Returns goal itself
    when nothing moves (identity), else the new point."""
    try:
        dp = blockers(st, u)
        if not dp:
            return goal
        hw = float(u.get("width") or (30.0 if mounted(u) else 40.0)) / 2.0
        here, g = (u["x"], u["z"]), (float(goal[0]), float(goal[1]))
        moved = False
        for _ in range(3):
            hit = [b for b in dp if math.hypot(g[0] - b["x"], g[1] - b["z"]) < b["r"] + hw]
            if not hit:
                break
            b = min(hit, key=lambda b: math.hypot(g[0] - b["x"], g[1] - b["z"]))
            v = (here[0] - b["x"], here[1] - b["z"])
            n = math.hypot(*v)
            if n < 1e-6:
                v, n = (g[0] - b["x"], g[1] - b["z"]), math.hypot(g[0] - b["x"], g[1] - b["z"]) or 1.0
                v = v if n > 1e-6 else (1.0, 0.0)
                n = math.hypot(*v)
            k = (b["r"] + hw + GOAL_OUT_M) / n
            g, moved = (b["x"] + v[0] * k, b["z"] + v[1] * k), True
        return g if moved else goal
    except Exception:  # noqa
        return goal


def skip(b, a, d):
    """PA1's candidate filter for a deployable (fix 19.12.): it counts from level with the mover (a > -r: a footprint
    beside the mover still blocks its turn to the goal) up to the goal, never beyond it."""
    return a <= -b["r"] or a >= d


def _seg_d(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / ((dx * dx + dz * dz) or 1e-9)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dz)


def ahead(dp, here, goal, clear):
    """True when one of the blockers dp lies between here and goal (along the line, not level with or beyond the goal)
    within its radius plus clear of the straight way (PA1's block test)."""
    d = math.hypot(goal[0] - here[0], goal[1] - here[1])
    if d < 1e-6:
        return False
    dr = ((goal[0] - here[0]) / d, (goal[1] - here[1]) / d)
    for b in dp or ():
        rx, rz = b["x"] - here[0], b["z"] - here[1]
        a, c = rx * dr[0] + rz * dr[1], rx * dr[1] - rz * dr[0]
        if -b["r"] < a < d and abs(c) < b["r"] + clear:
            return True
    return False


# ---------------------------------------------------------------- street net

def _net(c):
    """({edge id: trap kind}, {edge id: break seconds}) of the city c, cached per file."""
    its = items()
    if not its:
        return {}, {}
    key = (id(c), _F["mtime"])
    if key in _CITY:
        return _CITY[key]
    import twai_streets as STR
    traps, barr, tids = {}, {}, {}
    es = STR.edges(c)
    for i in its:
        p = (i["x"], i["z"])
        k = STR.locate(c, p)
        if k is None:
            continue
        ids = [k[1]] if k[0] == "e" else [e["id"] for e in es if k[1] in (e["a"], e["b"])
                                          and STR.edge_dist(e, p) <= max(MOUTH_M, i["r"])]
        for eid in ids:
            if i["cls"] == "trap":
                traps[eid] = i["kind"]
                tids.setdefault(eid, []).append(i["id"])   # DPL6: the item ids per street (for the log, the fewest-traps pick)
            elif not i.get("fill"):
                barr[eid] = barr.get(eid, 0.0) + break_s(i["kind"], i["hp"])
    if len(_CITY) > 8:
        _CITY.clear()
    _CITY[key] = (traps, barr)
    _CITY[("ids",) + key] = tids
    return traps, barr


def trap_ids(c):
    """Street ids with a trap (closed for riders in both directions). DPL6: none inside lift()."""
    try:
        return set() if _LIFT["on"] else set(_net(c)[0])
    except Exception:  # noqa
        return set()


def cav_net(c, avoid, extra):
    """twai_cavroute.ways: (avoid plus the trap streets, extra plus barricade metres at REF_CAV_MS). Unchanged when no
    item is known."""
    try:
        traps, barr = _net(c)
        if not traps and not barr:
            return avoid, extra
        ex = dict(extra or {})
        for eid, s in barr.items():
            ex[eid] = ex.get(eid, 0.0) + s * REF_CAV_MS
        if _LIFT["on"]:   # DPL6: the trap streets stay open, each trap item costs THRU_EXTRA_M metres
            for eid, ids in trap_items(c).items():
                ex[eid] = ex.get(eid, 0.0) + THRU_EXTRA_M * len(ids)
            return avoid, ex
        return set(avoid or ()) | set(traps), ex
    except Exception:  # noqa
        return avoid, extra


def foot_extra(c, extra):
    """twai_route.def_way: extra plus barricade metres at REF_FOOT_MS (traps: no change for foot)."""
    try:
        barr = _net(c)[1]
        if not barr:
            return extra
        ex = dict(extra or {})
        for eid, s in barr.items():
            ex[eid] = ex.get(eid, 0.0) + s * REF_FOOT_MS
        return ex
    except Exception:  # noqa
        return extra


def way_m(c, es, spd):
    """Barricade metres on the streets es (edge dicts) at the mover's speed spd (m/s): the scored ride length grows."""
    try:
        barr = _net(c)[1]
        return sum(barr.get(e["id"], 0.0) for e in es or ()) * max(1.0, float(spd or REF_CAV_MS)) if barr else 0.0
    except Exception:  # noqa
        return 0.0


def knots_trap(K, k, here, clear=10.0):
    """twai_cavroute.replan: why the rest of a ride (here, then knots K[k:]) passes a trap, or None. DPL6: None inside lift()."""
    try:
        if _LIFT["on"]:
            return None
        traps = [i for i in items() if i["cls"] == "trap"]
        if not traps or not K:
            return None
        pts = [tuple(here)] + [tuple(p) for p in K[k:]]
        for i in traps:
            for a, b in zip(pts, pts[1:]):
                if _seg_d((i["x"], i["z"]), a, b) < i["r"] + clear:
                    return "trap %s on the way" % i["id"]
        return None
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- DPL6: riders ride through traps when no way round exists

@contextlib.contextmanager
def lift():
    """DPL6 (owner 21.12.): inside this block the trap streets are not closed (trap_ids empty, cav_net adds THRU_EXTRA_M metres
    per trap item instead, knots_trap says None). The caller (twai_dplthru) uses it only for a rider-heavy army whose search with
    the traps closed found no way."""
    was = _LIFT["on"]
    _LIFT["on"] = True
    try:
        yield
    finally:
        _LIFT["on"] = was


def trap_items(c):
    """{street id: [trap item ids]} of the city c (the items that close that street), {} without traps."""
    try:
        _net(c)
        return dict(_CITY.get(("ids", id(c), _F["mtime"])) or {})
    except Exception:  # noqa
        return {}


def trap_on(c, es):
    """The distinct trap item ids on the streets es (edge dicts), sorted."""
    try:
        ti = trap_items(c)
        return sorted({i for e in es or () for i in ti.get(e["id"], ())})
    except Exception:  # noqa
        return []


def thru_ids(c, es):
    """The trap item ids on the way es while lift() is on (a way planned through traps), else []."""
    return trap_on(c, es) if _LIFT["on"] else []


def thru_mark(uid, now):
    """A ride of uid was planned through traps (DPL6); replan lets it pass them for THRU_KEEP_S."""
    _THRU[uid] = now


def thru_ok(uid, now):
    """True while uid's ride planned through traps may pass them (twai_cavroute.replan)."""
    t = _THRU.get(uid)
    return t is not None and 0 <= now - t <= THRU_KEEP_S
