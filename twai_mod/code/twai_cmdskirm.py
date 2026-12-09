"""twai_cmdskirm.py - CMD7b: missile leader stage 2 (Plan_CMD7b.md, owner delegated 24.11.).

Members as CMD7a (twai_cmdmiss): formation "missiles" minus riders and role artillery, ammunition above 0 (2.4 aside).
Active in a field battle while the board of CMD1 is fresh (2 ticks or the SPD1 window of the last two steps, the
CMD6a rule) and the CMD2 army goal is not "save the army" or "pursue".
1. Skirmish line before contact (phases advance and hold, hook at the end of the missile_groups loop): one member per
   sector with enemies (effective main first, then the centre, then the other), the rest by enemy power share
   (largest remainder); a slot is kept CMD7B_SLOT_S. Spot: lateral mean of the own line 1 of that sector (members of
   one sector CMD7B_GAP_M apart), line 1 front + MISSILE_FRONT. No living enemy rider or chariot: the engine's line
   end spot of that side at once, no pull back. Pull back ("Missiles back <uid>", at a run) to CMD7B_BACK_M behind the
   own line 1 unit of the slot (javelin foot CMD7B_JAV_BACK_M; a unit on a CMD7c stand-off spot: the line 1 unit
   laterally nearest to that spot, twai_cmdshoot.spot) when the nearest enemy melee foot gives
   eta <= way back + CMD7B_MARGIN_S (javelins 0), or is within CMD7B_FLOOR_M (javelins CMD7B_JAV_FLOOR_M), or the
   own line 1 came to less than CMD7B_LINE_M behind a unit that had been ahead of it. eta = (d - CONTACT) / v, v his
   json speed_run within CMD7B_RUN_M, else his closing speed over CMD7B_CLOSE_S ticks (at least 1 m/s). Back stays
   back until engage, unless every enemy melee unit is beyond CMD7B_FAR_M for CMD7B_FRONT_S (front again).
   Targets: a favourable duel (5), javelin foot all on one target (an elephant in range + 20 m, else the heaviest
   melee foot of the main or centre sector), else the engine pick. In state back only bows shoot (from the back
   spot, targets in range; CMD7d: javelins and slings too unless an own unit stands right in front); no target: "Missiles screen <uid>" to the slot. An enemy missile rider as the engine
   target is never replaced. Safety first: an unanswered free rider within CMD7B_THREAT_M (CMD7a's _answered): hands
   off, an ask in board["skirm"]["asks"].
2. Empty units: free_flank_groups (kind "missile", Z13z6 stays first) keeps enemies of the CMD7a focus sector (else
   the CMD6a line 2 focus) and drops enemies within CMD7B_THREAT_M of an unanswered free rider. The fallback spot
   "no ammunition, behind the line" moves to RESERVE_BACK - 20 m behind the line 1 units of the CMD6a reserve focus,
   unless an unanswered free rider is within CMD7B_THREAT_M of that spot.
3. Duel judgement (twai_missileduel.forecast, both sides as groups of missile foot, every CMD7B_DUEL_S ticks): own
   loss share / enemy share <= CMD7B_DUEL_WIN: duel target; >= CMD7B_DUEL_AVOID: avoid (back out of his reach) until
   under CMD7B_DUEL_BACK. Engage: CMD7a tier 6 "duel" between soften (2) and main front (3) when the shot stands within
   its range of an own unit (CMD7a's low ammunition rule skips it).
4. ML1 rule 3 relaxed: twai_mcover hands ML1 the rider list without a rider that CMD7a's _answered covers for
   CMD7B_ANS_S ticks in a row and that is at least CMD7B_RELAX_M + its speed_run x (way back + CMD7B_RELAX_PAD_S +
   ML1B_HOLD_S) from the firing place; never when ML1b's open flank test is True on the full list.
board["skirm"] = {"slots": {uid: sector}, "state": {uid: front|back|avoid}, "duel": {uid: [eid, ratio]},
"relax": {uid: [rider ids]}, "asks": [...]}; memory tac._cmd1["cmd7b"]. Log "CMD7b: ..." one line per key per
CMD7B_SAY_S; one "CMD7b error" ever. Every hook returns its input on any error or with the switch off.
"""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

