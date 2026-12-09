"""twai_escape.py - ESC1 (owner 23.11., area card cavalry.18): never show the back to an enemy that is faster or would
reach contact before the unit has turned and run up to speed.

Owner: that costs more than a counter-charge (riders) or standing and facing the attackers (spears, foot), even when
that fight is lost, because help may still come or the enemy may have to leave. Run only when the unit is faster, or
reaches safety (own spears, own cover) before contact. Game test 20261123_200448: the enemy general (7.0 m/s) caught
the javelin riders A1.5 (6.5 m/s) on the run; SV1 evades, WR1 runs, F5 outs and CH1 waits sent riders away from faster
riders with no test whether they get away.

One shared test, can_escape(), and one pass after the last field group writer (Tactician.step after WR1, before ARB0).
The pass judges every move that turns a unit's back on a pursuer, whoever wrote it (SV1/SV2 evades, WR1 runs, F5 out,
CH1 waits, hammer and line slots, foot moves). DG1 repeats only the order it sees, so a replaced move ends its repeats.
1. Runner: own rider or melee foot (missile foot and skirmishers are NR1 free roles with their own rules, as in NR1c
   and TP1), not the general (GE1/GE2 run this test for him), not routing; field step only (sieges
   return before the hook), not in the deployment, not in the hopeless battle (tac.hopeless), not withdrawn or
   hands-off. Its group is a move, zone or defend to a point more than NR_LEAVE_M away (a line group without positions:
   the group's own shift, not the line centre). Left alone: hard exits and the general's and his guards' groups
   (SKIP_PREFIX names: GE1 to GE5 keep their own escape rules), tasks in NEVER, CH1 break
   offs and the BK1 window (twai_cavbreak judges those), units with an exit or emergency claim (twai_arbclaim), foot in
   melee contact (NR1 owns melee exits of foot).
2. Pursuer: a living, visible, not routing enemy, no missile role (NR.CHASE_SKIP), on the same level, not in contact
   with another own unit (tac.is_free_cav for riders), behind the run (over 90 deg off the move, as F5 turns_back).
   Riders count within WR1_NEAR_M, or within WR1_SEE_M when closing at WR1_CLOSE_MPS; foot within SV1_FOOT_M when
   closing at SV1_CLOSE_MPS (values read from twai_chaserun and twai_skirmevade).
3. Not in contact: a forecast along the straight run, speed_run of both from the unit json (NR.speed, as GE2 times).
   The runner first loses GE3's turn and start time (twai_genguard, owner 21.11.: GE3_TURN_S for 180 deg, scaled by
   the angle between its bearing and the run, plus GE3_START_S from standing, 0 while it moves). The pursuer
   catches it at the first time t with dist(runner at t, pursuer now) - CONTACT <= its speed * t. Safety: an own spear,
   pike or hoplite unit not in contact, or an own shock or melee rider not in contact and not moving away, within
   ESC1_SAFE_M of the destination and nearer to the pursuer than the destination; the runner is safe once within
   ESC1_SAFE_M of it. The run may go when the runner is safe ESC1_SAFE_S before contact, or when the pursuer is not
   faster and does not catch it before the destination. Faster: riders "as fast or faster" (BK1_FASTER, GE2), foot
   only strictly faster (NR1c, TP1).
4. In contact (riders only): the run may go when the rider is NR_FASTER times faster than every pursuer in contact
   (NR1 and BK1 "much faster"). A pursuer in contact with another own unit too does not count.
5. Cannot escape: a rider out of contact first tries the run behind the nearest free own spears seen from the
   pursuer (twai_cavcycle.spear_point, as SV1 and F5; CH1's "wait behind the spears", cavalry.14): when that run leads
   away from it and passes the same test, "ESC1 <id> to spears" (move at a run). Else the rider counter-charges the
   pursuer ("ESC1 <id> counter": attack at a run; a missile rider gets the SV2 contact task flag, skirmish off), but
   never into the front of pike or spear foot (braced, as twai_invcheck I4): then the original run stays; foot
   stands and faces it ("ESC1 <id> faces": halt facing it). A decision holds at least ESC1_HOLD_S while its pursuer
   stays alive and within WR1_SEE_M (no flapping).
Log "ESC1: ..." on a decision change only (a decision outlives ticks without a run by WR1_QUIET_S). Switch ESC1_ON (False: the groups exactly as before). State tac._esc1.
Never raises. Imports the other TWAI modules lazily (no twai_tactics at load time).
"""
import math
import sys

