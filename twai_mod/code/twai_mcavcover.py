"""twai_mcavcover.py - MC1 (owner 21.11.): missile cavalry goes forward only with cavalry cover.

Owner rule 21.11.: "Maybe a missile cavalry unit goes forward, but then please with cavalry support when the enemy
has fast cavalry (that is in the stats)." The army otherwise advances closed (karte foot.13).

Field battles only (twai_pikepin.field), not in the deployment, not when the battle is hopeless. Runs at the end of
twai_skirmevade.apply (SV.apply, the last group writer of the field step), so it sees the final groups.
1. Rider: own unit with the json role missile_cav, not the general, not routing, not withdrawn, ammunition not
   spent (0 = melee cavalry), not in a Hopeless, exit or never-touch group. Forward: its final group target (move
   point, attack target) or its position lies more than MC1_FWD_M beyond the own line 1 front along fwd. The line
   front is the median of the line 1 units projected on fwd from the anchor (own foot when there is no line 1; no
   foot at all: MC1 does nothing).
2. Danger: a free enemy cavalry unit (not routing, no own unit within twai_tactics.CONTACT) whose run speed
   (unit data speed_run) is at least the rider's run speed minus MC1_SPEED_PAD. A missing speed counts as fast.
3. Cover: the nearest own melee or shock cavalry unit that is not the general, not in melee, not routing or
   withdrawn, not already a cover, not in a Claude directive, plan task, emergency or exit group, not PT1 locked and
   allowed by the claim registry (twai_arbclaim.may_take, class safety 60). Its group "Cover MC1 <rider>" is a move
   to the point MC1_COVER_M from the rider, behind it (against fwd) and to the side of the dangerous enemy rider,
   at a run when farther than MC1_RUN_M; an attack on that enemy when it comes within MC1_ENGAGE_M of the rider.
   The unit goes in through twai_arbclaim.take (claim src MC1, class safety), refreshed every tick.
   The cover ends when the rider is back within MC1_FWD_M of the line front, the danger is gone for MC1_FREE_S, the
   rider or the cover is gone, or another module took the cover for an emergency, an exit, a directive or a task.
4. No cover: the rider's forward target is pulled back to MC1_FWD_M beyond the line front (group "Cover MC1 back
   <rider>"), unless it is in melee, evading (SV1 and SV2 "Escape" groups) or in a Claude directive or plan task.
   A rider in melee, evading or in a contact task (SV2 st["sv2_contact"], else SV1's ordered charge: a melee
   charge) gets no new cover and is not pulled back; a running cover goes on.
   Owner rule A (19.11., decided for MC1 21.11.): a rider in SK1's fire attack (twai_skirmcav.missile_job) is never
   pulled back, because a move order blocks the game's skirmish dodge. It still gets a cover when one is free.
Log lines (once per change): "MC1: A1.4 covers missile cavalry A1.5 against E1.6 (as fast, 7.5 vs 7.2 m/s)",
"MC1: A1.5 stays within 60 m of the line: no cover against E1.6", "MC1: A1.5 in a fire attack: no cover against
E1.1, skirmish mode evades", "MC1: cover A1.4 over (...)". Never raises.
"""
import math
import sys

import twai_arbclaim as AC
import twai_cavhold as CH  # CH1: the cover attack asks CH1 (cavalry outnumbered)
import twai_cmdhelp as CMDH   # CMD5a: a unit on another writer's loan is no cover
import twai_cavrisk as CR     # CAV2: the cover attacks only at the CMD4 value, ends with the rider's job
from twai_arbiter import owner_of

MC1_ON = True            # MC1 (owner 21.11.): forward missile cavalry only with cover against fast enemy cavalry
MC1_FWD_M = 60.0         # a rider counts as forward this far beyond the line 1 front along fwd
MC1_SPEED_PAD = 0.5      # enemy cavalry is fast when its run speed >= the rider's run speed minus this (m/s)
MC1_COVER_M = 40.0       # the cover waits this far from the rider, behind it, on the side of the enemy rider
MC1_ENGAGE_M = 80.0      # the cover attacks the enemy rider when it comes this close to the rider
MC1_FREE_S = 10          # the cover ends after this many seconds without danger
MC1_RUN_M = 60.0         # the cover runs to its point when it is farther than this

