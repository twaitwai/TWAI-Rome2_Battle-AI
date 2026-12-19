"""twai_vrider.py - VRIDER: a village rider keeps a committed charge and its melee time (owner game test 20261217_220713,
battle 1, village nordic_city_b, rider A1.13: "the riders did not stay in melee for some seconds when hammering").

Cause: the commit rules exist (HC1 twai_hammercharge: committed charge within HC_COMMIT_M, emergencies end it; ARB7b
twai_commit: a valid job holds against competitors), but both run in field battles only (twai_pikepin.field is False in a
village, the HC1 record is written by flank_order, which a village rider never goes through). So in a village the VIL1
rider slot (MX3 shift, claim "task" 70), the rear guard (RG1: attack on some ticks, route move on others), CMD4 re-targets
and FE1 re-picks all rewrote a rider that was 30 to 40 m from its target, and DG1 repeated the pull out after one man lost.
This module does not add a second commit system. It reads the HC1 definition for the village (committed = an attack on a
target within HC_COMMIT_M, not moving away, not a pike front; emergencies HC.emergency) and keeps it for the melee time:
- keep (hook twai_vilcity.finish, last): the final groups of a committed rider are replaced by its attack on the same
  target, until contact plus the melee time (twai_streetcav.SC_MELEE_S 8 s, 5 s on a spear or pike target through
  twai_cavspear.melee_s) or until the target is gone; then it rests VRIDER_REST_S on that target and the route goes on.
  Groups of the classes exit, melee, emergency and directive (twai_arbclaim.CLASSES) are never replaced.
- start / attack_group (twai_rearguard.cavalry): the rear guard writes its attack once and keeps it (rear kind: within
  CA_FINAL_M, at most VRIDER_REAR_MAX_S without contact), no route move on the next tick.
- holds (twai_disengage._run): DG1 starts no withdraw of a committed rider (a lost man is no emergency).
- released (twai_arb5rider._zone): ARB5 rule 7 c keeps a charge within 30 m for ever; after the melee time it does not.
- melee_s (twai_streetcav._rider): the street rider's melee time uses the SP2 5 s on spears.
Riders with a street ride record of twai_streetcav (fight, out) are left to it: it has its own melee clock.
Switches (all default True, off = the old behaviour): VRIDER_ON, VRIDER_RG_ON, VRIDER_DG1_ON, VRIDER_A5R_ON, VRIDER_SPEAR_ON.
State tac._vrider. Log prefix "VRIDER:". Never raises."""
import math

import twai_gamespeed as SPD
import twai_hammercharge as HC

VRIDER_ON = True          # keep a committed village charge against every later writer
VRIDER_RG_ON = True       # the rear guard keeps its own attack (no attack/route flip on one rider)
VRIDER_DG1_ON = True      # DG1 starts no withdraw of a committed rider
VRIDER_A5R_ON = True      # ARB5 rider rule 7 c (twai_arb5rider._zone) does not keep a charge whose melee time is over
VRIDER_SPEAR_ON = True    # twai_streetcav: melee time through twai_cavspear.melee_s (5 s on spears, 8 s else)
VRIDER_REST_S = 10        # guessed: after the melee time no new commit on the same target for this long
VRIDER_REAR_M = 80.0      # the rear guard attack counts as started within this distance (twai_cavapproach.CA_FINAL_M)
VRIDER_REAR_MAX_S = 20    # guessed: a rear guard attack without contact is kept at most this long
VRIDER_YIELD = ("exit", "melee", "emergency", "directive")   # twai_arbclaim.CLASSES: these groups are never replaced
LBL = "VRIDER: "


def _mem(tac):
    if getattr(tac, "_vrider", None) is None:
        tac._vrider = {"rec": {}, "rest": {}, "said": {}}
    return tac._vrider


def _say(tac, key, text, now, every=10):
    s = _mem(tac)["said"]
    if now - s.get(key, -1e9) >= every:
        s[key] = now
        try:
            tac.log(LBL + text)
        except Exception:  # noqa
            pass


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _alive(u):
    return u is not None and (u.get("men") or 0) > 0 and not u.get("routing")


def eligible(tac, u):
    """A rider the commit holds: cavalry of the unit json roles shock, melee or missile (not the general), alive."""
    try:
        import twai_streetcav as SC
        return _alive(u) and u.get("side") == "A" and not tac.is_general(u) and tac.eff_role(u) in SC.RIDER_ROLES
    except Exception:  # noqa
        return False


def melee_s(tac, st, t, base=None):
    """The melee time against target t: twai_streetcav.SC_MELEE_S (8), SP2 5 s on a spear or pike target."""
    import twai_cavspear as CSP
    import twai_streetcav as SC
    return CSP.melee_s(t, st, SC.SC_MELEE_S if base is None else base)


def sc_melee_s(tac, st, t, base):
    """twai_streetcav._rider: its melee time (switch VRIDER_SPEAR_ON off: base)."""
    if not VRIDER_SPEAR_ON:
        return base
    try:
        return melee_s(tac, st, t, base)
    except Exception:  # noqa
        return base


