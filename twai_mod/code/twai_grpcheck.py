"""twai_grpcheck.py - GRP1 (owner 07.12.): formations, lines and groups measure themselves against where they want to
go and what they leave. No new rules: the commander board's group tasks run through the shared pieces.

(1) Board gate (hook twai_cmdgoal.compute, after CMD2 and ADV7c's group hints): every formation task that moves a
    group to another place or into a fight is checked before it is given:
      line1 "pin" / "break <s>", line2 "relieve", reserve "commit <s>", cavalry "hammer <s>" (missiles "support" and
      the large formations' "break" are not gated: no reader moves missiles by it, cmd1b's elephants keep theirs).
    Where: the target sector's enemy nearest to the group (line2: CMD6's weakest weak sector with contact, else the
    main; line1 "pin": the nearest enemy). The group's unit nearest that enemy is the mover, the rest are mates.
    There: twai_forecast.decide (STR1 values, GP flank, REPLY1 free_at for bound enemies, the path joiners of (3)) over
    the whole move (span = way there + FC_FIGHT_S, riders also the way back). Riders need the forecast's go (ratio and
    escape); foot needs a ratio of at least GRP1_FOOT_R (foot does not ride out again).
    Leave: twai_reply.leaves_open for every member (GE4 escort, line 1 slot), and for every sector the group leaves,
    the own line 1 units there against the free enemies (not in melee, or winning it within the span) that reach
    them within the span (not the enemies of the target sector: the group meets those): what stays there (own units within REPLY1B_NEAR_M of them, not in melee, without the group)
    under REPLY1_WING_R fails.
    Fail: the formation's existing safe task (SAFE), one "GRP1:" line per formation and task every GRP1_SAY_S.
(2) twai_cmdline (CMD6) reads line2 "hold": no line 2 focus from the weak sector (a CMD5c lent line 2 still counts).
(3) Forecast path joiners (hook twai_forecast._decide, REPLY1 part d): a free enemy (foot, rider or missile unit;
    in melee only when twai_reply.free_at frees him within the window) that reaches a point of the mover's path
    (twai_forecast.path geometry, its dogleg round a blocker) within GRP1_SIDE_M (missile units: their range) no later
    than GRP1_PATH_TOL_S after the mover passes it joins the move at that time (side or rear on the way). Always in
    the board checks of (1); for every other forecast caller only with GRP1_PATH_ON (staged off).
(4) leaves(tac, st, u, now): twai_reply.leaves_open for choosers outside the CMD5 gate (GEN3 _mate, H2 _fill).
Never raises: an error passes the task unchanged and logs one "GRP1: error" line per kind.
Switch GRP1_ON (default True, owner 07.12.)."""
import math
import sys
import weakref

GRP1_ON = True            # owner 07.12.: groups measure themselves against where they go and what they leave
GRP1_PATH_ON = False      # (3) for every forecast caller; staged: on, 9 scene tests change (pt1, gh6, fx1, tr1, ...);
#                           the GRP1 board checks count path joiners always
GRP1_FOOT_R = 1.0         # GUESS: a foot group commits when own (with joiners) is at least the enemy there (owner: "beats")
GRP1_SIDE_M = 20.0        # chosen: an enemy this close to the mover's path point reaches his side
GRP1_PATH_STEP_M = 20.0   # chosen: sample step along the path
GRP1_PATH_TOL_S = 3.0     # GUESS: an enemy reaching a path point up to this long after the mover passed hits his rear
GRP1_RANGE_M = 120.0      # fallback missile range when the unit json has none (as twai_artillery)
GRP1_SAY_S = 30

SAFE = {"line1": "hold", "line2": "hold", "reserve": "wait", "cavalry": "cover"}
MOVES = {"line1": ("pin", "break"), "line2": ("relieve",), "reserve": ("commit",), "cavalry": ("hammer",)}
SECTORS = ("left", "centre", "right")
_said = weakref.WeakKeyDictionary()   # tactician -> {key: last log time} (no tactician attribute, CMD7c rule)
_judging = [False]   # True while a board check runs the forecast: path joiners count without GRP1_PATH_ON


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _say(tac, key, text, now):
    try:
        s = _said.setdefault(tac, {})
    except TypeError:   # noqa: a tactician that takes no weak reference
        s = {}
    if key in s and 0 <= now - s[key] < GRP1_SAY_S:
        return
    s[key] = now
    tac.log("GRP1: " + text)


def _err(tac, kind, ex, now):
    _say(tac, ("err", kind), "error in %s (%s: %s), passed unchanged" % (kind, type(ex).__name__, ex), now)


