"""twai_genfight.py: GE2 (owner 18.11., after GE1): the general threatened by an enemy rider as fast as he or faster
fights and pulls in help rather than show his back (a faster rider catches him and hits his rear). Switch GE2_ON (needs
GE1_ON). Field battles only (twai_genescape.on). Decision tree:
1. Battle lost (tac.hopeless, verdict lost, he is withdrawn or retreating, endgame flight): nothing here, GE1 and the
   withdraw rules as before.
2. Slower riders and foot: the old Z13z10 legs (GE1 field values).
3. Rider as fast or faster, closing on him (free, within GENERAL_WD_THREAT_M, running towards him) or in contact:
   a. not in contact and an own foot unit (GE1's choice, spears first) is reachable: his time to the point behind it
      plus GE1_SAFE_S is at most the time the chaser needs to catch him on that way: he rides there (GE1 ride, GE1 help).
   b. else he counter-charges the chaser (attack at a run). Forecast of him ALONE against the chaser and the enemies
      round it or arriving within FC_WINDOW_S: ratio >= GE1_SOLO_R (FC_ALONE_R): alone, no helper. Else helpers at once:
      free own cavalry first, then free foot, each arriving within FC_WINDOW_S (twai_forecast._free_own: never a unit
      in its own melee), until the ratio with them reaches GE1_SOLO_R. They go out in GE1's help hook.
   c. in contact: he stays in the melee (attack, no move a DG1 repeat could take up) until the chaser routs, leaves or
      is gone. A fight never turns back into a ride; a ride turns into a fight only when he would be caught on the way.
4. Worn general (twai_genescape.worn): attacked, he defends as in 3. A strike of his own only as a last resort
   (last_resort, hook in twai_genescape.general_group) when all hold: verdict critical or balance <= GE1_LAST_BAL; no
   other free own unit reaches the target within FC_WINDOW_S; forecast with the units on the target >= GE1_LAST_R and
   escape ok; men >= GE1_LAST_MEN of start and H1 level <= GE1_LAST_LEVEL; the target is an enemy in the flank or rear
   of an own unit in melee, or the enemy general.
ARB1c (GE2_ARB_ON): the units a GE2 job holds get emergency claims through twai_genescape.arb (src GE2), released
when the job ends; the last resort strike writes and releases the general's claim here.
Hooks only in twai_genescape (_escape, help_groups, general_group). Never raises (the caller catches). Lazy imports."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_genescape as GE
import twai_genstay as GW   # GW1 (GW1_ALONE), GW2 (general.9, last resort): the Z13z7 "alone" rule (decides)

GE2_ON = True            # GE2 (owner 18.11.): fight and call help instead of running from a faster rider
GE1_SAFE_S = 5.0         # 3a: he must reach the point behind the foot unit this many seconds before the chaser catches him
GE1_SOLO_R = None        # 3b: alone at this forecast ratio; None = twai_forecast.FC_ALONE_R (GN1's "alone: clear win", 2.0)
GE1_LAST_BAL = 40.0      # 4 (1): own balance (verdict, percent) at or below this, or verdict critical
GE1_LAST_R = 1.5         # 4 (3): forecast ratio with the units on the target
GE1_LAST_MEN = 0.3       # 4 (4): men share of his start at least this ...
GE1_LAST_LEVEL = 4       # ... and H1 level at most this
GE2_CLOSE_K = 0.5        # 3: a rider closes on him when it runs at this share of its speed_run towards him ...
GE2_CONE_DEG = 45.0      # ... within this angle of the bearing to him (as Tactician.approaching) ...
GE2_SPAN_S = 3           # ... measured over this many seconds (Tactician.motion)
GE2_STEP_M = 5.0         # 3a: the way to the foot unit is checked every this many metres
GE2_ARB_ON = True        # ARB1c: GE2 jobs write emergency claims (twai_genescape.arb, src GE2), last resort too
GE2_STICK_ON = True      # GE2 fix 15.12.: a new job keeps the chaser of the last one (target hysteresis, see _pick)
GE2_STICK_X = 1.2        # ... unless the nearest chaser is this much closer (owner 15.12.: switch only at 1.2 x better,
                         # as twai_arb5rider.ARB5R_SWITCH_X); the keep time is ARB5's hold time (twai_commit.hold_for "F")
INF = 1e9


from twai_unitq import dist_xz as _d


def _m():   # lazy: twai_forecast imports twai_genescape at call time, twai_noretreat imports twai_tactics
    import twai_forecast as FC, twai_noretreat as NR, twai_genstrike as GS  # noqa: E401
    return FC, NR, GS


def lost(tac, g):
    """Rule 1: the battle is lost for him (then the withdraw rules and GE1 as before)."""
    v = getattr(tac, "verdict", None)
    r = bool(getattr(tac, "hopeless", False) or getattr(v, "lost", False) or getattr(tac, "endgame", None) == "flight"
             or g["id"] in (getattr(tac, "withdrawn", None) or ()) or g["id"] in (getattr(tac, "retreating", None) or {}))
    TRIP.check("T03-R5", "genfight.lost differs from genstay.lost or the unit terms", lambda: bool(
        __import__("twai_genstay").lost(tac) or g["id"] in (getattr(tac, "withdrawn", None) or ())
        or g["id"] in (getattr(tac, "retreating", None) or {})) != r, tac)
    return r


def on(tac, g):
    return GE2_ON and GE.on(tac) and not lost(tac, g)


def _solo_r():
    return GE1_SOLO_R if GE1_SOLO_R is not None else _m()[0].FC_ALONE_R


# ---------------------------------------------------------------- 3. threat, reach, forecast, helpers
def closing(tac, g, e):
    """Rider e runs towards the general (GE2_CLOSE_K of its speed_run, within GE2_CONE_DEG); no history: False."""
    mv = tac.motion(e["id"], GE2_SPAN_S) if hasattr(tac, "motion") else None
    ve = _m()[1].speed(tac, e) or 0.0
    if mv is None or not ve or mv[0] < GE2_CLOSE_K * ve:
        return False
    b = math.degrees(math.atan2(g["x"] - e["x"], g["z"] - e["z"])) % 360.0
    return abs((mv[1] - b + 180.0) % 360.0 - 180.0) <= GE2_CONE_DEG


def threats(tac, st, g, foes):
    """Free enemy riders as fast as he or faster, within GENERAL_WD_THREAT_M, closing on him (H5 strike target out)."""
    T = GE._T(tac)
    skip = (getattr(tac, "gen_strike", None) or (None,))[0]
    others = [a for a in tac.own(st) if a["id"] != g["id"] and not TRIP.rt(a, "T01-212", "twai_genfight.threats")]
    return [e for e in foes if GE._alive(e) and e["id"] != skip and _d(e, g) <= T.GENERAL_WD_THREAT_M
            and GE.catches(tac, g, e) and not tac.contacts(e, others) and closing(tac, g, e)]


def decides(tac, st, g, foes, rule):
    """Tactics hook (Z13z7 general_withdraw, endgame mode): True when GE2's tree decides for him this tick (battle not
    lost, a rider as fast as he or faster on him or closing, or a GE2 job running), so that rule does not take him away
    (owner: never the back to a faster rider unless the battle is lost). Logs once per rule and chaser."""
    try:
        if GW.keeps_alone(tac, st, g, rule):   # GW1 (GW1_ALONE, default off): alone, battle not lost: he stays
            return True
        if not on(tac, g):
            return GW.last_resort(tac, st, g, foes, rule)   # GW2: a way to save him, else the WARNING
        j = GE.job(tac, st["tick"])
        c = st["by_id"].get(j["chaser"]) if j is not None and j.get("ge2") and j["gen"] == g["id"] else None
        c = c or next(iter(sorted([e for e in foes if GE._alive(e) and _d(e, g) < GE._T(tac).GENERAL_ESC_CONTACT_M
                                   and GE.catches(tac, g, e)] or threats(tac, st, g, foes), key=lambda e: _d(e, g))),
                      None)
        if c is None:
            return GW.last_resort(tac, st, g, foes, rule)   # GW2 (general.9): withdraw only as the last resort
        said = GE._mem(tac, st["tick"])["said"]
        if said.get((rule, g["id"])) != c["id"]:
            said[(rule, g["id"])] = c["id"]
            tac.log("GE1: %s does not leave (%s): %s as fast or faster comes at him, battle not lost: GE2 decides"
                    % (g["id"], rule, c["id"]))
        return True
    except Exception as ex:  # noqa
        GE._err(tac, ex)
        return False


def times(tac, g, c, p):
    """3a: (his time to p, the time the chaser catches him on that way or, if never, reaches p, caught on the way),
    speed_run of both."""
    NR = _m()[1]
    vg, vc = NR.speed(tac, g) or 0.0, NR.speed(tac, c) or 0.0
    if not vg:
        return INF, 0.0, True
    cont = GE._T(tac).CONTACT
    q0 = (g["x"], g["z"])
    L = math.hypot(p[0] - q0[0], p[1] - q0[1])
    n = max(1, int(L / GE2_STEP_M))
    for k in range(1, n + 1):
        q = (q0[0] + (p[0] - q0[0]) * k / n, q0[1] + (p[1] - q0[1]) * k / n)
        tg = L * k / n / vg
        tc = max(0.0, math.hypot(q[0] - c["x"], q[1] - c["z"]) - cont) / vc if vc else INF
        if tc <= tg:
            return L / vg, tg, True        # caught on the way
    return L / vg, (max(0.0, math.hypot(p[0] - c["x"], p[1] - c["z"]) - cont) / vc if vc else INF), False


def reach(tac, st, g, c, keep=None):
    """3a: (foot unit, point, his time, catch time) of the first reachable GE1 candidate (the one he rides to first,
    then cost order); not reachable: (None, None, times of the cheapest candidate or None). The unit he already rides
    to stays reachable unless he would be caught on the way (at the point the margin to the chaser shrinks anyway)."""
    first = None
    for a, _ in sorted(GE._foot(tac, st, g, c), key=lambda t: (t[0]["id"] != keep, t[1])):
        p = GE._point(tac, a, c, g)
        ta, tb, caught = times(tac, g, c, p)
        if ta + GE1_SAFE_S <= tb or (a["id"] == keep and not caught):
            return a, p, ta, tb
        first = first or (ta, tb)
    return None, None, (first[0] if first else None), (first[1] if first else None)


def _enemy_side(tac, st, c, foes, own):
    FC, NR, _ = _m()
    live = [m for m in own if not TRIP.rt(m, "T01-213", "twai_genfight._enemy_side")]
    fighting = [f for f in foes if not f.get("routing")]
    near = [f for f in fighting if f["id"] != c["id"] and _d(f, c) <= FC.FC_HELP_M]   # as twai_forecast._decide
    hel = {f["id"] for f in near} | {c["id"]}
    come = [f for f in fighting if f["id"] not in hel and not NR.touching(f, own)
            and (FC.eta(tac, f, c, live) or INF) <= FC.FC_WINDOW_S]
    return [c] + near + come


def ratio(tac, st, g, c, foes, own, mates=()):
    """Forecast power of him (and mates) against the chaser, the enemies round it and those arriving in the window."""
    FC = _m()[0]
    enemy = FC._enemy(tac, st, g, c, _enemy_side(tac, st, c, foes, own), own)
    return FC.power(tac, [g] + list(mates)) / max(1e-6, enemy)


def _helper_ok(tac, st, uid, c, foes):
    NR = _m()[1]
    a = st["by_id"].get(uid)
    return GE._alive(a) and not any(e["id"] != c["id"] for e in NR.touching(a, foes))   # never out of its own melee


def _helpers(tac, st, g, c, foes, own, j, now):
    """3b: keep the called helpers, call more (cavalry first, then foot, within the window) until GE1_SOLO_R."""
    FC = _m()[0]
    j["helpers"] = [h for h in j["helpers"] if _helper_ok(tac, st, h, c, foes)]
    have = [st["by_id"][h] for h in j["helpers"]]
    r = ratio(tac, st, g, c, foes, own, have)
    if r >= _solo_r():
        return r
    cands = []
    for m in FC._free_own(tac, st, g, foes, own, c):
        if m["id"] in j["helpers"] or tac.is_general(m) or m.get("kind") == "ship":
            continue
        t = FC.eta(tac, m, c, foes)
        if t is not None and t <= FC.FC_WINDOW_S:
            cands.append((0 if GE._cav(tac, m) else 1, t, m))
    for _, t, m in sorted(cands, key=lambda x: (x[0], x[1])):
        j["helpers"].append(m["id"])
        have.append(m)
        r = ratio(tac, st, g, c, foes, own, have)
        tac.log("GE1: calls %s to the fight (%s vs %s, %.0f s, ratio %.1f)" % (m["id"], g["id"], c["id"], t, r))
        if r >= _solo_r():
            break
    return r


def _fight(tac, st, g, c, foes, j, now):
    own = tac.own(st)
    if not j["helpers"]:
        r = ratio(tac, st, g, c, foes, own)
        if r >= _solo_r():
            if j.get("solo") is not True:
                tac.log("GE1: duel %s vs %s alone (ratio %.1f)" % (g["id"], c["id"], r))
            j["solo"] = True
        else:
            j["solo"] = False
            _helpers(tac, st, g, c, foes, own, j, now)
    else:
        _helpers(tac, st, g, c, foes, own, j, now)
    if not j["contact"] and not j["helpers"]:   # GE5 (owner 21.11.): a rescue (spears, else cavalry) before a lonely charge
        grp = __import__("twai_genrescue2").group(tac, st, g, c, foes, j, now)
        if grp is not None:
            return grp
    what = "stays in melee with" if j["contact"] else "counter-charges"
    tac.notes[g["id"]] = "GE2: %s %s%s" % (what, c["id"], (" (helpers %s)" % ", ".join(j["helpers"])) if j["helpers"]
                                           else " (alone)")
    return {"name": "General GE2 %s" % ("stays in melee" if j["contact"] else "counter-charge"), "units": [g["id"]],
            "task": "attack", "target": c["id"], "run": True, "on_target_lost": "halt", "cycle": False, "ge1": True}


def _pick(tac, g, cs, m, now):
    """GE2 fix 15.12. (session 20261215_083702: A2.1 went E1.32, E1.33, E1.32, E1.33, E1.1, E1.39, E1.1 within 29 s, a new
    job each second picked the nearest of several riders at 10 to 15 m and the order flipped): the chaser of the last
    pick stays the target for the hold time unless it is gone or routing (not in cs any more) or the nearest chaser is
    GE2_STICK_X closer. m["stick"] = {id, t0, seen} (the GE1 memory, new per battle). Never raises."""
    c = min(cs, key=lambda e: _d(e, g))
    if not GE2_STICK_ON:
        return c
    try:
        hold = __import__("twai_commit").hold_for("F")
        s = m.get("stick")
        if s is not None and now - s["seen"] > hold:
            s = None
        if s is not None and s["id"] != c["id"]:
            old = next((e for e in cs if e["id"] == s["id"]), None)
            if old is not None and now - s["t0"] < hold and _d(c, g) * GE2_STICK_X > _d(old, g):
                c = old
        if s is None or s["id"] != c["id"]:
            m["stick"] = {"id": c["id"], "t0": now, "seen": now}
        else:
            s["seen"] = now
    except Exception:  # noqa: BLE001
        return min(cs, key=lambda e: _d(e, g))
    return c


def escape(tac, st, g, foes, on_him, committed):
    """Hook at the top of twai_genescape._escape (GE2 on, battle not lost): the GE2 group, or None (Z13z10 legs)."""
    grp = GW.escape(tac, st, g, foes, on_him)   # GW2: a ride or a helper that saves the lone general (general.9)
    if grp is not None:
        return grp
    NR = _m()[1]
    now = st["tick"]
    m = GE._mem(tac, now)
    j = m["job"]
    if j is not None and (now - j["seen"] > SPD.window(tac, 2) or j["gen"] != g["id"] or not j.get("ge2")):   # SPD1
        m["job"] = j = None                   # another rule had him (or a GE1 job): a new start is needed
    if j is not None:
        why = GE._keep(tac, st, g, j, now, closing)
        if why:
            GE._end(tac, m, j, why, now)
            j = None
    if j is None:
        cs = [e for e in on_him if GE._alive(e) and GE.catches(tac, g, e)]
        cs = cs or threats(tac, st, g, foes)
        if not cs:
            return None
        c = _pick(tac, g, cs, m, now)   # GE2 fix 15.12.: the last chaser stays for the hold time
        j = m["job"] = {"gen": g["id"], "chaser": c["id"], "t0": now, "far": None, "foot": None, "fight": False,
                        "seen": now, "ge2": True, "contact": False, "helpers": [], "solo": None}
        tac.gen_esc = None
        if committed:
            tac.gen_strike, tac.gen_hold, tac.gen_cool = None, None, now + 8   # another enemy on him: strike over
    j["seen"] = now
    c = st["by_id"][j["chaser"]]
    tac.gen_esc_last = (c["id"], now)
    if not j["fight"]:
        if NR.touching(g, [c]):               # 3c: in the melee he stays (no back turned)
            j["fight"], j["contact"], j["foot"] = True, True, None
            tac.log("GE1: %s stays in melee with %s (chaser faster)" % (g["id"], c["id"]))
        else:
            a, p, ta, tb = reach(tac, st, g, c, j["foot"])
            if a is None:                     # 3b: no foot in time: counter-charge
                j["fight"], j["foot"] = True, None
                if __import__("twai_genrescue2").group(tac, st, g, c, foes, j, now) is None:   # GE5: no rescue
                    tac.log("GE1: %s counter-charges %s (chaser faster, %s)" % (g["id"], c["id"], (
                        "foot not reachable in time: %.0f vs %.0f s" % (ta + GE1_SAFE_S, tb)) if ta is not None
                        else "no own foot within %.0f m" % GE._T(tac).GENERAL_ALONE_M))
            else:                             # 3a: behind the foot unit (GE1's ride; GE1's help hook sends the unit)
                if a["id"] != j["foot"]:
                    tac.log("GE1: general %s rides from %s (as fast as he or faster) to own foot %s, %.0f m (%.0f s, "
                            "caught after %.0f s)" % (g["id"], c["id"], a["id"], _d(g, a), ta, min(tb, 999)))
                j["foot"] = a["id"]
                tac.notes[g["id"]] = "GE2: rides behind %s away from %s" % (a["id"], c["id"])
                return {"name": "General escapes GE1", "units": [g["id"]], "task": "move", "to": list(p),
                        "shape": "free", "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True, "ge1": True}
    return _fight(tac, st, g, c, foes, j, now)


def help_groups(tac, st, foes, used, j):
    """Hook in twai_genescape.help_groups for a GE2 fight job: the called helpers attack the chaser (not used units,
    not units in melee with another enemy)."""
    gw = GW.help_groups(tac, st, foes, used, j)   # GW2: the cavalry or the helper of a GW2 rescue
    if gw is not None:
        return gw
    c = st["by_id"].get(j["chaser"])
    if not GE._alive(c):
        return []
    out = __import__("twai_genrescue2").helpers(tac, st, foes, used, j, c)   # GE5: the rescue unit (spears or cavalry)
    for h in j["helpers"]:
        if h in used or not _helper_ok(tac, st, h, c, foes):
            continue
        used.add(h)
        tac.notes[h] = "GE2: helps the general against %s" % c["id"]
        out.append({"name": "Guard general GE2 %s" % h, "units": [h], "task": "attack", "target": c["id"], "run": True,
                    "on_target_lost": "halt"})
    return out


# ---------------------------------------------------------------- 4. worn general: last resort strike
def _flank_targets(tac, st, g, foes, own):
    """(target, why): enemies in the flank or rear of an own unit in melee, and the enemy general."""
    import twai_faceflank as FFL, twai_support as SU  # noqa: E401
    NR = _m()[1]
    out = []
    mates = [a for a in own if a["id"] != g["id"] and not a.get("routing") and not tac.is_general(a)]
    for x in foes:
        if not GE._alive(x) or tac.db.role_of(x) == "elephant":
            continue
        why = "the enemy general" if tac.is_general(x) else None
        for a in mates if why is None else ():
            if NR.touching(a, [x]) and FFL.off(a.get("bearing"), FFL.bearing((a["x"], a["z"]), (x["x"], x["z"]))) \
                    > SU.SU1_FRONT_DEG:
                why = "in the flank or rear of %s" % a["id"]
                break
        if why:
            out.append((x, why))
    return out


def _lr_why(tac, st, g, x, foes, own):
    """None when the last resort on x is allowed, else the first failed condition (for the tests)."""
    FC, NR, GS = _m()
    v = getattr(tac, "verdict", None)
    bal = ((getattr(v, "ind", None) or {}).get("balance"))
    if not (getattr(v, "level", None) == "critical" or (bal is not None and bal <= GE1_LAST_BAL)):
        return "(1) verdict %s, balance %s" % (getattr(v, "level", None), bal)
    if GS.men_share(tac, g) < GE1_LAST_MEN or GE._level(tac, g["id"]) > GE1_LAST_LEVEL:
        return "(4) men %.0f %%, level %d" % (100 * GS.men_share(tac, g), GE._level(tac, g["id"]))
    other = [m for m in FC._free_own(tac, st, g, foes, own, x)
             if not tac.is_general(m) and (FC.eta(tac, m, x, foes) or INF) <= FC.FC_WINDOW_S]
    if other:
        return "(2) %s can take it" % other[0]["id"]
    tac.__dict__["_fc_esc"] = False
    r = FC.decide(tac, st, g, x, foes, own, who="GE1 last resort")[1]
    if r < GE1_LAST_R or not tac.__dict__.get("_fc_esc"):
        return "(3) ratio %.1f, escape %s" % (r, "ok" if tac.__dict__.get("_fc_esc") else "no")
    return None


def last_resort(tac, st, g, foes):
    """Hook in twai_genescape.general_group: the worn general's last resort strike group, or None (rule 4)."""
    try:
        grp, lr = _last_resort(tac, st, g, foes), (tac.__dict__.get("ge1") or {}).get("lr")
        if grp and lr:   # ARB1c: the general's last resort strike is a GE2 job (emergency claim)
            GE.arb(tac, lr, (g["id"],), "%s on %s" % (grp["name"], lr["foe"]), st["tick"], src="GE2")
            GE._B5B().note(tac, g["id"], "GE2", grp, st["tick"])   # ARB5b: the last resort is GE2's job group
        return grp
    except Exception as ex:  # a running battle must not stop because of one rule
        (tac.__dict__.get("ge1") or {}).pop("lr", None)
        GE._err(tac, ex)
        return None


