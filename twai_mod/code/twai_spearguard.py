"""twai_spearguard.py - SP1 (audit 17.11., owner decisions part 3): cavalry charges in melee, never into a spear front.

A) PJ1 conflict. twai_throwfirst sent every attack of cavalry with ammunition in fire mode, so hammer rear charges and
   F5 recharges went out as "throw" and the riders threw instead of charging. Owner rule: missile cavalry skirmishes
   while only skirmishing is possible; when a rear or flank charge is possible it switches to melee just before the
   charge and charges in. apply() sets "melee": True on all-cavalry attack groups that are such a charge: a hammer
   (tactical role hammer_left / hammer_right), a group with attack_from, an F5 recharge (the rider rode out on the last
   ticks and now attacks again) or an F5 counter-charge. charge() lets twai_throwfirst skip cavalry with attack_from in
   any plan. keep_range groups (javelin cavalry kiting) and foot (pila) are not touched.
B) Cavalry never charges spears or pikes from the front and is not sent through a spear block:
   - flank_order: after ANY_SIDE_S a bound target may be hit from any side, but not into a spear front (any_side()).
   - Executor.path_detour stops its detours after PATH_DETOUR_MAX_S; guard() keeps the side approach for a spear or
     pike target whose front faces the rider and keeps going round spear or pike blocks on the way.
   - on_target_lost "nearest": no_front() leaves out spear fronts while another enemy is left.
   - F5 recharges and all other attack groups end in Executor.attack_order, so guard() covers them too.
   - D1 (owner 19.11.): a pike block (twai_pikes.pike) counts as a front up to PIKE_MIN_DEG (HC1 keep, any_side,
     F3 _ok, guard, no_front); other spears keep SP1_FRONT_DEG. Pike ids for the executor: st["pk90_pikes"].
Spear or pike: the bridge flag u["spear"] (type name words), the json (spear flag, role spear_inf / pike_inf) and
phalanx abilities (twai_phalanx.phal_keys). The tactician side writes the json result into st["sp1_spears"], so the
executor, which has no unit database, sees it in the same tick.
Hooks: twai_tactics (import, apply after H2, flank_order condition), twai_exec (import, nearest retarget, attack
return), twai_throwfirst (import, applies). This module imports neither twai_tactics nor twai_exec. Never raises.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

import twai_hammercharge as HC   # HC1: hammer missile cavalry throws on the run-in (no module level imports back)
import twai_gen4 as G4   # GEN4 F4: no SP1 hammer mark on a guard job (G4.GEN4_ON)

SP1_ON = True             # SP1 (owner 17.11.: new switches on): cavalry charges in melee, never into a spear front

SP1_FRONT_DEG = 70.0      # a spear target faces the rider within this angle of its front (as twai_exec PATH_SPEAR_FRONT_DEG)
PIKE_MIN_DEG = 90.0       # owner D1 19.11.: cavalry charges a pike block only from more than this off its facing (side
                          # or rear, never the front quarter; exactly 90 is no charge). At or below SP1_FRONT_DEG: rule off
SP1_CONTACT_M = 25.0      # rider this close to the target: the melee is on, no guard (as twai_exec CYCLE_CONTACT)
SP1_SIDE_M = 45.0         # side point this far beside the target, plus its half width (as twai_exec PATH_DETOUR_M)
SP1_BLOCK_CLEAR_M = 35.0  # a spear block blocks within its half width plus this (as twai_exec PATH_SPEAR_CLEAR_M)
SP1_BLOCK_SIDE_M = 55.0   # ... its detour point lies this far beside it (as twai_exec PATH_SPEAR_DETOUR_M)
SP1_REACHED_M = 25.0      # a side or detour point counts as reached (as twai_exec WAYPOINT_REACHED)
SP1_MIN_M = 45.0          # spear blocks are checked from this distance to the target on (as twai_exec PATH_MIN_M)
SP1_RCH_S = 60            # an F5 recharge mark lasts at most this long after the ride out ended
HAMMER_ROLES = ("hammer_left", "hammer_right")
SPEAR_ROLES = ("spear_inf", "pike_inf")


from twai_unitq import xz_pos as _p
from twai_unitq import facing_vec   # P2b T08 M1


from twai_unitq import dist_pt as _d


from twai_unitq import bearing_deg as _bearing_to


def _face(t):
    return facing_vec(t.get("bearing"))   # P2b T08 M1


from twai_unitq import angle_to_front as _angle   # P2b T08 M5
from twai_unitq import say_once_m as _say_once_m   # P2b B say


# ---------------------------------------------------------------- spear detection

def _unk_spear():
    """W0.2: UNK1_SPEAR_ON (twai_tactics, read through sys.modules: no import cycle), True when not loaded."""
    import sys
    T = sys.modules.get("twai_tactics")
    # Fix 14.12.: no gate while UNK1_ON is off (no guessed role), so both switches off is the state before W0.2
    return bool(getattr(T, "UNK1_SPEAR_ON", True) or not getattr(T, "UNK1_ON", True)) if T is not None else True


def spear_db(tac, e):
    """Spear or pike by the bridge flag, the json (spear flag, role) and phalanx abilities. Cached per type."""
    if e.get("spear"):
        return True
    mem = _mem(tac)
    typ = e.get("type")
    if typ in mem["types"]:
        return mem["types"][typ]
    ok = False
    try:
        d = tac.db.get(typ) or {}
        ok = bool(d.get("spear")) or (tac.db.role_of(e) in SPEAR_ROLES and (bool(d) or _unk_spear()))   # W0.2
        if not ok:
            import twai_phalanx as PH   # lazy: only the tactician side needs the abilities json
            ok = bool(PH.phal_keys(tac.db, typ))
    except Exception:  # noqa
        pass
    mem["types"][typ] = ok
    return ok


def spear(e, st):
    """Executor side: the bridge flag or the tactician's json result of this tick."""
    return bool(e.get("spear")) or e.get("id") in ((st or {}).get("sp1_spears") or ())