CMD7B_ON = True            # owner 17.11.: new switches on
CMD7B_SLOT_S = 20          # a skirmish slot is kept at least this long
CMD7B_GAP_M = 50.0         # members of one sector stand this far apart (Z13z7 spacing)
CMD7B_MARGIN_S = 4         # pull back when his eta is at most the way back + this (javelin foot 0)
CMD7B_FLOOR_M = 40.0       # ... or he is this close (javelin foot CMD7B_JAV_FLOOR_M)
CMD7B_JAV_FLOOR_M = 30.0
CMD7B_BACK_M = 25.0        # back spot behind the own line 1 unit of the slot (javelin foot CMD7B_JAV_BACK_M)
CMD7B_JAV_BACK_M = 10.0
CMD7B_LINE_M = 10.0        # own line 1 less than this behind the unit: back
CMD7B_RUN_M = 120.0        # within this he may charge: his json run speed, else his closing speed
CMD7B_CLOSE_S = 3          # closing speed measured over this many ticks
CMD7B_MIN_V = 1.0          # m/s, the least speed of an approach
CMD7B_FAR_M = 200.0        # every enemy melee unit beyond this ...
CMD7B_FRONT_S = 15         # ... for this long: back goes front again
CMD7B_END_M = 25.0         # line end spot: half width + this (engine)
CMD7B_END_FWD_M = 10.0     # ... and this far forward (engine)
CMD7B_DUEL_WIN = 1.0       # forecast own / enemy loss share at most this: duel target
CMD7B_DUEL_AVOID = 1.5     # at least this: avoid (MD1 MD_FC_R) ...
CMD7B_DUEL_BACK = 1.2      # ... until under this
CMD7B_DUEL_S = 10          # duel forecast recomputed every this many ticks
CMD7B_DUEL_PAD_M = 10.0    # a shot reaches when within its range + this
CMD7B_JAV_PAD_M = 20.0     # javelin target within range + this
CMD7B_THREAT_M = 150.0     # an unanswered free rider this close: hands off (CMD7a)
CMD7B_ANS_S = 3            # ML1 relax: answered this many ticks in a row ...
CMD7B_RELAX_M = 40.0       # ... and at least this + his speed_run x (way back + pad + ML1B_HOLD_S) away
CMD7B_RELAX_PAD_S = 2
CMD7B_AT_M = 15.0          # a unit this close to its back spot stands there (bows may shoot)
CMD7B_FRESH_S = 2          # board freshness (SPD1 window, as CMD6a and CMD7a)
CMD7B_SAY_S = 30           # one line per key per this many ticks

SECTORS = ("left", "centre", "right")
OFF_GOALS = ("save the army", "pursue")
PRE = ("advance", "hold")
FOOT_SHOT = ("missile_inf", "javelin_inf")
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dot(p, v):
    return p[0] * v[0] + p[1] * v[1]


def _r(x, f="%.1f"):
    return f % x if isinstance(x, (int, float)) and x != INF else "inf" if x == INF else "-"


def _err(tac, e):
    try:
        if not tac.__dict__.get("_cmd7berr"):
            tac.__dict__["_cmd7berr"] = True
            tac.log("CMD7b error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _mem(tac, now):
    """tac._cmd1["cmd7b"] (created by update only, under CMD1)."""
    c1 = tac.__dict__.get("_cmd1")
    if not isinstance(c1, dict):
        return None
    m = c1.get("cmd7b")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):
        m = c1["cmd7b"] = {"tick": None, "snap": None, "field": None, "said": {}, "slots": {}, "state": {},
                           "far": {}, "ahead": {}, "duel": {}, "hist": {}, "ans": {}, "jav": None}
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD7B_SAY_S:
        m["said"][key] = now
        tac.log("CMD7b: " + text)


def _speed(tac, u, default=3.0):
    return max(0.5, float((tac.db.get(u.get("type")) or {}).get("speed_run") or default))


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _cav(tac, e):
    T = sys.modules.get("twai_tactics")
    r = _role(tac, e)
    return e.get("kind") == "cav" or r == "chariot" or (T is not None and T.is_cav(r))


def _missile(tac, e):
    T = sys.modules.get("twai_tactics")
    r = _role(tac, e)
    return r in FOOT_SHOT or r == "missile_cav" or r == "artillery" or (T is not None and T.is_missile(r))


def _alive(e):
    return (e.get("men") or 0) > 0 and not e.get("routing")


def _foes(st):
    return [e for e in VI.units(None, st) if e.get("side") == "E" and _alive(e)]


def _has_ammo(u):
    return not (u.get("ammo") is not None and u["ammo"] <= 0)


