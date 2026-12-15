"""twai_shieldside.py - MSH1 (owner wish 01.12.): missiles shoot shielded enemies from the open side, foot from half range.

Owner rules (01.12.): a shield covers the front, the LEFT side up to 90 degrees and the RIGHT side only up to 45
degrees (seen from the enemy). Open arcs: his right beyond 45 degrees, the rear, his left beyond 90 degrees. "Always
shoot from at most half range when possible, for maximum accuracy (important for all foot missile units)."
Reused, not rebuilt: Z13z7 (Tactician.free_flank_groups, kind "shooter": a flank shot on an enemy in melee, group
"Flank <uid>" with attack_from flank), the executor run-up (twai_exec.Executor.flank_point), twai_flankround.angle
(signed bearing off the enemy's facing, + = his right), twai_flankrule.bound (FL1 bound test), OS1's 60 degree rule.
Parts (all behind MSH1_ON, never raise):
  (a) pick_pen: missile_groups target picks (engage flank pick and the pre-engage pref) add MSH1_PICK_M x block / 100
      metres to a target with shield_block >= MSH1_BLOCK_MIN while the shooter stands in its covered arc.
  (b) no_wait: missile foot with ammunition enters the Z13z7 flank shot without the IDLE_FLANK_S wait when an enemy in
      melee with own units, shielded, within range + MSH1_REACH_M, has the shooter in its covered arc; flank_val adds
      MSH1_VAL_SHIELD x block / 100 to a shielded target in the Z13z7 pick and takes back Z13z7's +10 "already
      beside" (FLANK_CONE 70 deg) while the shooter stands in the shield's arc (his left 70 to 90 deg).
  (c) flank_point (executor, shooters only: missile foot, missile riders in fire mode): an open arc point at the
      firing distance instead of 45 m beside the target. His right (MSH1_RIGHT_DEG + MSH1_MARGIN_DEG) is preferred,
      his left (MSH1_LEFT_DEG + MSH1_MARGIN_DEG) costs MSH1_LEFT_BIAS_DEG more; the way never crosses his front (it goes
      round the rear), a walk over MSH1_MAX_WALK_M, a point within MSH1_CLEAR_M of another enemy, within MSH1_CAV_M of
      free enemy cavalry (foot), for foot without own melee foot within MS1's MC_COVER_M (then 0.85 R, 0.7 R and
      keep_range + 5 are tried, never inside the keep range) or in a direction an own unit fights him from (OS1_MIN_DEG) is refused. A free target
      that is no missile or artillery unit is not walked round (FL1). A unit already in an open arc at its distance
      does not move. Long ways go in steps of MSH1_STEP_DEG along the circle. Firing distance: half range when (d)
      allows it, missile riders max(keep_range + 20, half range) capped at range - 10, else the distance now
      (at most range - 15, at least keep_range + 10).
  (d) apply (field tick, before MS1 cover): missile foot attack groups get half range (st["msh1"][uid] = {"r",
      "target"}) when safe: the target is bound (FL1) or an enemy missile or artillery unit, no free enemy cavalry
      within MSH1_CAV_M and no other free enemy melee foot within MSH1_CLEAR_M of the firing place, not an LH1 line
      member. Then keep_range_m drops to R - MSH1_KEEP_GAP_M (keep-range reflex and walk-up do not fight). The
      decision and (b) are kept MSH1_HOLD_S against flips (free cavalry near the unit ends the half range at once). The
      executor (approach) walks the unit to R from the target when it stands farther than R + MSH1_TOL_M; MS1's
      firing_place uses R (fire_range). SV1, MS1 and the late passes run after and win.
Logs: "MSH1: A1.7 shoots E1.2 from the right side (block 50 %)", "MSH1: A1.7 walks to the open side of E1.2 (block
50 %)", "MSH1: A1.7 closes to half range 75 m on E1.2", one line per key per MSH1_SAY_S. State tac._msh1.
No import of twai_tactics or twai_exec (looked up in sys.modules)."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

import twai_flankround as FRA   # angle(t, u): signed bearing off the enemy's facing, _facing, _point
import twai_flankrule as FL     # FL1 bound test
import twai_oneside as OS       # OS1_MIN_DEG: two attackers of one enemy come from directions this far apart

MSH1_ON = True              # owner 17.11.: new switches on
MSH1_BLOCK_MIN = 30.0       # guessed (brief): a shield counts from this shield_block (%) on
MSH1_RIGHT_DEG = 45.0       # owner 01.12.: the shield covers his right side up to this
MSH1_LEFT_DEG = 90.0        # owner 01.12.: ... and his left side up to this
MSH1_MARGIN_DEG = 20.0      # guessed: a new firing point lies this far inside the open arc
MSH1_LEFT_BIAS_DEG = 20.0   # guessed: the left way costs this much more (his right is preferred)
MSH1_STEP_DEG = 60.0        # guessed: a long way round goes in steps of this along the circle
MSH1_PICK_M = 30.0          # guessed: pick penalty (tie-break among about equal targets) at 100 % block in the covered arc
MSH1_VAL_SHIELD = 20.0      # guessed: Z13z7 value of a shielded target at 100 % block (the flank shot gains the most)
MSH1_REACH_M = 60.0         # guessed: (b) looks at enemies within range plus this
MSH1_HALF = 0.5             # owner 01.12.: at most half range
MSH1_MIN_R_M = 35.0         # guessed: the half range distance is never below this
MSH1_TOL_M = 20.0           # guessed: the approach starts when this much farther than the firing distance
MSH1_KEEP_GAP_M = 30.0      # guessed: keep_range_m this far below the firing distance (room for MS1 cover radii)
MSH1_MIN_KEEP_M = 15.0      # guessed: keep_range_m never below this
MSH1_CAV_M = 150.0          # free enemy cavalry this close to the firing place: unsafe (CMD7_THREAT_M, MS3, MS1 150 m)
MSH1_CLEAR_M = 60.0         # guessed: another enemy (point) or free melee foot (half range) this close: unsafe
MSH1_MAX_WALK_M = 220.0     # guessed: a longer way to the open arc is not walked
MSH1_WALK_S = 45            # guessed: the run-up ends after this long (as FLANK_TIMEOUT 40)
MSH1_SAY_S = 30             # one line per key per this many seconds
MSH1_HOLD_S = 8             # guessed: a half range or no-wait decision is kept this long (no flip), cavalry ends it
MISSILE_FOOT = ("missile_inf", "javelin_inf")
FREE_OK_ROLES = ("missile_inf", "javelin_inf", "artillery")   # free targets that may be closed on and walked round
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot", "elephant")


from twai_unitq import dist_pt as _d


from twai_unitq import xz_float as _p


def _role(db, u):
    try:
        return db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def block(db, e):
    """shield_block (%) of e's type from the unit db, 0 without one."""
    try:
        return float((db.get(e["type"]) or {}).get("shield_block") or 0.0)
    except Exception:  # noqa: BLE001
        return 0.0