def front(t, u):
    """True when the target t faces u within SP1_FRONT_DEG (bearing known)."""
    f = _face(t)
    return f is not None and _angle(f, (u["x"] - t["x"], u["z"] - t["z"])) < SP1_FRONT_DEG


def spear_front(e, u, st):
    """e is a spear or pike unit, not routing, whose front faces the rider u (a pike block: PIKE_MIN_DEG, D1)."""
    if e.get("routing"):
        return False
    if pike(e, st):
        f = _face(e)
        return f is not None and pike_front(_angle(f, (u["x"] - e["x"], u["z"] - e["z"])))
    return spear(e, st) and front(e, u)


# ---------------------------------------------------------------- D1 (owner 19.11.): pike blocks only from the side or rear

def _pike_on():
    return SP1_ON and PIKE_MIN_DEG > SP1_FRONT_DEG


def pike_db(tac, e):
    """A real pike block (twai_pikes.pike: long_pike weapon or pike phalanx ability, not the spear phalanx) under D1."""
    if not _pike_on() or e is None:
        return False
    try:
        import twai_pikes as PK   # lazy, read only (PK1 owns the pike test)
        return bool(PK.pike(tac.db, e.get("type")))
    except Exception:  # noqa
        return False


def pike(e, st):
    """Executor side: e is in the tactician's pike ids of this tick (st["pk90_pikes"], written on field ticks only)."""
    return _pike_on() and e.get("id") in ((st or {}).get("pk90_pikes") or ())


def pike_front(ang):
    """D1: a rider ang degrees off a pike block's facing may not charge it (rounded, so the side point itself is no)."""
    return round(ang, 1) <= PIKE_MIN_DEG


def no_charge(tac, e, ang):
    """Tactician side (HC1 keep, any_side, F3): ang lies in e's no charge front: a spear or pike below SP1_FRONT_DEG
    (as before), a pike block at PIKE_MIN_DEG or less (D1). Never raises."""
    try:
        return bool(ang < SP1_FRONT_DEG and spear_db(tac, e)) or (pike_front(ang) and pike_db(tac, e))
    except Exception:  # noqa
        return False