def _last_resort(tac, st, g, foes):
    if not on(tac, g) or not GE.worn(tac, g):
        (tac.__dict__.get("ge1") or {}).pop("lr", None)
        return None
    FC, NR, GS = _m()
    GNP = sys.modules.get("twai_genplus") or __import__("twai_genplus")
    GNP._load()
    now, own = st["tick"], tac.own(st)
    m = GE._mem(tac, now)
    j = m.get("lr")
    if j is not None:
        x = st["by_id"].get(j["foe"])
        why = ("%s routs or is gone" % j["foe"] if not GE._alive(x) or x.get("routing") else
               "another enemy is on him" if any(y["id"] != j["foe"] for y in NR.touching(g, foes)) else
               "worn out" if GS.men_share(tac, g) < GE1_LAST_MEN or GE._level(tac, g["id"]) > GE1_LAST_LEVEL else
               "%d s over" % GNP.GN1_JOB_S if now - j["t0"] > GNP.GN1_JOB_S else
               "no advantage any more" if GNP.gang(tac, g, x, foes, own) < GNP.GN1_END_R else None)
        if why:
            GE.arb(tac, j, (), why, now, free=True, src="GE2")   # ARB1c: the general is free at once
            m["lr"], m["lr_rest"] = None, now + GNP.GN1_REST_S
            tac.log("GE1: last resort of %s on %s over (%s)" % (g["id"], j["foe"], why))
            return None
    elif now >= m.get("lr_rest", -1) and not NR.touching(g, foes):
        for x, where in sorted(_flank_targets(tac, st, g, foes, own), key=lambda t: _d(g, t[0])):
            if not GNP._reach(tac, g, x) or _lr_why(tac, st, g, x, foes, own) is not None:
                continue
            v = tac.verdict
            j = m["lr"] = {"foe": x["id"], "t0": now, "rear": True}
            tac.log("GE1: last resort %s on %s (worn: level %d, men %.0f %%; verdict %s, balance %.0f %%; no other unit "
                    "in time; ratio ok, escape ok; target %s)" % (
                        g["id"], x["id"], GE._level(tac, g["id"]), 100 * GS.men_share(tac, g), v.level,
                        (v.ind or {}).get("balance", 0.0), where))
            break
    if j is None:
        return None
    tac.notes[g["id"]] = "GE2: last resort strike on %s" % j["foe"]
    return {"name": "General GE2 last resort", "units": [g["id"]], "task": "attack", "target": j["foe"], "run": True,
            "attack_from": "rear", "on_target_lost": "halt", "cycle": False}