ESC1_ON = True          # owner 23.11. (cavalry.18, new switches on); False = the groups exactly as before
ESC1_TURN_S = 1.5       # fallback only: twai_genguard.GE3_TURN_S (owner 21.11.), loss for a 180 deg turn
ESC1_START_S = 1.0      # fallback only: twai_genguard.GE3_START_S (owner 21.11.), loss to start from standing
ESC1_SAFE_M = 50.0      # guessed: twai_cavcycle.F5_SPEAR_BACK_M (40) + 10: this close to own spears or cover = safe
ESC1_SAFE_S = 1.0       # guessed: safe at least this long before the pursuer's contact
ESC1_STEP_S = 0.5       # forecast step (seconds)
ESC1_HOLD_S = 3         # guessed: a counter or face holds this long while its pursuer stays near (no flapping)
ESC1_CAV_FASTER = 1.0   # riders: an enemy at least this times the rider's speed_run is faster (BK1_FASTER, ">=")
ESC1_FOOT_FASTER = 1.0  # foot: an enemy above this times the unit's speed_run is faster (NR1c, TP1: strictly faster)
ESC1_PIKE_DEG = 90.0    # a pike front this wide counts (as twai_invcheck RISK_PIKE_DEG, I4); spears: PATH_SPEAR_FRONT_DEG
COVER_ROLES = ("shock_cav", "melee_cav")
SKIP_PREFIX = ("Withdraw", "Retreat", "Last stand", "Hopeless", "Fall back", "Sally", "General",
               "Guard general")   # hard exits; the general's own groups and his guards (GE1 to GE5) keep their rules
NEVER = ("withdraw", "rout", "keep", "release")
TASKS = ("move", "zone", "defend")
COUNTER = "ESC1 %s counter"
FACES = "ESC1 %s faces"
SAFE = "ESC1 %s to spears"


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def _val(mod, name, default):
    try:
        return float(getattr(_mod(mod), name))
    except Exception:  # noqa: BLE001
        return default


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def _mem(tac, now):
    m = tac.__dict__.get("_esc1")
    if m is None or now < m.get("tick", now):   # a new battle
        m = tac.__dict__["_esc1"] = {"tick": now, "dec": {}, "err": False}
    m["tick"] = now
    return m


def speed(tac, u):
    """speed_run from the unit json (twai_noretreat.speed), None if unknown."""
    try:
        return _mod("twai_noretreat").speed(tac, u)
    except Exception:  # noqa: BLE001
        return None


def runner(tac, u):
    """Riders (kind cav) and melee foot (kind inf, no NR1 free role). Missile foot and skirmishers keep their own rules
    (NR1 free roles, as NR1c and TP1; MS1 covers them), artillery and other kinds too."""
    k = u.get("kind")
    if k == "cav":
        return True
    try:
        return k == "inf" and not _mod("twai_noretreat").free_role(tac, u)
    except Exception:  # noqa: BLE001
        return False


def dest(g, u, by):
    """Destination of u in group g: its position entry, else the group's shift applied to u, else None."""
    for p in g.get("positions") or []:
        if p.get("unit") == u["id"]:
            return (float(p["x"]), float(p["z"]))
    to = g.get("to")
    if not to:
        return None
    ids = [x for x in g.get("units") or () if x in by]
    if len(ids) > 1:   # a line group: "to" is the line centre, the unit moves by the group's shift
        cx = sum(float(by[x]["x"]) for x in ids) / len(ids)
        cz = sum(float(by[x]["z"]) for x in ids) / len(ids)
        return (float(u["x"]) + float(to[0]) - cx, float(u["z"]) + float(to[1]) - cz)
    return (float(to[0]), float(to[1]))


def loss(u, to):
    """Seconds u loses before it runs at speed to `to`: GE3's time loss (twai_genguard, owner 21.11.), GE3_TURN_S for a
    180 deg turn scaled by the angle between its bearing and the way, plus GE3_START_S from standing (0 while it moves).
    A unit that already runs that way loses nothing."""
    turn_s = _val("twai_genguard", "GE3_TURN_S", ESC1_TURN_S)
    start_s = _val("twai_genguard", "GE3_START_S", ESC1_START_S)
    dx, dz = to[0] - float(u["x"]), to[1] - float(u["z"])
    b, ang = u.get("bearing"), 0.0
    if b is not None and (abs(dx) > 1e-6 or abs(dz) > 1e-6):
        ang = abs((math.degrees(math.atan2(dx, dz)) - float(b) + 180.0) % 360.0 - 180.0)
    return turn_s * ang / 180.0 + (0.0 if u.get("moving") else start_s)


