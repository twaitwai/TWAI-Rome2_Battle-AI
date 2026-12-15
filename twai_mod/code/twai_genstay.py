"""twai_genstay.py - GW1 (owner 21.11.): the general leaves the field only in a lost battle or on Claude's explicit
withdraw directive, never because of a short step back.

Bug (owner 21.11., fixed earlier in his older workplace repo, that code is not here): after a small retreat of about 70 m the own general
got the bridge's withdraw and left the battlefield in a battle that was not lost. Path (reproduced, test_twai_gw1.py):
the RW1 safety net (twai_retreat.directives, is_retreat) turned Claude's move directive for the general into a withdraw
when its target lay RW_AWAY_M (60 m) or more farther from the nearest enemy while the verdict was "critical". Log:
"Withdraw: A1.1 leaves the battlefield (Claude: move 70 m farther from the enemy, battle critical, white flag)".
Critical is not lost: twai_verdict holds "lost" back as "critical" (HL1, GU1) and Claude decides there.

Rules with GW1_ON, field profile only (no siege, no hold profile), battle not lost:
  A. A move directive of Claude for the general that RW1 would call a retreat stays a move while its target lies within
     GW1_NEAR_M (None = the tactician's GENERAL_ALONE_M, 250 m) of an own fighting unit: he steps back and stays in the
     battle. A target beyond it (he would be alone, off to the map edge) is a retreat as before (RW1 withdraw).
  B. (GW1_ALONE, default False: Z13z7 is an owner rule, test z13z7 6e) the Z13z7 rule "general alone and an enemy
     catches him" does not take him off the field; the usual reflexes run (escape, evade, back behind the line).
  C. GW2 (owner 22.11., karte general.9, switch GW2_ON): "the general may withdraw when there is no prospect to save
     him, but really only then". The Z13z7 "alone" withdraw in a field battle not lost happens only when every rescue
     is ruled out, checked in this order: (a) own foot he reaches before the chaser (GE1 point, GE3 time loss,
     GE1_SAFE_S margin); (b) a GE5 / GE3 rescue: free spears (GE3 spear pick) or a meeting with own cavalry that is at
     the meeting point before the chaser; (c) any own unit (not the general) that reaches the chaser before the chaser
     reaches him; (d) GE2's counter-charge forecast with its helpers (cavalry first, FC_WINDOW_S) at least
     GW2_HOPELESS_R. One way: no withdraw; (a) to (c) are ordered as a GW2 job (see "GW2 orders" below), (d) stays
     GE2's counter-charge. None: he leaves with the line
     "GW2 WARNING: ...". "Alone" means no own unit within GENERAL_ALONE_M, so (a) and (b) look farther
     (GW2_REACH_M None = no distance cap; the timing decides). GW2 runs after B and after GE2's own check (a faster
     rider closing or a GE2 job: GE2 decides, no withdraw as before). GW2_ON False: B (GW1_ALONE) as before.
Lost = tac.hopeless, verdict lost (flag or level), or endgame flight. Unchanged: Claude's withdraw action, a lost
battle (hopeless, verdict lost, GU1 give-up), the endgame flight, every other unit, sieges, the hold profile.
Hooks: twai_retreat.directives (A), twai_genfight.decides (B keeps_alone; C last_resort where decides said False),
twai_genfight.escape and help_groups (C orders: escape, help_groups).
Never raises (an error = the old rule). No import of twai_tactics."""
from twai_unitq import log as _ulog   # P2b T17 M1
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_giveup as GU

GW1_ON = True        # GW1 switch (owner 21.11.); False = RW1 and Z13z7 for the general as before
GW1_ALONE = False    # B: True = Z13z7 "alone" also keeps him in a battle not lost (owner to decide, see Nachtrag_GW1)
GW1_NEAR_M = None    # A: the step back stays a move while its target is this close to an own fighting unit;
                     # None = GENERAL_ALONE_M of the tactician module (250 m, where Z13z7 calls him alone)
GW2_ON = True        # C (owner 22.11., general.9): the Z13z7 "alone" withdraw only as the last resort; False = B as before
GW2_REACH_M = None   # C (a), (b): own foot, spears and cavalry count up to this far from him; None = no cap (timing decides)
GW2_HOPELESS_R = None   # C (d): the counter-charge is hopeless under this forecast ratio; None = twai_genplus.GN1_END_R
                        # (0.7: GE2 ends the general's last resort fight under it, "no advantage any more")
