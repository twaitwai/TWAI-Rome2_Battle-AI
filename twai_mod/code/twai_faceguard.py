"""twai_faceguard.py - FACE1 (owner 26.11., game test 20261126_011437 battle 3): the line faces the enemy.

Cause: Tactician.default_plan faced +z when no enemy was visible; BO2 wrote that stored face back for 60 s over the
start plan's face; the advance step re-aims only when his centre lies ahead along the current facing, LA1 turns within
35 deg, FC1 is off in posture attack. The line faced north for the whole battle while the player stood west.

Owner rules: TWAI never uses positions of enemies it cannot see now (visible False). Positions it saw earlier are fine.
The line facing may be off the enemy by at most 40 deg: little when contact is far in time, up to 40 deg when near.

B1 start face (Tactician.default_plan, only when no enemy is visible): the centre of the enemies seen earlier
(tac.last_seen, filled in sieges, plus this module's own record of visible enemies, enemy id -> (x, z, tick); with
twai_enemyview.VIS1_ON the VIS1 ghosts instead, one memory for all modules), else
the circular mean of the deployment bearings of the own living land units (the game deploys the army facing the
enemy; one trim pass drops units more than FACE1_TRIM_DEG off the first mean), else +z as before.
B2 safety net (Tactician.step right after the FC1 hook): field battle (LK.gate, not naval), phases form, advance, hold,
visible enemies, no line 1 unit in melee. Time to contact = distance front (line 1) to the nearest visible enemy over
the closing speed (walk speed of the slowest line 1 unit plus that of the nearest enemy, tac.db). The tolerance grows
linearly from FACE1_TOL_FAR_DEG (contact FACE1_T_FAR_S or later) to FACE1_TOL_NEAR_DEG (FACE1_T_NEAR_S or sooner),
never above FACE1_MAX_DEG. Above it the plan face turns round the anchor straight at his visible centre (as the
advance step does), once it has been off for FACE1_HOLD_S in a row, at most once per FACE1_MIN_S; the full re-aim to
0 deg is the hysteresis.
No conflict: LA1 keeps a facing within 35 deg of his centre and puts it back every tick: while that kept facing is
the current one, FACE1 leaves it. FC1 owns the facing in form/hold when the posture is not attack (it turns 3 deg per
second to his heavy foot): FACE1 leaves those phases to it, except for the hard cap (FACE1b, owner 26.11.: never more
than FACE1_MAX_DEG off). There, off above FACE1_MAX_DEG for FACE1_HOLD_S in a row (and FACE1_MIN_S after the last
FACE1 turn) latches the cap: the face is clamped to FACE1_MAX_DEG - FACE1_CAP_MARGIN_DEG off his visible centre on the
side it stands (FC1's aim kept as far as allowed), and while latched every tick above the cap gets the same clamped
face back. FC1 keeps no target facing (it turns tac.face toward its threat point each tick), but the FACE1 hook runs
after FC1 in Tactician.step, so the face sent each tick is the clamped one. A latch ends on melee, on a phase, posture
or owner change. A FACE1 turn also writes LA1's kept facing (tac._la1["n"]), so LA1 does not put its old one back. BO2 (with FACE1_ON) adopts a new plan or a turned face
instead of writing back its stored one, so a re-aim here survives the swap.
Logs: "FACE1: start face from ...", "FACE1: re-aims the line ...". Never raises. Switch twai_tactics.FACE1_ON.
State tac._face1.
"""
import math

import twai_enemyview as VI   # VIS1: one memory of enemies seen earlier (ghosts)
import twai_linekeep as LK

FACE1_TRIM_DEG = 60.0      # B1: a unit this far off the first circular mean is dropped (a few odd units; guessed)
FACE1_MIN_R = 0.3          # B1: mean resultant length below this: bearings too spread, no deployment facing
FACE1_TOL_FAR_DEG = 12.0   # B2: tolerance when contact is FACE1_T_FAR_S or more away (time to re-form; chosen)
FACE1_TOL_NEAR_DEG = 40.0  # B2: tolerance when contact is FACE1_T_NEAR_S or less away (owner maximum)
FACE1_MAX_DEG = 40.0       # B2: hard cap, never more (owner 26.11.)
FACE1_T_FAR_S = 120.0      # B2: contact this far in time: small tolerance (about 360 m at 3 m/s; chosen)
FACE1_T_NEAR_S = 30.0      # B2: contact this near in time: full tolerance (about 90 m = ENGAGE_DIST at 3 m/s; chosen)
FACE1_WALK_MPS = 1.5       # B2: walk speed when tac.db gives none (DeI foot walks 1.5 m/s)
FACE1_MIN_S = 10           # B2: at least this many game seconds between two re-aims (no flicker; chosen)
FACE1_HOLD_S = 3           # B2: the facing must be off by more than the tolerance this many game seconds in a row
                           # (a unit blinking in and out of sight moves his visible centre for a moment; chosen)
