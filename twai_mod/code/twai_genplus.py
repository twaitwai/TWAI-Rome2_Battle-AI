"""twai_genplus.py: GN1 (owner rules 18.11., switch GN1_ON), more jobs for the mounted general and repairs round him.
Priority (general_groups): withdraw / endgame > SU1 cover > (b) 2 against 1 on enemy cavalry > (a) enemy general > (d)
hunt of a lone router > old H5, rescue, shadow, "behind the line". Ratio: F2._power of him and the units in melee with
the target against target and free helpers. (c) reach_lost and st["gn1_through"] (PA1: no detour round own units).
(e) f5_leave: on spears or pikes SP2's 5 s win over F5's "no back turned". (f) the general on pikes only while pinned,
one strike, else refused. H5: skip_id. Never raises. Lazy imports (import cycles with tactics, exec, support)."""
import twai_tripwire as TRIP   # P2b tripwires (log only)
import math
import sys
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed
import twai_genclaude as GC   # GW3
import twai_huntchain as HC   # GH5
import twai_genescape as GE   # GE1: worn general starts nothing, fresh pinned map for the pike rule
import twai_enemyview as VI   # VIS1: known enemies only (visible, hidden shooters, ghosts at the last seen spot)
from twai_unitq import db_range   # owner 12.12.: the database range counts first

GN1_ON = True             # GN1 (owner 18.11.: new switches on): the general's extra jobs and the repairs round him
GN1_DUEL_R = 1.2          # owner: (b) after the mate left, the general stays alone only at this ratio (start: FC)
GN1_END_R = 0.7           # a running (a) or (b) job ends under this gang ratio (hysteresis below the start values)
GN1_MATE_M, GN1_REACH_S, GN1_RUN_K = 35.0, 32.0, 0.8   # as SU1: mates and helpers, reach, eta = d / (run x 0.8)
GN1_MEN, GN1_END_MEN, GN1_END_LEVEL, GN1_JOB_S, GN1_REST_S = 0.5, 0.4, 4, 45, 15   # as SU1 (rest shorter)
GN1_AWAY_S, GN1_NOHIT_S, GN1_SU1_HIT_S = 10, 30, 10   # rule c: 10 s fleeing faster, 30 s no impact; SU1 hit (H5)
GN1_THROUGH = False       # rule c, no PA1 detour round own units on his strikes: off, both simulators lose (Nachtrag)
GN1_HUNT_FREE_M, GN1_HUNT_CAV_M, GN1_HUNT_R_M, GN1_MISSILE_M = 60.0, 150.0, 300.0, 150.0   # rule d; missile fallback
GN1_HUNT_S, GN1_HUNT_REST_S, GN1_PIKE_S, GN1_PIKE_REST_S = 40, 20, 10, 30   # hunt 40 s, rest; pinned pikes: 1 strike
REACH_TXT = ("%s keeps out of reach", "%s out of reach or hit 10 s ago (GN1)")   # SU1 end text, switch off / on
GN1_MATE_S, GN1_ON_HIM_REST_S = 5, 30   # (b) ends this long after the mate left the enemy rider; rest after ON_HIM
GN1F_ON = True            # GN1f (game test 06.12.): a pinned target is hit straight in, no orbiting rear run-up
GN1F_RUNUP_S, GN1F_FLANK_S, GN1F_WAVER_LEVEL = 5, 10, 4   # run-up longer than straight in; flanking at most; H1 wavering
INF, ON_HIM, RANK = 1e9, "another enemy is on him", {"cav": 0, "duel": 1, "hunt": 2}
NAMES = {"cav": "General GN1 2 against 1", "duel": "General GN1 enemy general", "hunt": "General GN1 hunt"}
NR = F2 = GS = CC = CSP = SPG = PK = FC = None

