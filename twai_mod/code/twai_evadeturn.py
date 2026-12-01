"""twai_evadeturn.py - SV3: missile riders evade approaching foot early and turn away from the threat first.

Owner finding, session 20261124_190959 (19:13:45 to 19:14:00): the javelin riders A1.5 threw at the missile foot E1.4
(SK1 fire attack) while the pikes E1.2 walked up from the front. SV1 evaded only in melee contact (24 m), and the run
back to the own spears lay about 170 deg off the riders' facing: the unit wheeled in an arc and first rode 8 m toward
the pikes ("that was very close").

a. Early evade (`early`, called by twai_skirmevade._apply after the SV2 ring): the nearest enemy melee foot (pikes and
   spears first) that closes in on the rider (its own motion toward it, SV1 approach, at least SV3_CLOSE_MPS; a
   standing block never counts) and is not bound in melee with another own unit is a threat when the distance falls
   below SV3_KEEP_M (melee contact) + the turn margin. Turn margin = the rider's time loss to turn away and start
   (twai_escape.loss, GE3 owner values) times its json speed_run, plus what the foot closes meanwhile (that time +
   SV3_REACT_S), at least SV3_PIKE_FLOOR_M (pikes, spears) or SV3_FOOT_FLOOR_M (other melee foot). While evading
   the limit is SV1_KEEP_F times wider (no flapping). The threat has a 4th field: SV1 evades it also during SK1's
   fire attack (the game did not dodge the pikes). Farther out the skirmish shots go on.
b. Turn away first (`turn`, after SV1 writes its evade group and after ESC1 writes a run to own spears): a rider
   whose run point lies more than SV3_TURN_DEG off its facing gets a side leg: SV3_LEG_M at SV3_SIDE_DEG (widened up
   to SV3_SIDE_MAX_DEG) off the facing, on the side away from the threat, else away from other enemies, else toward
   the run point. The leg never brings it closer to the threat, never toward it, never near another enemy or into a
   pike or spear front (twai_escape.braced), never off the known map bounds (no clamp). It goes out as the group's
   executor waypoint (the group's point stays the run point); it ends when the rider is within the executor's
   WAYPOINT_REACHED of it, has turned to within SV3_TURN_DEG of the run point, or after SV3_LEG_S.
   ESC1 judges the real path: `plan` gives the leg for a run, `forecast` runs ESC1's forecast over both legs with a
   second turn loss at the side point.
c. SV3b, no evade loop (`hold`, called by twai_skirmevade._apply on every tick the rider does not evade): after an
   early evade from foot F the rider takes no fire attack (SK1, PT1 keep range) whose ride or shooting spot (the
   target, keep_range_m or the missile range toward the rider) passes within F's evade radius (SV3_KEEP_M + turn
   margin) + SV3B_EXTRA_M (the spot also + what F walks during the ride). It shoots the nearest other enemy foot
   outside it (kept while valid), else it waits at SV1's evade point (behind the own spears). The hold ends at once
   when F stops (its pace below SV3_CLOSE_MPS; a foot that walks on still counts, also past a rider on its flank),
   turns away (moves away from the rider at SV3_CLOSE_MPS), routs, dies or binds with another own unit, and
   SV3B_COOL_S after F was last seen closing when that cannot be measured (unseen, no history). An exit or emergency claim (ARB1) is never held;
   a plan task or directive is held with a log line.

Switch SV3_ON (False = as before), SV3B_ON (False = SV3 only). State tac._sv3 {"leg": {uid: {...}}, "said": {},
"cool": {uid: {"f", "t0", "seen", "alt", "wait"}}}. Never raises into the caller.
Logs: "SV3: A1.5 evades E1.2 early (58 m, closing 2.5 m/s, turn margin 45 m)",
      "SV3: A1.5 turns away left first (wp (x, z)), then (x, z)",
      "SV3b: A1.5 holds the fire attack on E1.4 (E1.2 closing, 64 m of 70 m), 14 s" (then "shoots E1.3 instead"
      or "waits at (x, z)"), "SV3b: A1.5 cool-down on E1.2 over (E1.2 stops), fire attacks free".
"""
import math
import sys

