"""twai_elescort.py - EL3: an elephant never attacks alone (owner 23.11., switch EL3_ON; hooks in twai_elshock.py).

Owner (owner 23.11., DeI): an elephant never attacks alone. A melee unit (not necessarily pikes or phalanx)
attacks together with it as backup. Session 20261122_231325 battle 2: EL2 charged E1.3 at 177 m alone (GL720); its
helpers were only searched once in melee and all were filtered (A1.7 at 108 m by LC2's 40 m line 1 limit); "no
helper in time" (GL764/835), out to the free side and broken (GL836/854).

Rules here:
1. No EL2 charge without a backup at the charge tick (gate, hook before _start in twai_elshock.one): any free melee
   foot or shock rider within EL3_REACH_M of the target that arrives no more than EL3_LATE_S after the elephant
   (distance / json speed_run). LC2's line 1 limit does not apply (owner rule). Pikes and hoplites help frontally
   only (the group has no attack_from, FL1); a member of the PHX1/PKW1 block is no backup (the wall pulls it back).
   A rider is no backup on spears, pikes or hoplites (riders keep away from spears). Not the general, elephants,
   missile roles, reserve, withdrawn, retreating, relief, PT1 locked or a unit fighting another enemy.
2. No backup: the elephant waits behind the line (EL2 follow, else it holds), "EL3: A1.9 waits: no backup ...".
3. Every tick (step, hook in twai_elshock.groups) the backup gets the elephant's target ("EL3 backup <id>", in
   twai_cavhold.EXEMPT, twai_front2.KEEP_PREFIX, twai_pikes.NO_RECRUIT, twai_arbiter.OWNERS class safety). A target
   set elsewhere (Claude's directive, a nearer one, a bump) needs a backup the same way.
4. Backup lost (gone, routing, taken by an earlier job, fighting another enemy): another one within EL3_SPARE_M of the
   target takes over; none: the elephant leaves after EL3_LOST_S (out to the free side in melee, else it waits).
State tac._el3 {elephant id: job}. Never raises: an error logs once and EL2 runs unchanged.
EL4 fix 23.11. (game test 20261123_014110 battle 3: A1.9 waited 110 s, its target E1.8 already fought block member
A1.3), only with twai_elchain.EL4_ON: a target own melee units already touch (bound, E4.in_contact) needs no separate
backup, whatever those units are (block member, used, line 1): gate and step take it without one, and no lost-backup
exit runs while it stays bound. A free line 1 foot unit (tac.roles "line1", not in melee, LC2's test) is a backup only
for a target in its own lane in front (in_lane, EL3_LANE_M sideways, guessed), never one it leaves the line for.
EL3b fix 06.12. (game test 20261206_000910 battle 1: A1.9 bumped into free E1.6/E1.8 on the way to a bound target 6
times, left each after 10 s without backup, 27 -> 19 men; switch EL3B_ON): the no-backup exit (rule 4) is remembered
per (elephant, target) in tac._el3["nob"]; EL2 neither re-charges (pick) nor "meets" (bump) that target while held()
is True, i.e. until it is bound (bound_by, EL3's own test) or a backup would come (find with EL5 as dry run: no
block unit is sent out by a check). The exit run notes "Elephant EL3: out, no backup" instead of EL2's "(about to break)".
"""
import math
import time

import twai_elephant as EL
import twai_flankrule as FL

EL3_ON = True             # EL3 switch (owner 23.11.); False = EL2 exactly as before
EL3_REACH_M = 120.0       # a backup stands this close to the target at the charge tick
EL3_LATE_S = 15.0         # ... and arrives no more than this after the elephant (distance / speed_run)
EL3_SPARE_M = 60.0        # backup lost: another one this close to the target takes over (no time check)
EL3_LOST_S = 10           # backup lost and no other one: the elephant leaves after this
EL3_SAY_S = 15            # the same wait line again after this long at the earliest
EL3_LANE_M = 15.0         # guessed (EL4 fix): a free line 1 backup only for a target this close sideways of its lane
EL3_SPEED = 4.0           # speed (m/s) of a unit without json speed_run (as EL2 limit)
FOOT_ROLES = ("melee_inf", "spear_inf", "pike_inf")
RIDER_ROLES = ("shock_cav", "melee_cav")
NAME = "EL3 backup %s"
EL3B_ON = True            # EL3b switch (fix 06.12.): no re-charge of a target left without backup until one is there
EL3B_NOTE = "Elephant EL3: out, no backup"


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _es():
    import twai_elshock as ES   # lazy: twai_elshock imports this module
    return ES


