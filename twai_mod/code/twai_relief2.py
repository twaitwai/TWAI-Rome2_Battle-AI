"""twai_relief2.py - H4: relieve clearly losing foot (switch RELIEF2_ON in twai_tactics.py, default off).

Why: NR1 (twai_noretreat.py) lets a foot unit leave a melee only when another own unit has taken over the fight (in
contact for NR_RELIEF_S s with NR_RELIEF_MEN of its men). Relief is the only way out of a lost fight. The old relief
(Tactician.handle_relief) fired mostly on time (90 s in melee, also for winning units: session 20261111_182324 A1.6
-0 vs -9 men) and only from line 1 to line 2; a unit losing 27 men in 10 s got a reliever stuck in its own melee
(session 20261112_190916 A1.2).

Rules (one call per tick from the tactician's group emission, before the old relief):
1. Clearly losing: own foot (melee, spear, pike) in melee scores loss rate against the enemies in contact (last
   R2_WINDOW_S s, percent per minute), men ratio, fatigue (B1a/B1b), flank or rear contact (H6 angles), wavering
   (the general's estimate in twai_genabil). Score >= R2_SCORE for R2_HOLD_S s, own rate >= R2_RATE_MIN and above the
   enemy's rate.
2. Reliever: fresh own foot of line 2 or the reserve (never line 1: its slot would open), not in contact, no other
   job, not worn down (twai_genabil WAVER_SHARE), at least NR_RELIEF_MEN of the loser's men, reachable in R2_REACH_S s (distance / speed_run of the unit json), cost = seconds + fatigue - matchup, the
   reserve gets a bonus (RS1) but its min_reserve is kept unless the battle state is behind or worse.
   No foot free: cavalry of the wings / line 2 / reserve charges the enemy's rear if it is open (the loser stays).
3. Hand-over: the reliever attacks the same enemy; the loser keeps fighting (NR1 keeps it) until the NR1 relief rule
   holds with the same clock (twai_noretreat.relievers), then it pulls back with the old retreat (Tactician.retreating,
   retreat_point behind the front), rests (no reliever for R2_REST_S s and until fatigue <= R2_REST_LEVEL) and comes
   back as line 2. The reliever takes its line 1 slot.
No import-time use of twai_tactics (it imports this module).
"""
import math

import twai_cmdhelp as CMDH   # CMD5a: the loan book refuses lent units, covers, cores, resting units
import twai_cmdassign as CA   # CMD5b: the commander orders requests, confirms, swaps, denies and re-routes helpers
import twai_genabil as GA
import twai_noretreat as NR
import twai_reliefhold as RH   # H4c: a live relief holds its reliever (switch RH.H4C_ON)
import twai_reserve as RS
import twai_tactics as T
import twai_strength as STR1M   # STR1 fix 09.12.
import twai_verdict as VD
import twai_vildef as VDF   # VIL4h (b): village defence lend of a quiet entry holder, very tired trigger

R2_WINDOW_S = 25          # loss rates over this many seconds
R2_RATE_MIN = 4.0         # own loss rate (percent of its men per minute) below this: not losing
R2_RATE_FLOOR = 2.0       # the enemy's rate counts as at least this (a ratio against nothing says nothing)
R2_LOSS_FULL = 3.0        # own rate this many times the enemy's: full loss share of the score
R2_MEN_FULL = 2.0         # enemy men in contact this many times the own: full men share
R2_TIRED_FROM = 2.0       # fatigue level (0 fresh .. 5 exhausted) above this counts, full at 5
W_LOSS, W_MEN, W_TIRED, W_FLANK, W_WAVER = 0.40, 0.20, 0.15, 0.10, 0.15   # weights of the score (sum 1.0)
R2_SCORE = 0.6            # clearly losing at or above this score ...
R2_HOLD_S = 3             # ... for this many seconds in a row
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf")
CAV_ROLES = ("shock_cav", "melee_cav")
FOOT_FROM = ("line2", "reserve")                              # tactician roles a foot reliever may come from
CAV_FROM = ("hammer_left", "hammer_right", "line2", "reserve")
R2_REACH_S = 40.0         # a reliever arrives within this many seconds
R2_FRESH_MAX = 2.0        # a reliever is at most this tired (winded)
R2_FAT_S = 10.0           # cost: seconds per fatigue level
R2_MATCH_W = 1.0          # cost: seconds per point of matchup (stronger against the enemy = cheaper)
R2_RESERVE_BONUS = 15.0   # cost: seconds off for a reserve unit (RS1: the reserve is there for this)
R2_JOB_S = 60             # a foot relief without hand-over ends after this long
R2_REST_S = 45            # a relieved unit is no reliever for this long ...
R2_REST_LEVEL = 1.5       # ... and then only at or below this fatigue level
R2_CAV_REACH_S = 25.0     # a rider reaches the enemy's rear within this many seconds
R2_CAV_REAR_M = 30.0      # rear point: this far behind the enemy, seen from the losing unit
R2_CAV_CLEAR_M = 40.0     # the rear is open: no other enemy this close to the rear point
R2_CAV_JOB_S = 45         # a cavalry relief lasts this long at most (then the rider goes back to its role)


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _alive(u):
    return u["men"] > 0 and not u["routing"]


