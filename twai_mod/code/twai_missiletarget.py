"""twai_missiletarget.py - MTP1 (owner decisions 06.12.): missile target priorities and cover.

Owner decisions 06.12.: 1. foot missiles prefer enemy missile cavalry also after contact; 2. all missile units prefer
the enemy general a little when he is in range, also without the start plan's hunt; 3. never out of cover: missile
foot always stands near own melee foot. Reused, not rebuilt: CMD7a (twai_cmdmiss) keeps an engine pick that is an
enemy missile rider above its tiers, twai_cmdmiss.relieve_open says whether its tier 1 (relieve a weak sector) has a
target; twai_startplan.missile_focus_m (every foot missile pick) and focus_bonus (the hammer pick of missile riders);
SK1's fallback pick; MS1 (twai_mcover): cover list, MC_COVER_M, ARB2 claims, the place of its "Missiles covered" group.
"In range" = within the unit's json missile range (else the bridge range, else 120 m) + MTP1_RANGE_PAD_M.
1. rider_first (Tactician.missile_groups, engage and pursuit, right after the engine pick, before CM7.pick): a free
   enemy missile rider (json role missile_cav, visible, not routing, no own unit within CMD7a's melee distance, so its
   friendly fire rule passes) in range becomes the engine pick (nearest minus missile_focus_m), unless CMD7a's tier 1
   has a target for the unit; CMD7a then keeps it ("enemy missile rider"). Low ammunition does not stop it (the
   rider threatens the shooter). skip_flank (Z13z7 entry): a unit without a running flank job does not start a flank
   shot while rider_first would swap. MS3 may still keep the old target up to MS3_KEEP_S.
2. general_m (missile_focus_m) and general_v (focus_bonus, missile riders with ammunition, MTP1_GEN_M times the
   hammer pick's 0.15 per metre): MTP1_GEN_M metres when the enemy general is in range; nothing when the start plan's
   hunt is "missiles" or "cavalry_first" (its HUNT_MISSILE_M 90 m or HUNT_HAMMER decide). It re-ranks the pools only.
   general_st: the same metres in SK1's fallback pick (executor, no tactician).
3. cover (twai_mcover._cover_groups, the branch without a threat): a missile foot firing place with no unit of MS1's
   cover list within MC_COVER_M becomes the move "Missiles covered MTP1 <uid>" to the nearest covered place
   (MC_COVER_M - MTP1_COVER_PAD_M from the nearest cover unit, towards the firing place), facing its target, gait of
   the old group. Hysteresis: on above MC_COVER_M, off below MC_COVER_M - MTP1_HYST_M, a cover move holds MTP1_HOLD_S.
   A unit in melee, a unit held by a higher ARB2 claim and a unit without cover units stay as they are.
   GT-ATT-1812 (GATHER1b switch): a missile unit of a far late part (twai_gather.apart) takes its cover only from the
   foot of that part (session 20261218_151431: A1.25 and others walked 270 to 310 m to the main army's A1.5).
Log "MTP1: A1.10 shoots the missile rider E1.7 (60 m, in range)", "MTP1: A1.10 has no own foot within 70 m of its
firing place (nearest A1.4 140 m): stays near A1.4"; one line per key per MTP1_SAY_S; one "MTP1 error" line per battle.
State tac._mtp1. Switch MTP1_ON (False: every hook returns its input). Never raises. No import of twai_tactics."""
from twai_unitq import log as _ulog   # P2b T17 M1
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

MTP1_ON = True             # owner 06.12. (new switches on)
MTP1_KITE_ON = True        # fix 06.12.: MS3 keeps a missile rider target only within range + MTP1_RANGE_PAD_M
MTP1_RANGE_PAD_M = 10.0    # guessed (as CMD4E_PAD_M): in range = within the json range + this
MTP1_GEN_M = 40.0          # owner 06.12. "a little" (start plan hunt: HUNT_MISSILE_M 90): metres off his general
MTP1_HAMMER_PER_M = 0.15   # flank_order's pick weighs the distance 0.15 per metre (v - 0.15 x dist)
MTP1_COVER_PAD_M = 15.0    # guessed: the covered place lies this far inside MC_COVER_M (more than MTP1_HYST_M)
MTP1_HYST_M = 10.0         # guessed (as ML1B_HYST_M): cover ends only below MC_COVER_M - this
MTP1_HOLD_S = 5            # guessed (as ML1B_HOLD_S): a cover move holds at least this long
MTP1_ENTER_ON = True       # fix 15.12. (session 20261215_083702): an own unit not on the map yet (the placeholder spot of a
MTP1_ENTER_TOL_M = 10.0    # late army, outside tac.map_bounds by more than this) is no cover unit; off: every unit counts
MTP1_SAY_S = 30            # one line per key per this many seconds
PLAN_HUNTS = ("missiles", "cavalry_first")   # twai_startplan.HUNTS that give his general HUNT_MISSILE_M already


from twai_unitq import xz_pos as _p


from twai_unitq import dist_pt as _d
from twai_unitq import err_mem as _err_mem   # P2b B err


