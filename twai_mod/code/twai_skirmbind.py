"""twai_skirmbind.py - SKB1: one unit binds a free enemy skirmisher in front of the closed LH1 line.

Why: owner report 01.12. (battle 3, TWAI defends): his slingers stood 40 to 60 m in front of our line for minutes and
shot freely, our swords stood idle. LH1 (twai_lineintact) keeps the line closed while any enemy land unit is free, and
missile foot counts as free. Line members may only take what touches them or stands in their lane, so nobody went for
the slingers and the line never opened. This relaxes LH1 for exactly this case; the owner rule LH1 itself stays.
Rule: while LH1's line is closed, ONE own unit attacks a free enemy skirmisher (missile_inf or javelin_inf, not
mounted; visible, not on retry cool down), the one nearest to our line that gets a binder. Two tiers (orchestrator
01.12., after battle 3 showed his spears E1.6/E1.7 and riders E1.1 free as well):
A. every free enemy is a skirmisher: a skirmisher within SKB1_AWAY_M of our line, binders 1 to 3 below;
B. other free enemies too: only a skirmisher within SKB1_FRONT_M in front of our line (_front), binders 1 and 2 only.
1. a free rider: cavalry or chariot, not our general, no missile rider, not in melee, no PT1 task, its group a role
   or unknown group that attacks nothing else, within SKB1_REACH_M of the skirmisher, no free enemy rider within
   SKB1_CAV_M of the skirmisher; nearest first;
2. else a line 2 or reserve foot unit (no missile foot, no pike, no block member), same tests;
3. else (tier A only) the line member whose lane is nearest (lateral offset, then distance): not in melee, no pike, no
   block member, its group attacks nothing else, the skirmisher in front of it within SKB1_AWAY_M, and at least 2
   members stay in the line. It leaves the line for this job only: apply returns LH1's line without it, so LH1, LH1b
   and rule 4 leave it alone. LH1 itself stays untouched for line members in tier B.
The job (group "SKB1 bind <uid>", attack, run, arbiter class task) holds while the binder itself touches the
skirmisher (the bind works, no cycle out). It ends when another own unit touches it, it routs or dies, it stands
more than SKB1_AWAY_M from our line, SKB1_MAX_S pass without contact, the line opens, or the binder is lost: routs,
retreats, in melee with another enemy, taken by an exit, emergency, directive, task, safety or skirmish group, a PT1
task, for a rider a free enemy rider within SKB1_CAV_M of the skirmisher, and for a line member a free melee or cavalry
enemy. A job whose unit did not attack the skirmisher in the last step's final groups ends ("lost: not kept last step
(<owner>)"): the hook did not run (PR1 let go, no field gate) or a later writer took it; CS2's prey keep ("CS1 keep")
on the same skirmisher counts as kept.
After a timeout, a run off or a lost binder the skirmisher gets no new binder and the unit no new job for
SKB1_RETRY_S. No binder whose straight way passes within SKB1_PATH_M of another enemy that is no skirmisher. At most
one job at a time. Logs "SKB1: A1.x binds skirmisher E1.y (rider, 45 m)" and "SKB1: A1.x stops binding E1.y (touched)".
Hook: twai_lineintact._apply right after the latch (_closed), before the line ids, depths and LH1b are built.
Never raises (returns the line unchanged on an error). Switch SKB1_ON. State tac._skb1.
"""
import twai_bindsafe as SKV  # SKV1 (owner condition 01.12.): foot binders only while no enemy rider can catch them
import twai_linekeep as LK

SKB1_ON = True             # owner report 01.12.: a free skirmisher in front of the closed line gets one binder
SKB1_AWAY_M = 120.0        # brief: no job on (and the job ends for) a skirmisher farther than this from our line
SKB1_MAX_S = 40            # brief: the job ends after this many seconds without contact to the skirmisher
SKB1_RETRY_S = 20          # guessed: the same skirmisher gets no new binder for this long after a failed job
SKB1_REACH_M = 250.0       # guessed: a rider or line 2 / reserve binder stands at most this far from the skirmisher
SKB1_PATH_M = 30.0         # guessed: no binder whose straight way passes this close to another (not skirmisher) enemy
SKB1_FRONT_M = 80.0        # guessed (orchestrator 01.12.): with other free enemies a non-line binder takes only a
                           # skirmisher this far in front of our line
SKB1_CAV_M = 100.0         # guessed (orchestrator 01.12.): a rider job ends when a free enemy rider is this near
SKB1_CAV_START_M = 130.0   # guessed (FX2 01.12.): no new rider binder while a free enemy rider is this near
                           # (start above the end distance, so a rider at 98 to 130 m does not flip the job)
