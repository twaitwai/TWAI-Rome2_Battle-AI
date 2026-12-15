"""twai_heavyfoot.py - HV1: heavy, slow foot does not walk long street detours in the siege attack, 2026-11-16.
Cause (session 20261116_175936, Brundisium, TWAI attacks): the street net (twai_streets.Spread._step) sent slow line foot
on ways round of 298 to 614 m over up to 12 street knots ("finds no free side at the nearest enemy and walks 604 m");
the units walked for minutes and did not fight. Owner 16.11.: heavy and slow units never walk long ways over the
street net. They attack directly, or go the direct way to a spot behind the fight and wait there as a reserve, to
support or relieve tired or weakened own units. Fast or light foot and cavalry keep the street behaviour.
veto(): called right before a way round is launched (both launches in Spread._step). For a heavy slow unit a way longer
than HV_ROUTE_MAX_M AND longer than HV_DETOUR_K times the straight distance to the nearest enemy is refused, and:
  1. a running attack or relief job goes on (until its enemy routs or is gone);
  2. an enemy within HV_DIRECT_M: attack (an enemy in contact with own units first, else the nearest); not for a unit
     already waiting as reserve (its spot is near the fight on purpose);
  3. an own unit near it fights and is tired (twai_fatigue level >= HV_TIRED) or weak (at or below HV_WEAK_SHARE of its
     starting men): attack that unit's enemy (at most HV_PER_TARGET heavy relievers per enemy);
  4. else: a reserve spot HV_BACK_M behind the nearest own unit that fights (away from its enemy), the direct way; a
     second reserve unit behind the same unit stands HV_ROW_M farther back;
  5. no own unit fights: the way is refused and the unit keeps the old orders (clear_step, the square).
The field reserve (twai_reserve.reinforce) and relief (Tactician.handle_relief) do not run in the siege branch (phase
"engage", roles reserve / line2), so the fatigue estimate (tac.fatigue, B1b) and tac.init_men are reused here.
The street net counts a refused unit on its side as if it went round, so the gate capture on the way round stays.
keep(): a refused unit keeps its job on the next ticks like a way round (twai_streets.Spread.keep): it leaves the street
net's candidates, counts on its side and in the route share; mode 'old' or no own unit fighting: back to the old orders.
Hooks: twai_streets.Spread._step (keep after Spread.keep, veto before both self.launch). Switch HEAVYFOOT_ON (off:
exactly as before, the module is never called).
No import of twai_tactics, twai_siege or twai_streets at the top (twai_streets imports this module)."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math

HEAVYFOOT_ON = True       # switch HV1 (off until the owner's game test G-HV1)
HV1_VIL_ON = True         # HV1 fix 09.12.: the same rule when TWAI attacks a village (twai_streets.VilAttack); off: no HV1 there
HV_RUN_MAX = 3.0          # foot with a run speed below this is heavy and slow (owner 16.11.: DeI 2.0-2.8 heavy; 3.2 Hastati keep the ways)
HV_ROUTE_MAX_M = 150.0    # a way round longer than this ...
HV_DETOUR_K = 2.0         # ... and longer than this times the straight distance to the nearest enemy is refused
HV_DIRECT_M = 50.0        # an enemy this close: the heavy unit attacks it directly
HV_CONTACT_M = 30.0       # an own unit this close to an enemy fights (as twai_streets.SN_CONTACT_M)
HV_BACK_M = 30.0          # the reserve spot is this far behind the nearest own unit that fights
HV_ROW_M = 20.0           # each further heavy reserve unit behind the same unit stands this much farther back
HV_RELIEF_M = 60.0        # it relieves or supports a fighting own unit within this distance of itself
HV_TIRED = 3.0            # fatigue level "tired" (twai_fatigue.LABELS) or worse = the unit in front needs relief
HV_WEAK_SHARE = 0.55      # ... or at most this share of its starting men (as twai_tactics.RELIEF_MEN)
HV_PER_TARGET = 1         # at most this many heavy relievers per enemy
HV_RUN_M = 60.0           # it runs to the reserve spot when farther than this, else it walks (fatigue)
HV_ENGAGE_M = 25.0        # at the reserve spot it fights only what comes this close
HV_SPOT_KEEP_M = 10.0     # the old spot is kept while a new one is this close to it (no order jitter)
HV_FORGET_S = 10          # a record not refreshed for this long is new again (logged again)
HV_FLANK_ON = True        # HV1 fix 01.12. (session 20261201_182202: A1.7 waited 80 m from an enemy bound in melee):
HV_FLANK_M = 120.0        # ... a heavy unit attacks an enemy that fights own units (open flank) within this distance
#                           (at most HV_PER_TARGET per enemy) instead of waiting as reserve, ...
HV_FLANK_DEG = 60.0       # ... when it comes from the side: angle at the enemy between own fighter and heavy unit
SKIP_ROLES = ("missile_inf", "javelin_inf", "artillery", "missile_cav", "shock_cav", "melee_cav", "general", "chariot",
              "elephant", "ship")
CREW_KINDS = ("ram", "tower", "engine")   # twai_siege.SiegeAttack.kinds: crews that carry siege equipment


from twai_unitq import dist_pt as _d


from twai_unitq import xz_float as _p


def on(sa):
    """HV1 fix 09.12.: is HV1 active for this street net? HEAVYFOOT_ON; in a village attack (sa.village) also HV1_VIL_ON."""
    return HEAVYFOOT_ON and (HV1_VIL_ON or not getattr(sa, "village", False))


def is_heavy_slow(tac, u, sa=None):
    """True for heavy, slow foot: not cavalry, not ranged, not the general, no siege crew with a job, and a run speed in
    the unit data below HV_RUN_MAX. Unknown speed: False (today's behaviour)."""
    if u.get("kind") in ("cav", "ranged", "ship", "other") or u.get("general"):
        return False
    if sa is not None:
        if u["id"] in (getattr(sa, "jobs", None) or {}) or (getattr(sa, "kinds", None) or {}).get(u["id"]) in CREW_KINDS:
            return False
    try:
        role = tac.db.role_of(u)
    except Exception:  # noqa
        role = None
    if role in SKIP_ROLES:
        return False
    d = tac.db.get(u["type"]) if u.get("type") is not None else {}
    v = (d or {}).get("speed_run")
    if not v:
        return False
    return float(v) < HV_RUN_MAX


def metres(w, key, extra=None):
    """HV1 fix 01.12.: the real length of a street-net way w (round_way / sides). The path cost w[key] includes extra, the
    SN_FOE_COST_M penalty per street with other enemies on it (session 20261201_182202: a way of 87 m counted 387 m)."""
    if not extra:
        return w[key]
    return w[key] - sum(extra.get(e["id"], 0.0) for e in w.get("es") or ())


def flank_angle(a, e, me):
    """Angle in degrees at the enemy e between the own unit a that fights it and the heavy unit me (0 = me right behind
    a: a frontal attack through own ranks; 90 and more = from the side or the rear)."""
    v1, v2 = (a[0] - e[0], a[1] - e[1]), (me[0] - e[0], me[1] - e[1])
    n = math.hypot(*v1) * math.hypot(*v2)
    if n < 1e-6:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / n))))


