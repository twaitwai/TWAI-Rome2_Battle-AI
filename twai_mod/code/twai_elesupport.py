"""twai_elesupport.py - EL5: elephants get block support at the end of the battle (owner 24.11., Plan_FC package 3,
planned as "EL4"; the ID EL4 is twai_elchain.py). Switch EL5_ON; hooks in twai_elescort.py (bound_by, find,
_lost_why), twai_pikewall._sort and twai_lineintact._unit.

Why: game test 20261124_155201 battle 4, 16:58 to 16:59. A1.9 charged E1.5 (bound by block member A1.2), met the free
E1.4 on the way (EL2 bump) and fought it. EL3 found no backup: the only own foot left were the PHX1/PKW1 block (pike
A1.2, hoplites A1.3 and A1.6) and LH1 line holders, which EL3 never takes. "EL3: A1.9 in melee with E1.4 without
backup: leaves in 10 s", "EL3: A1.9 leaves E1.4: no backup for 10 s" (16:58:54 and 16:59:25), while A1.2 (57 m) and
A1.3 (67 m from E1.4) stood idle on their slots.

Holders: own living foot melee units (EL3 FOOT_ROLES, no rider, not the general, no elephant, not routing, not in
EL3's busy set) that EL3 never takes: PHX1/PKW1 block members (twai_flankrule.block), line 1 units while LH1 is on,
units under a Claude hold directive. Only for an enemy foot target (no rider, no elephant, not routing), only when
EL3 itself found nothing. Front cone: EL5_CONE_DEG either side of the unit's facing (no bearing: the army's forward
axis).
(a) front (hook in EL3 bound_by): a free target (no own unit but the elephant touches it) within EL5_BLOCK_M in the
    front cone of a holder that is not in melee itself counts as bound by that holder: no separate backup and no
    lost-backup exit while it stays there. Not while EL3's own search has a free backup (EL3 goes first).
(b) send (hook at the end of EL3 find): else the nearest idle holder within EL5_REACH_M of the target is the backup
    (EL3's group "EL3 backup <id>", no time check). Idle: not in contact, no other enemy within EL5_BLOCK_M in its
    front cone. A unit under a Claude hold is freed only while the elephant is in melee with the target: the
    directive is dropped (logged) and the unit is the backup from the next tick. One EL5 backup per elephant, kept
    until the target routs or EL5_KEEP_S (hook in EL3 _lost_why), then that elephant and target get no other one.
keeps (hooks in twai_pikewall._sort and twai_lineintact._unit): the wall and LH1 leave the EL5 backup in its group.
Logs "EL5: E1.4 counts as backed by A1.3 (38 m in front)", "EL5: A1.6 leaves the block as backup of A1.9 on E1.4
(92 m, at most 30 s)", "EL5: Claude's hold for A1.8 ends: backup of A1.9 on E1.4 (70 m)", "EL5: A1.6 back to its
place (30 s on E1.4)". State tac._el5. Never raises: an error logs once and EL3 runs as without EL5.
"""
import math

import twai_elephant as EL
import twai_elescort as E3
import twai_flankrule as FL

EL5_ON = True             # EL5 switch (owner 24.11.: new switches on); False = EL3 exactly as before
EL5_BLOCK_M = 60.0        # owner plan 24.11.: a target this close in front of a holder counts as backed (a), and a
                          # holder with another enemy this close in its front cone is not idle (b)
EL5_REACH_M = 120.0       # owner plan 24.11.: an idle holder this close to the target may be sent as backup (b)
EL5_KEEP_S = 30           # owner plan 24.11.: one EL5 backup is kept at most this long (or until the target routs)
EL5_CONE_DEG = 60.0       # guessed: the front cone, this many degrees either side of the facing
EL5_SAY_S = 15            # the same "counts as backed" line again after this long at the earliest


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _es():
    import twai_elshock as ES   # lazy: twai_elshock imports twai_elescort
    return ES


def _mem(tac):
    return tac.__dict__.setdefault("_el5", {"jobs": {}, "done": {}, "said": {}, "broken": False})