def _mem(tac):
    m = getattr(tac, "_h4", None)
    if m is None:
        m = tac._h4 = {"pair": {}, "jobs": {}, "rest": {}, "over": {}, "said": set()}
    return m


def _say(tac, mem, key, text):
    if key not in mem["said"]:
        mem["said"].add(key)
        tac.log(text)


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa
        return None


def is_foot(tac, u):
    """Melee foot (not the general): the units this module relieves."""
    return _role(tac, u) in FOOT_ROLES and not tac.is_general(u)


def _fat(tac, uid):
    f = getattr(tac, "fatigue", None)
    try:
        return float(f.level(uid, 0.0)) if f is not None else 0.0
    except Exception:  # noqa
        return 0.0


def _rate(tac, us, now):
    """Losses of the units us in percent of their men per minute over R2_WINDOW_S."""
    lost = sum(tac.losses(u["id"], now, R2_WINDOW_S) for u in us)
    base = sum(u["men"] for u in us) + lost
    return 100.0 * lost / base * 60.0 / R2_WINDOW_S if base > 0 else 0.0


def _clamp(v):
    return max(0.0, min(1.0, v))


def flanked(u, near):
    """Enemies in contact from two sides (H6 ENVELOP_DEG) or one in the back (H6 REAR_DEG)."""
    dirs = [VD._dir(u, e) for e in near]
    if any(VD._adiff(dirs[i], dirs[j]) >= VD.ENVELOP_DEG for i in range(len(dirs)) for j in range(i + 1, len(dirs))):
        return True
    return u.get("bearing") is not None and any(VD._adiff(u["bearing"], x) >= VD.REAR_DEG for x in dirs)


def wavering(tac, u, now):
    """The general's estimate (twai_genabil): weak or losing men fast while in contact."""
    init = tac.init_men.get(u["id"], u["men"]) or 1
    return u["men"] < GA.WAVER_SHARE * init or tac.losses(u["id"], now) >= GA.WAVER_LOSS


def score(tac, u, near, now):
    """(score 0..1, facts) for own unit u in contact with the enemies near."""
    own_r, foe_r = _rate(tac, [u], now), _rate(tac, near, now)
    men = STR1M.ratio_power(tac, u) / float(max(1, sum(STR1M.ratio_power(tac, e) for e in near)))
    tired, flank, waver = _fat(tac, u["id"]), flanked(u, near), wavering(tac, u, now)
    s = (W_LOSS * _clamp((own_r / max(foe_r, R2_RATE_FLOOR) - 1.0) / (R2_LOSS_FULL - 1.0))
         + W_MEN * _clamp((1.0 / max(men, 0.01) - 1.0) / (R2_MEN_FULL - 1.0))
         + W_TIRED * _clamp((tired - R2_TIRED_FROM) / (5.0 - R2_TIRED_FROM))
         + (W_FLANK if flank else 0.0) + (W_WAVER if waver else 0.0))
    return s, {"own": own_r, "foe": foe_r, "men": men, "tired": tired, "flank": flank, "waver": waver}


