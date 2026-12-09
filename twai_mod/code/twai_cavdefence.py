"""twai_cavdefence.py - SN5a: street cavalry in the siege and settlement defence during the fall back, 2026-11-16.
Cause (sessions 20261113_123518 and 20261113_012904, Brundisium, TWAI defends): after the fall back Claude's directives
"A1.2 attack E1.2" (free pike, 12:54:16) and "A1.2 attack E1.9" (spear, 01:48:21) were kept over the fall back order
and ran as plain attacks into the enemy front; SN3a struck E1.7 (spear at the square, 13:00:28) without a final approach.
A. Fall back (tac.fb["n"] grows): SN3a rides (ride, home; fight and out far from the new front) and every retry block are
   reset, the riders plan anew this tick; a new target must stand within CD_FRONT_M of the new front (passage or square).
B. SN3a riders get SN4b (twai_cavapproach): final approach (no strike into a spear front, rear point), target suitability
   (a spear only after CA_PIN_S s pinned and still) and lurk (SN4 dropped the way: hold at a safe knot, new route in
   CA_REPLAN_GAP_S s).
C. Gate (twai_tactics.siege_finish, after SN3a): an attack order of a rider (shock, melee or missile cavalry, not the
   general, not in melee) from any other source (Claude directive, siege step, fall back) on a free unit or into a front
   becomes a lurk at the nearest safe knot behind own lines. Allowed: target routs; missiles or skirmishers with no enemy
   spear within CD_MISSILE_SPEAR_M; enemy cavalry or general in contact with own units; pinned foot from more than
   CA_SIDE_DEG off its front (a spear also CA_PIN_S s pinned and still). Rider groups lose engage_within_m (the executor
   reflex "defends slot" would charge a spear that walks near). Groups named CD_EXEMPT have their own approach check.
Hooks: twai_streetcav._step / _rider (B, A), twai_tactics.siege_finish (C). Switch CD_ON (off: as before). B needs
twai_cavapproach.CA_ON and twai_cavroute.CR_ON.
SN3a fix 09.12. (owner decision 09.12.): the gate C also in the village defence (switch CD_VIL_ON, hook
twai_vilcity.finish after SN3a and RG1): rider attacks inside the village or at a gap (VIL1 riders, CH1, IR1, CMD4)
into a front or on free foot become a lurk at a safe knot, as in the city. VIL1's own rider strikes (they passed VIL3's
force check and VIL5's OS1) and rider-against-rider attacks (VIL3's CMD4 and CH1 decide them in a village) pass."""
import sys

import twai_cavapproach as CA
import twai_cavroute as CR
import twai_streets as STR

CD_ON = True               # switch SN5a (on 16.11. for the owner's game test G-SN5a)
CD_VIL_ON = True           # SN3a fix 09.12.: the gate C in the village defence too
CD_VIL_EXEMPT = ("VIL1 ",)  # SN3a fix 09.12.: VIL1 groups (rider strikes after VIL3's force check) pass in a village
CD_FRONT_M = 120.0         # after a fall back an SN3a target stands this near the new front (passage or square)
CD_SAFE_M = 60.0           # a lurk knot has no enemy this near
CD_MISSILE_SPEAR_M = 40.0  # missiles or skirmishers are a target only without an enemy spear this near
CD_SPOT_S = 5              # the chosen lurk knot of a blocked rider is kept this long (no jitter)
CD_LOG_S = 10              # the same block is logged at most this often
CD_EXEMPT = ("Street cav",)   # group name prefixes with their own approach check (SN3a; SN5b adds its sortie)
MISSILE_ROLES = ("missile_inf", "javelin_inf")
LBL = "Street cav: "
dist, pos = STR.dist, STR.pos


def _mem(tac):
    if getattr(tac, "_cavdef", None) is None:   # fb: fall backs seen; lurk: uid -> {pt, kn}; spot: uid -> (pt, kn, until)
        tac._cavdef = {"fb": 0, "lurk": {}, "spot": {}, "said": {}, "pin": {}}   # pin: SN4b suitability (CA.unfit)
    return tac._cavdef


def _sc():
    return CR._sc()


def front(tac):
    """The front of the fall back: (point, number of fall backs, square?) or None while the walls hold."""
    fb = getattr(tac, "fb", None) or {}
    if not fb.get("n"):
        return None
    line = fb.get("line")
    return (tuple(line["pt"]), fb["n"], False) if line else (tuple(tac.city.plaza), fb["n"], True)


def enemies(st):
    SC = _sc()
    return [e for e in st["units"] if e["side"] == "E" and e.get("kind") != "ship" and SC._alive(e)]