def pursuers(tac, st, u, to, foes, own, now):
    """[(distance, enemy, in contact)] the run of u to `to` turns its back on, nearest first (rule 2)."""
    T, NR, SV = _mod("twai_tactics"), _mod("twai_noretreat"), _mod("twai_skirmevade")
    near_m = _val("twai_chaserun", "WR1_NEAR_M", 80.0)
    see_m = _val("twai_chaserun", "WR1_SEE_M", 150.0)
    cav_mps = _val("twai_chaserun", "WR1_CLOSE_MPS", 1.5)
    foot_m = _val("twai_skirmevade", "SV1_FOOT_M", 60.0)
    foot_mps = _val("twai_skirmevade", "SV1_CLOSE_MPS", 1.5)
    here, C = _p(u), T.CONTACT
    way = (to[0] - here[0], to[1] - here[1])
    others = [x for x in own if x["id"] != u["id"]]
    out = []
    for e in foes or ():
        if e.get("side") == u.get("side") or e.get("routing") or (e.get("men") or 0) <= 0 \
                or e.get("visible") is False or e.get("kind") == "ship":
            continue
        r = _role(tac, e)
        if r in NR.CHASE_SKIP or not NR._alt_ok(u, e):
            continue
        d = _d(here, _p(e))
        if d > see_m:
            continue
        if d > 0.5 and way[0] * (e["x"] - here[0]) + way[1] * (e["z"] - here[1]) >= 0:
            continue   # the run does not turn its back on e (F5 turns_back: over 90 deg)
        if d <= C:
            if not any(_d(_p(x), _p(e)) <= C for x in others):   # in contact with another own unit too: held
                out.append((d, e, True))
            continue
        if T.is_cav(r) or e.get("kind") == "cav":
            RP = _mod("twai_reply")   # REPLY1 (d): a rider winning its melee before the run ends chases too
            if not (RP.free_cav(tac, st, e, others, _d(here, to) / max(0.5, speed(tac, u) or 0.5))
                    if RP.REPLY1_ON else tac.is_free_cav(e, others)):
                continue
            lim, rate = (near_m, cav_mps)
        else:
            if tac.contacts(e, others):
                continue
            lim, rate = (0.0, foot_mps)
            if d > foot_m:
                continue
        if d > lim:
            v = SV.approach(tac, e, u, now)
            if v is None or v < rate:
                continue
        out.append((d, e, False))
    return sorted(out, key=lambda t: (t[0], t[1]["id"]))


def safety(tac, st, u, foes, own, moving=()):
    """[(point, id)] of own safety: spears, pikes, hoplites not in contact; shock or melee riders not in contact and
    not moving away (moving: ids whose group takes them more than NR_LEAVE_M away)."""
    T, NR = _mod("twai_tactics"), _mod("twai_noretreat")
    out = []
    for x in own:
        if x["id"] == u["id"] or x.get("routing") or (x.get("men") or 0) <= 0 or x.get("general"):
            continue
        r = _role(tac, x)
        spear = x.get("kind") != "cav" and T.is_spear(tac.db.get(x["type"]) or {}, r)
        cover = x.get("kind") == "cav" and r in COVER_ROLES and x["id"] not in moving
        if (spear or cover) and not NR.touching(x, foes):
            out.append((_p(x), x["id"]))
    return out


def forecast(u, to, e, vr, ve, turn, safe):
    """(caught time or None, (safe time, id) or None, arrival time) of the straight run of u to `to` at vr after
    `turn` s, against e at ve heading for it (contact at CONTACT between unit centres); safe: [(point, id)]."""
    C = _val("twai_tactics", "CONTACT", 25.0)
    here, ep = _p(u), _p(e)
    L = _d(here, to)
    arrive = turn + L / vr
    ux, uz = ((to[0] - here[0]) / L, (to[1] - here[1]) / L) if L > 1e-6 else (0.0, 0.0)
    caught = safe_t = None
    t, end = 0.0, arrive
    while t <= end + 1e-9:
        s = min(max(0.0, t - turn) * vr, L)
        r = (here[0] + ux * s, here[1] + uz * s)
        if safe_t is None:
            hit = [sid for q, sid in safe if _d(r, q) <= ESC1_SAFE_M]
            if hit:
                safe_t = (t, hit[0])
                end = max(end, t + ESC1_SAFE_S)
        if _d(r, ep) - C <= ve * t:
            caught = t
            break
        t += ESC1_STEP_S
    return caught, safe_t, arrive