_d = lambda a, b: math.hypot(a["x"] - b["x"], a["z"] - b["z"])   # noqa: E731
_T = lambda tac: sys.modules[type(tac).__module__]   # noqa: E731 (twai_tactics without an import cycle)
_alive = lambda u: u is not None and (u.get("men") or 0) > 0 and u.get("visible") is not False   # noqa: E731
_cav = lambda tac, u: _T(tac).is_cav(tac.db.role_of(u)) or u.get("kind") == "cav"   # noqa: E731
_contact = lambda tac: _T(tac).CONTACT * 1.4   # noqa: E731 (as Tactician.contacts)
_level = lambda tac, uid: getattr(getattr(tac, "h1", None), "level", lambda _: None)(uid) or 0   # noqa: E731
_reach = lambda tac, g, x: bool(NR.speed(tac, g)) and _d(g, x) / (NR.speed(tac, g) * GN1_RUN_K) <= GN1_REACH_S  # noqa
_free_cav = lambda tac, p, foes, own, skip: any(   # noqa: E731
    f["id"] != skip and tac.is_free_cav(f, own) and _d(f, p) < GN1_HUNT_CAV_M for f in foes)
skip_id = lambda uid: uid if GN1_ON else None   # noqa: E731 (H5 hook in free_cav_near: the strike target is skipped)


def _load():
    global NR, F2, GS, CC, CSP, SPG, PK, FC
    if PK is None:
        import twai_noretreat as NR, twai_front2 as F2, twai_genstrike as GS, twai_cavcycle as CC  # noqa: E401
        import twai_cavspear as CSP, twai_spearguard as SPG, twai_pikes as PK, twai_forecast as FC  # noqa: E401


def _mem(tac, now=None):
    m = tac.__dict__.get("gn1")
    if m is None or (now is not None and m["tick"] is not None and now < m["tick"]):   # new battle: fresh memory
        m = tac.gn1 = {"job": None, "rest": -INF, "last": None, "tick": None, "reach": {}, "pk": None,
                       "pk_rest": {}, "said": {}, "broken": False}
    m["tick"] = now if now is not None else m["tick"]
    return m


def _err(tac, ex):
    m = _mem(tac)
    if not m["broken"]:
        m["broken"] = True
        tac.log("GN1: error (%s: %s), old rules this tick" % (type(ex).__name__, ex))


def gang(tac, g, x, foes, own, extra=()):
    """Power ratio (F2._power: cost x men share, the same measure on both sides) of the general, the units in extra
    and own units in melee with x, against x and its free helpers (within GN1_MATE_M, not in melee). 1.0 = even."""
    _load()
    hl = [f for f in foes if f["id"] != x["id"] and not TRIP.rt(f, "T01-224", "twai_genplus.gang") and _d(f, x) <= GN1_MATE_M
          and not NR.touching(f, own)]
    team = [g] + [m for m in own if m["id"] != g["id"] and not m.get("routing")
                  and (m["id"] in extra or tac.contacts(m, [x]))]
    return sum(F2._power(tac, m) for m in team) / max(1e-6, sum(F2._power(tac, f) for f in [x] + hl))


def _in_fire(tac, p, foes):
    """Point p inside the range of an enemy missile unit with ammunition (unknown ammunition counts as some)."""
    for e in foes:
        if TRIP.rt(e, "T01-226", "twai_genplus._in_fire") or not (_T(tac).is_missile(tac.db.role_of(e)) or e.get("kind") == "ranged"):
            continue
        rng = db_range(tac.db, e) or e.get("range") or GN1_MISSILE_M
        if (e.get("ammo") is None or e["ammo"] > 0) and _d(e, p) < rng:
            return True
    return False