def pike_faces(tac, e, u):
    """D1: e is a pike block and the rider u stands at PIKE_MIN_DEG or less off its facing (bearing known)."""
    f = _face(e) if e is not None else None
    return f is not None and pike_front(_angle(f, (u["x"] - e["x"], u["z"] - e["z"]))) and pike_db(tac, e)


# ---------------------------------------------------------------- hooks

def any_side(tac, target, ang):
    """flank_order: may the hammer hit the bound target from this angle after ANY_SIDE_S? Not into a spear front, a
    pike block only from more than PIKE_MIN_DEG (D1)."""
    if not SP1_ON or not no_charge(tac, target, ang):
        return True
    _say(tac, ("side", target.get("id")), "SP1: hammer waits for a side of %s: no charge into a spear or pike front, "
                                          "even after the any side time" % target.get("id"))
    return False


def no_front(u, foes, st):
    """on_target_lost "nearest": the enemies a rider may pick (spear fronts left out while others remain)."""
    if u.get("kind") != "cav":
        return foes
    return [e for e in foes if not spear_front(e, u, st)] or foes


def charge(u, g):
    """twai_throwfirst: cavalry charges (melee), it does not throw: a group with attack_from or the melee flag, or the
    rider's own F5 recharge mark (u["sp1_charge"], set by apply in the same tick). Not in a keep_range group."""
    g = g or {}
    return u.get("kind") == "cav" and not g.get("keep_range_m") and bool(
        g.get("attack_from") or g.get("melee") or u.get("sp1_charge"))


def _side_point(t, u, deep=False):
    """Point beside the target (half width plus SP1_SIDE_M), on the rider's side; deep = also behind its front."""
    f = _face(t)
    tp = _p(t)
    lat = (-f[1], f[0])
    rel = (u["x"] - tp[0], u["z"] - tp[1])
    side = 1.0 if rel[0] * lat[0] + rel[1] * lat[1] >= 0 else -1.0
    r = 0.5 * float(t.get("width") or 30.0) + SP1_SIDE_M
    p = (tp[0] + side * lat[0] * r, tp[1] + side * lat[1] * r)
    if deep:
        p = (p[0] - f[0] * SP1_SIDE_M, p[1] - f[1] * SP1_SIDE_M)
    return p


def _block(u, t, foes, st):
    """Nearest spear or pike block (not the target) on the straight line to the target, as (point, blocker) or None."""
    here, tp = _p(u), _p(t)
    d = _d(here, tp)
    if d < SP1_MIN_M:
        return None
    dx, dz = (tp[0] - here[0]) / d, (tp[1] - here[1]) / d
    best = None
    for e in foes:
        if e["id"] == t["id"] or TRIP.rt(e, "T01-496", "twai_spearguard._block") or e.get("visible") is False or not spear(e, st):
            continue
        rx, rz = e["x"] - here[0], e["z"] - here[1]
        along = rx * dx + rz * dz
        if along < 0.05 * d or along > d - 15.0:
            continue
        cross = dx * rz - dz * rx
        half = 0.5 * float(e.get("width") or 30.0)
        if abs(cross) < half + SP1_BLOCK_CLEAR_M and (best is None or along < best[0]):
            best = (along, e, cross, half)
    if best is None:
        return None
    _a, e, cross, half = best
    side = -1.0 if cross > 0 else 1.0
    p = (e["x"] + side * -dz * (half + SP1_BLOCK_SIDE_M), e["z"] + side * dx * (half + SP1_BLOCK_SIDE_M))
    return None if _d(here, p) < SP1_REACHED_M else (p, e)


def guard(u, m, t, foes, st, g, status):
    """Executor.attack_order, at the final attack: a move order instead of a cavalry charge into a spear or pike
    front or through a spear or pike block, or None (the attack goes out). Never raises."""
    try:
        if u.get("kind") != "cav" or (g or {}).get("keep_range_m") or t is None or t.get("routing"):
            return None
        here = _p(u)
        if _d(here, _p(t)) < SP1_CONTACT_M:
            return None
        b = _block(u, t, foes, st)
        if b is not None:
            p, e = b
            status[u["id"]] = "SP1: goes round the spears of %s on the way to %s" % (e["id"], t["id"])
            return ("move", p[0], p[1], "run", _bearing_to(p, _p(t)))
        if not spear_front(t, u, st):
            return None
        p = _side_point(t, u)
        if _d(here, p) < SP1_REACHED_M:
            p = _side_point(t, u, deep=True)
        status[u["id"]] = "SP1: rides to the side of %s (no charge into the spear front)" % t["id"]
        return ("move", p[0], p[1], "run", _bearing_to(p, _p(t)))
    except Exception:  # noqa
        return None