# ---------------------------------------------------------------- decision (once per tick, CMD1 extension)
def _l1(board, st, s=None):
    by = VI.by_id(None, st)
    out = []
    for uid, v in sorted(((board.get("formations") or {}).get("line1") or {}).get("units", {}).items()):
        u = by.get(uid)
        if u is not None and _alive(u) and (s is None or (v or {}).get("sector") == s):
            out.append(u)
    return out


def _slots(tac, st, board, m, members, now):
    secs = board["sectors"]
    lat = tac.axes()[1]
    with_e = [s for s in SECTORS if (secs.get(s) or {}).get("enemy")]
    if not with_e or not members:
        m["slots"] = {}
        return {}
    main = (board.get("goal") or {}).get("main")
    eff = main if main in with_e and _l1(board, st, main) else None
    order = ([eff] if eff else []) + [s for s in ("centre", "left", "right") if s in with_e and s != eff]
    n = len(members)
    count = {s: 0 for s in order}
    for s in order[:n]:
        count[s] = 1
    rest = n - sum(count.values())
    if rest > 0:   # largest remainder by enemy power share
        pw = {s: max(0.0, float((secs.get(s) or {}).get("enemy_power") or 0.0)) for s in order}
        tot = sum(pw.values())
        share = {s: (pw[s] / tot if tot > 0 else 1.0 / len(order)) * rest for s in order}
        base = {s: int(math.floor(share[s] + 1e-9)) for s in order}
        for s in order:
            count[s] += base[s]
        for s in sorted(order, key=lambda s: (-(share[s] - base[s]), order.index(s)))[:rest - sum(base.values())]:
            count[s] += 1
    by = VI.by_id(tac, st)
    old, out = m["slots"], {}
    for uid in sorted(members):
        o = old.get(uid)
        if o and o[0] in count and now - o[1] < CMD7B_SLOT_S:
            out[uid] = o
            count[o[0]] -= 1
    free = [uid for uid in sorted(members) if uid not in out and uid in by]
    for s in order:
        ref = _l1(board, st, s) or [by[e] for e in (secs.get(s) or {}).get("enemy") or () if e in by]
        ls = sum(_dot(_p(a), lat) for a in ref) / len(ref) if ref else 0.0
        while count[s] > 0 and free:
            uid = min(free, key=lambda k: (abs(_dot(_p(by[k]), lat) - ls), k))
            free.remove(uid)
            o = old.get(uid)
            out[uid] = (s, o[1] if o and o[0] == s else now)
            count[s] -= 1
    for uid in free:
        o = old.get(uid)
        out[uid] = (order[0], o[1] if o and o[0] == order[0] else now)
    m["slots"] = out
    ranked = sorted(out, key=lambda k: (order.index(out[k][0]), k))
    for k, uid in enumerate(ranked):
        if not old.get(uid) or old[uid][0] != out[uid][0]:
            _say(tac, m, ("slot", uid, out[uid][0]), now, "%s screens %s (slot %d of %d)" % (
                uid, out[uid][0], k + 1, len(ranked)))
    return out


def update(tac, st, board):
    """CMD1 extension: board["skirm"] of this tick (None when inactive). Never raises."""
    if not CMD7B_ON or not isinstance(board, dict):
        return None
    try:
        now = board["tick"]
        m = _mem(tac, now)
        if m is None:
            return None
        m["tick"], m["snap"] = now, None
        for e in _foes(st):   # position history for the closing speed
            h = m["hist"].setdefault(e["id"], [])
            if not h or h[-1][0] != now:
                h.append((now, _p(e)))
            h[:] = [x for x in h if now - x[0] <= 2 * CMD7B_CLOSE_S + 2]
        goal = board.get("goal")
        if not isinstance(goal, dict) or goal.get("army") in OFF_GOALS:
            m["slots"], m["state"], m["far"], m["ahead"] = {}, {}, {}, {}
            return None
        by = VI.by_id(tac, st)
        members = {uid for uid in _mod("twai_cmdmiss")._members(tac, st, board) if uid in by}
        pre = getattr(tac, "phase", None) in PRE
        if pre:
            slots = _slots(tac, st, board, m, {uid for uid in members if _has_ammo(by[uid])}, now)
        else:
            slots = m["slots"] = {}
            m["state"], m["far"], m["ahead"] = {}, {}, {}
        riders = [r.get("id") for s in SECTORS for r in ((board["sectors"].get(s) or {}).get("free_riders") or ())]
        skirm = {"slots": {uid: v[0] for uid, v in slots.items()}, "state": {}, "duel": {}, "relax": {}, "asks": []}
        m["snap"] = {"tick": now, "skirm": skirm, "members": members, "riders": riders, "goal": dict(goal)}
        board["skirm"] = skirm
        return skirm
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- hook helpers
def _snap(tac, st):
    """(memory, snapshot) or None (no snapshot, stale or foreign board, not a field battle)."""
    c1 = tac.__dict__.get("_cmd1")
    m = c1.get("cmd7b") if isinstance(c1, dict) else None
    snap = m.get("snap") if isinstance(m, dict) else None
    if not snap:
        return None
    now = st["tick"]
    if not m["field"] or m["field"][0] != now:   # once per tick: field battle, freshness window (SPD1)
        m["field"] = (now, bool(_mod("twai_command").field(tac)), _mod("twai_gamespeed").window(tac, CMD7B_FRESH_S, now))
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or b.get("skirm") is not snap["skirm"] or not 0 <= now - snap["tick"] <= m["field"][2]:
        return None
    if not m["field"][1]:
        return None
    return m, snap