def losing(tac, u, near, now):
    """(clearly losing now, score, facts): score high enough, own rate high enough and above the enemy's."""
    s, f = score(tac, u, near, now)
    return s >= R2_SCORE and f["own"] >= R2_RATE_MIN and f["own"] > f["foe"], s, f


def _engaged(tac, u, foes):
    return any(_d(u, e) < T.CONTACT * 1.4 for e in foes)


def _speed(tac, u):
    return NR.speed(tac, u)


def _resting(tac, mem, uid, now):
    if CA.rr_pass(tac, uid, None):   # CMD5b: a re-routed helper passes the rest
        return False
    t = mem["rest"].get(uid)
    if t is None:
        return False
    if now - t < R2_REST_S or _fat(tac, uid) > R2_REST_LEVEL:
        return True
    mem["rest"].pop(uid, None)
    return False


def _busy(tac, mem):
    return {j["rel"] for j in mem["jobs"].values()} | set(mem["jobs"])


def _free(tac, st, foes, mem, used, roles, kinds, now):
    """Own units free to relieve: right tactician role and unit role, not in contact, no job, not resting."""
    skip = used | _busy(tac, mem) | set(tac.retreating) | set(getattr(tac, "withdrawn", ()) or ()) \
        | set(getattr(tac, "hands_off", ()) or ()) | __import__("twai_plantask").locked(tac, st)   # PT1: no planned unit
    return [v for v in tac.own(st) if v["id"] not in skip and tac.roles.get(v["id"]) in roles
            and _role(tac, v) in kinds and not tac.is_general(v) and not _engaged(tac, v, foes)
            and not _resting(tac, mem, v["id"], now) and _fat(tac, v["id"]) <= R2_FRESH_MAX
            and v["men"] >= GA.WAVER_SHARE * (tac.init_men.get(v["id"], v["men"]) or 1)   # not worn down itself
            and not CMDH.refuse(tac, st, v, "H4")]   # CMD5a: the loan book


def _reserve_ok(tac, st, foes, mem, used, now):
    """RS1: the reserve keeps min_reserve free foot units unless the battle state is behind or worse."""
    level = getattr(getattr(tac, "verdict", None), "level", "even")
    if level in RS.ALL_IN_LEVELS:
        return True
    keep = max(0, int((tac.plan or {}).get("min_reserve", 1) or 0))
    return len(_free(tac, st, foes, mem, used, ("reserve",), FOOT_ROLES, now)) > keep


def strong(tac, v, u):
    """v can take over from u by the NR1 men rule (else the hand-over could never come)."""
    return v["men"] >= NR.NR_RELIEF_MEN * u["men"]


def choose_foot(tac, st, foes, mem, used, u, e, now):
    """(cost, unit) of the best foot reliever for own unit u against enemy e, or None."""
    cands = _free(tac, st, foes, mem, used, FOOT_FROM, FOOT_ROLES, now)
    if not _reserve_ok(tac, st, foes, mem, used, now):
        cands = [v for v in cands if tac.roles.get(v["id"]) != "reserve"]
    jobs = getattr(tac, "rs_job", None) or {}
    best = None
    for v in cands:
        if (v["id"] in jobs and jobs[v["id"]][0] != e["id"]) or not strong(tac, v, u):
            continue                                   # RS1 sent it to another fight, or too weak
        sp = _speed(tac, v)
        if not sp:
            continue                                   # no speed in the json: no estimate, no relief
        eta = _d(v, e) / sp
        if eta > R2_REACH_S:
            continue
        cost = (eta + R2_FAT_S * _fat(tac, v["id"])
                - R2_MATCH_W * T.matchup(tac.db, v, _role(tac, v), e, _role(tac, e))
                - (R2_RESERVE_BONUS if tac.roles.get(v["id"]) == "reserve" else 0.0))
        su = getattr(tac, "su1", None)   # SU1: +100 for a late reliever and for a blocked lane (twai_support)
        cost += su.late_cost(tac, v, u, e, eta) if su else 0.0
        cost += CA.lend_cost(tac, st, v, u, "H4", cost)   # CMD5b: the commander's cost (swap, deny INF, pull)
        if cost >= CA.INF:
            continue
        if best is None or cost < best[0]:
            best = (cost, v)
    return best