def reach_lost(tac, g, e, rec, now=None, hit_s=GN1_SU1_HIT_S):
    """Rule c (SU1 strike end, GN1 jobs): out of reach only when e is faster than the general (json speed_run) and moved
    away from him GN1_AWAY_S in a row, or after GN1_NOHIT_S without impact. rec: the job ("foe", "t0"). Never raises."""
    try:
        _load()
        m = _mem(tac)
        now = getattr(tac, "tick", None) if now is None else now
        key, d = (rec.get("foe"), rec.get("t0")), _d(g, e)
        r = m["reach"].get(key)
        if r is None:
            m["reach"] = m["reach"] if len(m["reach"]) <= 16 else {}
            r = m["reach"][key] = {"hit": None, "away": None, "d": d}
        r["hit"] = now if r["hit"] is None and d <= _contact(tac) else r["hit"]   # the first impact
        vg, ve = NR.speed(tac, g), NR.speed(tac, e)
        away = d > r["d"] and bool(vg) and bool(ve) and ve > vg
        r["away"], r["d"] = ((now if r["away"] is None else r["away"]) if away else None), d
        if r["hit"] is not None:   # hit_s (SU1 strike): over this long after the impact, as H5
            return hit_s is not None and now - r["hit"] >= hit_s
        return now - rec.get("nohit_t0", rec["t0"]) >= GN1_NOHIT_S or (r["away"] is not None and now - r["away"] >= GN1_AWAY_S)
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False


def _pick_cav(tac, st, g, foes, own):
    """(b): (target, mate, ratio) for the nearest enemy rider an own rider fights or F5 keeps it in melee for."""
    out = []
    for c in own:
        near = [] if c["id"] == g["id"] or c.get("routing") or tac.is_general(c) or not _cav(tac, c) \
            else NR.touching(c, foes)
        if not near:
            continue
        xs = [x for x in near if _cav(tac, x) and not x.get("routing")]
        nc = CC.near_cav(c, foes, own, tac)
        if nc is not None and not nc.get("routing") and all(nc["id"] != x["id"] for x in xs):
            xs.append(nc)
        for x in [x for x in xs if _alive(x) and _reach(tac, g, x)]:
            go, r = FC.decide(tac, st, g, x, foes, own, (c["id"],), urgent=bool(NR.touching(x, [g])))
            out += [(x, c, r)] if go else []
    return min(out, key=lambda t: _d(g, t[0])) if out else None


def _pick_duel(tac, st, g, foes, own):
    """(a): (enemy general, in melee with an own unit, ratio) when the general has the advantage, else None."""
    e = next((x for x in foes if tac.is_general(x) and _alive(x) and not TRIP.rt(x, "T01-230", "twai_genplus._pick_duel")), None)
    if e is None or not _reach(tac, g, e):
        return None
    pinned = bool(tac.contacts(e, [m for m in own if m["id"] != g["id"] and not m.get("routing")]))   # in melee
    if not pinned and not tac.target_safe(e, own, foes):
        return None              # as H5: no other enemy near him that could hit the general (2 against 1 excepted)
    go, r = FC.decide(tac, st, g, e, foes, own, urgent=bool(NR.touching(e, [g])))   # alone: a clear win only
    return (e, pinned, r) if go else None


def needed(tac, st, g, foes, own, now):
    """Why the general must not hunt (cover or danger first), or None."""
    _load()
    s = tac.__dict__.get("su1")
    if s is not None and getattr(_T(tac), "SU1_ON", False):
        if getattr(s, "tick", None) == now and getattr(s, "late", None):
            return "an SU1 spot is late"
        try:
            if s._gen_pick(tac, st, g, own, {u["id"]: NR.touching(u, foes) for u in own}, now):
                return "SU1 needs him"
        except Exception:  # noqa
            pass
    return "danger near himself" if GS.danger(tac, g, foes, own) else None


