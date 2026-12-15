"""twai_mcover.py - MS1: missile foot goes ahead to shoot, but never alone (2026-11-11).

Session 20261111_143422 (owner rule: "send missiles ahead to shoot at units, but not alone; my cavalry could run to them
quickly and do damage"): the javelin unit A1.12 stood 92 m in front of the nearest own melee unit and lost 25 of 62 men
to the cavalry in 10 s, then routed; the archers A1.25 (22 men) shot 145 m away from every own foot unit.

cover_groups() runs over the finished groups of a field tick (after all roles, before the rounding of points). For
every missile foot unit it works out the place it will shoot from (where it stands when the target is in range, else
the point at range from the target; for a march its slot). When an enemy threatens that place (free cavalry within
MC_THREAT_CAV_M, melee foot within MC_THREAT_FOOT_M) and no own melee foot stands within MC_COVER_M of it:
  1. an escort goes with it when one is free: a melee foot unit of the reserve or the second line that only holds its
     place, within MC_ESCORT_REACH_M, spears first against cavalry, at most MC_ESCORT_MAX escorts at a time. The escort
     stands MC_ESCORT_FRONT_M from the firing place towards the threat; the missiles wait until it is near;
  2. else the unit stays MC_HOLD_BACK_M behind the nearest own melee foot unit and shoots from there when it can.
The escort is kept until other units cover the firing place. No import of twai_tactics.
ML1 (owner 22.11., twai_escortleash, switch ML1_ON): no line 1 or line 2 escort ahead of the line, the firing place at
most the unit's range ahead of the line before contact, behind the own foot while enemy cavalry is free.
ARB2 (MS1_ARB_ON): an escort and the missile unit are taken only when twai_arbclaim.may_take allows MS1 (class safety
60); a held escort candidate is skipped, a kept escort held by a higher claim is let go, a held missile unit keeps its
job. Each take writes MS1's claim; MS1's claims of units it no longer leads are released at the end of the tick.
"""
import math
import sys

import twai_genpos as GP   # GE4: the general's escort is bound to him while a threat goes for him
import twai_linekeep as LK  # LC2: an escort takes a line 1 unit only near and suited (LK.LC2_ON)
import twai_escortleash as ML  # ML1 (owner 22.11.): escorts stay in the line, missiles at most their range ahead

MC_COVER_M = 70.0          # covered = an own melee foot unit within this of the firing place (the flank place of the
#                            missiles beside the line end is 45 m from the end unit; session 143422: 92 m and 145 m)
MC_THREAT_CAV_M = 400.0    # free enemy cavalry within this of the firing place is a threat
MC_SK2_CAV_ON = True   # SK2 fix 09.12. (owner): the escort follows a skirmisher only while free enemy riders are near it
MC_THREAT_FOOT_M = 90.0    # enemy melee foot within this is one too
MC_ESCORT_REACH_M = 160.0  # an escort is taken from at most this far away
MC_ESCORT_MAX = 2          # escorts at the same time
MC_ESCORT_FRONT_M = 20.0   # the escort stands this far from the firing place towards the threat
MC_HOLD_BACK_M = 20.0      # without cover: this far behind the nearest own melee foot unit
CONTACT_K = 1.4
MISSILE_FOOT = ("missile_inf", "javelin_inf")
NO_COVER_ROLES = ("missile_inf", "javelin_inf", "artillery", "missile_cav", "shock_cav", "melee_cav", "general",
                  "chariot", "elephant")
CAV_ROLES = ("shock_cav", "melee_cav", "missile_cav", "general", "chariot")
ESCORT_PLAN_ROLES = ("reserve", "line2")
MS1_ARB_ON = True          # ARB2 (Plan_ARB.md): MS1 asks twai_arbclaim before it takes an escort or a missile unit and
                           # writes its claim (src MS1, class safety); False = as before
FORT1F_MS1_ON = True       # FORT1f (game test 20261207_114542 battle A): MS1 / ML1 leave FORT1 plan groups alone
#                            (ML1 took fort missiles out of the palisade to stand behind units outside)


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


def firing_place(tac, u, g, st):
    """Where the unit will stand under this group."""
    if g["task"] == "attack":
        t = st["by_id"].get(g.get("target") or "")
        if t is None:
            return _p(u)
        d = tac.db.get(u["type"]) or {}
        rng = (d.get("missile") or {}).get("range") or u.get("range") or 120
        rng = __import__("twai_shieldside").fire_range(st, u, rng)   # MSH1: the half range firing place
        dd = _d(_p(u), _p(t))
        if dd <= rng - 5 or dd < 1.0:
            return _p(u)
        k = (rng - 10.0) / dd
        return (t["x"] + (u["x"] - t["x"]) * k, t["z"] + (u["z"] - t["z"]) * k)
    if g["task"] == "move":
        for p in g.get("positions") or []:
            if p.get("unit") == u["id"]:
                return (p["x"], p["z"])
        if g.get("to") and len(g["units"]) == 1:
            return (g["to"][0], g["to"][1])
    return _p(u)