def covered(a):
    """True when a (degrees off his facing, + = his right) lies in the shield's arc."""
    return -MSH1_LEFT_DEG <= a <= MSH1_RIGHT_DEG


def angle_of(t, u, st=None, m=None):
    """Signed angle of u seen from t (twai_flankround.angle), None without a facing."""
    if t.get("bearing") is None and not (st and st.get("units")):
        return None
    if _d(_p(t), _p(u)) < 1.0:
        return None
    return FRA.angle(t, u, st, m)


def _rng(db, u):
    d = (db.get(u["type"]) or {}) if db is not None else {}
    return float((d.get("missile") or {}).get("range") or u.get("range") or 120.0)


def pick_pen(tac, u, e):
    """(a) metres added to e in a missile target pick: shielded e that has u in its covered arc."""
    if not MSH1_ON:
        return 0.0
    try:
        b = block(tac.db, e)
        if b < MSH1_BLOCK_MIN or e.get("routing"):
            return 0.0
        a = angle_of(e, u)
        return MSH1_PICK_M * b / 100.0 if a is not None and covered(a) else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def flank_val(tac, u, e, kind):
    """(b) Z13z7 value bonus for a shooter's flank target with a shield."""
    if not MSH1_ON or kind != "shooter":
        return 0.0
    try:
        b = block(tac.db, e)
        if b < MSH1_BLOCK_MIN:
            return 0.0
        v = MSH1_VAL_SHIELD * b / 100.0
        a = angle_of(e, u)
        if a is not None and covered(a) and abs(a) >= _flank_cone():
            v -= 10.0   # Z13z7's "already beside" +10 (FLANK_CONE) does not count while his shield covers u
        return v
    except Exception:  # noqa: BLE001
        return 0.0


def _flank_cone():
    return float(getattr(sys.modules.get("twai_tactics"), "FLANK_CONE", 70.0))


def _free_cav(db, st, foes, p, uid):
    return [e for e in foes if not TRIP.rt(e, "T01-452", "twai_shieldside._free_cav") and (e.get("kind") == "cav" or _role(db, e) in CAV_ROLES)
            and _d(_p(e), p) < MSH1_CAV_M and not FL.bound(st, e, uid)]


