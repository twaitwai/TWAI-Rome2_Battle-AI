"""twai_linekeep.py - LC1 (owner 21.11.): a side job takes a line 1 unit only where and when it is effective.

Why: game test 20261121_142115 ("no lines any more, everything upside down"). The line spread grew from about 93 m (p90,
field battle 20261111_182324) to 145 to 153 m, 18 to 20 % of the line unit samples were away from the line. Side jobs
took line 1 units from far away: the MS1 escort, EL2 helpers, the free flank job, the general guard box (220 m), GE3
guards and pairs on cavalry. The pike unit A1.2 walked about 170 m sideways. Owner 21.11.: "a side job takes a unit by
how fast and where it is effective. Pikes 10 m from the general support him", but not from 170 m.

Late pass on the final field groups (twai_tactics hook right after SV1, before the ARB0 meter; order LC1, PKW1, CO1).
For every own line 1 unit (tac.roles "line1", foot) in a side job group (SIDE_JOBS: MS1 escort, EL2 help, free flank,
H2, H2b, F3, F3 pursuit, pairs, the general guard box, GE3 guards) two checks:
  (a) place: the unit stands within LC1_NEAR_M of the job's target or point (pikes: LC1_PIKE_NEAR_M);
  (b) effect: against cavalry, chariots or elephants only spears, hoplites and pikes are suited; against foot any foot.
A pair is the line's own fight: against foot it is left to the pairing (CO1 limits runs ahead of the line); against
cavalry it is a chase unless (a) and (b) hold; a refused pair is blocked and the unit keeps its previous foot pair
(tac.assign with its old pairing time, fix 21.11.). A halt job holds the unit where it stands (no place to check).
If (a) or (b) fails, the unit goes back into its pair in contact, the "Line 1" group, or a "Line 1 LC1 <uid>" slot
group on the line when that group is gone. Fix 21.11. (coordinator review): the job memory lets it go (tac.gen_guard,
tac.free_job with free_since, tac.mc_escort), so the job picks a nearer unit next tick; a refused general guard is
replaced at once by the box's own choice among the free units LC1 accepts, and never leaves the box empty (with no
other guard and no nearer unit it keeps the job: "LC1: A1.3 keeps the general guard on E1.3 (...)"). Never touched: units in melee (twai_noretreat.touching, enemies within CONTACT), exit groups,
Claude directives, plan tasks, GE1/GE2/GE4 jobs (they already pick the nearest foot), cavalry, the pursuit phase for
F3 pursuers. Log once per change: "LC1: A1.2 back into the line (EL2 help on E1.4 is 160 m away, pikes only within
15 m)". Field only (twai_pikepin.field), not in the deployment, not when hopeless. Never raises. Switch LC1_ON.
Shared helpers for PKW1 (twai_pikewall) and CO1 (twai_formation) live here too. No import of twai_tactics at load.

LC2 (owner 21.11., game test 20261121_202222: LC1 sent 30 units back after the fact): the side jobs ask the same rule
BEFORE they pick a unit (arbiter idea). may_side(tac, st, u, target, kind) is LC1's place and effect rule as a yes
or no; the candidate filters of the MS1 escort (twai_mcover, escort_ok), the EL2 helpers (twai_elshock.helpers), the
general guard box (twai_tactics.general_guard_groups, box_free) and the free flank job (twai_tactics.free_flank_groups)
drop a far or unsuited line 1 unit, so the next candidate is taken. LC1 stays as the safety net. Switch LC2_ON.

LC3 (22.11., follow-up of LC2): the two pickers LC2 left ask the rule before they take a line 1 unit. H2
(twai_front2: side walks, another enemy, unfaced fills) asks h2_ok, which is LC1's verdict on the very group H2 would
place this tick (group_ok). The pairing (twai_tactics.update_assign score) asks pair_ok: a pair is the line's own
fight, so against foot it is always allowed (line 1 always fights what is in front of it, LC1 never checks a foot
pair's place); against cavalry, chariots or elephants only as may_side allows (spears, hoplites and pikes within
LC1_NEAR_M). No fallback: LC1 has no keep rule for pairs and H2, a refused pick ends as LC1 would end it (the unit keeps
its pair or the line). Switch LC3_ON.
"""
import math
import sys