def _spear_unit(tac, a):
    """Json spear flag; W0.2 (UNK1_SPEAR_ON): a type without unit data counts by its guessed role (spear / pike)."""
    d = tac.db.get(a["type"]) or {}
    if d.get("spear"):
        return True
    try:
        T = sys.modules.get("twai_tactics")
        return bool(T is not None and not d and getattr(T, "UNK1_SPEAR_ON", False)
                    and tac.db.role_of(a) in ("spear_inf", "pike_inf"))
    except Exception:  # noqa
        return False


def _acl():
    return sys.modules.get("twai_arbclaim") or __import__("twai_arbclaim")


def _arb_ok(tac, uid, now, log=False):
    """ARB2: True when MS1 may take uid (twai_arbclaim.may_take as MS1). Switch off or an error: True."""
    if not MS1_ARB_ON:
        return True
    try:
        return bool(_acl().may_take(tac, uid, "MS1", now, log=log))
    except Exception:  # noqa
        return True


def _arb_mark(tac, uid, why, now):
    """ARB2: MS1's claim of uid, rewritten every tick MS1 leads it. Never raises."""
    if MS1_ARB_ON:
        try:
            if _acl().write(tac, uid, "MS1", why, now) is not None:
                tac.__dict__.setdefault("ms1_arb", set()).add(uid)
        except Exception:  # noqa
            pass


def _arb_free(tac, uids):
    """ARB2: drops MS1's own claims of uids; other claims stay. Never raises."""
    try:
        A = _acl()
        for uid in uids:
            if (A.claim_of(tac, uid) or {}).get("src") == "MS1":
                A.release(tac, uid)
    except Exception:  # noqa
        pass


def _vil4b_keeps(g):
    """VIL4b (twai_village.VIL4B_ON): a "VIL1 missiles" group stays VIL1's; MS1 and ML1 skip it. FORT1f
    (FORT1F_MS1_ON): a FORT1 group of the fort plan (VIL4f plan_owned) stays FORT1's too, its missiles stay behind the
    walls (owner 26.11.). Never raises."""
    V = sys.modules.get("twai_village")
    n = str(g.get("name") or "")
    return bool(V is not None and ((getattr(V, "VIL4B_ON", False) and n.startswith("VIL1 missiles "))
                                   or (FORT1F_MS1_ON and n.startswith("FORT1 ") and V.plan_owned(g))))


def _take_out(groups, uid):
    """Removes the unit from its group; an empty group is dropped. Returns the old group."""
    for g in list(groups):
        if uid in g["units"]:
            g["units"] = [x for x in g["units"] if x != uid]
            if g.get("positions"):
                g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
            if not g["units"]:
                groups.remove(g)
            return g
    return None


def cover_groups(tac, st, groups, foes, contact=25.0):
    """Changes groups in place (see module text). Never raises: on an error the groups stay as they were."""
    keep = [dict(g, units=list(g["units"]), positions=[dict(p) for p in g.get("positions") or []]) for g in groups]
    prev = set(tac.__dict__.get("ms1_arb") or ())   # ARB2: MS1's claims of the last tick
    tac.__dict__["ms1_arb"] = set()
    try:
        _cover_groups(tac, st, groups, foes, contact)
    except Exception as e:      # a running battle must not stop because of one rule
        if not tac.__dict__.get("mc_broken"):
            tac.mc_broken = True
            tac.log("Missile cover: error (%s: %s), the missiles keep their orders this tick" % (type(e).__name__, e))
        groups[:] = keep
        prev |= tac.__dict__["ms1_arb"]
        tac.__dict__["ms1_arb"] = set()
    if prev - tac.__dict__["ms1_arb"]:
        _arb_free(tac, prev - tac.__dict__["ms1_arb"])   # ARB2: units MS1 no longer leads lose its claim