def _mem(tac):
    return tac.__dict__.setdefault("_el3", {"jobs": {}, "said": {}, "broken": False})


def _say(tac, key, now, text, every=EL3_SAY_S):
    said = _mem(tac)["said"]
    if now - said.get(key, -1e9) >= every:
        said[key] = now
        tac.log(text)


def _eta(tac, a, t):
    sp = (tac.db.get(a["type"]) or {}).get("speed_run") or EL3_SPEED
    return _d(a, t) / max(float(sp), 1.0)


def _spears(tac, e):
    try:
        import twai_spearguard as SPG
        return bool(SPG.spear_db(tac, e)) or FL.phalanx(tac, e)
    except Exception:  # noqa
        return bool(e.get("spear"))


def _fights_other(a, t, foes, reach):
    return any(e["id"] != t["id"] and EL.touching(a, e, reach) for e in foes)


def _e4():
    import twai_elchain as E4   # lazy: twai_elchain imports this module
    return E4


def bound_by(tac, t, u, own, reach, st=None, used=None):
    """EL4 fix: own melee units (not u) touching t (EL4's bound test); empty with EL4_ON False."""
    E4 = _e4()
    out = E4.in_contact(tac, t, u, own, reach) if E4.EL4_ON else []
    return out or __import__("twai_elesupport").front(tac, st, u, t, own, None, reach, used)   # EL5 (a): block front


def in_lane(tac, a, t):
    """True when t lies in front of a within EL3_REACH_M and at most EL3_LANE_M sideways of a's forward line (its
    facing, else the army's forward axis): the enemy the line unit meets anyway."""
    f = EL._facing(a.get("bearing"))
    if f is None:
        import twai_linekeep as LK
        f = LK.axes(tac)[0]
    dx, dz = t["x"] - a["x"], t["z"] - a["z"]
    along, side = dx * f[0] + dz * f[1], abs(dx * f[1] - dz * f[0])
    return 0.0 < along <= EL3_REACH_M and side <= EL3_LANE_M


def _free_line1(tac, st, a, t, foes):
    """EL4 fix (owner: the line stays intact): a line 1 foot unit not in melee (LC2's test) that would leave its lane
    sideways for t (in_lane); False with EL4_ON False."""
    if not _e4().EL4_ON or (tac.roles or {}).get(a["id"]) != "line1":
        return False
    import twai_linekeep as LK
    return LK.foot(tac, a) and LK.gate(tac, st) and not LK.melee(a, foes) and not in_lane(tac, a, t)


def suited(tac, st, a, t, u, foes, used, reach, busy=None, block=None):
    """True when a may be the backup of elephant u on t (distance and time not checked here)."""
    aid = a["id"]
    if aid == u["id"] or aid in used or a.get("routing") or a.get("men", 0) <= 0 or tac.is_general(a) \
            or EL.is_elephant(tac, a) or tac.roles.get(aid) == "reserve":
        return False
    busy = _es()._busy(tac, st) if busy is None else busy
    block = FL.block(tac, st) if block is None else block
    if aid in busy or aid in block or _fights_other(a, t, foes, reach) or _free_line1(tac, st, a, t, foes):
        return False
    role = tac.eff_role(a)
    if role in FOOT_ROLES and a.get("kind") != "cav":
        return True
    return role in RIDER_ROLES and not _spears(tac, t)


def find(tac, st, u, t, own, foes, used, reach, spare=False, skip=(), dry=False):
    """(unit, distance) of the best backup or (None, None). spare: within EL3_SPARE_M, no time check. dry: the EL5
    fallback only answers (EL3b check: no block unit is sent out for a target the elephant may not take)."""
    busy, block = _es()._busy(tac, st), FL.block(tac, st)
    late = _eta(tac, u, t) + EL3_LATE_S
    best = None
    for a in own:
        if a["id"] in skip or not suited(tac, st, a, t, u, foes, used, reach, busy, block):
            continue
        d = _d(a, t)
        if d > (EL3_SPARE_M if spare else EL3_REACH_M):
            continue
        eta = _eta(tac, a, t)
        if not spare and eta > late:
            continue
        if best is None or (eta, d, a["id"]) < best[0]:
            best = ((eta, d, a["id"]), a)
    if best is None:   # EL5 (b): an idle block, line or held unit (owner 24.11., switch in twai_elesupport)
        return __import__("twai_elesupport").find(tac, st, u, t, own, foes, used, reach, skip, dry=dry)
    return (best[1], best[0][1]) if best else (None, None)


def _set(tac, uid, tid, bid, now):
    _mem(tac)["jobs"][uid] = {"t": tid, "b": bid, "lost": None, "since": now}


