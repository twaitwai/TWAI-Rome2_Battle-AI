"""twai_skirmevade.py - SV1 (owner 19.11., session 20261119_002450): missile cavalry with ammunition always skirmishes
and gets away in time.

Finding (00:29:20 to 00:30:18): the plan task of the javelin riders A1.5 broke (PT1, 25 % losses), SK1 turned the
game's skirmish mode off ("no missile task"), the hammer wait move walked the riders back past the player's general
E1.1, DG1 repeated that move, F5 and HC1 counter-charged E1.1 in melee, Claude's directive pulled them back again, and
F5's "stays in the melee" left the move away in place. Several modules gave the orders, none of them got the riders away.
Owner rules 19.11.: (A) a move order and the game's skirmish block each other: with skirmish on and no move order the
game dodges by itself, else TWAI must send an evade move in time. (B) melee mode only in an ordered charge or with no
ammunition. (C) missile cavalry with ammunition always skirmishes, except in an ordered melee charge. (D) no F5
counter-charge on enemy cavalry unless a melee charge was ordered. Nothing else changes.

Field battles only (not in the deployment). A rider: own cavalry, json role missile_cav, ammunition > 0, a missile
range, not the general, not withdrawn, not in a Hopeless or never-touch group (withdraw, keep, ...). In an ordered
charge (ordered_charge: an attack with the melee flag, attack_from, HC1 or SP1 mark, an attack of hammer riders, F5's
ride out in a charge cycle) SV1 leaves it alone.
1. Skirmish: st["sv1_skirm"] lists every rider (SV1_SKIRM_S after its last ordered charge). twai_skirmcav (SK1) keeps
   the game's skirmish mode on or turns it on for them, instead of "skirmish off (no missile task)". SK1 stays the only
   sender of skirmish lines and keeps its fire attack for missile tasks (one owner per tick).
2. Evade (threat): an enemy within SV1_CONTACT_M (melee), or an enemy melee unit that comes toward the rider at
   SV1_CLOSE_MPS or more (its own motion, so a rider running away does not hide the threat) and would reach contact
   within SV1_LEAD_S at its charge speed (unit data speed_charge, else the measured speed); cavalry up to SV1_CAV_M
   first, foot only up to SV1_FOOT_M. While SK1's fire attack runs (no move order) the game dodges by itself (owner A),
   so there only melee contact starts an evade (SV1_EVADE_IN_FIRE). The rider's group is replaced by one move
   "Escape SV1 <id>" at a run to the point behind the nearest free own spears, seen from the threat
   (twai_cavcycle.spear_point), or, when that way leads toward the threat, twai_cavcycle.away_point. The point moves
   only by more than SV1_REAIM_M. In melee contact the same move goes out again every SV1_REPEAT_S (tac.kick).
   A group that already takes the rider away (own_retreat: Retreat, Withdraw, Escape, Fall back, DD1 "... back")
   stays: no evade move then (skirmish stays on, DG1 repeats it as before).
   The hook runs after every group writer of the field step, so hammer wait slots, Claude's directives, F5, H2, PK1
   and SP1 cannot override it; DG1 skips the rider while it evades (twai_disengage); F5 never leads such a rider.
3. Release: no threat for SV1_CALM_S seconds (at least SV1_MIN_S after the start, a threat counts SV1_KEEP_F farther
   while evading): back to the normal orders, skirmish stays on.
4. F5 (twai_cavcycle._cav, f5_skip): a rider outside an ordered charge is not led by F5: no counter-charge, no "stays
   in the melee" that leaves a move away in place.
5. ARB1e (SV1_ARB_ON): every evade tick writes the claim (class SV1_ARB_CLS, why "SV1 evades <enemy>"), released at
   the evade end. An exit or emergency claim of another module (GE1, GE2, GE3, SU1, WF1 ...) stops the evade; any
   other claim is overridden (logged "ARB1: ... -> SV1 overridden").
Melee mode (owner B): the bridge clears it only with an attack line in fire mode (twai_battle4f.lua exec "attack");
move and skirmish lines leave it as it is. Python cannot switch it off without an attack: that needs a Lua change.
Hooks: Tactician.step (apply, last field group writer), twai_skirmcav (st["sv1_skirm"]), twai_cavcycle._cav (f5_skip),
twai_disengage._run (evading). Imports twai_tactics and twai_cavcycle lazily. Never raises. Log lines start with "SV1:".
SV2 (twai_skirmintent, IN.SV2_ON): contact tasks instead of the ordered charge (skirmish off, no evade on hammer legs),
the hammer abort on enemy cavalry (evade record kind "abort", group "Escape SV2"), the S4 evade target and re-sprint.
"""
import math
import sys