def no_wait(tac, st, u, foes):
    """(b) True: missile foot u goes to the Z13z7 flank shot without the idle wait."""
    if not MSH1_ON:
        return False
    try:
        if (u.get("ammo") is not None and u["ammo"] <= 0) or u.get("kind") == "cav" \
                or _role(tac.db, u) not in MISSILE_FOOT:
            return False
        if _free_cav(tac.db, st, foes, _p(u), u["id"]):
            return False
        nw, now = _mem(tac)["nw"], st.get("tick") or 0
        rng = _rng(tac.db, u)
        for e in foes:
            if TRIP.rt(e, "T01-453", "twai_shieldside.no_wait") or e.get("visible") is False or block(tac.db, e) < MSH1_BLOCK_MIN:
                continue
            if _d(_p(e), _p(u)) > rng + MSH1_REACH_M or not FL.bound(st, e, u["id"]):
                continue
            a = angle_of(e, u, st)
            if a is not None and covered(a):
                nw[u["id"]] = now
                return True
        return 0 <= now - nw.get(u["id"], -999) <= MSH1_HOLD_S   # hysteresis: no flip back for a tick or two
    except Exception:  # noqa: BLE001
        return False


def fire_range(st, u, rng):
    """MS1 firing_place hook: the range that puts the firing place at the half range distance."""
    if not MSH1_ON:
        return rng
    ent = (st.get("msh1") or {}).get(u["id"])
    return float(ent["r"]) + 10.0 if ent else rng


def _mem(tac):
    return tac.__dict__.setdefault("_msh1", {"said": {}, "err": False, "nw": {}, "half": {}})


def _say(tac, m, key, now, text):
    last = m["said"].get(key)
    if last is None or now - last >= MSH1_SAY_S:
        m["said"][key] = now
        tac.log(text)


def apply(tac, st, groups, foes):
    """(d) field tick, before MS1: half range entries st["msh1"], keep_range_m below them, MSH1 log lines."""
    if not MSH1_ON:
        st.pop("msh1", None)
        return
    m = _mem(tac)
    try:
        _apply(tac, st, groups, foes, m)
    except Exception as e:  # noqa: BLE001
        st["msh1"] = {}
        if not m["err"]:
            m["err"] = True
            tac.log("MSH1 error: %s" % e)


def _shooter_in(tac, st, g):
    """(unit, target, foot) of a single shooter attack group, else None."""
    if g.get("task") != "attack" or len(g.get("units") or ()) != 1 or g.get("melee") or g.get("hc1"):
        return None
    if str(g.get("name") or "").startswith(("Guard general", "AM1 ", "Escape")):
        return None
    u, t = st["by_id"].get(g["units"][0]), st["by_id"].get(g.get("target") or "")
    if u is None or t is None or not tac.alive(u) or t.get("routing") or t.get("men", 0) <= 0:
        return None
    if u.get("ammo") is not None and u["ammo"] <= 0:
        return None
    r = _role(tac.db, u)
    foot = u.get("kind") != "cav" and r in MISSILE_FOOT
    if not foot and not (r == "missile_cav" and g.get("keep_range_m")):
        return None
    return u, t, foot


def _half_ok(tac, st, u, t, foes, R):
    if not (FL.bound(st, t, u["id"]) or _role(tac.db, t) in FREE_OK_ROLES):
        return False
    adv = sys.modules.get("twai_advtell")
    if adv is not None and adv.held(tac, u["id"]):
        return False
    d = _d(_p(u), _p(t))
    p = _p(u) if d <= R + MSH1_TOL_M or d < 1.0 else (t["x"] + (u["x"] - t["x"]) * R / d, t["z"] + (u["z"] - t["z"]) * R / d)
    if _free_cav(tac.db, st, foes, p, u["id"]):
        return False
    return not any(e["id"] != t["id"] and not TRIP.rt(e, "T01-455", "twai_shieldside._half_ok") and e.get("kind") != "cav"
                   and _role(tac.db, e) not in FREE_OK_ROLES and _d(_p(e), p) < MSH1_CLEAR_M
                   and not FL.bound(st, e, u["id"]) for e in foes)