def long_detour(length, straight):
    """True when a way of `length` m is a long detour against the straight distance to the nearest enemy."""
    return length > HV_ROUTE_MAX_M and length > HV_DETOUR_K * max(straight, 1.0)


def fights(tac, st, live, skip=()):
    """[(own unit, its nearest enemy, enemies in contact)] for own units (not routing, not in skip) in melee range."""
    out = []
    for a in tac.own(st):
        if a["id"] in skip or TRIP.rt(a, "T01-257", "twai_heavyfoot.fights") or a.get("kind") == "ship":
            continue
        opp = [e for e in live if _d(_p(a), _p(e)) <= HV_CONTACT_M]
        if opp:
            out.append((a, min(opp, key=lambda e: _d(_p(a), _p(e))), opp))
    return out


def needs_help(tac, a):
    """Why own unit a needs relief or support: 'tired 3.4', 'weak 60 of 150 men' or None."""
    fat = getattr(tac, "fatigue", None)
    lv = fat.level(a["id"]) if fat is not None else None
    if lv is not None and lv >= HV_TIRED:
        return "tired %.1f" % lv
    m0 = (getattr(tac, "init_men", None) or {}).get(a["id"]) or a["men"]
    if a["men"] <= HV_WEAK_SHARE * m0:
        return "weak %d of %d men" % (a["men"], m0)
    return None


def reserve_spot(c, a, e, me, back=HV_BACK_M):
    """`back` m behind own unit a, away from its enemy e. Not inside the town or off the street net: on the line from a
    towards the heavy unit me."""
    ax, az = _p(a)
    dx, dz = ax - e["x"], az - e["z"]
    n = math.hypot(dx, dz)
    if n > 0.1:
        s = (ax + dx / n * back, az + dz / n * back)
        if c is None or not getattr(c, "nodes", None):
            return s
        import twai_streets as STR      # here: twai_streets imports this module
        if c.is_inside(s[0], s[1]) is True and STR.locate(c, s) is not None:
            return s
    mx, mz = _p(me)
    dx, dz = mx - ax, mz - az
    n = math.hypot(dx, dz)
    if n < 0.1:
        return (ax, az)
    k = min(back, n)
    return (ax + dx / n * k, az + dz / n * k)