FACE1_DONE_DEG = 1.0       # LA1's kept facing counts as the current one within this angle
FACE1_CAP_MARGIN_DEG = 2.0  # FACE1b: the hard cap clamps to FACE1_MAX_DEG minus this (inside the cap; chosen)
PHASES = ("form", "advance", "hold")
FACE1C_ON = True           # GT2 (game test 20261129_172557 battle 2, chosen by us): when his visible units stand in
                           # separate groups (single linkage FACE1C_LINK_M), the reference is the centre of his strongest
                           # group (Tactician.power), not the centre of all of them; his general and a rider 600 m south
                           # pulled that centre between two threats and the cap held the line facing neither. One
                           # group: his visible centre as before
FACE1C_LINK_M = 250.0      # chosen by us: units this close to each other (chain) form one group


def _unit(dx, dz):
    n = math.hypot(dx, dz)
    return (dx / n, dz / n) if n > 1e-6 else None


def _ang(a, b):
    c = max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1]))
    return math.degrees(math.acos(c))


def _rot(v, deg):
    r = math.radians(deg)
    return (v[0] * math.cos(r) - v[1] * math.sin(r), v[0] * math.sin(r) + v[1] * math.cos(r))


def clamp(fwd, cm):
    """FACE1b: the direction FACE1_MAX_DEG - FACE1_CAP_MARGIN_DEG off cm on the side fwd stands (depends on cm only)."""
    side = 1.0 if cm[0] * fwd[1] - cm[1] * fwd[0] >= 0.0 else -1.0
    return _rot(cm, side * (FACE1_MAX_DEG - FACE1_CAP_MARGIN_DEG))


def _sync_la1(tac, v):
    """A FACE1 turn becomes LA1's kept facing (else LA1 puts its old one back next tick)."""
    la = tac.__dict__.get("_la1")
    if la and la.get("n") is not None:
        la["n"] = v


def _brg(v):
    """Bearing in degrees of the direction v (like the bridge)."""
    return LK._mod("twai_exec").bearing_of(v[0], v[1])


def _vec(bearing):
    """Direction of a bridge bearing (degrees, 0 = +z; twai_exec.BEARING_CLOCKWISE sets the sense)."""
    try:
        r = math.radians(float(bearing))
    except (TypeError, ValueError):
        return None
    cw = bool(getattr(LK._mod("twai_exec"), "BEARING_CLOCKWISE", True))
    return (math.sin(r) if cw else -math.sin(r), math.cos(r))


def _now(st):
    return int(st.get("tick") or 0)


def _mem(tac, now):
    m = LK.memory(tac, "_face1")
    if m.get("tick") is not None and now < m["tick"]:   # a new battle
        m.clear()
    m["tick"] = now
    m.setdefault("seen", {})
    m.setdefault("said", set())
    return m


def circ_mean(bearings):
    """Circular mean of bearings -> (unit direction, resultant length 0..1 of ALL bearings) or (None, 0). One trim
    pass drops the bearings more than FACE1_TRIM_DEG off the first mean (refines only the direction)."""
    vs = [v for v in (_vec(b) for b in bearings if b is not None) if v is not None]
    if not vs:
        return None, 0.0
    sx, sz = sum(v[0] for v in vs), sum(v[1] for v in vs)
    d, r = _unit(sx, sz), math.hypot(sx, sz) / len(vs)
    if d is None:
        return None, 0.0
    keep = [v for v in vs if _ang(v, d) <= FACE1_TRIM_DEG]
    if keep:
        d = _unit(sum(v[0] for v in keep), sum(v[1] for v in keep)) or d
    return d, r


def seen_points(tac, st):
    """Positions of enemies seen earlier (tac.last_seen and this module's record), not of dead ones. VIS1 on: the
    known enemies of twai_enemyview (ghosts at the last seen spot, dropped when an own unit finds the spot empty)."""
    if VI.VIS1_ON:
        return [(float(e["x"]), float(e["z"])) for e in VI.known(tac, st)
                if e.get("kind") != "ship" and (e.get("men") or 0) > 0]
    by = st.get("by_id") or {}
    rec = dict(getattr(tac, "last_seen", None) or {})
    rec.update((tac.__dict__.get("_face1") or {}).get("seen") or {})
    out = []
    for k, v in rec.items():
        u = by.get(k)
        if u is not None and not tac.alive(u):
            continue
        out.append((float(v[0]), float(v[1])))
    return out