def _apply(tac, st, groups, foes, m):
    out = {}
    now = st.get("tick") or 0
    for g in groups:
        x = _shooter_in(tac, st, g)
        if x is None:
            continue
        u, t, foot = x
        uid, b = u["id"], block(tac.db, t)
        a = angle_of(t, u, st)
        if b >= MSH1_BLOCK_MIN and a is not None:
            if not covered(a):
                side = "rear" if abs(a) > 135 else "right side" if a > 0 else "left side"
                _say(tac, m, (uid, t["id"], "side"), now, "MSH1: %s shoots %s from the %s (block %d %%)" % (
                    uid, t["id"], side, b))
            elif g.get("attack_from"):
                _say(tac, m, (uid, t["id"], "walk"), now, "MSH1: %s walks to the open side of %s (block %d %%)" % (
                    uid, t["id"], b))
        if not foot:
            continue
        rng = _rng(tac.db, u)
        R = max(MSH1_MIN_R_M, MSH1_HALF * rng)
        if R >= rng - 10.0:
            continue
        held = m["half"].get(uid)
        if _half_ok(tac, st, u, t, foes, R):
            m["half"][uid] = (t["id"], now)
        elif not (held and held[0] == t["id"] and 0 <= now - held[1] <= MSH1_HOLD_S
                  and not _free_cav(tac.db, st, foes, _p(u), uid)):   # hysteresis, enemy cavalry ends it at once
            continue
        out[uid] = {"r": round(R, 1), "target": t["id"]}
        if g.get("keep_range_m"):
            g["keep_range_m"] = min(float(g["keep_range_m"]), max(MSH1_MIN_KEEP_M, round(R - MSH1_KEEP_GAP_M)))
        if _d(_p(u), _p(t)) > R + MSH1_TOL_M:
            _say(tac, m, (uid, t["id"], "half"), now, "MSH1: %s closes to half range %d m on %s" % (uid, R, t["id"]))
    st["msh1"] = out


# ------------------------------------------------------------------ executor side (no tac)

def shooter(u, g):
    """Executor: u shoots under g (missile foot or a missile rider, ammunition left, the group keeps its range; a Z13z6
    side attack of an empty unit has no keep range and stays the old melee run-up)."""
    if g.get("melee") or not g.get("keep_range_m") or (u.get("ammo") is not None and u["ammo"] <= 0):
        return False
    return u.get("kind") in ("ranged", "cav")


def _bearing(a, b):
    X = sys.modules.get("twai_exec")
    if X is not None:
        return X.bearing_towards(a, b)
    return math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) % 360.0


