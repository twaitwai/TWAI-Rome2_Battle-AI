"""twai_cmdshoot.py - CMD7c (owner decision 06.12. "1D", part B): the missile leader shoots in the stand-off.

Why: game test 20261206_000910 battle 2 (field attack). The armies stood off for minutes (CMD2 "break the stand-off",
SO1 up to 265 s, his foot 150 to 170 m ahead). The javelin foot A1.10 (range 85 m, 924 javelins) threw first at
00:41:22: in 147 of 208 trace samples ML1 rule 3 kept it behind the own foot ("ML1: enemy cavalry E1.5 free"), as
E1.5 and E1.6 stood free within MC_THREAT_CAV_M and no own rider answered them (CMD7b's relax needs an answer).
CMD7a acts only in the phase engage; CMD7b's skirmish slot (line 1 front + MISSILE_FRONT) lay ahead of the line, so
ML1 took the unit back, and its targets lay out of range. No rule read CMD2's missile task.

Board (CMD2, twai_cmdgoal.formation_tasks): under the army goal "break the stand-off" the formation "missiles" gets
"shoot <main or centre>" (task()).
Leader (hook in Tactician.missile_groups after CMD7b's screen; phases advance and hold, field only, a fresh board with
that goal and task): a CMD7a member with ammunition gets a target among his visible melee foot (no riders, elephants,
missile or artillery units) and a firing spot that the safety rules keep:
  - covered: an own melee foot unit of MS1's cover list within MC_COVER_M of the spot (MS1 never pulls it back);
  - ML1: while a free enemy rider (MS1's list minus CMD7b's answered riders, or ML1's ML1_CALM_S memory) is within
    MC_THREAT_CAV_M of the spot ("protected"), the spot lies at most ML1_TOL_M - ML1B_HYST_M ahead of ML1's line
    reference (its ML1B_REF_S mean) and a spot beyond the line 1 ends (ML1B_SIDE_M) needs no free rider within
    ML1B_CAV_M; unprotected at most the unit's range ahead (ML1 rule 2);
  - an unanswered free rider within CMD7_THREAT_M of the unit (CMD7a's hands off): only the spot where it stands;
  - ALN1: a unit that ALN1 judges (foot of kind not "ranged") only shoots a target ALN1 lets go (at most
    ALN1_AHEAD_M ahead of the line front, or a local value of ALN1_VALUE or more);
  - javelins and slings need a free corridor (CMD7a: no own unit within CMD7_LOF_M of the line of fire up to
    CMD7_LOF_SHORT_M short of the target); bows arc over. CMD7d (twai_overranks, switch on): only an own unit right in
    front of the spot refuses; a free-corridor spot ranks before a spot over own ranks (then the walk as below), and
    the here-pick and a kept pick over own ranks give way to a free-corridor spot.
  Spots: where it stands; MC_HOLD_BACK_M behind the line 1 unit laterally nearest to the target; the left and the
  right end of line 1 (CMD7C_END_M beyond the outer edge) at the line reference; unprotected also the engine's firing
  place (range - 10 m from the target towards the unit). A target is in range from a spot within range - CMD7C_PAD_M.
  The shortest walk wins, then the nearest target, then the id; a pick is kept CMD7C_KEEP_S while it stays legal.
  Within CMD7C_AT_M of the spot (or the engine's place): attack ("Missiles shoot <uid>", keep_range_m 70 as the
  engine); else a move there facing the target (a run beyond CMD7C_RUN_M).
  Untouched: CMD7b's pull back ("Missiles back", states back and avoid) and every group that is no engine or CMD7b
  screen group of the unit. No legal pair: no change (ML1 and MS1 decide as before) and one line why.
CMD8a: a unit with a CMD7c pick of this tick is held for the writers ("missiles", held()).
Log "CMD7c: A1.10 shoots E1.3 from the left end (72 m; ML1 E1.5 free)", "CMD7c: A1.10 no covered shot (E1.2 152 m,
range 85 m; ML1 E1.5 free)"; one line per key per CMD7C_SAY_S; one "CMD7c error" line per battle. Memory
tac._cmd1["cmd7c"] (nested in the CMD1 memory as CMD7a and CMD7b). Switch CMD7C_ON (False: the board task "support"
and the groups exactly as before). Never raises.
"""
import math
import sys

