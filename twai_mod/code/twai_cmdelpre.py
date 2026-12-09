"""twai_cmdelpre.py - ELP1 (game test 20261206_000910 battle 2): the elephant leader before contact.
A CMD1 extension next to CMD9a (twai_cmdeleph), not a rule layer of its own. CMD9a leads the formation "elephants"
(CMD1b) only in phase engage; E1/EL2 (twai_elephant, twai_elshock) only run in engage and pursuit. Before that a
hammer elephant fell into Tactician.hammer_groups: it walked alone to the hammer wait point (anchor based, 150 m ahead
of the line after TERR1 moved the anchor) and its pre-contact hunt sent it after free missile cavalry. ELP1 closes
that gap with the owner's rules already in EL2 and CMD9a: follow 30 m behind the own line foot, never a free target,
never cavalry, never ahead of the own line front.

Decision (CMD1 extension update(tac, st, board), twai_command.EXTENSIONS right after twai_cmdeleph): field battle,
phase not engage or pursuit (E1 off). Each member of the formation "elephants" gets the own line 1 unit it follows:
the line 1 unit of its board sector nearest to it, else the line 1 unit at its hammer side end (role hammer_left: the
left end, else the right end; no hammer role: the nearest), else none. board["large"]["elephants_pre"] = {"tick",
"phase", "units": {uid: {"sector", "behind"}}} (a sibling key: board["large"]["elephants"] stays CMD9a's object).
Memory tac._cmd1["elp1"] (under CMD1, as CMD9a keeps tac._cmd1["cmd9a"]).
Hook take(tac, st, units, used, groups, foes) in Tactician.hammer_groups (ask the leader, as CMD8a): live phase
not engage or pursuit and the last tick's snapshot (at most ELP1_FRESH_S old or the SPD1 window of the last two
steps, same board object): every member the leader holds leaves the hammer (no wait point, no prey hunt) and gets
one group, always (never handed back):
  self defence: an enemy within ELP1_DEFEND_M or touching it (twai_elephant.touching): attack it (melee, target lost:
    halt), the existing melee rules (ARB3, H2, ...) go on from there;
  else follow: ELP1_BEHIND_M behind its line 1 unit along the army axis (never ahead of the line front: the point is
    clamped to the front-most line 1 unit minus ELP1_BEHIND_M); halt within EL2_FOLLOW_NEAR_M, run above
    EL2_FOLLOW_RUN_M, walk below EL2_FOLLOW_WALK_M (twai_elshock marks, state kept between);
  no line 1 unit: halt.
Group names "Elephant EL2 ELP1 ..." (arbiter row EL2, covered like CMD9a's wait and park groups).
Log once per change of mode or followed unit: "ELP1: A1.9 elephants follow the line behind A1.2 before contact (not the
hammer wait point / no hunt of E1.5)", "ELP1: A1.9 defends itself against E1.5 (21 m) before contact"; one
"ELP1 error" line per battle. No import of twai_tactics or the elephant modules at load. Switch ELP1_ON False: update
and take do nothing, hammer_groups exactly as before."""
import math
import sys

ELP1_ON = True             # owner 17.11.: new switches on
ELP1_BEHIND_M = 30.0       # as EL2_FOLLOW_BEHIND_M and CMD9_BEHIND_M (owner 21.11.: 30 m behind the own line foot)
ELP1_DEFEND_M = 30.0       # self defence: an enemy this close (brief 06.12.)
ELP1_HUNT_M = 220.0        # log only: a missile enemy this close would have been the hammer's pre-contact prey
ELP1_FRESH_S = 2           # the snapshot may be this old (SPD1 window of the last two steps, as CMD9a)
ELP1_STICKY_ON = True      # ELP1 fix 09.12. (village sim Beneventum): the followed unit is kept while it fits, the halt
#                            has a band (halt below EL2_FOLLOW_NEAR_M, move again only above EL2_FOLLOW_WALK_M); off: as before
ELP1_KEEP_K = 0.7          # guess 09.12.: another line 1 unit is followed only when it is nearer than this x the kept one
ELP1_KEEP_LAT_M = 30.0     # guess 09.12.: hammer side end: the kept one stays while within this many metres of the end

E1_PHASES = ("engage", "pursuit")   # E1/EL2/CMD9a lead the elephants in these phases
HAMMERS = {"hammer_left": -1, "hammer_right": 1}
MISSILE_ROLES = ("missile_inf", "missile_cav", "artillery", "javelin_inf")   # twai_tactics.is_missile


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _new():
    return {"tick": None, "snap": None, "mode": {}, "run": {}, "err": False}