def _pick_hunt(tac, st, g, foes, own, now):
    """(d): (router, gap to the fight) for the nearest lone router, or None."""
    T = _T(tac)
    if not __import__("twai_pursuit2").chase_ok(tac, st):   # PU2 fix 14.12. (owner): no hunt of routers before the player is hopeless
        return None
    if needed(tac, st, g, foes, own, now):
        return None
    fight = [u for u in own if u["id"] != g["id"] and NR.touching(u, foes)] + [e for e in foes if not TRIP.rt(e, "T01-232", "twai_genplus._pick_hunt")]
    prey = [e for e in VI.vis_units(tac, st) if e.get("side") == "E" and e.get("routing") and e.get("kind") != "ship"
            and _alive(e) and _d(e, g) <= GN1_HUNT_R_M]
    if getattr(T, "F3_ON", False) and getattr(T, "GNG", None) is not None:
        prey = T.GNG.free_prey(tac, g, prey)   # F3: a router another own unit pursues stays its prey
    out = [(e, min([_d(e, x) for x in fight] or [INF])) for e in prey]
    out = [(e, gap) for e, gap in out if gap >= GN1_HUNT_FREE_M and not _free_cav(tac, e, foes, own, e["id"])
           and not _in_fire(tac, e, foes) and FC.decide(tac, st, g, e, foes, own)[0]]
    return min(out, key=lambda t: _d(g, t[0])) if out else None


def _keep(tac, st, g, foes, own, j, now):
    """Why the running job j ends, or None."""
    if (w := __import__("twai_cmdroute").yields(tac, g["id"], "GN1", now)):   # CMD8a: a held general ends the job
        return "yields to %s" % w                                          # (GN1's normal rest follows)
    x, share = st["by_id"].get(j["foe"]), GS.men_share(tac, g)
    if not _alive(x):
        return "%s is dead or gone" % j["foe"]
    try:   # GN2: beyond radius + slack from his place, or the way back cut off (not in melee)
        import twai_genradius as GR
        if GR.end_why(tac, st, g, foes, "GN1"):
            return "GN2 radius"
    except Exception:  # noqa
        pass
    if any(y["id"] != j["foe"] for y in NR.touching(g, foes)):
        return ON_HIM     # as H5: then general_escape gets him out, and GN1_ON_HIM_REST_S without any GN1 job
    if j["kind"] == "hunt":
        why = needed(tac, st, g, foes, own, now)
        for bad, text in ((not x.get("routing"), "%s rallied" % x["id"]),
                          (now - j["t0"] >= GN1_HUNT_S, "%d s" % GN1_HUNT_S),
                          (share < GN1_MEN, "the general under %d %% men" % (100 * GN1_MEN)),
                          (_free_cav(tac, x, foes, own, x["id"]), "free enemy cavalry near"), (why, "%s" % why)):
            if bad:
                return text
        return None
    safe = j["kind"] != "duel" or tac.contacts(x, [m for m in own if m["id"] != g["id"]]) or tac.target_safe(x, own, foes)
    for bad, text in ((x.get("routing"), "%s routs" % x["id"]), (not safe, "another enemy near the target"),
                      (share < GN1_END_MEN or _level(tac, g["id"]) >= GN1_END_LEVEL, "the general is worn"),
                      (now - j["t0"] > GN1_JOB_S, "%d s over" % GN1_JOB_S)):
        if bad:
            return text
    c = st["by_id"].get(j["for"] or "")
    with_x = _alive(c) and not c.get("routing") and _d(c, x) <= CC.F5_CAV_NEAR_M   # the mate still on x
    j["lost"] = None if with_x or not j["for"] else (now if j.get("lost") is None else j["lost"])
    if j["lost"] is not None and now - j["lost"] >= GN1_MATE_S:
        if gang(tac, g, x, foes, own) < GN1_DUEL_R:
            return "%s left %s" % (j["for"], x["id"])
        tac.log("GN1: general stays on %s alone (%s left it)" % (x["id"], j["for"]))
        j["for"], j["lost"] = None, None
    r = gang(tac, g, x, foes, own, (j["for"],) if j["for"] and j["lost"] is None else ())
    if r < GN1_END_R:
        return "no advantage any more, ratio %.1f" % r
    if not reach_lost(tac, g, x, j, now, None):
        return None
    away = (_mem(tac)["reach"].get((j["foe"], j["t0"])) or {}).get("away") is not None   # GN1f: true reason
    return ("%s keeps out of reach" % x["id"] if away or not GN1F_ON
            else "no impact on %s in %d s" % (x["id"], GN1_NOHIT_S))


