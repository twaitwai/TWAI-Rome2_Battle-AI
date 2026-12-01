"""twai_reserve.py - RS1: the reserve stays near the fight and goes in when the line loses (2026-11-11).

Session 20261111_143422 (owner rule: "far behind, many townsfolk and 2 phalanxes just stood there for long; keep the
reserves nearer to the fight"): five units of Armed Citizens stood 236-262 m behind the first line for the whole fight
and two Citizen Militia 215-277 m, 444 men without a loss, while the line fell from 100 to 24 % coherence. Causes:
(1) the reserve slot is RESERVE_BACK behind the anchor of the plan, the fight had moved 110 m past it; (2) the reserve
only reacts to enemies behind the front, cavalry on the flank and a routed first-line unit (Befund 20261111_005834).

slot_center(): the centre of the reserve line. In the fight RS_BACK_M behind the real front (centre of the own first-line
units in contact, tac.front_ref); before contact RESERVE_BACK behind the first line where it really stands when it has
marched ahead of the anchor.

reinforce(): free reserve foot attacks an enemy that is in melee with own units, from the side, where an own unit is
outnumbered, loses clearly more men than its opponent or is down to half its men; when the battle state is behind,
critical or lost every fight counts and no unit is kept back. One job per unit until the target routs, at most
RS_PER_TARGET reserve units per enemy.

No import of twai_tactics (the tactician passes itself as tac).
"""
import math

RS_BACK_M = 70.0        # reserve line this far behind the real front while the first line fights
RS_AHEAD_M = 40.0       # before contact: the first line stands this far ahead of the anchor = measure from the line
RS_RUN_M = 150.0        # the reserve runs to its line when it is farther away than this during the fight
RS_REACH_M = 400.0      # a reserve unit goes to a fight at most this far away
RS_PER_TARGET = 2       # at most this many reserve units against one enemy
RS_LOSS_RATIO = 1.5     # an own unit loses this many times the men of its opponents (10 s) = it is losing ...
RS_LOSS_MIN = 3         # ... and at least this many men in 10 s
RS_HALF = 0.5           # an own unit at or below this share of its starting men needs help
RS_JOB_S = 180          # a job that never reached its target ends after this long
ALL_IN_LEVELS = ("behind", "critical", "lost")   # battle state at which every reserve unit goes in
CONTACT_K = 1.4         # contact = within CONTACT * this (as Tactician.contacts)
SKIP_ROLES = ("missile_inf", "javelin_inf", "artillery", "missile_cav", "shock_cav", "melee_cav", "general", "chariot",
              "elephant")


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def slot_center(tac, st, center, fwd, back):
    """Centre of the reserve line (see module text). center = anchor of the plan, back = RESERVE_BACK."""
    if tac.phase in ("engage", "pursuit"):
        fr = getattr(tac, "front_ref", None)
        if fr is not None:
            return (fr[0] - fwd[0] * RS_BACK_M, fr[1] - fwd[1] * RS_BACK_M)
    line1 = tac.with_role(st, "line1")
    if line1:
        cx = sum(u["x"] for u in line1) / len(line1)
        cz = sum(u["z"] for u in line1) / len(line1)
        ahead = (cx - center[0]) * fwd[0] + (cz - center[1]) * fwd[1]
        if ahead > RS_AHEAD_M:
            return (center[0] + fwd[0] * (ahead - back), center[1] + fwd[1] * (ahead - back))
    return (center[0] - fwd[0] * back, center[1] - fwd[1] * back)


def far_from(res, c):
    """True when the reserve units are on average farther than RS_RUN_M from their line centre (they run)."""
    if not res:
        return False
    return sum(math.hypot(u["x"] - c[0], u["z"] - c[1]) for u in res) / len(res) > RS_RUN_M


def _need(tac, a, opp, now):
    """How badly own unit a (in contact with the enemies opp) needs help: 0 = not at all."""
    need = 0.0
    if len(opp) >= 2:
        need = 2.0 + len(opp)
    la = tac.losses(a["id"], now)
    le = sum(tac.losses(e["id"], now) for e in opp)
    if la >= RS_LOSS_MIN and la > RS_LOSS_RATIO * max(le, 1):
        need = max(need, 2.0 + min(4.0, la / float(max(le, 1))))
    if a["men"] <= RS_HALF * (tac.init_men.get(a["id"], a["men"]) or 1):
        need = max(need, 2.5)
    return need