def _threat(tac, st, snap, u, where, radius, now):
    """The nearest unanswered free enemy rider within radius of where, or None (CMD7a's answered rule)."""
    CM7 = _mod("twai_cmdmiss")
    by = VI.by_id(tac, st)
    best = None
    for rid in snap["riders"]:
        e = by.get(rid)
        if e is None or not _alive(e):
            continue
        dd = _d(_p(e), where)
        if dd <= radius and not CM7._answered(tac, st, u, rid, now) and (best is None or dd < best[0]):
            best = (dd, e)
    return best[1] if best else None


def _mtype(tac, u):
    return _mod("twai_cmdmiss")._mtype(tac, u)


def _rng(tac, u):
    return _mod("twai_cmdmiss")._rng(tac, u)


def _duel(tac, st, m, u, now):
    """[tick, nearest shot id, ratio own / enemy loss share, avoid] of missile foot u, recomputed every CMD7B_DUEL_S."""
    uid = u["id"]
    rec = m["duel"].get(uid)
    if rec is not None and 0 <= now - rec[0] < CMD7B_DUEL_S:
        return rec
    MD = _mod("twai_missileduel")
    foes = _foes(st)
    own = [x for x in tac.own(st) if x["id"] != uid and _alive(x)]

    def shooter(x):
        return _role(tac, x) in FOOT_SHOT and MD._shooter(tac, x)

    shots = [e for e in foes if shooter(e) and MD._free(e, own + [u]) and _d(_p(e), _p(u)) <= MD._rng(tac, e) + CMD7B_DUEL_PAD_M]
    team = [u] + [x for x in own if shooter(x) and MD._free(x, foes)
                  and any(_d(_p(x), _p(e)) <= MD._rng(tac, x) + CMD7B_DUEL_PAD_M for e in shots)]
    ids = {e["id"] for e in shots}
    shots += [e for e in foes if e["id"] not in ids and shooter(e) and MD._free(e, own + [u])
              and any(_d(_p(e), _p(x)) <= MD._rng(tac, e) + CMD7B_DUEL_PAD_M for x in team[1:])]
    avoid = bool(rec[3]) if rec else False
    if not shots:
        rec = [now, None, None, False]
    else:
        a, b = MD.forecast(tac, u, team, shots)
        ratio = a / b if b > 0 else (INF if a > 0 else None)
        near = min(shots, key=lambda e: (_d(_p(e), _p(u)), e["id"]))
        if ratio is not None and ratio >= CMD7B_DUEL_AVOID:
            avoid = True
        elif ratio is None or ratio < CMD7B_DUEL_BACK:
            avoid = False
        rec = [now, near["id"], ratio, avoid]
    m["duel"][uid] = rec
    return rec


def _jav_target(tac, st, m, snap, now):
    """The one target of all javelin skirmishers this tick, or None."""
    if m["jav"] is not None and m["jav"][0] == now:
        return m["jav"][1]
    by = VI.by_id(tac, st)
    javs = [by[k] for k in snap["skirm"]["slots"] if k in by and _mtype(tac, by[k]) == "javelin"]
    T = sys.modules.get("twai_tactics")
    secs = (getattr(tac, "board", None) or {}).get("sectors") or {}
    sec = {e: s for s in SECTORS for e in (secs.get(s) or {}).get("enemy") or ()}
    main = snap["goal"].get("main")

    def reach(e):
        return any(_d(_p(e), _p(j)) <= _rng(tac, j) + CMD7B_JAV_PAD_M for j in javs)

    foes = [e for e in _foes(st) if e.get("visible") is not False and reach(e)]
    eleph = [e for e in foes if _role(tac, e) == "elephant"]
    t = None
    if eleph:
        t = min(eleph, key=lambda e: (min(_d(_p(e), _p(j)) for j in javs), e["id"]))["id"]
    else:
        foot = [e for e in foes if not _cav(tac, e) and not _missile(tac, e) and sec.get(e["id"]) in (main, "centre")]
        if foot:
            ar = (lambda d: T.UnitDB.armour_ref(d)) if T is not None else (lambda d: float(d.get("armour") or 0))
            t = max(foot, key=lambda e: (ar(tac.db.get(e["type"]) or {}), e["id"]))["id"]
    m["jav"] = (now, t)
    return t


