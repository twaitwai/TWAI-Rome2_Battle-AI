"""twai_line2help.py - MX1 (game test 20261130_000308): idle line 2 stands behind the hardest fighting line 1 unit.

Why: in battle 2 A1.8 (line 2, spears) did no fighting while line 1 fought E1.3/E1.4 nearby; "Free flank" then
sent it after a cavalry melee 190 m away. Causes found in the log: H4 (twai_relief2) never fired because line 1
was winning (H4 needs a clearly losing unit); GE4's escort jobs were real (E1.5 free behind the line); from 21:53 on
the SP3b wing guard held A1.8 at the left end facing E1.6 and E1.1, both bound in melee with our riders about
190 m away, and SP3b (run inside GE4, after Free flank and EL2) overwrote both their jobs.

Rules (field battles, phase engage or pursuit, not hopeless; hook after GE4/GE3 in Tactician.step):
1. A line 2 foot unit (tactician role line2, melee, spear or pike foot, not the general, not in contact) is idle
   while its final group is the role default ("Line 2", "others") or an SP3b guard post (no strike) whose riders
   are no threat: every enemy rider within twai_genrescue2.SP3_SIDE_M of it is bound in melee (not free) and more
   than MX1_FAR_M away. GE4 escorts, Claude's and plan groups and every other job stay.
2. Idle for MX1_IDLE_S while a line 1 unit is in melee: it walks MX1_BACK_M behind the line 1 unit within
   MX1_REACH_M that fights the hardest (losses of the last MX1_LOSS_S s per man, then the longest melee), facing
   its enemies: group "Relief MX1 <uid>" (twai_arbiter owner MX1, class shape). One helper per fighter; a job keeps
   its fighter while that one fights. From there H4 (twai_relief2) takes it as the nearest reliever when the
   fighter is clearly losing (the existing relief rule, unchanged).
3. Free flank (Tactician.free_flank_groups, kind line2): no target in a cavalry melee (the target is a rider, or
   only own riders fight it) farther than MX1_FAR_M, unless the ratio there needs help (own power in contact
   below MX1_NEED_RATIO times his power within the contact reach of the target).
Logs "MX1: ...". State tac._mx1. Switch MX1_ON (off: no change). Never raises. No import of twai_tactics.
"""
import math
import sys