NAME = "SKB1 bind %s"
FREE_CLS = ("role", "other")   # arbiter classes of a free unit's group (role producers, unknown names)
YIELD_CLS = ("exit", "directive", "task", "emergency", "safety", "skirmish")   # the binder gives way to these
COOL = ("40 s", "runs off", "lost")   # end reasons that start the retry cool down (prefix match)


def _now(st):
    return st.get("tick") or 0


def _mem(tac, now):
    m = tac.__dict__.get("_skb1")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_skb1"] = {"tick": None, "job": None, "cool": {}, "ucool": {}}
    m["tick"] = now
    return m


def skirmisher(tac, e):
    """Enemy missile foot: missile_inf or javelin_inf, not mounted (artillery is never free in LH1)."""
    try:
        r = tac.db.role_of(e)
        return r in ("missile_inf", "javelin_inf") and not LK.mounted(tac, e)
    except Exception:  # noqa
        return False


def apply(tac, st, groups, foes, line, free, closed):
    """Called by LH1 after its latch. Returns LH1's line (without a line binder). Never raises."""
    if not SKB1_ON:
        return line
    try:
        line = _apply(tac, st, groups, foes, line, free, closed)
        return SKV.back(tac, st, groups, foes, line) if SKV.SKV1_ON else line   # SKV1: run backs leave the line
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "SKB1", e)
        return line


def _apply(tac, st, groups, foes, line, free, closed):
    now = _now(st)
    m = _mem(tac, now)
    by = st.get("by_id") or {u["id"]: u for u in st.get("units") or []}
    gof = LK.group_of(groups)
    only = bool(free) and all(skirmisher(tac, e) for e, _d in free)
    job = m["job"]
    if job is not None:
        why = _kept(tac, job) or _end(tac, st, by, gof, foes, line, free, closed, only, job, now)
        if why:
            tac.log("SKB1: %s stops binding %s (%s)" % (job["uid"], job["eid"], why))
            if why.startswith(COOL):
                m["cool"][job["eid"]] = now
                m["ucool"][job["uid"]] = now   # the binder itself is not taken again for as long
            m["job"] = job = None
    if not closed:
        return line
    if job is None and any(skirmisher(tac, e) for e, _d in free):
        job = m["job"] = _start(tac, st, gof, foes, line, free, only, m, now)
    if job is None:
        return line
    g = gof.get(job["uid"])
    new = {"name": NAME % job["uid"], "units": [job["uid"]], "task": "attack", "target": job["eid"], "run": True,
           "on_target_lost": "halt"}
    __import__("twai_arbiter").tag(new, "SKB1")   # FX3: the meter names SKB1
    LK.put(groups, job["uid"], new, at=next((i for i, x in enumerate(groups) if x is g), None))
    LK.note(tac, job["uid"], "SKB1: binds skirmisher %s (line closed)" % job["eid"])
    return [u for u in line if u["id"] != job["uid"]]


def _kept(tac, job):
    """None when the last step's final groups still carried the job (or its first tick), else the end reason: the hook
    did not run (PR1 let go, no field gate) or a later writer took the unit. Speed safe (no tick arithmetic)."""
    if job.get("t1") == getattr(tac, "tick", None) or not getattr(tac, "last_groups", None):
        return None
    g = LK.group_of(tac.last_groups).get(job["uid"])
    if g is not None and g.get("task") == "attack" and g.get("target") == job["eid"]:
        return None   # ours, or CS2's prey keep re-issued by CS1 on the same skirmisher (no fight with CS2)
    return "lost: not kept last step (%s)" % (LK.owner(g)[0] if g is not None else "no group")


def _gap(e, line):
    """Distance of enemy e to our line (nearest line unit)."""
    pe = LK.p_(e)
    return min(LK.d_(LK.p_(u), pe) for u in line) if line else 1e9