def _move(uid, spot, fwd, name, run=False, keep=False):
    T = sys.modules.get("twai_tactics")
    face = [spot[0] + fwd[0] * 100.0, spot[1] + fwd[1] * 100.0]
    g = {"name": name, "units": [uid], "task": "move", "to": [spot[0], spot[1]]}
    if getattr(T, "MISSILE_FLANK_FREE", True):
        g.update({"shape": "free", "positions": [{"unit": uid, "x": spot[0], "z": spot[1]}], "face": face})
    else:
        g.update({"shape": "line", "face": face})
    if keep:
        g["keep_range_m"] = 70
    if run:
        g["run"] = True
    return g


def _attack(uid, eid):
    return {"name": "Missiles %s" % uid, "units": [uid], "task": "attack", "target": eid, "keep_range_m": 70,
            "on_target_lost": "nearest"}


def _at(center, fwd, lat, f, l):
    """The point with forward coordinate f and lateral coordinate l (same frame as the dot products)."""
    f0, l0 = _dot(center, fwd), _dot(center, lat)
    return (center[0] + fwd[0] * (f - f0) + lat[0] * (l - l0), center[1] + fwd[1] * (f - f0) + lat[1] * (l - l0))


# ---------------------------------------------------------------- hook: skirmish line before contact
def screen(tac, st, u, groups, foes, rng, center, fwd, lat):
    """Hook missile_groups (end of the loop body): replaces the unit's pre-contact group in groups. Never raises."""
    if not CMD7B_ON:
        return
    try:
        s = _snap(tac, st)
        if s is None or getattr(tac, "phase", None) not in PRE or u["id"] not in s[1]["skirm"]["slots"]:
            return
        _screen(tac, st, u, groups, foes, rng, center, fwd, lat, *s)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _screen(tac, st, u, groups, foes, rng, center, fwd, lat, m, snap):
    now, uid = st["tick"], u["id"]
    gi = None
    for k in range(len(groups) - 1, -1, -1):
        g = groups[k]
        if g.get("units") == [uid] and g.get("name") in ("Missiles %s" % uid, "Missiles front %s" % uid):
            gi = k
            break
    if gi is None:
        return
    g = groups[gi]
    by = VI.by_id(tac, st)
    et = by.get(g.get("target")) if g.get("task") == "attack" else None
    if et is not None and _role(tac, et) == "missile_cav":
        return   # an enemy missile rider as target is never replaced (strategy.md 62)
    hot = _threat(tac, st, snap, u, _p(u), CMD7B_THREAT_M, now)
    if hot is not None:   # safety first: hands off, an ask
        snap["skirm"]["asks"].append({"unit": uid, "rider": hot["id"], "text": "%s needs cover from %s" % (uid, hot["id"])})
        _say(tac, m, ("ask", uid, hot["id"]), now, "%s needs cover from %s" % (uid, hot["id"]))
        return
    board = tac.board
    sec = snap["skirm"]["slots"][uid]
    l1 = _l1(board, st, sec) or _l1(board, st)
    if not l1:
        return
    T = sys.modules.get("twai_tactics")
    jav = _mtype(tac, u) == "javelin"
    mates = sorted(k for k, v in snap["skirm"]["slots"].items() if v == sec)
    j, n = mates.index(uid), len(mates)
    riders = any(_cav(tac, e) for e in _foes(st))
    if riders:
        ls = sum(_dot(_p(a), lat) for a in l1) / len(l1)
        front = max(_dot(_p(a), fwd) for a in l1)
        slot = _at(center, fwd, lat, front + float(getattr(T, "MISSILE_FRONT", 35.0)), ls + (j - (n - 1) / 2.0) * CMD7B_GAP_M)
    else:   # no enemy rider or chariot: the line end of that side at once (strategy.md 61)
        all1 = _l1(board, st)
        half = tac.line_halfwidth(all1, center, lat) if hasattr(tac, "line_halfwidth") else 60.0
        lc = _dot(center, lat)
        side = {"left": -1, "right": 1}.get(sec) or (-1 if _dot(_p(u), lat) < lc else 1)
        slot = _at(center, fwd, lat, _dot(center, fwd) + CMD7B_END_FWD_M,
                   lc + side * (half + CMD7B_END_M + CMD7B_GAP_M * j))
    ls_slot = _dot(slot, lat)
    hs = _mod("twai_cmdshoot").spot(tac, uid, now)   # CMD7c: the way back starts at its stand-off firing spot
    if hs is not None:
        ls_slot, l1 = _dot(hs, lat), (_l1(board, st) or l1)
    near1 = min(l1, key=lambda a: (abs(_dot(_p(a), lat) - ls_slot), a["id"]))
    back = _at(center, fwd, lat, _dot(_p(near1), fwd) - (CMD7B_JAV_BACK_M if jav else CMD7B_BACK_M), ls_slot)
    state = _state(tac, st, m, u, foes, back, l1, near1, jav, riders, fwd, now)
    duel = _duel(tac, st, m, u, now)
    if duel[1] is not None:
        snap["skirm"]["duel"][uid] = [duel[1], duel[2]]
    if state == "front" and duel[3]:
        state = "avoid"
    snap["skirm"]["state"][uid] = state
    spot = slot if state == "front" else back if riders else slot
    if state == "avoid":   # out of his reach: straight back from the base spot
        e = by.get(duel[1])
        if e is not None:
            reach = _mod("twai_missileduel")._rng(tac, e) + CMD7B_DUEL_PAD_M
            dl = _dot(spot, lat) - _dot(_p(e), lat)
            if abs(dl) < reach:
                f = min(_dot(spot, fwd), _dot(_p(e), fwd) - math.sqrt(reach * reach - dl * dl) - 1.0)
                spot = _at(center, fwd, lat, f, _dot(spot, lat))
        _say(tac, m, ("avoid", uid, duel[1]), now, "%s avoids %s (forecast %s)" % (uid, duel[1], _r(duel[2])))
    rng = float(rng or _rng(tac, u))
    t, why = None, ""
    if state == "front":
        if duel[2] is not None and duel[2] <= CMD7B_DUEL_WIN and by.get(duel[1]) is not None:
            t, why = by[duel[1]], "duel"
            _say(tac, m, ("duel", uid, t["id"]), now, "%s duels %s (forecast %s)" % (uid, t["id"], _r(duel[2])))
        elif jav:
            jt = by.get(_jav_target(tac, st, m, snap, now))
            if jt is not None and _d(_p(jt), _p(u)) <= rng + CMD7B_JAV_PAD_M:
                t, why = jt, "javelins"
                _say(tac, m, ("jav", uid, jt["id"]), now, "%s throws at %s (all javelins on one target)" % (uid, jt["id"]))
        if t is None and et is not None:
            t, why = et, "engine"
    elif _d(_p(u), spot) <= CMD7B_AT_M and _mod("twai_overranks").back(tac, u):   # back or avoid: bows shoot from
        OV = _mod("twai_overranks")   # there; CMD7d: javelins and slings too unless an own unit stands right in front
        cand = [x for x in ([by.get(duel[1])] if duel[2] is not None and duel[2] <= CMD7B_DUEL_WIN else []) + [et]
                if x is not None and _alive(x) and _d(_p(x), _p(u)) <= rng and not (state == "avoid" and x["id"] == duel[1])
                and OV.front_ok(tac, st, u, x)]
        if cand:
            t, why = cand[0], "over the line"
    notes = tac.__dict__.setdefault("notes", {})
    if t is not None:
        if why == "engine" and state == "front":
            return   # the engine pick stands
        groups[gi] = _attack(uid, t["id"])
        notes[uid] = "CMD7b: shoots at %s (%s)" % (t["id"], why)
        return
    if state == "front":
        groups[gi] = _move(uid, slot, fwd, "Missiles screen %s" % uid, keep=True)
        notes[uid] = "CMD7b: screens %s" % sec
    else:
        groups[gi] = _move(uid, spot, fwd, "Missiles back %s" % uid, run=True)
        notes[uid] = "CMD7b: back behind %s" % near1["id"]