def _one(tac, u, to, e, touch, vr, rider, safe_all, via=None):
    """(ok, why) for one pursuer e (rules 3 and 4), or None when a speed is unknown."""
    ve = speed(tac, e)
    if not vr or not ve:
        return None
    sp = "%.1f vs %.1f m/s" % (vr, ve)
    if touch:
        k = _val("twai_noretreat", "NR_FASTER", 1.4)
        return (vr >= k * ve), "in contact, %s, %s %s x faster" % (sp, "at least" if vr >= k * ve else "not", k)
    faster = ve >= ESC1_CAV_FASTER * vr if rider else ve > ESC1_FOOT_FASTER * vr
    ep = _p(e)
    turn = loss(u, via[0] if via else to)   # SV3: a side leg first (twai_evadeturn), the real path
    safe = [(q, sid) for q, sid in safe_all if _d(to, q) <= ESC1_SAFE_M and _d(q, ep) < _d(to, ep)]
    caught, sf, arrive = _mod("twai_evadeturn").forecast(u, list(via) + [to], e, vr, ve, turn, safe) if via \
        else forecast(u, to, e, vr, ve, turn, safe)
    ct = "contact in %.1f s" % caught if caught is not None else "no contact on the way"
    if sf is not None and (caught is None or sf[0] + ESC1_SAFE_S <= caught):
        return True, "safe at %s in %.1f s, %s, %s" % (sf[1], sf[0], ct, sp)
    if not faster and caught is None:
        return True, "not faster, %s, %s (%.0f s run)" % (sp, ct, arrive)
    if caught is not None:
        return False, "%s%s, %s%s" % (ct, " after a %.1f s turn and start" % turn if turn else "", sp,
                                      ", safe at %s only in %.1f s" % (sf[1], sf[0]) if sf else ", no safety on the way")
    return False, "faster, %s, no own spears or cover at the end of the run" % sp


def can_escape(tac, st, u, to, foes, own=None, now=None, moving=(), via=None):
    """ESC1's shared test: may unit u run to `to`? (ok, pursuer, why, in contact) for the first pursuer that blocks
    the run (nearest first), else for the nearest pursuer; None without a pursuer or with unknown speeds. ok is True
    when it reaches safety ESC1_SAFE_S before contact, or when no pursuer is faster and none catches it on the way.
    Raises on bad input (apply catches)."""
    if now is None:
        now = st.get("tick") or 0
    own = list(tac.own(st)) if own is None else own
    rider = u.get("kind") == "cav"
    to = _mod("twai_gen4").zero_way(tac, st, u, to, foes)   # GEN4 F3: a zero length way is judged as the way back
    ps = pursuers(tac, st, u, to, foes, own, now)
    if not ps:
        return None
    vr = speed(tac, u)
    safe_all = safety(tac, st, u, foes, own, moving)
    first = None
    for _d0, e, touch in ps:
        if touch and not rider:
            continue
        res = _one(tac, u, to, e, touch, vr, rider, safe_all, via)
        if res is None:
            continue
        if not res[0]:
            return False, e, res[1], touch
        first = first or (True, e, res[1], touch)
    return first


def braced(tac, e, u):
    """True when e is pike or spear foot (role pike_inf, spear_inf or a json spear, as twai_invcheck I4) with its front
    to u: the bearing from e to u within ESC1_PIKE_DEG (pikes) or twai_exec.PATH_SPEAR_FRONT_DEG (spears, 70) of its
    facing. An unknown facing counts as front. Owner: cavalry never charges braced spears or pikes frontally.
    HOP1: role pike_inf means pikes and hoplites here on purpose (both get the wider cone, rider safety, cavalry.20)."""
    T = _mod("twai_tactics")
    r = _role(tac, e)
    if e.get("kind") == "cav" or T.is_cav(r):
        return False
    pike = r == "pike_inf"
    if not pike and not T.is_spear(tac.db.get(e.get("type")) or {}, r):
        return False
    b = e.get("bearing")
    if b is None:
        return True
    to_u = math.degrees(math.atan2(float(u["x"]) - float(e["x"]), float(u["z"]) - float(e["z"])))
    ang = abs((to_u - float(b) + 180.0) % 360.0 - 180.0)
    return ang <= (ESC1_PIKE_DEG if pike else _val("twai_exec", "PATH_SPEAR_FRONT_DEG", 70.0))