def reinforce(tac, st, foes, res, used, contact=25.0):
    """Groups for free reserve units that go into a fight (see module text). res = free reserve units of this tick;
    units that get a job are added to used. contact = CONTACT of the tactician. Never raises."""
    mark = set(used)
    try:
        return _reinforce(tac, st, foes, res, used, contact)
    except Exception as e:      # a running battle must not stop because of one rule
        if not tac.__dict__.get("rs_broken"):
            tac.rs_broken = True
            tac.log("Reserve rule: error (%s: %s), the reserve holds its line this tick" % (type(e).__name__, e))
        used.intersection_update(mark)
        return []


def _reinforce(tac, st, foes, res, used, contact):
    if tac.phase != "engage" or not res or not foes:
        return []
    now = st["tick"]
    reach = contact * CONTACT_K
    jobs = tac.__dict__.setdefault("rs_job", {})        # id -> (enemy id, tick)
    logged = tac.__dict__.setdefault("rs_logged", {})
    own = tac.own(st)
    cands = [u for u in res if u["id"] not in used and tac.roles.get(u["id"]) == "reserve"
             and tac.db.role_of(u) not in SKIP_ROLES]
    if not cands:
        return []
    cand_ids = {u["id"] for u in cands}
    level = getattr(getattr(tac, "verdict", None), "level", "even")
    all_in = level in ALL_IN_LEVELS
    keep = 0 if all_in else max(0, int((tac.plan or {}).get("min_reserve", 1) or 0))
    import twai_cmdbig as CB   # CMD5c: keep 0 for the committed sector, min_reserve elsewhere (lazy import)
    keep0, keep = keep, (0 if CB.committed(tac) else keep)
    groups, taken = [], {}

    def grp(u, e):
        used.add(u["id"])
        tac.notes[u["id"]] = "Reserve: reinforces the line against %s" % e["id"]
        return {"name": "Reserve reinforces %s" % u["id"], "units": [u["id"]], "task": "attack", "target": e["id"],
                "attack_from": "flank", "run": True, "on_target_lost": "nearest"}

    # running jobs first: until the target routs or dies, or the unit never got there
    for uid in list(jobs):
        eid, t0 = jobs[uid]
        u, e = st["by_id"].get(uid), st["by_id"].get(eid)
        if (uid not in cand_ids or e is None or not tac.alive(e) or e.get("visible") is False
                or (now - t0 > RS_JOB_S and _d(u, e) > reach)):
            jobs.pop(uid, None)
            continue
        groups.append(grp(u, e))
        taken[eid] = taken.get(eid, 0) + 1
    free = [u for u in cands if u["id"] not in used]
    if len(free) <= keep:
        return groups
    # fights that need help
    fights = []
    for a in own:
        if a["id"] in cand_ids or tac.is_general(a):
            continue
        opp = [e for e in foes if _d(a, e) < reach]
        if not opp:
            continue
        need = _need(tac, a, opp, now)
        if all_in:
            need = max(need, 1.0)
        if need <= 0:
            continue
        # the enemy there with the fewest own units on it
        e = min(opp, key=lambda x: (sum(1 for b in own if _d(b, x) < reach), _d(a, x)))
        fights.append((need, a, e))
    fights.sort(key=lambda f: -f[0])
    import twai_cmdline as CL   # CMD6a: a fight in the reserve focus or the main sector first (lazy import)
    if CL.CMD6A_ON:
        fights.sort(key=lambda f: -(f[0] + CL.reserve_bonus(tac, st, f[1])))
    for need, a, e in fights:
        while len(free) > CB.fight_keep(tac, st, a, keep0) and taken.get(e["id"], 0) < RS_PER_TARGET:   # CMD5c
            near = [u for u in free if _d(u, e) <= RS_REACH_M]
            if not near:
                break
            u = min(near, key=lambda x: _d(x, e))
            free.remove(u)
            jobs[u["id"]] = (e["id"], now)
            taken[e["id"]] = taken.get(e["id"], 0) + 1
            groups.append(grp(u, e))
            if logged.get(u["id"]) != e["id"]:
                logged[u["id"]] = e["id"]
                tac.log("Reserve %s reinforces the line: into the side of %s, %.0f m away (%s needs help%s)" % (
                    u["id"], e["id"], _d(u, e), a["id"], ", battle state %s" % level if all_in else ""))
    return groups