SV3_ON = True               # SV3 (owner finding 24.11.): early evade from closing foot, turn away first (False = as before)

SV3_KEEP_M = 25.0           # = twai_tactics.CONTACT: the gap the rider must never lose (melee contact between centres)
SV3_PIKE_FLOOR_M = 45.0     # turn margin at least this much against pikes and spears (guess, game test)
SV3_FOOT_FLOOR_M = 30.0     # ... against other melee foot (guess)
SV3_CLOSE_MPS = 1.0         # the foot closes in when it moves toward the rider at least this fast (SV1 approach)
SV3_REACT_S = 2.0           # state + order delay: the foot keeps closing this long before the rider starts to turn
SV3_TURN_DEG = 100.0        # a run point farther off the facing than this gets a side leg first
SV3_SIDE_DEG = 90.0         # the side leg: this far off the facing ...
SV3_SIDE_MAX_DEG = 135.0    # ... widened in SV3_SIDE_STEP steps up to this when the leg would not open the distance
SV3_SIDE_STEP = 15.0
SV3_LEG_M = 40.0            # length of the side leg (must exceed twai_exec.WAYPOINT_REACHED, 25 m)
SV3_LEG_S = 8               # a side leg ends after this many seconds at the latest
SV3_AHEAD_DEG = 15.0        # a threat within this angle of the facing has no side (other enemies decide)
SV3_OTHER_M = 60.0          # another enemy this near the side point makes that side worse
SV3_CLEAR_M = 35.0          # no side leg passes another enemy this close (= CONTACT x 1.4)
SV3_FRONT_M = 60.0          # pike and spear fronts within this distance of the side point block that side
SV3_EDGE_M = 20.0           # the side point keeps this far inside the known map bounds
SV3_SAME_M = 60.0           # a run point moved this far is a new run (a new side leg may follow)
SV3_FORGET_S = 2            # a leg not refreshed this long is forgotten
SV3B_ON = True              # SV3b (owner risk 25.11.): no fire attack into the radius of the foot it evaded (False = SV3)
SV3B_COOL_S = 20            # closing not measurable this long (unseen, no history): the hold ends (guess, game test)
SV3B_EXTRA_M = 15.0         # the ride and the shooting spot keep this much beyond F's evade radius (guess)
SV3B_SAY_S = 10             # a hold line for the same rider and target at most this often
ROLE = "missile_cav"


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _val(mod, name, default):
    try:
        return getattr(_mod(mod), name, default)
    except Exception:  # noqa: BLE001
        return default


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _bear(a, b):
    """Bearing from a to b in degrees, twai_escape.loss convention (atan2(dx, dz))."""
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1]))


def _off(a, b):
    """Absolute difference of two bearings, 0 to 180."""
    return abs((a - b + 180.0) % 360.0 - 180.0)


def _dir(deg):
    r = math.radians(deg)
    return (math.sin(r), math.cos(r))


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _alive(e):
    return not e.get("routing") and (e.get("men") or 0) > 0 and e.get("visible") is not False \
        and e.get("kind") != "ship"


def _mem(tac):
    m = tac.__dict__.get("_sv3")
    if m is None:
        m = tac.__dict__["_sv3"] = {"leg": {}, "said": {}}
    m.setdefault("cool", {})   # SV3b
    return m


def _say(tac, key, text, every=30):
    m, now = _mem(tac), getattr(tac, "tick", 0) or 0
    if now - m["said"].get(key, -9999) >= every:
        m["said"][key] = now
        try:
            tac.log(text)
        except Exception:  # noqa: BLE001
            pass


def _seg(p, a, b):
    """Distance of point p from segment a-b."""
    ax, az, bx, bz = a[0], a[1], b[0], b[1]
    vx, vz = bx - ax, bz - az
    n = vx * vx + vz * vz
    t = 0.0 if n <= 1e-9 else max(0.0, min(1.0, ((p[0] - ax) * vx + (p[1] - az) * vz) / n))
    return math.hypot(p[0] - ax - t * vx, p[1] - az - t * vz)


