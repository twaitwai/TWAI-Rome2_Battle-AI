"""twai_cmdline.py - CMD6a (Plan_CMD6.md, owner delegated 24.11.): line 1, line 2 and reserve leaders steer by the
sector goal. The leaders write no groups of their own: they bend the existing writers' proposals.

Decision (CMD1 extension point update(tac, st, board), twai_command.EXTENSIONS, last: after the CMD2 goal, the BF1
tasks and the CMD5a loans of this tick; runs only under CMD1_ON). Active only in a field battle (the board exists only
there), phase engage, a CMD2 goal on the board that is not "save the army" or "pursue".
  Effective main: CMD2b's checked main sector (board["goal"]["main"]) when that sector holds an enemy and own line 1
  (twai_cmdgoal._line1_in). CMD2b's fall back (most contact, best ratio, hammer target) can name a sector without own
  line 1; the leaders follow line 1, so they keep this filter on top.
  Weak sectors: CMD2 task hold or delay, cls_stable weak, contact and own line 1 there.
  Line 2 focus: the weak sector with the lowest ratio, else the effective main sector with contact, else none.
  Reserve focus: the sector of CMD2 "commit <s>" (with own line 1), else the effective main sector, else none.
  Hysteresis: a new focus is used after CMD6_FOCUS_S, a used focus is kept at least CMD6_KEEP_S unless the sector
  loses its line 1 units; the goal leaving the active set clears it at once.
  Asks: a weak sector whose own units lost CMD6_ASK_LOST men in CMD1's 30 s window for CMD6_ASK_HOLD_S is listed in
  board["lines"]["asks"] with one log line per CMD6_SAY_S (recorded only, CMD5c answers).
  board["lines"] = {"main", "focus": {"line2", "reserve"}, "stance": {sector: task}, "weak", "asks", "why"};
  memory tac._cmd6 (used focus and since, candidates, ask timers, said keys, the snapshot for the hooks).
Hooks (read the snapshot of the last tick, at most CMD6_FRESH_S old or, by the SPD1 window, the last two Python steps
at fast forward where one step spans 4 to 5 ticks; they return their input when it is missing, the switch is off, the
phase is not engage or the battle is no field battle; never raise):
  line2_point / reserve_point: the "Line 2" / "Reserve" slot centre moves sideways towards the mean lateral of the
  focus sector's line 1 units, at most CMD6_L2_SHIFT_M / CMD6_RES_SHIFT_M (the mean lies inside the line 1 span, so
  the slot never passes the outermost line 1 unit); depth unchanged. Members on a CMD5 loan or a BF1 core do not count.
  reserve_bonus: RS1 sort bonus CMD6_RS_FOCUS for a fight in the reserve focus, CMD6_RS_MAIN in the effective main.
  flank_pool: Free flank kind line1 in a weak sector keeps only enemies of the unit's own sector.
  flank_bonus: Free flank kinds line2 and reserve, + CMD6_MAIN_BONUS for an enemy in the effective main sector.
  idle_s: Free flank kind line2 in a strong effective main sector waits CMD6_WRAP_IDLE_S instead of FREE_IDLE_S.
  bf1_line1_ok: a line 1 foot unit is a new BF1 flanker only when its sector task is pin or break.
  Free flank kinds hammer, missile and shooter (and missile units under any kind) are never touched. A unit held by
  a CMD5 loan (live book tac._cmd5["loans"]), the BF1 unit set or a CMD2b "held" marker is never bent.
Log: "CMD6: line2 to left (weak 0.55, contact 3), reserve to right (main, strong 1.8)" on a focus change and every
CMD6_LOG_S; "CMD6: left holds, asks for help (...)"; one line per key per CMD6_SAY_S; one "CMD6 error" line ever.
No import of twai_tactics (it reads tac.board, tac.anchor, tac.roles and the unit dicts). Switch CMD6A_ON."""
import sys
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)

CMD6A_ON = True            # owner 17.11.: new switches on
CMD6_FOCUS_S = 10          # a new focus must hold this long before it is used (on top of CMD2's 5 s)
CMD6_KEEP_S = 20           # a used focus is kept at least this long
CMD6_L2_SHIFT_M = 60.0     # guessed: the Line 2 slot moves at most this far sideways
CMD6_RES_SHIFT_M = 80.0    # guessed: the Reserve slot moves at most this far sideways
CMD6_RS_FOCUS = 1.5        # RS1 sort bonus in the reserve focus sector (RS1 need runs from 2 to 6)
CMD6_RS_MAIN = 1.0         # RS1 sort bonus in the effective main sector
CMD6_MAIN_BONUS = 12.0     # Free flank val() bonus for an enemy in the effective main (rescue + 25 stays above)
CMD6_WRAP_IDLE_S = 12      # line 2 idle time in a strong effective main sector (FREE_IDLE_S line2 30 elsewhere)
CMD6_ASK_LOST = 15         # a weak sector that lost this many men in CMD1's window ...
CMD6_ASK_HOLD_S = 10       # ... for this long asks for help
CMD6_LOG_S = 60            # periodic focus log
CMD6_SAY_S = 30            # one line per key per this many seconds
CMD6_FRESH_S = 2           # the snapshot may be this old (BF1 _board rule), at fast forward the last 2 steps (SPD1)

