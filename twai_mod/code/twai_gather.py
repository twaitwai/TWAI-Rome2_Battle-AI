"""twai_gather.py - GATHER1: own reinforcements far from the main army: both parts meet half way, away from him, form
one line there, then the normal engine waits or advances with the whole army (owner idea 02.12.2026, game test
20261202_003728 battle 2: reinforcements A1.13-A1.26 spawned about 400 m behind the main army at about (600, -270)
and walked to their slots, they arrived just before contact).

Rule (plain field battle only: twai_localplan.plain_field as TERR1 and TWO1; not during the deployment):
- Parts: the main army = every own land unit seen up to the first battle tick (state tac._gather1["base"]); an
  arrived part = own units that appeared later, clustered by position (single link, GATHER1_CLUSTER_M). The biggest
  arrived cluster with at least GATHER1_MIN_UNITS units more than GATHER1_SPLIT_M from the main army is a candidate.
- Meeting point: on the segment between the two foot centres, where both arrive together (each part at the pace of
  its slowest foot unit); never closer to him than the nearer part already is (pushed back away from his centre);
  with terrain that knows the ground (TR1) the line there must be clear (twai_terraintac._line_clear) and not steep,
  else spots GATHER1_TERR_STEP_M along the segment are tried.
- Gate: join ETA (max over the foot of both parts: distance to the meeting point / pace) under GATHER1_MAX_S and
  join ETA x GATHER1_SAFE_K under his ETA (his nearest known unit to the meeting point or to either part, minus
  GATHER1_CONTACT_M, at his walk: twai_faceguard._walk, as TERR1). Own pace: the db run (twai_noretreat.speed) while
  RN1 runs the forming phase (RN1_ON, phase form, not tired), else the walk (twai_marchline.speed, phalanx counted).
  No start in contact (any own unit in melee), in engage or pursuit, while TWO1 owns the field, SEEK1 searches, or
  the battle is hopeless.
- Gathering: role-less arrived units get the default plan role (as set_plan does), the anchor (line 1 centre: line 1,
  line 2, reserve, missiles, artillery, general follow it) moves to the meeting point, the face looks at his centre,
  phase form (set_plan does the same on an anchor jump); every tick the anchor is set back to the meeting point
  (the facing of LA1/FC1/FACE1/RF1 is kept) and the form phase is held open (RN1 run). Later arrivals near the part
  join it. Joined: GATHER1_FORMED of the line foot of both parts "on slot" (executor status, the update_phase rule),
  or both line foot centres within GATHER1_JOIN_M of the point: "GATHER1: joined, line formed"; the anchor stays
  there and the normal engine goes on (hold or advance).
- Abort (logged): he can reach a part first (same ETA test every tick), contact, engage, SEEK1, TWO1 or hopeless, or
  after GATHER1_MAX_S. The anchor goes back to the plan anchor (the latest set_plan, else the one before the gather)
  while the main army stands nearer to it than to the meeting point, else it stays at the meeting point.
- Never: groups are not written (no unit is pulled out of melee, exit, withdraw, rout, skirmish or escape groups keep
  their jobs: only the anchor moves).
Hook: Tactician.step after PV1's pivot, before line1_center (2 lines). Never raises. Logs "GATHER1: ...".
State tac._gather1. Switch GATHER1_ON (False: no state, anchor and roles as before).
"""
import math

import twai_reararrive as RA  # REAR1: arrivals behind his lines skip the gather (RA.skip)

GATHER1_ON = True             # owner 17.11.: new switches on
GATHER1_SPLIT_M = 250.0       # guessed, owner to tune: the arrived part stands this far from the main army
GATHER1_SAFE_K = 2.0          # guessed, owner to tune: join ETA x this under his ETA (covers his run at twice his walk)
GATHER1_MAX_S = 180.0         # guessed, owner to tune: a gather lasts at most this long (a longer join never starts)
GATHER1_CLUSTER_M = 150.0     # guessed, owner to tune: arrived units this close to each other are one part
GATHER1_MIN_UNITS = 3         # guessed, owner to tune: a smaller arrived part walks to its slots as before
GATHER1_JOIN_M = 60.0         # guessed, owner to tune: joined when both foot centres are this near the meeting point
GATHER1_CONTACT_M = 90.0      # his ETA ends this far from us (contact, as TERR1_ENGAGE_M / twai_tactics.ENGAGE_DIST)
GATHER1_TERR_STEP_M = 40.0    # chosen: other spots along the segment when the line at the meeting point is blocked
GATHER1_FACE_M = 300.0        # the face point this far in front of the anchor (as the engine)
GATHER1_FORMED = 0.75         # joined: this share of the line foot of both parts "on slot" (twai_tactics.LINE_FORMED)
GATHER1_STATUS_S = 3          # chosen: the executor status counts from this many seconds after the start (new slots)

CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "chariot", "elephant", "general")
LINE_ROLES = ("line1", "line2", "reserve")


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _cent(ps):
    ps = list(ps)
    if not ps:
        return None
    return sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps)


def _norm(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None


def state(tac):
    s = tac.__dict__.get("_gather1")
    if s is None:
        s = tac._gather1 = {"base": set(), "init": False, "done": set(), "ep": None, "said": {}}
    return s


def active(tac):
    """True while a gather runs (other modules may yield)."""
    return bool(GATHER1_ON and (tac.__dict__.get("_gather1") or {}).get("ep"))


def update(tac, st, foes=None):
    """Tactician.step hook (after PV1, before line1_center): detect, gate, pin the anchor, join or abort."""
    if not GATHER1_ON:
        return
    try:
        _update(tac, st)
    except Exception as e:  # noqa: BLE001
        try:
            tac.log("GATHER1 error: %s: %s" % (type(e).__name__, e))
        except Exception:  # noqa
            pass


# ---------------------------------------------------------------- helpers
def _say(tac, s, key, cls, text):
    """Log text once per key and reason class (the numbers in it change every tick)."""
    if s["said"].get(key) != cls:
        s["said"][key] = cls
        tac.log(text)


def _ids(ids):
    """"A1.13-A1.16" for a run of numbers in one army, else a comma list."""
    def k(i):
        a, _, n = i.rpartition(".")
        return a, int(n) if n.isdigit() else 0
    xs = sorted(ids, key=k)
    if len(xs) > 2 and len({k(i)[0] for i in xs}) == 1:
        ns = [k(i)[1] for i in xs]
        if ns == list(range(ns[0], ns[0] + len(ns))):
            return "%s-%s" % (xs[0], xs[-1])
    return ", ".join(xs)


def _foot(tac, us):
    f = [u for u in us if tac.db.role_of(u) not in CAV_ROLES and not tac.is_general(u)]
    return f or list(us)


def _pace(tac, u, form):
    """Own pace in m/s: the db run while RN1 runs the forming phase (form True, not tired), else the walk
    (twai_marchline.speed: PKW2 observed walk or the db walk, the phalanx counted)."""
    import twai_formrun as RN
    import twai_marchline as MLN
    import twai_noretreat as NR
    if RN.RN1_ON and form and not RN._tired(tac, u["id"]):
        r = NR.speed(tac, u)
        if r and r > 0:
            return r
    v = MLN.speed(tac, tac.__dict__.get("_pkw2") or {"obs": {}}, u)
    return v if v and v > 0 else MLN.PKW2_SPEED_DEF


def _join_eta(tac, units, pt, form):
    return max([_d(_p(u), pt) / _pace(tac, u, form) for u in units] or [0.0])


def _his_eta(tac, his, pts):
    """(seconds, enemy, metres): his nearest known unit to any of pts, minus GATHER1_CONTACT_M, at its walk."""
    import twai_faceguard as FG
    best = (float("inf"), None, None)
    for e in his:
        de = min(_d(_p(e), q) for q in pts)
        t = max(0.0, de - GATHER1_CONTACT_M) / max(0.1, FG._walk(tac, e))
        if t < best[0]:
            best = (t, e, de)
    return best


def _dmin(q, his):
    return min([_d(q, _p(e)) for e in his] or [float("inf")])


def _clusters(units):
    """Single-link clusters (lists of units) within GATHER1_CLUSTER_M, biggest first."""
    left, out = list(units), []
    while left:
        c = [left.pop(0)]
        k = 0
        while k < len(c):
            near = [u for u in left if _d(_p(u), _p(c[k])) <= GATHER1_CLUSTER_M]
            for u in near:
                left.remove(u)
            c += near
            k += 1
        out.append(c)
    return sorted(out, key=lambda c: (-len(c), min(u["id"] for u in c)))


def _line_units(tac, us):
    f = _foot(tac, us)
    ln = [u for u in f if tac.roles.get(u["id"]) in LINE_ROLES]
    return ln or f


def _joined(tac, main, part, pt, now, t0):
    """The engine's line rule (update_phase): GATHER1_FORMED of the line foot of both parts "on slot" in the executor
    status; without a status (tests, no executor yet) both line foot centres within GATHER1_JOIN_M of the point."""
    lu = _line_units(tac, main) + _line_units(tac, part)
    ex = getattr(tac, "ex_status", None) or {}
    if ex and now - t0 >= GATHER1_STATUS_S:
        on = sum(1 for u in lu if str(ex.get(u["id"], "")).startswith("on slot"))
        if lu and on >= GATHER1_FORMED * len(lu):
            return True
    return (_d(_cent(_p(u) for u in _line_units(tac, main)), pt) <= GATHER1_JOIN_M
            and _d(_cent(_p(u) for u in _line_units(tac, part)), pt) <= GATHER1_JOIN_M)


def _melee_any(tac, own, his):
    import twai_formrun as RN
    return next((u for u in own if RN._melee(tac, u, his)), None)


def _blocked(tac, st, q, face):
    """True when terrain that knows the ground (TR1) finds no clear, flat line at q."""
    import twai_mapfiles as M
    import twai_terraintac as TT
    bt = TT._ctx(tac)
    if bt is None or not bt.features():
        return False
    lat = (face[1], -face[0])
    line = tac.with_role(st, "line1") or _foot(tac, tac.own(st))
    hw = TT._half_width(line)
    sl = bt.slope(*q)
    return (sl is not None and sl >= M.STEEP_SLOPE) or not TT._line_clear(bt, q, lat, hw, TT._fav_forest(tac, line))


def _meet(tac, st, mc, ac, vm, va, his):
    """(meeting point, face) or (None, why)."""
    seg = _norm(ac[0] - mc[0], ac[1] - mc[1])
    D = _d(mc, ac)
    hc = _cent(_p(e) for e in his)
    need = min(_dmin(mc, his), _dmin(ac, his))
    base = D * vm / (vm + va)
    for off in (0.0, -GATHER1_TERR_STEP_M, GATHER1_TERR_STEP_M, -2 * GATHER1_TERR_STEP_M, 2 * GATHER1_TERR_STEP_M):
        t = max(0.0, min(D, base + off))
        q = (mc[0] + seg[0] * t, mc[1] + seg[1] * t)
        if hc is not None:
            for _ in range(10):   # never closer to him than the nearer part: back away from his centre
                gap = need - _dmin(q, his)
                if gap <= 0.5:
                    break
                away = _norm(q[0] - hc[0], q[1] - hc[1]) or (-seg[0], -seg[1])
                q = (q[0] + away[0] * (gap + 1.0), q[1] + away[1] * (gap + 1.0))
        face = (_norm(hc[0] - q[0], hc[1] - q[1]) if hc is not None else None) or tac.axes()[0]
        if not _blocked(tac, st, q, face):
            return (round(q[0], 1), round(q[1], 1)), face
    return None, "no clear ground for the line between the parts"


def _gate_blocker(tac, st):
    """Why no gather may run now (None: free)."""
    if getattr(tac, "phase", None) in ("engage", "pursuit"):
        return "contact (phase %s)" % tac.phase
    if getattr(tac, "hopeless", False):
        return "the battle is hopeless"
    try:
        import twai_seek as SK
        if SK.SEEK1_ON and SK.state(tac) != "idle":
            return "SEEK1 searches"
    except Exception:  # noqa
        pass
    return None


def _roles(tac, st, s, units):
    """Role-less arrived units get the default plan role (the rule of set_plan), logged once."""
    miss = [u["id"] for u in units if u["id"] not in tac.roles]
    if not miss:
        return
    dflt = {r["unit"]: r["role"] for r in tac.default_plan(st).get("roles") or []}
    for uid in miss:
        tac.roles[uid] = dflt.get(uid, "line1")
    tac.log("GATHER1: roles for the arrived part: %s" % ", ".join("%s=%s" % (u, tac.roles[u]) for u in sorted(miss)))


# ---------------------------------------------------------------- main
def _update(tac, st):
    s = state(tac)
    now = st.get("tick") or 0
    own_all = [u for u in st.get("units") or [] if u.get("side") == "A" and u.get("kind") != "ship"]
    if st.get("phase") == "deploy" or getattr(tac, "phase", None) in (None, "deploy"):
        s["base"] |= {u["id"] for u in own_all}
        return
    if not s["init"]:
        s["init"] = True
        s["base"] |= {u["id"] for u in own_all}
        return
    import twai_localplan as LP
    if not LP.plain_field(tac)[0] or tac.anchor is None:
        if s["ep"]:
            s["done"] |= s["ep"]["ids"]
            s["ep"] = None
        return
    import twai_defattack as DA
    his = DA.his_units(tac, st)
    own = tac.own(st)
    if s["ep"]:
        _run(tac, st, s, now, own, his)
    else:
        _start(tac, st, s, now, own, his)


def _start(tac, st, s, now, own, his):
    arrived = [u for u in own if u["id"] not in s["base"] and u["id"] not in s["done"]
               and not RA.skip(tac, u["id"])]   # REAR1: arrivals behind his lines attack, they do not gather
    if len(arrived) < GATHER1_MIN_UNITS:
        return
    main = [u for u in own if u["id"] in s["base"]]
    if not main:
        return
    import twai_twofront as TW
    for part in _clusters(arrived):
        if len(part) < GATHER1_MIN_UNITS:
            break
        mf, af = _foot(tac, main), _foot(tac, part)
        mc, ac = _cent(_p(u) for u in mf), _cent(_p(u) for u in af)
        dist = _d(mc, ac)
        if dist <= GATHER1_SPLIT_M:
            continue
        tag = _ids(u["id"] for u in part)
        key = "start " + min(u["id"] for u in part)
        why = _gate_blocker(tac, st)
        if why is None and TW.owns(tac):
            why = "TWO1 fights two fronts"
        m = None if why else _melee_any(tac, own, his)
        if m is not None:
            why = "contact (%s in melee)" % m["id"]
        if why:
            _say(tac, s, key, why.split(" (")[0],
                 "GATHER1: reinforcements %s %d m away, no gather (%s)" % (tag, dist, why))
            return
        vm, va = min(_pace(tac, u, True) for u in mf), min(_pace(tac, u, True) for u in af)   # the gather sets form
        pt, face = _meet(tac, st, mc, ac, vm, va, his)
        if pt is None:
            _say(tac, s, key, "ground", "GATHER1: reinforcements %s %d m away, no gather (%s)" % (tag, dist, face))
            return
        join = _join_eta(tac, mf + af, pt, True)
        heta, he, hd = _his_eta(tac, his, (pt, mc, ac))
        hn = min([_dmin(mc, his), _dmin(ac, his)])
        htxt = "his nearest %s" % ("%d m" % hn if hn < float("inf") else "unknown")
        if join > GATHER1_MAX_S or join * GATHER1_SAFE_K >= heta:
            _say(tac, s, key, "eta", "GATHER1: reinforcements %s %d m away, %s: no gather (join ETA %d s x %.1f vs his "
                 "%s)" % (tag, dist, htxt, join, GATHER1_SAFE_K, "%d s" % heta if heta < float("inf") else "none"))
            return
        plan = tac.plan if isinstance(getattr(tac, "plan", None), dict) else {}
        s["ep"] = {"ids": {u["id"] for u in part}, "pt": pt, "t0": now,
                   "back": (tuple(tac.anchor), tuple(tac.face)), "plan": id(plan) if plan else None}
        tac.anchor = pt
        tac.face = (pt[0] + face[0] * GATHER1_FACE_M, pt[1] + face[1] * GATHER1_FACE_M)
        if tac.phase != "form":
            tac.set_phase("form", st)   # as set_plan on an anchor jump: the line forms anew there
        tac.log("GATHER1: reinforcements %s arrived %d m away, %s: meet at (%.0f, %.0f), join ETA %d s vs his %s" % (
            tag, dist, htxt, pt[0], pt[1], join, "%d s" % heta if heta < float("inf") else "none"))
        _roles(tac, st, s, part)
        return


def _end(tac, s, text, keep):
    ep = s["ep"]
    s["done"] |= ep["ids"]
    s["base"] |= ep["ids"]
    s["ep"] = None
    if not keep:
        tac.anchor, tac.face = ep["back"]
    tac.log(text)


def _run(tac, st, s, now, own, his):
    ep = s["ep"]
    pt = ep["pt"]
    plan = getattr(tac, "plan", None)
    if isinstance(plan, dict) and plan.get("anchor") and id(plan) != ep["plan"]:
        ep["plan"] = id(plan)   # a new plan (Claude, default) during the gather: an abort goes back to its anchor
        ep["back"] = (tuple(plan["anchor"]), tuple(plan.get("face") or tac.face))
    by = {u["id"]: u for u in own}
    part = [by[i] for i in ep["ids"] if i in by]
    if part:   # later arrivals near the part join it
        new = [u for u in own if u["id"] not in s["base"] and u["id"] not in s["done"] and u["id"] not in ep["ids"]
               and not RA.skip(tac, u["id"])   # REAR1: no rear arrival joins the gather
               and min(_d(_p(u), _p(v)) for v in part) <= GATHER1_CLUSTER_M]
        if new:
            ep["ids"] |= {u["id"] for u in new}
            part += new
            tac.log("GATHER1: %s join the arrived part" % _ids(u["id"] for u in new))
            _roles(tac, st, s, new)
    main = [u for u in own if u["id"] in s["base"]]
    back_keep = None
    if main:
        mcl = _cent(_p(u) for u in _line_units(tac, main))
        back_keep = _d(mcl, pt) < _d(mcl, ep["back"][0])   # nearer the meeting point: stay there on an abort
    why = _gate_blocker(tac, st)
    if why is None and __import__("twai_twofront").owns(tac):
        why = "TWO1 fights two fronts"   # TWO1 takes units to a second front: no join any more
    if why is None and (not part or not main):
        why = "the %s is gone" % ("arrived part" if not part else "main army")
    if why is None:
        m = _melee_any(tac, own, his)
        if m is not None:
            why = "contact (%s in melee)" % m["id"]
    if why is None and now - ep["t0"] > GATHER1_MAX_S:
        why = "time (%d s)" % (now - ep["t0"])
    if why is None:
        mf, af = _foot(tac, main), _foot(tac, part)
        mc, ac = _cent(_p(u) for u in mf), _cent(_p(u) for u in af)
        if _joined(tac, main, part, pt, now, ep["t0"]):
            _end(tac, s, "GATHER1: joined, line formed at (%.0f, %.0f) after %d s: the engine goes on (phase %s)" % (
                pt[0], pt[1], now - ep["t0"], tac.phase), keep=True)
            return
        join = _join_eta(tac, mf + af, pt, tac.phase == "form")
        heta, he, hd = _his_eta(tac, his, (pt, mc, ac))
        if join * GATHER1_SAFE_K >= heta:
            why = "he can reach a part first: join ETA %d s x %.1f vs %s %d s" % (
                join, GATHER1_SAFE_K, he["id"] if he else "his", heta)
    if why is not None:
        keep = bool(back_keep)
        _end(tac, s, "GATHER1: abort (%s): the anchor %s" % (
            why, "stays at the meeting point (%.0f, %.0f)" % pt if keep else
            "goes back to the plan anchor (%.0f, %.0f)" % ep["back"][0]), keep=keep)
        return
    f = _norm(tac.face[0] - tac.anchor[0], tac.face[1] - tac.anchor[1]) or tac.axes()[0]
    tac.anchor = pt   # the facing of LA1/FC1/FACE1/RF1 is kept, only the spot is held
    tac.face = (pt[0] + f[0] * GATHER1_FACE_M, pt[1] + f[1] * GATHER1_FACE_M)
    if tac.phase == "form":
        tac.phase_since = now   # the form phase stays open until the join (RN1 runs the forming groups)