def start_point(tac, st, mine, mc, fc):
    """B1 (Tactician.default_plan hook, only without a visible enemy): the point the start face aims at. fc is the
    old +z point (kept when nothing better is known). Never raises."""
    try:
        m = _mem(tac, _now(st))
        pts = seen_points(tac, st)
        if pts:
            p = (sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts))
            d = _unit(p[0] - mc[0], p[1] - mc[1])
            if d is not None:
                _say(tac, m, "seen", "FACE1: start face from %d enemies seen earlier (bearing %d)" % (
                    len(pts), round(_brg(d) or 0)))
                return (mc[0] + d[0] * 300.0, mc[1] + d[1] * 300.0)
        land = [u for u in mine if u.get("kind") != "ship" and not u.get("routing")]
        d, r = circ_mean([u.get("bearing") for u in land])
        if d is not None and r >= FACE1_MIN_R:
            _say(tac, m, "deploy", "FACE1: start face from the deployment of %d units (bearing %d, spread %.2f), "
                 "no enemy seen" % (len(land), round(_brg(d) or 0), r))
            return (mc[0] + d[0] * 300.0, mc[1] + d[1] * 300.0)
        _say(tac, m, "none", "FACE1: start face +z (no enemy seen, no deployment facing)")
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "FACE1", e)
    return fc


def _say(tac, m, key, text):
    if key not in m["said"]:
        m["said"].add(key)
        tac.log(text)


def tolerance(ttc):
    """B2: allowed angle off his visible centre for a time to contact in seconds (None: far)."""
    if ttc is None or ttc >= FACE1_T_FAR_S:
        t = FACE1_TOL_FAR_DEG
    elif ttc <= FACE1_T_NEAR_S:
        t = FACE1_TOL_NEAR_DEG
    else:
        f = (FACE1_T_FAR_S - ttc) / (FACE1_T_FAR_S - FACE1_T_NEAR_S)
        t = FACE1_TOL_FAR_DEG + f * (FACE1_TOL_NEAR_DEG - FACE1_TOL_FAR_DEG)
    return min(t, FACE1_MAX_DEG)


def _walk(tac, u):
    try:
        v = float((tac.db.get(u.get("type")) or {}).get("speed_walk") or 0.0)
    except Exception:  # noqa
        v = 0.0
    return v if v > 0 else FACE1_WALK_MPS


def contact_time(tac, front, foes):
    """Seconds until the front meets the nearest visible enemy (closing at both walk speeds) and that distance."""
    best = None
    for u in front:
        for e in foes:
            d = math.hypot(float(u["x"]) - float(e["x"]), float(u["z"]) - float(e["z"]))
            if best is None or d < best[0]:
                best = (d, e)
    if best is None:
        return None, None
    own = min(_walk(tac, u) for u in front)
    return best[0] / (own + _walk(tac, best[1])), best[0]


def _deferred(tac, fwd, cm):
    """True when LA1 or FC1 owns the facing this tick."""
    try:
        FC = LK._mod("twai_frontface")
        if FC.FC1_ON and getattr(tac, "phase", None) in FC.PHASES and tac.posture() != "attack":
            return "FC1"
    except Exception:  # noqa
        pass
    try:
        LA = LK._mod("twai_linealign")
        n = (tac.__dict__.get("_la1") or {}).get("n")
        if LA.LA1_ON and n is not None and _ang(n, fwd) <= FACE1_DONE_DEG and _ang(n, cm) <= FACE1_MAX_DEG:
            return "LA1"
    except Exception:  # noqa
        pass
    return None


def _centre(us):
    return (sum(float(e["x"]) for e in us) / len(us), sum(float(e["z"]) for e in us) / len(us))


def main_point(tac, vis):
    """GT2 FACE1c: the point FACE1 measures the facing against: his visible centre; when his visible units form
    separate groups (twai_frontface.clusters, FACE1C_LINK_M), the centre of the strongest group (sum of
    Tactician.power, then the most units)."""
    vis = list(vis)
    if FACE1C_ON and len(vis) > 1:
        try:
            cls = LK._mod("twai_frontface").clusters(vis, FACE1C_LINK_M)
            if len(cls) > 1:
                def pw(c):
                    return sum(max(0.0, float(tac.power(u))) for u in c)
                return _centre(max(cls, key=lambda c: (pw(c), len(c))))
        except Exception:  # noqa: BLE001
            pass
    return _centre(vis)