SECTORS = ("left", "centre", "right")
OFF_GOALS = ("save the army", "pursue")
WEAK_TASKS = ("hold", "delay")
FLANK_TASKS = ("pin", "break")
FORMS = ("line1", "line2", "reserve")
INF = float("inf")


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _lat(u, anchor, lat):
    return (float(u["x"]) - anchor[0]) * lat[0] + (float(u["z"]) - anchor[1]) * lat[1]


def _r(x, f="%.2f"):
    return f % x if isinstance(x, (int, float)) else "-"


def _err(tac, e):
    try:
        if not tac.__dict__.get("_cmd6err"):
            tac.__dict__["_cmd6err"] = True
            tac.log("CMD6 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _mem(tac, now):
    m = tac.__dict__.get("_cmd6")
    if not isinstance(m, dict) or "used" not in m or (m.get("tick") is not None and now < m["tick"]):
        m = tac.__dict__["_cmd6"] = {"tick": None, "used": {"line2": [None, None], "reserve": [None, None]},
                                     "cand": {"line2": None, "reserve": None}, "ask": {}, "said": {},
                                     "last_log": None, "snap": None, "field": None}
    return m


def _say(tac, m, key, now, text):
    if now - m["said"].get(key, -INF) >= CMD6_SAY_S:
        m["said"][key] = now
        tac.log("CMD6: " + text)


def _clear(m):
    m["used"] = {"line2": [None, None], "reserve": [None, None]}
    m["cand"] = {"line2": None, "reserve": None}
    m["ask"] = {}


# ---------------------------------------------------------------- decision (once per tick)
def _hold(m, k, raw, now, has_line1):
    """Hysteresis of focus k. Returns (used focus, changed)."""
    used, since = m["used"][k]
    lost = used is not None and not has_line1(used)
    if lost:   # the sector lost its line 1 units: the focus ends at once
        used, since = None, None
        m["used"][k] = [None, None]
    if raw == used:
        m["cand"][k] = None
        return used, lost
    c = m["cand"][k]
    if c is None or c[0] != raw:
        c = m["cand"][k] = [raw, now]
    if now - c[1] >= CMD6_FOCUS_S and (used is None or since is None or now - since >= CMD6_KEEP_S):
        m["used"][k] = [raw, now]
        m["cand"][k] = None
        return raw, True
    return used, lost


def _why(secs, s, base, eff, com=None):
    S = secs.get(s) or {}
    if s == com:
        return "commit, weak %s, contact %d" % (_r(S.get("ratio")), S.get("contact") or 0)
    if s in base:
        return "weak %s, contact %d" % (_r(S.get("ratio")), S.get("contact") or 0)
    if s == eff:
        return "main, %s %s" % (S.get("cls_stable"), _r(S.get("ratio"), "%.1f"))
    return "kept"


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
    eff = main if has_line1(main) and (secs.get(main) or {}).get("enemy") else None   # line 1 and an enemy there
    weak = [s for s in SECTORS if tasks.get(s) in WEAK_TASKS and (secs.get(s) or {}).get("cls_stable") == "weak"
            and (secs.get(s) or {}).get("contact") and has_line1(s)]
    weak.sort(key=lambda s: secs[s].get("ratio") if secs[s].get("ratio") is not None else 0.0)
    raw2 = weak[0] if weak else (eff if eff and (secs.get(eff) or {}).get("contact") else None)
    rt = str((goal.get("formations") or {}).get("reserve") or "")
    com = rt[7:] if rt.startswith("commit ") and has_line1(rt[7:]) else None
    if _mod("twai_grpcheck").GRP1_ON and (goal.get("formations") or {}).get("line2") == "hold":
        raw2 = None   # GRP1: line 2's relieve failed the check (where it goes, what it leaves): no weak-sector focus
    CB = _mod("twai_cmdbig")   # CMD5c: a committed reserve and a lent line 2 set the focus (lazy import)
    com, raw2 = CB.commit(tac) or com, CB.line2(tac) or raw2
    rawr = com or eff
    f2, ch2 = _hold(m, "line2", raw2, now, has_line1)
    fr, chr_ = _hold(m, "reserve", rawr, now, has_line1)
    why = "line2 %s, reserve %s" % (
        "to %s (%s)" % (f2, _why(secs, f2, weak, eff)) if f2 else "in place",
        "to %s (%s)" % (fr, _why(secs, fr, weak, eff, com)) if fr else "in place")
    if ch2 or chr_ or m["last_log"] is None or now - m["last_log"] >= CMD6_LOG_S:
        m["last_log"] = now
        tac.log("CMD6: " + why)
    asks = []
    for s in SECTORS:
        S = secs.get(s) or {}
        if s not in weak or (S.get("lost") or 0) < CMD6_ASK_LOST:
            m["ask"].pop(s, None)
            continue
        t0 = m["ask"].setdefault(s, now)
        if now - t0 >= CMD6_ASK_HOLD_S:
            asks.append({"sector": s, "ratio": S.get("ratio"), "contact": S.get("contact") or 0,
                         "lost": S.get("lost") or 0, "since": t0})
            _say(tac, m, ("ask", s), now, "%s %s, asks for help (ratio %s, contact %d, lost %d men/30 s)" % (
                s, "delays" if tasks.get(s) == "delay" else "holds", _r(S.get("ratio")), S.get("contact") or 0,
                S.get("lost") or 0))
    sec = {}
    for s in SECTORS:
        for uid in list((secs.get(s) or {}).get("own") or ()) + list((secs.get(s) or {}).get("enemy") or ()):
            sec[uid] = s
    l1 = {}
    for uid, v in ((forms.get("line1") or {}).get("units") or {}).items():
        l1.setdefault((v or {}).get("sector"), []).append(uid)
    held = {h[0] for f in FORMS for h in ((forms.get(f) or {}).get("held") or ())}
    lines = {"main": eff, "focus": {"line2": f2, "reserve": fr},
             "stance": {s: tasks.get(s) for s in SECTORS if has_line1(s)}, "weak": weak, "asks": asks, "why": why}
    return {"tick": now, "lines": lines, "sec": sec, "l1": l1,
            "line1": set((forms.get("line1") or {}).get("members") or ()),
            "tasks": dict(tasks), "strong": eff is not None and (secs.get(eff) or {}).get("cls_stable") == "strong",
            "held": held}


def update(tac, st, board):
    """CMD1 extension: the leaders' focus of this tick on board["lines"] (None when inactive). Never raises."""
    if not CMD6A_ON or not isinstance(board, dict):
        return None
    try:
        now = board["tick"]
        m = _mem(tac, now)
        m["tick"], m["snap"] = now, None
        snap = _decide(tac, st, board, m, now)
        if snap is None:
            return None
        m["snap"] = snap
        board["lines"] = snap["lines"]
        return snap["lines"]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return None


# ---------------------------------------------------------------- hooks (cheap reads of the snapshot)
def _snap(tac, st):
    """The last tick's decision, or None (no snapshot, stale or foreign board, not engage, no field battle)."""
    m = tac.__dict__.get("_cmd6")
    snap = m.get("snap") if isinstance(m, dict) else None
    if not snap:
        return None
    now = st["tick"]
    if not m["field"] or m["field"][0] != now:   # once per tick: field battle, freshness window (SPD1)
        m["field"] = (now, bool(_mod("twai_command").field(tac)), _mod("twai_gamespeed").window(tac, CMD6_FRESH_S, now))
    b = getattr(tac, "board", None)
    if not isinstance(b, dict) or b.get("lines") is not snap["lines"] or not 0 <= now - snap["tick"] <= m["field"][2]:
        return None
    if getattr(tac, "phase", None) != "engage":
        return None
    return snap if m["field"][1] else None


def _held(tac, snap, uid):
    """On a CMD5 loan (live book), in the BF1 unit set or marked held on the board (CMD2b)."""
    return (uid in snap["held"] or uid in ((tac.__dict__.get("_cmd5") or {}).get("loans") or ())
            or uid in ((tac.__dict__.get("_bf1") or {}).get("units") or ()))


def _missile(tac, u):
    T = sys.modules.get("twai_tactics")
    try:
        return bool(T is not None and T.is_missile(tac.eff_role(u)))
    except Exception:  # noqa: BLE001
        return False


def _shift(tac, st, snap, c, lat, s, cap):
    by = VI.by_id(tac, st)
    anchor = tuple(tac.anchor)
    xs = [_lat(by[uid], anchor, lat) for uid in snap["l1"].get(s, ()) if uid in by and tac.alive(by[uid])]
    if not xs:
        return c
    d = max(-cap, min(cap, sum(xs) / len(xs) - ((c[0] - anchor[0]) * lat[0] + (c[1] - anchor[1]) * lat[1])))
    return (c[0] + lat[0] * d, c[1] + lat[1] * d)


def _point(tac, st, c, lat, units, k, cap):
    if not CMD6A_ON:
        return c
    try:
        snap = _snap(tac, st)
        f = snap and snap["lines"]["focus"].get(k)
        if not f or not [u for u in units or () if not _held(tac, snap, u["id"])]:
            return c
        cap = _mod("twai_cmdbig").l2_cap(tac, f, cap) if k == "line2" else cap   # CMD5c: line 2 lent, wider shift
        return _shift(tac, st, snap, c, lat, f, cap)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return c


def line2_point(tac, st, c2, fwd, lat, units=None):
    """Hook Tactician.step: the "Line 2" slot centre, moved towards the line 2 focus (at most CMD6_L2_SHIFT_M)."""
    return _point(tac, st, c2, lat, units, "line2", CMD6_L2_SHIFT_M)


def reserve_point(tac, st, c, fwd, lat, units=None):
    """Hook reserve_groups: the "Reserve" slot centre, moved towards the reserve focus (at most CMD6_RES_SHIFT_M)."""
    return _point(tac, st, c, lat, units, "reserve", CMD6_RES_SHIFT_M)


def reserve_bonus(tac, st, a):
    """Hook twai_reserve._reinforce: sort bonus for a fight of own unit a (reserve focus, else effective main)."""
    if not CMD6A_ON:
        return 0.0
    try:
        snap = _snap(tac, st)
        s = snap and snap["sec"].get(a["id"])
        if not s:
            return 0.0
        L = snap["lines"]
        return CMD6_RS_FOCUS if s == L["focus"].get("reserve") else CMD6_RS_MAIN if s == L["main"] else 0.0
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return 0.0


def flank_pool(tac, st, u, pool, kind):
    """Hook free_flank_groups: kind line1 in a weak sector keeps only enemies of the unit's own sector."""
    if _mod("twai_cmdassign").flank_refuse(tac, st, u):   # CMD5b: the Free flank actor asks the loan book
        return []
    if not CMD6A_ON or kind != "line1":
        return pool
    try:
        snap = _snap(tac, st)
        if snap is None or _missile(tac, u) or _held(tac, snap, u["id"]):
            return pool
        s = snap["sec"].get(u["id"])
        if s not in snap["lines"]["weak"]:
            return pool
        out = [e for e in pool if snap["sec"].get(e["id"]) == s]
        if len(out) < len(pool):
            _say(tac, tac.__dict__["_cmd6"], ("pool", u["id"]), st["tick"],
                 "line1 %s holds %s (%s): flanks only there" % (u["id"], s, snap["tasks"].get(s)))
        return out
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return pool


def flank_bonus(tac, st, u, e, kind):
    """Hook free_flank_groups val(): kinds line2 and reserve, + CMD6_MAIN_BONUS for an enemy in the effective main."""
    if not CMD6A_ON or kind not in ("line2", "reserve"):
        return 0.0
    try:
        snap = _snap(tac, st)
        main = snap and snap["lines"]["main"]
        if not main or snap["sec"].get(e["id"]) != main or _missile(tac, u) or _held(tac, snap, u["id"]):
            return 0.0
        return CMD6_MAIN_BONUS
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return 0.0


def idle_s(tac, st, u, kind, idle):
    """Hook free_flank_groups: kind line2 in a strong effective main sector waits CMD6_WRAP_IDLE_S."""
    if not CMD6A_ON or kind != "line2":
        return idle
    try:
        snap = _snap(tac, st)
        if snap is None or not snap["strong"] or snap["sec"].get(u["id"]) != snap["lines"]["main"]:
            return idle
        if _missile(tac, u) or _held(tac, snap, u["id"]):
            return idle
        return min(idle, CMD6_WRAP_IDLE_S)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return idle


def bf1_line1_ok(tac, st, u, E):
    """Hook twai_bindfirst._pool: False when a line 1 unit may not become a new BF1 flanker (its sector task is not
    pin or break: it may bind, never walk round)."""
    if not CMD6A_ON:
        return True
    try:
        snap = _snap(tac, st)
        if snap is None or u["id"] not in snap["line1"] or _held(tac, snap, u["id"]):
            return True
        s = snap["sec"].get(u["id"])
        if _mod("twai_cmdlead").stance(tac, s) == "refuse":   # CMD6b: no new BF1 flanker from a refused sector
            return False
        t = snap["tasks"].get(s)
        if t is None or t in FLANK_TASKS:
            return True
        _say(tac, tac.__dict__["_cmd6"], ("bf1", u["id"]), st["tick"], "line1 %s keeps its place in %s (%s): no BF1 "
             "walk round %s" % (u["id"], s, t, E.get("id") if isinstance(E, dict) else E))
        return False
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return True