# ---------------------------------------------------------------- a. early evade
SV3_VCAP_K = 1.25          # fix 25.11.: a closing speed above this times the unit's charge speed is a position jump


def _vcap(tac, e, v):
    """Closing speed capped at SV3_VCAP_K x the enemy's charge (else run) speed from the data: a position jump in the
    state (teleport, a late frame) must not give a huge margin and an evade from far away. None stays None."""
    if v is None:
        return None
    d = tac.db.get(e.get("type")) or {}
    top = d.get("speed_charge") or d.get("speed_run") or 0
    return min(v, SV3_VCAP_K * float(top)) if top else v


def margin(tac, u, e, v):
    """(turn margin m, pike or spear) of rider u against closing foot e (closing speed v)."""
    T, ESC = _mod("twai_tactics"), _mod("twai_escape")
    pike = T.is_spear(tac.db.get(e.get("type")) or {}, _role(tac, e))
    here, ep = _p(u), _p(e)
    n = _d(here, ep) or 1.0
    away = (here[0] + (here[0] - ep[0]) / n * 50.0, here[1] + (here[1] - ep[1]) / n * 50.0)
    turn = ESC.loss(u, away)
    vr = ESC.speed(tac, u) or 0.0
    m = turn * vr + max(v, 0.0) * (turn + SV3_REACT_S)
    return max(SV3_PIKE_FLOOR_M if pike else SV3_FOOT_FLOOR_M, m), pike


def foot_threat(tac, st, u, foes, now, keep=False):
    """(enemy, distance, closing m/s, margin m, contact s) of the closing melee foot u must evade early, or None.
    Pikes and spears before other foot, then the sooner contact."""
    T, SV = _mod("twai_tactics"), _mod("twai_skirmevade")
    f = SV.SV1_KEEP_F if keep else 1.0
    here, best = _p(u), None
    others = [x for x in tac.own(st) if x["id"] != u["id"]]
    for e in foes or ():
        if e.get("side") != "E" or not _alive(e) or e.get("kind") != "inf":
            continue   # melee foot only (no riders, artillery, elephants or chariots)
        r = _role(tac, e)
        if T.is_cav(r) or T.is_missile(r):
            continue
        d = _d(here, _p(e))
        if d <= SV.SV1_CONTACT_M or d > f * (SV3_KEEP_M + SV3_PIKE_FLOOR_M) * 3.0:
            continue   # contact is SV1's own case; far beyond any margin
        v = _vcap(tac, e, SV.approach(tac, e, u, now))
        if v is None or v < SV3_CLOSE_MPS:
            continue   # standing or walking past: no early evade, the shots go on
        if tac.contacts(e, others):
            continue   # bound in melee with another own unit
        mg, pike = margin(tac, u, e, v)
        if d > f * (SV3_KEEP_M + mg):
            continue
        ttc = (d - SV.SV1_CONTACT_M) / max(v, 0.1)
        cand = ((0 if pike else 1, ttc), e, d, v, mg, ttc)
        if best is None or cand[0] < best[0]:
            best = cand
    return None if best is None else best[1:]


def early(tac, st, u, foes, now, rec, t):
    """twai_skirmevade._apply: SV1's threat t, or the early foot threat as (enemy, d, why, True) (4th field: evade
    also during SK1's fire attack). Contact and cavalry threats stay as they are."""
    if not SV3_ON:
        return t
    try:
        T, SV = _mod("twai_tactics"), _mod("twai_skirmevade")
        if t is not None and (t[2] == "in melee contact" or len(t) >= 4 or T.is_cav(SV._role(tac, t[0]))):
            return t
        ft = foot_threat(tac, st, u, foes, now, rec is not None)
        if ft is None:
            return t
        e, d, v, mg, ttc = ft
        if SV3B_ON:   # SV3b: the cool-down on fire attacks into e's radius starts (or goes on) with this evade
            c = _mem(tac)["cool"].get(u["id"])
            if c is None or c.get("f") != e["id"]:
                c = _mem(tac)["cool"][u["id"]] = {"f": e["id"], "t0": now, "alt": None, "wait": None}
            c["seen"] = now
        if rec is None:
            _say(tac, ("early", u["id"], e["id"]), "SV3: %s evades %s early (%.0f m, closing %.1f m/s, turn margin "
                 "%.0f m)" % (u["id"], e["id"], d, v, mg))
        return (e, d, "early: closes in at %.1f m/s, turn margin %.0f m, contact in %.1f s" % (v, mg, ttc), True)
    except Exception:  # noqa: BLE001
        return t