def _skip(tac, st, u, g, now):
    """True when the group of u is no run ESC1 judges (rule 1)."""
    name = str(g.get("name") or "")
    if g.get("task") not in TASKS or name.startswith(SKIP_PREFIX):
        return True
    if name.startswith("CH1 ") and name.endswith(" breaks off"):
        return True   # CH1 R3 break off: BK1 judges it
    b = ((tac.__dict__.get("_bk1") or {}).get("u") or {}).get(u["id"])
    if b and (b.get("turn") or b.get("on") or (b.get("end") is not None
                                                and now - b["end"] <= _val("twai_cavbreak", "BK1_NO_S", 15))):
        return True   # BK1 window: its break off, its turn or its no re-charge lock
    try:
        c = _mod("twai_arbclaim").claim_of(tac, u["id"], now)
    except Exception:  # noqa: BLE001
        c = None
    return bool(c) and c.get("cls") in ("exit", "emergency")


def safe_run(tac, st, u, e, foes, own, now, moving=()):
    """Riders (rule 5): (point, spear id, why) of a run behind the nearest free own spears seen from e
    (twai_cavcycle.spear_point, as SV1 and F5) that leads away from e and passes can_escape, else None. A rider that
    already stands there stays (the pursuer runs into the spears, cavalry.16)."""
    try:
        pt, sid = _mod("twai_cavcycle").spear_point(tac, st, u, e, foes)
    except Exception:  # noqa: BLE001
        return None
    if pt is None or sid not in {x for _q, x in safety(tac, st, u, foes, own, moving)}:
        return None   # no free own spears (spear_point's plain foot fallback is no safety)
    here = _p(u)
    if _d(here, pt) <= _val("twai_noretreat", "NR_LEAVE_M", 12.0):
        return (float(pt[0]), float(pt[1])), sid, "stands behind them"
    if (pt[0] - here[0]) * (e["x"] - here[0]) + (pt[1] - here[1]) * (e["z"] - here[1]) >= 0:
        return None   # the way to the spears leads toward e: no run past it
    r = can_escape(tac, st, u, (float(pt[0]), float(pt[1])), foes, own, now, moving,
                   _mod("twai_evadeturn").plan(tac, st, u, (float(pt[0]), float(pt[1])), e, foes))   # SV3 path
    if r is not None and not r[0]:
        return None
    return (float(pt[0]), float(pt[1])), sid, (r[2] if r else "no pursuer behind that run")


def _group(u, e, alt=None):
    uid = u["id"]
    if alt is not None:   # rule 5: a run to own spears that wins
        return {"name": SAFE % uid, "units": [uid], "task": "move", "to": [alt[0][0], alt[0][1]], "shape": "free",
                "positions": [{"unit": uid, "x": alt[0][0], "z": alt[0][1]}], "face": [float(e["x"]), float(e["z"])],
                "run": True}
    if u.get("kind") == "cav":
        return {"name": COUNTER % uid, "units": [uid], "task": "attack", "target": e["id"], "run": True,
                "on_target_lost": "halt", "cycle": False}
    return {"name": FACES % uid, "units": [uid], "task": "halt", "face": [float(e["x"]), float(e["z"])],
            "run": False}


