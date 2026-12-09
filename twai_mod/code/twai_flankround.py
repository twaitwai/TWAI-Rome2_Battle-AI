"""twai_flankround.py - FR1: flank and rear attacks on pikes and phalanx units walk round first (owner D2, 19.11.).

Game test 20261119_113034, battle 2: Claude sent A1.2 attack_from flank and A1.4 attack_from rear on the Chalkaspides
E1.2. The executor's flank_point attacks at once under FLANK_CONTACT (35 m) and after FLANK_TIMEOUT (40 s), so both
started 21 m and 35 m off the pike front and attacked into it.

Rule (field battles only, foot and cavalry, any group with attack_from, the guard general helpers excepted):
- Target = a pike (twai_pikes.pike) or a phalanx unit (twai_phalanx.phal_keys: hoplite or pike phalanx ability).
  Normal spears without a phalanx ability keep the old direct attack.
- No contact shortcut, no time limit straight attack. The unit walks round the block's own side on a circle of the
  block's half width plus FR1_OFFSET_M (small steps while it is still in front of the block and inside the circle, so
  it leaves the front outward, never along the pike tips), to the flank point (FR1_FLANK_DEG off the block's facing)
  or the rear point (180 deg).
- It attacks only when its bearing off the block's facing is over FR1_GO_DEG (flank) or FR1_REAR_GO_DEG (rear).
  Before contact it goes back to the walk at twai_spearguard.PIKE_MIN_DEG (90, owner D1) or less.
- Two own units never take one side of the same block: an own unit in contact or another FR1 walker holds that side;
  the second takes its near flank, the rear or the far flank (via the rear), in F3's order.
- A route whose waypoints, run-up point or last leg come close to another enemy unit (its half width plus
  PA1_CLEAR_M, the run-up point H2_CLEAR_M as F2 _Ctx.can) is blocked (orchestrator 19.11.: the rider ran into the gap
  between E1.2 and E1.3). Own side blocked: the other side on a wide arc (FR1_WIDE_K x the circle) in front of the
  block; both blocked: hold.
- A unit in contact from the side or rear stays in melee (never pulled out); in contact at the front it walks round.
- No free way (PA1 halt), both ways blocked, or FR1_MAX_S without an attack angle: it holds (no frontal attack).
  Status and log word "FR1:". Walking units are published in st["fr1_walk"] for later stages of the tick.

Executor side reads st["fr1_blocks"] {enemy id: "pike" | "phalanx"} (written by publish on the tactician field
branch); without it the tactician's pike ids st["pk90_pikes"] or PK1's st["pk1_fronts"]. The field gate is
st["pa1_field"] (tactician field branch), not the deployment, so sieges and street fights are unchanged. Never raises.

FR1m (fix 23.11., game test 20261123_151227): Executor.set_plan builds a new unit memory for every new plan and keeps
only its own keys for the same job (twai_exec.same_job). The plan changes almost every tick in a fight, so m["fr1"]
(route side, go latch, t0 of FR1_MAX_S, said) and FR2's m["fr2"] (latched enemy, say time) were lost every tick: the
"FR1: A1.8 holds" and "FR2: ... holds" lines came every second (22 and 41 times in battle 2) instead of once, the go
latch ("in melee from the side or rear: stays") and the route hysteresis never held, FR1_MAX_S never ran out. Now
MEM_KEYS are kept with the other job memory (same job only). Switch FR1M_ON (False: lost as before)."""
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed
import twai_strikelane as SL   # GS1: the general's last leg never runs through own units