# ---------------------------------------------------------------- b. turn away first
def _blocked(tac, u, wp, e, foes):
    """Why the side point wp is no good, or None."""
    here = _p(u)
    ep = _p(e)
    if _d(wp, ep) <= _d(here, ep) or (wp[0] - here[0]) * (ep[0] - here[0]) + (wp[1] - here[1]) * (ep[1] - here[1]) >= 0:
        return "toward the threat"
    mb = getattr(tac, "map_bounds", None)
    if mb:
        x0, x1, z0, z1 = mb
        if not (x0 + SV3_EDGE_M <= wp[0] <= x1 - SV3_EDGE_M and z0 + SV3_EDGE_M <= wp[1] <= z1 - SV3_EDGE_M):
            return "off the map"
    ESC = _mod("twai_escape")
    probe = {"x": wp[0], "z": wp[1]}
    for x in foes or ():
        if x.get("side") != "E" or x["id"] == e["id"] or not _alive(x):
            continue
        if _seg(_p(x), here, wp) < SV3_CLEAR_M:
            return "past %s" % x["id"]
        if _d(_p(x), wp) <= SV3_FRONT_M and ESC.braced(tac, x, probe):
            return "into the front of %s" % x["id"]
    return None


def side_leg(tac, st, u, to, e, foes):
    """(side point, 'left'/'right') for the run of u to `to` away from e, or None (no leg needed or both sides
    blocked). Left = counter-clockwise from the facing (bearing minus the angle)."""
    b = u.get("bearing")
    if b is None or u.get("kind") != "cav" or _role(tac, u) != ROLE:
        return None   # missile riders only (shock and melee riders keep ESC1's straight run)
    if _mod("twai_gen4").no_leg(tac, u, e):
        return None   # GEN4 F5: the threat charges faster than we run: straight away, no side leg
    here = _p(u)
    if _d(here, to) <= SV3_LEG_M + _val("twai_exec", "WAYPOINT_REACHED", 25.0) or _off(_bear(here, to), float(b)) <= SV3_TURN_DEG:
        return None
    b = float(b)
    ep = _p(e)
    tb = _bear(here, ep)
    tside = (tb - b + 180.0) % 360.0 - 180.0   # > 0: the threat stands right of the facing
    fside = (_bear(here, to) - b + 180.0) % 360.0 - 180.0
    best = None
    for s, name in ((-1, "left"), (1, "right")):
        a, wp = SV3_SIDE_DEG, None
        while a <= SV3_SIDE_MAX_DEG + 1e-6:
            dv = _dir(b + s * a)
            cand = (here[0] + dv[0] * SV3_LEG_M, here[1] + dv[1] * SV3_LEG_M)
            if _blocked(tac, u, cand, e, foes) is None:
                wp = cand
                break
            a += SV3_SIDE_STEP
        if wp is None:
            continue
        near = min([_d(wp, _p(x)) for x in foes or () if x.get("side") == "E" and x["id"] != e["id"] and _alive(x)]
                   or [999.0])
        away_threat = abs(tside) > SV3_AHEAD_DEG and s * tside < 0
        key = (near >= SV3_OTHER_M, away_threat, min(near, 150.0), s * fside > 0)
        if best is None or key > best[0]:
            best = (key, wp, name)
    return None if best is None else ((round(best[1][0], 1), round(best[1][1], 1)), best[2])