import twai_enemyview as VI   # VIS1: known enemies only

CMD7C_ON = True          # owner decision 06.12. "1D" (new switches on)
CMD7C_END_M = 25.0       # guessed (as CMD7B_END_M): the line end spot lies this far beyond the outer edge of line 1
CMD7C_PAD_M = 10.0       # a target counts in range from a spot within its range minus this (MS1 stands at range - 5)
CMD7C_AT_M = 15.0        # this close to its spot the unit shoots from there (as CMD7B_AT_M)
CMD7C_RUN_M = 60.0       # a walk to the spot runs beyond this (as CMD4_RUN_M)
CMD7C_KEEP_S = 10        # a pick is kept at least this long while it stays legal
CMD7C_FRESH_S = 2        # the board may be this old (SPD1 window, as CMD7a and CMD7b)
CMD7C_SAY_S = 30         # one line per key per this many game seconds

STANDOFF = "break the stand-off"
TASK = "shoot "
PRE = ("advance", "hold")
NOT_TARGET = ("missile_inf", "javelin_inf", "missile_cav", "artillery", "elephant", "chariot")
OWN_NAMES = ("Missiles %s", "Missiles front %s", "Missiles screen %s")   # engine and CMD7b screen groups
KIND_ORDER = {"here": 0, "step back": 0, "behind": 1, "left end": 2, "right end": 2, "engine place": 3}
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dot(p, v):
    return p[0] * v[0] + p[1] * v[1]


def _alive(e):
    return (e.get("men") or 0) > 0 and not e.get("routing")


# ---------------------------------------------------------------- board (CMD2)
def task(goal, main, t):
    """twai_cmdgoal.formation_tasks hook: the missiles' task "shoot <main or centre>" under the stand-off goal."""
    if CMD7C_ON and goal == STANDOFF:
        return TASK + (main or "centre")
    return t


# ---------------------------------------------------------------- memory, log
def _mem(tac, now):
    c1 = tac.__dict__.get("_cmd1")
    if not isinstance(c1, dict):
        return None
    m = c1.get("cmd7c")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = c1["cmd7c"] = {"tick": None, "said": {}, "pick": {}, "held": {}, "err": False}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD7C_SAY_S:
        m["said"][key] = now
        tac.log("CMD7c: " + text)