def _end(tac, m, j, why, now, rest=True):
    m["job"] = None
    if rest:
        m["rest"] = now + {ON_HIM: GN1_ON_HIM_REST_S}.get(why, GN1_HUNT_REST_S if j["kind"] == "hunt" else GN1_REST_S)
    tac.log("GN1: general hunt over (%s)" % why if j["kind"] == "hunt"
            else "GN1: general ends his strike on %s (%s)" % (j["foe"], why))


def _gn2(tac, st, g, x, foes, kind):   # GN2 (owner 21.11.): radius round his place; any error: old rule
    try:
        import twai_genradius as GR
        return GR.start_ok(tac, st, g, (x["x"], x["z"]), foes, "%s on %s" % (kind, x["id"]), x["id"])
    except Exception:  # noqa
        return True


def _start(tac, st, g, foes, own, now, below):
    """A new job of a rule ranked above `below` (lower RANK), or None."""
    if GS.men_share(tac, g) < GN1_MEN or GE.worn(tac, g):   # GE1: no new fight at H1 level 4+ or worn
        return None
    mine = NR.touching(g, foes)
    free = lambda x, k="": all(y["id"] == x["id"] for y in mine) and not __import__("twai_cmdroute").yields(  # noqa
        tac, g["id"], "GN1", now) and _gn2(tac, st, g, x, foes, k)   # CMD8a: a held general takes no pick (E731)
    got = _pick_cav(tac, st, g, foes, own) if below > RANK["cav"] else None
    if got and free(got[0], "GN1 2 against 1"):
        x, c, r = got
        tac.log("GN1: general joins %s against %s (2 against 1, ratio %.1f)" % (c["id"], x["id"], r))
        return {"kind": "cav", "foe": x["id"], "for": c["id"], "t0": now, "r": r,
                "rear": any(y["id"] == x["id"] for y in NR.touching(c, foes))}
    got = _pick_duel(tac, st, g, foes, own) if below > RANK["duel"] else None
    if got and free(got[0], "GN1 duel"):
        e, pinned, r = got
        rear = pinned or not _cav(tac, e)
        tac.log("GN1: general %s attacks the enemy general %s (ratio %.1f, %s)" % (
            g["id"], e["id"], r, "from the rear" if rear else "head on"))
        HC.duel_start(tac, st, g, e, foes, own)   # GH5: the missile riders the forecast counted ride along
        return {"kind": "duel", "foe": e["id"], "for": None, "t0": now, "rear": rear, "r": r}
    got = _pick_hunt(tac, st, g, foes, own, now) if below > RANK["hunt"] and not mine else None
    if got and free(got[0], "GN1 hunt"):
        far = "no fight near" if got[1] >= 1e8 else "%.0f m from the fight" % got[1]
        tac.log("GN1: general hunts the routing %s (%s)" % (got[0]["id"], far))
        return {"kind": "hunt", "foe": got[0]["id"], "for": None, "t0": now, "rear": False, "r": None}
    return None


def _runup_s(tac, st, g, x):
    """GN1f: seconds the executor's rear run-up (flank_point: flank point, rear point FLANK_OFFSET behind the target,
    facing towards the nearest own unit but the general) costs over straight in, or None without a speed."""
    EX, v = __import__("twai_exec"), NR.speed(tac, g)
    if not v:
        return None
    f, off, cont = EX.facing_of(x, st, exclude=(g["id"],)), EX.FLANK_OFFSET, EX.FLANK_CONTACT
    here, tp = (g["x"], g["z"]), (x["x"], x["z"])
    rel, lat = (here[0] - tp[0], here[1] - tp[1]), (-f[1], f[0])
    side = 1 if rel[0] * lat[0] + rel[1] * lat[1] >= 0 else -1
    flank = (tp[0] + lat[0] * side * off, tp[1] + lat[1] * side * off)
    rear = (tp[0] - f[0] * off, tp[1] - f[1] * off)
    hyp = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])   # noqa: E731
    path = (hyp(here, flank) + hyp(flank, rear) if rel[0] * f[0] + rel[1] * f[1] > 0 else hyp(here, rear)) + off - cont
    return (path - max(0.0, hyp(here, tp) - cont)) / v


