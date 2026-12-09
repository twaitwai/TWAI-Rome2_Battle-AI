"""twai_cmdmiss.py - CMD7a (Plan_CMD7.md, owner delegated 24.11.): the missile leader shoots and stands for the sector
goal. The leader writes no groups: in the engage branch of Tactician.missile_groups it bends the engine's flank-shot
target and firing spot, and refuses a target it would hit through own men.

Decision (CMD1 extension point update(tac, st, board), twai_command.EXTENSIONS, last: after the CMD2 goal, the BF1
tasks, the CMD5a loans and the CMD6a lines of this tick; runs only under CMD1_ON). Active only in a field battle (the
board exists only there), phase engage, a CMD2 goal that is not "save the army" or "pursue".
  Effective main: CMD2's main sector when it holds an enemy and own line 1 (as CMD6a).
  Weak sectors: CMD2 task hold or delay, cls_stable weak, contact and own line 1 there (as CMD6a).
  Focus: the weak sector with the lowest ratio, else the effective main, else none. A new focus is used after
  CMD7_FOCUS_S, a used one is kept CMD7_KEEP_S; the goal leaving the active set clears it at once.
  Members: CMD1 formation "missiles" minus riders and role artillery.
  board["missiles"] = {"focus", "since", "units": {uid: {"tier", "target", "side", "why"}}, "asks"}; the units and
  asks are the hooks' records of this tick. Memory tac._cmd1["cmd7"] (nested: no new tactician attribute).
Hooks (read the snapshot of the last tick, at most CMD7_FRESH_S old or, by the SPD1 window, the last two Python steps
at fast forward; they return their input when it is missing, the switch is off, the phase is not engage, the battle is
no field battle, the unit is no member or has no ammunition; never raise):
  pick (after the engine pick, before MS3): safety first. A free enemy rider (not routing) within CMD7_THREAT_M of
    the unit that no CMD4 group answers, no live MS1 escort covers and no CMD5 loan to this unit answers: hands off
    and an ask "<unit> needs cover from <rider>". An engine target that is an enemy missile rider is kept.
    Spot: focus left or right puts the unit at that line end (the engine spot mirrored); a side change needs CMD1
    centre contact 0, the unit out of contact and no unanswered free rider within MC_THREAT_CAV_M of the new end. A
    unit keeps the end it walked to while the leader is active. After a change it gets no target until it is within
    CMD7_WALK_M of the new spot or CMD7_WALK_S passed ("Missiles flank").
    Target: strict tiers among visible, not routing enemies in the engine's reach that pass the friendly fire rule:
    1 relieve (in melee with own line 1 of a weak sector), 2 soften (a BF1 bind enemy or a BA2 block target in a pin
    or break sector), 3 main front (in the effective main), 4 the engine pick. Inside a tier the nearest to the spot
    minus SP.missile_focus_m. Ammunition below CMD7_AMMO_LOW of the most this unit showed: only tier 1 replaces.
  guard (after MS3): friendly fire. Firing place p = the unit when in range, else range minus 10 m towards the target.
    A target with own units within CMD7_MELEE_M passes only when the angle at the target between p and each of them is
    at least CMD7_FF_DEG; javelins and slings also need no own unit within CMD7_LOF_M of the line from p to 20 m short
    of the target (bows arc over); CMD7d (twai_overranks, switch on) drops that corridor and only refuses an own unit
    right in front of p. A free target always passes. A refused target becomes None (engine flank spot).
  Fix 24.11. (no target flip): pick offers only targets that pass the guard's test. A refused target (engine pick,
    last shot or MS3's kept target) rests for that shooter CMD7_REST_S (SPD1 window) and guard refuses it while it
    rests. A resting engine pick gets a replacement (nearest, id tie-break) kept at least MS3_KEEP_S; guard hands
    back this tick's pick instead of None when MS3 returns a refused target.
  Keep angle (orchestrator 24.11.): the target the unit was given by the last step stays allowed down to
    CMD7_KEEP_DEG (entry CMD7_FF_DEG); the corridor rule for javelins and slings is unchanged (CMD7d as above).
Log: "CMD7: A1.10 shoots E1.4 (relieve left, weak 0.55)", "CMD7: A1.10 refuses E1.2 (own A1.3 in the line of fire),
to the flank", "CMD7: focus right (main, strong 1.8)" on a change and every CMD7_LOG_S; one line per key per
CMD7_SAY_S; one "CMD7 error" line ever. No import of twai_tactics (looked up in sys.modules). Switch CMD7A_ON."""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
import twai_skirmfoot as SKF   # SK2: missile foot held in game skirmish mode is no CMD7 member