def _verdict(tac, st, u, r, mutate):
    """'hold', 'end' (melee time over), 'free' (not committed this tick, the record stays) or 'drop'."""
    now, by = st["tick"], st["by_id"]
    t = by.get(r["tid"])
    if not _alive(t) or HC.emergency(tac, u, now) or now - r["seen"] > SPD.window(tac, HC.HC_RECENT_S + 1):
        return "drop"
    d = _d(u, t)
    contact = r["contact"]
    if contact is None and d <= HC.HC_CONTACT_M:
        contact = now
        if mutate:
            r["contact"] = now
    if contact is not None:
        if now - contact >= melee_s(tac, st, t):
            return "end"
        return "hold" if d < HC.HC_COMMIT_M else "drop"   # the target ran off: the melee is over
    import twai_spearguard as SPG
    if SPG.pike_faces(tac, t, u):
        return "drop"                                      # HC1 D1: no committed charge into a pike block's front
    if r["kind"] == "rear":
        return "hold" if d <= VRIDER_REAR_M and now - r["t0"] <= VRIDER_REAR_MAX_S else "drop"
    return "hold" if d < HC.HC_COMMIT_M and d <= r["d"] + 2.0 else "free"


def holds(tac, st, uid):
    """True while the rider uid keeps a committed charge this tick (no mutation). Any error: False."""
    try:
        r = _mem(tac)["rec"].get(uid)
        u = st["by_id"].get(uid)
        return bool(VRIDER_ON and r is not None and u is not None and _verdict(tac, st, u, r, False) == "hold")
    except Exception:  # noqa
        return False


def released(tac, uid, tid, now):
    """True while the melee time of rider uid on tid is over and the rest (VRIDER_REST_S) runs: ARB5 rule 7 c lets go."""
    try:
        return bool(VRIDER_ON and VRIDER_A5R_ON and _mem(tac)["rest"].get((uid, tid), -1) > now)
    except Exception:  # noqa
        return False


def attack_group(tac, uid):
    """A copy of the kept attack group of rider uid (None without a record)."""
    r = _mem(tac)["rec"].get(uid)
    return dict(r["g"], units=[uid]) if r is not None else None


def start(tac, st, uid, tid, g, kind="rear"):
    """The rear guard wrote the attack g of rider uid on tid: it is a started charge (kind rear). Never raises."""
    try:
        if not VRIDER_ON or not VRIDER_RG_ON:
            return
        m, now = _mem(tac), st["tick"]
        u, t = st["by_id"].get(uid), st["by_id"].get(tid)
        r = m["rec"].get(uid)
        if u is None or t is None or m["rest"].get((uid, tid), -1) > now or (r is not None and r["tid"] == tid):
            return
        m["rec"][uid] = {"tid": tid, "g": {k: v for k, v in g.items() if k != "units"}, "t0": now, "seen": now,
                         "d": _d(u, t), "contact": None, "kind": kind}
    except Exception:  # noqa
        pass


def _cls(name):
    try:
        import twai_arbiter as ARB
        return ARB.owner_of(name)[1]
    except Exception:  # noqa
        return "other"


def keep(tac, st, foes, groups, used):
    """Hook twai_vilcity.finish (last): the final groups with every committed rider on its attack. Never raises."""
    if not VRIDER_ON:
        return groups
    try:
        return _keep(tac, st, groups, used)
    except Exception as ex:  # noqa
        _say(tac, "err", "error %r, old orders" % (ex,), st.get("tick", 0), 600)
        return groups


def _keep(tac, st, groups, used):
    import twai_streetcav as SC
    m, now, by = _mem(tac), st["tick"], st["by_id"]
    street = SC._mem(tac)["rec"]
    for uid in list(m["rec"]):
        if by.get(uid) is None:
            m["rec"].pop(uid)
    for u in tac.own(st):
        uid = u["id"]
        if uid in street or not eligible(tac, u):
            m["rec"].pop(uid, None)
            continue
        mine = [g for g in groups if uid in (g.get("units") or ())]
        if any(_cls(g.get("name")) in VRIDER_YIELD for g in mine):
            m["rec"].pop(uid, None)                              # an exit, melee lock, emergency or directive owns it
            continue
        r, v = m["rec"].get(uid), None
        if r is not None:
            v = _verdict(tac, st, u, r, True)
            if v == "end":
                m["rest"][(uid, r["tid"])] = now + VRIDER_REST_S
                _say(tac, ("end", uid), "%s melee time on %s over after %d s (%d s allowed), the route goes on" % (
                    uid, r["tid"], now - r["contact"], melee_s(tac, st, by[r["tid"]])), now, 5)
            if v in ("end", "drop"):
                m["rec"].pop(uid)
                r = None
        if r is not None and v == "hold":
            if not any(g.get("task") == "attack" and g.get("target") == r["tid"] for g in mine):
                groups = [dict(g, units=[x for x in g["units"] if x != uid]) if uid in (g.get("units") or ()) else g
                          for g in groups]
                groups = [g for g in groups if g.get("units")] + [dict(r["g"], units=[uid])]
                used.add(uid)
                _say(tac, ("keep", uid), "%s keeps the charge on %s (%.0f m), replaces %s" % (
                    uid, r["tid"], _d(u, by[r["tid"]]), ", ".join(sorted({str(g.get("name")) for g in mine})) or "no order"), now, 5)
            r["seen"], r["d"] = now, _d(u, by[r["tid"]])
            continue
        att = next((g for g in mine if g.get("task") == "attack" and g.get("target") in by), None)
        if att is None:
            continue
        tid = att["target"]
        if r is not None and r["tid"] == tid:
            r["seen"], r["d"] = now, _d(u, by[tid])
            r["g"] = {k: v2 for k, v2 in att.items() if k != "units"}
        elif m["rest"].get((uid, tid), -1) <= now and _alive(by[tid]):
            m["rec"][uid] = {"tid": tid, "g": {k: v2 for k, v2 in att.items() if k != "units"}, "t0": now, "seen": now,
                             "d": _d(u, by[tid]), "contact": None, "kind": "hc"}
    return groups
