"""twai_faceflank.py - FA1: holding units turn to face enemies that come at their flank or rear (owner decisions part 3).

Tactician side (apply, one call per tick on the final field groups right after SP1 and PA1): own units that hold, stand
on their slot or wait in a move group and are not in melee look for enemies that close in on their side or rear (more
than FA1_SIDE_DEG off the unit's facing) within a radius scaled by the enemy's charge speed (cavalry farther). The most
dangerous one wins: charging cavalry first (shock cavalry most), then melee foot closing fastest, weighted by the enemy's
H1 break score, its strength against ours and the distance. Missile units at range and routing enemies are ignored. Own
spears and pikes facing cavalry get priority. A threat must beat the most dangerous frontal threat, else the unit keeps
its front. A threat that an own unit is already sent against (attack target, H2b cover group) is left to that unit.
A turn holds at least FA1_HOLD_S; another threat only takes over when FA1_SWITCH times more dangerous (no spinning).
Result: st["fa1_face"] = {uid: (angle, enemy id)} for this tick.

Executor side (face): the plain halt order and the move order of a unit on its slot use that angle instead of the
default facing. Units in melee get no entry (turning in melee shows the back), so a phalanx in melee keeps its front.
ARB2 (FA1_ARB_ON): a holder with a claim of a higher class than FA1's (twai_arbclaim, class safety 60: plan task,
directive, emergency, exit) gets no turn and a running turn ends (only that end is logged). An equal or lower claim keeps its
job: FA1 only turns the holder in place, so it takes no unit and writes no claim.
"""
import math
import sys

import twai_strength as STR1M   # STR1 fix 09.12.: strength ratio from stats with the global switch
import twai_fatigue as FAT
import twai_spearguard as SPG
import twai_faceline as FLN   # FA2: holders of face groups are FA1 candidates too (switch FLN.FA2_ON)

FA1_ON = True               # FA1 (owner 17.11.: new switches on): holders turn to face flank and rear threats
FA1_ARB_ON = True           # ARB2 (Plan_ARB.md): no turn for a holder another module claims with a higher class
FA1_SIDE_DEG = 60.0         # an enemy more than this off the unit's facing comes at its side or rear
FA1_REAR_DEG = 120.0        # ... more than this: at its rear (danger x FA1_REAR_K)
FA1_REAR_K = 1.3
FA1_LEAD_S = 12.0           # threat radius = this many seconds at the enemy's charge speed (json speed_charge) ...
FA1_R_MIN = 70.0            # ... at least this (foot) ...
FA1_R_MAX = 150.0           # ... at most this (cavalry)
FA1_R_CAV = 120.0           # radius without speed data for cavalry, chariots and elephants (others: FA1_R_MIN)
FA1_MELEE_M = FAT.MELEE_M   # an enemy this close (centroid): the unit is in melee and keeps its front
FA1_MISSILE_NEAR_M = 40.0   # missile units farther than this are no threat
FA1_CLOSE_MS = 0.5          # measured closing speed (m/s) that counts as closing in
FA1_RATE_REF = 5.0          # closing speed (m/s) that doubles the danger ...
FA1_RATE_MAX = 10.0         # ... counted up to this
FA1_HOLD_S = 8              # a turn holds at least this long; it ends after this long without closing in
FA1_SWITCH = 1.5            # another threat takes over only when this much more dangerous
FA1_KEEP_R = 1.3            # the faced threat is kept while within this share of its radius ...
FA1_STAY_R = 0.5            # ... and after the hold time while closing in or within this share of it
FA1_FRONT_RATIO = 1.0       # a flank threat must be more dangerous than this times the worst frontal threat
FA1_SPEAR_CAV_K = 1.5       # own spears and pikes: cavalry threats count this much more (priority to turn)
FA1_COVER_M = 100.0         # an own unit sent against the threat and this close to it covers it
FA1_COVER_FACE_M = 20.0     # an H2b cover group facing a point this close to the threat covers it