def _cover_groups(tac, st, groups, foes, contact):
    if not foes or tac.phase in (None, "deploy", "pursuit"):
        return
    reach = contact * CONTACT_K
    now = st.get("tick")
    own = tac.own(st)
    by_unit = {}
    for g in groups:
        for uid in g["units"]:
            by_unit[uid] = g
    wd = getattr(tac, "withdrawn", ())
    role = tac.db.role_of
    cover = [a for a in own if a.get("kind") not in ("cav", "ship") and role(a) not in NO_COVER_ROLES
             and not tac.is_general(a) and a["id"] not in wd]
    if not cover:
        return
    escorts = tac.__dict__.setdefault("mc_escort", {})     # missile id -> escort id
    told = tac.__dict__.setdefault("mc_told", {})
    fwd, _lat = tac.axes()
    free_cav = [e for e in foes if (role(e) in CAV_ROLES or e.get("kind") == "cav")
                and not any(_d(_p(e), _p(a)) < reach for a in own)]
    foot = [e for e in foes if e.get("kind") != "cav" and role(e) not in NO_COVER_ROLES]

    def say(uid, key, text):
        if told.get(uid) != key:
            told[uid] = key
            tac.log(text)

    for m in list(escorts):
        e = st["by_id"].get(escorts[m])
        u = st["by_id"].get(m)
        if u is None or e is None or not tac.alive(u) or not tac.alive(e) or m in wd or escorts[m] in wd:
            escorts.pop(m, None)
    for u in own:
        uid = u["id"]
        g = by_unit.get(uid)
        if (g is None or u.get("kind") == "cav" or role(u) not in MISSILE_FOOT or uid in wd
                or g["task"] not in ("attack", "move", "halt") or g["task"] == "withdraw"
                or str(g.get("name") or "").startswith("AM1 ")   # AM1: strike missiles shoot at once (ambush.3), line ones hold
                or _vil4b_keeps(g)):   # VIL4b: VIL1 leads its missiles in a village (claim prio 70), ML1 never moves them
            continue
        if u.get("ammo") is not None and u["ammo"] <= 0:
            escorts.pop(uid, None)
            continue                      # no ammunition: other rules lead it
        sp = firing_place(tac, u, g, st)
        cav = [e for e in free_cav if _d(_p(e), sp) < MC_THREAT_CAV_M]
        if ML.ML1_ON:   # ML1: at most the range ahead of the line, behind the foot while enemy cavalry is free
            sp = ML.place(tac, st, groups, by_unit, u, g, sp, __import__("twai_cmdskirm").ml1_cav(tac, st, u, sp, cav), cover)   # CMD7b relax
            if sp is None:
                continue
        if __import__("twai_skirmfoot").holds(tac, uid) and (not MC_SK2_CAV_ON or any(   # SK2 fix: a skirmishing unit's escort
                _d(_p(e), _p(u)) < MC_THREAT_CAV_M for e in free_cav)):   # goes to where it is; owner 09.12.: only while free
            sp = _p(u)                                                    # riders are near, else Z13z7's flank shot is free
        near_foot = [e for e in foot if _d(_p(e), sp) < MC_THREAT_FOOT_M]
        threat = min(cav + near_foot, key=lambda e: _d(_p(e), sp)) if (cav or near_foot) else None
        esc_id = escorts.get(uid)
        others = [a for a in cover if a["id"] != esc_id and a["id"] not in escorts.values()]
        if threat is None or any(_d(_p(a), sp) <= MC_COVER_M for a in others):
            if esc_id:
                escorts.pop(uid, None)
                say(uid, "free", "Missiles %s: covered again, escort %s goes back to its place" % (uid, esc_id))
            else:
                told.pop(uid, None)
            if threat is None:   # MTP1: never out of cover, also without a threat (switch inside)
                __import__("twai_missiletarget").cover(tac, st, groups, by_unit, u, g, sp, cover, foes, reach)
            continue
        # not covered: escort
        esc = st["by_id"].get(esc_id) if esc_id else None
        esc = None if esc is not None and GP.GE4_ON and GP.escort_bound(tac, esc["id"]) else esc   # GE4: bound
        if esc is not None and LK.LC2_ON and not LK.escort_ok(tac, st, esc, sp, threat, MC_ESCORT_FRONT_M):
            esc = escorts.pop(uid, None) and None   # LC2: a far or unsuited line 1 escort is let go, the next is taken
        if esc is not None and ML.ML1_ON and not ML.escort_ok(tac, st, esc, sp, threat, uid):
            esc = escorts.pop(uid, None) and None   # ML1: a line unit never escorts ahead of the line
        if esc is not None and not _arb_ok(tac, esc["id"], now, True):
            esc = escorts.pop(uid, None) and None   # ARB2: a higher claim holds the escort, the next is taken
        if esc is None and len(escorts) < MC_ESCORT_MAX:
            cands = [a for a in cover if a["id"] not in escorts.values() and tac.roles.get(a["id"]) in ESCORT_PLAN_ROLES
                     and by_unit.get(a["id"]) is not None and by_unit[a["id"]]["task"] == "move"
                     and _d(_p(a), _p(u)) <= MC_ESCORT_REACH_M and not any(_d(_p(a), _p(e)) < reach for e in foes)
                     and not (GP.GE4_ON and GP.escort_bound(tac, a["id"]))   # GE4: not the general's bound escort
                     and (not LK.LC2_ON or LK.escort_ok(tac, st, a, sp, threat, MC_ESCORT_FRONT_M))   # LC2: near
                     and (not ML.ML1_ON or ML.escort_ok(tac, st, a, sp, threat, uid))   # ML1: line units stay
                     and _arb_ok(tac, a["id"], now)]   # ARB2: not held by another module
            if cands:
                spear_first = bool(cav)
                esc = min(cands, key=lambda a: (0 if (spear_first and _spear_unit(tac, a)) else 1,
                                                _d(_p(a), _p(u))))
                escorts[uid] = esc["id"]
                say(uid, "esc" + esc["id"], "Missiles %s: no own melee unit within %d m of its firing place (%s %s %.0f m "
                    "from it): %s goes with it as escort" % (uid, MC_COVER_M, "cavalry" if threat in cav else "foot",
                                                               threat["id"], _d(_p(threat), sp), esc["id"]))
        if esc is not None:
            dn = _d(_p(threat), sp)
            k = MC_ESCORT_FRONT_M / dn if dn > 1.0 else 0.0
            ep = (sp[0] + (threat["x"] - sp[0]) * k, sp[1] + (threat["z"] - sp[1]) * k)
            _take_out(groups, esc["id"])
            ng = {"name": "Escort of %s" % uid, "units": [esc["id"]], "task": "move", "to": [ep[0], ep[1]],
                  "shape": "free", "positions": [{"unit": esc["id"], "x": ep[0], "z": ep[1]}],
                  "face": [threat["x"], threat["z"]], "run": True, "engage_within_m": 40}
            groups.append(ng)
            by_unit[esc["id"]] = ng
            _arb_mark(tac, esc["id"], "MS1 escort of %s" % uid, now)   # ARB2
            __import__("twai_ladder").note(tac, esc["id"], "MS1", "escort", now)   # LAD1: plan-time R row (record only)
            tac.notes[esc["id"]] = "Escort: covers the missiles %s against %s" % (uid, threat["id"])
            if _d(_p(esc), sp) <= MC_COVER_M or _d(_p(esc), _p(u)) <= MC_COVER_M * 0.5:
                continue                  # the escort is there: the missiles go and shoot
            if any(_d(_p(a), _p(u)) <= MC_COVER_M for a in cover):
                if not _arb_ok(tac, uid, now, True):
                    continue   # ARB2: a higher claim holds the missiles, they keep their job
                _take_out(groups, uid)
                ng = {"name": "Missiles wait %s" % uid, "units": [uid], "task": "halt"}
                groups.append(ng)
                by_unit[uid] = ng
                _arb_mark(tac, uid, "MS1 waits for %s" % esc["id"], now)   # ARB2
                __import__("twai_ladder").note(tac, uid, "MS1", "wait", now)   # LAD1: plan-time R row (record only)
                tac.notes[uid] = "waits for its escort %s" % esc["id"]
                continue
        # no escort (or it is still far and the unit stands in the open): behind the nearest own melee foot
        if not _arb_ok(tac, uid, now, True):
            continue   # ARB2: a higher claim holds the missiles, they keep their job
        c = min(others or cover, key=lambda a: _d(_p(a), _p(u)))
        hp = (c["x"] - fwd[0] * MC_HOLD_BACK_M, c["z"] - fwd[1] * MC_HOLD_BACK_M)
        _take_out(groups, uid)
        ng = {"name": "Missiles covered %s" % uid, "units": [uid], "task": "move", "to": [hp[0], hp[1]],
              "shape": "free", "positions": [{"unit": uid, "x": hp[0], "z": hp[1]}],
              "face": [threat["x"], threat["z"]], "run": True}
        groups.append(ng)
        by_unit[uid] = ng
        _arb_mark(tac, uid, "MS1 covered behind %s" % c["id"], now)   # ARB2
        __import__("twai_ladder").note(tac, uid, "MS1", "cover", now)   # LAD1: plan-time R row (record only)
        tac.notes[uid] = "no cover in front: stays behind %s (%s %s threatens the firing place)" % (
            c["id"], "cavalry" if threat in cav else "foot", threat["id"])
        if esc is None:
            say(uid, "back" + c["id"], "Missiles %s: no own melee unit within %d m of its firing place (%s %s %.0f m from "
                "it) and no escort free: stays behind %s" % (uid, MC_COVER_M, "cavalry" if threat in cav else "foot",
                                                             threat["id"], _d(_p(threat), sp), c["id"]))