def _err(tac, e):
    try:
        c1 = tac.__dict__.get("_cmd1")
        m = c1.get("cmd7c") if isinstance(c1, dict) else None
        if isinstance(m, dict) and m.get("err"):
            return
        if isinstance(m, dict):
            m["err"] = True
        elif isinstance(c1, dict):   # an error before the first memory of this battle: one line all the same
            c1["cmd7c"] = {"tick": None, "said": {}, "pick": {}, "held": {}, "err": True}
        tac.log("CMD7c error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _window(tac, now):
    try:
        return _mod("twai_gamespeed").window(tac, CMD7C_FRESH_S, now)
    except Exception:  # noqa: BLE001
        return CMD7C_FRESH_S


def _board(tac, now):
    """The fresh board when its goal is the stand-off with the missiles' shoot task, else None."""
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or not isinstance(b.get("goal"), dict) or b.get("tick") is None:
        return None
    if not 0 <= now - b["tick"] <= _window(tac, now):
        return None
    g = b["goal"]
    if g.get("army") != STANDOFF or not str((g.get("formations") or {}).get("missiles") or "").startswith(TASK):
        return None
    return b


def held(tac, uid, now):
    """CMD8a (twai_cmdroute): "CMD7c shoots <eid>" while uid has a CMD7c pick of this tick, else None."""
    if not CMD7C_ON:
        return None
    c1 = tac.__dict__.get("_cmd1")
    m = c1.get("cmd7c") if isinstance(c1, dict) else None
    rec = (m.get("held") or {}).get(uid) if isinstance(m, dict) else None
    if rec and 0 <= (now or 0) - rec[0] <= _window(tac, now or 0):
        return "CMD7c shoots %s" % rec[1]
    return None


def spot(tac, uid, now):
    """CMD7b hook (twai_cmdskirm._screen): the firing spot of uid's live CMD7c pick, else None. CMD7b then measures
    its way back from there (behind the line 1 unit laterally nearest to that spot)."""
    if not CMD7C_ON:
        return None
    c1 = tac.__dict__.get("_cmd1")
    m = c1.get("cmd7c") if isinstance(c1, dict) else None
    if not isinstance(m, dict):
        return None
    rec, pick = (m.get("held") or {}).get(uid), (m.get("pick") or {}).get(uid)
    if rec and pick and pick.get("sp") and 0 <= (now or 0) - rec[0] <= _window(tac, now or 0):
        return tuple(pick["sp"])
    return None


# ---------------------------------------------------------------- hook: Tactician.missile_groups
def shoot(tac, st, u, groups, foes, rng, fwd, lat):
    """After CMD7b's screen (end of the missile_groups loop body): the stand-off shot of unit u. Never raises."""
    if not CMD7C_ON:
        return
    try:
        _shoot(tac, st, u, groups, foes, rng, fwd, lat)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _rider(tac, e):
    T = sys.modules.get("twai_tactics")
    r = _role(tac, e)
    return e.get("kind") == "cav" or (T is not None and T.is_cav(r))


def _ctx(tac, st, u, foes, rng, fwd, lat, now, m):
    """Everything the spot test needs, or None (no line 1 foot unit)."""
    LK, AP = _mod("twai_linekeep"), _mod("twai_anchorpace")
    MC, ML, CM7 = _mod("twai_mcover"), _mod("twai_escortleash"), _mod("twai_cmdmiss")
    T = sys.modules.get("twai_tactics")
    ref = AP.line_ref(tac, st)
    if ref is None:
        return None
    wd = getattr(tac, "withdrawn", None) or ()
    l1 = [a for a in tac.with_role(st, "line1") if LK.foot(tac, a) and not a.get("routing") and a["id"] != u["id"]
          and not AP._missile(tac, a) and a["id"] not in wd]
    if not l1:
        return None
    own = tac.own(st)
    roles = MC.NO_COVER_ROLES
    cover = [a for a in own if a.get("kind") not in ("cav", "ship") and _role(tac, a) not in roles
             and not tac.is_general(a) and a["id"] not in wd]
    reach = float(getattr(T, "CONTACT", 25.0)) * MC.CONTACT_K
    free = [e for e in foes if (_role(tac, e) in MC.CAV_ROLES or e.get("kind") == "cav") and _alive(e)
            and not any(_d(_p(e), _p(a)) < reach for a in own)]
    on = bool(ML.ML1_ON) and bool(getattr(T, "MCOVER_ON", True))
    mm = ML._mem(tac, st) if on else {}
    if on and ML.ML1B_ON:
        base = ML._ref_mean(mm, ref[0], now)
        floor = ML.ML1_TOL_M - ML.ML1B_HYST_M
    else:
        base, floor = ref[0], ML.ML1_TOL_M
    seen = (mm.get("cav") or {}).get(u["id"]) if on else None
    calm = bool(seen) and now - seen[0] < ML.ML1_CALM_S
    lo = min(_dot(_p(a), lat) - LK.width(a) / 2.0 for a in l1)
    hi = max(_dot(_p(a), lat) + LK.width(a) / 2.0 for a in l1)
    hot = [e for e in free if _d(_p(e), _p(u)) <= CM7.CMD7_THREAT_M and not CM7._answered(tac, st, u, e["id"], now)]
    CM7B = _mod("twai_cmdskirm")
    his = CM7B._foes(st)
    c1 = tac.__dict__.get("_cmd1")
    return {"ref": ref[0], "base": base, "floor": floor, "on": on, "calm": calm, "seen": seen, "l1": l1,
            "cover": cover, "free": free, "lo": lo, "hi": hi, "hot": hot, "own": own, "fwd": fwd, "lat": lat,
            "rng": float(rng), "cache": {}, "mtype": CM7._mtype(tac, u),
            "riders_any": any(CM7B._cav(tac, e) for e in his),
            "melee": [e for e in his if not CM7B._cav(tac, e) and not CM7B._missile(tac, e)],
            "m7b": c1.get("cmd7b") if isinstance(c1, dict) else None,
            "front": max(_dot(_p(a), fwd) for a in l1)}


def _back(c, sp, jav):
    """CMD7b's back spot for a unit standing at sp: behind the line 1 unit laterally nearest to sp."""
    CM7B = _mod("twai_cmdskirm")
    ls = _dot(sp, c["lat"])
    n1 = min(c["l1"], key=lambda a: (abs(_dot(_p(a), c["lat"]) - ls), a["id"]))
    f = _dot(_p(n1), c["fwd"]) - (CM7B.CMD7B_JAV_BACK_M if jav else CM7B.CMD7B_BACK_M)
    return _at(c["fwd"], c["lat"], f, ls)


def _pullback(tac, st, u, c, sp):
    """True when CMD7b's pull back rule would send u back from the spot sp (eta of his nearest melee foot against
    the way back, the floor distance, or the own line close to a unit that had been ahead)."""
    CM7B = _mod("twai_cmdskirm")
    if not CM7B.CMD7B_ON or not c["riders_any"]:
        return False   # CMD7b: no enemy rider or chariot at all, no pull back
    jav = c["mtype"] == "javelin"
    m7 = c["m7b"]
    if isinstance(m7, dict) and (m7.get("ahead") or {}).get(u["id"]) and \
            _dot(sp, c["fwd"]) - c["front"] < CM7B.CMD7B_LINE_M:
        return True
    if not c["melee"]:
        return False
    e = min(c["melee"], key=lambda x: (_d(_p(x), sp), x["id"]))
    d = _d(_p(e), sp)
    v = max(CM7B.CMD7B_MIN_V, CM7B._speed(tac, e)) if d <= CM7B.CMD7B_RUN_M else CM7B.CMD7B_MIN_V
    eta = (d - float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0))) / v
    way = _d(sp, _back(c, sp, jav)) / CM7B._speed(tac, u)
    return eta <= way + (0 if jav else CM7B.CMD7B_MARGIN_S) or \
        d <= (CM7B.CMD7B_JAV_FLOOR_M if jav else CM7B.CMD7B_FLOOR_M)