BASE = {"shock_cav": 4.0, "chariot": 3.5, "elephant": 3.5, "melee_cav": 3.0, "general": 3.0, "missile_cav": 1.5,
        "melee_inf": 1.5, "spear_inf": 1.5, "pike_inf": 1.5, "special": 1.5, "javelin_inf": 1.0, "missile_inf": 0.7}
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot", "elephant")
MISSILE_ROLES = ("missile_inf", "missile_cav", "javelin_inf")
IGNORE_ROLES = ("artillery", "supply", "ship")


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def bearing(a, b):
    """Facing from a to b in degrees like the bridge (0 = +z, clockwise, as twai_exec.bearing_towards)."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    if abs(dx) < 0.01 and abs(dz) < 0.01:
        return None
    return math.degrees(math.atan2(dx, dz)) % 360.0


def off(face, b):
    """Angle between a facing and a bearing (0 when one is unknown: counts as in front)."""
    if face is None or b is None:
        return 0.0
    return abs((b - face + 180.0) % 360.0 - 180.0)


def _mem(tac, now):
    m = getattr(tac, "_fa1", None)
    if m is None or (m["tick"] is not None and now is not None and now < m["tick"]):
        m = tac._fa1 = {"prev": {}, "cur": {}, "tick": None}
    return m


def _db(tac, u):
    try:
        return tac.db.get(u.get("type")) or {}
    except Exception:  # noqa
        return {}


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa
        return {"cav": "shock_cav", "ranged": "missile_inf"}.get(u.get("kind"), "melee_inf")


def radius(tac, e, role):
    """Threat radius of enemy e: FA1_LEAD_S at its charge speed from the json, clamped (cavalry farther than foot)."""
    d = _db(tac, e)
    v = d.get("speed_charge") or d.get("speed_run")
    if not v:
        return FA1_R_CAV if role in CAV_ROLES else FA1_R_MIN
    return max(FA1_R_MIN, min(FA1_R_MAX, FA1_LEAD_S * float(v)))


def rate(mem, e, here, now):
    """Measured closing speed of e towards here (m/s) from its last position; without history a moving enemy heading
    at us counts as just closing in."""
    h = mem["prev"].get(e["id"])
    if h and now is not None and now > h[0]:
        return (_d((h[1], h[2]), here) - _d(_p(e), here)) / float(now - h[0])
    b = e.get("bearing")
    if e.get("moving") and b is not None and off(b, bearing(_p(e), here)) < 45.0:
        return FA1_CLOSE_MS * 2
    return 0.0


def _share(u, d):
    men = d.get("men")
    return min(1.0, float(u.get("men") or 0) / men) if men else 1.0


def strength(tac, e, u):
    """Enemy against own unit: sqrt of cost x men share (json cost), clamped 0.6 .. 1.6; 1.0 without data."""
    pw = getattr(tac, "power", None)   # STR1 fix 09.12.: test stubs (arb2, fa1, fa2) have no power: old cost path
    if STR1M.STR1_ON and STR1M.STR1_GLOBAL_ON and pw is not None:
        ce, cu = pw(e), pw(u)
        return max(0.6, min(1.6, math.sqrt(ce / cu))) if ce > 0 and cu > 0 else 1.0
    de, du = _db(tac, e), _db(tac, u)
    ce, cu = (de.get("cost") or 0) * _share(e, de), (du.get("cost") or 0) * _share(u, du)
    if ce <= 0 or cu <= 0:
        return 1.0
    return max(0.6, min(1.6, math.sqrt(ce / cu)))


def h1_factor(tac, eid):
    """An enemy near its break is less dangerous: 1 - break score / 200 (H1, tac.h1); 1.0 without H1."""
    h1 = getattr(tac, "h1", None)
    s = h1.score(eid) if h1 is not None else None
    return 1.0 - max(0.0, min(100.0, float(s))) / 200.0 if s is not None else 1.0


def danger(tac, u, e, role, d, r, closing, rel, spear_u):
    k = BASE.get(role, 1.5) * (2.0 - min(d, r) / r) * (1.0 + min(max(closing, 0.0), FA1_RATE_MAX) / FA1_RATE_REF)
    k *= h1_factor(tac, e["id"]) * strength(tac, e, u)
    if rel > FA1_REAR_DEG:
        k *= FA1_REAR_K
    if spear_u and role in CAV_ROLES:
        k *= FA1_SPEAR_CAV_K
    return k


def threats(tac, mem, u, foes, now, face, spear_u):
    """[(danger, enemy, role, distance, radius, closing speed, angle off the facing)] within FA1_KEEP_R x radius."""
    here, out = _p(u), []
    for e in foes:
        if e.get("routing") or (e.get("men") or 0) <= 0 or e.get("visible") is False or e.get("kind") == "ship":
            continue
        role = _role(tac, e)
        if role in IGNORE_ROLES:
            continue
        d = _d(here, _p(e))
        if (role in MISSILE_ROLES or e.get("kind") == "ranged") and d > FA1_MISSILE_NEAR_M:
            continue
        r = radius(tac, e, role)
        if d > r * FA1_KEEP_R:
            continue
        c = rate(mem, e, here, now)
        rel = off(face, bearing(here, _p(e)))
        out.append((danger(tac, u, e, role, d, r, c, rel, spear_u), e, role, d, r, c, rel))
    return out


def candidates(groups):
    """{uid: group} of units that hold or wait in a move group (no fixed facing, no keep_range, no wall halt)."""
    out = {}
    for g in groups:
        if g.get("task") not in ("halt", "move"):
            continue
        if g.get("pure") or g.get("free_form") or g.get("face") or g.get("keep_range_m"):
            continue
        for uid in g.get("units") or ():
            out[uid] = g
    return out


def covers(groups, foes):
    """{enemy id: [own ids]} of units sent against it: attack target, or an H2b cover move facing it."""
    out = {}
    for g in groups:
        if g.get("task") == "attack" and g.get("target"):
            out.setdefault(g["target"], []).extend(g.get("units") or ())
        elif str(g.get("name", "")).startswith("H2b") and g.get("face") and len(g["face"]) == 2:
            fp = (float(g["face"][0]), float(g["face"][1]))
            for e in foes:
                if _d(fp, _p(e)) <= FA1_COVER_FACE_M:
                    out.setdefault(e["id"], []).extend(g.get("units") or ())
    return out


def covered(cover, e, uid, by_id):
    for oid in cover.get(e["id"]) or ():
        o = by_id.get(oid)
        if oid != uid and o and not o.get("routing") and _d(_p(o), _p(e)) <= FA1_COVER_M:
            return True
    return False


def _say(tac, text):
    log = getattr(tac, "log", None)
    if log:
        log(text)


def _arb_ok(tac, uid, now, log=False):
    """ARB2: True when FA1 may turn uid: twai_arbclaim.may_take as FA1 (class safety), or the claim is of an equal or
    lower class (a turn in place keeps that job). A higher claim: False (logged with log, a running turn that ends).
    Switch off or an error: True."""
    if not FA1_ARB_ON:
        return True
    try:
        A = sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")
        if A.may_take(tac, uid, "FA1", now):
            return True
        if (A.claim_of(tac, uid, now) or {}).get("prio", 0) <= A.cls_of("FA1")[1]:
            return True
        return bool(A.may_take(tac, uid, "FA1", now, log=True)) if log else False
    except Exception:  # noqa
        return True


def _in_melee(u, foes):
    here = _p(u)
    return any(not e.get("routing") and _d(here, _p(e)) <= FA1_MELEE_M for e in foes)


def _pick(tac, mem, u, g, foes, now, cover, by_id):
    """The threat this unit faces this tick (enemy) or None; keeps mem["cur"][uid] (hysteresis, hold)."""
    uid = u["id"]
    cur = mem["cur"].get(uid)
    face = cur["base"] if cur else u.get("bearing")
    if face is None:
        return None
    spear_u = SPG.spear_db(tac, u)
    ts = threats(tac, mem, u, foes, now, face, spear_u)
    fresh = [t for t in ts if t[3] <= t[4] and t[5] >= FA1_CLOSE_MS and not covered(cover, t[1], uid, by_id)]
    flank = [t for t in fresh if t[6] > FA1_SIDE_DEG]
    best = max(flank, key=lambda t: t[0]) if flank else None
    if cur:
        t = next((t for t in ts if t[1]["id"] == cur["eid"]), None)
        if t is not None and not covered(cover, t[1], uid, by_id):
            if t[5] >= FA1_CLOSE_MS:
                cur["close"] = now
            held = now - cur["t0"] < FA1_HOLD_S
            if held or now - cur["close"] < FA1_HOLD_S or t[3] <= FA1_STAY_R * t[4]:
                if best is None or best[1]["id"] == cur["eid"] or held or best[0] <= FA1_SWITCH * t[0]:
                    cur["k"] = t[0]
                    return t[1]
                cur = None   # a much worse threat takes over (below)
        if cur is not None:
            mem["cur"].pop(uid, None)
            return None
    if not (u.get("moving") and g.get("task") == "move") and best is not None:
        front = [t[0] for t in fresh if t[6] <= FA1_SIDE_DEG]
        if best[0] > FA1_FRONT_RATIO * max(front or [0.0]):
            mem["cur"][uid] = {"eid": best[1]["id"], "t0": now, "close": now, "base": face, "k": best[0]}
            _say(tac, "FA1: %s turns to face %s (%s, %s, %.0f m)%s" % (
                uid, best[1]["id"], best[2], "rear" if best[6] > FA1_REAR_DEG else "flank", best[3],
                " (FA2)" if uid in mem.get("fa2", ()) else ""))
            return best[1]
    mem["cur"].pop(uid, None)
    return None


def apply(tac, st, groups, foes):
    """One call per tick on the final field groups: st["fa1_face"] = {uid: (angle, enemy id)} for the executor."""
    st["fa1_face"] = out = {}
    now = st.get("tick")
    mem = _mem(tac, now)
    if not FA1_ON or now is None or st.get("phase") == "deploy":
        return out
    by_id = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    cover = covers(groups, foes)
    cand = candidates(groups)
    mem["fa2"] = FLN.extra(tac, st, groups, cand, mem["cur"])   # FA2 (switch FLN.FA2_ON): face group holders
    cand.update(mem["fa2"])
    for uid in list(mem["cur"]):
        if uid not in cand:
            mem["cur"].pop(uid, None)   # the unit got another job: its turn ends
    for uid, g in cand.items():
        u = by_id.get(uid)
        if not u or u.get("routing") or (u.get("men") or 0) <= 0 or u.get("kind") == "ship":
            mem["cur"].pop(uid, None)
            continue
        if _in_melee(u, foes):
            mem["cur"].pop(uid, None)   # in melee: keeps its front (no back shown, a phalanx keeps its formation)
            continue
        if not _arb_ok(tac, uid, now, uid in mem["cur"]):
            mem["cur"].pop(uid, None)   # ARB2: a higher claim holds it: no turn, a running turn ends (logged)
            continue
        e = _pick(tac, mem, u, g, foes, now, cover, by_id)
        if e is not None:
            a = bearing(_p(u), _p(e))
            if a is not None:
                out[uid] = (a, e["id"])
                __import__("twai_ladder").note(tac, uid, "FA1", "face", now)   # LAD1: plan-time R row (record only)
    mem["prev"] = {e["id"]: (now, e["x"], e["z"]) for e in foes}
    mem["tick"] = now
    return out


def face(u, st, angle, status=None):
    """Executor side (plain halt, move order on its slot): this tick's FA1 angle instead of the default facing."""
    f = (st.get("fa1_face") or {}).get(u["id"]) if FA1_ON else None
    if not f:
        return angle
    if status is not None:
        status[u["id"]] = status.get(u["id"], "") + ", FA1: faces %s" % f[1]
    return f[0]
