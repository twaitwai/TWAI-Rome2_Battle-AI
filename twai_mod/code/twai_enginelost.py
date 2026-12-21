"""twai_enginelost.py - SE1 (owner 18.11.): siege attack, the crew of a lost siege engine waits with the others.

A unit that pushes or carries a tower, ladder or other engine to a wall piece keeps its assault job in
twai_siege.SiegeAttack.update_jobs until it is on the wall, until it docks, or until a refuse or climb timer ends it.
None of these fires when the engine is lost while the crew already gained ground and still stands more than
EQUIP_FOOT_M from the wall (G-test 18.11.: A1.2 stood 58 m before wall piece 62 for minutes, width 7 m, 144 men).

The state has no health or destroyed flag for vehicles: the bridge writes v=<i>,<x>,<z> only (functions seen:
position). A burnt engine may stay in the list as a wreck. Two triggers, both only for a wall piece job that is not
docked, up or a gallery, more than EQUIP_FOOT_M from the wall piece and more than ATT_DOCKED_D35_M from the dock line:
1. vehicle gone (fast): the unit is the known crew of a vehicle (veh_crew, or a running claim), no vehicle of the state
   stands within ATT_VEH_CREW_M of the crew or of the last seen vehicle position for SE1_GONE_S, and the crew moved
   less than SE1_STILL_M meanwhile (the bridge may cut its list or shift the numbers: a crew that pushes moves).
2. stands (any crew, vehicle or not): the unit moved less than SE1_STILL_M for SE1_STUCK_S while it was not in melee
   (no living enemy within the tactician's contact radius), had no running claim (occupy order, at most
   ATT_CLAIM_MAX_S) and gained SE1_GAIN_M since its job (re)started (else the refuse rule of update_jobs is in charge,
   60 s for towers). Engine destroyed or stuck: a crew that pushes moves about 1 m/s.
Then the job ends like the other drops in update_jobs: job popped, unit in no_equip and no_reocc (no take-over of a
vehicle or gallery later), its veh_crew entries removed. The vehicles it held (not rams or galleries) count as dead:
their veh_kind is removed each tick while they stand where they died, so update_vehicles gives them no new crew.
The unit is then one of the waiting foot ("rest"): it goes to the staging line, update_follow can send it up a docked
tower, and it goes in through an open gate with the others. Gate jobs (rams, twai_ramkeep) are never touched.

Switch SE1_ON. Hook: SiegeAttack.step, right before update_jobs. Never raises. Logs start with "SE1:"."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys

SE1_ON = True
SE1_GONE_S = 6          # no vehicle at the crew this long (the bridge refreshes the v= lines every 5 ticks)
SE1_STILL_M = 5.0       # ... and the crew moved less than this meanwhile (a crew that pushes moves about 1 m/s)
SE1_STUCK_S = 30        # a crew that stands this long out of melee is released, vehicle or not (G-test: A1.4 with a
                        # live tower stalled 15 s once, A1.2 stood for good)
SE1_GAIN_M = 10.0       # ... only after it gained this much since its job (re)started: a crew that never did is left to
                        # the refuse rule of update_jobs (10 m in ATT_REFUSE_S, towers ATT_REFUSE_SURE_S)


from twai_unitq import module_of as _sg


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


SE1_GAME_STUCK_S = 90   # CN1 21.12. (test 20261221_171647): A1.4 held its tower with the game AI (LG1), the game AI let it
#                         stand 30 s and SE1 sent it back to the staging line; a game AI job gets this long


def _mem(sa):
    m = getattr(sa, "se1", None)
    if m is None:
        m = sa.se1 = {"seen": {}, "gone": {}, "still": {}, "dead": {}, "nveh": None, "err": False}
    return m


def _log(sa, text):
    sa.tac.log("SE1: " + text)


def _known(sa, uid, j):
    """Vehicle numbers this crew is known to hold: veh_crew entries and a running claim."""
    out = [i for i, c in sa.veh_crew.items() if c == uid]
    cl = j.get("claim")
    if cl and cl[0] not in out:
        out.append(cl[0])
    return out


def _watched(sa, sg, uid, j, u, d):
    """Only wall piece jobs on the way: no gate, gallery, docked or up job, not at the foot of the wall or the dock."""
    if (j.get("what") != "wall piece" or j.get("gallery") or j.get("docked") or j.get("up")
            or sa.kinds.get(uid) == "gallery" or d <= getattr(sg, "EQUIP_FOOT_M", 30.0)):
        return False
    d35 = sg.dock_dist(sa.tac.city, u["x"], u["z"]) if hasattr(sg, "dock_dist") else None
    return d35 is None or d35 > getattr(sg, "ATT_DOCKED_D35_M", 18.0)


def _near_vehicle(veh, p, r):
    """(number, position) of the nearest vehicle of the state within r of p, or None."""
    best = None
    for i, v in veh.items():
        q = (v["x"], v["z"])
        dd = _d(p, q)
        if dd <= r and (best is None or dd < best[0]):
            best = (dd, i, q)
    return (best[1], best[2]) if best else None


def _in_melee(sa, st, u):
    """A living, not routing enemy within the tactician's contact radius (tac.contacts)."""
    tac = sa.tac
    foes = [e for e in tac.foes(st) if not TRIP.rt(e, "T01-157", "twai_enginelost._in_melee")]
    return bool(tac.contacts(u, foes))


