"""twai_cmdeleph.py - CMD9a (Plan_CMD9.md, owner delegated 24.11.): the elephant leader commits by the sector goal.
The leader writes no groups of its own: it bends the EL2 pick, timing and exit in twai_elshock (E1, EL2, EL3, EL4
keep the last word). It also holds the shared commit rule that CMD9b (twai_cmdchar) reads.

commit(tac, st, board, kind): pure (no memory, no switch), kind "elephants" or "chariots". None (hands off) unless the
board has a CMD2 goal, phase engage, goal not "save the army" or "pursue", the formation has members and its CMD2
task is not "held (...)" (CMD2b). Else (sector or None, why):
  task "break <s>": s when it holds a target the formation may take (elephants: living enemy foot that is no pike;
  chariots: any living enemy but pikes, hoplites and elephants), else the centre by the same test, else None.
  task "hold" or "wait": the weakest weak sector (CMD2 hold or delay, cls_stable weak, contact, own line 1, as
  CMD6a), else the effective main with contact (CMD2 main with an enemy and own line 1), else None.
Decision (CMD1 extension update(tac, st, board), twai_command.EXTENSIONS before twai_cmdline): commit for
"elephants" with the CMD6a hysteresis (a new sector is used after CMD9_FOCUS_S, a used one kept CMD9_KEEP_S, dropped
at once when it holds no target any more). board["large"]["elephants"] = {"sector", "since", "why", "units": {uid:
{"gate", "bonus", "worn"}}} (units: the hooks' records since the last update). Memory tac._cmd1["cmd9a"]: hysteresis,
the elephant contact and charge clocks, the fight_on clock, the snapshot.
Hooks in twai_elshock (read the last tick's snapshot, at most CMD9_FRESH_S old or the SPD1 window of the last two
steps, same board object; field battle, phase engage, a member of the formation "elephants"; never raise):
  veto (EL2 pick loop, after bound): (a) free enemy missile or javelin foot (touching no own unit, not the elephant);
    (b) worn (twai_elshock.about_to_break rest: H1 break 50+) and CMD9_WORN_UNITS own non-elephant units within
    CMD9_WORN_M of the target; (c) timing: a fresh charge (never in contact, or CMD9_FRESH_GAP_S without contact)
    needs a bound target (an own unit touching it) or one soon (an own melee unit within EL4_SOON_M, approaching);
    a target in the commit sector also needs own line 1 contact there. Open under "break the stand-off" and after
    CMD9_OPEN_S of fight_on without contact or charge.
  bonus (EL2 scale, 1.0 = 30 m): commit sector +5; an enemy of an open CMD3 request (not answered, harm_s at most
    CMD9_REQ_HARM_S, request unit within EL2_HELP_M of the elephant) +6; the threat of a live CMD5 loan +4.
  gate (in one, after the pick): no target and the own veto emptied the pick: before fight_on it keeps its plan place
    ([]); with fight_on it walks CMD9_BEHIND_M behind the commit sector's line 1 unit nearest the enemy (EL2 follow
    run and walk marks). Worn, no target, fight_on: parks CMD9_PARK_M from every own unit, CMD9_PARK_BEHIND_M behind
    line 1 on the outer side of the commit sector (walk). Else None (EL2 as before).
  exit_away (after E1 exit_point): the 12 E1 directions with the enemy terms unchanged plus own units (not the
    elephant): -200 per own unit within 22 m of the way out, -max(0, 60 - d) per own unit near the point.
Log "CMD9a: elephants commit right (break, strong 1.6)", "CMD9a: A1.9 waits behind A1.4 (right no contact)",
"CMD9a: A1.9 skips E1.12 (free skirmishers)", "CMD9a: A1.9 worn: skips E1.3 (own A1.2, A1.5 within 40 m)"; one line
per key per CMD9_SAY_S; one "CMD9a error" line ever. No import of twai_tactics or the elephant modules at load
(sys.modules lookups: twai_elshock imports this module). Switch CMD9A_ON."""
import math
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

