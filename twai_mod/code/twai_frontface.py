"""twai_frontface.py - FC1 (owner 24.11., game test 20261124_155201): the line faces his heavy foot.
Cause: Tactician.default_plan sets tac.face once (own centre of mass to his), update_phase re-aims it only in phase
advance. In hold (defend posture) and in engage it never changed, so the line, its slots and the idle line groups kept a
stale facing while his army moved round.
Threat point (units counted, not men): his alive, not routing, non ship units. When his riders (cavalry roles,
chariots, elephants, the general) outnumber his foot (melee, spear, pike, special foot; missile foot and artillery do not
count), it is the centre of his largest rider cluster (single linkage, FC1_CLUSTER_M). Else the strength weighted centre
of the top third of his foot units by strength (at least 2, all when fewer). Strength is Tactician.power (the per unit
score other modules use; twai_gangpower has only pairwise scores). Fallback: his centre of mass. Once per tick in
tac._fc1.
Before contact (field battle, phases form and hold, posture not attack; attack form/advance stays LA1): tac.face turns
round the fixed tac.anchor towards the threat point. Dead band FC1_DEAD_DEG, at most FC1_TURN_DEG_S per game second,
no turn while his foot is within FC1_NEAR_M of a line 1 unit.
Engage and pursuit: tac.face is never changed. Only the face of the idle "Line 1", "Line 2" and "Reserve" groups built
by Tactician.line_group turns: towards the strength weighted centre of his non routing units within FC1_LOCAL_M of the
group point, else the threat point. A new face within FC1_DEAD_DEG of the last one keeps the last one (per group name).
Logs: "FC1: line faces his heavy foot (E1.3, E1.5) turn 24 deg", "FC1: Line 2 faces E1.4, E1.7 (local)".
Hooks: update() in Tactician.step right after the LA1 hook, group_face() in Tactician.line_group. Never raises.
"""
import math
import sys

import twai_onefront as OF   # LF2: one front for line 1, line 2 and the reserve face one threat (OF.LF2_ON)

FC1_ON = True             # owner 24.11.: new switches on
FC1_CLUSTER_M = 150.0     # riders this close to each other form one cluster (single linkage)
FC1_DEAD_DEG = 10.0       # a new facing only from this difference on (no jitter, no resend storm)
FC1_TURN_DEG_S = 3.0      # the line turns at most this much per game second (guessed)
FC1_DT_MAX = 5.0          # at most this many seconds counted per call (fast-forward: several ticks per step)
FC1_DONE_DEG = 0.5        # a running turn ends this close to the threat direction
FC1_NEAR_M = 120.0        # no turn while his foot is this close to a line 1 unit (guessed)
FC1_LOCAL_M = 150.0       # an idle line group in engage faces his units this close to its point
FC1_LOG_S = 10            # at most one log line per this many ticks and key
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf", "special")
RIDER_ROLES = ("shock_cav", "melee_cav", "missile_cav", "chariot", "elephant", "general")
PHASES = ("form", "hold")
ENGAGED = ("engage", "pursuit")
GROUPS = ("Line 1", "Line 2", "Reserve")


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-9 else None


def _sang(a, b):
    """Signed angle from direction a to direction b in degrees (positive = clockwise, like bearings)."""
    return math.degrees(math.atan2(a[1] * b[0] - a[0] * b[1], a[0] * b[0] + a[1] * b[1]))


def _rot(v, deg):
    """v turned clockwise by deg (x east, z north)."""
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (v[0] * c + v[1] * s, -v[0] * s + v[1] * c)


def _mem(tac):
    m = tac.__dict__.get("_fc1")
    if m is None:
        m = tac.__dict__["_fc1"] = {}
    return m