import twai_pilanow as PN
import twai_skirmcav as SK
import twai_evadeodds as EO
import twai_missileduel as MD
import twai_skirmintent as IN
import twai_mcavcover as MCC
import twai_evadeturn as TV
import twai_gen4 as G4   # GEN4 F5: early evade from a rider that charges faster than we run (G4.GEN4_ON)

SV1_ON = True              # SV1 (owner 19.11.): missile cavalry always skirmishes and evades in time (False = as before)

SV1_CONTACT_M = 25.0       # = twai_tactics.CONTACT: unit centres this close are in melee (evade at once)
SV1_LEAD_S = 5.0           # evade when a closing enemy at charge speed reaches contact within this time: about 1 s
                           # state, 1 s order, 2 to 3 s for the riders to turn and get going (guess, game test)
SV1_CLOSE_MPS = 1.5        # an enemy closes in when it moves toward the rider at least this fast ...
SV1_RATE_S = 2             # ... measured over this many seconds of its position history
SV1_CAV_M = 120.0          # enemy cavalry farther than this never starts an evade
SV1_FOOT_M = 60.0          # enemy melee foot starts an evade only this near (owner: foot when closing and near)
SV1_KEEP_F = 1.3           # while evading, a threat counts this much farther (no flapping at the edge)
SV1_MIN_S = 3              # an evade lasts at least this long
SV1_CALM_S = 3             # released after this many seconds without a threat
SV1_REAIM_M = 25.0         # the evade point moves only when the new one lies this far from the old one
SV1_ARRIVE_M = 15.0        # = twai_cavcycle.F5_REACHED_M: a rider this close stands at its evade point
SV1_REPEAT_S = 2           # = twai_disengage.REPEAT_S: in melee contact the evade move goes out again this often
SV1_SKIRM_S = 2            # skirmish on again only this long after the last ordered charge (no on/off flicker)
SV1_EVADE_IN_FIRE = False  # owner 19.11. A: SK1's fire attack is no move order, the game dodges; True = TWAI evades too
SV1_ARB_ON = True          # ARB1e (Plan_ARB.md): an evade writes its claim (twai_arbclaim) and yields to an exit or
                           # emergency claim of another module; False = as before
SV1_ARB_CLS = "safety"     # class of the evade claim (brief 23.11.: an evade from a charge outranks attack jobs, shape
                           # 50; the owner table 20.11. lists SV1 as skirmish 30: open question for the owner)
SV1_ARB_BLOCK = ("exit", "emergency")   # only these claims stop an evade; all others are overridden (logged)

SV1C_ON = True             # SV1c (game test 20261123_151227): an evade that runs goes on when the ammunition runs out
ROLE = "missile_cav"
HAMMER_ROLES = ("hammer_left", "hammer_right")
NEVER = ("withdraw", "rout", "keep", "release", "occupy", "assault", "attack_building")
HOPELESS_PREFIX = "Hopeless"
CHARGE_PREFIX = ("F5 out",)      # F5's ride out in a charge cycle belongs to the ordered charge
GROUP_PREFIX = "Escape SV1"      # "Escape" is in twai_pilanow.NO_THROW: no stop to throw on the way
RETREAT_PREFIX = ("Retreat", "Withdraw", "Escape", "Fall back", "Elephant out", "PK1 back")   # = twai_pilanow.NO_THROW
RETREAT_SUFFIX = " back"         # DD1 "DD1 delay <id> back": a module that already takes the rider away keeps it


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _CC():
    return sys.modules.get("twai_cavcycle") or __import__("twai_cavcycle")