CMD9A_ON = True            # owner 17.11.: new switches on
CMD9_FOCUS_S = 10          # a new commit sector must hold this long before it is used (CMD6a, CMD7a)
CMD9_KEEP_S = 20           # a used commit sector is kept at least this long
CMD9_FRESH_S = 2           # the snapshot may be this old, at fast forward the last 2 steps (SPD1, as CMD6a)
CMD9_COMMIT_BONUS = 5.0    # EL2 scale (1.0 = 30 m): a target in the commit sector counts 150 m nearer
CMD9_REQ_BONUS = 6.0       # an enemy of an open CMD3 request ...
CMD9_REQ_HARM_S = 10       # ... that harms the request unit this fast (harm_s at most this)
CMD9_LOAN_BONUS = 4.0      # the threat of a live CMD5 loan
CMD9_FRESH_GAP_S = 20      # a charge after this long without elephant contact is a fresh charge (timing gate)
CMD9_OPEN_S = 45           # fight_on this long without contact or charge: the timing gate opens (no idle elephant)
CMD9_BEHIND_M = 30.0       # the wait point: this far behind the commit sector's line 1 unit nearest the enemy
CMD9_WORN_M = 40.0         # guessed: a worn elephant takes no target with own units this close to it ...
CMD9_WORN_UNITS = 2        # ... at least this many (rampage proxy)
CMD9_EXIT_LANE_M = 22.0    # an own unit this close to the way out costs CMD9_EXIT_WAY
CMD9_EXIT_WAY = 200.0
CMD9_EXIT_NEAR_M = 60.0    # an own unit nearer the exit point than this costs (60 - d)
CMD9_PARK_M = 60.0         # guessed: a worn elephant without a target parks this far from every own unit ...
CMD9_PARK_BEHIND_M = 30.0  # ... this far behind line 1 on the outer side of the commit sector
CMD9_PARK_STEP_M = 10.0    # the park point moves outwards in these steps ...
CMD9_PARK_MAX_M = 200.0    # ... at most this far
CMD9_LOG_S = 60            # periodic commit log
CMD9_SAY_S = 30            # one line per key per this many seconds

SECTORS = ("left", "centre", "right")
OFF_GOALS = ("save the army", "pursue")
WEAK_TASKS = ("hold", "delay")
SKIRMISH = ("missile_inf", "javelin_inf")
STANDOFF = "break the stand-off"
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _r(x, f="%.2f"):
    return f % x if isinstance(x, (int, float)) else "-"


def _reach():
    T = sys.modules.get("twai_tactics")
    return float(getattr(T, "CONTACT", 25.0)) * float(getattr(sys.modules.get("twai_elephant"), "CONTACT_K", 1.4))


