"""twai_linealign.py - LA1 (23.11.): before contact line 1 faces the enemy foot line, not his centre of mass.

Why: scene runner IV3, scenes 2 and 6. The plan facing points from the own centre of mass to the enemy centre of mass
(Tactician.default_plan; update_phase re-aims it at every advance step). Cavalry on one own wing, an enemy flank rider
or a bait tilt it: 11.5 deg there against a straight spear line. Line 1 is closed along the plan facing (depth 5 m)
but 93 m deep against his line (456 m wide), so it arrives one unit after another (left wing first, last unit 53 s
and 54 s later).

Rule: field battle (twai_linekeep.gate), posture attack, phase form or advance. Enemy foot units (no cavalry, no
missile foot, no general, not routing) within LA1_RANGE_M of a line 1 unit are the candidates. His line: the straight
line through two of them with the most candidates within LA1_OFF_M (a bait ahead or a reserve behind falls out; equal
counts: the one nearer to the anchor), at least LA1_MIN_UNITS, then the principal axis of those units (all within
LA1_OFF_M of it, spanning LA1_MIN_WIDTH_M). Its normal towards him is the new facing when it differs from the current
one by LA1_DEAD_DEG or more, the tilt puts the line 1 wings LA1_DEPTH_M or more apart along it (a short line is left
alone) and it lies within LA1_MAX_DEG of the direction to his centre of mass. On a turn the anchor moves forward along the new facing
by the lead the turn would give the most advanced line 1 unit (at most LA1_SHIFT_MAX_M, never closer than
ADVANCE_STOP to his line): the line pivots on its leading unit, nobody walks back. The turned facing is kept (and put
back after each advance step of update_phase, which re-aims at his centre of mass) until the phase leaves form and
advance; a new battle plan clears it. Log: "LA1: line 1 faces the enemy foot line (5 units, turn 11.5 deg, anchor
+45 m)". Never raises. Switch LA1_ON. State tac._la1.

LA1b (23.11., switch LA1B_ON): no new turn once PR1 has fixed the line order (the 100 m fixing; PG1 reads the same
state) or his fitted foot line is within LA1B_NEAR_M of a line 1 unit; a kept facing is still put back, also after a
new plan in that state (its centre of mass facing would turn the line back). A turn under a
later plan (Claude's start plan clears the memory, a replan) does not move the anchor at once: the shift is owed and
paid out at most LA1B_STEP_MPS per game second (never closer than ADVANCE_STOP to his line). A turn under the
battle's first plan shifts at once as before.
"""
import math

import twai_linekeep as LK

LA1_ON = True
LA1_RANGE_M = 450.0      # enemy foot this close to a line 1 unit makes up his line (guessed; 300 m turned the line
                         # only during the advance: a wheel of 93 m in scene 2, contact 75 s later than with 450 m)
LA1_MIN_UNITS = 3        # at least this many enemy foot units for a line fit
LA1_MIN_WIDTH_M = 120.0  # his fitted units span at least this much across (else a block or a column, no line)
LA1_OFF_M = 30.0         # a unit this far off his line is no part of it (bait or skirmisher ahead, reserve behind;
                         # 40 m took a unit 25 m behind into the fit: a second turn of 9.7 deg in test_twai_tactics)
LA1_DEAD_DEG = 4.0       # turn only from this difference on (no jitter, no resend storm)
LA1_DEPTH_M = 15.0       # ... and when the tilt puts the line 1 wings this much apart along his facing (CO1: 10 s march)
LA1_MAX_DEG = 35.0       # never more than this away from the direction to his centre of mass (column, flank march)
LA1_SHIFT_MAX_M = 60.0   # the anchor moves at most this much forward on a turn
LA1_KEEP_DEG = 0.5       # the kept facing is put back when the current one differs more than this (an advance step)
LA1B_ON = True           # LA1b (23.11.): no new turn once the line order is fixed or his line is near; the pivot
                         # shift of a turn under a later plan (Claude's start plan, a replan) is paid out over several
                         # ticks; a turn under the battle's first plan shifts at once as in LA1
LA1B_NEAR_M = 150.0      # no new turn when his fitted foot line is this close to a line 1 unit (guessed)
LA1B_STEP_MPS = 10.0     # the pivot moves the anchor at most this much per game second (guessed)
LA1B_DT_MAX = 5.0        # at most this many seconds counted per call (fast-forward: several ticks per step)
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "special")
PHASES = ("form", "advance")