def _end(tac, st, by, gof, foes, line, free, closed, only, job, now):
    """The end reason of the running job, or None while it holds."""
    u, e = by.get(job["uid"]), by.get(job["eid"])
    if e is None or (e.get("men") or 0) <= 0 or e.get("routing"):
        return "routs"
    if u is None or (u.get("men") or 0) <= 0 or u.get("routing") or u["id"] in (getattr(tac, "retreating", None) or {}):
        return "lost: routs or retreats"
    hit = LK.melee(u, [e])   # the binder itself touches the skirmisher: the bind works, the job holds
    if job["eid"] not in {x["id"] for x, _d in free} and not hit:
        return "touched"   # bound by another own unit
    if not closed:
        return "line open"
    if hit:
        job["t0"] = now   # SKB1_MAX_S counts the chase since the last contact
    why = SKV.end_why(tac, st, u, job, line, free) if SKV.SKV1_ON else None   # SKV1: a rider could catch a foot binder
    if why:
        return why
    if not only and job["tier"] == "line":   # a line member goes back once real melee or cavalry enemies are free
        fe = sorted(x["id"] for x, _d in free if not skirmisher(tac, x))
        return "lost: free melee or cavalry enemy %s" % (fe[0] if fe else "?")
    if job["tier"] == "rider":
        cav = _cav_near(tac, free, e, SKB1_CAV_M)
        if cav is not None:
            return "lost: enemy rider %s %d m from %s" % (cav[1], round(cav[0]), e["id"])
    gap = _gap(e, [x for x in line if x["id"] != job["uid"]])   # our line without the binder itself
    if gap > SKB1_AWAY_M:
        return "runs off %d m from the line" % round(gap)
    if now - job["t0"] >= SKB1_MAX_S:
        return "%d s" % SKB1_MAX_S
    if LK.melee(u, [f for f in foes if f["id"] != job["eid"]]):
        return "lost: in melee with another enemy"
    g = gof.get(u["id"])
    if g is not None and not str(g.get("name") or "").startswith("SKB1 "):
        own, cls = LK.owner(g)
        if cls in YIELD_CLS:
            return "lost: taken by %s" % own
    if _task(tac, u["id"]):
        return "lost: plan task"
    return None


def _task(tac, uid):
    """True when uid has a live PT1 plan task."""
    t = ((getattr(tac, "pt1", None) or {}).get("tasks") or {}).get(uid)
    return t is not None and t.get("status") != "done"


def _start(tac, st, gof, foes, line, free, only, m, now):
    """A new job on the free skirmisher nearest to our line that gets a binder, or None. only: every free enemy is a
    skirmisher (all tiers, SKB1_AWAY_M); else non-line binders only, on a skirmisher within SKB1_FRONT_M in front."""
    cand = sorted(((_gap(e, line), e["id"], e) for e, _d in free
                   if skirmisher(tac, e) and e.get("visible") is not False
                   and now - m["cool"].get(e["id"], -1e9) >= SKB1_RETRY_S), key=lambda x: (x[0], x[1]))
    busy = {x for x, t0 in m["ucool"].items() if now - t0 < SKB1_RETRY_S}
    for gap, eid, e in cand:
        if gap > SKB1_AWAY_M or not (only or _front(tac, line, e)):
            continue
        pick = _binder(tac, st, gof, foes, line, e, free, busy, only)
        if pick is None:
            continue
        u, tier = pick
        tac.log("SKB1: %s binds skirmisher %s (%s, %d m%s)" % (u["id"], eid, tier, round(LK.d_(LK.p_(u), LK.p_(e))),
                                                              "" if only else ", other enemies free"))
        return {"uid": u["id"], "eid": eid, "t0": now, "t1": now, "tier": tier}   # t1: start tick (no _kept test)
    return None


def _front(tac, line, e):
    """True when e stands within our line's lateral span and 0 to SKB1_FRONT_M ahead of the laterally nearest member."""
    if not line:
        return False
    fwd, lat = LK.axes(tac)
    pe = LK.p_(e)
    le = LK.dot(pe, lat)
    keep = LK._mod("twai_lineintact").LH_LANE_KEEP_M
    lo = min(LK.dot(LK.p_(u), lat) - LK.width(u) / 2.0 for u in line) - keep
    hi = max(LK.dot(LK.p_(u), lat) + LK.width(u) / 2.0 for u in line) + keep
    if not lo <= le <= hi:
        return False
    n = min(line, key=lambda u: (abs(LK.dot(LK.p_(u), lat) - le), u["id"]))
    pn = LK.p_(n)
    return 0.0 < LK.dot((pe[0] - pn[0], pe[1] - pn[1]), fwd) <= SKB1_FRONT_M


def _cav_near(tac, free, e, radius=SKB1_CAV_M):
    """(distance, id) of the nearest free enemy rider within radius of e, else None."""
    pe = LK.p_(e)
    near = sorted((LK.d_(LK.p_(x), pe), x["id"]) for x, _d in free if x["id"] != e["id"] and LK.mounted(tac, x))
    return near[0] if near and near[0][0] <= radius else None