FR1_ON = True             # FR1 (owner D2 19.11.; new switches on): flank and rear attacks on pikes and phalanx walk round
FR1_FLANK_DEG = 120.0     # flank run-up point this far off the block's facing (owner D1: always more than 90)
FR1_GO_DEG = 100.0        # a flank attack starts at a bearing off the block's facing over this
FR1_REAR_GO_DEG = 135.0   # a rear attack starts over this
FR1_STEP_DEG = 45.0       # the walk round steps this far along the circle per waypoint ...
FR1_FRONT_STEP_DEG = 15.0  # ... and this far while still in the front sector inside the circle (leaves it outward)
FR1_OFFSET_M = 40.0       # walk circle = the block's half width plus this
FR1_WIDE_K = 2.0          # own side blocked: the other side on an arc this many times the circle in front of the block
FR1_DIRECT_K = 0.9        # a leg that keeps this share of the circle radius from the block centre may go direct
FR1_MELEE_M = 35.0        # contact as Tactician.contacts (CONTACT x 1.4) ...
FR1_MELEE_PAD_M = 15.0    # ... or within the block's half width plus this (a wide block touched at its end)
FR1_BEHIND_M = 10.0       # in contact the side counts beyond the block's half width or this far behind its centre
FR1_FRONT_DEG = 60.0      # front sector of the block (as PK1_FRONT_DEG): no timeout hold in it, a unit there takes no side
FR1_NEAR_FOE_M = 25.0     # an other enemy this close to the walker does not block its first leg (it is beside it now)
FR1_MAX_S = 90            # walking round this long without an attack angle: hold outside the front sector
FR1_CLAIM_S = 3           # a walker's side claim lasts this long after its last tick
FR1_LINES_MAX = 200       # pending log lines kept at most (flushed by publish)
FR1M_ON = True            # fix 23.11.: FR1/FR2 unit memory survives a new plan with the same job (twai_exec.set_plan)
MEM_KEYS = ("fr1", "fr2")

_LINES = []


# ---------------------------------------------------------------- helpers

def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _p(u):
    return (u["x"], u["z"])


def _say(text):
    if len(_LINES) < FR1_LINES_MAX:
        _LINES.append(text)


def min_deg():
    """Owner D1: the one pike angle (twai_spearguard.PIKE_MIN_DEG, 90), for phalanx targets too."""
    try:
        import twai_spearguard as SPG
        return float(SPG.PIKE_MIN_DEG)
    except Exception:  # noqa
        return 90.0


def _clear_m():
    try:
        import twai_patharound as PA
        return float(PA.PA1_CLEAR_M)
    except Exception:  # noqa
        return 20.0


def _side_clear_m():
    try:
        import twai_front2 as F2   # read only: F2 _Ctx.can, a side is open without another enemy this close
        return float(F2.H2_CLEAR_M)
    except Exception:  # noqa
        return 30.0


def _block(t, st):
    """'pike', 'phalanx' or None for the target t on the executor side."""
    if t is None or t.get("routing"):
        return None
    k = (st.get("fr1_blocks") or {}).get(t.get("id"))
    if k:
        return k
    pikes = set(st.get("pk90_pikes") or ()) | set(st.get("pk1_fronts") or ())
    return "pike" if t.get("id") in pikes else None


def kind_db(db, typ):
    """Tactician side: 'pike' (twai_pikes.pike), 'phalanx' (a phalanx ability) or None. Cached per database."""
    c = db.__dict__.setdefault("_fr1_kind", {})
    if typ not in c:
        k = None
        try:
            import twai_pikes as PK
            if PK.pike(db, typ):
                k = "pike"
            else:
                import twai_phalanx as PH
                k = "phalanx" if (db.get(typ) and PH.phal_keys(db, typ)) else None
        except Exception:  # noqa
            k = None
        c[typ] = k
    return c[typ]


def _facing(t, st, m):
    """Unit vector of the block's facing: the bridge bearing (0 = +z), else the executor's estimate."""
    b = t.get("bearing")
    if b is not None:
        r = math.radians(b)
        return (math.sin(r), math.cos(r))
    import twai_exec as X
    return X.facing_of(t, st, exclude=((m or {}).get("group") or {}).get("units") or ())


def _half(t):
    import twai_patharound as PA
    return PA.half_width(t)


