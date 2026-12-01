"""twai_seek.py - SEEK1 (owner rules 26.11.): the attacker searches the hidden enemies systematically.

When: TWAI is the attacker of a field battle (tac.battle kind "field" and ai "attacker"; battle unknown, defender,
ambush (AM1 owns it), settlement (VIL1), siege and naval: nothing), VIS1 is on, the battle is not hopeless, and for
SEEK1_START_S no visible enemy that can still fight and no hidden shooter is known while the roster still lists living
hidden enemy units, after at least one enemy was in sight this battle (an army never seen keeps the old advance).
TWAI knows the enemy army like the player does: only their number is read, never the position of an unseen unit.
The fight against visible enemies is not changed: SEEK1 starts only after it. In a custom battle without a fresh
twai_prebattle.txt the battle side is unknown and SEEK1 stays off.

States (memory tac._seek1, reset when the tick goes back):
  search   searcher teams comb the battle area. Riders first (not the general, no elephants or chariots); after
           SEEK1_PAIRS_S without a find also pairs of the other units, after SEEK1_SINGLES_S single units. A missile
           foot unit always walks with a melee foot unit (missiles with the foot). No riders: pairs at once.
           Area: tac.map_bounds (or the terrain source bounds), SEEK1_EDGE_M inside, when known (Claude's map, levels
           2 and 3); else a square of 2 * SEEK1_AREA_HALF_M around the battle centre (half way from the own start
           centre to the enemy start centre, or SEEK1_AHEAD_M ahead of the own start), widened to the ghosts and the own
           army. Grid of SEEK1_CELL_M cells; a cell is covered once an own unit stood within SEEK1_SIGHT_M of its
           centre (every own unit covers; impassable cells count as covered). Each team gets its own lateral band
           (lane, no overlap, teams sorted left to right) and sweeps it in a serpentine from its nearer end; cover cells
           (forest and houses from tac.tr1 when the terrain source knows ground) first, unless the map is mainly forest
           (share SEEK1_FOREST_MAIN: plain grid). A band done: the nearest open cell elsewhere. All cells covered: a new
           sweep. VIS1 ghosts (last seen spots) come first: each ghost gets the nearest team, which walks onto the spot
           until VIS1 drops it (VIS1_REVEAL_M) or sees the unit again. The other units (body) stand in rows where they
           stood when the search began (their centre then, safe, short gather ways), the general behind them.
  strike   a find of ONE enemy unit: the finder and the own units within SEEK1_NEAR_M attack it at once when they are
           SEEK1_STRIKE_RATIO times stronger (tac.power); the other teams search on. Else: contact.
  contact  a find of several units (or of a strong single one): the finder keeps contact at the largest missile range
           (db) of the found units + SEEK1_CONTACT_PAD_M, at least SEEK1_CONTACT_MIN_M, from the nearest found unit and
           runs off when a found rider closes in; the army gathers in rows behind the contact unit. Gathered:
           SEEK1_GATHER_SHARE of the own living power within SEEK1_GATHER_R_M of the contact unit (also after
           SEEK1_GATHER_MAX_S, or when a found enemy comes within SEEK1_CLOSE_M of the gather point): attack.
  attack   every taken idle unit attacks a visible enemy (SEEK1_PER_TARGET per enemy while another has fewer; missile
           units keep SEEK1_KEEP_SHARE of their range); units the engine already sends against a visible enemy keep
           their order; the general and the artillery are left to the engine. The anchor and facing of the tactician are
           set once to the gather point. Found units only out of sight (ghosts): the army walks to their spot.
The found units are tracked while they are visible, hidden shooters or VIS1 ghosts; none left: search again (or idle).
SEEK1b (owner rule: a hidden enemy that shoots counts as visible): a VIS1 hidden shooter (real position while it
shoots) counts as seen. With no visible fighting enemy it is a find at once, without the start delay: strikers MOVE
onto its spot and attack once it is visible (the executor drops attacks on hidden ids); several or too strong:
contact and gather. While the engine fights visible enemies, each hidden shooter gets one hunter ("SEEK1 hunt
<uid>"): the nearest free rider within SEEK1_HUNT_RIDER_M, else melee foot within SEEK1_HUNT_FOOT_M.
VIS1c: tac.foes also holds hidden shooters, SEEK1 takes only its visible ones; no hunter for a shooter an attack group
targets or a VIS1c chase holds (twai_shooterfoe: the normal logic already goes for it).
Taking: SEEK1 is the last field group writer (hook in Tactician.step after FC2, before ARB0). It takes a unit only when
its group is no exit, melee, emergency, directive or task group (classes of twai_arbiter.OWNERS), no AM1 group, no
pursuit ("Pursuit", "F3 ", an attack on a routing enemy), no escape ("Escape", "ESC1 ") and no general guard, the unit
is not in melee (SEEK1_MELEE_M) and twai_arbclaim.may_take allows "SEEK1". An attack on a visible fighting enemy is
kept, except while the army gathers. Claims via twai_arbclaim.take: search, body and general src "SEEK1s" (class
calm, no hold, F3 pursuit may take them), strike, contact, gather, attack and advance src "SEEK1" (class task).
Positions come only from tac.foes (visible), hidden shooters and VIS1 ghosts, never from an unseen unit.
Logs "SEEK1: ..." (start, sectors, escalation, find, strike, contact, evade, gathered, attack, lost, combed, end), each
kind at most once per SEEK1_LOG_S. Switch SEEK1_ON off: nothing (no group, no claim, no log). Never raises
("SEEK1 error: ..."). No import of twai_tactics. The numbers are guesses to confirm (Nachtrag_SEEK1.md).
"""
import math
import sys

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_shooterfoe as SF   # VIS1c: shooters the normal logic already goes for get no SEEK1b hunter
import twai_shooterrisk as RK   # VIS1d: danger checks and danger zones for the SEEK1b hunter

SEEK1_ON = True
SEEK1_START_S = 10          # no enemy in sight this long before the search starts (enemies blink in and out of sight)
SEEK1_PAIRS_S = 300         # owner: after 5 minutes without a find also pairs of other units
SEEK1_SINGLES_S = 600       # owner: after 10 minutes single units
SEEK1_CELL_M = 100.0        # search grid cell = lane width (guess)
SEEK1_SIGHT_M = 60.0        # a unit covers a cell whose centre is this near (guess: hidden units in cover are seen
                            # at about 40 to 60 m; tac.db has only "spot" classes, no metres; to confirm)