def _err(tac, e):
    try:
        if not tac.__dict__.get("_cmd9aerr"):
            tac.__dict__["_cmd9aerr"] = True
            tac.log("CMD9a error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _mem(tac, now):
    """tac._cmd1["cmd9a"] (created by update only, under CMD1)."""
    c1 = tac.__dict__.get("_cmd1")
    if not isinstance(c1, dict):
        return None
    m = c1.get("cmd9a")
    if not isinstance(m, dict) or "used" not in m or (m.get("tick") is not None and now < m["tick"]):
        m = c1["cmd9a"] = {"tick": None, "used": [None, None], "cand": None, "said": {}, "last_log": None,
                           "snap": None, "field": None, "units": {}, "contact": {}, "charge": {}, "fight0": None,
                           "veto": {}, "run": {}}
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD9_SAY_S:
        m["said"][key] = now
        tac.log("CMD9a: " + text)


def hold(m, raw, now, valid, focus_s=CMD9_FOCUS_S, keep_s=CMD9_KEEP_S):
    """Commit hysteresis (CMD6a rule) on m["used"] / m["cand"]. Returns (used sector, changed)."""
    used, since = m["used"]
    lost = used is not None and not valid(used)
    if lost:   # the sector holds no target any more: the commit ends at once
        used, since = None, None
        m["used"] = [None, None]
    if raw == used:
        m["cand"] = None
        return used, lost
    c = m["cand"]
    if c is None or c[0] != raw:
        c = m["cand"] = [raw, now]
    if now - c[1] >= focus_s and (used is None or since is None or now - since >= keep_s):
        m["used"], m["cand"] = [raw, now], None
        return raw, True
    return used, lost


# ---------------------------------------------------------------- the shared commit rule (pure)
def takes(tac, st, board, s, kind):
    """True when sector s holds a living enemy the formation kind may take."""
    ES, EL = _mod("twai_elshock"), _mod("twai_elephant")
    by = VI.by_id(tac, st)
    for eid in ((board["sectors"].get(s) or {}).get("enemy") or ()):
        e = by.get(eid)
        if e is None or e.get("men", 0) <= 0 or e.get("routing") or ES.is_pike(tac, e) or EL.is_elephant(tac, e):
            continue
        if kind == "elephants" and ES.is_cav(tac, e):
            continue
        return True
    return False


def commit(tac, st, board, kind):
    """(sector or None, why) of formation kind, or None when the leader is inactive. No side effects."""
    goal = board.get("goal") if isinstance(board, dict) else None
    if not isinstance(goal, dict) or getattr(tac, "phase", None) != "engage" or goal.get("army") in OFF_GOALS:
        return None
    F = (board.get("formations") or {}).get(kind) or {}
    task = str((goal.get("formations") or {}).get(kind) or "")
    if not F.get("members") or not task or task.startswith("held"):
        return None
    secs = board["sectors"]

    def label(s, head):
        S = secs.get(s) or {}
        return "%s, %s %s" % (head, S.get("cls_stable") or S.get("cls") or "-", _r(S.get("ratio"), "%.1f"))

    if task.startswith("break"):
        s = task[6:].strip()
        if s in SECTORS and takes(tac, st, board, s, kind):
            return s, label(s, "break")
        if takes(tac, st, board, "centre", kind):
            return "centre", label("centre", "break, centre")
        return None, "break, no target"
    if task in ("hold", "wait"):
        CG = _mod("twai_cmdgoal")
        tasks = goal.get("sectors") or {}

        def has_line1(s):
            return s in SECTORS and CG._line1_in(board, s)

        weak = [s for s in SECTORS if tasks.get(s) in WEAK_TASKS and (secs.get(s) or {}).get("cls_stable") == "weak"
                and (secs.get(s) or {}).get("contact") and has_line1(s)]
        if weak:
            weak.sort(key=lambda s: secs[s].get("ratio") if secs[s].get("ratio") is not None else 0.0)
            return weak[0], label(weak[0], task + ", weak")
        main = goal.get("main")
        if has_line1(main) and (secs.get(main) or {}).get("enemy") and (secs.get(main) or {}).get("contact"):
            return main, label(main, task + ", main")
        return None, task
    return None, task


def snapshot_parts(tac, st, board):
    """Board reads shared by CMD9a and CMD9b: uid -> sector, line 1 contact per sector, line 1 ids per sector, open
    CMD3 requests [(unit, enemies)] with harm_s at most CMD9_REQ_HARM_S, live CMD5 loan threats, free enemy riders."""
    secs, forms = board["sectors"], board["formations"]
    sec = {}
    for s in SECTORS:
        for uid in list((secs.get(s) or {}).get("own") or ()) + list((secs.get(s) or {}).get("enemy") or ()):
            sec[uid] = s
    l1, l1c = {}, {}
    for uid, v in ((forms.get("line1") or {}).get("units") or {}).items():
        s = (v or {}).get("sector")
        l1.setdefault(s, []).append(uid)
        l1c[s] = bool(l1c.get(s) or (v or {}).get("contact"))
    reqs = []
    for r in ((board.get("msgs") or {}).get("requests")) or ():
        if isinstance(r, dict) and not r.get("answered") and r.get("harm_s") is not None \
                and r["harm_s"] <= CMD9_REQ_HARM_S:
            reqs.append((r.get("unit"), set(r.get("enemies") or ())))
    loans = {v.get("threat") for v in ((tac.__dict__.get("_cmd5") or {}).get("loans") or {}).values()
             if isinstance(v, dict) and v.get("threat")}
    riders = [r.get("id") for s in SECTORS for r in ((secs.get(s) or {}).get("free_riders") or ())]
    return {"sec": sec, "l1": l1, "l1c": l1c, "reqs": reqs, "loans": loans, "riders": riders}


# ---------------------------------------------------------------- decision (once per tick)
def _clocks(tac, st, m, members, now):
    """Elephant contact and charge clocks (E1 record target, after this tick's groups) and the fight_on clock
    (twai_elephant fight_on formula)."""
    EL = _mod("twai_elephant")
    reach = _reach()
    own, foes = tac.own(st), tac.foes(st)
    rec = getattr(getattr(tac, "eleph", None), "rec", None) or {}
    for u in own:
        if u["id"] in members and any(EL.touching(u, e, reach) for e in foes):
            m["contact"][u["id"]] = now
        if u["id"] in members and (rec.get(u["id"]) or {}).get("t"):   # a started charge (not one EL3 refused)
            m["charge"][u["id"]] = now
    fight_on = any(not EL.is_elephant(tac, a) and any(_d(a, e) < reach for e in foes) for a in own)
    if not fight_on:
        m["fight0"] = None
    elif m["fight0"] is None:
        m["fight0"] = now


def _decide(tac, st, board, m, now):
    members = set(((board["formations"].get("elephants") or {}).get("members")) or ())
    _clocks(tac, st, m, members, now)
    raw = commit(tac, st, board, "elephants")
    if raw is None:
        m["used"], m["cand"] = [None, None], None
        return None
    sector, _ch = hold(m, raw[0], now, lambda s: s in SECTORS and takes(tac, st, board, s, "elephants"))
    why = raw[1] if sector == raw[0] else ("kept" if sector else raw[1])
    changed = sector != m.get("logged")
    if changed or m["last_log"] is None or now - m["last_log"] >= CMD9_LOG_S:
        m["last_log"], m["logged"] = now, sector
        tac.log("CMD9a: elephants commit %s" % ("%s (%s)" % (sector, why) if sector else "none (%s)" % why))
    large = {"sector": sector, "since": m["used"][1] if sector else None, "why": why, "units": m["units"]}
    m["units"] = {}
    snap = snapshot_parts(tac, st, board)
    snap.update(tick=now, large=large, sector=sector, why=why, members=members,
                standoff=(board.get("goal") or {}).get("army") == STANDOFF)
    return snap


def update(tac, st, board):
    """CMD1 extension: the elephant leader's commit sector of this tick on board["large"]["elephants"]."""
    if not CMD9A_ON or not isinstance(board, dict):
        return None
    try:
        now = board["tick"]
        m = _mem(tac, now)
        if m is None:
            return None
        m["tick"], m["snap"] = now, None
        snap = _decide(tac, st, board, m, now)
        if snap is None:
            m["units"] = {}
            return None
        m["snap"] = snap
        board.setdefault("large", {})["elephants"] = snap["large"]
        return snap["large"]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- hooks
def _snap(tac, st, key="cmd9a", kind="elephants", fresh=CMD9_FRESH_S):
    """(memory, the last tick's decision) or None (no snapshot, stale or foreign board, not engage, no field)."""
    c1 = tac.__dict__.get("_cmd1")
    m = c1.get(key) if isinstance(c1, dict) else None
    snap = m.get("snap") if isinstance(m, dict) else None
    if not snap:
        return None
    now = st["tick"]
    if not m["field"] or m["field"][0] != now:   # once per tick: field battle, freshness window (SPD1)
        m["field"] = (now, bool(_mod("twai_command").field(tac)), _mod("twai_gamespeed").window(tac, fresh, now))
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or (b.get("large") or {}).get(kind) is not snap["large"] \
            or not 0 <= now - snap["tick"] <= m["field"][2]:
        return None
    if getattr(tac, "phase", None) != "engage" or not m["field"][1]:
        return None
    return m, snap


def _rec(m, uid):
    return m["units"].setdefault(uid, {"gate": None, "bonus": {}, "worn": False})


def _mark(m, uid, now, why, timing=False):
    v = m["veto"].get(uid)
    if v is None or v[0] != now:
        v = m["veto"][uid] = [now, None, None]
    if timing and v[1] is None:
        v[1] = why
    v[2] = why


def gate_state(m, snap, uid, now):
    """'open (...)' or 'closed' for elephant uid's fresh charge."""
    last = m["contact"].get(uid)
    if last is not None and now - last < CMD9_FRESH_GAP_S:
        return "open (in the fight)"
    if snap["standoff"]:
        return "open (stand-off)"
    f0 = m["fight0"]
    if f0 is not None and now - max(f0, last if last is not None else -INF, m["charge"].get(uid, -INF)) >= CMD9_OPEN_S:
        return "open (%d s idle)" % CMD9_OPEN_S
    return "closed"


def veto(tac, st, u, e, bound):
    """True: EL2 pick skips enemy e for elephant u (free skirmishers, worn near own units, timing)."""
    if not CMD9A_ON:
        return False
    try:
        x = _snap(tac, st)
        if x is None or u["id"] not in x[1]["members"]:
            return False
        return _veto(tac, st, x[0], x[1], u, e, bound)
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return False


def _veto(tac, st, m, snap, u, e, bound):
    ES, EL = _mod("twai_elshock"), _mod("twai_elephant")
    now, uid, eid = st["tick"], u["id"], e["id"]
    reach = _reach()
    rec = _rec(m, uid)
    if tac.db.role_of(e) in SKIRMISH and not bound and not EL.touching(u, e, reach):
        _mark(m, uid, now, "free skirmishers")
        _say(tac, m, ("skirm", uid, eid), now, "%s skips %s (free skirmishers)" % (uid, eid))
        return True
    own = tac.own(st)
    rec["worn"] = bool(ES.about_to_break(tac, u, rest=True))
    if rec["worn"]:
        near = [a["id"] for a in own if a["id"] != uid and not EL.is_elephant(tac, a) and _d(a, e) <= CMD9_WORN_M]
        if len(near) >= CMD9_WORN_UNITS:
            _mark(m, uid, now, "worn")
            _say(tac, m, ("worn", uid, eid), now, "%s worn: skips %s (own %s within %d m)" % (
                uid, eid, ", ".join(sorted(near)), CMD9_WORN_M))
            return True
    g = rec["gate"] = gate_state(m, snap, uid, now)
    if g != "closed":
        return False
    if not bound:
        E4 = sys.modules.get("twai_elchain")
        soon_m = float(getattr(E4, "EL4_SOON_M", 40.0))
        soon = [a for a in own if a["id"] != uid and _d(a, e) <= soon_m and tac.approaching(a, e)
                and (E4.melee_mate(tac, a, u) if E4 is not None else not EL.is_elephant(tac, a))]
        if not soon:
            _mark(m, uid, now, "%s not bound" % eid, timing=True)
            return True
    s = snap["sec"].get(eid)
    if s is not None and s == snap["sector"] and not snap["l1c"].get(s):
        _mark(m, uid, now, "%s no contact" % s, timing=True)
        return True
    return False


def bonus(tac, st, u, e):
    """Extra EL2 value (1.0 = 30 m) for enemy e: commit sector, open CMD3 request, live CMD5 loan threat."""
    if not CMD9A_ON:
        return 0.0
    try:
        x = _snap(tac, st)
        if x is None or u["id"] not in x[1]["members"]:
            return 0.0
        m, snap = x
        eid, v = e["id"], 0.0
        if snap["sector"] is not None and snap["sec"].get(eid) == snap["sector"]:
            v += CMD9_COMMIT_BONUS
        by = VI.by_id(tac, st)
        help_m = float(getattr(sys.modules.get("twai_elshock"), "EL2_HELP_M", 150.0))
        if any(eid in en and by.get(ru) is not None and _d(by[ru], u) <= help_m for ru, en in snap["reqs"]):
            v += CMD9_REQ_BONUS
        if eid in snap["loans"]:
            v += CMD9_LOAN_BONUS
        if v:
            _rec(m, u["id"])["bonus"][eid] = v
        return v
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return 0.0


def _wait(tac, st, m, snap, u, why):
    """Move or halt CMD9_BEHIND_M behind the commit sector's line 1 unit nearest the enemy, or None."""
    ES = _mod("twai_elshock")
    s = snap["sector"]
    by, foes = VI.by_id(tac, st), [e for e in tac.foes(st) if not ES.is_cav(tac, e)]
    mine = [by[a] for a in snap["l1"].get(s, ()) if a in by and tac.alive(by[a])] if s else []
    if not mine or not foes:
        return None
    a, e = min(((a, min(foes, key=lambda f: _d(a, f))) for a in mine), key=lambda p: _d(p[0], p[1]))
    d = _d(a, e)
    dx, dz = ((a["x"] - e["x"]) / d, (a["z"] - e["z"]) / d) if d > 1e-6 else (0.0, -1.0)
    p = (a["x"] + dx * CMD9_BEHIND_M, a["z"] + dz * CMD9_BEHIND_M)
    uid, now = u["id"], st["tick"]
    gap = math.hypot(u["x"] - p[0], u["z"] - p[1])
    _say(tac, m, ("wait", uid, a["id"]), now, "%s waits behind %s (%s)" % (uid, a["id"], why))
    tac.notes[uid] = "Elephant CMD9 waits behind %s" % a["id"]
    name = "Elephant EL2 CMD9 waits behind %s" % a["id"]
    if gap < ES.EL2_FOLLOW_NEAR_M:
        return {"name": name, "units": [uid], "task": "halt"}
    if gap > ES.EL2_FOLLOW_RUN_M:   # EL2 follow marks: run above, walk below, keep the state between
        m["run"][uid] = True
    elif gap < ES.EL2_FOLLOW_WALK_M:
        m["run"][uid] = False
    return {"name": name, "units": [uid], "task": "move", "to": list(p), "shape": "free",
            "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": bool(m["run"].get(uid))}


def _park(tac, st, m, snap, u):
    """Walk to a point CMD9_PARK_BEHIND_M behind line 1 on the outer side of the commit sector, CMD9_PARK_M from
    every own unit (outwards in CMD9_PARK_STEP_M steps), or None."""
    fwd, lat = tac.axes()
    ax, az = tac.anchor
    own = [a for a in tac.own(st) if a["id"] != u["id"]]
    line1 = [a for a in own if tac.roles.get(a["id"]) == "line1"] or own
    if not line1:
        return None
    lats = [(a["x"] - ax) * lat[0] + (a["z"] - az) * lat[1] for a in line1]
    fw = sum((a["x"] - ax) * fwd[0] + (a["z"] - az) * fwd[1] for a in line1) / len(line1)
    s = snap["sector"]
    ul = (u["x"] - ax) * lat[0] + (u["z"] - az) * lat[1]
    side = -1.0 if s == "left" else 1.0 if s == "right" else (-1.0 if ul < 0 else 1.0)
    end = min(lats) if side < 0 else max(lats)
    p, k = None, 0.0
    while k <= CMD9_PARK_MAX_M:
        lt, f = end + side * k, fw - CMD9_PARK_BEHIND_M
        p = (ax + lat[0] * lt + fwd[0] * f, az + lat[1] * lt + fwd[1] * f)
        if all(math.hypot(a["x"] - p[0], a["z"] - p[1]) >= CMD9_PARK_M for a in own):
            break
        k += CMD9_PARK_STEP_M
    try:
        p = tac.clamp_to_map(p, margin=40.0)
    except Exception:  # noqa: BLE001
        pass
    uid = u["id"]
    _say(tac, m, ("park", uid), st["tick"], "%s worn, no target: parks away from own units at (%.0f, %.0f)" % (
        uid, p[0], p[1]))
    tac.notes[uid] = "Elephant CMD9 worn: parks away from own units"
    return {"name": "Elephant EL2 CMD9 parks %s" % uid, "units": [uid], "task": "move", "to": list(p),
            "shape": "free", "positions": [{"unit": uid, "x": p[0], "z": p[1]}], "run": False}


def gate(tac, st, u, t, fight_on, own, em):
    """After the EL2 pick in one(): None (EL2 goes on) or the elephant's group list (plan place, wait or park)."""
    if not CMD9A_ON:
        return None
    try:
        x = _snap(tac, st)
        if x is None or u["id"] not in x[1]["members"]:
            return None
        m, snap = x
        uid, now = u["id"], st["tick"]
        if t is not None:   # EL2 goes on (the charge clock is stamped by update once the charge started)
            return None
        worn = bool(_mod("twai_elshock").about_to_break(tac, u, rest=True))
        _rec(m, uid)["worn"] = worn
        if worn and fight_on:
            g = _park(tac, st, m, snap, u)
            return [g] if g is not None else None
        v = m["veto"].get(uid)
        if not v or v[0] != now:
            return None
        if not fight_on:
            tac.notes[uid] = "Elephant CMD9: keeps its plan place (%s)" % (v[1] or v[2])
            return []
        g = _wait(tac, st, m, snap, u, v[1] or v[2])
        return [g] if g is not None else None
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return None


def exit_away(tac, st, u, t, foes, own, p):
    """E1 exit_point re-scored with own units (enemy terms unchanged); p when inactive."""
    if not CMD9A_ON:
        return p
    try:
        x = _snap(tac, st)
        if x is None or u["id"] not in x[1]["members"]:
            return p
        EL = _mod("twai_elephant")
        mates = [a for a in own if a["id"] != u["id"] and not a.get("routing")]
        best, bv = None, -1e18
        for k in range(12):
            a = math.radians(30.0 * k)
            dx, dz = math.sin(a), math.cos(a)
            q = (u["x"] + dx * EL.EL_EXIT_M, u["z"] + dz * EL.EL_EXIT_M)
            v = 0.0
            for e in foes:   # E1 exit_point, unchanged
                ex, ez = e["x"] - u["x"], e["z"] - u["z"]
                along = ex * dx + ez * dz
                if 0.0 < along < EL.EL_EXIT_M + 20.0 and abs(ex * dz - ez * dx) < 22.0:
                    v -= 200.0
                v -= max(0.0, 90.0 - math.hypot(e["x"] - q[0], e["z"] - q[1]))
            for b in mates:   # CMD9a: own units on the way out and near the point
                bx, bz = b["x"] - u["x"], b["z"] - u["z"]
                along = bx * dx + bz * dz
                if 0.0 < along < EL.EL_EXIT_M + 20.0 and abs(bx * dz - bz * dx) < CMD9_EXIT_LANE_M:
                    v -= CMD9_EXIT_WAY
                v -= max(0.0, CMD9_EXIT_NEAR_M - math.hypot(b["x"] - q[0], b["z"] - q[1]))
            if t is not None:
                v += 0.2 * (dx * (u["x"] - t["x"]) + dz * (u["z"] - t["z"]))
            if v > bv:
                best, bv = q, v
        try:
            best = tac.clamp_to_map(best, margin=40.0)
        except Exception:  # noqa: BLE001
            pass
        if best is not None and math.hypot(best[0] - p[0], best[1] - p[1]) > 1.0:
            _say(tac, x[0], ("exit", u["id"]), st["tick"], "%s out away from own units at (%.0f, %.0f), not (%.0f, %.0f)"
                 % (u["id"], best[0], best[1], p[0], p[1]))
        return best if best is not None else p
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return p