def angle(t, u, st=None, m=None):
    """Signed bearing of u seen from the block t, off its facing: 0 = front, + = its right, -180 / 180 = rear."""
    f = _facing(t, st or {}, m)
    r = (f[1], -f[0])
    v = (u["x"] - t["x"], u["z"] - t["z"])
    if math.hypot(*v) < 1e-6:
        return 0.0
    return math.degrees(math.atan2(v[0] * r[0] + v[1] * r[1], v[0] * f[0] + v[1] * f[1]))


def _point(t, f, phi, rad):
    r = (f[1], -f[0])
    a = math.radians(phi)
    return (t["x"] + rad * (math.cos(a) * f[0] + math.sin(a) * r[0]),
            t["z"] + rad * (math.cos(a) * f[1] + math.sin(a) * r[1]))


def _seg_dist(c, a, b):
    """Distance of point c from the segment a-b."""
    ab = (b[0] - a[0], b[1] - a[1])
    n = ab[0] ** 2 + ab[1] ** 2
    if n < 1e-9:
        return _d(c, a)
    k = max(0.0, min(1.0, ((c[0] - a[0]) * ab[0] + (c[1] - a[1]) * ab[1]) / n))
    return _d(c, (a[0] + k * ab[0], a[1] + k * ab[1]))


def _side_of(phi):
    a = abs(phi)
    if a < FR1_FRONT_DEG:
        return None
    if a > FR1_REAR_GO_DEG:
        return "rear"
    return "right" if phi > 0 else "left"


def _contact(t, u):
    return _d(_p(t), _p(u)) < max(FR1_MELEE_M, _half(t) + FR1_MELEE_PAD_M)