def _live(m, uid, to, now):
    """The stored leg of uid for the run to `to` (still fresh), else None."""
    lg = m["leg"].get(uid)
    if lg is None or now - lg["seen"] > SV3_FORGET_S or _d(lg["to"], to) > SV3_SAME_M:
        return None
    return lg


def plan(tac, st, u, to, e, foes):
    """[side point] the run of u to `to` takes first (ESC1's real path), or None. Changes no state."""
    if not SV3_ON:
        return None
    try:
        now = st.get("tick") or 0
        lg = _live(_mem(tac), u["id"], to, now)
        if lg is not None:
            return None if lg["done"] or lg["wp"] is None else [lg["wp"]]
        sl = side_leg(tac, st, u, to, e, foes)
        return None if sl is None else [sl[0]]
    except Exception:  # noqa: BLE001
        return None


def _done(tac, u, lg, to, now):
    here = _p(u)
    if _d(here, lg["wp"]) <= _val("twai_exec", "WAYPOINT_REACHED", 25.0):
        return "at the side point"
    b = u.get("bearing")
    if b is not None and _off(_bear(here, to), float(b)) <= SV3_TURN_DEG:
        return "turned"
    if now - lg["t0"] >= SV3_LEG_S:
        return "time"
    return None


def turn(tac, st, g, u, e, foes):
    """After a run group g of rider u away from e is written (single unit move): adds the side leg as the group's
    waypoint while it is needed. Never raises."""
    if not SV3_ON or g is None or g.get("task") != "move" or u.get("kind") != "cav":
        return
    try:
        pos = [p for p in g.get("positions") or () if p.get("unit") == u["id"]]
        to = (float(pos[0]["x"]), float(pos[0]["z"])) if pos else tuple(float(c) for c in (g.get("to") or ())[:2])
        if len(to) != 2:
            return
        m, now, uid = _mem(tac), st.get("tick") or 0, u["id"]
        lg = _live(m, uid, to, now)
        if lg is None:
            sl = side_leg(tac, st, u, to, e, foes)
            lg = m["leg"][uid] = {"wp": sl[0] if sl else None, "side": sl[1] if sl else None, "to": to, "t0": now,
                                  "seen": now, "done": sl is None, "said": False}
        lg["seen"], lg["to"] = now, to
        if lg["done"]:
            return
        if _done(tac, u, lg, to, now):
            lg["done"] = True
            return
        if not lg["said"]:
            lg["said"] = True
            _say(tac, ("turn", uid, lg["wp"]), "SV3: %s turns away %s first (wp (%.0f, %.0f)), then (%.0f, %.0f)" % (
                uid, lg["side"], lg["wp"][0], lg["wp"][1], to[0], to[1]), 0)
        g["waypoints"], g["sv3_leg"] = [[lg["wp"][0], lg["wp"][1]]], True
    except Exception:  # noqa: BLE001
        pass


def via(tac, g):
    """twai_escape._apply: the waypoints of run group g ESC1 must judge (SV3's side leg), or None."""
    if not SV3_ON or not g or not g.get("sv3_leg"):
        return None   # only SV3's own side legs (other modules' waypoint groups are judged as before)
    w = g.get("waypoints") or ()
    return [(float(p[0]), float(p[1])) for p in w if len(p) == 2] or None


def forecast(u, pts, e, vr, ve, turn_s, safe):
    """twai_escape.forecast over the path pts (side point(s), then the run point): `turn_s` before the first leg, a
    GE3 turn loss scaled by the angle at each side point (moving, no start loss). Same result as
    twai_escape.forecast: (caught time or None, (safe time, id) or None, arrival time)."""
    ESC = _mod("twai_escape")
    C = _val("twai_tactics", "CONTACT", 25.0)
    tl = _val("twai_genguard", "GE3_TURN_S", ESC.ESC1_TURN_S)
    here, ep = _p(u), _p(e)
    segs, t, p, prev = [], float(turn_s), here, None
    for q in pts:
        L = _d(p, q)
        if L <= 1e-6:
            continue
        bq = _bear(p, q)
        if prev is not None:
            t += tl * _off(bq, prev) / 180.0
        segs.append((t, t + L / vr, p, q))
        t, p, prev = t + L / vr, q, bq
    arrive = t

    def at(tt):
        r = here
        for t0, t1, a, b in segs:
            if tt < t0:
                return r
            if tt <= t1:
                k = (tt - t0) / (t1 - t0) if t1 > t0 else 1.0
                return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            r = b
        return r

    caught = safe_t = None
    tt, end = 0.0, arrive
    while tt <= end + 1e-9:
        r = at(tt)
        if safe_t is None:
            hit = [sid for q, sid in safe if _d(r, q) <= ESC.ESC1_SAFE_M]
            if hit:
                safe_t = (tt, hit[0])
                end = max(end, tt + ESC.ESC1_SAFE_S)
        if _d(r, ep) - C <= ve * tt:
            caught = tt
            break
        tt += ESC.ESC1_STEP_S
    return caught, safe_t, arrive