SEEK1_AREA_HALF_M = 600.0   # without map bounds: half side of the search square around the battle centre (guess)
SEEK1_AHEAD_M = 500.0       # without an enemy start centre: the battle centre this far ahead of the own start (guess)
SEEK1_EDGE_M = 80.0         # map bounds: the grid starts this far inside the edge (as DW1)
SEEK1_FOREST_MAIN = 0.5     # forest share of the passable cells from which the map is mainly forest (plain grid)
SEEK1_RUN_M = 300.0         # a team runs to a cell farther than this, walks while combing; always runs to a ghost
SEEK1_CONTACT_PAD_M = 30.0  # owner: contact distance = his largest missile range + 30 m ...
SEEK1_CONTACT_MIN_M = 80.0  # owner: ... at least 80 m
SEEK1_STRIKE_RATIO = 1.5    # owner: a single found unit is attacked at once by this much more power
SEEK1_NEAR_M = 200.0        # own units this near the finder count for the strike and join it (guess)
SEEK1_GATHER_SHARE = 2.0 / 3.0   # Claude default (owner rule): this share of the own living power ...
SEEK1_GATHER_R_M = 150.0    # ... within this distance of the contact unit: all attack together
SEEK1_GATHER_MAX_S = 240    # gathering takes at most this long, then the attack starts with what is there (guess)
SEEK1_CLOSE_M = 100.0       # a found enemy this near the gather point (he comes at the army): attack at once (guess)
SEEK1_EVADE_M = 40.0        # a found rider within contact distance + this and closing: the contact unit runs off
SEEK1_EVADE_GAIN_M = 3.0    # closing: the distance shrank by more than this since the last step
SEEK1_EVADE_OUT_M = 100.0   # the contact unit runs to contact distance + this from the rider
SEEK1_ROW_N = 6             # units per row of the gather and body layout
SEEK1_ROW_GAP_M = 45.0      # lateral spacing in a row
SEEK1_ROW_DEPTH_M = 50.0    # depth between rows
SEEK1_BACK_M = 40.0         # the first gather row this far behind the contact unit
SEEK1_GEN_BACK_M = 50.0     # the general this far behind the last row
SEEK1_HYST_M = 50.0         # the gather point moves only when the contact point moved this far
SEEK1_PER_TARGET = 2        # attackers per found enemy while another one has fewer (as AM1)
SEEK1_KEEP_SHARE = 0.8      # missile attackers keep this share of their range (as CS1)
SEEK1_MELEE_M = 35.0        # own unit this near a visible enemy: in melee, left to the engine
SEEK1_HUNT_RIDER_M = 500.0  # SEEK1b, the engine's fight: a free rider this near goes for a hidden shooter (guess)
SEEK1_HUNT_FOOT_M = 150.0   # ... else a free melee foot unit this near (guess)
SEEK1_HUNT_MAX_S = 90       # a hunt ends after this long (guess)
SEEK1_LOG_S = 20            # each log kind at most once in this many game seconds

KEEP_OFF = ("AM1 ", "Pursuit", "F3 ", "Escape", "ESC1 ", "Guard general", "Withdraw", "Retreat", "Last stand")
HIGH = ("exit", "melee", "emergency", "directive", "task")
FOOT_MISSILE = ("missile_inf", "javelin_inf")
MISSILE = FOOT_MISSILE + ("missile_cav",)
PRE = "SEEK1 "
CALM = "SEEK1s"   # claim src of the search, body and general groups (OWNERS rows, class calm)


# ---------------------------------------------------------------- small helpers

def _now(st):
    try:
        return int(st.get("tick") or 0)
    except (TypeError, ValueError):
        return 0


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _norm(x, z):
    n = math.hypot(x, z)
    return (x / n, z / n) if n > 1e-9 else (0.0, 0.0)


def _cent(ps):
    ps = list(ps)
    if not ps:
        return None
    return sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _fresh():
    return {"tick": 0, "state": "idle", "quiet": None, "since": None, "area": None, "covered": set(), "teams": [],
            "sig": None, "level": 0, "found": set(), "contact": None, "lay": None, "gsince": None, "strike": None,
            "lastd": {}, "said": {}, "owned": set(), "err": False, "anchored": False, "body": None, "seen": False,
            "hunt": {}}


def _mem(tac, now):
    m = tac.__dict__.get("_seek1")
    if m is None or now < m.get("tick", now):
        m = tac.__dict__["_seek1"] = _fresh()
    m["tick"] = now
    return m