GW2_CATCH_K = 0.95   # C: an enemy catches him at this share of his speed_run or in contact (as Tactician.general_withdraw)


from twai_unitq import dist_pt as _d


def _log_once(tac, key, text):
    said = tac.__dict__.setdefault("_gw1_said", set())
    if key in said:
        return
    said.add(key)
    _ulog(tac, text)   # P2b T17 M1


def lost(tac):
    """True when the battle is lost for the general: hopeless, verdict lost, or the endgame flight."""
    v = getattr(tac, "verdict", None)
    TRIP.check("T03-R3", "verdict.level lost but verdict.lost false", lambda: getattr(v, "level", None) == "lost" and not getattr(v, "lost", False), tac)
    return bool(getattr(tac, "hopeless", False) or getattr(v, "lost", False) or getattr(v, "level", None) == "lost"
                or getattr(tac, "endgame", None) == "flight")


def field(tac):
    """True in a field battle: no siege attack or defence and the GU1 field profile (not settlement, city, naval)."""
    if callable(getattr(tac, "siege_def", None)) and (tac.siege_def() or tac.siege_att()):
        return False
    return GU.profile(tac)["kind"] == "field" and not GU.hold_profile(tac)


def applies(tac, u):
    """GW1 keeps this unit in the battle: switch on, it is the general, field battle, battle not lost."""
    return bool(GW1_ON and tac.is_general(u) and field(tac) and not lost(tac))


def near_m(tac):
    if GW1_NEAR_M is not None:
        return GW1_NEAR_M
    return getattr(sys.modules.get(type(tac).__module__), "GENERAL_ALONE_M", 250.0)


def keeps_move(tac, u, d, own, foes):
    """Hook A (twai_retreat.directives, retreat branch): True = Claude's move for the general stays a move."""
    try:
        if not applies(tac, u):
            return False
        to = (float(d["x"]), float(d["z"]))
        wd = getattr(tac, "withdrawn", None) or ()
        mates = [a for a in own if a["id"] != u["id"] and a["id"] not in wd and (a.get("men") or 0) > 0
                 and not TRIP.rt(a, "T01-245", "twai_genstay.keeps_move")]
        if not mates:
            return False
        m = min(mates, key=lambda a: _d((a["x"], a["z"]), to))
        dm = _d((m["x"], m["z"]), to)
        if dm > near_m(tac):
            return False
        v = getattr(getattr(tac, "verdict", None), "level", None)
        back = min((_d(to, (e["x"], e["z"])) for e in foes), default=0.0) - min(
            (_d((u["x"], u["z"]), (e["x"], e["z"])) for e in foes), default=0.0)
        _log_once(tac, ("A", u["id"], round(to[0]), round(to[1])),
                  "GW1: Claude's move for the general %s to (%.0f, %.0f) leads %.0f m farther from the enemy, battle %s "
                  "but not lost: it stays a move, he steps back and stays in the battle (%s %.0f m from the spot)"
                  % (u["id"], to[0], to[1], back, v or "?", m["id"], dm))
        return True
    except Exception:  # noqa
        return False