def _state(tac, st, m, u, foes, back, l1, near1, jav, riders, fwd, now):
    """front or back of unit u (the pull back rule, module text)."""
    uid = u["id"]
    if not riders:
        m["state"].pop(uid, None)
        return "front"
    rec = m["state"].get(uid) or ["front", now]
    melee = [e for e in foes if _alive(e) and not _cav(tac, e) and not _missile(tac, e)]
    if rec[0] == "back":
        if all(_d(_p(e), _p(u)) > CMD7B_FAR_M for e in melee):
            since = m["far"].setdefault(uid, now)
            if now - since >= CMD7B_FRONT_S:
                rec = ["front", now]
                m["far"].pop(uid, None)
                m["ahead"].pop(uid, None)
                _say(tac, m, ("front", uid), now, "%s front again (enemy melee beyond %d m)" % (uid, CMD7B_FAR_M))
        else:
            m["far"].pop(uid, None)
        m["state"][uid] = rec
        return rec[0]
    front = max(_dot(_p(a), fwd) for a in l1)
    gap = _dot(_p(u), fwd) - front
    r3 = ((tac.__dict__.get("_ml1") or {}).get("r3") or {}).get(uid)
    if r3 and r3[1]:   # ML1 rule 3 holds it behind the foot: the line did not catch up with it
        m["ahead"].pop(uid, None)
    elif gap >= CMD7B_LINE_M:
        m["ahead"][uid] = True
    line = gap < CMD7B_LINE_M and m["ahead"].get(uid)
    why = None
    if melee:
        e = min(melee, key=lambda x: (_d(_p(x), _p(u)), x["id"]))
        d = _d(_p(e), _p(u))
        v = _approach(tac, m, e, u, d, now)
        contact = float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0))
        eta = (d - contact) / v
        way = _d(_p(u), back) / _speed(tac, u)
        if eta <= way + (0 if jav else CMD7B_MARGIN_S) or d <= (CMD7B_JAV_FLOOR_M if jav else CMD7B_FLOOR_M):
            why = "%s eta %d s, way %d s" % (e["id"], round(max(0.0, eta)), round(way))
    if why is None and line:
        why = "own line close"
    if why is not None:
        rec = ["back", now]
        _say(tac, m, ("back", uid), now, "%s back behind %s (%s)" % (uid, near1["id"], why))
    m["state"][uid] = rec
    return rec[0]