import twai_onefront as OF   # LF2: line 1 takes only enemies in its front sector (OF.LF2_ON)
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

LC1_ON = True             # owner 21.11.: new switches on
LC1_NEAR_M = 40.0         # a side job takes a line 1 unit only this close to its target or point
LC1_PIKE_NEAR_M = 15.0    # ... a pike unit only this close ("pikes 10 m from the general support him")
LC2_ON = True             # LC2 (owner 21.11.): the side jobs ask may_side before they pick a line 1 unit
LC3_ON = True             # LC3 (22.11.): H2 and the pairing ask LC1's rule before they take a line 1 unit
SIDE_JOBS = ("Escort of", "EL2 help", "Flank", "H2", "F3", "Pursuit", "Pair", "Guard general")
NOT_SIDE = ("GE1", "GE2", "GE4")   # twai_arbiter owners that keep their unit (GE1/GE2 pick the nearest foot, GE4 plan)
KEEP_CLS = ("exit", "directive", "task")   # twai_arbiter classes that are never touched
LINE_NAME = "Line 1"


# ---------------------------------------------------------------- shared helpers (PKW1 and CO1 use them too)
def T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def p_(u):
    return (float(u["x"]), float(u["z"]))


def d_(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def owner(g):
    """(owner, class) of a group by its name (twai_arbiter.owner_of)."""
    return _mod("twai_arbiter").owner_of((g or {}).get("name"))


def gate(tac, st):
    """True in the battle step of a field battle: no siege, not the deployment, not hopeless."""
    try:
        if st.get("phase") == "deploy" or getattr(tac, "hopeless", False):
            return False
        return bool(_mod("twai_pikepin").field(tac))
    except Exception:  # noqa
        return False


def melee(u, foes):
    """NR1's contact test: an enemy within CONTACT on the same level (or within CONTACT at all when NR1 fails)."""
    try:
        return bool(_mod("twai_noretreat").touching(u, foes))
    except Exception:  # noqa
        c = T().CONTACT
        return any(d_(p_(u), p_(e)) <= c for e in foes)


def width(u):
    w = _mod("twai_slotwidth").lk_width(u)   # WS1 (switch WS1_ON): the DP1 order width marked by Tactician.step
    if w:
        return w
    try:
        w = float(u.get("width") or 0.0)
    except (TypeError, ValueError):
        w = 0.0
    return w if w > 0 else _mod("twai_exec").DEFAULT_WIDTH


def is_cav_u(tac, u):
    return u.get("kind") == "cav" or T().is_cav(tac.db.role_of(u))


def mounted(tac, e):
    """Cavalry, chariots and elephants (only spear types are suited against them)."""
    try:
        return is_cav_u(tac, e) or tac.db.role_of(e) == "elephant"
    except Exception:  # noqa
        return False


def foot(tac, u):
    try:
        r = tac.db.role_of(u)
        return not is_cav_u(tac, u) and r not in ("artillery", "elephant", "ship") and u.get("kind") != "ship"
    except Exception:  # noqa
        return False


def is_pike(tac, u):
    try:
        return bool(_mod("twai_pikes").pike(tac.db, u.get("type")))
    except Exception:  # noqa
        return False


def spear_type(tac, u):
    """Spears, hoplites and pikes (twai_tactics.is_spear on the json, or a real pike by twai_pikes)."""
    try:
        return bool(T().is_spear(tac.db.get(u["type"]) or {}, tac.db.role_of(u))) or is_pike(tac, u)
    except Exception:  # noqa
        return False


def group_of(groups):
    """uid -> group (first group that holds it)."""
    out = {}
    for g in groups:
        for uid in g.get("units") or []:
            out.setdefault(uid, g)
    return out


def take_out(groups, uid):
    """uid out of every group (positions too); a group left without units is dropped. In place."""
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if uid not in (g.get("units") or []):
            continue
        ng = dict(g, units=[x for x in g["units"] if x != uid])
        if g.get("positions"):
            ng["positions"] = [q for q in g["positions"] if q.get("unit") != uid]
        if ng["units"]:
            groups[i] = ng
        else:
            del groups[i]


def put(groups, uid, g, at=None):
    """uid out of its group and into g (appended to groups when g is new; at: insert index for a new g)."""
    take_out(groups, uid)
    if uid not in g.setdefault("units", []):
        g["units"].append(uid)
    if not any(x is g for x in groups):
        if at is None or at > len(groups):
            groups.append(g)
        else:
            groups.insert(at, g)
    return g


def find(groups, name):
    return next((g for g in groups if g.get("name") == name), None)


def axes(tac):
    try:
        return tac.axes()
    except Exception:  # noqa
        return (0.0, 1.0), (1.0, 0.0)


def say(tac, mem, uid, key, text):
    """Log text once per change of key for uid."""
    if mem.get(uid) == key:
        return False
    mem[uid] = key
    try:
        tac.log(text)
    except Exception:  # noqa
        pass
    return True


def memory(tac, attr):
    m = tac.__dict__.get(attr)
    if m is None:
        m = tac.__dict__[attr] = {}
    return m


def err(tac, tag, e):
    try:
        tac.log("%s error: %s: %s" % (tag, type(e).__name__, e))
    except Exception:  # noqa
        pass


def note(tac, uid, text):
    tac.__dict__.setdefault("notes", {})[uid] = text


def slots(g, st):
    """The executor's slots of a move group (twai_exec.compute_slots on a normalized copy), {} on an error."""
    try:
        X = _mod("twai_exec")
        units = [u for u in g.get("units") or [] if u in (st.get("by_id") or {})]
        if not units:
            return {}
        n = {"units": units, "shape": g.get("shape") or "line", "to": g.get("to"), "face": g.get("face"),
             "gap": float(g.get("gap") or X.DEFAULT_GAP), "order": g.get("order"), "positions": g.get("positions") or []}
        if n["shape"] != "free" and not (isinstance(n["to"], (list, tuple)) and len(n["to"]) == 2):
            return {}
        return X.compute_slots(n, st)
    except Exception:  # noqa
        return {}


def held(tac, st, uid):
    """A unit held on purpose (CO1 or PKW1 wait, the pike wall) is not idle and its pairing is not unreachable:
    the idle clock (tac.idle_since) and the no-progress clock of its pairing (tac.pair_track) start again."""
    try:
        tac.idle_since.pop(uid, None)
        cur = (getattr(tac, "assign", None) or {}).get(uid)
        tr = (getattr(tac, "pair_track", None) or {}).get(uid)
        by = st.get("by_id") or {}
        if cur and tr and tr[0] == cur[0] and cur[0] in by and uid in by:
            tac.pair_track[uid] = (cur[0], st.get("tick") or 0, d_(p_(by[uid]), p_(by[cur[0]])))
    except Exception:  # noqa
        pass


def grid(p):
    """The point as the tactician's rounding loop leaves it (5 m grid)."""
    return (round(p[0] / 5.0) * 5.0, round(p[1] / 5.0) * 5.0)


# ---------------------------------------------------------------- LC1
def _side(g):
    """True for a side job group LC1 checks."""
    name = str(g.get("name") or "")
    if not name.startswith(SIDE_JOBS):
        return False
    own, cls = owner(g)
    return own not in NOT_SIDE and cls not in KEEP_CLS


def _job_point(g, uid, st):
    """(point, target unit or None) of the job: the attack target, the unit's move point, or None for a halt."""
    by = st.get("by_id") or {}
    task = g.get("task")
    if task == "attack":
        t = by.get(g.get("target") or "")
        return (p_(t), t) if t else (None, None)
    if task == "move":
        pt = next(((float(q["x"]), float(q["z"])) for q in g.get("positions") or [] if q.get("unit") == uid), None)
        if pt is None and g.get("to"):
            pt = (float(g["to"][0]), float(g["to"][1]))
        face = g.get("face")
        threat = None
        if face:
            fe = [e for e in VI.units(None, st) if e.get("side") == "E" and (e.get("men") or 0) > 0]
            near = [e for e in fe if d_(p_(e), (float(face[0]), float(face[1]))) <= 10.0]
            threat = min(near, key=lambda e: d_(p_(e), (float(face[0]), float(face[1])))) if near else None
        return pt, threat
    return None, None


def _job_text(g):
    name = str(g.get("name") or "")
    for pre in SIDE_JOBS:
        if name.startswith(pre):
            return {"Escort of": "MS1 escort", "EL2 help": "EL2 help", "Flank": "flank job", "H2": name.split(" ")[0],
                    "F3": "F3 job", "Pursuit": "F3 pursuit", "Pair": "pair",
                    "Guard general": "GE3 guard" if owner(g)[0] == "GE3" else "general guard"}[pre]
    return name


def verdict(tac, st, u, g):
    """None when the side job may keep u, else the reason text (place or effect)."""
    point, tgt = _job_point(g, u["id"], st)
    pike = is_pike(tac, u)
    near = LC1_PIKE_NEAR_M if pike else LC1_NEAR_M
    pair = str(g.get("name") or "").startswith("Pair")
    on = (" on %s" % tgt["id"]) if tgt else ""
    lf2 = OF.off_front(tac, st, u, tgt) if OF.LF2_ON and not str(g.get("name") or "").startswith("Guard general") else None
    if lf2:   # LF2: a target outside the front sector is for line 2 or the reserve
        return "%s%s: %s" % (_job_text(g), on, lf2)
    if tgt is not None and mounted(tac, tgt) and not spear_type(tac, u):
        return "%s%s: only spears, hoplites and pikes are suited against cavalry" % (_job_text(g), on)
    if point is None or (pair and not (tgt is not None and mounted(tac, tgt))):
        return None   # a halt holds where it stands; a pair against foot is the line's own fight
    dm = d_(p_(u), point)
    if dm > near:
        return "%s%s is %d m away, %s only within %d m" % (_job_text(g), on, round(dm), "pikes" if pike else "line 1",
                                                          near)
    return None


def _pair(tac, st, uid, foes):
    """In contact the line 1 group of a unit is its pair: "Pair <uid>" on its live pairing, when LC1 lets it fight
    that enemy (place and effect as for a pair). None otherwise."""
    if getattr(tac, "phase", None) not in ("engage", "pursuit"):
        return None
    cur = (getattr(tac, "assign", None) or {}).get(uid)
    if not cur or cur[0] not in {e["id"] for e in foes}:
        return None
    g = {"name": "Pair %s" % uid, "units": [], "task": "attack", "target": cur[0], "on_target_lost": "nearest",
         "run": True}
    return g if verdict(tac, st, st["by_id"][uid], g) is None else None


def _home(tac, st, groups, uid, fwd, lat, foes=()):
    """The group a returned unit goes into: its pair in contact, "Line 1", else a new "Line 1 LC1 <uid>" slot group on
    the line."""
    g = _pair(tac, st, uid, foes)
    if g is not None:
        return g
    g = find(groups, LINE_NAME)
    if g is not None and g.get("task") == "move":
        return g
    a = tuple(getattr(tac, "anchor", None) or (0.0, 0.0))
    u = st["by_id"][uid]
    line = [st["by_id"][x] for x in group_of(groups) if x in st["by_id"] and x != uid
            and (tac.roles or {}).get(x) == "line1"]
    off = dot((u["x"] - a[0], u["z"] - a[1]), lat)
    if line:
        lo = min(dot((v["x"] - a[0], v["z"] - a[1]), lat) for v in line)
        hi = max(dot((v["x"] - a[0], v["z"] - a[1]), lat) for v in line)
        off = min(max(off, lo - width(u)), hi + width(u))
    to = (a[0] + lat[0] * off, a[1] + lat[1] * off)
    engaged = getattr(tac, "phase", None) in ("engage", "pursuit")
    g = {"name": "Line 1 LC1 %s" % uid, "units": [], "task": "move", "to": [to[0], to[1]], "shape": "line",
         "face": [to[0] + fwd[0] * 300.0, to[1] + fwd[1] * 300.0], "run": False}
    if engaged:
        g["engage_within_m"] = 40.0
    return g


def _block_pair(tac, st, uid, eid):
    """A pair LC1 refuses is blocked like an unreachable one (tactics PAIR_BLOCK_S): the pairing picks another enemy."""
    try:
        tac.block[(uid, eid)] = (st.get("tick") or 0) + T().PAIR_BLOCK_S
        if (tac.assign.get(uid) or (None,))[0] == eid:
            tac.assign.pop(uid, None)
    except Exception:  # noqa
        pass


def _remember_foot(tac, st, mem, foes):
    """Fix 21.11. (coordinator review): the last pair of each line 1 unit against a live foot enemy, with its pairing
    time (tac.assign), after LC1's changes of this tick."""
    try:
        live = {e["id"]: e for e in foes}
        foot_pair = mem.setdefault("foot", {})
        for uid, cur in list((getattr(tac, "assign", None) or {}).items()):
            e = live.get(cur[0])
            if e is not None and (tac.roles or {}).get(uid) == "line1" and not mounted(tac, e):
                foot_pair[uid] = (cur[0], cur[1])
        for uid in [k for k, v in foot_pair.items() if v[0] not in live]:
            foot_pair.pop(uid, None)
    except Exception:  # noqa
        pass


def _refuse_pair(tac, st, mem, uid, eid, foes):
    """A refused pair (on cavalry) is blocked (PAIR_BLOCK_S). The unit keeps its previous foot pair when it had one that
    still fights (tac.assign gets it back with its old pairing time, so the pairing holds it by its own rule); only
    without one the pairing chooses anew."""
    prev = (mem.get("foot") or {}).get(uid)
    live = {e["id"] for e in foes}
    if _mod("twai_pairfront").owns(tac):
        prev = None   # PR1 (fix 21.11.): the frontal pairing picks the next pair itself (by distance or straight ahead)
    if prev and prev[0] != eid and prev[0] in live:
        try:
            tac.block[(uid, eid)] = (st.get("tick") or 0) + T().PAIR_BLOCK_S
            tac.assign[uid] = (prev[0], prev[1])
            return prev[0]
        except Exception:  # noqa
            pass
    _block_pair(tac, st, uid, eid)
    return None


def _forget(tac, st, uid, g):
    """Fix 21.11. (coordinator review): the job memory that picked uid lets it go, so the job can pick a nearer unit next
    tick: the general guard box (tac.gen_guard), the free flank job (tac.free_job; its idle clock tac.free_since starts
    again), the MS1 escort (tac.mc_escort)."""
    try:
        name = str(g.get("name") or "")
        if owner(g)[0] == "guard":
            (getattr(tac, "gen_guard", None) or {}).pop(uid, None)
        elif name.startswith("Flank"):
            (getattr(tac, "free_job", None) or {}).pop(uid, None)
            if isinstance(getattr(tac, "free_since", None), dict):
                tac.free_since[uid] = st.get("tick") or 0
        elif name.startswith("Escort of"):
            esc = tac.__dict__.get("mc_escort") or {}
            for k in [k for k, v in esc.items() if v == uid]:
                esc.pop(k, None)
    except Exception:  # noqa
        pass


def _box_rank(tac, a, gen):
    """The general guard box's own order: spears and pikes, heavy foot, cavalry, the rest; then the nearest."""
    Tm = T()
    r = tac.db.role_of(a)
    d = tac.db.get(a["type"]) or {}
    heavy = not Tm.is_cav(r) and not Tm.is_missile(r) and Tm.UnitDB.armour_ref(d) >= 40
    return (0 if spear_type(tac, a) else 1 if heavy else 2 if Tm.is_cav(r) else 3, d_(p_(a), p_(gen)))


def _box_replace(tac, st, groups, foes, uid, g):
    """A nearer unit for the general guard box job of uid (same target), chosen as the box chooses among free units that
    LC1 lets take it (line 1 units within the place and effect rule). It gets "Guard general <id>" and tac.gen_guard.
    Returns its id or None."""
    try:
        Tm = T()
        by = st.get("by_id") or {}
        tgt = by.get(g.get("target") or "")
        gen = next((a for a in tac.own(st) if tac.is_general(a)), None)
        if tgt is None or gen is None:
            return None
        gof = group_of(groups)
        cands = []
        for a in tac.own(st):
            ga = gof.get(a["id"])
            if a["id"] in (uid, gen["id"]) or tac.is_general(a) or tac.eff_role(a) == "artillery" or melee(a, foes):
                continue
            if ga is not None and (owner(ga)[1] != "role" or ga.get("task") not in ("move", "halt")
                                   or str(ga.get("name") or "").startswith("Pair")):
                continue
            if d_(p_(a), p_(gen)) >= Tm.GENERAL_BOX_M:
                continue
            job = {"name": "Guard general %s" % a["id"], "task": "attack", "target": tgt["id"]}
            if (tac.roles or {}).get(a["id"]) == "line1" and verdict(tac, st, a, job) is not None:
                continue
            cands.append(a)
        if not cands:
            return None
        best = min(cands, key=lambda a: _box_rank(tac, a, gen))
        put(groups, best["id"], {"name": "Guard general %s" % best["id"], "units": [], "task": "attack",
                                 "target": tgt["id"], "run": True, "on_target_lost": "nearest"})
        guard = getattr(tac, "gen_guard", None)
        if isinstance(guard, dict):
            guard[best["id"]] = tgt["id"]
        else:
            tac.gen_guard = {best["id"]: tgt["id"]}
        note(tac, best["id"], "guards the general: attacks %s (LC1: nearer than %s)" % (tgt["id"], uid))
        return best["id"]
    except Exception:  # noqa
        return None


def apply(tac, st, groups, foes):
    """One call per tick on the final field groups (late pass, first of LC1, PKW1, CO1). Never raises."""
    if not LC1_ON:
        return
    try:
        if not gate(tac, st):
            return
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        err(tac, "LC1", e)


def _apply(tac, st, groups, foes):
    mem = memory(tac, "_lc1")
    said = mem.setdefault("said", {})
    fwd, lat = axes(tac)
    by = st.get("by_id") or {}
    gof = group_of(groups)
    pursuit = getattr(tac, "phase", None) == "pursuit"
    roles = tac.roles or {}
    seen = set()
    for uid in sorted(gof):
        u = by.get(uid)
        g = gof[uid]
        if u is None or roles.get(uid) != "line1" or u.get("side") != "A" or not tac.alive(u) or not foot(tac, u):
            continue
        if not _side(g) or (pursuit and str(g.get("name")).startswith("Pursuit")) or melee(u, foes):
            continue
        why = verdict(tac, st, u, g)
        if why is None:
            continue
        seen.add(uid)
        box = owner(g)[0] == "guard"
        rep = _box_replace(tac, st, groups, foes, uid, g) if box else None
        if box and rep is None and not any(str(x.get("name") or "").startswith("Guard general") and x.get("units")
                                           and uid not in x["units"] for x in groups):
            say(tac, said, uid, ("keep", g.get("name"), g.get("target")), "LC1: %s keeps the general guard on %s "
                "(%s; no nearer unit, the box would be empty)" % (uid, g.get("target"), why))
            continue
        if str(g.get("name")).startswith("Pair") and g.get("target"):
            _refuse_pair(tac, st, mem, uid, g["target"], foes)
        _forget(tac, st, uid, g)
        put(groups, uid, _home(tac, st, groups, uid, fwd, lat, foes))
        note(tac, uid, "LC1: back into the line")
        say(tac, said, uid, (g.get("name"), g.get("target")), "LC1: %s back into the line (%s)%s" % (
            uid, why, (", %s takes the general guard" % rep) if rep else ""))
    for uid in [k for k in said if k not in seen]:
        said.pop(uid, None)   # the next return of this unit is logged again
    _remember_foot(tac, st, mem, foes)


# ---------------------------------------------------------------- LC2
def _target(st, target):
    """(point, unit or None) of a job target: a unit, a unit id or an (x, z) point."""
    if isinstance(target, dict):
        return p_(target), target
    if isinstance(target, str):
        t = (st.get("by_id") or {}).get(target)
        return (p_(t), t) if t else (None, None)
    if isinstance(target, (list, tuple)) and len(target) == 2:
        return (float(target[0]), float(target[1])), None
    return None, None


def may_side(tac, st, u, target, kind=None, lf2=True):
    """LC2: may a side job take u for target? LC1's rule before the pick: a line 1 foot unit only within LC1_NEAR_M of
    the target or point (pikes LC1_PIKE_NEAR_M) and, against cavalry, chariots or elephants, only spears, hoplites and
    pikes. Any other unit, a unit in melee (LC1 never touches it) and every step outside the field battle (siege,
    deployment, hopeless) give True. target: the job's target unit (or its id) or point; kind "cav" for a job against
    cavalry (None: from the target unit). Never raises: True on an error (the old filter)."""
    try:
        if (tac.roles or {}).get(u["id"]) != "line1" or u.get("side") != "A" or not foot(tac, u) or not gate(tac, st):
            return True
        point, tgt = _target(st, target)
        cav = (kind == "cav") if kind is not None else (tgt is not None and mounted(tac, tgt))
        ok = not (cav and not spear_type(tac, u))
        if ok and point is not None:
            ok = d_(p_(u), point) <= (LC1_PIKE_NEAR_M if is_pike(tac, u) else LC1_NEAR_M)
        ok = ok and not (lf2 and OF.LF2_ON and tgt is not None and OF.off_front(tac, st, u, tgt))   # LF2: front only
        return ok or melee(u, tac.foes(st))
    except Exception:  # noqa
        return True


def escort_ok(tac, st, a, sp, threat, front):
    """LC2 for the MS1 escort: may_side for the escort point (front m from the firing place sp towards the threat, as
    twai_mcover places it) against the threat. True on an error."""
    try:
        dn = d_(p_(threat), sp)
        k = front / dn if dn > 1.0 else 0.0
        ep = (sp[0] + (threat["x"] - sp[0]) * k, sp[1] + (threat["z"] - sp[1]) * k)
        return may_side(tac, st, a, ep, "cav" if mounted(tac, threat) else "foot")
    except Exception:  # noqa
        return True


def box_free(tac, st, free, threats):
    """LC2 for the general guard box: the free units it may use. A line 1 unit that guards already (tac.gen_guard) stays
    while may_side holds for its own target; a new one only when may_side holds for every threat (the box hands out the
    threats by balance, not by distance). The box is never empty because of LC2 (LC1's rule, review 22.11.): when the
    filter leaves no unit, the last resort is the best refused one, suited against mounted threats first, then by the
    box's own order (_box_rank: spears and pikes, heavy foot, cavalry, the rest, then the nearest to the general); LC1
    keeps it ("keeps the general guard"). The old list on an error."""
    try:
        guard = getattr(tac, "gen_guard", None) or {}
        by = st.get("by_id") or {}
        out = []
        for a in free:
            mine = by.get(guard.get(a["id"]) or "")
            if (may_side(tac, st, a, mine, lf2=False) if mine is not None and mine in threats   # LF2: not the box
                    else all(may_side(tac, st, a, e, lf2=False) for e in threats)):
                out.append(a)
        if free and not out:
            gen = next((a for a in tac.own(st) if tac.is_general(a)), None)
            cav = any(mounted(tac, e) for e in threats)
            out = [min(free, key=lambda a: ((1 if cav and not spear_type(tac, a) else 0,) + _box_rank(tac, a, gen))
                       if gen is not None else (1 if cav and not spear_type(tac, a) else 0,))]
        return out
    except Exception:  # noqa
        return free


# ---------------------------------------------------------------- LC3
def group_ok(tac, st, u, g):
    """LC3: would LC1 let u keep group g? LC1's verdict before the group is placed, with may_side's skips (any unit but
    line 1 foot, a unit in melee, a group LC1 does not check, every step outside the field battle give True). Never
    raises: True on an error (the old pick)."""
    try:
        if (tac.roles or {}).get(u["id"]) != "line1" or u.get("side") != "A" or not foot(tac, u) or not gate(tac, st):
            return True
        if not _side(g) or verdict(tac, st, u, g) is None:
            return True
        return melee(u, tac.foes(st))
    except Exception:  # noqa
        return True


def h2_ok(c, u, e, side=None, job=None):
    """LC3 for H2 (twai_front2 context c): may H2 send u against enemy e (from its side point for a side job)? group_ok
    on the group H2 would place this tick (twai_front2._side_group on a copy of the job: the walk to the side point
    while it is not reached, else the attack). True on an error."""
    try:
        F2 = _mod("twai_front2")
        j = dict(job or {"t0": c.now}, side=side)
        return group_ok(c.tac, c.st, u, F2._side_group(c, u, e, j))
    except Exception:  # noqa
        return True


def pair_ok(tac, st, u, e):
    """LC3 for the pairing: may u be paired with enemy e? Against foot always (the line's own fight: line 1 fights what
    is in front of it); against cavalry, chariots or elephants only as may_side allows (spears, hoplites and pikes
    within LC1_NEAR_M, pikes LC1_PIKE_NEAR_M; a unit in melee always). True on an error."""
    try:
        if OF.LF2_ON and OF.off_front(tac, st, u, e):   # LF2: a pair only in the front sector
            return False
        return not mounted(tac, e) or may_side(tac, st, u, e, "cav")
    except Exception:  # noqa
        return True


def h2_undo(c, i, u, old):
    """LC3 for H2b's slot beside the holder (twai_front2b.beside, called by twai_front2._spread): when LC1 would refuse
    the group it placed at c.groups[i], the old group comes back, u leaves the side occupancy it took there and the
    beside job is forgotten. True when undone. Never raises (False on an error: the group stays)."""
    try:
        if group_ok(c.tac, c.st, u, c.groups[i]):
            return False
        c.groups[i] = old
        for eid in list(c.occ):   # an emptied enemy counts as unfaced again (c.faced)
            sides = c.occ[eid]
            for side in list(sides):
                sides[side] = [x for x in sides[side] if x != u["id"]]
                if not sides[side]:
                    del sides[side]
            if not sides:
                del c.occ[eid]
        (c.tac.__dict__.get("_h2b") or {}).get("beside", {}).pop(u["id"], None)
        return True
    except Exception:  # noqa
        return False