def _bind(tac, u, t, own, reach, now, st=None, used=None):
    """EL4 fix: t bound (own melee units touch it): a job without a separate backup, logged; False when t is free."""
    mates = bound_by(tac, t, u, own, reach, st, used)
    if not mates:
        return False
    _mem(tac)["jobs"][u["id"]] = {"t": t["id"], "b": None, "lost": None, "since": now, "bound": True}
    tac.log("EL3: %s charges %s: bound (fights %s), no separate backup" % (
        u["id"], t["id"], ", ".join(sorted(a["id"] for a in mates))))
    return True


def gate(tac, st, u, t, own, foes, used, reach):
    """Hook before _start (EL2's new charge): True with a backup assigned (logged), False: no charge (wait)."""
    try:
        now = st["tick"]
        if _bind(tac, u, t, own, reach, now, st, used):   # EL4 fix: the units in contact are the backup
            return True
        b, d = find(tac, st, u, t, own, foes, used, reach)
        if b is None:
            _mem(tac)["jobs"].pop(u["id"], None)
            return False
        _set(tac, u["id"], t["id"], b["id"], now)
        tac.log("EL3: %s charges %s with %s (backup %d m)" % (u["id"], t["id"], b["id"], d))
        return True
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return True


def _clear(el, u, now):
    """The EL2 record forgets its target: the next tick picks again through the gate."""
    r = el._r(u["id"], now)
    r.update(t=None, melee_t=None)
    r.setdefault("el2", {}).update(t=None, help={})


def wait(tac, st, u, t, foes, own, m):
    """No backup: wait behind the line (EL2 follow), else hold."""
    try:
        now, uid = st["tick"], u["id"]
        _say(tac, ("wait", uid), now, "EL3: %s waits: no backup for %s (none within %d m in time)" % (
            uid, t["id"] if t else "?", EL3_REACH_M))
        g = _es().follow(tac, st, u, foes, own, m)
        tac.notes[uid] = "Elephant EL3: waits behind the line, no backup for %s" % (t["id"] if t else "?")
        return [g] if g is not None else [{"name": "Elephant holds %s" % uid, "units": [uid], "task": "halt"}]
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return [{"name": "Elephant holds %s" % u["id"], "units": [u["id"]], "task": "halt"}]