def _approach(tac, m, e, u, d, now):
    """His approach speed: json run speed within CMD7B_RUN_M, else his closing speed over CMD7B_CLOSE_S ticks."""
    if d <= CMD7B_RUN_M:
        return max(CMD7B_MIN_V, _speed(tac, e))
    old = [x for x in m["hist"].get(e["id"]) or () if x[0] <= now - CMD7B_CLOSE_S]
    if not old:
        return CMD7B_MIN_V
    t0, p0 = old[-1]
    return max(CMD7B_MIN_V, (_d(p0, _p(u)) - d) / float(max(1, now - t0)))


# ---------------------------------------------------------------- hooks: empty units
def empty_pool(tac, st, u, pool, kind):
    """Hook free_flank_groups (after CL.flank_pool): the focus sector first, no enemy near an unanswered rider."""
    if not CMD7B_ON or kind != "missile" or not pool:
        return pool
    try:
        s = _snap(tac, st)
        if s is None or u["id"] not in s[1]["members"]:
            return pool
        m, snap = s
        now, board = st["tick"], tac.board
        focus = (board.get("missiles") or {}).get("focus") or ((board.get("lines") or {}).get("focus") or {}).get("line2")
        secs = board.get("sectors") or {}
        inside = set((secs.get(focus) or {}).get("enemy") or ()) if focus else set()
        out = [e for e in pool if e["id"] in inside] or list(pool)
        out = [e for e in out if _threat(tac, st, snap, u, _p(e), CMD7B_THREAT_M, now) is None]
        if [e["id"] for e in out] != [e["id"] for e in pool]:
            _say(tac, m, ("pool", u["id"]), now, "%s empty: flank pool %s (focus %s)" % (
                u["id"], ",".join(e["id"] for e in out) or "none", focus or "none"))
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return pool