def is_rider(tac, u):
    """A rider the gate guards: SN3a cavalry (not the general) inside on the ground, not on a sally (twai_siege
    "Sally"; SN5b), not withdrawn or hands off."""
    SC = _sc()
    if u is None or u.get("side") != "A" or not SC._alive(u) or tac.is_general(u):
        return False
    if tac.eff_role(u) not in SC.RIDER_ROLES:
        return False
    if any(u["id"] in (getattr(tac, k, None) or ()) for k in ("sally", "withdrawn", "hands_off")):
        return False
    return tac.city.is_inside(u["x"], u["z"]) is True and tac.elevated(u) is not True


def _knot_name(c, p, kn):
    return ("knot %d" % kn) if kn is not None else ("(%.0f, %.0f)" % tuple(p) if p else "where it stands")


def safe_knot(tac, st, u, en):
    """Nearest knot behind own lines with no enemy within CD_SAFE_M: (point, knot id) or (None, None).
    Behind own lines: not farther from the square than the fall back line; when the square is the front, on the far side
    of the square from the enemy."""
    c, here, fr = tac.city, pos(u), front(tac)
    plaza = tuple(c.plaza)
    away = None
    if fr is not None and fr[2] and en:
        cx = sum(e["x"] for e in en) / len(en)
        cz = sum(e["z"] for e in en) / len(en)
        away = (plaza[0] - cx, plaza[1] - cz)
    best = None
    for i, n in sorted(c.nodes.items()):
        p = (float(n["c"][0]), float(n["c"][1]))
        if c.is_inside(p[0], p[1]) is not True or any(dist(p, pos(e)) <= CD_SAFE_M for e in en):
            continue
        if fr is not None and away is not None and (p[0] - plaza[0]) * away[0] + (p[1] - plaza[1]) * away[1] <= 0:
            continue
        if fr is not None and away is None and dist(p, plaza) > dist(fr[0], plaza):
            continue
        if best is None or dist(here, p) < best[0]:
            best = (dist(here, p), p, i)
    return (best[1], best[2]) if best else (None, None)


def _hold(uid, p):
    if p is None:
        return {"name": "Street cav %s" % uid, "units": [uid], "task": "halt"}
    return _sc()._move(uid, p)


def track(tac, st):
    """Once per tick (SN3a step or gate): SN4b pin times of the enemy spears inside (CA.unfit needs every tick)."""
    me, now = _mem(tac), st["tick"]
    if me.get("tracked") == now:
        return
    me["tracked"], own = now, tac.own(st)
    for e in _sc().live(tac, st):
        if CA.is_spear(tac, e):
            CA.unfit(me, tac, own, e, now)


# ---------------------------------------------------------------- A: fall back, SN3a reset and targets
def tick(tac, st, m):
    """SC._step, first: SN4b pin times of the enemy spears inside; a new fall back line (tac.fb["n"] grew) resets the
    SN3a rides (ride and home; fight and out only when the target is not near the new front) and every retry block."""
    if not CD_ON:
        return
    me, now = _mem(tac), st["tick"]
    own = tac.own(st)
    track(tac, st)
    fr = front(tac)
    if fr is None or fr[1] <= me["fb"]:
        return
    me["fb"], by = fr[1], st["by_id"]
    me["lurk"].clear()
    me["spot"].clear()
    who = {}
    for uid, r in list(m["rec"].items()):
        t = by.get(r.get("tid") or "")
        if r["ph"] in ("fight", "out") and t is not None and dist(pos(t), fr[0]) <= CD_FRONT_M:
            continue
        m["rec"].pop(uid)
        m["walker"].drop(uid)
        who[uid] = ("old target %s dropped" % r["tid"]) if r.get("tid") else "way home dropped"
    for uid, t in m["bad"].items():
        if t > now and uid not in who:
            who[uid] = "retry block dropped"
    m["bad"].clear()
    m["why"].clear()
    where = "the square" if fr[2] else "the passage at (%.0f, %.0f)" % fr[0]
    for uid in sorted(who):
        tac.log(LBL + "fall back to district %d (%s): %s re-plans (%s)" % (fr[1], where, uid, who[uid]))
    if not who and any(is_rider(tac, u) for u in own):
        tac.log(LBL + "fall back to district %d (%s): riders plan for the new front" % (fr[1], where))