def _free(tac, gof, foes, u, e):
    """Common tests: alive, not routing or retreating, not the general, not in melee, no plan task, a free group."""
    if (u.get("men") or 0) <= 0 or u.get("routing") or u["id"] in (getattr(tac, "retreating", None) or {}):
        return False
    if tac.is_general(u) or LK.melee(u, foes) or _task(tac, u["id"]):
        return False
    g = gof.get(u["id"])
    if g is None:
        return True
    if g.get("task") == "attack" and g.get("target") != e["id"]:
        return False
    return LK.owner(g)[1] in FREE_CLS


def _blocked(tac, foes, u, e):
    """True when another enemy that is no skirmisher stands within SKB1_PATH_M of u's straight way to e."""
    a, b = LK.p_(u), LK.p_(e)
    dx, dz = b[0] - a[0], b[1] - a[1]
    n2 = dx * dx + dz * dz or 1.0
    for f in foes:
        if f["id"] == e["id"] or (f.get("men") or 0) <= 0 or f.get("routing") or skirmisher(tac, f):
            continue
        p = LK.p_(f)
        k = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / n2))
        if LK.d_(p, (a[0] + k * dx, a[1] + k * dz)) <= SKB1_PATH_M:
            return True
    return False


def _binder(tac, st, gof, foes, line, e, free, busy=(), line_ok=True):
    """(unit, tier) by the order rider, line 2 / reserve foot, line member (only with line_ok); None when nobody is
    free. Skipped: units in busy (retry pause), units whose way to e passes another enemy (_blocked), riders while a
    free enemy rider stands within SKB1_CAV_START_M of e."""
    T = LK.T()
    PRF = LK._mod("twai_pairfront")
    blk = PRF._block_ids(tac, st)
    ids = {u["id"] for u in line}
    pe = LK.p_(e)
    roles = getattr(tac, "roles", None) or {}
    riders, foot = [], []
    for u in tac.own(st):
        if u["id"] in ids or u["id"] in busy or not _free(tac, gof, foes, u, e):
            continue
        d = LK.d_(LK.p_(u), pe)
        if d > SKB1_REACH_M or _blocked(tac, foes, u, e):
            continue
        r = tac.eff_role(u)
        if LK.is_cav_u(tac, u) and r != "elephant":
            if r != "missile_cav":
                riders.append((d, u["id"], u))
        elif roles.get(u["id"]) in ("line2", "reserve") and LK.foot(tac, u) and not T.is_missile(r) \
                and not LK.is_pike(tac, u) and u["id"] not in blk \
                and (not SKV.SKV1_ON or SKV.start_ok(tac, st, u, e, line, free)):   # SKV1: no rider can catch it
            foot.append((d, u["id"], u))
    if riders and _cav_near(tac, free, e, SKB1_CAV_START_M) is None:
        return min(riders, key=lambda x: (x[0], x[1]))[2], "rider"
    if foot:
        u = min(foot, key=lambda x: (x[0], x[1]))[2]
        return u, ("line 2" if roles.get(u["id"]) == "line2" else "reserve")
    if not line_ok or len(line) < 3:   # a line member only when every free enemy is a skirmisher; 2 stay
        return None
    _fwd, lat = LK.axes(tac)
    mem = []
    for u in line:
        if u["id"] in blk or u["id"] in busy or LK.is_pike(tac, u) or not _free_line(tac, gof, foes, u, e) \
                or _blocked(tac, foes, u, e):
            continue
        pu = LK.p_(u)
        if LK.d_(pu, pe) > SKB1_AWAY_M or LK.dot((pe[0] - pu[0], pe[1] - pu[1]), _fwd) <= 0:
            continue   # a line member leaves only for a skirmisher in front of it within SKB1_AWAY_M
        side = abs(LK.dot((pe[0] - pu[0], pe[1] - pu[1]), lat))
        mem.append((side, LK.d_(pu, pe), u["id"], u))
    if not mem:
        return None
    return min(mem, key=lambda x: (x[0], x[1], x[2]))[3], "line"


def _free_line(tac, gof, foes, u, e):
    """A line member may bind: not in melee, no plan task, not the general, its group attacks nothing else and is no
    exit, emergency, directive, task, safety or skirmish group."""
    if u.get("routing") or tac.is_general(u) or LK.melee(u, foes) or _task(tac, u["id"]):
        return False
    g = gof.get(u["id"])
    if g is None:
        return True
    if g.get("task") == "attack" and g.get("target") != e["id"]:
        return False
    return LK.owner(g)[1] not in YIELD_CLS