def rear_point(u, e):
    """Behind enemy e as seen from the own unit u."""
    d = _d(u, e) or 1.0
    return (e["x"] + (e["x"] - u["x"]) / d * R2_CAV_REAR_M, e["z"] + (e["z"] - u["z"]) / d * R2_CAV_REAR_M)


def choose_cav(tac, st, foes, mem, used, u, e, now):
    """A free rider that reaches the open rear of e (u pinned at the front), or None."""
    rp = rear_point(u, e)
    if any(f["id"] != e["id"] and math.hypot(f["x"] - rp[0], f["z"] - rp[1]) < R2_CAV_CLEAR_M for f in foes):
        return None
    best = None
    for v in _free(tac, st, foes, mem, used, CAV_FROM, CAV_ROLES, now):
        if CA.lend_cost(tac, st, v, u, "H4") >= CA.INF:   # CMD5b: denied by the commander
            continue
        sp = _speed(tac, v)
        eta = math.hypot(v["x"] - rp[0], v["z"] - rp[1]) / sp if sp else None
        if eta is not None and eta <= R2_CAV_REACH_S and (best is None or eta < best[0]):
            best = (eta, v)
    return best and best[1]


def _group(rid, eid, cav):
    g = {"name": "Relief %s" % rid, "units": [rid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "nearest"}
    if cav:
        g["attack_from"] = "rear"
    return g


def _hand_over(tac, st, mem, uid, job, now):
    """The reliever has taken over (NR1 rule): the loser pulls back behind the front and rests."""
    rid, eid = job["rel"], job["foe"]
    t0 = mem["pair"].get((rid, eid), now)
    tac.retreating[uid] = now
    if tac.roles.get(rid) in FOOT_FROM:
        tac.roles[rid] = "line1"
    tac.assign[rid] = (eid, now)
    tac.assign.pop(uid, None)
    (getattr(tac, "rs_job", None) or {}).pop(rid, None)
    mem["rest"][uid] = now
    u = st["by_id"][uid]
    try:
        back = tac.retreat_point(u)
    except Exception:  # noqa
        back = (u["x"], u["z"])
    tac.notes[uid] = "H4: relieved by %s, pulls back to rest" % rid
    tac.log("H4: %s handed over to %s after %d s, falls back to (%.0f, %.0f)" % (uid, rid, now - t0, back[0], back[1]))


def _run_jobs(tac, st, foes, mem, used, now, groups):
    by = st["by_id"]
    own = tac.own(st)
    skip = set(getattr(tac, "withdrawn", ()) or ()) | set(getattr(tac, "hands_off", ()) or ())
    for uid, job in list(mem["jobs"].items()):
        u, v = by.get(uid), by.get(job["rel"])
        near = NR.touching(u, foes) if u and _alive(u) else []
        e = by.get(job["foe"])
        if near and (e is None or not _alive(e) or e["id"] not in {x["id"] for x in near}):
            e = max(near, key=lambda x: x["men"])        # the old enemy is gone: the strongest one in contact
            job["foe"] = e["id"]
        why = None
        if not u or not _alive(u) or uid in tac.retreating:
            why = "the unit is gone"
        elif not v or not _alive(v):
            why = "the reliever is gone"
        elif job["rel"] in used and not RH.same(tac, st, job, uid, near):   # H4c: Claude's attack on its enemy keeps it
            why = "the reliever has another order"
        elif not near:
            why = "no enemy in contact any more"
        elif job["cav"] and now - job["t0"] > R2_CAV_JOB_S:
            why = "cavalry charge over"
        elif not job["cav"] and now - job["t0"] > R2_JOB_S and (job["rel"], e["id"]) not in mem["pair"]:
            why = "no contact in %d s" % R2_JOB_S
        elif not job["cav"] and now - job["t0"] > 2 * R2_JOB_S:
            why = "no hand-over in %d s" % (2 * R2_JOB_S)
        elif CA.rerouted(tac, job["rel"], "H4", job["t0"]):   # CMD5b
            why = "re-routed by CMD5"
        why = why or VDF.recall(tac, st, job, foes)   # VIL4h (b): a lent entry holder's street is no longer quiet
        if why:
            mem["jobs"].pop(uid, None)
            tac.log("H4: relief of %s by %s ended (%s)" % (uid, job["rel"], why))
            continue
        if v["id"] not in used:   # H4c: kept for the same relief of another writer: its group stays, no second one
            groups.append(_group(v["id"], e["id"], job["cav"]))
            used.add(v["id"])
            tac.notes[v["id"]] = "H4: relieves %s against %s" % (uid, e["id"])
        if job["cav"]:
            continue
        rel = NR.relievers(mem, own, u, near, now, {}, foes, skip)
        if rel and v["id"] in rel:
            _hand_over(tac, st, mem, uid, job, now)
            mem["jobs"].pop(uid, None)


def groups(tac, st, foes, used):
    """H4 hook (Tactician.step, before the old relief): groups for relievers; hands over and starts reliefs.
    Units that get a group are added to used. Never raises."""
    mark = set(used)
    try:
        return _groups(tac, st, foes, used)
    except Exception as ex:  # a running battle must not stop because of one rule
        if not tac.__dict__.get("h4_broken"):
            tac.h4_broken = True
            tac.log("H4: error (%s: %s), no relief this tick" % (type(ex).__name__, ex))
        used.intersection_update(mark)
        return []


def _groups(tac, st, foes, used):
    now = st["tick"]
    mem = _mem(tac)
    NR.track(mem, tac.own(st), foes, now)                 # the NR1 contact clock, same rule, same ticks
    if tac.phase not in ("engage", "pursuit") or getattr(tac, "hopeless", False) or not foes:
        return []
    out = []
    _run_jobs(tac, st, foes, mem, used, now, out)
    busy = _busy(tac, mem) | used | set(tac.retreating)
    for u in CA.order_units(tac, st, tac.own(st), "H4"):   # CMD5b: requests by stake and urgency
        uid = u["id"]
        near = NR.touching(u, foes)
        if uid in busy or not is_foot(tac, u) or not near or not NR.fighting(tac, u, now, near):
            mem["over"].pop(uid, None)
            continue
        bad, s, f = losing(tac, u, near, now)
        word = "clearly losing" if bad else "very tired (VIL4h)"
        bad = bad or VDF.tired(tac, st, u)   # VIL4h (b): a very tired unit in a village defence rests too
        if not bad:
            mem["over"].pop(uid, None)
            mem["said"].discard((uid, "none"))
            continue
        if now - mem["over"].setdefault(uid, now) < R2_HOLD_S:
            continue
        cur = (tac.assign.get(uid) or (None,))[0]
        e = next((x for x in near if x["id"] == cur), None) or max(near, key=lambda x: x["men"])
        head = "H4: %s %s vs %s (score %.2f: losses %.0f vs %.0f %%/min, men %.1f, tired %.1f%s%s)" % (
            uid, word, e["id"], s, f["own"], f["foe"], f["men"], f["tired"], ", flanked" if f["flank"] else "",
            ", wavering" if f["waver"] else "")
        foot = choose_foot(tac, st, foes, mem, used, u, e, now)
        foot = foot or VDF.lender(tac, st, foes, mem, used, u, e, now)   # VIL4h (b): a holder on a quiet street
        rid, cav = (foot[1], False) if foot else (None, False)
        if rid is None and not f["flank"]:
            rid, cav = choose_cav(tac, st, foes, mem, used, u, e, now), True
        if rid is None:
            _say(tac, mem, (uid, "none"), head + ": no reliever free")
            continue
        mem["jobs"][uid] = {"rel": rid["id"], "foe": e["id"], "t0": now, "cav": cav}
        mem["over"].pop(uid, None)
        out.append(_group(rid["id"], e["id"], cav))
        used.add(rid["id"])
        busy.add(rid["id"])
        tac.notes[rid["id"]] = "H4: relieves %s against %s" % (uid, e["id"])
        tac.log(head + (": cavalry %s charges its rear" if cav else ": %s relieves") % rid["id"])
    return out
