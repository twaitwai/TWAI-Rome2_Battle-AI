"""twai_phaloff.py - PH5 (owner rules 05.12.): when the phalanx goes OFF, besides today's march, PK1 and wall cases.

Hook: twai_phalanx.unit, right after TR.adjust (PH3 latch, PH4 attack rule, PHC1 closing attack). It sits there and
not in twai_phalanx.want because TR.adjust turns a plain "off" from want back "on" whenever his foot is in front (PH3
latch, PH4 attack on, PHC1): PH5 is the last word on the wish. It only turns a wish into "off" or blocks an "on"; an
"off" of today's rules (march, pull-out, PK1, the way up) is never touched.

Rules (field battles only (owner 05.12.), never sieges or naval, never in deployment, hands off, routing, or a belief that is
not sure (PH5_SURE_ONLY: only an own toggle, a bridge reading, speed or memory evidence make it sure; a start
assumption is not)):
1. Many light troops (no contact): the enemy foot it would fight (its attack target when that is foot in front, else
   the nearest foot in the front arc within PKW.PHX1_FORM_M) is light (javelin_inf, missile_inf, or melee_inf with json
   armour at most PH5_LIGHT_ARMOUR) and has at least PH5_LIGHT_MEN_K times our men. Never with enemy cavalry or a free
   (no contact with our units) not light enemy melee unit within PH5_GUARD_M.
2. Pursuit, relief, gap fill (no contact): a pursue job, an H4 or SU1 relief ("Relief ...") or "Reserve fills gap"
   that still needs more than FORM_MOVE_M and moves: off as today's march rule (reason "marches ..."). Today's march
   rule already says off there; PH2, PHX1, the PH3 latch and PH4's attack rule turned it back on. Such a job that does
   not move yet gets no "on" (no on then off at the start of each relief).
3. Only missiles in front (no contact): the enemies in the front arc within PKW.PHX1_FORM_M are all missile units
   (T.is_missile: missile foot, javelin foot, missile cavalry, artillery) with ammunition left (an empty one is a melee
   threat) and no other enemy is within PH5_MISSILE_GUARD_M.
4. Hit in the rear (contact): an enemy within T.CONTACT more than 180 - FORM_FRONT_DEG off the facing and none in the
   front arc. The side alone does not count (owner). Front and rear contact together: today's "on" stays.
Hysteresis: after the last tick a PH5 rule held, an "on" wish waits PH5_HOLD_S (wish None, no toggle), except after
rule 1 or 3 when threat() finds contact or an enemy that is not a shooter within 80 m (the owner's exception). twai_phalanx
._may keeps its ABILITY_HOLD_S for rules 1, 3, 4 (their reasons are not HARD); rule 2 is a march (HARD) as today.
One "PH5:" log line per unit and decision (rule start, rule end, hold). Never raises: logs once, returns the wish.
State tac._ph5. Switch PH5_ON (False: the wish untouched).

PH5b (owner report 07.12., village B4: a pike went round by another street, PH2 put the phalanx on at 147 m straight
line, it crawled and missed the fight): in a village (twai_village.village) a pike or hoplite that marches (job need
above FORM_MOVE_M, no contact) gets no phalanx on until the street distance (VillageModel street net, twai_streets.path;
the straight line without a net) to its attack target or the nearest enemy is at most PH5B_ON_M. A moving march, or any
task but a standing attack, gets "off" (a "marches" reason, so a PH2, PHX1 or PH3 "on" is undone at once); a standing
attack gets no toggle. Hysteresis: once within PH5B_ON_M (or in contact) the unit is armed and today's rules decide
until it is more than PH5B_OFF_M away again. A holder (need at most FORM_MOVE_M) keeps today's rules. Runs before the
PH5 siege gate (villages count as sieges there); field battles and walled cities never reach it. One "PH5b:" log line
per unit and change. State tac._ph5b. Switch PH5B_ON (False: as before).
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import sys

PH5_ON = True
PH5_LIGHT_ARMOUR = 25          # owner question: armour cut for light melee foot (json "armour" at most this)
PH5_LIGHT_MEN_K = 1.5          # fallback only (no width in the state): the light foot has this many times our men
PH5_LIGHT_WIDTH_K = 1.3        # owner 05.12.: the light foot's formation is at least this many times our width
PH5_REAR_DEG = 90.0            # owner 05.12.: rule 4 rear = contact more than this off the facing (was 120)
PH5_GUARD_M = 60.0             # rule 1: no enemy cavalry and no free not light melee unit this close
PH5_MISSILE_GUARD_M = 80.0     # rule 3: no enemy that is not a missile unit this close
PH5_HOLD_S = 10                # no toggle back on within this many game seconds after a PH5 rule held
PH5_SURE_ONLY = True           # act only on a sure belief (own toggle, bridge reading, speed or memory evidence)
PH5B_ON = True                 # PH5b: no phalanx on a street march in a village (owner report 07.12., B4)
PH5B_ON_M = 50.0               # owner's mandate "decide by best recommendation": phalanx allowed within this many street
                               # metres of the target or the nearest enemy (the game test tunes it)
PH5B_OFF_M = 70.0              # hysteresis: armed until the street distance is above this again (no flip-flop)
PH5B_NEAREST = 3               # street distance measured to this many nearest enemies (straight line) plus the target
LIGHT_ROLES = ("javelin_inf", "missile_inf")
LIGHT_MELEE_ROLE = "melee_inf"
RELIEF_PREFIX = "Relief "      # H4 (twai_relief2) "Relief <id>", SU1 (twai_support) "Relief SU1 <id>"
GAP_NAME = "Reserve fills gap"  # twai_tactics reserve gap fill


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _PH():
    return sys.modules.get("twai_phalanx") or __import__("twai_phalanx")


def _mem(tac):
    m = tac.__dict__.get("_ph5")
    if m is None:
        m = tac._ph5 = {"last": {}, "rule": {}, "hold": {}, "err": False}
    return m


from twai_unitq import role as _role   # P2b T07 s8


def light(tac, e):
    """Owner rule 1: light enemy foot (javelin or missile foot, or melee foot with low json armour)."""
    r = _role(tac, e)
    if r in LIGHT_ROLES:
        return True
    if r != LIGHT_MELEE_ROLE:
        return False
    a = (tac.db.get(e.get("type")) or {}).get("armour")
    return a is not None and a <= PH5_LIGHT_ARMOUR


def shooter(tac, e):
    """Owner rule 3: a missile unit (T.is_missile) that still has ammunition (unknown counts as some). An empty
    skirmisher fights in melee: it is a melee threat, not "only missiles"."""
    a = e.get("ammo")
    r = _role(tac, e)
    return _T().is_missile(r) and r != "javelin_inf" and (a is None or a > 0)   # owner 05.12.: javelin foot is no shooter


def _job(g):
    g = g or {}
    if g.get("pursue"):
        return "pursuit"
    name = str(g.get("name") or "")
    if name.startswith(RELIEF_PREFIX):
        return "relief"
    if name == GAP_NAME:
        return "gap fill"
    return None


def _rule(tac, u, g, foes, st):
    """(rule key, reason) of a PH5 off, or None."""
    T, PH = _T(), _PH()
    here = T.pos(u)
    fv = T.facing_vec(u.get("bearing"))

    def d(e):
        return T.dist(T.pos(e), here)

    def ang(e):
        if fv is None or d(e) < 1.0:
            return None
        return T.angle_between(fv, (e["x"] - u["x"], e["z"] - u["z"]))

    def front(e):
        a = ang(e)
        return a is None or a <= T.FORM_FRONT_DEG

    live = sorted((e for e in foes if not TRIP.rt(e, "T01-362", "twai_phaloff._rule") and (e.get("men") or 0) > 0 and PH._alt_ok(u, e)),
                  key=lambda e: (d(e), e["id"]))
    contact = [e for e in live if d(e) < T.CONTACT]
    if contact:   # rule 4, the only one in melee
        rear = [e for e in contact if ang(e) is not None and ang(e) > PH5_REAR_DEG]
        if rear and not any(front(e) for e in contact):
            return "rear", "hit in the rear by %s %.0f m, turns to defend (PH5)" % (rear[0]["id"], d(rear[0]))
        return None
    job = _job(g)
    if job:   # rule 2
        import twai_abillate as ABLL
        need = ABLL.march_need(tac, u, g, st)
        sp = tac.siege_motion.speed(u["id"], 4)
        if need > T.FORM_MOVE_M and sp is not None and sp >= PH.PH_MOVING:
            return "job", "marches %.0f m (PH5 %s)" % (need, job)
        if need > T.FORM_MOVE_M:
            return "jobstart", "%s starts, %.0f m to go: no phalanx on before it runs (PH5)" % (job, need)
    import twai_pikewall as PKW
    reach = PKW.PHX1_FORM_M
    infront = [e for e in live if front(e) and d(e) <= reach]
    if not infront:
        return None
    if all(shooter(tac, e) for e in infront):   # rule 3
        close = [e for e in live if d(e) <= PH5_MISSILE_GUARD_M and not shooter(tac, e)]
        if not close:
            e = infront[0]
            return "missiles", "only missiles in front (%s %s %.0f m), no melee within %.0f m (PH5)" % (
                e["id"], _role(tac, e), d(e), PH5_MISSILE_GUARD_M)
    foot = [e for e in infront if not T.is_cav(_role(tac, e)) and _role(tac, e) != "artillery"]
    tgt = (st.get("by_id") or {}).get((g or {}).get("target")) if (g or {}).get("task") == "attack" else None
    e = tgt if tgt is not None and any(f["id"] == tgt["id"] for f in foot) else (foot[0] if foot else None)
    if e is None or not light(tac, e):   # rule 1
        return None
    men = u.get("men") or 0
    uw, ew = u.get("width") or 0, e.get("width") or 0
    if uw > 0 and ew > 0:   # owner 05.12.: his formation is at least 1.3 times as wide as ours
        if ew < PH5_LIGHT_WIDTH_K * uw:
            return None
    elif men <= 0 or (e.get("men") or 0) < PH5_LIGHT_MEN_K * men:
        return None
    own = [x for x in tac.own(st) if x["id"] != u["id"]]   # engaged with another own unit, not with this one
    for x in live:
        if d(x) > PH5_GUARD_M:
            break
        r = _role(tac, x)
        if T.is_cav(r):
            return None   # enemy cavalry near: the phalanx stays on
        if not T.is_missile(r) and r != "artillery" and not light(tac, x) and not tac.contacts(x, own):
            return None   # a free heavy melee unit near: the phalanx stays on
    return "light", "light foot %s (%s, %d men vs %d, width %.0f vs %.0f m) would wrap round, no cavalry or heavy foot within %.0f m (PH5)" % (
        e["id"], _role(tac, e), e.get("men") or 0, men, ew, uw, PH5_GUARD_M)


def threat(tac, u, foes):
    """After a rule 1 or 3 off: the threat the owner named is here (contact, or an enemy that is not a missile unit
    with ammunition within PH5_MISSILE_GUARD_M, cavalry within PH5_GUARD_M included): an on may pass the PH5 hold."""
    T, PH = _T(), _PH()
    here = T.pos(u)
    for e in foes:
        if TRIP.rt(e, "T01-363", "twai_phaloff.threat") or (e.get("men") or 0) <= 0 or not PH._alt_ok(u, e):
            continue
        dd = T.dist(T.pos(e), here)
        if dd < T.CONTACT or (dd <= PH5_MISSILE_GUARD_M and not shooter(tac, e)):
            return e
    return None


def adjust(tac, S, u, g, foes, st, wish, why):
    """Hook in twai_phalanx.unit after TR.adjust: (wish, reason) with the PH5 owner rules and the PH5 hold."""
    if not (PH5_ON or PH5B_ON):
        return wish, why
    try:
        return _adjust(tac, S, u, g, foes, st, wish, why)
    except Exception as e:  # noqa
        m = tac.__dict__.setdefault("_ph5", {"last": {}, "rule": {}, "hold": {}, "err": False})
        if not m.get("err"):
            m["err"] = True
            tac.log("PH5 error: %s: %s (the phalanx wish stays as it was)" % (type(e).__name__, e))
        return wish, why


def _adjust(tac, S, u, g, foes, st, wish, why):
    if (st.get("phase") == "deploy" or TRIP.rt(u, "T01-364", "twai_phaloff._adjust") or u["id"] in (getattr(tac, "hands_off", None) or ())
            or (getattr(tac, "battle", None) or {}).get("kind") == "naval" or S.belief.get(u["id"]) == "unknown"):
        return wish, why
    if PH5B_ON and wish != "off":
        v = _village(tac, S, u, g, foes, st, wish, why)   # PH5b: village street march, before the siege gate
        if v is not None:
            return v
    if (not PH5_ON or _PH()._siege(tac)   # owner 05.12.: field battles only, sieges keep today's phalanx rules
            or (PH5_SURE_ONLY and not S.sure.get(u["id"]))):
        return wish, why
    m = _mem(tac)
    uid, now = u["id"], st["tick"]
    if wish == "off":
        return wish, why   # today's off (march, pull-out, PK1, the way up) wins and keeps its reason
    r = _rule(tac, u, g, foes, st)
    if r is not None and r[0] == "jobstart":
        if wish != "on":
            return wish, why
        if m["rule"].get(uid) != r[0]:
            m["rule"][uid] = r[0]
            tac.log("PH5: %s %s (wish was on: %s)" % (uid, r[1], why))
        return None, r[1]
    if r is not None:
        m["last"][uid] = (now, r[0])
        m["hold"].pop(uid, None)
        if m["rule"].get(uid) != r[0]:
            m["rule"][uid] = r[0]
            tac.log("PH5: %s phalanx off: %s (wish was %s)" % (uid, r[1], wish or "none"))
        return "off", r[1]
    if m["rule"].pop(uid, None) is not None:
        tac.log("PH5: %s rule over: normal phalanx rules again (after a %d s hold)" % (uid, PH5_HOLD_S))
    last = m["last"].get(uid) or (-999, None)
    if wish == "on" and now - last[0] < PH5_HOLD_S:
        e = threat(tac, u, foes) if last[1] in ("light", "missiles") else None
        if e is not None:
            m["hold"].pop(uid, None)
            tac.log("PH5: %s on again at once: %s near (%s)" % (uid, e["id"], why))
            return wish, why   # the owner's exception: cavalry, heavy foot or contact near, the phalanx goes on
        if not m["hold"].get(uid):
            m["hold"][uid] = True
            tac.log("PH5: %s hold: no phalanx back on within %d s (%s)" % (uid, PH5_HOLD_S, why))
        return None, "PH5 hold (%s)" % why
    m["hold"].pop(uid, None)
    return wish, why


# ---------------------------------------------------------------- PH5b: village street march

def _vmodel(tac):
    """(village battle?, village model with a street net or None)."""
    V = sys.modules.get("twai_village") or __import__("twai_village")
    if not V.village(tac):
        return False, None
    try:
        import twai_vilreplan as VRP
        m = VRP.vil_model(tac)
    except Exception:  # noqa
        m = None
    return True, (m if getattr(m, "nodes", None) else None)


def _ends(c, p):
    """(place key, {node: metres from p}) of p on the street net, or (None, None) off the net."""
    import twai_streets as STR
    k = STR.locate(c, p)
    if k is None:
        return None, None
    if k[0] == "n":
        return k, {k[1]: 0.0}
    e = next((x for x in STR.edges(c) if x["id"] == k[1]), None)
    if e is None:
        return None, None
    return k, {e["a"]: STR.dist(p, c.nodes[e["a"]]["c"]), e["b"]: STR.dist(p, c.nodes[e["b"]]["c"])}


def street_m(c, p, q):
    """PH5b: (metres from p to q over the street net, True), never less than the straight line; (straight line, False)
    without a net, with a point off the net, both on the same node or street, no way, or an incomplete net."""
    import twai_streets as STR
    d0 = STR.dist(p, q)
    if c is None:
        return d0, False
    try:
        kp, src = _ends(c, p)
        kq, dst = _ends(c, q)
        if not src or not dst or kp == kq:
            return d0, False
        best = None
        for n, rest in dst.items():
            r = STR.path(c, src, n)
            if r is not None and (best is None or r[0] + rest < best):
                best = r[0] + rest
    except (KeyError, TypeError, AttributeError, IndexError):
        return d0, False   # an incomplete street net (no point or id on an edge): the straight line
    return (d0, False) if best is None else (max(d0, best), True)


def _vil_dist(tac, c, u, g, foes, st):
    """(metres, enemy id, by street) to the attack target or the nearest enemy (the smaller), or None (no enemy)."""
    T = _T()
    here = T.pos(u)
    live = [e for e in foes if not TRIP.rt(e, "T01-365", "twai_phaloff._vil_dist") and (e.get("men") or 0) > 0]
    cand = sorted(live, key=lambda e: (T.dist(T.pos(e), here), e["id"]))[:PH5B_NEAREST]
    tgt = (st.get("by_id") or {}).get((g or {}).get("target") or "")
    if tgt is not None and tgt in live and tgt not in cand:
        cand.append(tgt)
    best = None
    for e in cand:
        d, net = street_m(c, here, T.pos(e))
        if best is None or d < best[0]:
            best = (d, e["id"], net)
    return best


def _village(tac, S, u, g, foes, st, wish, why):
    """PH5b: (wish, reason) for a phalanx unit on a street march in a village, or None (today's rules decide)."""
    vil, c = _vmodel(tac)
    if not vil:
        return None
    T, PH = _T(), _PH()
    m = tac.__dict__.setdefault("_ph5b", {"armed": {}, "said": {}})
    uid, here = u["id"], T.pos(u)

    def say(key, text):
        if m["said"].get(uid) != key:
            m["said"][uid] = key
            tac.log("PH5b: %s %s" % (uid, text))
    if any(T.dist(T.pos(e), here) < T.CONTACT for e in foes if not TRIP.rt(e, "T01-366", "twai_phaloff._village") and PH._alt_ok(u, e)):
        m["armed"][uid] = True
        return None
    r = _vil_dist(tac, c, u, g, foes, st)
    if r is None:
        return None
    d, eid, net = r
    txt = "%s %.0f m %s" % (eid, d, "by street" if net else "straight (no street way)")
    a = m["armed"].get(uid, False)
    if d <= PH5B_ON_M:
        a = True
    elif d > PH5B_OFF_M:
        a = False
    if a != m["armed"].get(uid, False):
        m["armed"][uid] = a
        say("armed" if a else "far", ("close: %s, today's phalanx rules again" if a
                                      else "far again: %s, no phalanx on a street march") % txt)
    if a:
        return None
    import twai_abillate as ABLL
    need = ABLL.march_need(tac, u, g or {}, st)
    if need <= T.FORM_MOVE_M:
        return None   # a holder keeps today's rules (a gap holder still braces)
    sp = tac.siege_motion.speed(uid, 4)
    moving = (g or {}).get("task") != "attack" or (sp is not None and sp >= PH.PH_MOVING)
    if moving and (S.belief.get(uid) != "on" or S.sure.get(uid) or not PH5_SURE_ONLY):
        res = ("off", "marches %.0f m, %s: phalanx only within %.0f m (PH5b)" % (need, txt, PH5B_ON_M))
    else:
        res = (None, "street march, %s: no phalanx on before %.0f m (PH5b)" % (txt, PH5B_ON_M))
    if wish == "on" or (res[0] == "off" and S.belief.get(uid) == "on"):
        say("block", "%s (wish was %s: %s)" % (res[1], wish or "none", why))
    return res
