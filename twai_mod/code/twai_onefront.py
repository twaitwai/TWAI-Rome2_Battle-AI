"""twai_onefront.py - LF2 (owner rule 2026-11-25, game test 20261125_203230): one front for line 1, flank and rear
threats go to line 2 and the reserve.

Why: units stood criss-cross while fighting and looked in all directions ("FC1: Line 1 faces E1.1 (local)": the whole
line 1 turned to one enemy rider; "FC1: Line 2 faces E1.3, E1.2, E1.4, E1.1 (local)": a mean of all directions; FLD7
switched its overlap wing every few seconds). Owner: line 1 faces the enemies in front of it and fights only them.
Enemies from a flank or the rear (riders too) are taken by line 2 or the reserve; those may turn any way, even with
their back to the own army. Without line 2 and reserve, or when a unit is hit from the side or rear, it turns as needed.

1. Line 1 front. FC1's engage facing of "Line 1*" groups (twai_frontface.group_face) uses only his foot in the front
   sector (LF2_FRONT_DEG of the line facing, tac.axes(); foot it faced last tick up to LF2_KEEP_DEG), else the threat
   point when it is foot in that sector, else its own last facing inside the sector, else the line facing. Line 2
   and reserve groups face their nearest flank or rear threat; without one FC1 decides as before. Line 1 side jobs and pairs (twai_linekeep verdict, may_side, pair_ok) take only targets in the
   front sector of the unit or of a line 1 unit in melee with that target. Free: a unit in melee (hit), no line 2 and
   no reserve left, the pursuit phase, the general guard.
2. Flank and rear threats: his units beyond our line 1 ends or behind its front, near our line. Taken already: a
   "Reserve against" target (the reserve rule), riders near an SP3b spear guard, units near an FLD7 overlap or wrap,
   a target of an own unit outside line 1 (pairing), one in melee with a unit outside line 1. Each other threat gets
   the nearest free line 2 or reserve foot unit (plain spears first against riders), group "LF2 cover <uid>" with its
   own face to that threat: an attack on foot, a stand facing a rider (no chase; SW1 takes the charge for spears).
3. FLD7 hysteresis: once a wing is chosen (the wrapped wing first), the other wing gets no second wrap while the kept
   wing is wrapped; FLD7's overlap plans stay. The choice moves to the other wing only after it is clearly better
   (LF2_SIDE_MARGIN_M) for LF2_SIDE_HOLD_S, or when his line moved or changed its width by LF2_LINE_MOVE_M.
4. Log, with every battle state line: "LF2: line 1 facing spread 12 deg, rear threats taken by A1.8 (E1.3)".
Switch LF2_ON. Never raises (one "LF2 error" line). Field battle only. No import of twai_tactics.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

LF2_ON = True              # owner 17.11.: new switches on
LF2_FRONT_DEG = 60.0       # line 1 front sector: this far either side of the line facing (brief "about +-60 deg")
LF2_KEEP_DEG = 80.0        # ... a pair it already holds (tac.assign) stays up to this angle (no flicker, guessed)
LF2_SIDE_M = 20.0          # his unit this far beyond our line 1 end (lateral) is a flank threat (reserve rule: 20 m)
LF2_AHEAD_M = 60.0         # ... when at most this far ahead of the line 1 front (reserve rule: 60 m)
LF2_BEHIND_M = 10.0        # his unit this far behind our line 1 front is a rear threat (reserve rule: 10 m)
LF2_NEAR_M = 250.0         # a threat counts only this close to a line 1 unit (guessed)
LF2_REACH_M = 300.0        # a line 2 or reserve unit takes a threat at most this far away (guessed)
LF2_TAKEN_M = 80.0         # a rider this close to an SP3b guard or FLD7 unit is taken by it (guessed)
LF2_COVER_M = 30.0         # a stand against a rider: this far from the line 1 unit nearest to it, towards it (guessed)
LF2_KEEP_S = 5             # a cover job stays this long after its threat stopped being one (no churn, guessed)
LF2_SIDE_MARGIN_M = 20.0   # FLD7: the other wing is clearly better when it needs this much less to pass his end
LF2_SIDE_HOLD_S = 15       # ... for this long (brief)
LF2_LINE_MOVE_M = 60.0     # ... or his line centre or width changed this much since the choice (guessed)
LF2A_ON = True             # LF2 fix 15.12.: the units of a CMD1 arrival (board["arrival"]) are flank or rear threats too, up to LF2A_NEAR_M
LF2A_NEAR_M = 400.0        # twai_cmdarrive.ARRIVE_NEAR_M: an arrival counts as a threat this close to line 1 (LF2_NEAR_M 250 for a lone unit)
LF2_FACE_M = 300.0         # face points this far out (survive the 5 m rounding of Tactician.step)
SRC = "LF2"
COVER = "LF2 cover %s"
PHASES = ("hold", "advance", "engage")
FROM_CLASSES = ("role", "calm", "other")
NOT_FROM = ("hammer", "general", "missiles", "artillery")
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "special")


from twai_unitq import mod_get as _mod


from twai_unitq import xz_float as _p


from twai_unitq import dist_pt as _d


from twai_unitq import dot2 as _dot
from twai_unitq import err_mem as _err_mem   # P2b B err
from twai_unitq import mem_get as _mem_get   # P2b B mem


def _deg(f, v):
    """Unsigned angle between direction f and vector v in degrees (0 for a zero vector)."""
    n = math.hypot(v[0], v[1]) * math.hypot(f[0], f[1])
    if n < 1e-9:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, _dot(f, v) / n))))


def _mem(tac):
    return _mem_get(tac, "_lf2", lambda: {})


def _err(tac, e):
    _err_mem(tac, _mem(tac), "LF2 error: %s: %s", e)


from twai_unitq import alive_tac as _alive


def _roles(tac):
    return getattr(tac, "roles", None) or {}


from twai_unitq import axes as _fwd


# ---------------------------------------------------------------- shared tick facts
def backed(tac, st):
    """True when an own alive, not routing foot unit of line 2 or the reserve is left (then line 1 keeps one front)."""
    LK = _mod("twai_linekeep")
    roles = _roles(tac)
    for u in st.get("units") or ():
        if (u.get("side") == "A" and roles.get(u["id"]) in ("line2", "reserve") and not u.get("routing")
                and _alive(tac, u) and LK.foot(tac, u)):
            return True
    return False


def line1(tac, st):
    """Own alive, not routing line 1 units."""
    roles = _roles(tac)
    return [u for u in st.get("units") or () if u.get("side") == "A" and roles.get(u["id"]) == "line1"
            and not u.get("routing") and _alive(tac, u)]


def frame(tac, st):
    """Our line 1 frame: {"c": centre, "half": half width (to the outer edges), "front": ahead of its foremost unit,
    "back": ahead of its rearmost unit, "fwd", "lat", "pts"}; None without line 1."""
    l1 = line1(tac, st)
    if not l1:
        return None
    LK = _mod("twai_linekeep")
    fwd, lat = _fwd(tac)
    c = (sum(_p(u)[0] for u in l1) / len(l1), sum(_p(u)[1] for u in l1) / len(l1))
    half = max(abs(_dot((_p(u)[0] - c[0], _p(u)[1] - c[1]), lat)) + LK.width(u) / 2.0 for u in l1)
    ahead = [_dot((_p(u)[0] - c[0], _p(u)[1] - c[1]), fwd) for u in l1]
    return {"c": c, "half": half, "front": max(ahead), "back": min(ahead), "fwd": fwd, "lat": lat,
            "pts": [_p(u) for u in l1]}


def threat_kind(fr, p, near=None):
    """"rear", "flank" or None (front) of a point in our line 1 frame (only near our line: LF2_NEAR_M, an arrival unit
    LF2A_NEAR_M)."""
    if fr is None or not fr["pts"] or min(_d(p, q) for q in fr["pts"]) > (LF2_NEAR_M if near is None else near):
        return None
    v = (p[0] - fr["c"][0], p[1] - fr["c"][1])
    ahead, side = _dot(v, fr["fwd"]), abs(_dot(v, fr["lat"]))
    if ahead < fr["back"] - LF2_BEHIND_M and side <= fr["half"] + LF2_SIDE_M:
        return "rear"
    if side > fr["half"] + LF2_SIDE_M and ahead < fr["front"] + LF2_AHEAD_M:
        return "flank" if ahead >= fr["back"] - LF2_BEHIND_M else "rear"
    return None


def note(tac, st, m):
    """FC1 hook (twai_frontface._update): this tick's facts for group_point in m (FC1's memory)."""
    if not LF2_ON:
        return
    try:
        m["lf2_backed"] = backed(tac, st)
        m["lf2_frame"] = frame(tac, st)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        m["lf2_backed"], m["lf2_frame"] = True, None


# ---------------------------------------------------------------- 1. line 1 front: FC1 group facing
def group_point(tac, name, c, near, m):
    """FC1 hook in _group_face: (point, his entries for the log, why) for a Line 1, Line 2 or Reserve group in engage,
    or None for FC1's own choice. m is FC1's memory: "his" [(id, pos, power)], "kind" {id: kind}, "tp" (point, kind,
    ids), the LF2 facts of this tick. Never raises (None)."""
    if not LF2_ON:
        return None
    try:
        return _group_point(tac, name, c, near, m)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def _group_point(tac, name, c, near, m):
    fwd = _fwd(tac)[0]
    plan = (c[0] + fwd[0] * LF2_FACE_M, c[1] + fwd[1] * LF2_FACE_M)
    kinds = m.get("kind") or {}
    if str(name).startswith("Line 1"):
        if not m.get("lf2_backed", True):
            return None   # no line 2 and no reserve: line 1 turns as FC1 says
        kept = m.setdefault("lf2_front", {})
        was = kept.get(name) or ()   # his foot this group faced last tick keeps its place up to LF2_KEEP_DEG
        front = [h for h in near if kinds.get(h[0]) == "foot" and _deg(fwd, (h[1][0] - c[0], h[1][1] - c[1]))
                 <= (LF2_KEEP_DEG if h[0] in was else LF2_FRONT_DEG)]
        kept[name] = [h[0] for h in front]
        if front:
            tw = sum(h[2] for h in front)
            if tw > 0:
                pt = (sum(h[1][0] * h[2] for h in front) / tw, sum(h[1][1] * h[2] for h in front) / tw)
            else:
                pt = (sum(h[1][0] for h in front) / len(front), sum(h[1][1] for h in front) / len(front))
            return pt, front, "front foot"
        tp = m.get("tp")
        if tp and tp[1] == "foot" and _deg(fwd, (tp[0][0] - c[0], tp[0][1] - c[1])) <= LF2_FRONT_DEG:
            return tp[0], [], "threat point"
        g = (m.get("g") or {}).get(name)   # no foot in front: the group keeps its facing while inside the sector
        if g is not None and _deg(fwd, g) <= LF2_FRONT_DEG:
            return (c[0] + g[0] * LF2_FACE_M, c[1] + g[1] * LF2_FACE_M), [], "kept facing"
        return plan, [], "line facing"
    fr = m.get("lf2_frame")
    threats = [h for h in near if threat_kind(fr, h[1])]
    if threats:
        h = min(threats, key=lambda x: (_d(x[1], c), x[0]))
        return h[1], [h], "%s threat" % threat_kind(fr, h[1])
    return None   # only enemies in front of line 1 (or none near): FC1's own facing, as today


# ---------------------------------------------------------------- 1. line 1 front: side jobs and pairs
def _target(st, e):
    if isinstance(e, dict):
        return e
    if isinstance(e, str):
        return (st.get("by_id") or {}).get(e)
    return None


def in_front(tac, st, u, e, fwd=None):
    """e lies in the front sector of u (LF2_KEEP_DEG for its held pair), or of a line 1 unit in melee with e (the
    line's own fight)."""
    fwd = fwd or _fwd(tac)[0]
    pe = _p(e)
    held = ((getattr(tac, "assign", None) or {}).get(u["id"]) or (None,))[0] == e["id"]
    if _deg(fwd, (pe[0] - _p(u)[0], pe[1] - _p(u)[1])) <= (LF2_KEEP_DEG if held else LF2_FRONT_DEG):
        return True
    LK = _mod("twai_linekeep")
    for v in line1(tac, st):
        if v["id"] != u["id"] and LK.melee(v, [e]) and _deg(fwd, (pe[0] - v["x"], pe[1] - v["z"])) <= LF2_FRONT_DEG:
            return True
    return False


def off_front(tac, st, u, e):
    """LF2 for twai_linekeep: None when line 1 unit u may take target e (a unit or its id), else the reason. Any other
    unit, a target without position, a unit in melee (hit from any side), no line 2 and no reserve, the pursuit phase
    and every step outside the field battle give None. Never raises (None)."""
    if not LF2_ON:
        return None
    try:
        e = _target(st, e)
        LK = _mod("twai_linekeep")
        if (e is None or _roles(tac).get(u.get("id")) != "line1" or u.get("side") != "A" or not LK.foot(tac, u)
                or getattr(tac, "phase", None) == "pursuit" or not LK.gate(tac, st)):
            return None
        if in_front(tac, st, u, e) or LK.melee(u, tac.foes(st)) or not backed(tac, st):
            return None
        fwd = _fwd(tac)[0]
        a = _deg(fwd, (e["x"] - u["x"], e["z"] - u["z"]))
        return "LF2: %s is %d deg off the line facing, line 2 or the reserve takes it" % (e["id"], round(a))
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None


# ---------------------------------------------------------------- 2. flank and rear threats to line 2 / reserve
def _plain(tac, u):
    try:
        return bool(_mod("twai_genrescue2").plain(tac, u))
    except Exception:  # noqa: BLE001
        return False


def _ok_unit(tac, st, u, gof, now, c):
    """A free line 2 or reserve foot unit LF2 may take (FLD7's rules: no guard, block, missile, pike or phalanx, no
    contact, no stronger or held writer, no committed reserve, no plan task, no loan, may_take)."""
    WL, PRF, LK, AC = _mod("twai_widenline"), _mod("twai_pairfront"), _mod("twai_linekeep"), _mod("twai_arbclaim")
    uid = u["id"]
    if u.get("routing") or not _alive(tac, u) or tac.is_general(u) or uid in c["blk"] or uid in c["skip"]:
        return False
    try:
        role = tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        role = None
    if not LK.foot(tac, u) or role not in FOOT_ROLES or PRF._missile(tac, u) or PRF._phalanx(tac, u):
        return False
    if LK.melee(u, c["foes"]):
        return False
    g = gof.get(uid)
    if g is not None and not str(g.get("name") or "").startswith("LF2 "):
        own, cls = LK.owner(g)
        if cls not in FROM_CLASSES or own in NOT_FROM or g.get("task") == "withdraw":
            return False
        if own == "reserve" and str(g.get("name") or "") != "Reserve":
            return False   # a committed reserve (reinforces, against a threat, fills a gap)
    if AC.pt1_locked(tac, uid, st) or WL._guard(tac, uid) or uid in c["fld7"]:
        return False
    cl = AC.claim_of(tac, uid, now)
    if cl is not None and cl.get("src") != SRC and cl.get("prio", 0) >= AC.CLASSES["shape"][0]:
        return False   # a live job of another writer (H2, PR2, FLD7, ...): only idle units take a threat
    try:
        if _mod("twai_cmdhelp").lent(tac, uid, SRC):
            return False
    except Exception:  # noqa: BLE001
        pass
    return bool(AC.may_take(tac, uid, SRC, now))


def _keep_res(tac):
    try:
        return max(1, int((tac.plan or {}).get("min_reserve", 1) or 0))
    except Exception:  # noqa: BLE001
        return 1


def _fld7_units(tac):
    """FLD7's overlap and wrap units of its last tick (FLD7 runs later in the step, inside FC3)."""
    f = tac.__dict__.get("_fld7") or {}
    out = set(f.get("jobs") or {})
    for us in (f.get("ext") or {}).values():
        out |= set(us)
    return out


def _taken(tac, st, groups, foes, threats):
    """Threat ids another writer already covers."""
    by = st.get("by_id") or {}
    roles = _roles(tac)
    LK = _mod("twai_linekeep")
    out = set()
    guards = [by[x] for x in _fld7_units(tac) if x in by]
    for j in ((tac.__dict__.get("_fld7") or {}).get("jobs") or {}).values():
        if j.get("e"):
            out.add(j["e"])
    for g in groups:
        name = str(g.get("name") or "")
        if name.startswith("Reserve against") and g.get("target"):
            out.add(g["target"])
        elif name.startswith(("Spear guard SP3", "FLD7 ")):
            guards += [by[x] for x in g.get("units") or () if x in by]
            if name.startswith("FLD7 wrap") and g.get("target"):
                out.add(g["target"])
    for uid, a in (getattr(tac, "assign", None) or {}).items():
        if roles.get(uid) != "line1" and a:
            out.add(a[0])
    own = [u for u in st.get("units") or () if u.get("side") == "A" and roles.get(u["id"]) != "line1"
           and _alive(tac, u) and not TRIP.rt(u, "T01-347", "twai_onefront._taken")]
    for e, _k in threats:
        if any(_d(_p(e), _p(v)) <= LF2_TAKEN_M for v in guards) or any(LK.melee(v, [e]) for v in own):
            out.add(e["id"])
    return out


def _cover_group(tac, st, u, e, rider, fr):
    uid = u["id"]
    if not rider:
        return {"name": COVER % uid, "units": [], "task": "attack", "target": e["id"], "run": True,
                "on_target_lost": "halt"}
    pe = _p(e)
    base = min(fr["pts"], key=lambda q: _d(q, pe))
    dd = _d(base, pe)
    k = min(LF2_COVER_M, dd / 2.0) / dd if dd > 1e-6 else 0.0
    to = (base[0] + (pe[0] - base[0]) * k, base[1] + (pe[1] - base[1]) * k)
    dv = (pe[0] - to[0], pe[1] - to[1])
    n = math.hypot(dv[0], dv[1]) or 1.0
    return {"name": COVER % uid, "units": [], "task": "move", "to": [to[0], to[1]], "shape": "line",
            "face": [to[0] + dv[0] / n * LF2_FACE_M, to[1] + dv[1] / n * LF2_FACE_M], "run": dd > 2 * LF2_COVER_M,
            "engage_within_m": 30.0}


def apply(tac, st, groups, foes=None):
    """Hook in Tactician.step before the LC1/PKW1/LH1/CO1 late pass. Flank and rear threats to line 2 and the
    reserve, and the LF2 line with every battle state line. Never raises."""
    if not LF2_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _apply(tac, st, groups, foes):
    m = _mem(tac)
    now = st.get("tick") or 0
    if m.get("last") is not None and now < m["last"]:   # a new battle
        for key in ("jobs", "said", "seen"):
            m.pop(key, None)
    m["last"] = now
    LK = _mod("twai_linekeep")
    if not LK.gate(tac, st):
        return
    foes = tac.foes(st) if foes is None else foes
    jobs = m.setdefault("jobs", {})   # uid -> {"e": eid, "seen": last tick it was a threat, "kind"}
    fr = frame(tac, st)
    if getattr(tac, "phase", None) in PHASES and fr is not None:
        _cover(tac, st, groups, foes, fr, jobs, now, m)
    else:
        jobs.clear()
    _log(tac, st, m, now, jobs)


def _cover(tac, st, groups, foes, fr, jobs, now, m):
    by = st.get("by_id") or {}
    roles = _roles(tac)
    LK = _mod("twai_linekeep")
    threats = []
    mine = [u for u in st.get("units") or () if u.get("side") == "A" and _alive(tac, u) and not TRIP.rt(u, "T01-348", "twai_onefront._cover")]
    arr = {}
    if LF2A_ON:   # LF2 fix 15.12.: the units of a CMD1 arrival: a coming flank or rear threat from farther away
        for a in (getattr(tac, "board", None) or {}).get("arrival") or ():
            for x in a.get("units") or ():
                arr[x] = a["id"]
    for e in foes:
        if TRIP.rt(e, "T01-349", "twai_onefront._cover") or e.get("kind") == "ship" or not _alive(tac, e) or any(LK.melee(v, [e]) for v in mine):
            continue   # an enemy already in melee is the fight of the unit it hit (it may turn), not a coming threat
        k = threat_kind(fr, _p(e), LF2A_NEAR_M if e["id"] in arr else None)
        if k:
            threats.append((e, k))
            if e["id"] in arr:
                _say(tac, m, ("arr", arr[e["id"]]), now, "LF2: arrival %s is a %s threat (%s, %d m from line 1)" % (
                    arr[e["id"]], k, e["id"], min(_d(_p(e), q) for q in fr["pts"])), every=60)
    seen = m.setdefault("seen", {})
    for e, _k in threats:
        seen[e["id"]] = now
    taken = _taken(tac, st, groups, foes, threats)
    LK = _mod("twai_linekeep")
    gof = LK.group_of(groups)
    PRF = _mod("twai_pairfront")
    c = {"foes": foes, "skip": set(), "blk": set(), "fld7": _fld7_units(tac)}
    try:
        c["blk"] = set(PRF._block_ids(tac, st))
    except Exception:  # noqa: BLE001
        pass
    free = [u for u in st.get("units") or () if u.get("side") == "A" and roles.get(u["id"]) in ("line2", "reserve")
            and _ok_unit(tac, st, u, gof, now, c)]
    fid = {u["id"]: u for u in free}
    n_res = sum(1 for u in free if roles.get(u["id"]) == "reserve" and str((gof.get(u["id"]) or {}).get("name")) ==
                "Reserve")
    out = {}
    # kept jobs first: the threat is one (or was one LF2_KEEP_S ago), alive, not routing; the unit still free or in
    # melee (its own fight against the threat goes on) inside a group LF2 may take it from
    for uid in sorted(jobs):
        j = jobs[uid]
        e, u = by.get(j["e"]), by.get(uid)
        fight = (u is not None and e is not None and not u.get("routing") and _alive(tac, u) and LK.melee(u, [e])
                 and LK.owner(gof.get(uid) or {})[1] in FROM_CLASSES)
        if (not (uid in fid or fight) or e is None or e.get("routing") or not _alive(tac, e)
                or (not fight and now - seen.get(j["e"], -10 ** 9) > LF2_KEEP_S)):
            jobs.pop(uid, None)
            continue
        fid.setdefault(uid, u)
        out[uid] = j
    used = set(out)
    held = {j["e"] for j in out.values()}
    for e, k in sorted(threats, key=lambda t: (min(_d(_p(t[0]), q) for q in fr["pts"]), t[0]["id"])):
        if e["id"] in taken or e["id"] in held:
            continue
        rider = LK.mounted(tac, e)
        pe = _p(e)
        pool = [u for u in free if u["id"] not in used and _d(_p(u), pe) <= LF2_REACH_M
                and (roles.get(u["id"]) != "reserve" or n_res > _keep_res(tac)
                     or str((gof.get(u["id"]) or {}).get("name")) != "Reserve")]
        if not pool:
            continue
        if rider:
            pool.sort(key=lambda u: (0 if _plain(tac, u) else 1 if LK.spear_type(tac, u) else 2, _d(_p(u), pe), u["id"]))
        else:
            pool.sort(key=lambda u: (_d(_p(u), pe), u["id"]))
        pick = pool[0]
        used.add(pick["id"])
        held.add(e["id"])
        if roles.get(pick["id"]) == "reserve" and str((gof.get(pick["id"]) or {}).get("name")) == "Reserve":
            n_res -= 1
        out[pick["id"]] = jobs[pick["id"]] = {"e": e["id"], "kind": k, "since": now}
        _say(tac, m, ("take", pick["id"], e["id"]), now, "LF2: %s takes the %s %s %s (%s), faces it" % (
            pick["id"], k, "rider" if rider else "threat", e["id"], "stands against it" if rider else "attacks"))
    AC = _mod("twai_arbclaim")
    for uid in sorted(out):
        j = out[uid]
        e = by[j["e"]]
        g = _cover_group(tac, st, fid[uid], e, LK.mounted(tac, e), fr)
        AC.take(tac, groups, uid, g, SRC, "LF2 %s threat %s" % (j.get("kind") or "flank", e["id"]), now)
        try:
            tac.notes[uid] = "LF2: covers the %s against %s" % (j.get("kind") or "flank", e["id"])
        except Exception:  # noqa: BLE001
            pass
    for uid in [x for x in jobs if x not in out]:
        jobs.pop(uid, None)


def _say(tac, m, key, now, text, every=30):
    said = m.setdefault("said", {})
    last = said.get(key)
    if last is not None and 0 <= now - last < every:
        return
    said[key] = now
    tac.log(text)


# ---------------------------------------------------------------- 4. log
def spread(tac, st):
    """Circular range in degrees of the facings (bearing) of our alive, not routing line 1 units; None below 2."""
    angs = sorted(float(u["bearing"]) % 360.0 for u in line1(tac, st) if u.get("bearing") is not None)
    if len(angs) < 2:
        return None
    gaps = [angs[i + 1] - angs[i] for i in range(len(angs) - 1)] + [angs[0] + 360.0 - angs[-1]]
    return 360.0 - max(gaps)


def _log(tac, st, m, now, jobs):
    vd = getattr(tac, "verdict", None)
    if vd is None or getattr(vd, "last_log", None) != now or m.get("logged") == now:
        return
    m["logged"] = now
    sp = spread(tac, st)
    taken = ", ".join("%s (%s)" % (uid, jobs[uid]["e"]) for uid in sorted(jobs))
    tac.log("LF2: line 1 facing spread %s deg, %s" % ("?" if sp is None else "%d" % round(sp),
                                                      ("rear threats taken by " + taken) if taken
                                                      else "no flank or rear threat taken"))


# ---------------------------------------------------------------- 3. FLD7: keep the overlap wing
def keep_side(tac, m, plans, info, edge, lo, hi, his, now):
    """FLD7 hook in _apply after its side plans: the overlap wing once chosen stays. Returns the wing to leave out this
    tick (dropped from plans, info "kept") or None. m is FLD7's memory; the choice lives in m["lf2"]. Never raises."""
    if not LF2_ON:
        return None
    try:
        return _keep_side(tac, m, plans, info, edge, lo, hi, his, now)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


def _keep_side(tac, m, plans, info, edge, lo, hi, his, now):
    k = m.setdefault("lf2", {})
    if k.get("last") is not None and now < k["last"]:
        k.clear()
    k["last"] = now
    k.pop("skip", None)
    wrap = [s for s in (1, -1) if (info.get(s) or (None,))[0] == "wrapping"]
    cands = [s for s in (1, -1) if s in plans]
    xs = [t[1] for t in his]
    line = ((min(xs) + max(xs)) / 2.0, edge[1] - edge[-1]) if xs else None
    end = {1: hi, -1: lo}

    def need(s):
        return s * edge[s] - s * end[s]

    if wrap:
        side = wrap[0] if len(wrap) == 1 else k.get("side")
        why = "wrap"
    elif not cands:
        return None
    elif len(cands) == 1:
        side = cands[0]
        why = "only"
    else:
        side = k.get("side")
        moved = (line is not None and k.get("line") is not None
                 and (abs(line[0] - k["line"][0]) >= LF2_LINE_MOVE_M or abs(line[1] - k["line"][1]) >= LF2_LINE_MOVE_M))
        why = "kept"
        if side not in cands or moved:
            side = min(cands, key=lambda s: (need(s), -len((m.get("ext") or {}).get(s) or []), -s))
            why = "his line changed" if moved else "first"
            k.pop("better", None)
        else:
            other = -side
            if need(other) < need(side) - LF2_SIDE_MARGIN_M:
                k.setdefault("better", now)
                if now - k["better"] >= LF2_SIDE_HOLD_S:
                    side, why = other, "the other wing is clearly better"
                    k.pop("better", None)
            else:
                k.pop("better", None)
    if side is None:
        return None
    if side != k.get("side") or why == "his line changed":
        k["line"] = line
        if k.get("side") is not None and side != k.get("side"):
            tac.log("LF2: FLD7 overlap wing %s -> %s (%s)" % (_name(k["side"]), _name(side), why))
    k["side"] = side
    # FLD7's overlap plans stay as they are (both wings may be lengthened, a held overlap stays); the other wing only
    # gets no second wrap while the kept wing is wrapped (skip_wing)
    k["skip"] = -side
    return -side


def skip_wing(m, s):
    """FLD7 hook in _wrap: True when LF2 left wing s out this tick and the kept wing is being wrapped (no second wrap
    wing at the same time). A kept wing without a wrap leaves the other wing free to wrap (no lost flank attack)."""
    k = m.get("lf2") or {}
    if not (LF2_ON and k.get("skip") == s):
        return False
    return any(j.get("wing") == k.get("side") for j in (m.get("jobs") or {}).values())


def _name(s):
    return {1: "right", -1: "left"}.get(s, "?")