def _straight(tac, st, g, own, j, now):
    """GN1f (owner 06.12.): a target in melee with an own unit is hit straight in (as GE3's rescue and the guard
    helpers' GUARD_DIRECT) when the friend is losing (CMD3 request or H1 wavering), the rear run-up costs more than
    GN1F_RUNUP_S, he is within the run-up distance (the run-up point turns with the target: no orbit) or he flanked
    GN1F_FLANK_S. Once straight in, the job stays so; GN1_NOHIT_S counts from then. Logged once per job."""
    x = st["by_id"].get(j["foe"])
    pins = [] if not _alive(x) else [m["id"] for m in tac.contacts(x, own) if m["id"] != g["id"] and not m.get("routing")]
    if not pins:
        return
    EX = __import__("twai_exec")
    asks = {r.get("unit") for r in (((getattr(tac, "board", None) or {}).get("msgs") or {}).get("requests") or [])}
    run, d = _runup_s(tac, st, g, x), _d(g, x)
    why = next((w for ok, w in (
        (any(p in asks for p in pins), "%s is losing (CMD3 request)" % next((p for p in pins if p in asks), "")),
        (any(_level(tac, p) >= GN1F_WAVER_LEVEL for p in pins), "%s wavering" % next(
            (p for p in pins if _level(tac, p) >= GN1F_WAVER_LEVEL), "")),
        (run is not None and run > GN1F_RUNUP_S, "run-up %.0f s longer" % (run or 0)),
        (d <= EX.FLANK_OFFSET + EX.FLANK_REACHED, "within the run-up distance, %.0f m" % d),
        (now - j["t0"] >= GN1F_FLANK_S, "flanked %d s" % (now - j["t0"]))) if ok), None)
    if why:
        j["rear"], j["nohit_t0"] = False, now
        tac.log("GN1f: %s goes straight in on %s (pinned by %s, %s)" % (g["id"], x["id"], ",".join(pins), why))


def _general(tac, st, g, foes, m):
    now = st["tick"]
    gap, m["last"] = m["last"] is not None and now - m["last"] > SPD.window(tac, 2), now   # SPD1
    if m["job"] and gap:
        _end(tac, m, m["job"], "another duty took him", now, rest=False)
    if tac.phase not in ("engage", "pursuit") or getattr(tac, "hopeless", False) or not GS.mounted(tac, g):
        if m["job"]:
            _end(tac, m, m["job"], "phase or state", now, rest=False)
        return None
    own, j = tac.own(st), m["job"]
    why = _keep(tac, st, g, foes, own, j, now) if j else None
    if why:
        _end(tac, m, j, why, now)
        j = None
    cur = RANK[j["kind"]] if j else len(RANK)
    new = _start(tac, st, g, foes, own, now, cur) if cur > 0 and (j or now >= m["rest"]) else None
    if new:
        if j:
            _end(tac, m, j, "%s comes first" % NAMES[new["kind"]][len("General GN1 "):], now, rest=False)
        m["job"] = j = new
        if GS.striking(tac):
            tac.gen_strike = None    # H5 ends its strike ("interrupted") when it runs next
    if not j:
        return None
    if j["rear"] and GN1F_ON:   # GN1f: a pinned target straight in, no orbiting rear run-up
        _straight(tac, st, g, own, j, now)
    grp = {"name": NAMES[j["kind"]], "units": [g["id"]], "task": "attack", "target": j["foe"], "run": True,
           "on_target_lost": "halt", "cycle": False}
    if j["rear"]:
        grp["attack_from"] = "rear"
    if j["kind"] == "hunt":
        grp["pursue"] = True
    tac.notes[g["id"]] = "GN1: %s on %s%s" % (NAMES[j["kind"]][12:], j["foe"], " (ratio %.1f)" % j["r"] if j["r"] else "")
    return grp