# ---------------------------------------------------------------- c. SV3b: no evade loop in front of closing foot
def _spot(u, x, keep):
    """Where rider u shoots target x from: keep metres from x toward u (u's own place when nearer)."""
    here, xp = _p(u), _p(x)
    n = _d(here, xp)
    if n <= keep or n <= 1e-6:
        return here
    return (xp[0] + (here[0] - xp[0]) / n * keep, xp[1] + (here[1] - xp[1]) / n * keep)


def _gap(tac, u, x, keep, f, v, rad):
    """(gap m, limit m) of the tighter part: the ride (closest approach to F against rad) or the shooting spot (its
    distance from F against rad plus what F closes at v while the rider rides there at its json speed_run)."""
    here, s, fp = _p(u), _spot(u, x, keep), _p(f)
    vr = _mod("twai_escape").speed(tac, u) or 0.0
    ride = (_seg(fp, here, s), rad)
    spot = (_d(fp, s), rad + v * _d(here, s) / max(vr, 1.0))
    return min(ride, spot, key=lambda a: a[0] - a[1])


def _pace(tac, e, now):
    """Ground speed (m/s) of enemy e over SV1_RATE_S of its position history, None without history."""
    SV = _mod("twai_skirmevade")
    old = [q for q in (getattr(tac, "poshist", None) or {}).get(e["id"]) or [] if now - q[0] >= SV.SV1_RATE_S]
    if not old or now - old[-1][0] <= 0:
        return None
    t0, x0, z0 = old[-1]
    return math.hypot(e["x"] - x0, e["z"] - z0) / float(now - t0)


def _held(tac, uid, now):
    """ARB1: an exit or emergency claim of another module holds uid (SV3b keeps out)."""
    try:
        A, SV = _mod("twai_arbclaim"), _mod("twai_skirmevade")
        if not A.active(tac):
            return False
        c = A.claim_of(tac, uid, now)
        return c is not None and not SV._arb_own(c) and c.get("cls") in SV.SV1_ARB_BLOCK
    except Exception:  # noqa: BLE001
        return False


def _over(tac, uid, c, why):
    _mem(tac)["cool"].pop(uid, None)
    _say(tac, ("cool", uid, c["f"], c["t0"]), "SV3b: %s cool-down on %s over (%s), fire attacks free" % (
        uid, c["f"], why), 0)


def hold(tac, st, groups, u, g, foes, now):
    """twai_skirmevade._apply, a rider that does not evade this tick: SV3b (module text c). True when the rider's group
    was replaced (another target or the wait point). Never raises."""
    if not (SV3_ON and SV3B_ON):
        return False
    try:
        return _hold(tac, st, groups, u, g, foes, now)
    except Exception:  # noqa: BLE001
        return False