def _get(tac):
    """The ELP1 record in CMD1's memory tac._cmd1["elp1"], or None."""
    c1 = tac.__dict__.get("_cmd1")
    m = c1.get("elp1") if isinstance(c1, dict) else None
    return m if isinstance(m, dict) else None


def _mem(tac, now):
    c1 = tac.__dict__.get("_cmd1")
    if not isinstance(c1, dict):   # CMD1 creates its memory before its extensions run
        c1 = tac.__dict__["_cmd1"] = {}
    m = c1.get("elp1")
    if not isinstance(m, dict) or (m.get("tick") is not None and now < m["tick"]):   # new battle: time went back
        m = c1["elp1"] = _new()
    return m


def _err(tac, e):
    try:
        m = _get(tac)
        if m is None:
            c1 = tac.__dict__.get("_cmd1")
            if not isinstance(c1, dict):
                return
            m = c1["elp1"] = _new()
        if not m.get("err"):
            m["err"] = True
            tac.log("ELP1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _lat(tac, u):
    fwd, lat = tac.axes()
    ax, az = tac.anchor
    return (u["x"] - ax) * lat[0] + (u["z"] - az) * lat[1]


# ---------------------------------------------------------------- decision (CMD1 extension, once per tick)
def _behind(tac, st, board, uid, by, prev=None):
    """(sector, line 1 id the elephant uid follows or None). prev (ELP1 fix 09.12.): the unit followed last tick; it is
    kept while it is still a candidate and the new pick is not clearly better (ELP1_KEEP_K, ELP1_KEEP_LAT_M)."""
    u = by.get(uid)
    forms = board.get("formations") or {}
    s = (((forms.get("elephants") or {}).get("units") or {}).get(uid) or {}).get("sector")
    l1 = [by[a] for a, v in ((forms.get("line1") or {}).get("units") or {}).items() if a in by and tac.alive(by[a])]
    if u is None or not l1:
        return s, None
    mine = [a for a in l1 if (((forms.get("line1") or {}).get("units") or {}).get(a["id"]) or {}).get("sector") == s]
    side = None if mine else HAMMERS.get(tac.roles.get(uid))
    pool = mine or l1
    if side is None:
        best = min(pool, key=lambda a: _d(a, u))
    else:
        best = min(l1, key=lambda a: _lat(tac, a)) if side < 0 else max(l1, key=lambda a: _lat(tac, a))
    old = next((a for a in pool if a["id"] == prev), None) if ELP1_STICKY_ON and prev else None
    if old is not None and old["id"] != best["id"]:   # ELP1 fix 09.12.: hysteresis, no pick flip-flop
        if side is None and _d(best, u) >= ELP1_KEEP_K * _d(old, u):
            best = old
        elif side is not None and abs(_lat(tac, best) - _lat(tac, old)) <= ELP1_KEEP_LAT_M:
            best = old
    return s, best["id"]


def update(tac, st, board):
    """CMD1 extension: the elephant leader's pre-contact decision on board["large"]["elephants_pre"]."""
    if not ELP1_ON or not isinstance(board, dict):
        return None
    try:
        now = board["tick"]
        m = _mem(tac, now)
        m["tick"], m["snap"] = now, None
        if getattr(tac, "phase", None) in E1_PHASES or tac.anchor is None:
            return None
        members = ((board.get("formations") or {}).get("elephants") or {}).get("members") or ()
        if not members:
            return None
        by = st.get("by_id") or {u["id"]: u for u in st["units"]}
        units = {}
        last = m.setdefault("pick", {})   # ELP1 fix 09.12.: the unit followed last tick (kept, as m["run"])
        for uid in members:
            s, a = _behind(tac, st, board, uid, by, last.get(uid))
            units[uid] = {"sector": s, "behind": a}
            last[uid] = a
        snap = {"tick": now, "phase": tac.phase, "units": units}
        m["snap"] = snap
        board.setdefault("large", {})["elephants_pre"] = snap
        return snap
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- hook (Tactician.hammer_groups)
def _snap(tac, st):
    """(memory, snapshot) when the leader holds its members this tick, else None."""
    m = _get(tac)
    snap = m.get("snap") if isinstance(m, dict) else None
    if not snap or getattr(tac, "phase", None) in E1_PHASES:
        return None
    now = st["tick"]
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or (b.get("large") or {}).get("elephants_pre") is not snap:
        return None
    if not 0 <= now - snap["tick"] <= _mod("twai_gamespeed").window(tac, ELP1_FRESH_S, now):
        return None
    return m, snap


def _say(tac, m, uid, key, text):
    if m["mode"].get(uid) != key:
        m["mode"][uid] = key
        tac.log("ELP1: " + text)


def _point(tac, st, a):
    """ELP1_BEHIND_M behind line 1 unit a along the army axis, never ahead of the own line front."""
    fwd, _lat_ = tac.axes()
    ax, az = tac.anchor
    l1 = [x for x in tac.own(st) if tac.roles.get(x["id"]) == "line1" and tac.alive(x)] or [a]
    front = max((x["x"] - ax) * fwd[0] + (x["z"] - az) * fwd[1] for x in l1)
    p = (a["x"] - fwd[0] * ELP1_BEHIND_M, a["z"] - fwd[1] * ELP1_BEHIND_M)
    over = (p[0] - ax) * fwd[0] + (p[1] - az) * fwd[1] - (front - ELP1_BEHIND_M)
    if over > 0:
        p = (p[0] - fwd[0] * over, p[1] - fwd[1] * over)
    return p


def _group(tac, st, m, u, dec, foes):
    EL, ES = _mod("twai_elephant"), _mod("twai_elshock")
    uid = u["id"]
    reach = float(getattr(sys.modules.get("twai_tactics"), "CONTACT", 25.0)) * float(getattr(EL, "CONTACT_K", 1.4))
    near = [e for e in foes if e.get("men", 0) > 0 and not e.get("routing")
            and (_d(u, e) < ELP1_DEFEND_M or EL.touching(u, e, reach))]
    if near:   # self defence: the existing melee rules go on from the contact
        e = min(near, key=lambda f: _d(u, f))
        _say(tac, m, uid, ("defend", e["id"]), "%s defends itself against %s (%d m) before contact" % (
            uid, e["id"], _d(u, e)))
        tac.notes[uid] = "Elephant ELP1: defends itself against %s" % e["id"]
        return {"name": "Elephant EL2 ELP1 defends %s" % uid, "units": [uid], "task": "attack", "target": e["id"],
                "run": True, "melee": True, "on_target_lost": "halt"}
    a = st["by_id"].get(dec.get("behind")) if dec.get("behind") else None
    if a is None or not tac.alive(a):
        _say(tac, m, uid, ("hold",), "%s elephants hold before contact (no own line 1 to follow)" % uid)
        tac.notes[uid] = "Elephant ELP1: holds before contact"
        return {"name": "Elephant EL2 ELP1 holds %s" % uid, "units": [uid], "task": "halt"}
    p = _point(tac, st, a)
    prey = [e for e in foes if e.get("men", 0) > 0 and tac.db.role_of(e) in MISSILE_ROLES
            and _d(u, e) < ELP1_HUNT_M]
    hunt = (" / no hunt of %s" % min(prey, key=lambda f: _d(u, f))["id"]) if prey else ""
    _say(tac, m, uid, ("follow", a["id"]), "%s elephants follow the line behind %s before contact "
         "(not the hammer wait point%s)" % (uid, a["id"], hunt))
    tac.notes[uid] = "Elephant ELP1: follows the line behind %s before contact" % a["id"]
    name = "Elephant EL2 ELP1 follows %s" % a["id"]
    gap = math.hypot(u["x"] - p[0], u["z"] - p[1])
    held = m.setdefault("halt", {})   # ELP1 fix 09.12.: no halt while its line unit walks on; a halted elephant
    walks = ELP1_STICKY_ON and bool(a.get("moving"))   # moves again only beyond EL2_FOLLOW_WALK_M
    if not walks and (gap < ES.EL2_FOLLOW_NEAR_M or (ELP1_STICKY_ON and held.get(uid) and gap <= ES.EL2_FOLLOW_WALK_M)):
        held[uid] = True
        return {"name": name, "units": [uid], "task": "halt"}
    held[uid] = False
    if gap > ES.EL2_FOLLOW_RUN_M:   # EL2 follow marks: run above, walk below, keep the state between
        m["run"][uid] = True
    elif gap < ES.EL2_FOLLOW_WALK_M:
        m["run"][uid] = False
    return {"name": name, "units": [uid], "task": "move", "to": [p[0], p[1]], "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": bool(m["run"].get(uid))}


def take(tac, st, units, used, groups, foes):
    """Hook in hammer_groups: the hammer units the elephant leader does not hold (its members get their group in
    groups and join used). Off, engage, no fresh snapshot or an error: units unchanged. Never raises."""
    if not ELP1_ON or not units:
        return units
    try:
        x = _snap(tac, st)
        if x is None:
            return units
        m, snap = x
        EL = _mod("twai_elephant")
        keep, out = [], []
        for u in units:
            dec = snap["units"].get(u["id"])
            if dec is None or not EL.is_elephant(tac, u):
                keep.append(u)
                continue
            out.append(_group(tac, st, m, u, dec, foes or []))
        groups.extend(out)
        used.update(uid for g in out for uid in g["units"])
        return keep
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return units