def update(tac, st, line1, foes):
    """B2 (Tactician.step right after the FC1 hook): records the visible enemies, re-aims the plan face when it is
    off his visible centre by more than the tolerance. Returns the re-aim info dict or None. Never raises."""
    try:
        return _update(tac, st, line1, foes)
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "FACE1", e)
        return None


def _update(tac, st, line1, foes):
    now = _now(st)
    m = _mem(tac, now)
    vis = [e for e in foes if e.get("visible") is not False and e.get("kind") != "ship"]
    for e in vis:
        m["seen"][e["id"]] = (float(e["x"]), float(e["z"]), now)
    m["eval"] = None
    if (not vis or not LK.gate(tac, st) or getattr(tac, "phase", None) not in PHASES
            or ((getattr(tac, "battle", None) or {}).get("kind") == "naval")
            or tac.anchor is None or tac.face is None):
        return None
    front = [u for u in line1 if tac.alive(u) and not u.get("routing")] or \
        [u for u in tac.own(st) if not tac.is_general(u)]
    if not front or any(LK.melee(u, vis) for u in front):
        m.pop("cap", None)
        return None
    a = tac.anchor
    fwd = tac.axes()[0]
    ref = main_point(tac, vis)   # GT2 FACE1c: his main force, else his visible centre
    cm = _unit(ref[0] - a[0], ref[1] - a[1])
    if cm is None:
        return None
    off = _ang(fwd, cm)
    ttc, dist = contact_time(tac, front, vis)
    tol = tolerance(ttc)
    m["eval"] = {"off": off, "tol": tol, "ttc": ttc, "dist": dist, "by": _deferred(tac, fwd, cm)}
    if m["eval"]["by"]:   # FACE1b: FC1 or LA1 owns the facing: only the hard cap
        return _cap(tac, m, now, a, fwd, cm, off, ttc, dist)
    m.pop("cap", None)
    if off <= tol:
        m["over"] = None
        return None
    if m.get("over") is None:
        m["over"] = now
    if now - m["over"] < FACE1_HOLD_S or now - m.get("last", -10 ** 9) < FACE1_MIN_S:
        return None
    tac.face = (a[0] + cm[0] * 300.0, a[1] + cm[1] * 300.0)
    _sync_la1(tac, cm)
    m["last"], m["over"] = now, None
    m["n"] = m.get("n", 0) + 1
    tac.log("FACE1: re-aims the line from bearing %d to %d at his visible centre (off %d deg, tolerance %d deg, "
            "contact in %s s, %d m)" % (round(_brg(fwd) or 0), round(_brg(cm) or 0), round(off), round(tol),
                                        "?" if ttc is None else "%d" % round(ttc), round(dist or 0)))
    return m["eval"]


def _cap(tac, m, now, a, fwd, cm, off, ttc, dist):
    """FACE1b: the hard cap in the phases FC1 or LA1 own (see the docstring). Returns the eval dict on a write."""
    key = (getattr(tac, "phase", None), tac.posture(), m["eval"]["by"])
    cap = m.get("cap")
    if cap is not None and cap["key"] != key:
        m.pop("cap", None)
        cap = None
    if off <= FACE1_MAX_DEG:
        if cap is None:
            m["over"] = None
        return None
    if cap is None:
        if m.get("over") is None:
            m["over"] = now
        if now - m["over"] < FACE1_HOLD_S or now - m.get("last", -10 ** 9) < FACE1_MIN_S:
            return None
    v = cap["v"] if cap is not None and _ang(cap["v"], cm) <= FACE1_MAX_DEG else clamp(fwd, cm)
    tac.face = (a[0] + v[0] * 300.0, a[1] + v[1] * 300.0)
    _sync_la1(tac, v)
    m["over"] = None
    if cap is None:
        m["last"] = now
        m["caps"] = m.get("caps", 0) + 1
        tac.log("FACE1: caps the line at %d deg off his visible centre (%s turned it %d deg off, bearing %d to %d, "
                "contact in %s s, %d m)" % (round(FACE1_MAX_DEG - FACE1_CAP_MARGIN_DEG), m["eval"]["by"], round(off),
                                            round(_brg(fwd) or 0), round(_brg(v) or 0),
                                            "?" if ttc is None else "%d" % round(ttc), round(dist or 0)))
    m["cap"] = {"key": key, "v": v}
    return m["eval"]