def _ang(a, b):
    """Angle between two unit vectors in degrees."""
    c = max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))
    return math.degrees(math.acos(c))


def _unit(dx, dz):
    d = math.hypot(dx, dz)
    return (dx / d, dz / d) if d > 1e-6 else None


def fit(pts):
    """Principal axis of the points -> (centre, direction (unit), width along it, offsets across it)."""
    n = float(len(pts))
    cx = sum(p[0] for p in pts) / n
    cz = sum(p[1] for p in pts) / n
    sxx = sum((p[0] - cx) ** 2 for p in pts) / n
    szz = sum((p[1] - cz) ** 2 for p in pts) / n
    sxz = sum((p[0] - cx) * (p[1] - cz) for p in pts) / n
    a = 0.5 * math.atan2(2.0 * sxz, sxx - szz)
    d = (math.cos(a), math.sin(a))
    along = [(p[0] - cx) * d[0] + (p[1] - cz) * d[1] for p in pts]
    across = [-(p[0] - cx) * d[1] + (p[1] - cz) * d[0] for p in pts]
    return (cx, cz), d, max(along) - min(along), across


def enemy_foot(tac, st, line1, foes):
    """Positions of the enemy foot units within LA1_RANGE_M of a line 1 unit (his line candidates)."""
    own = [LK.p_(u) for u in line1 if not u.get("routing") and (u.get("men") or 0) > 0]
    if not own:
        return []
    out = []
    for e in foes:
        if e.get("routing") or e.get("kind") == "ship" or e.get("general"):
            continue
        try:
            r = tac.db.role_of(e)
        except Exception:  # noqa: BLE001
            continue
        if r not in FOOT_ROLES:
            continue
        p = LK.p_(e)
        if min(LK.d_(p, o) for o in own) <= LA1_RANGE_M:
            out.append(p)
    return out


def _inliers(pts, p, q):
    """Points within LA1_OFF_M of the straight line through p and q."""
    d = _unit(q[0] - p[0], q[1] - p[1])
    if d is None:
        return []
    return [r for r in pts if abs(-(r[0] - p[0]) * d[1] + (r[1] - p[1]) * d[0]) <= LA1_OFF_M]


def enemy_line(pts, near=None):
    """-> (centre, direction, units) of his foot line, or None when the points make no clear line. Robust: the line
    through two of his units that has the most units within LA1_OFF_M (a bait ahead or a reserve behind is no part of
    it; equal counts: the line nearer to `near`, his front line), then the principal axis of those units; they must
    lie within LA1_OFF_M of it and span LA1_MIN_WIDTH_M."""
    if len(pts) < LA1_MIN_UNITS:
        return None
    best, best_d = [], None
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            ins = _inliers(pts, pts[i], pts[j])
            if len(ins) < max(2, len(best)):
                continue
            dn = 0.0
            if near is not None:
                dn = math.hypot(sum(p[0] for p in ins) / len(ins) - near[0], sum(p[1] for p in ins) / len(ins) - near[1])
            if len(ins) > len(best) or dn < best_d - 1.0:
                best, best_d = ins, dn
    if len(best) < LA1_MIN_UNITS:
        return None
    c, d, w, across = fit(best)
    if w < LA1_MIN_WIDTH_M or any(abs(a) > LA1_OFF_M for a in across):
        return None
    return c, d, len(best)


def facing(anchor, line):
    """Normal of his line pointing from the anchor towards it (unit vector)."""
    c, d = line[0], line[1]
    n = (-d[1], d[0])
    if n[0] * (c[0] - anchor[0]) + n[1] * (c[1] - anchor[1]) < 0:
        n = (-n[0], -n[1])
    return n


def settled(tac, line, pts):
    """LA1b: True when no new turn may start: PR1 has fixed the line order (the 100 m fixing, PG1 reads the same
    state) or his fitted foot line is within LA1B_NEAR_M of a line 1 unit."""
    if not LA1B_ON:
        return False
    if LK._mod("twai_pairfront").owns(tac):
        return True
    c, d = line[0], line[1]
    return min(abs((p[0] - c[0]) * -d[1] + (p[1] - c[1]) * d[0]) for p in pts) <= LA1B_NEAR_M