def _err(tac, e):
    m = _mem(tac)
    if m.get("err"):
        return
    m["err"] = True
    try:
        tac.log("FC1 error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def _say(tac, m, key, now, text):
    last = m.setdefault("said", {}).get(key)
    if last is not None and 0 <= now - last < FC1_LOG_S:
        return
    m["said"][key] = now
    tac.log(text)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _power(tac, u):
    try:
        return max(0.0, float(tac.power(u)))
    except Exception:  # noqa: BLE001
        return float(u.get("men") or 0)


def _alive(tac, u):
    try:
        return bool(tac.alive(u))
    except Exception:  # noqa: BLE001
        return (u.get("men") or 0) > 0


def _rider(tac, u, role):
    if role in RIDER_ROLES or u.get("kind") == "cav":
        return True
    try:
        return bool(tac.is_general(u))
    except Exception:  # noqa: BLE001
        return bool(u.get("general"))


def his_units(tac, st):
    """[(unit, role, kind)] of his alive, not routing, non ship units; kind is "rider", "foot" or "other"."""
    out = []
    for u in st.get("units") or ():
        if u.get("side") != "E" or u.get("kind") == "ship" or u.get("routing") or not _alive(tac, u):
            continue
        r = _role(tac, u)
        kind = "rider" if _rider(tac, u, r) else ("foot" if r in FOOT_ROLES else "other")
        out.append((u, r, kind))
    return out


def _wcentre(tac, units):
    ws = [(_p(u), _power(tac, u)) for u in units]
    tw = sum(w for _, w in ws)
    if tw <= 0:
        return (sum(p[0] for p, _ in ws) / len(ws), sum(p[1] for p, _ in ws) / len(ws))
    return (sum(p[0] * w for p, w in ws) / tw, sum(p[1] * w for p, w in ws) / tw)


def clusters(units, link=None):
    """Single linkage clusters (lists of units) within link metres."""
    link = FC1_CLUSTER_M if link is None else link
    left = list(units)
    out = []
    while left:
        cl = [left.pop(0)]
        k = 0
        while k < len(cl):
            near = [u for u in left if _d(_p(u), _p(cl[k])) <= link]
            for u in near:
                left.remove(u)
            cl += near
            k += 1
        out.append(cl)
    return out


def compute(tac, st):
    """(point, kind, ids) of the threat: kind "riders", "foot" or "centre"; None without enemies."""
    his = his_units(tac, st)
    if not his:
        return None
    riders = [u for u, _, k in his if k == "rider"]
    foot = [u for u, _, k in his if k == "foot"]
    if riders and len(riders) > len(foot):
        cls = clusters(riders)
        best = max(cls, key=lambda c: (len(c), sum(_power(tac, u) for u in c)))
        c = (sum(_p(u)[0] for u in best) / len(best), sum(_p(u)[1] for u in best) / len(best))
        return c, "riders", [u["id"] for u in best]
    if foot:
        foot = sorted(foot, key=lambda u: -_power(tac, u))
        n = min(len(foot), max(2, int(math.ceil(len(foot) / 3.0))))
        top = foot[:n]
        return _wcentre(tac, top), "foot", [u["id"] for u in top]
    us = [u for u, _, _ in his]
    return (sum(_p(u)[0] for u in us) / len(us), sum(_p(u)[1] for u in us) / len(us)), "centre", []


def threat_point(tac, st):
    """The threat point of this tick (computed once per tick, stored in tac._fc1); None without enemies."""
    m = _mem(tac)
    now = st.get("tick") or 0
    if m.get("tp_tick") != now or "tp" not in m:
        m["tp_tick"] = now
        m["tp"] = compute(tac, st)
    return m["tp"][0] if m["tp"] else None


def _field(tac, st):
    if st.get("phase") == "deploy" or getattr(tac, "hopeless", False):
        return False
    try:
        CMD = sys.modules.get("twai_command") or __import__("twai_command")
        return bool(CMD.field(tac))
    except Exception:  # noqa: BLE001
        return False


def update(tac, st, line1, foes=None):
    """Hook in Tactician.step right after the LA1 hook (every phase). Never raises."""
    if not FC1_ON:
        return
    try:
        _update(tac, st, line1)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)