def _p(u):
    return (u["x"], u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _ammo(u):
    try:
        return float(u.get("ammo"))
    except (TypeError, ValueError):
        return None


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _charge_speed(tac, e):
    try:
        d = tac.db.get(e.get("type")) or {}
        return float(d.get("speed_charge") or d.get("speed_run") or 0.0) or None
    except Exception:  # noqa: BLE001
        return None


def _mem(tac):
    m = tac.__dict__.get("_sv1")
    if m is None:
        m = tac.__dict__["_sv1"] = {"ev": {}, "charge": {}, "said": {}, "err": False}
    return m


def _say(tac, key, text, every=30):
    """tac.log once per key and every `every` seconds."""
    mem, now = _mem(tac), getattr(tac, "tick", 0) or 0
    if now - mem["said"].get(key, -9999) >= every:
        mem["said"][key] = now
        try:
            tac.log(text)
        except Exception:  # noqa: BLE001
            pass


def ordered_charge(tac, u, g):
    """True when group g is a melee charge of rider u ordered by the plan, a hammer, HC1 or SP1 (the melee flag is
    set by SP1 later in the tick for hammer attacks), or F5's ride out inside such a charge. A shoot task
    (keep_range_m) is no charge."""
    g = g or {}
    if str(g.get("name") or "").startswith(CHARGE_PREFIX):
        return True
    if g.get("task") != "attack" or g.get("keep_range_m"):
        return False
    if g.get("melee") or g.get("attack_from") or g.get("hc1") or u.get("sp1_charge"):
        return True
    roles = getattr(tac, "roles", None) or {}
    us = g.get("units") or []
    return bool(us) and all(roles.get(x) in HAMMER_ROLES for x in us)


def own_retreat(g):
    """True when group g already takes the rider away (another module's retreat): SV1 sends no evade move then."""
    n = str((g or {}).get("name") or "")
    return (g or {}).get("task") == "move" and not n.startswith((GROUP_PREFIX, IN.GROUP_PREFIX)) and (
        n.startswith(RETREAT_PREFIX) or n.endswith(RETREAT_SUFFIX))


def not_rider(tac, st, u, g):
    """None when u is a missile rider SV1 looks after (charge not checked), else the reason."""
    if u.get("kind") != "cav" or u.get("side") != "A":
        return "not own cavalry"
    if (u.get("men") or 0) <= 0 or u.get("routing"):
        return "routing or gone"
    if tac.is_general(u) or _role(tac, u) != ROLE:
        return "no missile rider"
    uid = u["id"]
    evading = False
    try:
        evading = SV1C_ON and uid in _mem(tac)["ev"]   # SV1c: no ammunition is no reason to stop running from a chaser
    except Exception:  # noqa: BLE001
        pass
    a = _ammo(u)
    if not evading and (a is None or a <= 0):
        return "ammunition spent"
    if not evading and not PN.rng(u, dict(st, pj2_db=getattr(tac, "db", None))):
        return "no missile range"
    if uid in (getattr(tac, "withdrawn", None) or ()) or uid in (getattr(tac, "hands_off", None) or ()):
        return "withdrawn"
    g = g or {}
    if g.get("task") in NEVER or str(g.get("name") or "").startswith(HOPELESS_PREFIX):
        return "own job (%s)" % (g.get("name") or g.get("task"))
    return None


def f5_skip(tac, st, u, g):
    """twai_cavcycle._cav: True when F5 must not lead u (a rider with ammunition outside an ordered charge). SV2:
    outside a contact task (twai_skirmintent.contact_task, hammer approach legs too) or in a hammer abort. F5 runs
    before SV.apply, so st["sv2_contact"] of this tick is not there yet: the same function is asked directly."""
    if not SV1_ON:
        return False
    try:
        if IN.SV2_ON and not_rider(tac, st, u, g) is None:
            ct = IN.contact_task(tac, st, u, g)
            if ct == "ammunition spent" and SV1C_ON and u["id"] in _mem(tac)["ev"]:
                ct = None   # SV1c: an evading rider without ammunition stays out of F5
            return not ct or IN.aborted(tac, u["id"])
        return not_rider(tac, st, u, g) is None and not ordered_charge(tac, u, g)
    except Exception:  # noqa: BLE001
        return False


def evading(tac, uid):
    """twai_disengage: True while SV1 owns the evade move of uid."""
    try:
        return SV1_ON and uid in ((tac.__dict__.get("_sv1") or {}).get("ev") or {})
    except Exception:  # noqa: BLE001
        return False


def approach(tac, e, u, now):
    """Speed (m/s) at which enemy e itself moves toward u over SV1_RATE_S, or None without history."""
    ph = (getattr(tac, "poshist", None) or {}).get(e["id"]) or []
    old = [p for p in ph if now - p[0] >= SV1_RATE_S]
    if not old:
        return None
    t0, x0, z0 = old[-1]
    dt = float(now - t0)
    to = (u["x"] - e["x"], u["z"] - e["z"])
    n = math.hypot(to[0], to[1])
    if dt <= 0 or n <= 0:
        return None
    return ((e["x"] - x0) * to[0] + (e["z"] - z0) * to[1]) / (dt * n)


def threat(tac, u, foes, now, keep=False):
    """(enemy, distance, why) the rider must get away from now, or None. Cavalry before foot, then the sooner."""
    T, f = _T(), (SV1_KEEP_F if keep else 1.0)
    here, best = _p(u), None
    for e in foes or ():
        if e.get("side") != "E" or e.get("routing") or (e.get("men") or 0) <= 0 or e.get("visible") is False \
                or e.get("kind") == "ship":
            continue
        d = _d(here, _p(e))
        r = _role(tac, e)
        cav = T.is_cav(r)
        if d <= SV1_CONTACT_M:
            cand = ((0, 0.0), e, d, "in melee contact")
        else:
            if T.is_missile(r) or d > f * (SV1_CAV_M if cav else SV1_FOOT_M):
                continue
            v = approach(tac, e, u, now)
            if v is None or v < SV1_CLOSE_MPS:
                continue
            top = max(v, _charge_speed(tac, e) or 0.0)
            if d > SV1_CONTACT_M + f * SV1_LEAD_S * top:
                continue
            ttc = (d - SV1_CONTACT_M) / top
            cand = ((0 if cav else 1, ttc), e, d, "closes in at %.1f m/s, contact in %.1f s" % (v, ttc))
        if best is None or cand[0] < best[0]:
            best = cand
    return None if best is None else best[1:]


def evade_point(tac, st, u, e, foes, g=None):
    """(point, text): behind the nearest free own spears seen from e, else away_point (never toward e).
    SV2: also the reserve or the task side (twai_skirmintent.evade_point)."""
    if IN.SV2_ON:
        return IN.evade_point(tac, st, u, e, foes, g)
    CC, here = _CC(), _p(u)
    to, h = CC.spear_point(tac, st, u, e, foes)
    if to is not None:
        way, te = (to[0] - here[0], to[1] - here[1]), (e["x"] - here[0], e["z"] - here[1])
        if way[0] * te[0] + way[1] * te[1] < 0 or _d(to, here) <= SV1_ARRIVE_M:
            return (to[0], to[1]), "behind %s" % h
    to, _ec = CC.away_point(tac, st, u, [e])
    return (to[0], to[1]), "away from %s" % e["id"]


def _put(groups, uid, new):
    """Takes uid out of its group (an empty group is dropped) and adds the new single unit group."""
    for g in list(groups):
        us = g.get("units") or []
        if uid in us:
            g["units"] = [x for x in us if x != uid]
            if g.get("positions"):
                g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
            if not g["units"]:
                groups.remove(g)
    groups.append(new)


def _group(uid, to, face, prefix=GROUP_PREFIX):
    return {"name": "%s %s" % (prefix, uid), "units": [uid], "task": "move", "to": [to[0], to[1]],
            "shape": "free", "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "face": [face[0], face[1]],
            "run": True}


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _arb_own(c):
    """ARB1e: a claim SV1 wrote itself (why "SV1 ...")."""
    return bool(c) and str(c.get("why") or "").startswith("SV1 ")


def _arb_held(tac, uid, now):
    """ARB1e: True when an exit or emergency claim of another module holds uid (no evade, logged). A higher claim of
    another class (plan task, directive) is overridden with an ARB1 note: SV1 stays the last field writer. Switch off,
    no claim, siege, ARB1 off or an error: False."""
    if not SV1_ARB_ON:
        return False
    try:
        A = _acl()
        if not A.active(tac):
            return False
        c = A.claim_of(tac, uid, now)
        if c is None or _arb_own(c):
            return False
        if c.get("cls") in SV1_ARB_BLOCK:
            _say(tac, ("arb", uid, c.get("src")), "ARB1: %s %s -> SV1 refused (%s prio %d, evade yields)" % (
                uid, c.get("src"), c.get("src"), c.get("prio", 0)), 10)
            return True
        if c.get("prio", 0) > A.cls_of(SV1_ARB_CLS)[1]:
            _say(tac, ("arbo", uid, c.get("src")), "ARB1: %s %s -> SV1 overridden (%s prio %d, evade from a threat)"
                 % (uid, c.get("src"), c.get("src"), c.get("prio", 0)), 10)
        return False
    except Exception:  # noqa: BLE001
        return False


def _arb_mark(tac, uid, rec, now):
    """ARB1e: the evade claim (class SV1_ARB_CLS, why "SV1 evades <enemy>"), rewritten every evade tick."""
    __import__("twai_ladder").note(tac, uid, "SV1", "evade", now)   # LAD1: plan-time R row (record only)
    if SV1_ARB_ON:
        try:
            _acl().write(tac, uid, SV1_ARB_CLS, "SV1 evades %s" % rec.get("e"), now)
        except Exception:  # noqa: BLE001
            pass


def _end(tac, mem, uid, why, now):
    rec = mem["ev"].pop(uid, None)
    if rec is not None:
        if SV1_ARB_ON:   # ARB1e: the evade is over, SV1's own claim goes (another module's claim stays)
            try:
                if _arb_own(_acl().claim_of(tac, uid)):
                    _acl().release(tac, uid)
            except Exception:  # noqa: BLE001
                pass
        _say(tac, ("end", uid, rec["t0"]), "SV1: %s evade over after %d s (%s), back to its orders%s" % (
            uid, now - rec["t0"], why, ", skirmish stays on" if why == "no enemy closes in" else ""), 0)


def apply(tac, st, groups, foes):
    """Tactician.step, field battles, after every group writer: skirmish list and evade groups. Never raises."""
    if not SV1_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as ex:  # noqa: BLE001
        mem = _mem(tac)
        if not mem["err"]:
            mem["err"] = True
            try:
                tac.log("SV1: error %s: %s, groups unchanged this tick" % (type(ex).__name__, ex))
            except Exception:  # noqa: BLE001
                pass
    if MCC.MC1_ON:   # MC1 (owner 21.11.): forward missile cavalry only with cavalry cover, after SV1's evades
        try:
            MCC.apply(tac, st, groups, foes)
        except Exception:  # noqa: BLE001
            pass


def _apply(tac, st, groups, foes):
    mem, now = _mem(tac), st.get("tick") or 0
    skirm = st["sv1_skirm"] = set()
    if IN.SV2_ON:
        st["sv2_contact"] = set()   # SV2: riders in a contact task, SK1 turns their skirmish mode off at once
    if st.get("phase") == "deploy":
        for uid in list(mem["ev"]):
            _end(tac, mem, uid, "deployment", now)
        return
    gof = {uid: g for g in groups for uid in g.get("units") or []}
    own = {u["id"]: u for u in tac.own(st)}
    for uid in [k for k in mem["ev"] if k not in own]:
        _end(tac, mem, uid, "routing or gone", now)
    for uid, u in own.items():
        g = gof.get(uid)
        why = not_rider(tac, st, u, g)
        if why is None:   # SV2: any contact task (and its hammer abort), else SV1's ordered charge
            why = IN.contact(tac, st, u, g, foes, now, mem) if IN.SV2_ON else (
                "ordered charge" if ordered_charge(tac, u, g) else None)
            if why == "ammunition spent" and SV1C_ON and uid in mem["ev"]:
                why = None   # SV1c: the evade that runs goes on (the contact task text only says "no ammunition")
            if why is not None:
                mem["charge"][uid] = now
        if why is not None:
            _end(tac, mem, uid, why, now)
            continue
        if now - mem["charge"].get(uid, -9999) >= SV1_SKIRM_S:
            skirm.add(uid)
        if MD.MD1_ON:
            MD.judge(tac, st, u, foes, now)   # MD1: its missile duel, judged by losses relative to the men at the start
        if own_retreat(g):
            _end(tac, mem, uid, "own retreat %s" % g.get("name"), now)
            continue
        rec = mem["ev"].get(uid)
        t = threat(tac, u, foes, now, keep=rec is not None)
        if IN.SV2_ON:   # fix 19.11.: enemy cavalry within reach needs no closing rate (4th field: evade in fire too)
            t = IN.ring(tac, st, u, foes, now, rec is not None, t)
            t = EO.hold(tac, st, u, t, foes, now)   # S6: no evade when the rider's side beats it by 1.5
        t = TV.early(tac, st, u, foes, now, rec, t)   # SV3: closing melee foot within keep range + turn margin
        t = G4.early_cav(tac, st, u, foes, now, rec, t, g)   # GEN4 F5: a faster rider within 120 m
        if t is None and MD.MD1_ON:
            t = MD.threat(tac, st, u, foes, now, rec is not None)   # MD1: out of the range of a lost duel's shooters
        if t is not None and rec is None and t[2] != "in melee contact" and len(t) < 4 and not SV1_EVADE_IN_FIRE \
                and SK.missile_job(u, g, dict(st, pj2_db=getattr(tac, "db", None))):
            t = None   # owner A: SK1's fire attack runs (no move order), the game's skirmish mode dodges by itself
        if (t is not None or rec is not None) and _arb_held(tac, uid, now):   # ARB1e: exit or emergency claim
            _end(tac, mem, uid, "taken by a higher claim", now)
            continue
        if t is None:
            if rec is None:
                TV.hold(tac, st, groups, u, g, foes, now)   # SV3b: no fire attack into the radius of the foot it evaded
                continue
            if rec["quiet"] is None:
                rec["quiet"] = now
            if IN.SV2_ON and rec.get("kind") == "abort":
                if IN.abort_over(tac, st, u, rec, now):   # SV2 C2: the enemy rider is gone, hammer re-try
                    _end(tac, mem, uid, "hammer re-try", now)
                    continue
            elif now - rec["t0"] >= SV1_MIN_S and now - rec["quiet"] >= SV1_CALM_S:
                _end(tac, mem, uid, "no enemy closes in", now)
                TV.hold(tac, st, groups, u, g, foes, now)   # SV3b
                continue
            e = (st.get("by_id") or {}).get(rec["e"]) or {"id": rec["e"], "x": rec["to"][0], "z": rec["to"][1]}
        else:
            e = t[0]
            to, where = evade_point(tac, st, u, e, foes, g)
            if rec is None:
                rec = mem["ev"][uid] = {"t0": now, "e": e["id"], "to": to, "where": where, "quiet": None, "kick": now}
                tac.log("SV1: %s evades %s (%.0f m, %s): runs to (%.0f, %.0f) %s, skirmish on, no other order" % (
                    uid, e["id"], t[1], t[2], to[0], to[1], where))
            elif _d(to, rec["to"]) > SV1_REAIM_M and not (IN.SV2_ON and IN.fixed(rec)):
                rec["to"], rec["where"] = to, where
            elif IN.SV2_ON:
                IN.resprint(tac, st, u, rec, e, t[1])   # S4: no stand-still while the enemy still closes in
            rec["quiet"], rec["e"] = None, e["id"]
            touching = t[2] == "in melee contact"
            if touching and now - rec["kick"] >= SV1_REPEAT_S:
                kick = getattr(tac, "kick", None)
                if kick is not None:
                    kick.add(uid)   # the game stops a rider attacked in melee: the same move goes out again
                rec["kick"] = now
        _arb_mark(tac, uid, rec, now)   # ARB1e: the evade claim
        if IN.SV2_ON:   # SV2: an abort rides round the own line first (leg 1), group "Escape SV2"
            ab = rec.get("kind") == "abort"
            _put(groups, uid, _group(uid, IN.legs(tac, st, u, rec, e, foes), _p(e),
                                     IN.GROUP_PREFIX if ab else GROUP_PREFIX))
            TV.turn(tac, st, groups[-1], u, e, foes)   # SV3: turn away from the threat first (side leg)
            tac.notes[uid] = IN.note(rec)
            continue
        _put(groups, uid, _group(uid, rec["to"], _p(e)))
        TV.turn(tac, st, groups[-1], u, e, foes)   # SV3
        tac.notes[uid] = "SV1: evades %s, %s" % (rec["e"], rec["where"])