def _pay(tac, m, n, line, dt):
    """LA1b: move the anchor along the kept facing n by the owed pivot shift, at most LA1B_STEP_MPS * dt, never
    closer than ADVANCE_STOP to his line."""
    if dt <= 0.0:
        return
    a = tac.anchor
    step = min(m["owe"], LA1B_STEP_MPS * dt)
    if line is not None:
        c = line[0]
        step = min(step, (c[0] - a[0]) * n[0] + (c[1] - a[1]) * n[1] - LK.T().ADVANCE_STOP)
    if step <= 0.0:
        if line is not None:
            m["owe"] = 0.0   # no room left: the rest of the pivot is dropped
        return
    tac.anchor = (a[0] + n[0] * step, a[1] + n[1] * step)
    m["owe"] -= step


def align(tac, st, line1, foes):
    """Hook right after Tactician.update_phase (one call per step). Never raises."""
    if not LA1_ON:
        return
    try:
        _align(tac, st, line1, foes)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "LA1", e)


def _align(tac, st, line1, foes):
    m = LK.memory(tac, "_la1")
    now = st.get("tick") or 0
    if m.get("tick") is not None and now < m["tick"]:   # a new battle
        m.clear()
    dt = 1.0 if m.get("tick") is None else max(0.0, min(float(now - m["tick"]), LA1B_DT_MAX))
    m["tick"] = now
    old = None
    if m.get("plan") != id(tac.plan):   # a new battle plan (Claude or default): its own facing first
        m["plan"] = id(tac.plan)
        m["plans"] = m.get("plans", 0) + 1
        old = m.pop("n", None)
        m.pop("owe", None)
    if (not LK.gate(tac, st) or getattr(tac, "phase", None) not in PHASES or tac.posture() != "attack"
            or tac.anchor is None or tac.face is None):
        m.pop("n", None)
        m.pop("owe", None)
        return
    a = tac.anchor
    fwd = tac.axes()[0]
    cm = _unit(*[sum(LK.p_(e)[k] for e in foes) / len(foes) - a[k] for k in (0, 1)]) if foes else None
    kept = m.get("n")
    if kept is not None and (cm is None or _ang(kept, cm) > LA1_MAX_DEG):
        kept = None
        m.pop("n", None)
        m.pop("owe", None)
    line = enemy_line(enemy_foot(tac, st, line1, foes), a)
    pts = [LK.p_(u) for u in line1 if LK.foot(tac, u) and not u.get("routing")]
    ref = kept or fwd   # the orientation the line has now
    turn = None
    if line is not None and cm is not None and pts and not settled(tac, line, pts):
        n = facing(a, line)
        lat = [p[0] * ref[1] - p[1] * ref[0] for p in pts]
        dg = _ang(n, ref)
        if (_ang(n, cm) <= LA1_MAX_DEG and dg >= LA1_DEAD_DEG
                and (max(lat) - min(lat)) * math.sin(math.radians(dg)) >= LA1_DEPTH_M):
            turn = n
    if (LA1B_ON and turn is None and kept is None and old is not None and cm is not None and line is not None and pts
            and _ang(old, cm) <= LA1_MAX_DEG and settled(tac, line, pts)):
        m["n"] = kept = old   # LA1b: a new plan after the fixing keeps the line's facing (no turn back to his centre)
    if turn is not None:
        lead = max([(p[0] - a[0]) * (turn[0] - ref[0]) + (p[1] - a[1]) * (turn[1] - ref[1]) for p in pts] or [0.0])
        c = line[0]
        room = (c[0] - a[0]) * turn[0] + (c[1] - a[1]) * turn[1] - LK.T().ADVANCE_STOP
        sh = max(0.0, min(lead, LA1_SHIFT_MAX_M, room))
        if LA1B_ON and m.get("plans", 0) > 1:   # LA1b: under a later plan the shift is paid out below
            m["owe"] = sh
        else:
            tac.anchor = (a[0] + turn[0] * sh, a[1] + turn[1] * sh)
        tac.log("LA1: line 1 faces the enemy foot line (%d units, turn %.1f deg, anchor +%.0f m)" % (
            line[2], _ang(turn, ref), sh))
        m["n"] = turn
        kept = turn
    if LA1B_ON and kept is not None and m.get("owe", 0.0) > 0.0:
        _pay(tac, m, kept, line, dt)
    if kept is not None and _ang(kept, fwd) > LA1_KEEP_DEG:
        tac.face = (tac.anchor[0] + kept[0] * 300.0, tac.anchor[1] + kept[1] * 300.0)