def _update(tac, st, line1):
    m = _mem(tac)
    now = st.get("tick") or 0
    if m.get("tick") is not None and now < m["tick"]:   # a new battle
        for k in ("tick", "goal", "said", "g", "tp", "tp_tick", "his"):
            m.pop(k, None)
    dt = 1.0 if m.get("tick") is None else max(0.0, min(float(now - m["tick"]), FC1_DT_MAX))
    m["tick"] = now
    m["field"] = _field(tac, st)
    m["his"] = None
    if not m["field"]:
        m.pop("goal", None)
        return
    tp = threat_point(tac, st)
    # this tick's enemies for group_face (line_group has no state): (id, pos, power) of his non routing units
    m["his"] = [(u["id"], _p(u), _power(tac, u)) for u, _, _ in his_units(tac, st)]
    m["kind"] = {u["id"]: k for u, _, k in his_units(tac, st)}
    OF.note(tac, st, m)   # LF2: line 2 / reserve left, our line 1 frame (for group_face)
    if (getattr(tac, "phase", None) not in PHASES or tac.posture() == "attack" or tac.anchor is None
            or tac.face is None or tp is None):
        m.pop("goal", None)
        return
    a = tac.anchor
    want = _unit(tp[0] - a[0], tp[1] - a[1])
    if want is None:
        return
    pts = [_p(u) for u in line1 or () if not u.get("routing")]
    if any(k == "foot" and _d(_p(e), p) <= FC1_NEAR_M for e, _, k in his_units(tac, st) for p in pts):
        m.pop("goal", None)   # his foot is close: no turn now (the line would swing in front of him)
        return
    fwd = tac.axes()[0]
    diff = _sang(fwd, want)
    if not m.get("goal") and abs(diff) < FC1_DEAD_DEG:
        return
    if abs(diff) <= FC1_DONE_DEG:
        m.pop("goal", None)
        return
    if not m.get("goal"):
        m["goal"] = True
        kind, ids = m["tp"][1], m["tp"][2]
        what = {"riders": "his riders", "foot": "his heavy foot", "centre": "his centre"}[kind]
        _say(tac, m, "line", now, "FC1: line faces %s%s turn %.0f deg" % (
            what, " (%s)" % ", ".join(ids) if ids else "", abs(diff)))
    step = max(-FC1_TURN_DEG_S * dt, min(FC1_TURN_DEG_S * dt, diff))
    new = _rot(fwd, step)
    tac.face = (a[0] + new[0] * 300.0, a[1] + new[1] * 300.0)
    if abs(diff - step) <= FC1_DONE_DEG:
        m.pop("goal", None)


def group_face(tac, name, center, face):
    """Hook in Tactician.line_group: the face point of an idle line group in engage or pursuit. Returns `face`
    unchanged outside that case. Never raises."""
    if not FC1_ON:
        return face
    try:
        return _group_face(tac, name, center, face)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return face


def _group_face(tac, name, center, face):
    m = _mem(tac)
    if (getattr(tac, "phase", None) not in ENGAGED or not str(name).startswith(GROUPS) or not m.get("field")
            or m.get("tick") != getattr(tac, "tick", None) or not m.get("his") or center is None or face is None):
        return face
    c = (float(center[0]), float(center[1]))
    near = [h for h in m["his"] if _d(h[1], c) <= FC1_LOCAL_M]
    got = OF.group_point(tac, name, c, near, m) if OF.LF2_ON else None   # LF2: line 1 front foot, line 2 one threat
    if got is not None:
        pt, near, why = got
    elif near:
        tw = sum(h[2] for h in near)
        if tw > 0:
            pt = (sum(h[1][0] * h[2] for h in near) / tw, sum(h[1][1] * h[2] for h in near) / tw)
        else:
            pt = (sum(h[1][0] for h in near) / len(near), sum(h[1][1] for h in near) / len(near))
        why = "local"
    else:
        tp = m.get("tp")
        if not tp:
            return face
        pt = tp[0]
        why = "threat point"
    new = _unit(pt[0] - c[0], pt[1] - c[1])
    if new is None:
        return face
    gm = m.setdefault("g", {})
    old = gm.get(name)
    base = old or _unit(float(face[0]) - c[0], float(face[1]) - c[1]) or new
    if abs(_sang(base, new)) < FC1_DEAD_DEG:
        if not old:
            return face   # the plan facing is close enough: the group keeps it
        new = old
    else:
        lf = why in ("line facing", "kept facing")   # LF2: the group keeps the line (or its own) facing
        ids = [h[0] for h in sorted(near, key=lambda h: _d(h[1], c))[:4]] if near else (
            [] if lf else list((m.get("tp") or ((), "", ()))[2])[:4])
        _say(tac, m, name, m.get("tick") or 0, "FC1: %s faces %s (%s)" % (
            name, ", ".join(ids) or ("the line front" if lf else "his centre"), why))
    gm[name] = new
    return [c[0] + new[0] * 300.0, c[1] + new[1] * 300.0]