RIDER_ROLE = "missile_cav"
COVER_ROLES = ("shock_cav", "melee_cav")
PREFIX = "Cover MC1"                      # twai_arbiter.OWNERS: ("Cover MC1", "MC1", "safety")
BACK = "Cover MC1 back"
SRC = "MC1"
NEVER = ("withdraw", "rout", "keep", "release", "occupy", "assault", "attack_building")
HOPELESS_PREFIX = "Hopeless"
EVADE_PREFIX = "Escape SV"                # SV1 "Escape SV1 <id>", SV2 "Escape SV2 <id>"
CLAUDE_PREFIX = ("Claude:", "Plan:")      # Claude's directive and plan task groups
TAKEN_CLS = ("exit", "emergency", "directive", "task")   # a cover in such a group is needed elsewhere


def _T():
    return sys.modules.get("twai_tactics") or __import__("twai_tactics")


def _SV():
    return sys.modules.get("twai_skirmevade") or __import__("twai_skirmevade")


def _p(u):
    return (float(u["x"]), float(u["z"]))


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1]


def _mem(tac):
    m = tac.__dict__.get("_mc1")
    if m is None:
        m = tac.__dict__["_mc1"] = {"cov": {}, "pull": set(), "err": False}
    return m


def _role(tac, u):
    try:
        return tac.db.role_of(u)
    except Exception:  # noqa: BLE001
        return None


def speed(tac, u):
    """Run speed (m/s) of u from the unit data (speed_run), or None."""
    try:
        d = tac.db.get(u.get("type")) or {}
        v = float(d.get("speed_run") or 0.0)
        return v if v > 0 else None
    except Exception:  # noqa: BLE001
        return None


def _gname(g):
    return str((g or {}).get("name") or "")


def _cls(g):
    return owner_of(_gname(g))[1] if g else None


def _off(tac, u, g):
    """True when u is no unit MC1 may touch at all (withdrawn, hands off, own job, Hopeless, exit)."""
    uid = u["id"]
    if uid in (getattr(tac, "withdrawn", None) or ()) or uid in (getattr(tac, "hands_off", None) or ()):
        return True
    g = g or {}
    return g.get("task") in NEVER or _gname(g).startswith(HOPELESS_PREFIX) or _cls(g) == "exit"


def _in_melee(u, units, side):
    C = _T().CONTACT
    return any(x.get("side") == side and (x.get("men") or 0) > 0 and not x.get("routing")
               and _d(_p(u), _p(x)) <= C for x in units)


def _spent(u):
    """True when the ammunition is known and spent: the rider is melee cavalry then (karte missile.4, SV2 C9)."""
    try:
        return u.get("ammo") is not None and float(u["ammo"]) <= 0
    except (TypeError, ValueError):
        return False