def targets(tac, st, own, tg):
    """SC._step: SN3a targets [(enemy, pinner)] for a new ride. After a fall back only near the new front; a spear only
    when SN4b finds it fit (CA_PIN_S s pinned, still)."""
    if not CD_ON or not tg:
        return tg
    fr, me, now, out = front(tac), _mem(tac), st["tick"], []
    for e, p in tg:
        if fr is not None and dist(pos(e), fr[0]) > CD_FRONT_M:
            continue
        why = CA.unfit(me, tac, own, e, now) if CA.is_spear(tac, e) else None
        if why:
            if now - me["said"].get(e["id"], -99) >= CA.CA_LOG_S:
                me["said"][e["id"]] = now
                tac.log(LBL + "%s not a cavalry target yet: %s" % (e["id"], why))
            continue
        out.append((e, p))
    import twai_rearguard as RG   # lazy (RG1 imports this module)
    return RG.prio(tac, out)      # RG1: the attackers of a threatened blockade first


# ---------------------------------------------------------------- B: SN4b final approach and lurk for SN3a riders
def final(tac, st, u, e, w, add, name, label="Street cav"):
    """twai_route.Walker.order(final=) for SN3a rides: SN4b final approach with the "Street cav: " log prefix."""
    return CA.final(tac, st, u, e, w, add, name, label, lbl=LBL)


def charge(tac, st, u, t, r):
    """SC._rider, phase fight, before the attack: a spear target more than SC_HIT_M away is charged only from more than
    CA_SIDE_DEG off its front (else its rear point or a halt, SN4b). None: the attack as before."""
    if not CD_ON or dist(pos(u), pos(t)) <= _sc().SC_HIT_M:
        return None
    got = []
    g = CA.final(tac, st, u, t, r, lambda o, why: got.append(o), "Street cav %s" % u["id"], "Street cav", lbl=LBL)
    return got[-1] if g and got else None


def lurk_start(tac, st, m, u, r):
    """SC._rider: SN4 dropped the way (no allowed arrival). Instead of the old orders the rider lurks at its last passed
    knot when it is safe (else the nearest safe knot behind own lines); a new route in CA_REPLAN_GAP_S s."""
    SC, uid, now, c = _sc(), u["id"], st["tick"], tac.city
    K, k, en = r.get("knots") or [], r.get("k", 0), enemies(st)
    SC._end(tac, m, uid, now)
    m["bad"][uid] = now + CA.CA_REPLAN_GAP_S
    p = K[k - 1] if 0 < k <= len(K) and dist(pos(u), K[k - 1]) <= CA.CA_KNOT_BACK_M else None
    kn = None
    if p is not None and not any(dist(p, pos(e)) <= CD_SAFE_M for e in en):
        loc = STR.locate(c, p)
        kn = loc[1] if loc and loc[0] == "n" else None
    else:
        p, kn = safe_knot(tac, st, u, en)
    _mem(tac)["lurk"][uid] = {"pt": p, "kn": kn}
    f = CA.facing(tac, st, u, en)
    why = ("free spear %s faces it (%.0f m)" % (f["id"], dist(pos(f), pos(u)))) if f is not None else \
        "its way to %s was dropped" % r.get("tid")
    tac.log(LBL + "%s lurks at %s: %s, next route in %d s" % (uid, _knot_name(c, p, kn), why, CA.CA_REPLAN_GAP_S))
    tac.notes[uid] = "Street cav: lurks at %s (no ride into spears)" % _knot_name(c, p, kn)
    return _hold(uid, p)


def lurk(tac, st, m, u):
    """SC._step, a rider without a ride: the hold order while its lurk lasts (the SN3a retry time), else None."""
    if not CD_ON:
        return None
    me, uid, now = _mem(tac), u["id"], st["tick"]
    L = me["lurk"].get(uid)
    if L is None:
        return None
    if m["bad"].get(uid, -1) <= now or not _sc().rider_ok(tac, st, u, riding=True):
        me["lurk"].pop(uid, None)
        return None
    en = enemies(st)
    if L["pt"] is not None and any(dist(L["pt"], pos(e)) <= CD_SAFE_M for e in en):
        L["pt"], L["kn"] = safe_knot(tac, st, u, en)
        tac.log(LBL + "%s: enemy near its lurk knot, lurks at %s" % (uid, _knot_name(tac.city, L["pt"], L["kn"])))
    tac.notes[uid] = "Street cav: lurks at %s, next route in %d s" % (_knot_name(tac.city, L["pt"], L["kn"]),
                                                                     m["bad"][uid] - now)
    return _hold(uid, L["pt"])