def _foes(st):
    return [e for e in st.get("units") or () if e.get("side") not in ("A", None) and e.get("men", 0) > 0
            and not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"]


def _wrap(a):
    a = (a + 180.0) % 360.0 - 180.0
    return 180.0 if a == -180.0 else a


def travel(a, phi):
    """(degrees, direction) from a to phi along the circle round the enemy, never across his front (0)."""
    if a == 0.0 or phi == 0.0 or (a > 0) == (phi > 0):
        return abs(phi - a), (1.0 if phi >= a else -1.0)
    return (180.0 - abs(a)) + (180.0 - abs(phi)), (1.0 if a > 0 else -1.0)


def fire_dist(u, g, st, t, d=None):
    """Firing distance of a shooter's run-up (c); d = its distance now (kept when no half range)."""
    rng = float(u.get("range") or 120.0)
    kr = float(g.get("keep_range_m") or 0.0)
    if u.get("kind") == "cav":
        return max(MSH1_MIN_R_M, min(rng - 10.0, max(kr + 20.0, MSH1_HALF * rng)))
    ent = (st.get("msh1") or {}).get(u["id"])
    if ent and ent.get("target") == t["id"]:
        return float(ent["r"])
    far = rng - 15.0 if d is None else min(rng - 15.0, d)
    return max(MSH1_MIN_R_M, kr + 10.0, far)


def _covered_by_foot(st, p, uid):
    """MS1's test: an own melee foot unit within its cover distance of p (else MS1 pulls the missiles back)."""
    mc = sys.modules.get("twai_mcover")
    cm = getattr(mc, "MC_COVER_M", 70.0)
    return any(a.get("side") == "A" and a["id"] != uid and a.get("kind") == "inf" and a.get("men", 0) > 0
               and not a.get("routing") and not a.get("general") and _d(_p(a), p) <= cm for a in st.get("units") or ())


def _safe(st, u, t, p, foot, uid, mates):
    if foot and not _covered_by_foot(st, p, uid):
        return False
    for e in _foes(st):
        if e["id"] == t["id"]:
            continue
        de = _d(_p(e), p)
        if de < MSH1_CLEAR_M:
            return False
        if foot and e.get("kind") == "cav" and de < MSH1_CAV_M and not FL.bound(st, e, uid):
            return False
    v = (p[0] - t["x"], p[1] - t["z"])
    for a in st.get("units") or ():
        if a.get("side") != "A" or a["id"] == uid or a["id"] in mates or a.get("men", 0) <= 0 or a.get("routing"):
            continue
        w = (a["x"] - t["x"], a["z"] - t["z"])
        if math.hypot(*w) <= FL.FL1_BOUND_M and math.hypot(*v) > 1e-6:
            c = (v[0] * w[0] + v[1] * w[1]) / (math.hypot(*v) * math.hypot(*w))
            if math.degrees(math.acos(max(-1.0, min(1.0, c)))) < OS.OS1_MIN_DEG:
                return False
    return True


def flank_point(ex, u, t, m, st):
    """(c) twai_exec.Executor.flank_point for shooters: a point in his open arc, None = shoot from here."""
    try:
        return _flank_point(u, t, m, st)
    except Exception:  # noqa: BLE001
        return None


def _flank_point(u, t, m, st):
    g = m.get("group") or {}
    uid, mates = u["id"], tuple(g.get("units") or ())
    now = st.get("tick") or 0
    if m.get("msh1_for") != t["id"]:
        m["msh1_for"], m["msh1_t0"] = t["id"], now
        m.pop("msh1_side", None)
    if now - (m.get("msh1_t0") or now) > MSH1_WALK_S:
        return None
    if not FL.bound(st, t, uid, mates) and t.get("kind") not in ("ranged", "other"):
        return None   # FL1: no walk round a free enemy
    d = _d(_p(u), _p(t))
    R = fire_dist(u, g, st, t, d)
    a = FRA.angle(t, u, st, m) if d > 1.0 else 0.0
    if not covered(a) and d <= R + MSH1_TOL_M:
        return None   # already in an open arc at its distance
    foot = u.get("kind") != "cav"
    f = FRA._facing(t, st, m)
    if covered(a):
        opts = [(MSH1_RIGHT_DEG + MSH1_MARGIN_DEG, 0.0), (-(MSH1_LEFT_DEG + MSH1_MARGIN_DEG), MSH1_LEFT_BIAS_DEG)]
    else:
        opts = [(a, 0.0)]
    best = None
    floor = max(MSH1_MIN_R_M, float(g.get("keep_range_m") or 0.0) + 5.0)   # never inside its own keep range
    radii = [R] + ([r for r in (0.85 * R, 0.7 * R, floor) if floor <= r < R] if foot else [])   # foot: MS1 cover
    for phi, bias in opts:
        deg, _dir = travel(a, phi)
        walk = math.radians(deg) * max(R, d) + abs(d - R)
        if walk > MSH1_MAX_WALK_M:
            continue
        p = next((q for q in (FRA._point(t, f, phi, r) for r in radii) if _safe(st, u, t, q, foot, uid, mates)), None)
        if p is None:
            continue
        cost = deg + bias - (1000.0 if m.get("msh1_side") == (1 if phi > 0 else -1) else 0.0)
        if best is None or cost < best[0]:
            best = (cost, phi, p)
    if best is None:
        return None
    _c, phi, p = best
    m["msh1_side"] = 1 if phi > 0 else -1
    deg, sgn = travel(a, phi)
    if deg > MSH1_STEP_DEG:
        rp = _d(p, _p(t))
        w = FRA._point(t, f, _wrap(a + sgn * MSH1_STEP_DEG), max(rp, min(d, rp * 1.3)))
        if _safe(st, u, t, w, foot, uid, mates):
            return w
    return p


def approach(ex, u, m, t, foes, st, gait):
    """(d) executor attack_order: a move to the half range point, None = attack as before."""
    if not MSH1_ON:
        return None
    try:
        g = m.get("group") or {}
        ent = (st.get("msh1") or {}).get(u["id"])
        if not ent or g.get("attack_from") or ent.get("target") != t["id"]:
            m.pop("msh1_go", None)
            return None
        R, here, tp = float(ent["r"]), _p(u), _p(t)
        d = _d(here, tp)
        if d <= R + (5.0 if m.get("msh1_go") else MSH1_TOL_M) or d < 1.0:
            m["msh1_go"] = False
            return None
        m["msh1_go"] = True
        p = (tp[0] + (here[0] - tp[0]) * R / d, tp[1] + (here[1] - tp[1]) * R / d)
        if ex is not None:
            ex.status[u["id"]] = "MSH1: closes to half range (%d m) on %s" % (R, t["id"])
        PA = sys.modules.get("twai_patharound")
        o = PA.via(ex, u, m, p, t, foes, st, gait) if (PA is not None and ex is not None) else None
        return o or ("move", p[0], p[1], gait, _bearing(p, tp))
    except Exception:  # noqa: BLE001
        return None