def _timer(mem, uid, p, now):
    """Seconds the unit has stood within SE1_STILL_M of one spot (0 when it just moved)."""
    s = mem.get(uid)
    if s is None or _d(p, s[1]) >= SE1_STILL_M:
        mem[uid] = (now, p)
        return 0
    return now - s[0]


def release(sa, st, foot):
    """SE1: ends the assault job of every crew whose engine is lost (see the module text). Never raises."""
    if not SE1_ON:
        return []
    try:
        return _release(sa, st, foot)
    except Exception as e:      # never let SE1 break the siege attack
        m = _mem(sa)
        if not m["err"]:
            m["err"] = True
            try:
                _log(sa, "error %s: %s (SE1 skips this tick)" % (type(e).__name__, e))
            except Exception:
                pass
        return []


def _bury(sa, m, veh, crew_m):
    """Dead vehicles that still stand where they died get no new crew: no veh_kind, no take-over entry."""
    for i, q in m["dead"].items():
        v = veh.get(i)
        if v is None or _d((v["x"], v["z"]), q) > crew_m:
            continue
        sa.veh_kind.pop(i, None)
        sa.veh_free.pop(i, None)
        for uid, r in list(sa.reocc.items()):
            if r.get("i") == i:
                sa.reocc.pop(uid)


def _release(sa, st, foot):
    sg, m = _sg(sa), _mem(sa)
    now = st.get("tick") or 0
    veh = st.get("vehicles") or {}
    n = len(veh)
    if m["nveh"] is not None and n != m["nveh"]:
        _log(sa, "vehicles in the state %d -> %d (tick %s)" % (m["nveh"], n, now))
    m["nveh"] = n
    crew_m = getattr(sg, "ATT_VEH_CREW_M", 30.0)
    _bury(sa, m, veh, crew_m)
    by = {u["id"]: u for u in foot}
    done = []
    for uid, j in list(sa.jobs.items()):
        u = by.get(uid)
        if u is None:
            continue
        p = _p(u)
        d = _d(p, j["pos"])
        if not _watched(sa, sg, uid, j, u, d):
            m["gone"].pop(uid, None)
            m["still"].pop(uid, None)
            continue
        known = _known(sa, uid, j)
        last = m["seen"].get(uid)
        hit = _near_vehicle(veh, p, crew_m)
        if hit is None and last is not None:
            hit = _near_vehicle(veh, last, crew_m)
        if hit is not None and known:
            m["seen"][uid] = hit[1]     # last seen position of the vehicle of a known crew
        gone_s = 0
        if hit is None and known:
            gone_s = _timer(m["gone"], uid, p, now)
        else:
            m["gone"].pop(uid, None)
        stand_s = 0
        if j.get("claim") or j.get("start_d", 0.0) - d < SE1_GAIN_M or _in_melee(sa, st, u):
            m["still"].pop(uid, None)
        else:
            stand_s = _timer(m["still"], uid, p, now)
        if gone_s >= SE1_GONE_S:
            why = "lost its %s (vehicle %s gone from the state for %d s" % (
                sa.kinds.get(uid) or "equipment", ",".join(str(i) for i in known), gone_s)
            if last:
                why += ", last seen at (%.0f, %.0f)" % last
        elif stand_s >= (SE1_GAME_STUCK_S if j.get("game") else SE1_STUCK_S):   # CN1 21.12.: the game AI may wait
            why = "stands %d s with its %s, engine destroyed or stuck (%s" % (
                stand_s, sa.kinds.get(uid) or "equipment",
                "vehicle %s still in the state at (%.0f, %.0f)" % (hit[0], hit[1][0], hit[1][1]) if hit
                else "no vehicle near it in the state")
        else:
            continue
        _drop(sa, m, uid, j, d, known, hit, veh, why)
        done.append(uid)
    return done


def _drop(sa, m, uid, j, d, known, hit, veh, why):
    sa.jobs.pop(uid, None)
    sa.no_equip.add(uid)
    sa.no_reocc.add(uid)
    for i, c in list(sa.veh_crew.items()):
        if c == uid:
            sa.veh_crew.pop(i)
    dead = list(known)
    if hit is not None and hit[0] not in dead and sa.veh_crew.get(hit[0]) in (None, uid):
        dead.append(hit[0])     # the engine it stood at (also of a crew that was never known, e.g. ladders)
    for i in dead:
        if sa.veh_kind.get(i) in ("ram", "gallery"):
            continue            # rams: twai_ramkeep; galleries: twai_gallery (SE2) or gallery_step
        v = veh.get(i)
        q = (v["x"], v["z"]) if v is not None else (hit[1] if hit and hit[0] == i else m["seen"].get(uid))
        if q is not None:
            m["dead"][i] = q
            sa.veh_kind.pop(i, None)
            sa.veh_free.pop(i, None)
    m["gone"].pop(uid, None)
    m["still"].pop(uid, None)
    m["seen"].pop(uid, None)
    stage = (getattr(sa, "sector", None) or {}).get("stage")
    _log(sa, "%s %s, %.0f m before wall piece %d): back to the staging line%s, waits with the others for a docked "
             "tower or an open gate" % (uid, why, d, j["k"], " at (%.0f, %.0f)" % (stage[0], stage[1]) if stage else ""))


def drop_crew(sa, uid, k, d, known, hit, veh, why):
    """SE2 (twai_gallery): _drop for a crew without an assault job (a gallery crew); k = its wall piece for the log.
    A gallery keeps its veh_kind (no new crew from update_vehicles), twai_gallery marks it done."""
    _drop(sa, _mem(sa), uid, {"k": k}, d, known, hit, veh, why)