MX1_ON = True
MX1_IDLE_S = 30           # brief: idle this long while line 1 fights
MX1_FAR_M = 120.0         # brief: line 2 keeps off cavalry melees farther than this ...
MX1_NEED_RATIO = 1.0      # ... unless the own power there is below this times his (chosen)
MX1_REACH_M = 200.0       # chosen: line 1 fighters within this of the line 2 unit
MX1_BACK_M = 25.0         # chosen: the post this far behind the fighter, seen from its enemies
MX1_LOSS_S = 20           # loss window (seconds)
MX1_RUN_M = 60.0          # chosen: farther than this to the post: run
NAME = "Relief MX1 %s"
FOOT = ("melee_inf", "spear_inf", "pike_inf")
CAV = ("shock_cav", "melee_cav", "missile_cav", "chariot", "elephant")
IDLE_NAMES = ("Line 2", "others")
GUARD = "Spear guard SP3b"


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _err(tac, e):
    try:
        tac.log("MX1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _cav(tac, u):
    return tac.db.role_of(u) in CAV


def _power(tac, u):
    try:
        return float(tac.power(u))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def _side_m():
    try:
        return float(_mod("twai_genrescue2").SP3_SIDE_M)
    except Exception:  # noqa: BLE001
        return 300.0


def _field(tac):
    try:
        return _mod("twai_pikepin").field(tac)
    except Exception:  # noqa: BLE001
        return False


def guard_idle(tac, u, foes, own):
    """True when no enemy rider near u is a threat: each within SP3_SIDE_M is bound and farther than MX1_FAR_M."""
    for e in foes:
        if not _cav(tac, e) or _d(e, u) > _side_m():
            continue
        if tac.is_free_cav(e, own) or _d(e, u) <= MX1_FAR_M:
            return False
    return True


def idle_group(tac, u, g, foes, own):
    name = str((g or {}).get("name") or "")
    if name.startswith(IDLE_NAMES):
        return True
    return name.startswith(GUARD) and g.get("task") != "attack" and guard_idle(tac, u, foes, own)


def needed(tac, e, foes, own):
    """True when the own power in contact with e is below MX1_NEED_RATIO times his power around e."""
    mine = sum(_power(tac, a) for a in tac.contacts(e, own))
    his = sum(_power(tac, f) for f in tac.contacts(e, foes)) + (0.0 if e in tac.contacts(e, foes) else _power(tac, e))
    return mine < MX1_NEED_RATIO * max(1.0, his)


def flank_pool(tac, st, u, pool, kind):
    """Free flank hook (kind line2): drops far cavalry melees that do not need it. Never raises."""
    if not MX1_ON or kind != "line2" or not pool:
        return pool
    try:
        own, foes = tac.own(st), tac.foes(st)
        out = []
        for e in pool:
            mates = tac.contacts(e, own)
            cav_melee = _cav(tac, e) or (mates and all(_cav(tac, a) for a in mates))
            if cav_melee and _d(e, u) > MX1_FAR_M and not needed(tac, e, foes, own):
                _say(tac, ("far", u["id"], e["id"]), "MX1: %s (line 2) keeps off the cavalry melee at %s (%.0f m, "
                     "not needed there)" % (u["id"], e["id"], _d(e, u)))
                continue
            out.append(e)
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return pool


def _mem(tac):
    m = tac.__dict__.get("_mx1")
    if m is None:
        m = tac.__dict__["_mx1"] = {"idle": {}, "jobs": {}, "melee": {}, "said": set()}
    return m


def _say(tac, key, text):
    m = _mem(tac)
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def apply(tac, st, groups, foes):
    """Tactician.step hook after GE4/GE3. Changes groups in place. Never raises."""
    if not MX1_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _apply(tac, st, groups, foes):
    m = _mem(tac)
    if (not _field(tac) or tac.phase not in ("engage", "pursuit") or getattr(tac, "hopeless", False)):
        m["jobs"].clear()
        m["idle"].clear()
        return
    now = st.get("tick") or 0
    own = tac.own(st)
    roles = tac.roles or {}
    fighters = {}
    for a in own:
        if roles.get(a["id"]) == "line1" and not tac.is_general(a) and tac.contacts(a, foes):
            m["melee"].setdefault(a["id"], now)
            fighters[a["id"]] = a
        else:
            m["melee"].pop(a["id"], None)
    first = {}
    for g in groups:
        for x in g.get("units") or ():
            first.setdefault(x, g)
    served = set()
    for u in sorted(own, key=lambda a: a["id"]):
        uid = u["id"]
        if (roles.get(uid) != "line2" or tac.is_general(u) or tac.db.role_of(u) not in FOOT
                or tac.contacts(u, foes) or not idle_group(tac, u, first.get(uid), foes, own)):
            m["idle"].pop(uid, None)
            m["jobs"].pop(uid, None)
            continue
        t0 = m["idle"].setdefault(uid, now)
        if now - t0 < MX1_IDLE_S or not fighters:
            m["jobs"].pop(uid, None)
            continue
        near = [a for a in fighters.values() if _d(a, u) <= MX1_REACH_M and a["id"] not in served]
        if not near:
            m["jobs"].pop(uid, None)
            continue
        f = fighters.get(m["jobs"].get(uid))
        if f is None or f not in near:
            def hard(a):
                share = tac.losses(a["id"], now, MX1_LOSS_S) / float(max(1, a["men"]))
                return (share, now - m["melee"].get(a["id"], now), a["id"])
            f = max(near, key=hard)
            lost = tac.losses(f["id"], now, MX1_LOSS_S)
            es = tac.contacts(f, foes)
            tac.log("MX1: %s (line 2, idle %d s) moves behind %s as relief (lost %d men in %d s, %d s in melee, "
                    "against %s)" % (uid, now - t0, f["id"], lost, MX1_LOSS_S, now - m["melee"].get(f["id"], now),
                                     ", ".join(e["id"] for e in es) or "?"))
        m["jobs"][uid] = f["id"]
        served.add(f["id"])
        es = tac.contacts(f, foes)
        cx = sum(e["x"] for e in es) / len(es)
        cz = sum(e["z"] for e in es) / len(es)
        dx, dz = f["x"] - cx, f["z"] - cz
        n = math.hypot(dx, dz)
        if n < 1.0:
            fwd = tac.axes()[0]
            dx, dz, n = -fwd[0], -fwd[1], 1.0
        p = (f["x"] + dx / n * MX1_BACK_M, f["z"] + dz / n * MX1_BACK_M)
        g = first.get(uid)
        if g is not None:
            g["units"] = [x for x in g.get("units") or () if x != uid]
            if not g["units"]:
                groups.remove(g)
        groups.append({"name": NAME % uid, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
                       "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "face": [cx, cz],
                       "run": math.hypot(p[0] - u["x"], p[1] - u["z"]) > MX1_RUN_M})
        tac.notes[uid] = "MX1: relief behind %s" % f["id"]