CMD7A_ON = True            # owner 17.11.: new switches on
CMD7_THREAT_M = 150.0      # a free enemy rider this close to the unit is a threat (MS3, MS1, CMD5 use 150 m)
CMD7_FF_DEG = 75.0         # guessed: angle at the target between the firing place and each own unit in the melee
CMD7_KEEP_DEG = 65.0       # orchestrator 24.11.: the target already shot stays allowed down to this angle (entry 75)
CMD7_LOF_M = 12.0          # guessed: javelins and slings need no own unit this close to the line of fire
CMD7_LOF_SHORT_M = 20.0    # the line of fire is checked up to this far short of the target
CMD7_MELEE_M = 35.0        # own units this close to the target are in its melee (CONTACT x 1.4)
CMD7_AMMO_LOW = 1.0 / 3    # below this share of the most ammunition seen only tier 1 redirects
CMD7_FOCUS_S = 10          # a new focus must hold this long before it is used
CMD7_KEEP_S = 20           # a used focus is kept at least this long
CMD7_WALK_M = 40.0         # after a side change no target until the unit is this close to the new spot ...
CMD7_WALK_S = 30           # ... or this long passed
CMD7_LOG_S = 60            # periodic focus log
CMD7_SAY_S = 30            # one line per key per this many seconds
CMD7_FRESH_S = 2           # the snapshot may be this old, at fast forward the last 2 steps (SPD1, as CMD6a)
CMD7_REST_S = 10           # a refused target is not offered to that shooter again for this long (SPD1 window)

SECTORS = ("left", "centre", "right")
OFF_GOALS = ("save the army", "pursue")
WEAK_TASKS = ("hold", "delay")
FLANK_TASKS = ("pin", "break")
LIVE_BF1 = ("binding", "flanking")
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _r(x, f="%.2f"):
    return f % x if isinstance(x, (int, float)) else "-"