def _put(groups, uid, new):
    for g in list(groups):
        us = g.get("units") or []
        if uid in us:
            g["units"] = [x for x in us if x != uid]
            if g.get("positions"):
                g["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
            if not g["units"]:
                groups.remove(g)
    groups.append(new)


def _say(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def apply(tac, st, groups, foes):
    """Tactician.step hook after WR1 (last group writer before ARB0). Never raises."""
    if not ESC1_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as ex:  # noqa: BLE001
        m = tac.__dict__.setdefault("_esc1", {"tick": 0, "dec": {}, "err": False})
        if not m.get("err"):
            m["err"] = True
            _say(tac, "ESC1 error: %s: %s, groups unchanged this tick" % (type(ex).__name__, ex))


def _apply(tac, st, groups, foes):
    if st.get("phase") == "deploy" or not groups or getattr(tac, "hopeless", False):
        return
    now = st.get("tick") or 0
    m = _mem(tac, now)
    NR = _mod("twai_noretreat")
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or ()}
    own = list(tac.own(st))
    skip = set(getattr(tac, "withdrawn", None) or ()) | set(getattr(tac, "hands_off", None) or ())
    gof = {x: g for g in groups for x in g.get("units") or ()}
    runs = {}
    for u in own:
        g = gof.get(u["id"])
        to = dest(g, u, by) if g and g.get("task") in TASKS else None
        if to is not None and _d(_p(u), to) > NR.NR_LEAVE_M:
            runs[u["id"]] = (g, to)
    see_m = _val("twai_chaserun", "WR1_SEE_M", 150.0)
    out, judged = [], set()
    for u in own:
        uid = u["id"]
        if uid not in runs or u.get("general") or u.get("routing") or uid in skip or not runner(tac, u):
            continue
        g, to = runs[uid]
        if _skip(tac, st, u, g, now):
            continue
        if u.get("kind") != "cav" and NR.touching(u, foes):
            continue   # foot in melee: NR1 decides whether it may leave
        judged.add(uid)
        res = can_escape(tac, st, u, to, foes, own, now, set(runs), _mod("twai_evadeturn").via(tac, g))   # SV3
        rec = m["dec"].get(uid)
        held = None
        if rec and rec["do"] != "run" and now - rec["t0"] < ESC1_HOLD_S and (res is None or res[0]):
            e0 = by.get(rec["e"])
            if e0 and not e0.get("routing") and (e0.get("men") or 0) > 0 and _d(_p(u), _p(e0)) <= see_m:
                res, held = (False, e0, "holds %d s" % ESC1_HOLD_S, False), rec   # no flapping
        if res is None:
            if rec and rec["do"] != "run":
                _say(tac, "ESC1: %s free of %s (no pursuer behind its run), back to %s" % (
                    uid, rec["e"], g.get("name") or "its orders"))
            m["dec"].pop(uid, None)
            continue
        ok, e, why, touch = res
        do, alt = ("run", None) if ok else ("counter" if u.get("kind") == "cav" else "face", None)
        if held is not None:
            do, alt = held["do"], held.get("to")
        elif not ok and do == "counter" and not touch:
            alt = safe_run(tac, st, u, e, foes, own, now, set(runs))   # riders: a run to own spears that wins
            if alt is not None:
                do, why = "safe", "%s; to %s: %s" % (why, alt[1], alt[2])
        if do == "counter" and braced(tac, e, u):   # never into a pike or spear front: the run stays
            ok, do, alt, why = True, "run", None, "%s; no counter into the braced front of %s" % (why, e["id"])
        if rec is not None and rec["do"] == do and (ok or rec["e"] == e["id"]):   # a run: any pursuer, one line
            rec["seen"] = now
            if held is None:
                rec["to"] = alt
        else:
            m["dec"][uid] = {"do": do, "e": e["id"], "t0": now, "to": alt, "seen": now}
            if ok:
                _say(tac, "ESC1: %s may run from %s (%s): %s" % (uid, e["id"], why, g.get("name") or "move"))
            else:
                _say(tac, "ESC1: %s cannot escape %s (%s): %s, no back turned (was %s)" % (
                    uid, e["id"], why, {"counter": "counter-charges it", "face": "stands and faces it",
                                        "safe": "runs to own spears %s instead" % (alt or ("", "?"))[1]}[do],
                    g.get("name") or "move"))
        if not ok:
            out.append((u, e, do, why, alt))
    quiet = _val("twai_chaserun", "WR1_QUIET_S", 6.0)
    for uid in [k for k, r in m["dec"].items() if k not in judged and now - r.get("seen", now) > quiet]:
        m["dec"].pop(uid, None)   # no run to judge for WR1_QUIET_S: the episode is over (one log line per episode)
    for u, e, do, why, alt in out:
        _put(groups, u["id"], _group(u, e, alt if do == "safe" else None))
        _mod("twai_ladder").note(tac, u["id"], "ESC1", do, now)   # LAD1: plan-time R row (record only)
        if do == "safe":   # SV3: the run to own spears turns away from the threat first
            _mod("twai_evadeturn").turn(tac, st, groups[-1], u, e, foes)
        if do == "counter" and _role(tac, u) == "missile_cav":
            if isinstance(st.get("sv1_skirm"), set):
                st["sv1_skirm"].discard(u["id"])
            st.setdefault("sv2_contact", set()).add(u["id"])   # SK1: a contact task, skirmish off at once
        try:
            tac.notes[u["id"]] = "ESC1: %s %s (cannot escape: %s); %s" % (
                {"counter": "counter-charges", "face": "stands and faces", "safe": "runs to own spears from"}[do],
                e["id"], why, tac.notes.get(u["id"]) or "-")   # as NR1: the earlier note stays readable
        except Exception:  # noqa: BLE001
            pass