def _err(tac, e):
    m = tac.__dict__.get("_seek1")
    if m is not None and m.get("err"):
        return
    if m is not None:
        m["err"] = True
    try:
        tac.log("SEEK1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, key, now, text):
    last = m["said"].get(key)
    if last is not None and now - last < SEEK1_LOG_S:
        return
    m["said"][key] = now
    tac.log(text)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _is_general(tac, u):
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa: BLE001
        return bool(u.get("general"))


def _scout(tac, u):
    """A rider that searches first: cavalry, not the general, no elephant or chariot."""
    if _is_general(tac, u) or _role(tac, u) in ("elephant", "chariot", "artillery"):
        return False
    try:
        return bool(tac.is_cav_unit(u))
    except Exception:  # noqa: BLE001
        return u.get("kind") == "cav"


def _rider(tac, e):
    """An enemy rider (also his general, chariots and elephants): the contact unit runs off when it charges."""
    try:
        return bool(tac.is_cav_unit(e))
    except Exception:  # noqa: BLE001
        return e.get("kind") == "cav"


def _range(tac, e):
    mi = (tac.db.get(e["type"]) or {}).get("missile") or {}
    vals = [mi.get("range"), e.get("range")]
    return max([float(v) for v in vals if isinstance(v, (int, float))] + [0.0])


def _power(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def _fwd(tac):
    try:
        f = tac.axes()[0]
        return f if f != (0.0, 0.0) else (0.0, 1.0)
    except Exception:  # noqa: BLE001
        return 0.0, 1.0


def _terrain(tac):
    TM = sys.modules.get("twai_terrainmap")
    if TM is None or not getattr(TM, "TR1_ON", False):
        return None
    try:
        bt = TM.terrain(tac)
        return bt if bt is not None and bt.features() else None
    except Exception:  # noqa: BLE001
        return None


# ---------------------------------------------------------------- conditions

def eligible(tac):
    """(True, "") when SEEK1 may run in this battle, else (False, reason)."""
    if not VI.VIS1_ON:
        return False, "VIS1 off"
    b = getattr(tac, "battle", None) or {}
    if b.get("kind") != "field":
        return False, "no field battle"
    if b.get("ai") != "attacker":
        return False, "not the attacker"
    if getattr(tac, "city", None) is not None:
        return False, "city model"
    try:
        if tac.siege_known_def() or tac.siege_known_att():
            return False, "siege"
    except Exception:  # noqa: BLE001
        pass
    if getattr(tac, "hopeless", False):
        return False, "battle hopeless"
    return True, ""


def hidden_count(st):
    """Living hidden enemy land units of the roster: only their number, never their position."""
    return sum(1 for u in (st or {}).get("units") or () if u.get("side") == "E" and u.get("kind") != "ship"
               and (u.get("men") or 0) > 0 and u.get("visible") is False and not u.get("routing"))


def _shooters(tac, st):
    return [e for e in VI.known(tac, st) if e.get("shooting") and e.get("visible") is False
            and (e.get("men") or 0) > 0 and not e.get("routing") and e.get("kind") != "ship"]


def _ghosts(tac, st):
    return {e["id"]: e for e in VI.ghosts(tac, st) if (e.get("men") or 0) > 0 and e.get("kind") != "ship"}


def _gmap(groups):
    gm = {}
    for g in groups:
        for uid in g.get("units") or ():
            gm.setdefault(uid, g)
    return gm


def _takeable(tac, st, u, g, fighting, now, gather=False):
    """May SEEK1 give this unit an order now (see the module text)?"""
    if g is not None:
        name = str(g.get("name") or "")
        if name.startswith(KEEP_OFF) or g.get("task") == "withdraw":
            return False
        if not name.startswith(PRE) and AC.cls_of(name)[0] in HIGH:
            return False
        if g.get("task") == "attack":
            t = (st.get("by_id") or {}).get(g.get("target"))
            if t is not None and t.get("side") == "E" and (t.get("men") or 0) > 0:
                if t.get("routing"):
                    return False   # pursuit stays as it is
                if not gather and t.get("visible") is not False:
                    return False   # a fight against a visible enemy: the engine's order is kept
    p = _p(u)
    if any(_d(p, _p(e)) <= SEEK1_MELEE_M for e in fighting):
        return False
    return AC.may_take(tac, u["id"], "SEEK1", now)


def _take_list(tac, st, own, gm, fighting, now, gather=False, exclude=()):
    return [u for u in own if u["id"] not in exclude and _takeable(tac, st, u, gm.get(u["id"]), fighting, now, gather)]


# ---------------------------------------------------------------- area and coverage

def _build_area(tac, st, m, own, ghosts):
    fwd = _fwd(tac)
    C = SEEK1_CELL_M
    bt = _terrain(tac)
    mb = getattr(tac, "map_bounds", None)
    if not mb and bt is not None:
        try:
            mb = bt.bounds()
        except Exception:  # noqa: BLE001
            mb = None
    box = None
    if mb:
        try:
            x0, x1, z0, z1 = [float(v) for v in mb]
            x0, x1, z0, z1 = x0 + SEEK1_EDGE_M, x1 - SEEK1_EDGE_M, z0 + SEEK1_EDGE_M, z1 - SEEK1_EDGE_M
            if x1 - x0 >= C and z1 - z0 >= C:
                box, src = (x0, x1, z0, z1), "map bounds"
        except (TypeError, ValueError):
            box = None
    if box is None:
        sc = getattr(tac, "start_center", None) or _cent(_p(u) for u in own) or (0.0, 0.0)
        fc = getattr(tac, "foe_start_center", None)
        if fc:
            c, src = ((sc[0] + fc[0]) / 2.0, (sc[1] + fc[1]) / 2.0), "battle centre half way to the enemy start"
        else:
            c, src = (sc[0] + fwd[0] * SEEK1_AHEAD_M, sc[1] + fwd[1] * SEEK1_AHEAD_M), "battle centre ahead of the own start"
        h = SEEK1_AREA_HALF_M
        x0, x1, z0, z1 = c[0] - h, c[0] + h, c[1] - h, c[1] + h
        pts = [_p(g) for g in ghosts.values()] + [_p(u) for u in own]
        if pts:
            x0, x1 = min([x0] + [p[0] - C for p in pts]), max([x1] + [p[0] + C for p in pts])
            z0, z1 = min([z0] + [p[1] - C for p in pts]), max([z1] + [p[1] + C for p in pts])
        box = (x0, x1, z0, z1)
    x0, x1, z0, z1 = box
    nx, nz = max(1, int(math.ceil((x1 - x0) / C))), max(1, int(math.ceil((z1 - z0) / C)))
    centre = ((x0 + x1) / 2.0, (z0 + z1) / 2.0)
    lat = (fwd[1], -fwd[0])
    cells = [(x0 + (i + 0.5) * C, z0 + (j + 0.5) * C) for j in range(nz) for i in range(nx)]
    rel = [(c[0] - centre[0], c[1] - centre[1]) for c in cells]
    blocked, forest = set(), set()
    if bt is not None:
        for k, (cx, cz) in enumerate(cells):
            try:
                if not bt.passable(cx, cz):
                    blocked.add(k)
                elif bt.forest(cx, cz) is True or bt.house(cx, cz) is True:
                    forest.add(k)
            except Exception:  # noqa: BLE001
                continue
    npass = len(cells) - len(blocked)
    mainly = bool(npass) and len(forest) >= SEEK1_FOREST_MAIN * npass
    ls = [_dot(r, lat) for r in rel]
    m["area"] = {"box": box, "src": src, "nx": nx, "nz": nz, "cells": cells, "centre": centre, "fwd": fwd, "lat": lat,
                 "l": ls, "lmin": min(ls), "lmax": max(ls), "f": [_dot(r, fwd) for r in rel], "blocked": blocked,
                 "cover": set() if mainly else forest, "mainly_forest": mainly, "terrain": bt is not None}
    m["covered"] = set(blocked)
    return m["area"]


def _cover(m, own):
    """Marks the cells within SEEK1_SIGHT_M of every own unit as covered."""
    a = m["area"]
    C, S = SEEK1_CELL_M, SEEK1_SIGHT_M
    x0, _x1, z0, _z1 = a["box"]
    cov, cells = m["covered"], a["cells"]
    for u in own:
        x, z = _p(u)
        for j in range(max(0, int(math.floor((z - S - z0) / C))), min(a["nz"] - 1, int(math.floor((z + S - z0) / C))) + 1):
            for i in range(max(0, int(math.floor((x - S - x0) / C))), min(a["nx"] - 1, int(math.floor((x + S - x0) / C))) + 1):
                k = j * a["nx"] + i
                if k not in cov and _d((x, z), cells[k]) <= S:
                    cov.add(k)


def covered(tac):
    """The covered cell indices of the search (empty without a search)."""
    m = tac.__dict__.get("_seek1") or {}
    return set(m.get("covered") or ())


def state(tac):
    return (tac.__dict__.get("_seek1") or {}).get("state", "idle")


def teams(tac):
    """[{"units", "band", "n", "target"}] of the search (copies)."""
    return [dict(t) for t in (tac.__dict__.get("_seek1") or {}).get("teams") or []]


def band_of(tac, k, n):
    """The band (0 .. n-1, left to right) of cell k when the area is split into n lanes."""
    a = (tac.__dict__.get("_seek1") or {}).get("area")
    return _band(a, k, n) if a else None


def _band(a, k, n):
    w = (a["lmax"] - a["lmin"]) / float(max(1, n)) + 1e-6
    return min(n - 1, int((a["l"][k] - a["lmin"]) / w))


def _order(a, idx, dirn):
    """Serpentine order of the cells idx: rows across the facing, from the back (dirn 1) or the front (dirn -1)."""
    C = SEEK1_CELL_M
    rows = {}
    for k in idx:
        rows.setdefault(int(round(a["f"][k] / C)), []).append(k)
    out = []
    for n, r in enumerate(sorted(rows, key=lambda r: r * dirn)):
        out += sorted(rows[r], key=lambda k: a["l"][k] * (1 if n % 2 == 0 else -1))
    return out


# ---------------------------------------------------------------- teams

def _level(tac, m, now, own):
    t = now - (m["since"] if m["since"] is not None else now)
    lvl = 3 if t >= SEEK1_SINGLES_S else 2 if t >= SEEK1_PAIRS_S else 1
    if lvl == 1 and not any(_scout(tac, u) for u in own):
        lvl = 2   # the army has no riders: pairs at once (decision, to confirm)
        if m["level"] != 2:
            _say(tac, m, "noriders", now, "SEEK1: no riders: pairs of the other units search at once")
    if lvl != m["level"]:
        if lvl > 1 and m["level"] >= 1:
            _say(tac, m, "level%d" % lvl, now, "SEEK1: escalation: %s of the other units search too (%d s without a "
                 "find)" % ("pairs" if lvl == 2 else "single units", t))
        m["level"] = lvl
    return lvl


def _teams(tac, st, m, now, take, level):
    """Searcher teams of this level (kept while the candidates and the level stay the same)."""
    scouts = sorted((u for u in take if _scout(tac, u)), key=lambda u: u["id"])
    others = [u for u in take if not _scout(tac, u) and not _is_general(tac, u) and _role(tac, u) != "artillery"]
    sig = (level, tuple(u["id"] for u in scouts), tuple(sorted(u["id"] for u in others)) if level >= 2 else ())
    if sig == m["sig"] and m["teams"]:
        return m["teams"]
    raw = [[u] for u in scouts]
    if level >= 2:
        melee = sorted((u for u in others if _role(tac, u) not in FOOT_MISSILE), key=lambda u: u["id"])
        miss = sorted((u for u in others if _role(tac, u) in FOOT_MISSILE), key=lambda u: u["id"])
        alone = []
        for s in miss:   # missiles with the foot: each missile unit walks with the nearest melee foot unit
            if melee:
                b = min(melee, key=lambda u: (_d(_p(u), _p(s)), u["id"]))
                melee.remove(b)
                raw.append([b, s])
            else:
                alone.append(s)
        while melee:
            a0 = melee.pop(0)
            if level == 2 and melee:
                b = min(melee, key=lambda u: (_d(_p(u), _p(a0)), u["id"]))
                melee.remove(b)
                raw.append([a0, b])
            else:
                raw.append([a0])
        while len(alone) >= 2:   # missiles without melee foot: in pairs; a last single one stays in the body
            a0 = alone.pop(0)
            b = min(alone, key=lambda u: (_d(_p(u), _p(a0)), u["id"]))
            alone.remove(b)
            raw.append([a0, b])
    a = m["area"]
    c, lat = a["centre"], a["lat"]
    raw.sort(key=lambda t: (_dot((_cent(_p(u) for u in t)[0] - c[0], _cent(_p(u) for u in t)[1] - c[1]), lat),
                            t[0]["id"]))
    n = len(raw)
    out = []
    for i, t in enumerate(raw):
        idx = [k for k in range(len(a["cells"])) if _band(a, k, n) == i]
        fs = [a["f"][k] for k in idx] or [0.0]
        tp = _cent(_p(u) for u in t)
        tf = _dot((tp[0] - c[0], tp[1] - c[1]), a["fwd"])
        dirn = 1 if abs(tf - min(fs)) <= abs(tf - max(fs)) else -1
        out.append({"units": [u["id"] for u in t], "band": i, "n": n, "target": None, "order": _order(a, idx, dirn)})
    m["teams"], m["sig"] = out, sig
    if out:
        _say(tac, m, "sectors", now, "SEEK1: sectors (%s): %s" % (
            {1: "riders", 2: "riders and pairs", 3: "riders and single units"}[level],
            ", ".join("%s lane %d/%d" % ("+".join(t["units"]), t["band"] + 1, n) for t in out)))
    return out


def _pick(a, m, team, pos, taken):
    """The next cell of a team: its current one while open, else its band in serpentine order (cover first), else the
    nearest open cell anywhere (cover first). None when every cell is covered or taken."""
    cov = m["covered"]
    t = team.get("target")
    if isinstance(t, int) and t not in cov and t not in taken:
        return t
    cover = a["cover"]
    open_ = [k for k in team["order"] if k not in cov and k not in taken]
    pri = [k for k in open_ if k in cover]
    if pri or open_:
        return (pri or open_)[0]
    rest = [k for k in range(len(a["cells"])) if k not in cov and k not in taken]
    pri = [k for k in rest if k in cover] or rest
    if not pri:
        return None
    return min(pri, key=lambda k: (_d(pos, a["cells"][k]), k))


# ---------------------------------------------------------------- group writing

def _put(tac, groups, uids, g, why, now, owned, src="SEEK1"):
    """Moves the units into g with a claim: src "SEEK1s" (class calm, no hold: F3 pursuit and every other writer may
    take a searcher, the body or the general next step) or "SEEK1" (class task: strike, contact, gather, attack)."""
    for uid in uids:
        if AC.take(tac, groups, uid, g, src, why, now) is not None:
            owned.add(uid)


def _layout(tac, st, groups, units, centre, fwd, kind, now, owned):
    """The units in rows at centre facing fwd: melee rows, then missiles, then artillery; riders on the wings; the
    general behind the last row. One free group "SEEK1 <kind>" and "SEEK1 general"."""
    if not units:
        return
    lat = (fwd[1], -fwd[0])
    gen = [u for u in units if _is_general(tac, u)]
    rest = [u for u in units if not _is_general(tac, u)]
    cav = [u for u in rest if _scout(tac, u)]
    miss = [u for u in rest if not _scout(tac, u) and _role(tac, u) in FOOT_MISSILE]
    arty = [u for u in rest if _role(tac, u) == "artillery"]
    melee = [u for u in rest if u not in cav and u not in miss and u not in arty]
    rows = []
    for part in (melee, miss, arty):
        for i in range(0, len(part), SEEK1_ROW_N):
            rows.append(part[i:i + SEEK1_ROW_N])
    pos = {}
    half = 0.0
    for r, row in enumerate(rows):
        back = r * SEEK1_ROW_DEPTH_M
        row = sorted(row, key=lambda u: (_dot((u["x"] - centre[0], u["z"] - centre[1]), lat), u["id"]))
        for k, u in enumerate(row):
            off = (k - (len(row) - 1) / 2.0) * SEEK1_ROW_GAP_M
            half = max(half, abs(off))
            pos[u["id"]] = (centre[0] - fwd[0] * back + lat[0] * off, centre[1] - fwd[1] * back + lat[1] * off)
    cav = sorted(cav, key=lambda u: (_dot((u["x"] - centre[0], u["z"] - centre[1]), lat), u["id"]))
    left, right = cav[:len(cav) // 2], cav[len(cav) // 2:]
    for side, wing in ((-1, list(reversed(left))), (1, right)):
        for k, u in enumerate(wing):
            off = side * (half + SEEK1_ROW_GAP_M * (k + 1) + (SEEK1_ROW_GAP_M if rows else 0.0))
            pos[u["id"]] = (centre[0] + lat[0] * off, centre[1] + lat[1] * off)
    face = [centre[0] + fwd[0] * 200.0, centre[1] + fwd[1] * 200.0]
    body = [u for u in rest if u["id"] in pos]
    if body:
        far = max(_d(_p(u), pos[u["id"]]) for u in body) > SEEK1_RUN_M
        g = {"name": PRE + kind, "units": [], "task": "move", "to": [centre[0], centre[1]], "shape": "free",
             "face": face, "run": far, "engage_within_m": None,
             "positions": [{"unit": u["id"], "x": pos[u["id"]][0], "z": pos[u["id"]][1]} for u in body]}
        _put(tac, groups, [u["id"] for u in body], g, kind, now, owned, CALM if kind == "body" else "SEEK1")
    if gen:
        back = max(0, len(rows) - 1) * SEEK1_ROW_DEPTH_M + SEEK1_GEN_BACK_M
        gp = (centre[0] - fwd[0] * back, centre[1] - fwd[1] * back)
        g = {"name": PRE + "general", "units": [], "task": "move", "to": [gp[0], gp[1]], "shape": "free", "face": face,
             "run": False, "engage_within_m": None,
             "positions": [{"unit": u["id"], "x": gp[0], "z": gp[1]} for u in gen[:1]]}
        _put(tac, groups, [gen[0]["id"]], g, "general with the %s" % kind, now, owned, CALM if kind == "body" else "SEEK1")


def _attack_group(tac, u, e, name):
    g = {"name": name % u["id"], "units": [], "task": "attack", "target": e["id"], "run": True,
         "on_target_lost": "nearest"}
    if _role(tac, u) in MISSILE:
        r = _range(tac, u)
        if r > 0:
            g["keep_range_m"] = round(max(40.0, SEEK1_KEEP_SHARE * r))
    return g


# ---------------------------------------------------------------- states

def _to_idle(tac, m, now, why):
    if m["state"] != "idle":
        _say(tac, m, "end", now, "SEEK1: search ends: %s" % why)
    m.update({"state": "idle", "quiet": None, "found": set(), "contact": None, "lay": None, "gsince": None,
              "strike": None, "lastd": {}, "teams": [], "sig": None, "level": 0, "anchored": False, "body": None})


def _start(tac, st, m, now, own, ghosts, hidden):
    if m["area"] is None:
        _build_area(tac, st, m, own, ghosts)
    a = m["area"]
    m.update({"state": "search", "since": now, "teams": [], "sig": None, "level": 0, "found": set(),
              "strike": None, "contact": None, "lay": None, "anchored": False, "body": None})
    _say(tac, m, "start", now, "SEEK1: start: no enemy in sight, %d hidden enemy units left (roster), %d last seen "
         "spots; area %s %d x %d m, %d cells, %d cover cells%s" % (
             hidden, len(ghosts), a["src"], round(a["box"][1] - a["box"][0]), round(a["box"][3] - a["box"][2]),
             len(a["cells"]) - len(a["blocked"]), len(a["cover"]),
             ", mainly forest: plain grid" if a["mainly_forest"] else ("" if a["terrain"] else ", terrain unknown")))


def _tracked(m, fighting, shooters, ghosts):
    tr = {}
    for e in list(ghosts.values()) + list(shooters) + list(fighting):   # visible last: it wins
        if e["id"] in m["found"] and not e.get("routing"):
            tr[e["id"]] = e
    return tr


def _find(tac, st, m, now, gm, own, fighting, shooters=()):
    """A find: visible fighting enemies and hidden shooters (SEEK1b: a hidden enemy that shoots counts as seen, at
    its real position while it shoots)."""
    fid = {f["id"] for f in fighting}
    found = list(fighting) + [e for e in shooters if e["id"] not in fid]
    m["found"] = {e["id"] for e in found}
    m["since"] = now   # "without a find": the escalation timer starts again
    e0 = min(found, key=lambda e: (min([_d(_p(e), _p(u)) for u in own] or [1e9]), e["id"]))
    finder = min(own, key=lambda u: (_d(_p(u), _p(e0)), u["id"])) if own else None
    if finder is None:
        return _begin_attack(tac, m, now, "no own unit")
    _say(tac, m, "find", now, "SEEK1: find: %s seen (%d visible, %d hidden shooters), nearest own unit %s at %d m" % (
        ", ".join(sorted(m["found"])), len(fighting), len(found) - len(fighting), finder["id"],
        round(_d(_p(finder), _p(e0)))))
    if len(found) == 1:
        near = [u for u in own if not _is_general(tac, u) and _d(_p(u), _p(finder)) <= SEEK1_NEAR_M]
        op, ep = sum(_power(tac, u) for u in near), _power(tac, e0)
        take = {u["id"] for u in _take_list(tac, st, near, gm, fighting, now)}
        strikers = [u["id"] for u in near if u["id"] in take and _role(tac, u) != "artillery"]
        if strikers and op >= SEEK1_STRIKE_RATIO * ep:
            m["strike"] = {"target": e0["id"], "units": strikers}
            m["state"] = "strike"
            _say(tac, m, "strike", now, "SEEK1: strike: %s go for the single %s at once (%s, power %.0f vs %.0f, "
                 "%.1fx)" % (", ".join(strikers), e0["id"], "attack" if e0.get("visible") is not False else
                             "move onto its spot, it shoots hidden", op, ep, op / max(ep, 1.0)))
            return "strike"
        _say(tac, m, "weak", now, "SEEK1: single %s too strong for the near units (power %.0f vs %.0f): contact" % (
            e0["id"], op, ep))
    take = _take_list(tac, st, own, gm, fighting, now, gather=True)
    return _begin_contact(tac, m, now, take, finder, found)


def _contact_unit(tac, take, finder, ref):
    cands = [u for u in take if not _is_general(tac, u) and _role(tac, u) != "artillery"]
    if finder is not None and any(u["id"] == finder["id"] for u in cands):
        return finder
    if not cands:
        return None
    return min(cands, key=lambda u: (0 if _scout(tac, u) else 1, _d(_p(u), ref), u["id"]))


def _begin_contact(tac, m, now, take, finder, found):
    ref = _cent(_p(e) for e in found)
    c = _contact_unit(tac, take, finder, ref)
    if c is None:
        return _begin_attack(tac, m, now, "no unit to keep contact")
    m.update({"state": "contact", "contact": c["id"], "gsince": now, "lay": None, "lastd": {}, "strike": None})
    D = contact_m(tac, found)
    _say(tac, m, "contact", now, "SEEK1: contact: %s keeps contact with %s at %d m, the army gathers" % (
        c["id"], ", ".join(sorted(e["id"] for e in found)), round(D)))
    return "contact"


def _begin_attack(tac, m, now, why):
    m.update({"state": "attack", "strike": None})
    _say(tac, m, "attack", now, "SEEK1: attack: %s" % why)
    return "attack"


def contact_m(tac, found):
    """Contact distance: the largest missile range (db) of the found units + SEEK1_CONTACT_PAD_M, at least the minimum."""
    return max(SEEK1_CONTACT_MIN_M, max([_range(tac, e) for e in found] + [0.0]) + SEEK1_CONTACT_PAD_M)


def _back_to_search(tac, m, now, why, hidden, ghosts):
    if hidden == 0 and not ghosts:
        _to_idle(tac, m, now, "no hidden enemy left")
        return "idle"
    _say(tac, m, "lost", now, "SEEK1: %s, search again" % why)
    m.update({"state": "search", "since": now, "found": set(), "strike": None, "contact": None, "lay": None,
              "gsince": None, "lastd": {}, "teams": [], "sig": None, "anchored": False, "body": None})
    return "search"


def _search(tac, st, m, now, gm, own, fighting, ghosts, groups, owned, exclude=()):
    a = m["area"]
    take = _take_list(tac, st, own, gm, fighting, now, exclude=exclude)
    _cover(m, own)
    if len(m["covered"]) >= len(a["cells"]):
        m["covered"] = set(a["blocked"])
        _cover(m, own)
        for t in m["teams"]:
            t["target"] = None
        _say(tac, m, "combed", now, "SEEK1: area combed, new sweep")
    level = _level(tac, m, now, own)
    tms = _teams(tac, st, m, now, take, level)
    by = {u["id"]: u for u in take}
    # last seen spots first: each ghost gets the nearest team without a ghost
    for t in tms:
        if isinstance(t["target"], tuple) and t["target"][1] not in ghosts:
            t["target"] = None
    has = {t["target"][1] for t in tms if isinstance(t["target"], tuple)}
    for gid in sorted(ghosts, key=lambda g: (bool(ghosts[g].get("routing")), g)):
        if gid in has:
            continue
        free = [t for t in tms if not isinstance(t["target"], tuple) and all(x in by for x in t["units"])]
        if not free:
            break
        gp = _p(ghosts[gid])
        best = min(free, key=lambda t: (_d(_cent(_p(by[x]) for x in t["units"]), gp), t["band"]))
        best["target"] = ("ghost", gid)
        has.add(gid)
        _say(tac, m, "ghost" + gid, now, "SEEK1: %s searches the last seen spot of %s (%d, %d)" % (
            "+".join(best["units"]), gid, round(gp[0]), round(gp[1])))
    busy = set()
    for t in tms:
        uids = [x for x in t["units"] if x in by]
        if not uids:
            continue
        pos = _cent(_p(by[x]) for x in uids)
        if isinstance(t["target"], tuple):
            to, run, why = _p(ghosts[t["target"][1]]), True, "last seen spot of %s" % t["target"][1]
        else:
            others = {x["target"] for x in tms if x is not t and isinstance(x["target"], int)}
            k = _pick(a, m, t, pos, others | busy)
            t["target"] = k
            if k is None:
                continue
            busy.add(k)
            to = a["cells"][k]
            run, why = _d(pos, to) > SEEK1_RUN_M, "search lane %d/%d" % (t["band"] + 1, t["n"])
        dv = _norm(to[0] - pos[0], to[1] - pos[1])
        if dv == (0.0, 0.0):
            dv = a["fwd"]
        g = {"name": PRE + "search " + "+".join(uids), "units": [], "task": "move", "to": [to[0], to[1]],
             "shape": "line", "face": [to[0] + dv[0] * 100.0, to[1] + dv[1] * 100.0], "run": run,
             "engage_within_m": None}
        _put(tac, groups, uids, g, why, now, owned, CALM)
    body = [u for u in take if u["id"] not in owned]
    if body and m.get("body") is None:
        m["body"] = _cent(_p(u) for u in body)
    _layout(tac, st, groups, body, m.get("body") or a["centre"], a["fwd"], "body", now, owned)


def _strike(tac, st, m, now, gm, own, fighting, ghosts, tr, groups, owned):
    s = m["strike"]
    tgt = tr.get(s["target"])
    by = {u["id"]: u for u in own}
    if tgt is not None:
        strikers = [by[x] for x in s["units"] if x in by]
        take = {u["id"] for u in _take_list(tac, st, strikers, gm, fighting, now)}
        for u in strikers:
            if u["id"] not in take:
                continue
            if tgt.get("visible") is not False:
                g = _attack_group(tac, u, tgt, PRE + "strike %s")
            else:   # out of sight again: to its last seen spot (never an attack on a ghost)
                g = {"name": PRE + "strike %s" % u["id"], "units": [], "task": "move", "to": list(_p(tgt)),
                     "shape": "line", "face": list(_p(tgt)), "run": True}
            _put(tac, groups, [u["id"]], g, "strike %s" % tgt["id"], now, owned)
    _search(tac, st, m, now, gm, own, fighting, ghosts, groups, owned, exclude=set(s["units"]))


def _contact(tac, st, m, now, gm, own, fighting, tr, groups, owned):
    """Contact unit and gather; returns "attack" when the attack starts now, else "contact"."""
    take = _take_list(tac, st, own, gm, fighting, now, gather=True)
    tid = {u["id"]: u for u in take}
    found = list(tr.values())
    ec = _cent(_p(e) for e in found)
    c = tid.get(m["contact"])
    if c is None:
        c = _contact_unit(tac, take, None, ec)
        if c is None:
            return _begin_attack(tac, m, now, "no unit left to keep contact")
        _say(tac, m, "handover", now, "SEEK1: contact passes from %s to %s" % (m["contact"], c["id"]))
        m["contact"], m["lastd"] = c["id"], {}
    cp = _p(c)
    total = sum(_power(tac, u) for u in own)
    near = sum(_power(tac, u) for u in own if _d(_p(u), cp) <= SEEK1_GATHER_R_M)
    vis = [e for e in found if e.get("visible") is not False]
    close = [e for e in vis if m["lay"] is not None and _d(_p(e), m["lay"][0]) <= SEEK1_CLOSE_M]
    if total > 0 and near >= SEEK1_GATHER_SHARE * total:
        return _begin_attack(tac, m, now, "gathered, %d %% of the own power within %d m of %s, all attack together"
                             % (round(100.0 * near / total), round(SEEK1_GATHER_R_M), c["id"]))
    if m["gsince"] is not None and now - m["gsince"] >= SEEK1_GATHER_MAX_S:
        return _begin_attack(tac, m, now, "gathering took %d s (%d %% of the power near %s), attack with what is "
                             "there" % (now - m["gsince"], round(100.0 * near / max(total, 1.0)), c["id"]))
    if close:
        return _begin_attack(tac, m, now, "%s comes within %d m of the gathering army, attack now" % (
            close[0]["id"], round(SEEK1_CLOSE_M)))
    D = contact_m(tac, found)
    ne = min(found, key=lambda e: (_d(cp, _p(e)), e["id"]))
    away = _norm(cp[0] - ne["x"], cp[1] - ne["z"])
    if away == (0.0, 0.0):
        f = m["area"]["fwd"] if m["area"] else (0.0, 1.0)
        away = (-f[0], -f[1])
    hold = (ne["x"] + away[0] * D, ne["z"] + away[1] * D)
    run = _d(cp, _p(ne)) < D - 20.0 or _d(cp, hold) > SEEK1_RUN_M
    lastd = {}
    for e in vis:
        de = _d(cp, _p(e))
        lastd[e["id"]] = de
        old = m["lastd"].get(e["id"])
        if _rider(tac, e) and de <= D + SEEK1_EVADE_M and old is not None and old - de > SEEK1_EVADE_GAIN_M:
            ar = _norm(cp[0] - e["x"], cp[1] - e["z"]) if _d(cp, _p(e)) > 1e-6 else away
            hold, run = (e["x"] + ar[0] * (D + SEEK1_EVADE_OUT_M), e["z"] + ar[1] * (D + SEEK1_EVADE_OUT_M)), True
            _say(tac, m, "evade", now, "SEEK1: %s evades the charging %s (%d m)" % (c["id"], e["id"], round(de)))
            break
    m["lastd"] = lastd
    g = {"name": PRE + "contact %s" % c["id"], "units": [], "task": "move", "to": [hold[0], hold[1]], "shape": "line",
         "face": [ec[0], ec[1]], "run": run, "engage_within_m": None}
    _put(tac, groups, [c["id"]], g, "keeps contact at %d m" % round(D), now, owned)
    to_e = _norm(ec[0] - hold[0], ec[1] - hold[1])
    if to_e == (0.0, 0.0):
        to_e = (-away[0], -away[1])
    lp = (hold[0] - to_e[0] * SEEK1_BACK_M, hold[1] - to_e[1] * SEEK1_BACK_M)
    if m["lay"] is None or _d(m["lay"][0], lp) > SEEK1_HYST_M:
        m["lay"] = (lp, to_e)
    _layout(tac, st, groups, [u for u in take if u["id"] != c["id"]], m["lay"][0], m["lay"][1], "gather", now, owned)
    return "contact"


def _attack(tac, st, m, now, gm, own, fighting, tr, groups, owned):
    if not m["anchored"]:
        m["anchored"] = True
        pt = m["lay"][0] if m["lay"] else _cent(_p(u) for u in own)
        ec = _cent(_p(e) for e in tr.values())
        if pt and ec:
            f = _norm(ec[0] - pt[0], ec[1] - pt[1])
            if f != (0.0, 0.0):
                tac.anchor, tac.face = (pt[0], pt[1]), (pt[0] + f[0] * 300.0, pt[1] + f[1] * 300.0)
    take = [u for u in _take_list(tac, st, own, gm, fighting, now)
            if not _is_general(tac, u) and _role(tac, u) != "artillery"]
    vis = list(fighting)
    if vis:
        cnt = {e["id"]: 0 for e in vis}
        for g in groups:
            if g.get("task") == "attack" and g.get("target") in cnt:
                cnt[g["target"]] += len(g.get("units") or ())
        for u in sorted(take, key=lambda u: (min(_d(_p(u), _p(e)) for e in vis), u["id"])):
            low = [e for e in vis if cnt[e["id"]] < SEEK1_PER_TARGET]
            e = min(low or vis, key=lambda e: (_d(_p(u), _p(e)), e["id"]))
            cnt[e["id"]] += 1
            _put(tac, groups, [u["id"]], _attack_group(tac, u, e, PRE + "attack %s"), "attack %s" % e["id"], now, owned)
        return
    spot = _cent(_p(e) for e in tr.values())   # only ghosts or hidden shooters: the army walks to their spot
    if spot:
        pt = m["lay"][0] if m["lay"] else _cent(_p(u) for u in take) or spot
        f = _norm(spot[0] - pt[0], spot[1] - pt[1])
        _layout(tac, st, groups, take, spot, f if f != (0.0, 0.0) else (0.0, 1.0), "advance", now, owned)


def _release(tac, m, owned):
    for uid in m["owned"] - owned:
        c = AC.claim_of(tac, uid)
        if c and c.get("src") in ("SEEK1", CALM):
            AC.release(tac, uid)
    m["owned"] = set(owned)


def _hunt(tac, st, m, now, gm, own, fighting, shooters, ghosts, groups, owned):
    """SEEK1b, while the engine fights visible enemies: each hidden shooter (VIS1, real position while it shoots) gets
    one hunter, the nearest free rider within SEEK1_HUNT_RIDER_M, else the nearest free melee foot unit within
    SEEK1_HUNT_FOOT_M (not the general, artillery or missile units; units the engine sends against a visible enemy and
    units in melee are not free). The hunter moves onto the shooter's spot (never an attack on a hidden id) and attacks
    it once it is visible. The hunt ends when the shooter is gone, its hunter is taken by another writer, or after
    SEEK1_HUNT_MAX_S."""
    hunts = m.setdefault("hunt", {})
    vis = {e["id"]: e for e in fighting}
    other = SF.targeted(tac, st, groups)   # VIS1c: the normal logic attacks (walks to) these shooters: no 2nd hunter
    sh = {e["id"]: e for e in shooters if e["id"] not in other}
    take = {u["id"]: u for u in _take_list(tac, st, own, gm, fighting, now)
            if not _is_general(tac, u) and _role(tac, u) not in MISSILE + ("artillery",)}
    for sid in list(hunts):
        hid, since = hunts[sid]
        tgt = vis.get(sid) or sh.get(sid) or ghosts.get(sid)
        if tgt is None or hid not in take or now - since > SEEK1_HUNT_MAX_S or sid in other:
            hunts.pop(sid)
            _say(tac, m, "hunt end " + sid, now, "SEEK1: hunt of %s by %s ends (%s)" % (
                sid, hid, "the normal logic goes for it (VIS1c)" if sid in other else "gone" if tgt is None
                else "time" if now - since > SEEK1_HUNT_MAX_S else "unit busy"))
    busy = {h for h, _s in hunts.values()}
    for sid in sorted(sh):
        if sid in hunts:
            continue
        sp = _p(sh[sid])
        if RK.zone_at(tac, st, sp) is not None:
            continue   # VIS1d: no hunt into a danger zone
        free = [u for u in take.values() if u["id"] not in busy]
        riders = [u for u in free if _scout(tac, u) and _d(_p(u), sp) <= SEEK1_HUNT_RIDER_M]
        foot = [u for u in free if not _scout(tac, u) and _d(_p(u), sp) <= SEEK1_HUNT_FOOT_M]
        pool = riders or foot
        if not pool:
            continue
        u = min(pool, key=lambda x: (_d(_p(x), sp), x["id"]))
        hunts[sid] = (u["id"], now)
        busy.add(u["id"])
        _say(tac, m, "hunt " + sid, now, "SEEK1: hidden %s shoots from (%d, %d): %s goes onto its spot (%d m)" % (
            sid, round(sp[0]), round(sp[1]), u["id"], round(_d(_p(u), sp))))
    for sid, (hid, _since) in sorted(hunts.items()):
        u, tgt = take[hid], vis.get(sid) or sh.get(sid) or ghosts.get(sid)
        if tgt.get("visible") is not False:
            g = _attack_group(tac, u, tgt, PRE + "hunt %s")
        else:
            if RK.walk_off(tac, st, groups, u, tgt):   # VIS1d: new danger near the spot or the way: turn back
                hunts.pop(sid)
                continue
            g = {"name": PRE + "hunt %s" % hid, "units": [], "task": "move", "to": list(_p(tgt)), "shape": "line",
                 "face": list(_p(tgt)), "run": True, "engage_within_m": None}
        _put(tac, groups, [hid], g, "hunt hidden shooter %s" % sid, now, owned)


# ---------------------------------------------------------------- hook

def apply(tac, st, groups, foes=None):
    """Hook Tactician.step after FC2, before ARB0 (the last field group writer). Changes groups in place."""
    if not SEEK1_ON or st is None or groups is None:
        return groups
    try:
        _apply(tac, st, groups)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    return groups


def _apply(tac, st, groups):
    now = _now(st)
    m = _mem(tac, now)
    owned = set()
    if not m["seen"] and any(u.get("side") == "E" and u.get("kind") != "ship" and (u.get("men") or 0) > 0
                             for u in VI.vis_units(tac, st)):
        m["seen"] = True   # an enemy was in sight this battle (an army never seen: the old advance, no search)
    ok, why = eligible(tac)
    shooters = _shooters(tac, st) if ok else []
    if shooters:
        m["seen"] = True   # SEEK1b: a hidden enemy that shoots counts as seen
    if not ok:
        if m["state"] != "idle":
            _to_idle(tac, m, now, why)
        _release(tac, m, owned)
        return
    fighting = [e for e in tac.foes(st) if e.get("visible") is not False]   # VIS1c adds hidden shooters: not here
    ghosts = _ghosts(tac, st)
    hidden = hidden_count(st)
    own = tac.own(st)
    gm = _gmap(groups)
    s = m["state"]
    if s == "idle":
        if fighting:
            m["quiet"] = None
            if shooters or m["hunt"]:   # SEEK1b: the engine fights the visible ones; a free rider goes for the shooter
                _hunt(tac, st, m, now, gm, own, fighting, shooters, ghosts, groups, owned)
        elif shooters:   # SEEK1b: only hidden shooters left: a find at once (no start delay)
            _start(tac, st, m, now, own, ghosts, hidden)
            s = "search"
        elif hidden == 0 or not m["seen"]:
            m["quiet"] = None
        else:
            if m["quiet"] is None:
                m["quiet"] = now
            if now - m["quiet"] >= SEEK1_START_S:
                _start(tac, st, m, now, own, ghosts, hidden)
                s = "search"
    if s == "search":
        if fighting or shooters:
            s = _find(tac, st, m, now, gm, own, fighting, shooters)
        elif hidden == 0 and not ghosts:
            _to_idle(tac, m, now, "no hidden enemy left")
            s = "idle"
    if s in ("strike", "contact", "attack"):
        m["found"] |= {e["id"] for e in fighting} | {e["id"] for e in shooters}
        tr = _tracked(m, fighting, shooters, ghosts)
        if not tr:
            s = _back_to_search(tac, m, now, "found units gone (destroyed, routed or not at the last seen spot)",
                                hidden, ghosts)
        elif s == "strike" and (len(tr) > 1 or m["strike"]["target"] not in tr):
            take = _take_list(tac, st, own, gm, fighting, now, gather=True)
            s = _begin_contact(tac, m, now, take, None, list(tr.values()))
        if s == "contact":   # decides the attack before it writes the contact and gather orders
            s = _contact(tac, st, m, now, gm, own, fighting, tr, groups, owned)
        if s == "strike":
            _strike(tac, st, m, now, gm, own, fighting, ghosts, tr, groups, owned)
        elif s == "attack":
            _attack(tac, st, m, now, gm, own, fighting, tr, groups, owned)
    if s == "search":
        _search(tac, st, m, now, gm, own, fighting, ghosts, groups, owned)
    if s != "idle" or not fighting:
        m["hunt"] = {}
    m["state"] = s
    _release(tac, m, owned)