def line_front(tac, st, own, fwd):
    """Projection on fwd (from the anchor) of the own line 1 front: the median of line 1, else of own foot."""
    roles = getattr(tac, "roles", None) or {}
    us = [u for u in own.values() if roles.get(u["id"]) == "line1"]
    if not us:
        us = [u for u in own.values() if u.get("kind") != "cav"]
    if not us:
        return None
    a = tac.anchor
    ps = sorted(_dot((u["x"] - a[0], u["z"] - a[1]), fwd) for u in us)
    n = len(ps)
    return ps[n // 2] if n % 2 else 0.5 * (ps[n // 2 - 1] + ps[n // 2])


def target_of(st, u, g):
    """The final target point of u in group g: its move slot or point, its attack target, else its position."""
    g = g or {}
    if g.get("task") == "move":
        for p in g.get("positions") or []:
            if p.get("unit") == u["id"]:
                return (float(p["x"]), float(p["z"]))
        if g.get("to"):
            return (float(g["to"][0]), float(g["to"][1]))
    if g.get("task") == "attack":
        e = (st.get("by_id") or {}).get(g.get("target"))
        if e:
            return _p(e)
    return _p(u)


def _proj(tac, p, fwd):
    a = tac.anchor
    return _dot((p[0] - a[0], p[1] - a[1]), fwd)


def dangers(tac, u, foes, own_units):
    """[(distance, enemy, enemy speed, rider speed)] of free enemy cavalry at least as fast (minus the pad), nearest
    first."""
    T, mine, out = _T(), speed(tac, u), []
    for e in foes or ():
        if e.get("side") != "E" or e.get("routing") or (e.get("men") or 0) <= 0 or e.get("visible") is False:
            continue
        if not (T.is_cav(_role(tac, e)) or e.get("kind") == "cav"):
            continue
        if _in_melee(e, own_units, "A"):
            continue
        v = speed(tac, e)
        if v is not None and mine is not None and v < mine - MC1_SPEED_PAD:
            continue
        out.append((_d(_p(u), _p(e)), e, v, mine))
    out.sort(key=lambda x: (x[0], x[1]["id"]))
    return out


def cover_point(tac, u, e, fwd, lat):
    """MC1_COVER_M from the rider, behind it (against fwd) and to the side of the enemy rider."""
    m = _p(u)
    s = 1.0 if _dot((e["x"] - m[0], e["z"] - m[1]), lat) >= 0 else -1.0
    v = (-fwd[0] + s * lat[0], -fwd[1] + s * lat[1])
    n = math.hypot(v[0], v[1]) or 1.0
    return (m[0] + MC1_COVER_M * v[0] / n, m[1] + MC1_COVER_M * v[1] / n)


def _move(name, uid, to, face, run):
    return {"name": name, "units": [uid], "task": "move", "to": [to[0], to[1]], "shape": "free",
            "positions": [{"unit": uid, "x": to[0], "z": to[1]}], "face": [face[0], face[1]], "run": bool(run)}


def _put(groups, uid, new):
    """Moves uid out of its groups (copies, empty ones dropped) into the new group (no claim)."""
    for i in range(len(groups) - 1, -1, -1):
        g = groups[i]
        if uid not in (g.get("units") or []):
            continue
        ng = dict(g, units=[x for x in g["units"] if x != uid])
        if g.get("positions"):
            ng["positions"] = [p for p in g["positions"] if p.get("unit") != uid]
        if ng["units"]:
            groups[i] = ng
        else:
            del groups[i]
    groups.append(new)


def _end(tac, mem, rid, why):
    rec = mem["cov"].pop(rid, None)
    if rec is None:
        return
    try:
        c = AC.claim_of(tac, rec["cov"])
        if c is not None and c.get("src") == SRC:
            AC.release(tac, rec["cov"])
    except Exception:  # noqa: BLE001
        pass
    tac.log("MC1: cover %s over (%s)" % (rec["cov"], why))


def _unpull(mem, uid):
    """Forgets the logged no-cover state of uid (mem["pull"] holds (uid, "pull" or "fire"))."""
    mem["pull"] = {k for k in mem["pull"] if k[0] != uid}


def _end_all(tac, mem, why):
    for rid in list(mem["cov"]):
        _end(tac, mem, rid, why)
    mem["pull"].clear()


def covers(tac):
    """{rider id: cover id} of the running covers."""
    return {k: r["cov"] for k, r in ((tac.__dict__.get("_mc1") or {}).get("cov") or {}).items()}


def _taken(tac, cid, g, now):
    """Why the cover is needed elsewhere (emergency, exit, directive, task), or None."""
    if _cls(g) in TAKEN_CLS or _gname(g).startswith(CLAUDE_PREFIX):
        return "needed by %s" % owner_of(_gname(g))[0]
    c = AC.claim_of(tac, cid, now)
    if c is not None and c.get("src") != SRC and c.get("prio", 0) > AC.CLASSES["safety"][0]:
        return "needed by %s" % c.get("src")
    return None


def fire_attack(tac, st, u, g):
    """True when the rider is in SK1's fire attack (twai_skirmcav.missile_job, the test of SV1 owner rule A)."""
    try:
        SK = sys.modules.get("twai_skirmcav") or __import__("twai_skirmcav")
        return bool(SK.missile_job(u, g, dict(st, pj2_db=getattr(tac, "db", None))))
    except Exception:  # noqa: BLE001
        return False


def contact(tac, st, u, g):
    """True when the rider is in a contact task (a melee charge): SV2's st["sv2_contact"] of this tick, else SV1's
    ordered charge."""
    try:
        if u["id"] in (st.get("sv2_contact") or ()):
            return True
        SV = _SV()
        return bool(SV.ordered_charge(tac, u, g)) and not SV.IN.SV2_ON
    except Exception:  # noqa: BLE001
        return False


def _candidate(tac, st, u, g, busy, all_units, now):
    uid = u["id"]
    if uid in busy or u.get("kind") != "cav" or u.get("routing") or (u.get("men") or 0) <= 0:
        return False
    if tac.is_general(u) or _role(tac, u) not in COVER_ROLES:
        return False
    if _off(tac, u, g) or _taken(tac, uid, g, now) or _in_melee(u, all_units, "E"):
        return False
    if AC.pt1_locked(tac, uid):
        return False
    if CMDH.lent(tac, uid, "MC1"):   # CMD5a: the loan book
        return False
    return AC.may_take(tac, uid, SRC, now)


def apply(tac, st, groups, foes):
    """End of twai_skirmevade.apply (field step, after every group writer). Never raises."""
    if not MC1_ON:
        return
    try:
        _apply(tac, st, groups, foes)
    except Exception as ex:  # noqa: BLE001
        mem = _mem(tac)
        if not mem["err"]:
            mem["err"] = True
            try:
                tac.log("MC1: error %s: %s, groups unchanged this tick" % (type(ex).__name__, ex))
            except Exception:  # noqa: BLE001
                pass


def _apply(tac, st, groups, foes):
    mem, now = _mem(tac), st.get("tick") or 0
    if not AC.field(tac):
        return _end_all(tac, mem, "siege")
    if st.get("phase") == "deploy":
        return _end_all(tac, mem, "deployment")
    if getattr(tac, "hopeless", False):
        return _end_all(tac, mem, "battle hopeless")
    fwd, lat = tac.axes()
    own = {u["id"]: u for u in tac.own(st)}
    front = line_front(tac, st, own, fwd)
    if front is None:
        return _end_all(tac, mem, "no own line")
    units = st.get("units") or []
    gof = {}
    for g in groups:
        for x in g.get("units") or []:
            gof.setdefault(x, g)
    riders = []
    for uid in sorted(own):
        u = own[uid]
        if _role(tac, u) == RIDER_ROLE and not tac.is_general(u) and not _off(tac, u, gof.get(uid)) \
                and not _spent(u):
            riders.append(u)
    rids = {u["id"] for u in riders}
    for rid in [k for k in mem["cov"] if k not in rids]:
        _end(tac, mem, rid, "missile cavalry %s gone or withdrawn" % rid)
    mem["pull"] = {k for k in mem["pull"] if k[0] in rids}
    limit = front + MC1_FWD_M
    plans = []
    for u in riders:
        uid, g = u["id"], gof.get(uid)
        tgt = target_of(st, u, g)
        fw = _proj(tac, tgt, fwd) > limit or _proj(tac, _p(u), fwd) > limit
        rec = mem["cov"].get(uid)
        if not fw:
            _unpull(mem, uid)
            if rec is not None:
                _end(tac, mem, uid, "%s back within %.0f m of the line" % (uid, MC1_FWD_M))
            continue
        dang = dangers(tac, u, foes, units)
        if rec is not None:
            c = own.get(rec["cov"])
            why = None
            if c is None or _off(tac, c, gof.get(rec["cov"])):
                why = "cover gone or withdrawn"
            else:
                why = _taken(tac, rec["cov"], gof.get(rec["cov"]), now)
                why = why or CR.job_ended(tac, rec, uid, gof.get(uid))   # CAV2: the covered rider's job ended
            if why is None and dang:
                rec["seen"], rec["e"] = now, dang[0][1]["id"]
            if why is None and now - rec["seen"] >= MC1_FREE_S:
                why = "no fast enemy cavalry for %d s" % MC1_FREE_S
            if why is not None:
                _end(tac, mem, uid, why)
                rec = None
            else:
                plans.append((u, rec, dang))
                continue
        plans.append((u, None, dang))
    busy = {r["cov"] for r in mem["cov"].values()}
    for u, rec, dang in plans:
        uid, g = u["id"], gof.get(uid)
        if rec is None:
            if not dang:
                _unpull(mem, uid)
                continue
            if _in_melee(u, units, "E") or _gname(g).startswith(EVADE_PREFIX) or _SV().evading(tac, uid) \
                    or contact(tac, st, u, g):
                continue   # in melee, evading or in a contact task (a melee charge): untouched
            e = dang[0][1]
            cands = [c for c in own.values()
                     if _candidate(tac, st, c, gof.get(c["id"]), busy, units, now)]
            cands.sort(key=lambda c: (_d(_p(c), _p(u)), c["id"]))
            if cands:
                c = cands[0]
                rec = mem["cov"][uid] = {"cov": c["id"], "e": e["id"], "t0": now, "seen": now}
                CR.mark_job(rec, g)   # CAV2: the cover ends with this job of the rider
                busy.add(c["id"])
                _unpull(mem, uid)
                tac.log("MC1: %s covers missile cavalry %s against %s (as fast, %s vs %s m/s)" % (
                    c["id"], uid, e["id"], _sp(dang[0][2]), _sp(dang[0][3])))
            else:
                fire = fire_attack(tac, st, u, g)   # owner A: no move order in SK1's fire attack, the game dodges
                if not fire and not _gname(g).startswith(CLAUDE_PREFIX):
                    _pull(tac, st, groups, u, g, fwd, limit)
                key = (uid, "fire" if fire else "pull")
                if key not in mem["pull"]:
                    mem["pull"] = {k for k in mem["pull"] if k[0] != uid} | {key}
                    tac.log(("MC1: %s in a fire attack: no cover against %s, skirmish mode evades" if fire else
                             "MC1: %s stays within %.0f m of the line: no cover against %s") % (
                        (uid, e["id"]) if fire else (uid, MC1_FWD_M, e["id"])))
                continue
        _order(tac, st, groups, u, rec, dang, fwd, lat, now)


def _sp(v):
    return "?" if v is None else "%.1f" % v


def _pull(tac, st, groups, u, g, fwd, limit):
    """The rider's forward target back to MC1_FWD_M beyond the line front (its lateral place kept)."""
    uid = u["id"]
    tgt = target_of(st, u, g)
    over = _proj(tac, tgt, fwd) - limit
    if over <= 0:
        return   # already on its way back: its own order stays
    to = (tgt[0] - fwd[0] * over, tgt[1] - fwd[1] * over)
    face = (to[0] + fwd[0] * 100.0, to[1] + fwd[1] * 100.0)
    _put(groups, uid, _move("%s %s" % (BACK, uid), uid, to, face, _d(_p(u), to) > MC1_RUN_M))
    tac.notes[uid] = "MC1: no cover against fast enemy cavalry, stays within %.0f m of the line" % MC1_FWD_M


def _order(tac, st, groups, u, rec, dang, fwd, lat, now):
    """The cover's group for this tick: attack the enemy rider within MC1_ENGAGE_M of the rider, else the cover
    point; written through twai_arbclaim.take (claim src MC1, class safety)."""
    uid, cid = u["id"], rec["cov"]
    c = (st.get("by_id") or {}).get(cid)
    by = st.get("by_id") or {}
    e = dang[0][1] if dang else by.get(rec["e"])
    name = "%s %s" % (PREFIX, uid)
    if e is not None and not e.get("routing") and (e.get("men") or 0) > 0 and (
            _d(_p(u), _p(e)) <= MC1_ENGAGE_M or (rec.get("attack") and not dang)) and not CH.cover_held(tac, st, cid, e) \
            and CR.attack_ok(tac, st, c, u, e):   # CAV2: only at CMD4 value >= 1.5 against his free riders near e
        new = {"name": name, "units": [cid], "task": "attack", "target": e["id"], "run": True,
               "on_target_lost": "halt"}
        rec["attack"] = e["id"]
        why = "MC1 cover %s attacks %s" % (uid, e["id"])
    else:
        rec["attack"] = None
        ep = e or {"x": u["x"] + fwd[0] * 100.0, "z": u["z"] + fwd[1] * 100.0}
        to = cover_point(tac, u, ep, fwd, lat)
        new = _move(name, cid, to, _p(ep), _d(_p(c), to) > MC1_RUN_M)
        why = "MC1 cover %s" % uid
    AC.take(tac, groups, cid, new, SRC, why, now)
    tac.notes[cid] = "MC1: covers missile cavalry %s against %s" % (uid, (e or {}).get("id", rec["e"]))