def _mem(tac):
    m = tac.__dict__.get("_mtp1")
    if not isinstance(m, dict):
        m = tac.__dict__["_mtp1"] = {"said": {}, "cov": {}, "err": False}
    return m


def _say(tac, m, key, now, text):
    last = m["said"].get(key)
    if last is not None and 0 <= now - last < MTP1_SAY_S:
        return
    m["said"][key] = now
    _ulog(tac, text)   # P2b T17 M1


def entered(tac, a):
    """False for an own unit that has not entered the map: its position lies outside tac.map_bounds by more than
    MTP1_ENTER_TOL_M (the bridge parks a late army at a placeholder spot). True without bounds or with the switch off."""
    try:
        mb = getattr(tac, "map_bounds", None)
        if not MTP1_ENTER_ON or not mb:
            return True
        x0, x1, z0, z1 = mb
        x, z = float(a["x"]), float(a["z"])
        tol = MTP1_ENTER_TOL_M
        return x0 - tol <= x <= x1 + tol and z0 - tol <= z <= z1 + tol
    except Exception:  # noqa
        return True


def _err(tac, e):
    _err_mem(tac, _mem(tac), "MTP1 error: %s: %s", e)


from twai_unitq import role as _role


def _empty(u):
    return u.get("ammo") is not None and u["ammo"] <= 0


from twai_unitq import missile_range as _rng


def _general(tac, e):
    if e.get("side") != "E":
        return False
    if tac is not None and hasattr(tac, "is_general"):
        return bool(tac.is_general(e))
    T = sys.modules.get("twai_tactics")
    return bool(T.Tactician.is_general(e)) if T is not None else bool(e.get("general"))


# ---------------------------------------------------------------- 1. missile riders first
def kite(tac, u, e, rng):
    """Hook twai_missilestick._keep (fix 06.12.): True = a kept missile rider target e is beyond u's range + the pad, so
    MS3 drops it (else foot walks up to range + 120 m after a kiting rider, out of cover). Off or an error: False."""
    if not (MTP1_ON and MTP1_KITE_ON):
        return False
    try:
        return _role(tac, e) == "missile_cav" and _d(_p(e), _p(u)) > _rng(tac, u, rng) + MTP1_RANGE_PAD_M
    except Exception:  # noqa: BLE001
        return False


def _riders(tac, st, u, foes, rng):
    """Free enemy missile riders in range of u (CMD7a's friendly fire rule passes a free target)."""
    CM7 = sys.modules.get("twai_cmdmiss")
    melee = float(getattr(CM7, "CMD7_MELEE_M", 35.0))
    reach = _rng(tac, u, rng) + MTP1_RANGE_PAD_M
    own = [a for a in st["units"] if a.get("side") == "A" and a["id"] != u["id"] and a.get("kind") != "ship"
           and (a.get("men") or 0) > 0 and not a.get("routing")]
    out = []
    for e in foes:
        if e.get("visible") is False or TRIP.rt(e, "T01-338", "twai_missiletarget._riders") or (e.get("men") or 0) <= 0 or _role(tac, e) != "missile_cav":
            continue
        if _d(_p(e), _p(u)) <= reach and not any(_d(_p(e), _p(a)) < melee for a in own):
            out.append(e)
    return out


def _focus(tac, u, e, foes):
    T = sys.modules.get("twai_tactics")
    SP = sys.modules.get("twai_startplan")
    if SP is not None and bool(getattr(T, "STARTPLAN_ON", False)):
        return SP.missile_focus_m(tac, u, e, foes)
    return general_m(tac, u, e)


def _relieve(tac, st, u, spot, foes, rng, center):
    CM7 = sys.modules.get("twai_cmdmiss")
    return CM7 is not None and CM7.relieve_open(tac, st, u, spot, foes, rng, center)


def _swap(tac, st, u, t, foes, rng, spot, center):
    """The missile rider rider_first would shoot instead of t, or None."""
    if u.get("kind") == "cav" or _empty(u) or (t is not None and _role(tac, t) == "missile_cav"):
        return None
    rs = _riders(tac, st, u, foes, rng)
    if not rs or _relieve(tac, st, u, spot, foes, rng, center):
        return None
    return min(rs, key=lambda e: (_d(_p(e), _p(u)) - _focus(tac, u, e, foes), e["id"]))


def rider_first(tac, st, u, t, spot, foes, rng, center):
    """Hook missile_groups (engage branch, after the engine pick, before CM7.pick): the target. Never raises."""
    if not MTP1_ON:
        return t
    try:
        r = _swap(tac, st, u, t, foes, rng, spot, center)
        if r is None:
            return t
        now = st.get("tick") or 0
        _say(tac, _mem(tac), ("rider", u["id"], r["id"]), now, "MTP1: %s shoots the missile rider %s (%.0f m, in range)"
             % (u["id"], r["id"], _d(_p(r), _p(u))))
        return r
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return t


def skip_flank(tac, st, u, foes, rng):
    """Hook missile_groups (Z13z7 entry): True = no new flank shot, a free missile rider in range comes first."""
    if not MTP1_ON:
        return False
    try:
        if u["id"] in (getattr(tac, "free_job", None) or {}):
            return False   # a running flank job goes on
        return _swap(tac, st, u, None, foes, rng, None, None) is not None
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