def _err(tac, e):
    try:
        if not tac.__dict__.get("_cmd7err"):
            tac.__dict__["_cmd7err"] = True
            tac.log("CMD7 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _mem(tac, now):
    """tac._cmd1["cmd7"] (created by update only, under CMD1)."""
    c1 = tac.__dict__.get("_cmd1")
    if not isinstance(c1, dict):
        return None
    m = c1.get("cmd7")
    if not isinstance(m, dict) or "used" not in m or (m.get("tick") is not None and now < m["tick"]):
        m = c1["cmd7"] = {"tick": None, "used": [None, None], "cand": None, "said": {}, "last_log": None,
                          "snap": None, "field": None, "side": {}, "walk": {}, "amax": {}, "units": {}, "asks": [],
                          "off": {}, "rest": {}, "repl": {}, "pt": {}, "shot": {}}
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD7_SAY_S:
        m["said"][key] = now
        tac.log("CMD7: " + text)


def _clear(m):
    m["used"], m["cand"], m["side"], m["walk"] = [None, None], None, {}, {}


# ---------------------------------------------------------------- decision (once per tick)
def _hold(m, raw, now, has_line1):
    """Focus hysteresis (CMD6a rule). Returns (used focus, changed)."""
    used, since = m["used"]
    lost = used is not None and not has_line1(used)
    if lost:
        used, since = None, None
        m["used"] = [None, None]
    if raw == used:
        m["cand"] = None
        return used, lost
    c = m["cand"]
    if c is None or c[0] != raw:
        c = m["cand"] = [raw, now]
    if now - c[1] >= CMD7_FOCUS_S and (used is None or since is None or now - since >= CMD7_KEEP_S):
        m["used"], m["cand"] = [raw, now], None
        return raw, True
    return used, lost


def _members(tac, st, board):
    T = sys.modules.get("twai_tactics")
    by = VI.by_id(tac, st)
    out = set()
    for uid in ((board["formations"].get("missiles") or {}).get("members") or ()):
        u = by.get(uid)
        if u is None or u.get("kind") == "cav":
            continue
        if SKF.holds(tac, uid):   # SK2 (twai_skirmfoot): the unit skirmishes in game skirmish mode, CMD7 leaves it
            continue
        r = tac.db.role_of(u)
        if r == "artillery" or tac.roles.get(uid) == "artillery" or (T is not None and T.is_cav(r)):
            continue
        out.add(uid)
    return out


def _decide(tac, st, board, m, now):
    goal = board.get("goal")
    if not isinstance(goal, dict) or getattr(tac, "phase", None) != "engage" or goal.get("army") in OFF_GOALS:
        _clear(m)
        return None
    CG = _mod("twai_cmdgoal")
    secs, forms = board["sectors"], board["formations"]
    tasks = goal.get("sectors") or {}

    def has_line1(s):
        return s in SECTORS and CG._line1_in(board, s)

    main = goal.get("main")
    eff = main if has_line1(main) and (secs.get(main) or {}).get("enemy") else None
    weak = [s for s in SECTORS if tasks.get(s) in WEAK_TASKS and (secs.get(s) or {}).get("cls_stable") == "weak"
            and (secs.get(s) or {}).get("contact") and has_line1(s)]
    weak.sort(key=lambda s: secs[s].get("ratio") if secs[s].get("ratio") is not None else 0.0)
    raw = weak[0] if weak else eff
    focus, changed = _hold(m, raw, now, has_line1)
    members = _members(tac, st, board)
    if focus in weak:
        why = "weak %s, contact %d" % (_r(secs[focus].get("ratio")), secs[focus].get("contact") or 0)
    elif focus is not None and focus == eff:
        why = "main, %s %s" % (secs[focus].get("cls_stable"), _r(secs[focus].get("ratio"), "%.1f"))
    else:
        why = "kept" if focus else ""
    if members and (changed or m["last_log"] is None or now - m["last_log"] >= CMD7_LOG_S):
        m["last_log"] = now
        tac.log("CMD7: focus %s" % ("%s (%s)" % (focus, why) if focus else "none"))
    sec = {}
    for s in SECTORS:
        for uid in list((secs.get(s) or {}).get("own") or ()) + list((secs.get(s) or {}).get("enemy") or ()):
            sec[uid] = s
    l1w = [uid for uid, v in ((forms.get("line1") or {}).get("units") or {}).items()
           if (v or {}).get("sector") in weak]
    soft = set()
    for row in board.get("tasks") or ():   # BF1 rows (read defensively: only enemy and state)
        if isinstance(row, dict) and row.get("state") in LIVE_BF1 and tasks.get(sec.get(row.get("enemy"))) in FLANK_TASKS:
            soft.add(row.get("enemy"))
    riders = [r.get("id") for s in SECTORS for r in ((secs.get(s) or {}).get("free_riders") or ())]
    used = m["used"]
    missiles = {"focus": focus, "since": used[1] if focus else None, "units": m["units"], "asks": m["asks"]}
    m["units"], m["asks"] = {}, []
    return {"tick": now, "missiles": missiles, "focus": focus, "why": why, "eff": eff, "weak": weak, "sec": sec,
            "l1w": l1w, "soft": soft, "tasks": dict(tasks), "riders": riders, "members": members,
            "ratio": {s: (secs.get(s) or {}).get("ratio") for s in SECTORS},
            "centre_contact": (secs.get("centre") or {}).get("contact") or 0}


def update(tac, st, board):
    """CMD1 extension: the missile leader's focus of this tick on board["missiles"] (None when inactive)."""
    if not CMD7A_ON or not isinstance(board, dict):
        return None
    try:
        now = board["tick"]
        m = _mem(tac, now)
        if m is None:
            return None
        m["tick"], m["snap"] = now, None
        snap = _decide(tac, st, board, m, now)
        if snap is None:
            m["units"], m["asks"] = {}, []
            return None
        m["snap"] = snap
        board["missiles"] = snap["missiles"]
        return snap["missiles"]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- hooks
def _snap(tac, st):
    """(memory, the last tick's decision) or None (no snapshot, stale or foreign board, not engage, no field)."""
    c1 = tac.__dict__.get("_cmd1")
    m = c1.get("cmd7") if isinstance(c1, dict) else None
    snap = m.get("snap") if isinstance(m, dict) else None
    if not snap:
        return None
    now = st["tick"]
    if not m["field"] or m["field"][0] != now:   # once per tick: field battle, freshness window (SPD1)
        m["field"] = (now, bool(_mod("twai_command").field(tac)), _mod("twai_gamespeed").window(tac, CMD7_FRESH_S, now))
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or b.get("missiles") is not snap["missiles"] or not 0 <= now - snap["tick"] <= m["field"][2]:
        return None
    if getattr(tac, "phase", None) != "engage" or not m["field"][1]:
        return None
    return m, snap


def _ours(tac, snap, u):
    """A member with ammunition left (riders, artillery and empty units are never touched)."""
    if u["id"] not in snap["members"] or u.get("kind") == "cav":
        return False
    return not (u.get("ammo") is not None and u["ammo"] <= 0)


def _missile_rider(tac, e):
    return e is not None and (tac.db.role_of(e) == "missile_cav")


def _live(tac, st, uid):
    u = VI.by_id(tac, st).get(uid)
    return u is not None and tac.alive(u)


def _answered(tac, st, u, eid, now):
    """CMD4 answers the rider, a live MS1 escort covers u, or a CMD5 loan goes to u."""
    try:
        if _mod("twai_cmdcav").answers(tac, eid, now):
            return True
    except Exception:  # noqa: BLE001
        pass
    esc = (tac.__dict__.get("mc_escort") or {}).get(u["id"])
    if esc is not None and _live(tac, st, esc):
        return True
    loans = (tac.__dict__.get("_cmd5") or {}).get("loans") or {}
    return any(isinstance(v, dict) and v.get("to") == u["id"] for v in loans.values())


def _free_riders(tac, st, snap):
    by = VI.by_id(tac, st)
    out = []
    for rid in snap["riders"]:
        e = by.get(rid)
        if e is not None and e.get("men", 0) > 0 and not e.get("routing"):
            out.append(e)
    return out


def _threat(tac, st, snap, u, now, where, radius):
    """The nearest unanswered free rider within radius of where, or None."""
    best = None
    for e in _free_riders(tac, st, snap):
        dd = _d(_p(e), where)
        if dd <= radius and not _answered(tac, st, u, e["id"], now) and (best is None or dd < best[0]):
            best = (dd, e)
    return best[1] if best else None


def _rng(tac, u, rng=None):
    if rng:
        return float(rng)
    d = tac.db.get(u["type"]) or {}
    return float((d.get("missile") or {}).get("range") or u.get("range") or 120)


def _mtype(tac, u):
    if tac.db.role_of(u) == "javelin_inf":
        return "javelin"
    return ((tac.db.get(u["type"]) or {}).get("missile") or {}).get("type")


def _place(u, e, rng):
    """Firing place: the unit when in range, else range minus 10 m towards the target (twai_mcover.firing_place)."""
    dd = _d(_p(u), _p(e))
    if dd <= rng - 5 or dd < 1.0:
        return _p(u)
    k = (rng - 10.0) / dd
    return (e["x"] + (u["x"] - e["x"]) * k, e["z"] + (u["z"] - e["z"]) * k)


def _seg_d(p, a, b):
    vx, vz = b[0] - a[0], b[1] - a[1]
    L2 = vx * vx + vz * vz
    if L2 <= 0:
        return _d(p, a)
    k = max(0.0, min(1.0, ((p[0] - a[0]) * vx + (p[1] - a[1]) * vz) / L2))
    return _d(p, (a[0] + vx * k, a[1] + vz * k))


def _blocker(tac, st, u, e, rng, deg=CMD7_FF_DEG):
    """The own unit that makes a shot at e friendly fire, or None (free target or a clear angle and corridor)."""
    own = [a for a in st["units"] if a.get("side") == "A" and a["id"] != u["id"] and a.get("kind") != "ship"
           and tac.alive(a)]
    pe = _p(e)
    melee = [a for a in own if _d(_p(a), pe) < CMD7_MELEE_M]
    if not melee:
        return None
    p = _place(u, e, rng)
    vx, vz = p[0] - pe[0], p[1] - pe[1]
    lp = math.hypot(vx, vz)
    for a in melee:
        ax, az = a["x"] - pe[0], a["z"] - pe[1]
        la = math.hypot(ax, az)
        if lp < 1e-6 or la < 1e-6:
            return a
        cos = max(-1.0, min(1.0, (vx * ax + vz * az) / (lp * la)))
        if math.degrees(math.acos(cos)) < deg:
            return a
    if _mtype(tac, u) != "arrow":   # javelins and slings: a free corridor; CMD7d: only no own unit right in front
        return _mod("twai_overranks").blocker(tac, st, u, p, e, own, log=True)
    return None


def _ammo_share(m, u):
    a = u.get("ammo")
    if a is None:
        return 1.0
    mx = max(m["amax"].get(u["id"], 0), a)
    m["amax"][u["id"]] = mx
    return a / float(mx) if mx > 0 else 1.0


def _side_spot(tac, spot, center, side):
    """The engine spot moved to line end side (-1 left, +1 right): its lateral offset mirrored when needed."""
    _fwd, lat = tac.axes()
    s0 = (spot[0] - center[0]) * lat[0] + (spot[1] - center[1]) * lat[1]
    cur = 1 if s0 >= 0 else -1
    if cur == side:
        return tuple(spot)
    return (spot[0] - 2 * s0 * lat[0], spot[1] - 2 * s0 * lat[1])


def _record(tac, m, now, u, tier, t, side, why, text=None):
    m["units"][u["id"]] = {"tier": tier, "target": t["id"] if t else None, "side": side, "why": why}
    if text:
        _say(tac, m, (u["id"], tier, t["id"] if t else None), now, text)


def _in_contact(u, foes, contact):
    return any(_d(_p(u), _p(e)) < contact for e in foes)


def pick(tac, st, u, t, spot, foes, rng, center):
    """Hook missile_groups (engage, after the engine pick, before MS3): (target, spot). Never raises."""
    if not CMD7A_ON:
        return t, spot
    try:
        s = _snap(tac, st)
        if s is None or not _ours(tac, s[1], u):
            return t, spot
        return _pick(tac, st, u, t, spot, foes, rng, center, *s)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return t, spot


def relieve_open(tac, st, u, spot, foes, rng, center=None):
    """MTP1 (twai_missiletarget): True when the leader runs its tiers for u this tick and tier 1 (relieve a weak
    sector) has a target for it (the engine spot, else the unit, stands for the firing spot). Never raises."""
    if not CMD7A_ON:
        return False
    try:
        s = _snap(tac, st)
        if s is None or not _ours(tac, s[1], u):
            return False
        m, snap = s
        now, uid = st["tick"], u["id"]
        T = sys.modules.get("twai_tactics")
        contact = getattr(T, "CONTACT", 25.0)
        flank_free = bool(getattr(T, "MISSILE_FLANK_FREE", True))
        rng, spot = _rng(tac, u, rng), (_p(u) if spot is None else spot)
        by = VI.by_id(tac, st)
        l1w = [by[a] for a in snap["l1w"] if a in by and tac.alive(by[a])]
        rest, shot = _resting(tac, m, uid, now), _shot(tac, m, uid, now)
        for e in foes:
            if e.get("visible") is False or e.get("routing") or e.get("men", 1) <= 0 or e["id"] in rest:
                continue
            if not (_d(_p(e), spot) < rng + 60 or (flank_free and _d(_p(e), _p(u)) < rng + 120)):
                continue
            if any(_d(_p(e), _p(a)) < contact * 1.4 for a in l1w) and _blocker(tac, st, u, e, rng, _deg(e, shot)) is None:
                return True
        return False
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def _pick(tac, st, u, t, spot, foes, rng, center, m, snap):
    now, uid = st["tick"], u["id"]
    m["off"].pop(uid, None)
    if t is not None and _missile_rider(tac, t):
        _record(tac, m, now, u, 4, t, None, "enemy missile rider")
        return t, spot
    hot = _threat(tac, st, snap, u, now, _p(u), CMD7_THREAT_M)
    if hot is not None:   # safety first: hands off, an ask for cover
        m["off"][uid] = now
        m["asks"].append({"unit": uid, "rider": hot["id"], "text": "%s needs cover from %s" % (uid, hot["id"])})
        _say(tac, m, ("ask", uid, hot["id"]), now, "%s needs cover from %s" % (uid, hot["id"]))
        return t, spot
    T = sys.modules.get("twai_tactics")
    contact = getattr(T, "CONTACT", 25.0)
    rng = _rng(tac, u, rng)
    # firing spot: the focus line end
    _fwd, lat = tac.axes()
    s0 = (spot[0] - center[0]) * lat[0] + (spot[1] - center[1]) * lat[1]
    cur = m["side"].get(uid, 1 if s0 >= 0 else -1)
    focus = snap["focus"]
    want = {"left": -1, "right": 1}.get(focus, cur)
    if want != cur:
        new = _side_spot(tac, spot, center, want)
        if (snap["centre_contact"] == 0 and not _in_contact(u, foes, contact)
                and _threat(tac, st, snap, u, now, new, float(_mod("twai_mcover").MC_THREAT_CAV_M)) is None):
            cur = m["side"][uid] = want   # only a leader's side change is remembered; else the engine side
            m["walk"][uid] = (now, new)
            _say(tac, m, ("walk", uid, focus), now, "%s walks to the %s end (focus %s, %s)" % (
                uid, focus, focus, snap["why"]))
    spot = _side_spot(tac, spot, center, cur)
    side = "left" if cur < 0 else "right"
    w = m["walk"].get(uid)
    if w is not None:
        if _d(_p(u), w[1]) <= CMD7_WALK_M or now - w[0] >= CMD7_WALK_S:
            m["walk"].pop(uid, None)
        else:
            _record(tac, m, now, u, 0, None, side, "walks to the %s end" % side)
            return None, spot
    # target: strict tiers
    flank_free = bool(getattr(T, "MISSILE_FLANK_FREE", True))
    SP = sys.modules.get("twai_startplan")
    sp_on = bool(getattr(T, "STARTPLAN_ON", False)) and SP is not None

    def reach(e):
        return _d(_p(e), spot) < rng + 60 or (flank_free and _d(_p(e), _p(u)) < rng + 120)

    def key(e):
        return _d(_p(e), spot) - (SP.missile_focus_m(tac, u, e, foes) if sp_on else 0.0)   # EL6: fire on elephants

    rest = _resting(tac, m, uid, now)
    shot = _shot(tac, m, uid, now)
    pv = m["pt"].get(uid)
    for x in (t, VI.by_id(tac, st).get(pv[1]) if pv and pv[1] and pv[0] < now else None):
        if x is not None and x["id"] not in rest and _blocker(tac, st, u, x, rng, _deg(x, shot)) is not None:
            rest = _refuse(tac, st, m, u, x, rng, now, _deg(x, shot))   # the engine pick or the last shot fails
    cands = [e for e in foes if e.get("visible") is not False and not e.get("routing") and e.get("men", 1) > 0
             and e["id"] not in rest and reach(e) and _blocker(tac, st, u, e, rng, _deg(e, shot)) is None]
    by_c = {e["id"]: e for e in cands}
    rp = m["repl"].get(uid)
    if rp is not None and now - rp[1] < _keep_s() and rp[0] in by_c:   # a replacement is kept like an MS3 target
        return _chose(tac, m, now, u, 5, by_c[rp[0]], side, "replacement kept"), spot
    m["repl"].pop(uid, None)
    by = VI.by_id(tac, st)
    l1w = [by[a] for a in snap["l1w"] if a in by and tac.alive(by[a])]
    ba2 = _ba2_targets(tac, st, snap)
    tiers = (
        (1, [e for e in cands if any(_d(_p(e), _p(a)) < contact * 1.4 for a in l1w)]),
        (2, [e for e in cands if e["id"] in snap["soft"] or e["id"] in ba2]),
        (3, [e for e in cands if snap["eff"] is not None and snap["sec"].get(e["id"]) == snap["eff"]]))
    tiers = _mod("twai_cmdskirm").duel_tiers(tac, st, u, cands, tiers)   # CMD7b: tier 6 duel after soften
    low = _ammo_share(m, u) < CMD7_AMMO_LOW
    for tier, pool in tiers:
        if not pool or (low and tier > 1):
            continue
        n = min(pool, key=lambda e: (key(e), e["id"]))
        why = _why(snap, tier, n)
        return _chose(tac, m, now, u, tier, n, side, why, "%s shoots %s (%s)" % (uid, n["id"], why)), spot
    if t is not None and t["id"] in rest:   # the engine pick rests: a stable replacement or none (to the flank)
        n = min(cands, key=lambda e: (key(e), e["id"])) if cands else None
        if n is not None:
            m["repl"][uid] = (n["id"], now)
        return _chose(tac, m, now, u, 5, n, side, "replaces %s" % t["id"]), spot
    return _chose(tac, m, now, u, 4, t, side, "engine pick" + (", ammunition low" if low else "")), spot


def _keep_s():
    return float(getattr(sys.modules.get("twai_missilestick"), "MS3_KEEP_S", 10))


def _chose(tac, m, now, u, tier, t, side, why, text=None):
    """Record the pick of this tick (guard reads it) and return the target."""
    _record(tac, m, now, u, tier, t, side, why, text)
    m["pt"][u["id"]] = (now, t["id"] if t else None)
    return t


def _resting(tac, m, uid, now):
    r = m["rest"].get(uid) or {}
    for eid in [e for e, until in r.items() if now >= until or now < until - 10 * CMD7_REST_S]:
        r.pop(eid, None)
    return set(r)


def _shot(tac, m, uid, now):
    """The target the unit was given by the last step (guard's final answer), or None."""
    sh = m["shot"].get(uid)
    if not sh or not 0 < now - sh[0] <= max(CMD7_FRESH_S, _mod("twai_gamespeed").window(tac, CMD7_FRESH_S, now)):
        return None
    return sh[1]


def _deg(e, shot):
    """Hysteresis: the target already shot is kept down to CMD7_KEEP_DEG, a new one needs CMD7_FF_DEG."""
    return CMD7_KEEP_DEG if e is not None and e["id"] == shot else CMD7_FF_DEG


def _refuse(tac, st, m, u, t, rng, now, deg=CMD7_FF_DEG):
    """Rest target t for shooter u (CMD7_REST_S, longer at fast forward by the SPD1 window); the resting set."""
    hold = max(CMD7_REST_S, _mod("twai_gamespeed").window(tac, CMD7_REST_S, now))
    m["rest"].setdefault(u["id"], {})[t["id"]] = now + hold
    a = _blocker(tac, st, u, t, rng, deg)
    _say(tac, m, ("refuse", u["id"], t["id"]), now, "%s refuses %s (own %s in the line of fire), to the flank" % (
        u["id"], t["id"], a["id"] if a else "-"))
    return _resting(tac, m, u["id"], now)


def _why(snap, tier, e):
    s = snap["sec"].get(e["id"])
    if tier == 1:
        w = s if s in snap["weak"] else (snap["weak"][0] if snap["weak"] else s)
        return "relieve %s, weak %s" % (w, _r(snap["ratio"].get(w)))
    if tier == 2:
        return "soften %s, %s" % (s, snap["tasks"].get(s) or "block")
    if tier == 6:   # CMD7b
        return "duel %s" % (s or "-")
    return "main %s, %s" % (s, _r(snap["ratio"].get(s), "%.1f"))


def _ba2_targets(tac, st, snap):
    """Targets of BA2 block members in a pin or break sector (map at most BA2_HELD_S old)."""
    m = tac.__dict__.get("_ba2")
    if not isinstance(m, dict) or not m.get("map"):
        return set()
    now = st["tick"]
    held = float(getattr(sys.modules.get("twai_blocktarget"), "BA2_HELD_S", 3))
    win = max(held, _mod("twai_gamespeed").window(tac, held, now))
    if not 0 <= now - (m.get("tick") or 0) <= win:
        return set()
    return {e for e in m["map"].values() if e and snap["tasks"].get(snap["sec"].get(e)) in FLANK_TASKS}


def guard(tac, st, u, t, spot):
    """Hook missile_groups (engage, after MS3): the target, or None when the shot would hit own men. Never raises."""
    if not CMD7A_ON or t is None:
        return t
    try:
        s = _snap(tac, st)
        if s is None or not _ours(tac, s[1], u):
            return t
        m, now = s[0], st["tick"]
        r = _guard(tac, st, u, t, m, now)
        m["shot"][u["id"]] = (now, r["id"] if r else None)   # the target shot this tick (keep angle next tick)
        return r
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return t


def _guard(tac, st, u, t, m, now):
    if m["off"].get(u["id"]) == now or _missile_rider(tac, t):
        return t
    rng = _rng(tac, u)
    shot = _shot(tac, m, u["id"], now)
    if t["id"] not in _resting(tac, m, u["id"], now):
        if _blocker(tac, st, u, t, rng, _deg(t, shot)) is None:
            return t
        _refuse(tac, st, m, u, t, rng, now, _deg(t, shot))   # e.g. MS3's kept target: it rests, the pick shoots
    pt = m["pt"].get(u["id"])
    alt = VI.by_id(tac, st).get(pt[1]) if pt and pt[0] == now and pt[1] and pt[1] != t["id"] else None
    if alt is not None and _blocker(tac, st, u, alt, rng, _deg(alt, shot)) is None:
        if (m["repl"].get(u["id"]) or (None,))[0] != alt["id"]:
            m["repl"][u["id"]] = (alt["id"], now)
        _record(tac, m, now, u, 5, alt, (m["units"].get(u["id"]) or {}).get("side"), "replaces %s" % t["id"])
        return alt
    _record(tac, m, now, u, 0, None, (m["units"].get(u["id"]) or {}).get("side"), "refuses %s" % t["id"])
    return None