def general_group(tac, st, g, foes):
    """Hook in Tactician.general_groups right after SU1's general_group: the GN1 group of the general, or None."""
    if not GN1_ON:
        return None
    m = _mem(tac, st["tick"])
    try:
        _load()
        return _general(tac, st, g, foes, m)
    except Exception as ex:  # a running battle must not stop because of one rule
        m["job"] = None
        _err(tac, ex)
        return None


def f5_leave(tac, st, u, near, nc, now):
    """twai_cavcycle hook ("stays in the melee"): after SP2's 5 s on spears or pikes an out record (why "spears") with
    the point F5_OUT_M away from the enemy rider nc and the spears; None = F5 keeps the rider in (no back turned)."""
    if not GN1_ON:
        return None
    try:
        _load()
        sp = [e for e in near if not e.get("routing") and SPG.spear_db(tac, e)]
        if not sp or not CSP.spear_out(tac, st, u, near, now):
            return None
        c = {k: sum(e[k] for e in sp) / len(sp) for k in ("x", "z")}   # away from the enemy rider and the spears
        q = [(u[k] - nc[k]) / (_d(u, nc) or 1.0) + (u[k] - c[k]) / (_d(u, c) or 1.0) for k in ("x", "z")]
        vx, vz = q if math.hypot(*q) > 1e-6 else (u["x"] - nc["x"] + 1e-3, u["z"] - nc["z"])
        n = math.hypot(vx, vz)
        to = tac.clamp_to_map((u["x"] + vx / n * CC.F5_OUT_M, u["z"] + vz / n * CC.F5_OUT_M))
        to = CC.CX.exit_to(tac, st, u, tac.foes(st), to, now, "GN1")   # CX1: one exit point, around units
        tac.log("GN1: %s leaves the spears or pikes %s after %d s on the side away from %s (to (%.0f, %.0f))" % (
            u["id"], ", ".join(e["id"] for e in sp), CSP.SP2_CONTACT_S, nc["id"], to[0], to[1]))
        return {"why": "spears", "to": (to[0], to[1]), "face": (nc["x"], nc["z"]), "t0": now}
    except Exception as ex:  # noqa
        _err(tac, ex)
        return None


def counter_ok(tac, st, o, u, nc, foes, own):
    """twai_cavcycle out branch: may the rider turn on nc? Not off the spears (rule e), else on a forecast go."""
    _load()
    return not GN1_ON or o.get("why") != "spears" and not GE.worn(tac, u) and FC.decide(   # GE1: worn general
        tac, st, u, nc, foes, own, urgent=bool(NR.touching(u, [nc])), who="F5")[0]


def _pike_check(tac, st, g, t, now):
    """None: no pike rule; "ok": the one strike on pinned pikes runs; else why the general may not go."""
    _load()
    if t is None or t.get("routing") or not PK.pike(tac.db, t["type"]):
        return None
    m = _mem(tac, now)
    if now < m["pk_rest"].get(t["id"], -INF):
        return "one strike done"
    if not CSP.engaged(t, g, GE.pins(tac, st)):   # GE1: this tick's pinned map (directives run before SP2)
        return "not pinned"
    pk = m["pk"]
    if pk is None or pk["tid"] != t["id"] or now - pk["seen"] > SPD.window(tac, 3):   # SPD1
        pk = m["pk"] = {"tid": t["id"], "t0": now, "hit": None, "seen": now}
    pk["seen"], pk["hit"] = now, (now if pk["hit"] is None and _d(g, t) <= _contact(tac) else pk["hit"])
    if (now - pk["hit"] >= GN1_PIKE_S) if pk["hit"] is not None else (now - pk["t0"] >= GN1_NOHIT_S):
        m["pk"], m["pk_rest"][t["id"]] = None, now + GN1_PIKE_REST_S
        tac.log("GN1: general %s single strike on the pikes %s over" % (g["id"], t["id"]))
        return "one strike done"
    return "ok"