def _bearing(a, b):
    """Bearing like the bridge (0 = +z) from a to b."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


# ---------------------------------------------------------------- side allocation (F3's order, executor memory)

def _claims(ex):
    return ex.__dict__.setdefault("_fr1", {"claims": {}})["claims"]


def taken(ex, u, t, st):
    """Sides of t held by other own units: in contact by their bearing, or claimed by another FR1 walker."""
    now = st.get("tick") or 0
    out = {}
    for k, (uid, tick) in list((_claims(ex).get(t["id"]) or {}).items()):
        if uid != u["id"] and now - tick <= SPD.window(None, FR1_CLAIM_S, now):   # SPD1
            out[k] = uid
    for a in st.get("units") or ():
        if a.get("side") != u.get("side") or a["id"] == u["id"] or a.get("men", 0) <= 0 or a.get("routing"):
            continue
        if a.get("kind") == "ship" or not _contact(t, a):
            continue
        k = _side_of(angle(t, a, st))
        if k and k not in out:
            out[k] = a["id"]
    return out


def routes(how, phi):
    """Candidate routes (side key, walk direction +1 right / -1 left, wide arc in front) in F3's order: own side first
    (rear order: rear, near flank, far flank via the rear; flank order: near, rear, far), then the other side wide
    (rear order: rear first)."""
    own = 1 if phi >= 0 else -1
    near = "right" if own > 0 else "left"
    far = "left" if own > 0 else "right"
    keys = ("rear", near, far) if how == "rear" else (near, "rear", far)
    wide = ("rear", far) if how == "rear" else (far, "rear")
    return [(k, own, False) for k in keys] + [(k, -own, True) for k in wide]


def pick(how, phi, held, keep=None, ok=None):
    """Route (key, dir, wide) for an attack: the kept one while free and open, else the first free and open one.
    held: side keys of other own units. ok(route) -> True when the way is open (None: all open). None: no open way.
    All open ways held: the first open one (shared)."""
    ok = ok or (lambda r: True)
    if keep and keep[0] not in held and ok(keep):
        return keep
    cand = routes(how, phi)
    open_ = [r for r in cand if ok(r)]
    free = [r for r in open_ if r[0] not in held]
    return (free or open_ or [None])[0]


def _claim(ex, uid, tid, key, now):
    c = _claims(ex).setdefault(tid, {})
    for k in [k for k, v in c.items() if v[0] == uid and k != key]:
        del c[k]
    if key not in c or c[key][0] == uid or now - c[key][1] > SPD.window(None, FR1_CLAIM_S, now):   # SPD1
        c[key] = (uid, now)


# ---------------------------------------------------------------- the walk round

def _goal_angle(key, dirn):
    if key == "rear":
        return 180.0 * dirn
    return FR1_FLANK_DEG if key == "right" else -FR1_FLANK_DEG


def _along(phi, goal, dirn):
    """Angles measured along the walk direction: (a, g). a in (-180, 180], g in (0, 360)."""
    a = phi * dirn
    if a <= -180.0:
        a += 360.0
    g = goal * dirn
    if g <= 0:
        g += 360.0
    return a, g


def waypoint(t, f, here, phi, route, rad):
    """Next point of the walk: direct to the run-up point when the leg keeps clear of the block and does not cross its
    front, else one step along the circle in the walk direction (wide arc while in front on a wide route)."""
    key, dirn, wide = route
    goal = _goal_angle(key, dirn)
    a, g = _along(phi, goal, dirn)
    p_goal = _point(t, f, goal, rad)
    if a >= 0 and _seg_dist(_p(t), here, p_goal) >= FR1_DIRECT_K * rad:
        return p_goal
    d = _d(here, _p(t))
    step = FR1_FRONT_STEP_DEG if (abs(phi) < FR1_FRONT_DEG and d < rad) else FR1_STEP_DEG
    nxt = a + max(-FR1_STEP_DEG, min(step, g - a))
    r = rad * FR1_WIDE_K if (wide and abs(nxt) < 90.0) else rad
    return _point(t, f, dirn * nxt, r)


def path(t, f, here, phi, route, rad):
    """The planned way as points: the unit, the arc points every FR1_STEP_DEG, the run-up point, the block's side."""
    key, dirn, wide = route
    goal = _goal_angle(key, dirn)
    a, g = _along(phi, goal, dirn)
    pts, x = [here], a
    while x < g - 1e-6:
        x = min(g, x + FR1_STEP_DEG)
        pts.append(_point(t, f, dirn * x, rad * FR1_WIDE_K if (wide and abs(x) < 90.0) else rad))
    if len(pts) == 1:
        pts.append(_point(t, f, goal, rad))
    pts.append(_point(t, f, goal, _half(t) + 5.0))
    return pts


def blocker(t, f, here, phi, route, rad, others):
    """The other enemy unit that closes this way (route waypoints, run-up point, last leg), or None. Clearance as PA1
    (half width plus PA1_CLEAR_M) and F2 _Ctx.can (no enemy within H2_CLEAR_M of the run-up point)."""
    pts = path(t, f, here, phi, route, rad)
    clear, side_m = _clear_m(), _side_clear_m()
    run_up = pts[-2]
    for o in others:
        lim = _half(o) + clear
        if _d(_p(o), run_up) < side_m:
            return o
        for i, (a, b) in enumerate(zip(pts, pts[1:])):
            if i == 0 and _d(_p(o), here) < FR1_NEAR_FOE_M:
                continue
            if _seg_dist(_p(o), a, b) < lim:
                return o
    return None


def _go(key, phi, mem, contact, beside):
    """True: the attack may run now (angle over the start limit, or kept above PIKE_MIN_DEG, or held in melee)."""
    a, lo = abs(phi), min_deg()
    if mem.get("go") and contact:
        return True   # in melee from the side or rear: stays (never pulled out)
    if contact and a > lo and beside:   # beside the block's end or behind it, not mixed into its front
        return True
    if mem.get("go") and a > lo:
        return True
    if key == "rear":
        return a > FR1_REAR_GO_DEG
    return a > FR1_GO_DEG and (phi > 0) == (key == "right")


def _note(mem, uid, tid, what, text):
    if mem.get("said") != (tid, what):
        mem["said"] = (tid, what)
        _say(text)