def _broken(tac, ex):
    mem = _mem(tac)
    if not mem["broken"]:
        mem["broken"] = True
        try:
            tac.log("EL3 error: %s: %s (EL2 without backup this time)" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass


def _lost_why(tac, st, b, t, u, foes, used, reach):
    if b is None:
        return "gone"
    if b.get("routing") or b.get("men", 0) <= 0:
        return "routs"
    if b["id"] in used:
        return "taken by another job"
    if b["id"] in _es()._busy(tac, st):
        return "withdrawn or locked"
    if _fights_other(b, t, foes, reach):
        return "fights another enemy"
    return __import__("twai_elesupport").lost(tac, st, u, b, t, reach)   # EL5: its block backup's time is up


def step(el, tac, st, u, gl, foes, own, reach, used):
    """Hook in twai_elshock.groups after one(): the backup group joins the charge, or the elephant waits or leaves."""
    try:
        return _step(el, tac, st, u, gl, foes, own, reach, used)
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return gl


def _step(el, tac, st, u, gl, foes, own, reach, used):
    uid, now, jobs = u["id"], st["tick"], _mem(tac)["jobs"]
    ch = next((g for g in gl if g.get("name") == "Elephant EL2 %s" % uid and g.get("task") == "attack"), None)
    t = st["by_id"].get((ch or {}).get("target") or "")
    if t is None:
        jobs.pop(uid, None)            # no charge (follows, holds, rests, out): no backup job
        return gl
    touch = EL.touching(u, t, reach)
    j = jobs.get(uid)
    bound = bound_by(tac, t, u, own, reach, st, used)   # EL4 fix: empty with EL4_ON False
    if j is None or j["t"] != t["id"]:  # a target set outside the gate (directive, nearer one, a bump)
        if bound and _bind(tac, u, t, own, reach, now, st, used):
            return gl                  # EL4 fix: the units in contact are the backup (EL4's next target too)
        old =st["by_id"].get(j["b"]) if j and j.get("b") else None
        b, d = (old, _d(old, t)) if old is not None and suited(tac, st, old, t, u, foes, used, reach) \
            and _d(old, t) <= EL3_REACH_M else find(tac, st, u, t, own, foes, used, reach)
        if b is not None:
            _set(tac, uid, t["id"], b["id"], now)
            tac.log("EL3: %s charges %s with %s (backup %d m)" % (uid, t["id"], b["id"], d))
        elif touch:
            jobs[uid] = {"t": t["id"], "b": None, "lost": now, "since": now}
            _say(tac, ("lost", uid, t["id"]), now, "EL3: %s in melee with %s without backup: leaves in %d s unless "
                 "one comes within %d m" % (uid, t["id"], EL3_LOST_S, EL3_SPARE_M))
        else:
            jobs.pop(uid, None)
            _clear(el, u, now)
            return wait(tac, st, u, t, foes, own, el._r(uid, now).get("el2", {}))
    j = jobs[uid]
    b = st["by_id"].get(j["b"] or "")
    why = _lost_why(tac, st, b, t, u, foes, used, reach) if j["b"] else "gone"
    if bound:                          # EL4 fix: bound target: no lost-backup exit; the old backup keeps its order
        j["lost"] = None               # only while it is still a free, suited backup (never a block member)
        if why is not None or not suited(tac, st, b, t, u, foes, used, reach):
            return gl
    j.pop("bound", None)               # no longer bound: the old backup rules below
    if why is not None:
        n, d = find(tac, st, u, t, own, foes, used, reach, spare=True, skip=(j["b"],))
        if n is not None:
            tac.log("EL3: %s new backup %s on %s (%s %s, %d m)" % (uid, n["id"], t["id"], j["b"] or "backup",
                                                                     why, d))
            j.update(b=n["id"], lost=None)
            b = n
        else:
            if j["lost"] is None:
                j["lost"] = now
                tac.log("EL3: %s lost its backup %s on %s (%s): leaves in %d s unless another comes" % (
                    uid, j["b"] or "(units in contact)", t["id"], why, EL3_LOST_S))
            if now - j["lost"] < EL3_LOST_S:
                return gl              # keeps fighting while the clock runs
            jobs.pop(uid, None)
            r = el._r(uid, now)
            if touch:
                p = el.exit_point(tac, u, t, foes)
                r.update(exit=p, exit_t=now, last=t["id"], t=None, melee_t=None)
                r.setdefault("el2", {}).update(t=None, help={})
                tac.log("EL3: %s leaves %s: no backup for %d s, out to (%.0f, %.0f)" % (
                    uid, t["id"], EL3_LOST_S, p[0], p[1]))
                if EL3B_ON:            # EL3b: remembered; EL2 does not come back to t without a backup
                    _mem(tac).setdefault("nob", {})[(uid, t["id"])] = (now, time.strftime("%H:%M:%S"))
                    r["exit_note"] = (p, EL3B_NOTE)
                tac.notes[uid] = "Elephant EL3: out, no backup"
                return [_es()._out(uid, p)]
            _clear(el, u, now)
            return wait(tac, st, u, t, foes, own, r.get("el2", {}))
    bid = b["id"]
    out = [g for g in gl if list(g.get("units") or ()) != [bid]]   # an EL2 help group of the backup gives way
    out.append({"name": NAME % bid, "units": [bid], "task": "attack", "target": t["id"], "run": True,
                "on_target_lost": "halt"})
    tac.notes[bid] = "EL3: backup of elephant %s on %s" % (uid, t["id"])
    return out


def held(tac, st, u, e, own, foes, used, reach):
    """EL3b (hooks in twai_elshock pick and bump): True while elephant u left enemy e by the no-backup exit and e is
    neither bound (bound_by) nor has a backup that would come (find, EL5 dry). Then the record ends. Never raises."""
    try:
        nob = _mem(tac).get("nob")
        rec = nob.get((u["id"], e["id"])) if nob else None
        if rec is None:
            return False
        used = set() if used is None else used
        bound = bound_by(tac, e, u, own, reach, st, used)
        b = None if bound else find(tac, st, u, e, own, foes, used, reach, dry=True)[0]
        if bound or b is not None:
            nob.pop((u["id"], e["id"]), None)
            tac.log("EL3b: %s may charge %s again (%s)" % (
                u["id"], e["id"], "bound, fights %s" % bound[0]["id"] if bound else "backup %s" % b["id"]))
            return False
        _say(tac, ("el3b", u["id"], e["id"]), st["tick"], "EL3b: %s does not re-charge %s (left without backup %s, "
             "no backup yet)" % (u["id"], e["id"], rec[1]))
        return True
    except Exception as ex:  # noqa
        mem = _mem(tac)
        if not mem.get("broken3b"):
            mem["broken3b"] = True
            tac.log("EL3b error: %s: %s (EL2 as before this time)" % (type(ex).__name__, ex))
        return False