def _refuse(tac, g, t, why, now, what):
    said, key = _mem(tac)["said"], (g["id"], t["id"], why, what)
    if now - said.get(key, -INF) >= 30:
        said[key] = now
        tac.log("GN1: %s %s on pikes %s refused (%s)" % (what, g["id"], t["id"], why))
    tac.ask("GN1: general %s not on pikes unless pinned: %s on %s refused (%s)" % (g["id"], what, t["id"], why))


def pike_refused(tac, st, u, t):
    """Hook in Tactician.directive_groups: True when the general's directive on pikes is refused (caller drops it)."""
    if not GN1_ON:
        return False
    try:
        why = _pike_check(tac, st, u, t, st["tick"]) if tac.is_general(u) else None
        if why in (None, "ok"):
            return False
        _refuse(tac, u, t, why, st["tick"], "directive")
        return True
    except Exception as ex:  # noqa
        _err(tac, ex)
        return False


def _back(tac, st, groups, grp, g):
    T = _T(tac)
    p = T.add(tac.front_ref if tac.front_ref is not None else tac.anchor, tac.axes()[0], -T.GENERAL_BACK)
    new = {"name": "General GN1 back", "units": [g["id"]], "task": "move", "to": [p[0], p[1]], "shape": "free",
           "positions": [{"unit": g["id"], "x": p[0], "z": p[1]}], "run": True}
    grp["units"] = [x for x in grp["units"] if x != g["id"]]
    if grp["units"]:
        groups.append(new)
    else:
        grp.clear()
        grp.update(new)
    tac.notes[g["id"]] = "GN1: general not on pikes unless pinned"


def final(tac, st, groups):
    """Hook in Tactician.step on the final field groups (next to PA1's flag): rule f for directive and hammer groups of
    the general on pikes, and st["gn1_through"] (rule c: the general on an attack is not detoured round own units)."""
    if not GN1_ON:
        return
    try:
        now, through = st["tick"], set()
        for g in [u for u in tac.own(st) if tac.is_general(u)]:
            grp = next((x for x in groups if g["id"] in (x.get("units") or ())), None)
            if grp is not None and HC.claude_route(tac, g, grp):   # GH5: Claude's hammer route (a move) of the
                GC.attack(tac, st, g, grp, groups)                 # general obeys GW3's leash as an attack does
                continue
            if grp is None or grp.get("task") != "attack":
                continue
            if GC.attack(tac, st, g, grp, groups):   # GW3: Claude's attack obeys GN2's radius
                continue
            t = st["by_id"].get(grp.get("target") or "")
            why = _pike_check(tac, st, g, t, now) if (grp.get("name") or "").startswith(("Claude:", "Hammer ", "Plan:")) else None
            if why == "ok":
                grp["cycle"] = False
                grp.setdefault("attack_from", "rear")
            elif why is not None:
                what = "directive" if grp["name"].startswith("Claude:") else "hammer"
                (getattr(tac, "directives", None) or {}).pop(g["id"], None) if what == "directive" else None
                _refuse(tac, g, t, why, now, what)
                _back(tac, st, groups, grp, g)
                continue
            if GN1_THROUGH and grp["name"].startswith(("General SU1", "General GN1")):   # rule c: cover, GN1 strikes
                through.add(g["id"])
        st["gn1_through"] = through
    except Exception as ex:  # noqa
        _err(tac, ex)