def _broken(tac, ex):
    mem = _mem(tac)
    if not mem["broken"]:
        mem["broken"] = True
        try:
            tac.log("EL5 error: %s: %s (EL3 without block support this time)" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass


def _foot_target(tac, t):
    return t is not None and not t.get("routing") and not _es().is_cav(tac, t) and not EL.is_elephant(tac, t)


def _melee_foot(tac, a, u):
    return a["id"] != u["id"] and (a.get("men") or 0) > 0 and not a.get("routing") and not tac.is_general(a) \
        and not EL.is_elephant(tac, a) and tac.eff_role(a) in E3.FOOT_ROLES and a.get("kind") != "cav"


def _held(tac, aid):
    d = (getattr(tac, "directives", None) or {}).get(aid)
    return bool(d) and (d[0] or {}).get("action") == "hold"


def _kind(tac, aid, block):
    """Why EL3 never takes this unit: "block", "held" (Claude hold), "line" (LH1 line 1), else None."""
    if aid in block:
        return "block"
    if _held(tac, aid):
        return "held"
    import twai_lineintact as LH
    return "line" if LH.LH1_ON and (tac.roles or {}).get(aid) == "line1" else None


def _in_front(tac, a, p, m):
    """True when p is within m of a and inside a's front cone."""
    dx, dz = p["x"] - a["x"], p["z"] - a["z"]
    d = math.hypot(dx, dz)
    if d > m:
        return False
    if d < 1e-6:
        return True
    f = EL._facing(a.get("bearing"))
    if f is None:
        import twai_linekeep as LK
        f = LK.axes(tac)[0]
    return (dx * f[0] + dz * f[1]) / d >= math.cos(math.radians(EL5_CONE_DEG))


def _contact(a, foes, reach):
    return any(EL.touching(a, e, reach) for e in foes)


def _plain(tac, st, u, t, own, foes, used, reach, busy, block):
    """True when EL3's own search (twai_elescort.find without EL5) has a free backup for t: (a) waits behind it."""
    late = E3._eta(tac, u, t) + E3.EL3_LATE_S
    return any(_d(a, t) <= E3.EL3_REACH_M and E3._eta(tac, a, t) <= late
               and E3.suited(tac, st, a, t, u, foes, used, reach, busy, block) for a in own)


def front(tac, st, u, t, own, foes, reach, used=None):
    """(a) Hook in twai_elescort.bound_by: the holders free t stands in front of (EL5_BLOCK_M), else [] (also when
    EL3 has a free backup of its own)."""
    if not EL5_ON or st is None:
        return []
    try:
        if not _foot_target(tac, t) or any(a["id"] != u["id"] and EL.touching(a, t, reach) for a in own):
            return []
        busy, block = _es()._busy(tac, st), FL.block(tac, st)
        foes = tac.foes(st) if foes is None else foes
        out = sorted((a for a in own if _melee_foot(tac, a, u) and a["id"] not in busy
                      and _kind(tac, a["id"], block) and _in_front(tac, a, t, EL5_BLOCK_M)
                      and not _contact(a, foes, reach)), key=lambda a: (_d(a, t), a["id"]))[:1]   # the nearest
        if out and _plain(tac, st, u, t, own, foes, set() if used is None else used, reach, busy, block):
            return []                  # EL3 has a free backup of its own: it goes first
        if out:
            said, key, now = _mem(tac)["said"], ("front", u["id"], t["id"]), st["tick"]
            if now - said.get(key, -1e9) >= EL5_SAY_S:
                said[key] = now
                tac.log("EL5: %s counts as backed by %s (%d m in front)" % (t["id"], out[0]["id"], _d(out[0], t)))
        return out
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return []


def _taken(mem, uid, aid, now):
    return any(e != uid and j["b"] == aid and now - j["since"] <= EL5_KEEP_S for e, j in mem["jobs"].items())


def _end(tac, mem, uid, j, now, why):
    mem["jobs"].pop(uid, None)
    mem["done"][(uid, j["t"])] = (now, j["b"], "lost" if why == "lost" else "time")
    tac.log("EL5: %s back to its place (%s on %s)" % (j["b"], why, j["t"]))


def find(tac, st, u, t, own, foes, used, reach, skip=(), dry=False):
    """(b) Hook at the end of twai_elescort.find (EL3 found nothing): (unit, distance) of the EL5 backup or (None, None).
    dry (EL3b check in twai_elescort.held): the same answer without a job, a log or an ended hold."""
    if not EL5_ON:
        return None, None
    try:
        return _find(tac, st, u, t, own, foes, used, reach, skip, dry)
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return None, None


def _find(tac, st, u, t, own, foes, used, reach, skip, dry=False):
    mem, uid, now = _mem(tac), u["id"], st["tick"]
    if not _foot_target(tac, t):
        return None, None
    j = mem["jobs"].get(uid)
    if j is not None and j["t"] == t["id"]:
        a = st["by_id"].get(j["b"])
        if now - j["since"] > EL5_KEEP_S:
            if not dry:
                _end(tac, mem, uid, j, now, "%d s" % EL5_KEEP_S)
        elif a is None or a["id"] in skip or a["id"] in used or a.get("routing") or (a.get("men") or 0) <= 0 \
                or a["id"] in _es()._busy(tac, st) or E3._fights_other(a, t, foes, reach):
            if not dry:
                _end(tac, mem, uid, j, now, "lost")
        else:
            return a, _d(a, t)
        return None, None
    if (uid, t["id"]) in mem["done"]:
        return None, None
    busy, block = _es()._busy(tac, st), FL.block(tac, st)
    best = None
    for a in own:
        aid = a["id"]
        if aid in skip or aid in busy or not _melee_foot(tac, a, u) or _taken(mem, uid, aid, now):
            continue
        kind = _kind(tac, aid, block)
        if kind is None or (aid in used and kind != "held") or _d(a, t) > EL5_REACH_M or _contact(a, foes, reach) \
                or any(e["id"] != t["id"] and not e.get("routing") and _in_front(tac, a, e, EL5_BLOCK_M) for e in foes):
            continue
        if kind == "held" and not EL.touching(u, t, reach):
            continue                   # a Claude hold ends only for an elephant already in melee with t
        if best is None or (kind == "held", _d(a, t), aid) < best[0]:
            best = ((kind == "held", _d(a, t), aid), a, kind)   # a free block or line unit before a Claude hold
    if best is None:
        return None, None
    (_h, d, aid), a, kind = best
    if dry:
        return a, d                    # EL3b: a backup would come (a Claude hold too: it ends at the real call)
    mem["jobs"][uid] = {"b": aid, "t": t["id"], "since": now}
    if kind == "held":
        tac.directives.pop(aid, None)  # its Claude group stands this tick: the backup from the next tick
        tac.log("EL5: Claude's hold for %s ends: backup of %s on %s (%d m)" % (aid, uid, t["id"], d))
        return None, None
    tac.log("EL5: %s leaves the %s as backup of %s on %s (%d m, at most %d s)" % (
        aid, "block" if kind == "block" else "line", uid, t["id"], d, EL5_KEEP_S))
    return a, d


def lost(tac, st, u, b, t, reach):
    """Hook at the end of twai_elescort._lost_why: "EL5 30 s over" when b's EL5 job has run out (b not in melee with
    t), else None."""
    if not EL5_ON or b is None:
        return None
    try:
        mem, now, uid = _mem(tac), st["tick"], u["id"]
        if t is None or EL.touching(b, t, reach):   # in melee with the target: the wall leaves it there anyway
            return None
        j = mem["jobs"].get(uid)
        if j is not None and j["b"] == b["id"] and j["t"] == t["id"] and now - j["since"] > EL5_KEEP_S:
            _end(tac, mem, uid, j, now, "%d s" % EL5_KEEP_S)
        done = mem["done"].get((uid, t["id"]))   # stays lost: EL3 keeps no block unit beyond the time
        return "EL5 %d s over" % EL5_KEEP_S if done and done[1] == b["id"] and done[2] == "time" else None
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return None


def keeps(tac, st, u, g):
    """Hooks in twai_pikewall._sort and twai_lineintact._unit: True while u is a live EL5 backup in its EL3 group."""
    if not EL5_ON or not g:
        return False
    try:
        uid, now = u["id"], st.get("tick") or 0
        if str(g.get("name") or "") != E3.NAME % uid:
            return False
        return any(j["b"] == uid and now - j["since"] <= EL5_KEEP_S for j in _mem(tac)["jobs"].values())
    except Exception:  # noqa
        return False