def _attack(add, uid, eid, why):
    add({"name": "Heavy %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "halt"}, why)


def _note(tac, mem, uid, now, mode, tg, text):
    """Remembers the decision; logs only when mode or target change (or the record was not used for HV_FORGET_S)."""
    rec = mem.get(uid)
    new = rec is None or rec["mode"] != mode or rec["tg"] != tg or now - rec["t"] > HV_FORGET_S
    if new:
        tac.log("Siege attack: HV1: %s %s" % (uid, text))
        old = mem.get(uid) or {}
        rec = mem[uid] = {"mode": mode, "tg": tg, "t": now, "spot": None, "pre": old.get("pre", []),
                          "head": old.get("head", ""), "side": old.get("side")}
    rec["t"] = now
    return rec


def veto(sp, sa, st, u, length, live, add, pre=(), side=None):
    """Hook in twai_streets.Spread._step right before a way round is launched. True = the way is refused (the unit got
    an HV1 order, or keeps the old orders); False = the way round goes on as before. side = (front key, side) of the
    way. Never raises."""
    try:
        return _veto(sp, sa, st, u, length, live, add, pre, side)
    except Exception as ex:  # noqa
        _broken(sp, sa, ex)
        return False


def keep(sp, sa, st, cand, live, add, count):
    """Hook in twai_streets.Spread._step after the running ways (Spread.keep): a refused heavy unit keeps its HV1 job
    (attack, relief, reserve) like a way round: it gets its order, leaves cand and counts on its side. Returns how many
    were kept (they count in the route share). Never raises."""
    try:
        return _keep(sp, sa, st, cand, live, add, count)
    except Exception as ex:  # noqa
        _broken(sp, sa, ex)
        return 0


def _broken(sp, sa, ex):
    if not getattr(sp, "hv_broken", False):
        sp.hv_broken = True
        sa.tac.log("Siege attack: HV1: error %r, the ways round go on as before" % (ex,))


def _keep(sp, sa, st, cand, live, add, count):
    mem, now, n = sp.__dict__.setdefault("hv", {}), st["tick"], 0
    if not live:
        return 0
    c = getattr(sa.tac, "city", None)
    for uid, rec in sorted(mem.items()):
        u = cand.get(uid)
        if u is None or rec["mode"] == "old" or now - rec["t"] > HV_FORGET_S:
            continue
        inside = c is None or c.is_inside(u["x"], u["z"]) is True
        if not _decide(sp, sa, st, u, live, add, () if inside else rec.get("pre", ()), "(heavy, keeps its HV1 job):"):
            continue                     # no own unit fights any more: back to the old orders
        cand.pop(uid)
        n += 1
        if rec.get("side") is not None:
            count[rec["side"]] = count.get(rec["side"], 0) + 1
    return n


def _veto(sp, sa, st, u, length, live, add, pre, side):
    tac, uid = sa.tac, u["id"]
    if not live or not is_heavy_slow(tac, u, sa):
        return False
    me = _p(u)
    dn = min(_d(me, _p(e)) for e in live)
    if not long_detour(length, dn):
        return False
    head = "(heavy, %.1f m/s) does not walk the %.0f m way round (nearest enemy %.0f m):" % (
        float(tac.db.get(u["type"]).get("speed_run")), length, dn)
    _decide(sp, sa, st, u, live, add, pre, head)
    rec = sp.hv[uid]
    rec.update(pre=[tuple(q) for q in pre], head=head, side=side)
    return True


def _decide(sp, sa, st, u, live, add, pre, head):
    """Steps 1-5 of the module text for heavy unit u. True = it got an HV1 order; False = old orders (mode 'old')."""
    tac, now, uid = sa.tac, st["tick"], u["id"]
    me = _p(u)
    mem = sp.__dict__.setdefault("hv", {})
    by = {e["id"]: e for e in live}
    rec = mem.get(uid)
    # 1. a running attack, relief or flank job goes on until its enemy routs or is gone
    if rec is not None and rec["mode"] in ("attack", "relief", "flank") and rec["tg"] in by and now - rec["t"] <= HV_FORGET_S:
        rec["t"] = now
        _attack(add, uid, rec["tg"], "HV1: heavy foot attacks %s (%s)" % (rec["tg"], rec["mode"]))
        return True
    fl = fights(tac, st, live, skip=(uid,))
    # 2. an enemy close by: attack it directly (one that fights own units first); a waiting reserve does not (its spot
    # is near the fight on purpose): it goes in by relief, or fights what comes within HV_ENGAGE_M
    close = [e for e in live if _d(me, _p(e)) <= HV_DIRECT_M]
    if close and not (rec is not None and rec["mode"] == "reserve" and now - rec["t"] <= HV_FORGET_S):
        busy = {f[1]["id"] for f in fl} | {e["id"] for f in fl for e in f[2]}
        e = min(close, key=lambda f: (f["id"] not in busy, _d(me, _p(f))))
        _note(tac, mem, uid, now, "attack", e["id"], "%s attacks %s directly (%.0f m)" % (head, e["id"], _d(me, _p(e))))
        _attack(add, uid, e["id"], "HV1: heavy foot, no long way round: attacks %s directly" % e["id"])
        return True
    if not fl:
        _note(tac, mem, uid, now, "old", None, "%s no own unit fights, keeps the old orders" % head)
        return False
    # 3. relief or support of a tired or weak own unit near it
    taken = {}
    for k, r in mem.items():
        if k != uid and r["mode"] in ("relief", "flank") and now - r["t"] <= HV_FORGET_S:
            taken[r["tg"]] = taken.get(r["tg"], 0) + 1
    for a, e, _opp in sorted(fl, key=lambda f: _d(me, _p(f[0]))):
        if _d(me, _p(a)) > HV_RELIEF_M or taken.get(e["id"], 0) >= HV_PER_TARGET:
            continue
        why = needs_help(tac, a)
        if why:
            _note(tac, mem, uid, now, "relief", e["id"], "relieves %s (%s): attacks %s" % (a["id"], why, e["id"]))
            _attack(add, uid, e["id"], "HV1: relieves %s (%s), attacks %s" % (a["id"], why, e["id"]))
            return True
    # 3b. HV1 fix 01.12. (owner: "why did they stand around so long"): an enemy bound in melee by own units within
    # HV_FLANK_M: its flank is open, attack it (also from the reserve spot)
    if HV_FLANK_ON:
        bound = sorted(((a, e) for a, e, _o in fl if _d(me, _p(e)) <= HV_FLANK_M and taken.get(e["id"], 0) < HV_PER_TARGET
                        and flank_angle(_p(a), _p(e), me) >= HV_FLANK_DEG),
                       key=lambda f: _d(me, _p(f[1])))
        if bound:
            a, e = bound[0]
            _note(tac, mem, uid, now, "flank", e["id"], "%s falls into the flank of %s (%.0f m, fights %s)" % (
                head, e["id"], _d(me, _p(e)), a["id"]))
            _attack(add, uid, e["id"], "HV1: heavy foot falls into the flank of %s, who fights %s" % (e["id"], a["id"]))
            return True
    # 4. reserve spot behind the own unit that fights (the same one while it fights, else the nearest), the direct way
    same = [f for f in fl if rec is not None and rec["mode"] == "reserve" and f[0]["id"] == rec["tg"]]
    a, e, _opp = same[0] if same else min(fl, key=lambda f: _d(me, _p(f[0])))
    row = sorted(k for k, r in mem.items() if k != uid and r["mode"] == "reserve" and r["tg"] == a["id"]
                 and now - r["t"] <= HV_FORGET_S and k < uid)
    back = HV_BACK_M + HV_ROW_M * len(row)
    s = reserve_spot(getattr(tac, "city", None), a, e, u, back)
    rec = _note(tac, mem, uid, now, "reserve", a["id"], "%s waits as reserve %.0f m behind %s (fights %s) at (%.0f, %.0f)"
                % (head, back, a["id"], e["id"], s[0], s[1]))
    if rec["spot"] is not None and _d(rec["spot"], s) <= HV_SPOT_KEEP_M:
        s = rec["spot"]
    rec["spot"] = s
    add({"name": "Reserve %s" % uid, "units": [uid], "task": "move", "to": [s[0], s[1]], "shape": "free",
         "positions": [{"unit": uid, "x": s[0], "z": s[1]}], "waypoints": [list(q) for q in pre],
         "run": _d(me, s) > HV_RUN_M, "engage_within_m": HV_ENGAGE_M},
        "HV1: heavy foot waits as reserve behind %s, relieves it when it tires" % a["id"])
    return True