def active(st):
    st = st or {}
    return FR1_ON and bool(st.get("pa1_field")) and st.get("phase") != "deploy"


def _others(u, t, st):
    return [e for e in st.get("units") or () if e.get("side") != u.get("side") and e["id"] != t["id"]
            and e.get("kind") != "ship" and e.get("men", 0) > 0 and not e.get("routing")
            and e["id"] not in (st.get("cmd4_engaged") or ())]   # CMD4: a rider the cavalry group charges blocks nothing


def order(ex, u, m, t, foes, st, gait):
    """Executor.attack_order hook: None (not FR1: old code), "go" (attack now) or an order (move, halt)."""
    try:
        g = (m or {}).get("group") or {}
        how = g.get("attack_from")
        if not how or not active(st) or t is None or u.get("kind") not in ("inf", "cav", "other"):
            return None
        if g.get("keep_range_m") and not g.get("melee"):
            return None   # missile cavalry in fire mode shoots from range
        blk = _block(t, st)
        if blk is None:
            return None
        how = "rear" if how == "rear" else "flank"
        uid, tid, now = u["id"], t["id"], st.get("tick") or 0
        mem = m.get("fr1")
        if not mem or mem.get("tid") != tid:
            mem = m["fr1"] = {"tid": tid, "t0": now}
        f = _facing(t, st, m)
        phi = angle(t, u, st, m)
        here = _p(u)
        d, hw = _d(here, _p(t)), _half(t)
        rad = hw + FR1_OFFSET_M
        contact = _contact(t, u)
        what = "the pikes" if blk == "pike" else "the phalanx"
        beside = abs(d * math.sin(math.radians(phi))) >= hw or d * math.cos(math.radians(phi)) <= -FR1_BEHIND_M
        others = _others(u, t, st)
        seen = {}

        def ok(r):
            if r not in seen:
                seen[r] = blocker(t, f, here, phi, r, rad, others)
            return seen[r] is None
        key0 = (mem.get("key"), mem.get("dir"), mem.get("wide")) if mem.get("key") else None
        import twai_flankfall as FF   # FR2: a latched attack on an enemy in melee goes on (no flip back to the walk)
        o2 = FF.keep(ex, u, m, t, st) if FF.FR2_ON else None
        if o2 is not None:
            return o2
        held = taken(ex, u, t, st)
        if mem.get("go") or (contact and beside):
            route = pick(how, phi, held, key0)   # attacking or in contact from the side: no way check needed
        else:
            route = pick(how, phi, held, key0, ok)
        if route is None:
            if _go(mem.get("key") or "rear", phi, mem, contact, beside):
                route = key0 or routes(how, phi)[0]
            else:
                import twai_flankfall as FF   # FR2: both ways blocked, target bound: attack an enemy in melee
                o2 = FF.blocked(ex, u, m, t, st, foes=foes, gait=gait) if FF.FR2_ON else None
                if o2 is not None:
                    return o2
                mem["go"] = False
                by = ", ".join(sorted(set(o["id"] for o in seen.values() if o))) or "?"
                ex.status[uid] = "FR1: holds, both ways round %s blocked by %s (no frontal attack)" % (tid, by)
                _note(mem, uid, tid, "blocked", "FR1: %s holds: both ways round %s %s blocked by %s (no frontal "
                      "attack)" % (uid, what, tid, by))
                return ("halt", u["x"], u["z"], _bearing(here, _p(t)))
        key = route[0]
        mem["key"], mem["dir"], mem["wide"] = route
        _claim(ex, uid, tid, key, now)
        side = "rear" if key == "rear" else key + " flank"
        if _go(key, phi, mem, contact, beside):
            o = SL.fr1_leg(u, t, st, gait, contact) if SL.GS1_ON else None   # GS1: own unit in the general's lane
            if o is not None:
                return o
            if not mem.get("go"):
                _note(mem, uid, tid, "go", "FR1: %s attacks %s %s from its %s (%.0f deg off its front%s)" % (
                    uid, what, tid, side, abs(phi), ", in contact" if contact else ""))
            mem["go"], mem["t0"] = True, now
            return "go"
        mem["go"] = False
        st.setdefault("fr1_walk", set()).add(uid)
        if now - mem.get("t0", now) > FR1_MAX_S and abs(phi) >= FR1_FRONT_DEG:
            ex.status[uid] = "FR1: holds at the run-up point of %s (no way to its %s in %d s, no frontal attack)" % (
                tid, side, FR1_MAX_S)
            _note(mem, uid, tid, "hold", "FR1: %s holds outside the front of %s %s: no way to its %s in %d s" % (
                uid, what, tid, side, FR1_MAX_S))
            return ("halt", u["x"], u["z"], _bearing(here, _p(t)))
        p = waypoint(t, f, here, phi, route, rad)
        import twai_patharound as PA
        o = PA.via(ex, u, m, p, t, foes, st, gait)
        if o is not None and o[0] == "halt":
            ex.status[uid] = "FR1: holds at the run-up point to %s, no free way to its %s (no frontal attack)" % (
                tid, side)
            _note(mem, uid, tid, "hold", "FR1: %s holds: no free way round %s %s to its %s (no frontal attack)" % (
                uid, what, tid, side))
            return o
        via = ", the other way round (wide, in front)" if route[2] else ""
        ex.status[uid] = "FR1: goes round %s %s to its %s%s (%.0f deg off its front)" % (what, tid, side, via, abs(phi))
        _note(mem, uid, tid, "round %s %s" % (key, route[2]), "FR1: %s goes round %s %s to its %s%s (%.0f m away, "
              "%.0f deg off its front, no attack from the front)" % (uid, what, tid, side, via, d, abs(phi)))
        return o or ("move", p[0], p[1], gait, _bearing(p, _p(t)))
    except Exception:  # noqa
        return None