def empty_spot(tac, st, u, spot):
    """Hook missile_groups (no ammunition): the fallback spot behind the line 1 of the CMD6a reserve focus."""
    if not CMD7B_ON:
        return spot
    try:
        s = _snap(tac, st)
        if s is None or u["id"] not in s[1]["members"]:
            return spot
        m, snap = s
        board = tac.board
        focus = ((board.get("lines") or {}).get("focus") or {}).get("reserve")
        l1 = _l1(board, st, focus) if focus else []
        if not l1:
            return spot
        fwd, lat = tac.axes()
        T = sys.modules.get("twai_tactics")
        f = sum(_dot(_p(a), fwd) for a in l1) / len(l1) - (float(getattr(T, "RESERVE_BACK", 130.0)) - 20.0)
        ls = sum(_dot(_p(a), lat) for a in l1) / len(l1)
        new = (fwd[0] * f + lat[0] * ls, fwd[1] * f + lat[1] * ls)
        if _threat(tac, st, snap, u, new, CMD7B_THREAT_M, st["tick"]) is not None:
            return spot
        _say(tac, m, ("empty", u["id"], focus), st["tick"], "%s empty, reserve spot %s" % (u["id"], focus))
        return new
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return spot


# ---------------------------------------------------------------- hook: CMD7a duel tier (engage)
def duel_tiers(tac, st, u, cands, tiers):
    """Hook twai_cmdmiss._pick: tier 6 "duel" between tier 2 (soften) and tier 3 (main front). Never raises."""
    if not CMD7B_ON:
        return tiers
    try:
        s = _snap(tac, st)
        if s is None:
            return tiers
        m, snap = s
        now = st["tick"]
        d = _duel(tac, st, m, u, now)
        if d[1] is not None:
            snap["skirm"]["duel"][u["id"]] = [d[1], d[2]]
        e = {x["id"]: x for x in cands}.get(d[1])
        if e is None or d[2] is None or d[2] > CMD7B_DUEL_WIN:
            return tiers
        reach = _mod("twai_missileduel")._rng(tac, e)
        if not any(_d(_p(a), _p(e)) <= reach for a in tac.own(st) if _alive(a)):
            return tiers
        out, put = [], False
        for tier, pool in tiers:
            if tier == 3 and not put:
                out.append((6, [e]))
                put = True
            out.append((tier, pool))
            if tier == 2 and not put:
                out.append((6, [e]))
                put = True
        if not put:
            out.append((6, [e]))
        return tuple(out)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return tiers


# ---------------------------------------------------------------- hook: ML1 rule 3 relaxed while answered
def ml1_cav(tac, st, u, sp, cav):
    """Hook twai_mcover (the rider list handed to ML1.place only): answered far riders dropped. Never raises."""
    if not CMD7B_ON or not cav:
        return cav
    try:
        s = _snap(tac, st)
        if s is None or u["id"] not in s[1]["members"]:
            return cav
        m, snap = s
        ML = _mod("twai_escortleash")
        if getattr(ML, "ML1B_ON", False) and ML._flank(tac, st, u, sp, cav):
            return cav   # the open flank floor stays
        now, uid = st["tick"], u["id"]
        CM7 = _mod("twai_cmdmiss")
        gap = max(1, _mod("twai_gamespeed").window(tac, 1, now))
        fwd = tac.axes()[0]
        hold = float(getattr(ML, "ML1B_HOLD_S", 5))
        cover = [a for a in tac.own(st) if _alive(a) and a["id"] != uid and not _cav(tac, a) and not _missile(tac, a)
                 and not (hasattr(tac, "is_general") and tac.is_general(a))]
        if cover:
            c = min(cover, key=lambda a: (_d(_p(a), _p(u)), a["id"]))
            back_m = float(getattr(_mod("twai_mcover"), "MC_HOLD_BACK_M", 20.0))
            hp = (c["x"] - fwd[0] * back_m, c["z"] - fwd[1] * back_m)
            way = _d(_p(u), hp) / _speed(tac, u)
        else:
            way = 0.0
        out, drop = [], []
        for e in cav:
            key = "%s|%s" % (uid, e["id"])
            if CM7._answered(tac, st, u, e["id"], now):
                rec = m["ans"].get(key)
                if rec is None or not 0 <= now - rec[1] <= gap:
                    rec = m["ans"][key] = [now, now]
                rec[1] = now
                need = CMD7B_RELAX_M + _speed(tac, e) * (way + CMD7B_RELAX_PAD_S + hold)
                if now - rec[0] + 1 >= CMD7B_ANS_S and _d(_p(e), sp) >= need:
                    drop.append(e)
                    continue
            else:
                m["ans"].pop(key, None)
            out.append(e)
        if drop:
            snap["skirm"]["relax"][uid] = [e["id"] for e in drop]
            e = drop[0]
            _say(tac, m, ("relax", uid, e["id"]), now, "ML1 rule 3 relaxed for %s: %s answered (%d m)" % (
                uid, e["id"], round(_d(_p(e), sp))))
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return cav