# ---------------------------------------------------------------- C: gate against frontal charges from other sources
def blocked(tac, st, u, e, own, en):
    """Why the attack of the rider u on e is a frontal or suicide charge, or None (allowed)."""
    SC, me, now = _sc(), _mem(tac), st["tick"]
    if not SC._alive(e):
        return None                                            # routs or gone
    if SC.is_foe_cav(tac, e) or tac.is_general(e):
        engaged = [a for a in own if a["id"] != u["id"] and SC._alive(a) and dist(pos(a), pos(e)) <= SC.SC_CONTACT_M]
        import twai_rearguard as RG   # lazy (RG1 imports this module)
        if not engaged and RG.rear_ok(tac, u, e):   # RG1: an intruder only from its rear or flank
            return None
        return None if engaged else "free %s" % ("general" if tac.is_general(e) else "cavalry")
    if tac.foe_role(e) in MISSILE_ROLES:
        near = [f for f in en if f["id"] != e["id"] and CA.is_spear(tac, f) and dist(pos(f), pos(e)) <= CD_MISSILE_SPEAR_M]
        if not near:
            return None
        free = [f for f in near if not SC.pinners(tac, own, f)]
        if free:
            return "free spear %s within %.0f m of it" % (free[0]["id"], CD_MISSILE_SPEAR_M)
    spear = CA.is_spear(tac, e)
    if not SC.pinners(tac, own, e):
        return "free spear" if spear else "free foot"
    if spear:
        why = CA.unfit(me, tac, own, e, now)
        if why:
            return "spear %s" % why
    g = CR.off_front(e, pos(u))
    if g is None:
        return "spear front (no bearing)" if spear else None
    if g <= CA.CA_SIDE_DEG:
        return "%s front, %.0f deg" % ("spear" if spear else "foot", g)
    return None


def _block(tac, st, u, e, why, en):
    """The lurk order for a blocked rider: the nearest safe knot behind own lines (kept CD_SPOT_S s)."""
    me, uid, now = _mem(tac), u["id"], st["tick"]
    sp = me["spot"].get(uid)
    if sp is None or now >= sp[2] or (sp[0] is not None and any(dist(sp[0], pos(f)) <= CD_SAFE_M for f in en)):
        p, kn = safe_knot(tac, st, u, en)
        sp = me["spot"][uid] = (p, kn, now + CD_SPOT_S)
    where = _knot_name(tac.city, sp[0], sp[1])
    if now - me["said"].get((uid, e["id"]), -99) >= CD_LOG_S:
        me["said"][(uid, e["id"])] = now
        tac.log(LBL + "%s frontal attack on %s blocked (%s), lurks at %s" % (uid, e["id"], why, where))
    tac.notes[uid] = "Street cav: no frontal charge on %s (%s), lurks at %s" % (e["id"], why, where)
    return _hold(uid, sp[0])


def gate(tac, st, foes, groups, used):
    """Hook twai_tactics.siege_finish (siege defence, after SN3a): see C in the module text."""
    if not CD_ON:
        return groups
    try:
        return _gate(tac, st, groups)
    except Exception as ex:                    # never break the siege defence
        tac.log(LBL + "gate error %r, old orders" % (ex,))
        return groups


def _vil(tac):
    m = sys.modules.get("twai_vilcity")
    return bool(m and m.inside(tac))


def _gate(tac, st, groups):
    SC, by = _sc(), st["by_id"]
    own, en = tac.own(st), enemies(st)
    track(tac, st)
    out, add = [], []
    for g in groups:
        riders = [x for x in g.get("units") or [] if is_rider(tac, by.get(x))]
        vil = _vil(tac)
        if not riders or str(g.get("name", "")).startswith(CD_EXEMPT + (CD_VIL_EXEMPT if vil else ())):
            out.append(g)
            continue
        if g.get("engage_within_m") and g.get("task") in ("move", "halt") and len(riders) == len(g["units"]):
            g = dict(g)
            g.pop("engage_within_m")
        e = by.get(g.get("target") or "") if g.get("task") == "attack" else None
        if e is None or e.get("side") != "E" or (vil and (SC.is_foe_cav(tac, e) or tac.is_general(e))):
            out.append(g)   # SN3a fix 09.12.: in a village rider against rider stays with VIL3 (CMD4, CH1)
            continue
        stop = {}
        for x in riders:
            u = by[x]
            if any(dist(pos(u), pos(f)) <= SC.SC_HIT_M for f in en):
                continue                                         # in melee already: the old order
            why = blocked(tac, st, u, e, own, en)
            if why:
                stop[x] = why
        if not stop:
            out.append(g)
            continue
        rest = [x for x in g["units"] if x not in stop]
        if rest:
            out.append(dict(g, units=rest))
        add += [_block(tac, st, by[x], e, why, en) for x, why in sorted(stop.items())]
    return out + add