def ways_blocked(db, u, t, st, how):
    """LR1b: FR1's verdict for a new attack of u on t from how ("rear"/"flank") before it is given: the ids of the
    enemy units that close every way round (order() would hold or hand over to FR2), else None. Same scope and
    route test as order(); the block kind from the database (LR1 runs before the tick's publish)."""
    try:
        if not FR1_ON or not how or t is None or t.get("routing") or u.get("kind") not in ("inf", "cav", "other"):
            return None
        if not (_block(t, st) or kind_db(db, t.get("type"))):
            return None
        f, phi, here = _facing(t, st, None), angle(t, u, st, None), _p(u)
        d, hw = _d(here, _p(t)), _half(t)
        contact = _contact(t, u)
        beside = abs(d * math.sin(math.radians(phi))) >= hw or d * math.cos(math.radians(phi)) <= -FR1_BEHIND_M
        if contact and beside:
            return None   # order(): in contact from the side, no way check
        rad, others = hw + FR1_OFFSET_M, _others(u, t, st)
        by = [blocker(t, f, here, phi, r, rad, others) for r in routes("rear" if how == "rear" else "flank", phi)]
        if any(o is None for o in by) or _go("rear", phi, {}, contact, beside):
            return None
        return sorted(set(o["id"] for o in by))
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- tactician side

def publish(tac, st, foes):
    """Field branch, once per tick: st["fr1_blocks"] for the executor and the pending FR1 log lines to tac.log."""
    try:
        if not FR1_ON:
            return
        out = {}
        for e in foes or ():
            k = kind_db(tac.db, e.get("type"))
            if k:
                out[e["id"]] = k
        st["fr1_blocks"] = out
        flush(getattr(tac, "log", None))
    except Exception:  # noqa
        pass


def flush(log):
    """Write the pending FR1 lines through log (a callable) and clear them."""
    lines = list(_LINES)
    del _LINES[:]
    if log is not None:
        for s in lines:
            log(s)
    return lines