def _protected(tac, st, u, c, sp):
    """The free riders that keep ML1's protection for the firing place sp (after CMD7b's relax); [] = unprotected."""
    if not c["on"]:
        return []
    k = (round(sp[0]), round(sp[1]))
    if k in c["cache"]:
        return c["cache"][k]
    MC = _mod("twai_mcover")
    cav = [e for e in c["free"] if _d(_p(e), sp) < MC.MC_THREAT_CAV_M]
    CM7B = _mod("twai_cmdskirm")
    if cav and CM7B.CMD7B_ON:
        cav = CM7B.ml1_cav(tac, st, u, sp, cav)
    if not cav and c["calm"]:
        e = (st.get("by_id") or {}).get(c["seen"][1])
        cav = [e] if e is not None else [{"id": c["seen"][1], "x": sp[0], "z": sp[1]}]
    c["cache"][k] = cav
    return cav


def _corridor(tac, st, u, sp, e, c):
    """Javelins and slings: no own unit near the line of fire (CMD7a's corridor; CMD7d: only right in front of sp)."""
    if c["mtype"] == "arrow":
        return True
    return _mod("twai_overranks").blocker(tac, st, u, sp, e, c["own"]) is None


def _aln_ok(tac, st, u, e, c):
    """ALN1 lets an attack of u on e go (twai_alone._clamp's test without the ordered targets of others)."""
    AL = _mod("twai_alone")
    if not AL.ALN1_ON or not AL._foot(tac, u):
        return True
    fwd = c["fwd"]
    depth = sorted(_dot(_p(a), fwd) for a in c["own"] if a["id"] != u["id"] and tac.roles.get(a["id"]) == "line1"
                   and AL._foot(tac, a))
    n = len(depth)
    if n < 2:
        return True
    front = depth[n // 2] if n % 2 else (depth[n // 2 - 1] + depth[n // 2]) / 2.0
    if _dot(_p(e), fwd) - front <= AL.ALN1_AHEAD_M:
        return True
    ens = [x for x in AL.his(tac, st) if _d(_p(x), _p(e)) <= AL.ALN1_R_M]
    if not ens:
        return True
    team = [x for x in c["own"] if x["id"] == u["id"] or _d(_p(x), _p(e)) <= AL.ALN1_R_M]
    return AL.value(tac, team, ens) >= AL.ALN1_VALUE


def _legal(tac, st, u, c, kind, sp, e):
    """True when unit u may shoot e from the spot sp of this kind (module text)."""
    if _d(sp, _p(e)) > c["rng"] - CMD7C_PAD_M + (0.5 if kind == "engine place" else 0.0):
        return False
    if c["hot"] and kind != "here":
        return False
    MC = _mod("twai_mcover")
    if c["on"] and not any(_d(_p(a), sp) <= MC.MC_COVER_M for a in c["cover"]):
        return False
    ahead = _dot(sp, c["fwd"]) - c["base"]
    cav = _protected(tac, st, u, c, sp)
    if c["on"]:
        if cav:
            if ahead > c["floor"]:
                return False
            ML = _mod("twai_escortleash")
            side = _dot(sp, c["lat"])
            out = side < c["lo"] - ML.ML1B_SIDE_M or side > c["hi"] + ML.ML1B_SIDE_M
            if ML.ML1B_ON and out and any("type" in r and _d(_p(r), sp) <= ML.ML1B_CAV_M for r in cav):
                return False
        elif ahead > c["rng"]:
            return False
    return _corridor(tac, st, u, sp, e, c) and _aln_ok(tac, st, u, e, c) and not _pullback(tac, st, u, c, sp)


def _spots(tac, st, u, c, e):
    """[(kind, spot)] for target e."""
    fwd, lat = c["fwd"], c["lat"]
    MC = _mod("twai_mcover")
    out = [("here", _p(u))]
    sb = _mod("twai_overranks").step_back(u, e, c)   # CMD7d (owner 06.12.): blocked right in front, step back
    if sb is not None:
        out.append(("step back", sb))
    le = _dot(_p(e), lat)
    n1 = min(c["l1"], key=lambda a: (abs(_dot(_p(a), lat) - le), a["id"]))
    f = min(_dot(_p(n1), fwd) - MC.MC_HOLD_BACK_M, c["base"] + min(0.0, c["floor"]))
    out.append(("behind", _at(fwd, lat, f, _dot(_p(n1), lat))))
    f0 = c["base"] + min(0.0, c["floor"])
    out.append(("left end", _at(fwd, lat, f0, c["lo"] - CMD7C_END_M)))
    out.append(("right end", _at(fwd, lat, f0, c["hi"] + CMD7C_END_M)))
    du = _d(_p(u), _p(e))
    if du > c["rng"] - 5.0:
        k = (c["rng"] - 10.0) / du
        out.append(("engine place", (e["x"] + (u["x"] - e["x"]) * k, e["z"] + (u["z"] - e["z"]) * k)))
    return out


def _at(fwd, lat, f, l):
    """The point with forward coordinate f and lateral coordinate l (orthonormal axes)."""
    return (fwd[0] * f + lat[0] * l, fwd[1] * f + lat[1] * l)


def _targets(tac, st, foes):
    by = VI.by_id(tac, st)
    out = []
    for e in foes:
        e = by.get(e.get("id"), e)
        if e.get("side") != "E" or not _alive(e) or e.get("visible") is False or _rider(tac, e):
            continue
        if _role(tac, e) in NOT_TARGET or e.get("kind") == "ship":
            continue
        out.append(e)
    return out


def _group(groups, uid):
    names = tuple(n % uid for n in OWN_NAMES)
    for k in range(len(groups) - 1, -1, -1):
        g = groups[k]
        if g.get("units") == [uid] and g.get("name") in names:
            return k
    return None


def _shoot(tac, st, u, groups, foes, rng, fwd, lat):
    if getattr(tac, "phase", None) not in PRE:
        return
    now = st.get("tick") or 0
    board = _board(tac, now)
    if board is None or not _mod("twai_command").field(tac):
        return
    uid = u["id"]
    if u.get("ammo") is not None and u["ammo"] <= 0:
        return
    if uid not in _mod("twai_cmdmiss")._members(tac, st, board):
        return
    m = _mem(tac, now)
    if m is None:
        return
    m["held"].pop(uid, None)
    gi = _group(groups, uid)
    if gi is None or ((board.get("skirm") or {}).get("state") or {}).get(uid) in ("back", "avoid"):
        m["pick"].pop(uid, None)
        return   # CMD7b pulls back or another writer leads it
    c = _ctx(tac, st, u, foes, rng, fwd, lat, now, m)
    if c is None:
        return
    targets = _targets(tac, st, foes)
    best, keep = None, m["pick"].get(uid)
    by = {e["id"]: e for e in targets}
    g0 = groups[gi]
    OV = _mod("twai_overranks")   # CMD7d: a free corridor ranks before a shot over own ranks (switch off: rank 0)
    here = g0.get("task") == "attack" and g0.get("target") in by
    if here and _legal(tac, st, u, c, "here", _p(u), by[g0["target"]]) and not OV.rank(tac, u, _p(u), by[g0["target"]], c):
        t0 = keep["t0"] if keep and keep.get("eid") == g0["target"] else now
        m["pick"][uid] = {"kind": "here", "eid": g0["target"], "t0": t0, "sp": list(_p(u))}
        m["held"][uid] = (now, g0["target"])
        return   # the engine's or CMD7b's target is in range from a covered place: it shoots as it is
    if keep and now - keep["t0"] < CMD7C_KEEP_S and keep["eid"] in by:
        e = by[keep["eid"]]
        sp = dict(_spots(tac, st, u, c, e)).get(keep["kind"])
        if sp is not None and _legal(tac, st, u, c, keep["kind"], sp, e):
            best = (keep["kind"], sp, e, keep["t0"])
    if best is None or OV.rank(tac, u, best[1], best[2], c):
        cands = []
        for e in targets:
            for kind, sp in _spots(tac, st, u, c, e):
                walk = 0.0 if kind == "here" else _d(_p(u), sp)
                if _legal(tac, st, u, c, kind, sp, e):
                    cands.append(((OV.rank(tac, u, sp, e, c), round(walk / 10.0), KIND_ORDER[kind], round(_d(sp, _p(e))),
                                   e["id"]), kind, sp, e))
        if cands:
            cands = OV.relax(cands)   # CMD7d fix: a far free spot does not beat a near shot over own ranks
            cands.sort(key=lambda x: x[0])
            if best is None or cands[0][0][0] == 0:   # CMD7d: a kept shot over own ranks stays unless a free one exists
                _k, kind, sp, e = cands[0]
                best = (kind, sp, e, now)
    riders = _protected(tac, st, u, c, _p(u))
    why = ("ML1 %s free" % riders[0]["id"]) if riders else "no free rider"
    if c["hot"]:
        why = "%s near, hands off" % c["hot"][0]["id"]
    if best is None:
        m["pick"].pop(uid, None)
        near = min(targets, key=lambda e: (_d(_p(e), _p(u)), e["id"])) if targets else None
        txt = "%s no covered shot (%s, range %d m; %s)" % (
            uid, ("%s %d m" % (near["id"], round(_d(_p(near), _p(u))))) if near else "no foot seen", round(c["rng"]), why)
        _say(tac, m, ("none", uid, near["id"] if near else None), now, txt)
        return
    kind, sp, e, t0 = best
    OV.note(tac, st, u, kind, sp, e, c)
    m["pick"][uid] = {"kind": kind, "eid": e["id"], "t0": t0, "sp": [sp[0], sp[1]]}
    m["held"][uid] = (now, e["id"])
    notes = tac.__dict__.setdefault("notes", {})
    walk = _d(_p(u), sp)
    if kind in ("here", "engine place") or (walk <= CMD7C_AT_M and kind != "step back") or walk <= 2.0:
        groups[gi] = {"name": "Missiles shoot %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                      "keep_range_m": 70, "on_target_lost": "halt"}
        notes[uid] = "CMD7c: shoots %s from %s" % (e["id"], "the " + kind if kind != "here" else "its place")
        act = "shoots %s from %s" % (e["id"], "the " + kind if kind != "here" else "its place")
    else:
        groups[gi] = {"name": "Missiles shoot %s" % uid, "units": [uid], "task": "move", "to": [sp[0], sp[1]],
                      "shape": "free", "positions": [{"unit": uid, "x": sp[0], "z": sp[1]}], "face": [e["x"], e["z"]],
                      "run": walk > CMD7C_RUN_M}
        notes[uid] = "CMD7c: to the %s for %s" % (kind, e["id"])
        act = "walks to the %s to shoot %s" % (kind, e["id"])
    _say(tac, m, (act, uid), now, "%s %s (%d m; %s)" % (uid, act, round(_d(sp, _p(e))), why))