# ---------------------------------------------------------------- 2. his general a little
def general_m(tac, u, e, hunt=None):
    """twai_startplan.missile_focus_m: metres off the distance of his general when he is in range of u."""
    if not MTP1_ON or hunt in PLAN_HUNTS:
        return 0.0
    try:
        if not _general(tac, e):
            return 0.0
        gen = MTP1_GEN_M + __import__("twai_missiletype").general_extra(tac, u)   # MTY1: ahead of type picks
        return gen if _d(_p(u), _p(e)) <= _rng(tac, u) + MTP1_RANGE_PAD_M else 0.0
    except Exception as ex:  # noqa: BLE001
        _err(tac, ex)
        return 0.0


def general_v(tac, u, e, hunt=None):
    """twai_startplan.focus_bonus (hammer pick): a missile rider with ammunition values his general in range more."""
    if not MTP1_ON or hunt in PLAN_HUNTS or _empty(u) or _role(tac, u) != "missile_cav":
        return 0.0
    return general_m(tac, u, e) * MTP1_HAMMER_PER_M


def general_st(u, e, st, rng):
    """SK1 fallback pick (executor, no tactician): metres off the distance of his general in range of u."""
    if not MTP1_ON:
        return 0.0
    try:
        r = float(rng or u.get("range") or 0.0)
        if r <= 0.0 or not _general(None, e):
            return 0.0
        return MTP1_GEN_M if _d(_p(u), _p(e)) <= r + MTP1_RANGE_PAD_M else 0.0
    except Exception:  # noqa: BLE001
        return 0.0


# ---------------------------------------------------------------- 3. never out of cover
def cover(tac, st, groups, by_unit, u, g, sp, cover_units, foes, reach):
    """Hook twai_mcover._cover_groups (no threat): True when the unit got a move to the nearest covered place."""
    if not MTP1_ON:
        return False
    try:
        return _cover(tac, st, groups, by_unit, u, g, sp, cover_units, foes, reach)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return False


def _cover(tac, st, groups, by_unit, u, g, sp, cover_units, foes, reach):
    MC = sys.modules.get("twai_mcover") or __import__("twai_mcover")
    R = float(MC.MC_COVER_M)
    uid, now = u["id"], st.get("tick") or 0
    m = _mem(tac)
    pool = [a for a in cover_units if a["id"] != uid and entered(tac, a)]   # fix 15.12.: a unit off the map is no cover
    ap = sys.modules["twai_gather"].apart(tac, st) if "twai_gather" in sys.modules else ()
    if uid in ap:   # GATHER1b (GT-ATT-1812): a far late part's missiles stay with its own foot, not the main army's
        pool = [a for a in pool if a["id"] in ap] or pool
    if not pool or any(_d(_p(u), _p(e)) < reach for e in foes if not TRIP.rt(e, "T01-339", "twai_missiletarget._cover")):
        m["cov"].pop(uid, None)
        return False   # no cover units, or in melee: it fights where it stands
    c = min(pool, key=lambda a: (_d(_p(a), sp), a["id"]))
    dc = _d(_p(c), sp)
    rec = m["cov"].get(uid)
    on = bool(rec and rec[1])
    want = dc > (R - MTP1_HYST_M if on else R)
    if on and not want and now - rec[0] < MTP1_HOLD_S:
        want = True   # a cover move holds MTP1_HOLD_S
    if want != on or rec is None:
        m["cov"][uid] = (now, want)
    if not want or not MC._arb_ok(tac, uid, now, True):
        return False
    g = by_unit.get(uid) or g
    k = (R - MTP1_COVER_PAD_M) / dc if dc > 1e-6 else 0.0
    hp = (c["x"] + (sp[0] - c["x"]) * k, c["z"] + (sp[1] - c["z"]) * k)
    t = (st.get("by_id") or {}).get(g.get("target") or "") if g.get("task") == "attack" else None
    fwd = tac.axes()[0]
    face = [t["x"], t["z"]] if t else list(g.get("face") or [hp[0] + fwd[0] * 300.0, hp[1] + fwd[1] * 300.0])
    MC._take_out(groups, uid)
    ng = {"name": "Missiles covered MTP1 %s" % uid, "units": [uid], "task": "move", "to": [hp[0], hp[1]],
          "shape": "free", "positions": [{"unit": uid, "x": hp[0], "z": hp[1]}], "face": face, "run": bool(g.get("run"))}
    groups.append(ng)
    by_unit[uid] = ng
    MC._arb_mark(tac, uid, "MTP1 covered near %s" % c["id"], now)   # ARB2: MS1's claim (MTP1 is MS1's rule)
    notes = getattr(tac, "notes", None)
    if isinstance(notes, dict):
        notes[uid] = "MTP1: no own foot near its firing place, stays near %s" % c["id"]
    _say(tac, m, ("cov", uid, c["id"]), now, "MTP1: %s has no own foot within %d m of its firing place (nearest %s "
         "%.0f m): stays near %s" % (uid, R, c["id"], dc, c["id"]))
    return True