def _hold(tac, st, groups, u, g, foes, now):
    uid = u["id"]
    c = _mem(tac)["cool"].get(uid)
    if c is None:
        return False
    SV, SK = _mod("twai_skirmevade"), _mod("twai_skirmcav")
    by = st.get("by_id") or {}
    f = by.get(c["f"])
    if f is None or f.get("routing") or (f.get("men") or 0) <= 0:
        _over(tac, uid, c, "%s gone or routing" % c["f"])
        return False
    if tac.contacts(f, [x for x in tac.own(st) if x["id"] != uid]):
        _over(tac, uid, c, "%s bound in melee" % c["f"])
        return False
    v = SV.approach(tac, f, u, now) if f.get("visible") is not False else None
    p = _pace(tac, f, now) if v is not None else None
    if v is None or p is None:
        if now - c["seen"] >= SV3B_COOL_S:
            _over(tac, uid, c, "%s not seen closing for %d s" % (c["f"], now - c["seen"]))
            return False
    elif v <= -SV3_CLOSE_MPS or p < SV3_CLOSE_MPS:   # a foot that walks on (also past a rider on the flank) still closes
        _over(tac, uid, c, "%s %s" % (c["f"], "turns away" if v <= -SV3_CLOSE_MPS else "stops"))
        return False
    else:
        c["seen"] = now
    gst = dict(st, pj2_db=getattr(tac, "db", None))
    if not g or not SK.missile_job(u, g, gst) or _held(tac, uid, now):
        return False   # no fire attack, or an exit or emergency claim: nothing to hold
    x = by.get(g.get("target") or "")
    if not SK._foe_ok(x):
        return False
    vv = max(p or 0.0, SV3_CLOSE_MPS)   # F's own pace: what it closes during the ride at most
    rad = SV3_KEEP_M + margin(tac, u, f, vv)[0] + SV3B_EXTRA_M
    keep = float(g.get("keep_range_m") or _mod("twai_pilanow").rng(u, gst) or 0.0)
    gap, lim = _gap(tac, u, x, keep, f, vv, rad)
    if gap >= lim:
        return False   # this fire attack keeps out of F's radius: it goes on

    def clear(e):
        if not SK._foe_ok(e) or e["id"] in (f["id"], x["id"]):
            return False
        a, b = _gap(tac, u, e, keep, f, vv, rad)
        return a >= b
    alt = by.get(c.get("alt") or "")
    if not clear(alt):
        live = [e for e in foes or () if SK._foe_ok(e) and e.get("kind") == "inf"
                and e["id"] not in (f["id"], x["id"])]   # foot only: no new fire attack on free riders
        PK, SPG = _mod("twai_pikes"), _mod("twai_spearguard")
        pool = PK.no_front(u, SPG.no_front(u, live, gst) if SPG.SP1_ON else live, gst) if live else []
        pool = [e for e in pool if clear(e)]
        alt = min(pool, key=lambda e: _d(_p(u), _p(e))) if pool else None
    head = "SV3b: %s holds the fire attack on %s (%s closing, %.0f m of %.0f m), %d s" % (
        uid, x["id"], f["id"], gap, lim, now - c["t0"])
    if alt is not None:   # a target it reaches from outside the radius (flank of his line, other targets)
        c["alt"] = alt["id"]
        new = dict(g, name="SV3b %s fires on %s" % (uid, alt["id"]), units=[uid], target=alt["id"])
        if g.get("positions"):
            new["positions"] = [p for p in g["positions"] if p.get("unit") == uid]
        SV._put(groups, uid, new)
        _say(tac, ("hold", uid, x["id"], alt["id"]), head + ", shoots %s instead" % alt["id"], SV3B_SAY_S)
        tac.notes[uid] = "SV3b: shoots %s, %s closes in front of %s" % (alt["id"], f["id"], x["id"])
        return True
    c["alt"] = None
    if c.get("wait") is None:   # SV1's evade point (behind the own spears), fixed for this cool-down
        c["wait"] = list(SV.evade_point(tac, st, u, f, foes, g)[0])
    w = c["wait"]
    new = SV._group(uid, w, _p(f), prefix="SV3b wait")
    new["run"] = False
    SV._put(groups, uid, new)
    _say(tac, ("hold", uid, x["id"], None), head + ", waits at (%.0f, %.0f)" % (w[0], w[1]), SV3B_SAY_S)
    tac.notes[uid] = "SV3b: waits, %s closes in front of %s" % (f["id"], x["id"])
    return True