def keeps_alone(tac, st, g, rule):
    """Hook B (twai_genfight.decides): True = Z13z7 "alone" does not take the general off the field (GW1_ALONE)."""
    try:
        if not (GW1_ALONE and rule == "alone" and applies(tac, g)):
            return False
        v = getattr(getattr(tac, "verdict", None), "level", None)
        _log_once(tac, ("B", g["id"], st.get("tick", 0) // 30),
                  "GW1: general %s is alone, battle %s but not lost: no withdraw, he stays in the battle"
                  % (g["id"], v or "?"))
        return True
    except Exception:  # noqa
        return False


def last_resort(tac, st, g, foes, rule):
    """Hook C (twai_genfight.decides, where GE2 does not decide and Z13z7 would take him away): True = a way to save
    him exists, he stays (a ride or a helper that GE1, GE2 and GE5 do not take by themselves starts as a GW2 job);
    False = the withdraw goes ahead, with the GW2 WARNING line. GW2_ON off, another rule, a siege or a lost battle:
    False without a line (the old rule). Never raises (an error = the old rule)."""
    try:
        if not (GW2_ON and rule == "alone" and gw2_applies(tac, g)):
            return False
        c, way, why = ways(tac, st, g, foes)
        v = getattr(getattr(tac, "verdict", None), "level", None)
        if way:
            _log_once(tac, ("C", g["id"], way["kind"], st.get("tick", 0) // 30),
                      "GW2: general %s is alone and %s catches him, battle %s but not lost: no withdraw, a way to "
                      "save him: %s" % (g["id"], c["id"] if c else "no enemy", v or "?", way["text"]))
            if c is not None and way["kind"] in ("foot", "spears", "cav", "help"):
                _start(tac, st, g, c, way)
            return True
        _log_once(tac, ("W", g["id"], st.get("tick", 0) // 30),
                  "GW2 WARNING: no way to save the general %s from %s (%s): he leaves the field; the AI failed to "
                  "protect him" % (g["id"], c["id"], why))
        return False
    except Exception:  # noqa
        return False


# ---------------------------------------------------------------- C. GW2: withdraw only as the last resort
def gw2_applies(tac, g):
    """GW2 decides for this unit: switch on, the general, field battle, battle not lost, he is not retreating."""
    return bool(GW2_ON and tac.is_general(g) and field(tac) and not lost(tac)
                and g["id"] not in (getattr(tac, "retreating", None) or {}))


def _mods():   # lazy: twai_genfight imports this module
    import twai_genescape as GE, twai_genguard as GG, twai_genfight as GX, twai_forecast as FC  # noqa: E401
    import twai_noretreat as NR
    return GE, GG, GX, FC, NR


from twai_unitq import dist_xz_float as _ud


def _pt(p):
    return {"x": p[0], "z": p[1]}


def threats(tac, st, g, foes):
    """Z13z7's threats: enemies within GENERAL_WD_THREAT_M in contact with him or at GW2_CATCH_K of his speed_run."""
    GE, NR = _mods()[0], _mods()[4]
    T = GE._T(tac)
    sg = NR.speed(tac, g) or 0.0
    out = []
    for e in foes:
        d = _ud(e, g)
        if not GE._alive(e) or d >= T.GENERAL_WD_THREAT_M:
            continue
        se = NR.speed(tac, e) or 0.0
        if d < T.CONTACT or (se and sg and se >= GW2_CATCH_K * sg) or (se and not sg):
            out.append(e)
    return sorted(out, key=lambda e: _ud(e, g))


def _far(g, a):
    return GW2_REACH_M is not None and _ud(a, g) > GW2_REACH_M


def _foot_way(tac, st, g, c, dangers):
    """(a) The nearest own foot unit whose GE1 point he reaches GE1_SAFE_S before every danger (GE3 time loss)."""
    GE, GG, GX = _mods()[:3]
    off = GG._off(tac)
    cand = []
    for a in tac.own(st):
        if a["id"] == g["id"] or not GE._alive(a) or a["id"] in off or a.get("kind") == "ship" or GE._cav(tac, a) \
                or tac.is_general(a) or tac.db.role_of(a) in ("artillery", "elephant", "chariot") or _far(g, a):
            continue
        d, dc = _ud(g, a), _ud(c, a)
        if dc < d:   # GE1: the chaser stands in his way to it
            ang = abs(math.degrees(math.atan2(a["x"] - g["x"], a["z"] - g["z"])
                                   - math.atan2(c["x"] - g["x"], c["z"] - g["z"]))) % 360.0
            if min(ang, 360.0 - ang) < GE.GE1_THROUGH_DEG:
                continue
        cand.append((d, a))
    for _, a in sorted(cand, key=lambda t: t[0]):
        p = GE._point(tac, a, c, g)
        tt = [GG._times(tac, g, x, p) for x, _ in dangers]
        if all(not t[2] and t[0] + GX.GE1_SAFE_S <= t[1] for t in tt):
            return {"kind": "foot", "uid": a["id"], "p": p, "text": "own foot %s in time (he %.0f s, %s %.0f s)" % (
                a["id"], tt[0][0], c["id"], min(tt[0][1], 999))}
    return None


def _rescue_way(tac, st, g, c, foes, dangers):
    """(b) GE5 / GE3: free spears (GE3 spear pick with GE1_SAFE_S) or the nearest free own cavalry at the meeting
    point no later than the chaser, he not caught on the way."""
    GE, GG, GX, FC, NR = _mods()
    a, p, tt = GG._spear_pick(tac, st, [], foes, g, c, dangers, GX.GE1_SAFE_S, GW2_REACH_M)
    if a is not None:
        return {"kind": "spears", "uid": a["id"], "p": p, "text": "spears %s in time (he %.0f s, %s %.0f s)" % (
            a["id"], tt[0], c["id"], min(tt[1], 999))}
    a = GG._cav_pick(tac, st, [], foes, g, st["tick"])
    if a is None or _far(g, a):
        return None
    p, _how = GG._meet(tac, st, foes, g, a)
    tg = GG._times(tac, g, c, p)
    va = NR.speed(tac, a) or 0.0
    ta = _ud(a, _pt(p)) / va if va else GE.INF
    if GG._caught(tac, g, c, p, dangers) or max(tg[0], ta) > tg[1]:
        return None
    return {"kind": "cav", "uid": a["id"], "p": p, "text": "cavalry %s meets him at (%.0f, %.0f) (he %.0f s, %s %.0f "
            "s, %s %.0f s)" % (a["id"], p[0], p[1], tg[0], a["id"], ta, c["id"], min(tg[1], 999))}


def _helper_way(tac, st, g, c, foes):
    """(c) Any own unit (not the general, not artillery, not in melee with another enemy) at the chaser before the
    chaser reaches him."""
    GE, GG, GX, FC, NR = _mods()
    vc = NR.speed(tac, c) or 0.0
    tc = max(0.0, _ud(c, g) - GE._T(tac).CONTACT) / vc if vc else GE.INF
    off = GG._off(tac)
    best = None
    for m in tac.own(st):
        if m["id"] == g["id"] or tac.is_general(m) or not GE._alive(m) or m["id"] in off or m.get("kind") == "ship" \
                or tac.db.role_of(m) == "artillery" or any(e["id"] != c["id"] for e in NR.touching(m, foes)):
            continue
        t = FC.eta(tac, m, c, foes)
        if t is not None and t <= tc and (best is None or t < best[0]):
            best = (t, m)
    if best is None:
        return None
    return {"kind": "help", "uid": best[1]["id"], "p": None, "text": "%s reaches %s first (%.0f s, %s at him in %.0f "
            "s)" % (best[1]["id"], c["id"], best[0], c["id"], min(tc, 999))}


def hopeless_r():
    if GW2_HOPELESS_R is not None:
        return GW2_HOPELESS_R
    return (sys.modules.get("twai_genplus") or __import__("twai_genplus")).GN1_END_R


def fight_ratio(tac, st, g, c, foes):
    """(d) GE2's counter-charge forecast with the helpers GE2 would call (free own cavalry first, then foot, within
    FC_WINDOW_S, until GE1_SOLO_R), read only: (ratio, helper ids)."""
    GE, GG, GX, FC, NR = _mods()
    own = tac.own(st)
    have = []
    r = GX.ratio(tac, st, g, c, foes, own)
    if r >= GX._solo_r():
        return r, []
    cands = []
    for m in FC._free_own(tac, st, g, foes, own, c):
        if tac.is_general(m) or m.get("kind") == "ship":
            continue
        t = FC.eta(tac, m, c, foes)
        if t is not None and t <= FC.FC_WINDOW_S:
            cands.append((0 if GE._cav(tac, m) else 1, t, m))
    for _, _, m in sorted(cands, key=lambda x: (x[0], x[1])):
        have.append(m)
        r = GX.ratio(tac, st, g, c, foes, own, have)
        if r >= GX._solo_r():
            break
    return r, [m["id"] for m in have]


def ways(tac, st, g, foes):
    """GW2: (chaser or None, way or None, why-not text). A way is a dict (kind foot, spears, cav, help, fight or none;
    uid, p, text): the first in the order (a) foot, (b) spears, then cavalry, (c) helper, (d) counter-charge."""
    ths = threats(tac, st, g, foes)
    if not ths:
        return None, {"kind": "none", "uid": None, "p": None, "text": "no enemy catches him"}, ""
    c = ths[0]
    dangers = [(e, None) for e in ths]
    w = _foot_way(tac, st, g, c, dangers) or _rescue_way(tac, st, g, c, foes, dangers) \
        or _helper_way(tac, st, g, c, foes)
    if w:
        return c, w, ""
    r, hs = fight_ratio(tac, st, g, c, foes)
    if r >= hopeless_r():
        return c, {"kind": "fight", "uid": None, "p": None, "text": "counter-charge on %s not hopeless (ratio %.1f%s, "
                   "at least %.1f)" % (c["id"], r, (" with " + ", ".join(hs)) if hs else " alone", hopeless_r())}, ""
    return c, None, "no foot in time, no spears, no cavalry, no helper in time, counter-charge ratio %.1f" % r


# ---------------------------------------------------------------- C. GW2 orders: the way is taken, not only found
# A ride to foot or spears beyond GE1's reach, a meeting with own cavalry and a helper are not taken by GE1, GE2 or
# GE5 by themselves (they ride only within GENERAL_ALONE_M, and only while the rider closes). GW2 starts them as a job
# in GE1's job slot (tac.ge1["job"], marked "gw2", so decides, GE3, GE4 and the escape claims see a running escape).
# The general: "General GW2 to <uid>" (move at a run to GE1's point behind the foot unit, GE5's spear point or the
# meeting point, re-aimed every tick) or "General GW2 holds" (halt) while the helper rides. The units: GE1's help for
# foot and spears ("Guard general GE1 <uid>" once the chaser is within GE1_HELP_M); "Guard general GW2 <uid>" for the
# cavalry (to the meeting point, then the chaser) and the helper (the chaser). Claims: emergency (twai_genescape.arb).
# Ends: chaser routs or gone, GE1_JOB_S, he arrived (GE1_ARRIVE_M), the target unit lost; caught on the way, the
# chaser in contact or closing (help), the cavalry joined (GE3_JOIN_M): the job goes on as GE2's (GE2 decides).
def _start(tac, st, g, c, way):
    """Starts the GW2 job for a way (GE2 on, no other escape job of his)."""
    GE, GG, GX = _mods()[:3]
    if not GX.on(tac, g):
        return
    now = st["tick"]
    m = GE._mem(tac, now)
    if GE.job(tac, now) is not None:
        return
    kind = way["kind"]
    m["job"] = {"gen": g["id"], "chaser": c["id"], "t0": now, "far": None, "seen": now, "ge2": True,
                "contact": False, "solo": None, "foot": way["uid"] if kind in ("foot", "spears") else None,
                "fight": kind in ("cav", "help"), "helpers": [], "gw2": dict(way)}
    tac.gen_esc = None
    p = way.get("p")
    tac.log("GW2: general %s saved by %s%s" % (g["id"], way["text"], (": rides to (%.0f, %.0f)" % (p[0], p[1]))
                                                if p else ": %s attacks %s, he holds" % (way["uid"], c["id"])))


def _end(tac, m, j, why, now, hand=False):
    """Ends the GW2 part. hand=True: the job goes on as GE2's (it decides from this tick), else the job is over."""
    GE = _mods()[0]
    w = j.pop("gw2", None) or {}
    tac.log("GW2: rescue of general %s by %s over (%s)%s" % (j["gen"], w.get("uid"), why,
                                                             ", GE2 decides" if hand else ""))
    if hand:
        if w.get("kind") in ("cav", "help") and w.get("uid") not in j["helpers"]:
            j["helpers"].append(w["uid"])
        return
    m["job"] = None
    GE.arb(tac, j, (), why, now, free=True)
    tac.gen_esc_last = (j["chaser"], now)


def _point(tac, st, foes, g, c, w):
    GE, GG = _mods()[:2]
    a = st["by_id"].get(w["uid"])
    if w["kind"] == "cav":
        return GG._meet(tac, st, foes, g, a)[0]
    return GE._point(tac, a, c, g)


def _why(tac, st, g, c, foes, j, now):
    """(reason, hand over to GE2) or (None, False) while the GW2 part goes on."""
    GE, GG, GX, FC, NR = _mods()
    w = j["gw2"]
    if not GE._alive(c):
        return "%s routs or is gone" % j["chaser"], False
    if now - j["t0"] > GE.GE1_JOB_S:
        return "%d s" % GE.GE1_JOB_S, False
    a = st["by_id"].get(w["uid"])
    if not GE._alive(a):
        return "%s lost" % w["uid"], True
    if NR.touching(g, [c]):
        return "%s in contact" % c["id"], True
    if w["kind"] == "help":
        if NR.touching(a, [c]):
            return "%s caught by %s" % (c["id"], a["id"]), False
        if not GX._helper_ok(tac, st, a["id"], c, foes):
            return "%s fights another enemy" % a["id"], True
        if GX.closing(tac, g, c):
            return "%s closes on him" % c["id"], True
        return None, False
    if w["kind"] == "cav" and min(_ud(c, g), _ud(c, a)) <= GG.GE3_JOIN_M:
        return "%s joined, both against %s" % (a["id"], c["id"]), True
    p = _point(tac, st, foes, g, c, w)
    if w["kind"] != "cav" and _ud(g, _pt(p)) <= GE.GE1_ARRIVE_M:
        return "arrived behind %s" % a["id"], False
    if w["kind"] == "cav" and _ud(g, a) <= 2 * GE._T(tac).CONTACT:
        return "met %s" % a["id"], True
    if GG._caught(tac, g, c, p, [(e, None) for e in threats(tac, st, g, foes)]):
        return "caught on the way", True
    w["p"] = p
    return None, False


def escape(tac, st, g, foes, on_him):
    """Hook at the top of twai_genfight.escape: the general's GW2 group while a GW2 job runs, else None (GE2's tree;
    a GW2 part handed over is a GE2 job from this tick). Never raises (an error = GE2's tree)."""
    try:
        GE = _mods()[0]
        now = st["tick"]
        m = GE._mem(tac, now)
        j = m["job"]
        if j is None or not j.get("gw2"):
            return None
        if now - j["seen"] > SPD.window(tac, 2) or j["gen"] != g["id"] or not gw2_applies(tac, g):   # SPD1
            m["job"] = None
            GE.arb(tac, j, (), "GW2 job stale", now, free=True)
            return None
        c = st["by_id"].get(j["chaser"])
        why, hand = _why(tac, st, g, c, foes, j, now)
        if why:
            _end(tac, m, j, why, now, hand)
            return None
        j["seen"] = now
        tac.gen_esc_last = (c["id"], now)
        w = j["gw2"]
        if w["kind"] == "help":
            tac.notes[g["id"]] = "GW2: holds, %s attacks %s" % (w["uid"], c["id"])
            return {"name": "General GW2 holds", "units": [g["id"]], "task": "halt", "ge1": True}
        p = w["p"]
        tac.notes[g["id"]] = "GW2: rides to %s away from %s" % (w["uid"], c["id"])
        return {"name": "General GW2 to %s" % w["uid"], "units": [g["id"]], "task": "move", "to": [p[0], p[1]],
                "shape": "free", "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True, "ge1": True}
    except Exception:  # noqa
        try:
            (tac.__dict__.get("ge1") or {})["job"] = None
        except Exception:  # noqa
            pass
        return None


def help_groups(tac, st, foes, used, j):
    """Hook at the top of twai_genfight.help_groups: for a GW2 job the cavalry or the helper ("Guard general GW2
    <uid>": the cavalry rides to the meeting point, then attacks the chaser; the helper attacks it); None for
    another job (GE2's helpers). Never raises."""
    try:
        w = j.get("gw2")
        if not w:
            return None
        GE, GG, GX = _mods()[:3]
        c, a = st["by_id"].get(j["chaser"]), st["by_id"].get(w["uid"])
        if not GE._alive(c) or not GE._alive(a) or a["id"] in used or not GX._helper_ok(tac, st, a["id"], c, foes):
            return []
        used.add(a["id"])
        nm = "Guard general GW2 %s" % a["id"]
        if w["kind"] == "cav" and w.get("p") is not None:
            p = w["p"]
            tac.notes[a["id"]] = "GW2: rides to meet the general, against %s" % c["id"]
            return [{"name": nm, "units": [a["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
                     "positions": [{"unit": a["id"], "x": p[0], "z": p[1]}], "run": True}]
        _log_once(tac, ("H", a["id"], c["id"], j["t0"]), "GW2: %s attacks %s, the rider at the general %s" % (
            a["id"], c["id"], j["gen"]))
        tac.notes[a["id"]] = "GW2: attacks %s, the rider at the general" % c["id"]
        return [{"name": nm, "units": [a["id"]], "task": "attack", "target": c["id"], "run": True,
                 "on_target_lost": "halt"}]
    except Exception:  # noqa
        return []