def _alive(u):
    return u is not None and not u.get("routing") and (u.get("men") or 0) > 0


def _foes(tac, st):
    return [e for e in tac.foes(st) if _alive(e) and e.get("visible") is not False]


# ---------------------------------------------------------------------------------------------- (3) path joiners
def _points(u, x, others):
    """Points every GRP1_PATH_STEP_M along twai_forecast.path (straight or one dogleg) with their way length."""
    FC, FE = _m("twai_forecast"), _m("twai_farfoes")
    a, b = _p(u), _p(x)
    L = _d(a, b)
    legs = [(a, b)]
    blk = [f for f in others if f["id"] not in (u["id"], x["id"]) and FE._seg_d(_p(f), a, b) <= FC.FC_LANE_M]
    if blk and L > 1e-6:
        f = min(blk, key=lambda q: _d(_p(q), a))
        n = (-(b[1] - a[1]) / L, (b[0] - a[0]) / L)
        s = -1.0 if (f["x"] - a[0]) * n[0] + (f["z"] - a[1]) * n[1] > 0 else 1.0
        w = (f["x"] + s * n[0] * FC.FC_DOGLEG_M, f["z"] + s * n[1] * FC.FC_DOGLEG_M)
        legs = [(a, w), (w, b)]
    out, done = [], 0.0
    for p, q in legs:
        ln = _d(p, q)
        k = max(1, int(ln // GRP1_PATH_STEP_M))
        for i in range(k + 1):
            if i == 0 and out:
                continue
            f = i / float(k)
            out.append(((p[0] + f * (q[0] - p[0]), p[1] + f * (q[1] - p[1])), done + f * ln))
        done += ln
    return out


def _reach_m(tac, e):
    FC = _m("twai_forecast")
    if tac.db.role_of(e) in FC.MISSILE_ROLES and (e.get("ammo") is None or e.get("ammo") > 0):
        return float((((tac.db.get(e["type"]) or {}).get("missile") or {}).get("range")) or e.get("range")
                     or GRP1_RANGE_M)
    return GRP1_SIDE_M


def path_joiners(tac, st, u, x, fighting, skip, live, window):
    """(3) [(enemy, t)]: free enemies that reach the mover u's side or rear on his way to x within `window` s."""
    if not GRP1_ON or not (GRP1_PATH_ON or _judging[0]):
        return []
    now = st.get("tick") or 0
    try:
        NR, RP = _m("twai_noretreat"), _m("twai_reply")
        vu = NR.speed(tac, u)
        if not vu or NR.touching(u, [x]):
            return []
        pts = [(p, s / vu) for p, s in _points(u, x, fighting) if s / vu <= window]
        out = []
        for f in fighting:
            if f["id"] in skip or not _alive(f):
                continue
            fa = 0.0
            if NR.touching(f, live):
                fa = RP.free_at(tac, st, f, live) if RP.REPLY1_ON else None
                if fa is None or fa > window:
                    continue
            vf, reach = NR.speed(tac, f), _reach_m(tac, f)
            if not vf:
                continue
            hit = next((tu for p, tu in pts if max(fa, max(0.0, _d(_p(f), p) - reach) / vf) <= tu + GRP1_PATH_TOL_S),
                       None)
            if hit is not None:
                out.append((f, hit))
        if out:
            _say(tac, ("path", u["id"], x["id"]), "%s to %s passes %s: they reach his side or rear on the way, "
                 "counted as joiners of the move" % (u["id"], x["id"], ", ".join(
                     "%s in %.0f s" % (f["id"], t) for f, t in out)), now)
        return out
    except Exception as ex:  # noqa
        _err(tac, "path_joiners", ex, now)
        return []


# ---------------------------------------------------------------------------------------------- (4) choosers
def leaves(tac, st, u, now):
    """(4) GEN3 mates and H2 helpers: True when u's move away leaves a place open (twai_reply.leaves_open)."""
    if not GRP1_ON:
        return False
    try:
        why = _m("twai_reply").leaves_open(tac, st, u, now)
        if why:
            _say(tac, ("leave", u["id"]), "%s is not chosen: %s" % (u["id"], why), now)
        return bool(why)
    except Exception as ex:  # noqa
        _err(tac, "leaves", ex, now)
        return False


# ---------------------------------------------------------------------------------------------- (1) board gate
def _units(tac, st, board, f):
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    F = (board.get("formations") or {}).get(f) or {}
    return [by[k] for k in F.get("members") or () if k in by and _alive(by[k]) and not tac.is_general(by[k])]


def _target_sector(board, goal, f, task):
    parts = task.split()
    if len(parts) > 1 and parts[-1] in SECTORS:
        return parts[-1]
    if f == "line2":   # CMD6: the weakest weak sector with contact, else the main with contact
        secs = board.get("sectors") or {}
        weak = [s for s in SECTORS if (secs.get(s) or {}).get("cls_stable") == "weak" and (secs.get(s) or {}).get("contact")]
        weak.sort(key=lambda s: secs[s].get("ratio") if secs[s].get("ratio") is not None else 0.0)
        main = goal.get("main")
        return weak[0] if weak else (main if main and (secs.get(main) or {}).get("contact") else None)
    return None


def _span(tac, u, x, foes, rider):
    FC, NR = _m("twai_forecast"), _m("twai_noretreat")
    there, v = FC.eta(tac, u, x, foes), NR.speed(tac, u)
    if there is None or not v:
        return None
    return there + FC.FC_FIGHT_S + (_d(_p(x), _p(u)) / v if rider else 0.0)


def _left_open(tac, st, board, f, units, target, span, foes, now):
    """Text when the move leaves a member's place or a left sector's line 1 open, else None."""
    RP, NR = _m("twai_reply"), _m("twai_noretreat")
    for u in units:
        why = RP.leaves_open(tac, st, u, now)
        if why:
            return "%s leaves %s" % (u["id"], why)
    if f == "line1":
        return None
    by = st.get("by_id") or {}
    ids = {u["id"] for u in units}
    F = (board.get("formations") or {}).get(f) or {}
    homes = {(F.get("units") or {}).get(u["id"], {}).get("sector") for u in units} - {target, None}
    L1 = (board.get("formations") or {}).get("line1") or {}
    own = [o for o in tac.own(st) if _alive(o) and o["id"] not in ids]
    for h in sorted(homes):
        line = [by[k] for k, v in (L1.get("units") or {}).items() if v.get("sector") == h and k in by and _alive(by[k])
                and k not in ids]
        if not line:
            continue
        es = []
        for e in foes:
            if NR.touching(e, own) and not (RP.REPLY1_ON and RP.free_at(tac, st, e, own) <= span):
                continue
            v = NR.speed(tac, e)
            if v and min(_d(_p(e), _p(l)) for l in line) / v <= span:
                es.append(e)
        if not es:
            continue
        stay = [o for o in own if min(_d(_p(o), _p(l)) for l in line) <= RP.REPLY1B_NEAR_M and not NR.touching(o, _foes(tac, st))]
        r = RP.wing_ratio(tac, stay, es)
        if r < RP.REPLY1_WING_R:
            return "leaves line 1 in %s (%s) open: %s reach it within %.0f s, what stays %s, ratio %.2f under %.1f" % (
                h, "+".join(sorted(l["id"] for l in line)), "+".join(sorted(e["id"] for e in es)), span,
                "+".join(sorted(o["id"] for o in stay)) or "none", r, RP.REPLY1_WING_R)
    return None


def check(tac, st, board, goal, f, task):
    """(ok, why) for formation f's task; ok without a move or without units or enemies to judge."""
    if f not in MOVES or not task or task.split()[0] not in MOVES[f]:
        return True, None
    target = _target_sector(board, goal, f, task)
    if target is None and f != "line1":
        return True, None
    return judge(tac, st, board, f, _units(tac, st, board, f), target)


def big(tac, st, board, s, ans, why, ids):
    """(1) Hook twai_cmdbig._decide: a CMD5c "commit reserve" / "lend line 2" answer for sector s that fails the
    check becomes "hold" (the existing safe answer). Returns (answer, why, ids). Never raises."""
    if not GRP1_ON or not ids or not st or ans in ("hold", "refuse"):
        return ans, why, ids
    now = st.get("tick") or 0
    try:
        by = st.get("by_id") or {}
        ok, w = judge(tac, st, board, "reserve", [by[k] for k in ids if k in by and _alive(by[k])], s)
    except Exception as ex:  # noqa
        _err(tac, "big", ex, now)
        return ans, why, ids
    if ok:
        return ans, why, ids
    _say(tac, ("big", s, ans), "CMD5c %s %s -> hold: %s" % (s, ans, w), now)
    return "hold", "GRP1: " + w, []


def judge(tac, st, board, f, units, target):
    """(ok, why) of moving the units of formation f to sector target (None: the nearest enemy, line 1). The forecast's
    tactician memory that this check creates is dropped again (CMD1/CMD2 rule: the board adds no tactician attribute)."""
    keys = set(tac.__dict__)
    try:
        return _judge(tac, st, board, f, units, target)
    finally:
        for k in set(tac.__dict__) - keys:
            tac.__dict__.pop(k, None)


def mover(tac, st, u, x, mates=(), min_r=None, extra_s=0.0, rider=True, out=None):
    """VIL5 (owner 07.12.: the general's rides ask GRP1, not the module alone): (ok, why) of rider u's whole move to
    x, the board check of (1) for one mover: twai_forecast.decide over span (way there, FC_FIGHT_S, way back, plus
    extra_s for a detour such as a street exit) with the path joiners of (3); ok needs the forecast's go (riders; foot
    as in (1): the ratio only) and, with min_r, a ratio of at least min_r (the general: twai_forecast.FC_ALONE_R).
    Silent and without new tactician attributes (as judge). GRP1 off: (True, None)."""
    if not GRP1_ON:
        return True, None
    keys = set(tac.__dict__)
    try:
        FC = _m("twai_forecast")
        foes = _foes(tac, st)
        span = (_span(tac, u, x, foes, rider) or FC.FC_WINDOW_S) + float(extra_s or 0.0)
        own = [o for o in tac.own(st) if _alive(o)]
        _judging[0], had, lg = True, "log" in tac.__dict__, tac.__dict__.get("log")
        tac.__dict__["log"] = lambda *a, **k: None
        try:
            go, r = FC.decide(tac, st, u, x, foes, own, mates=tuple(mates), who="GRP1 mover", span=span)
        finally:
            _judging[0] = False
            if had:
                tac.__dict__["log"] = lg
            else:
                tac.__dict__.pop("log", None)
        if out is not None:      # VIL5 fix 09.12.: the ratio for the rolling way check's log line
            out["r"] = r
        if (go or not rider) and r >= (GRP1_FOOT_R if min_r is None and not rider else (min_r or 0.0)):
            return True, None
        return False, "forecast %s vs %s ratio %.2f%s over %.0f s" % (
            u["id"], x["id"], r, "" if go or not rider else " or no escape", span)
    finally:
        for k in set(tac.__dict__) - keys:
            tac.__dict__.pop(k, None)


def _judge(tac, st, board, f, units, target):
    now = st.get("tick") or 0
    foes = _foes(tac, st)
    if not units or not foes:
        return True, None
    by = st.get("by_id") or {}
    there = [by[k] for k in ((board.get("sectors") or {}).get(target) or {}).get("enemy") or () if k in by
             and _alive(by[k])] if target else foes
    if not there:
        return True, None
    T, FC = _m("twai_tactics"), _m("twai_forecast")
    c = (sum(u["x"] for u in units) / len(units), sum(u["z"] for u in units) / len(units))
    x = min(there, key=lambda e: (_d(_p(e), c), e["id"]))
    u = min(units, key=lambda m: (_d(_p(m), _p(x)), m["id"]))
    rider = all(T.is_cav(tac.db.role_of(m)) for m in units)
    span = _span(tac, u, x, foes, rider) or FC.FC_WINDOW_S
    own = [o for o in tac.own(st) if _alive(o)]
    _judging[0], had, lg = True, "log" in tac.__dict__, tac.__dict__.get("log")
    tac.__dict__["log"] = lambda *a, **k: None   # the board check speaks only by its own GRP1 line
    try:
        go, r = FC.decide(tac, st, u, x, foes, own, mates=tuple(m["id"] for m in units), who="GRP1 %s" % f, span=span)
    finally:
        _judging[0] = False
        if had:
            tac.__dict__["log"] = lg
        else:
            tac.__dict__.pop("log", None)
    ok = go if rider else r >= GRP1_FOOT_R
    if not ok:
        return False, "%s to %s (%s): forecast %s vs %s ratio %.2f%s over %.0f s" % (
            "+".join(m["id"] for m in units), target or "front", f, u["id"], x["id"], r,
            "" if not rider else " or no escape", span)
    why = _left_open(tac, st, board, f, units, target, span, [e for e in foes if e not in there], now)
    if why:
        return False, why
    return True, None


def gate(tac, st, board, g):
    """(1) Hook twai_cmdgoal.compute: the goal dict with failed moving formation tasks set to SAFE. Never raises."""
    if not GRP1_ON or not g or not st or not board:
        return g
    now = st.get("tick") or 0
    for f, t in list((g.get("formations") or {}).items()):
        try:
            ok, why = check(tac, st, board, g, f, str(t or ""))
        except Exception as ex:  # noqa
            _err(tac, "gate %s" % f, ex, now)
            continue
        if not ok:
            g["formations"][f] = SAFE[f]
            _say(tac, ("gate", f, t), "%s %s -> %s: %s" % (f, t, SAFE[f], why), now)
    return g