# ---------------------------------------------------------------- tactician side (after H2, on the final groups)

def _mem(tac):
    m = tac.__dict__.get("_sp1")
    if m is None:
        m = tac._sp1 = {"types": {}, "rch": {}, "said": set()}
    return m


def _say(tac, key, text):
    _say_once_m(tac, _mem(tac), key, text)


def _kind(st, uid):
    return ((st.get("by_id") or {}).get(uid) or {}).get("kind")


def _recharges(tac, st, groups, now):
    """F5 recharge marks: uid -> target. A rider gets a mark while F5 leads it out; the first attack after that is
    its recharge, the mark holds while it attacks that target (at most SP1_RCH_S after the ride out)."""
    rch = _mem(tac)["rch"]
    outs = set(((tac.__dict__.get("_f5") or {}).get("out") or {}).keys())
    for uid in outs:
        rch[uid] = [None, now]
    att = {}
    for g in groups:
        if g.get("task") == "attack":
            for uid in g.get("units") or []:
                att[uid] = g.get("target")
    for uid in list(rch):
        if uid in outs:
            continue
        tid = att.get(uid)
        if tid is None or (rch[uid][0] not in (None, tid)) or now - rch[uid][1] > SP1_RCH_S:
            rch.pop(uid, None)
        else:
            rch[uid][0] = tid
    return rch


def apply(tac, st, groups, foes):
    """One call per tick on the final field groups: st["sp1_spears"] for the executor, melee on cavalry charges."""
    if not SP1_ON:
        return
    try:
        st["sp1_spears"] = set(e["id"] for e in foes if spear_db(tac, e))
        st["pk90_pikes"] = set(e["id"] for e in foes if pike_db(tac, e))   # D1: pike blocks for guard (field only)
        now = st.get("tick") or 0
        rch = _recharges(tac, st, groups, now)
        roles = getattr(tac, "roles", {}) or {}
        for g in groups:
            units = g.get("units") or []
            if g.get("task") != "attack" or g.get("keep_range_m") or g.get("melee") or not units:
                continue
            for uid in units:   # per rider: an F5 recharge inside a group of several units
                u = (st.get("by_id") or {}).get(uid)
                if u is not None and u.get("kind") == "cav" and uid in rch:
                    u["sp1_charge"] = True
                    _say(tac, ("melee", uid, g.get("target"), "rch"), "SP1: %s charges %s in melee (F5 recharge), "
                         "no throwing" % (uid, g.get("target")))
            if any(_kind(st, uid) != "cav" for uid in units):
                continue   # foot (pila) and mixed groups keep throw first
            why = ("attack from the " + g["attack_from"]) if g.get("attack_from") else (
                "hammer" if all(roles.get(uid) in HAMMER_ROLES for uid in units) else (
                    "F5 recharge" if all(uid in rch for uid in units) else (
                        "F5 counter" if str(g.get("name") or "").startswith("F5 counter") else None)))
            if why is None or G4.sp1_skip(g, why):   # GEN4 F4: no hammer mark on a guard job
                continue
            g["melee"] = True
            hc = HC.mark(tac, st, g, why) if HC.HC1_ON else set()   # HC1 18.11.: missile cav throws on the run-in
            for uid in units:
                if uid in hc:
                    continue
                _say(tac, ("melee", uid, g.get("target"), why), "SP1: %s charges %s in melee (%s), no throwing" % (
                    uid, g.get("target"), why))
    except Exception as e:  # noqa
        try:
            tac.log("SP1: apply failed: %s" % e)
        except Exception:  # noqa
            pass
