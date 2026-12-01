"""twai_shooterfoe.py - VIS1c (owner rules 26.11.): a hidden enemy that shoots is a normal foe of the tactician.

Owner rules:
a) A hidden enemy that shoots counts as visible: the tactician treats it like every other visible enemy (its normal
   logic decides whether and how it attacks or defends; no special rule).
b) The game cannot target a hidden unit: an own unit sent at it first walks to the spot it shoots from and attacks
   normally once the shooter is visible.
c) TWAI never uses positions of enemies it has not seen. A ghost (seen before, now out of sight, not shooting) stays at
   its last seen spot but is not a normal target.

What it does (field battles only: the same test that sends Tactician.step down the field path, no siege model):
1. extra(tac, st): the st["units"] entries of the current VIS1 hidden shooters (twai_enemyview: "shooting" True,
   "visible" False, real position, held VIS1_SHOOT_HOLD_S after the last shot). Tactician.foes adds them, so every
   foe taker sees them. Never a ghost, never a ship, never a hidden unit that does not shoot.
2. apply(tac, st, groups), after the last group writer of the field step (after CMD6b settle): every attack group
   whose target is a hidden shooter becomes a move of the same group (same name, same units, same run flag) onto the
   shooter's spot, facing it. Claude's attack directives on a hidden shooter pass the same way. A visible target is
   left alone, so the normal attack goes through once the shooter shows.
3. Chase: a unit sent at a shooter keeps walking to the last seen spot while the shooter is a ghost (it stopped
   shooting), in its own group "VIS1c chase <uid>" (OWNERS row, class task, claims through twai_arbclaim). The chase
   ends when the enemy is visible (normal logic), still shoots but the normal logic sends the unit elsewhere, the
   ghost is dropped by VIS1 (an own unit within VIS1_REVEAL_M did not see it), the unit is within VIS1_REVEAL_M of
   the spot, VIS1C_MAX_S passed since the last attack order on the shooter, the enemy or the unit is gone or routs,
   or another writer took the unit (exit, melee, emergency, directive, task or safety group, an attack on a visible
   enemy, or arbclaim refuses).
Log lines: "VIS1c: A1.x goes for hidden shooter E1.y at (x, z)" once per chase, "VIS1c: chase of E1.y by A1.x ends
(<reason>)", "VIS1c error: ..." once. No import of twai_tactics. Never raises.
"""
import math

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_shooterrisk as RK   # VIS1d: danger checks, danger zones, missile units shoot once visible

VIS1C_ON = True
VIS1C_MAX_S = 60          # a chase on a ghost ends this long after the last attack order on it (owner 26.11.)
VIS1C_FACE_M = 50.0       # the facing point lies this far beyond the spot, seen from the units
SRC = "VIS1c"
PRE = "VIS1c chase "
ATTACK_KEYS = ("target", "attack_from", "on_target_lost", "keep_range_m", "cycle", "pursue", "melee", "hc1")
BUSY_CLS = ("exit", "melee", "emergency", "directive", "task", "safety")


def _now(st):
    try:
        return int(st.get("tick") or 0)
    except (TypeError, ValueError):
        return 0


def _p(u):
    return float(u["x"]), float(u["z"])


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(tac, now):
    m = tac.__dict__.get("_vis1c")
    if m is None or now < m.get("tick", 0):
        m = {"chase": {}, "tick": now, "err": False}
        tac.__dict__["_vis1c"] = m
    m["tick"] = now
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _err(tac, e):
    try:
        m = tac.__dict__.setdefault("_vis1c", {"chase": {}, "tick": 0})
        if not m.get("err"):
            m["err"] = True
            tac.log("VIS1c error: %s: %s" % (type(e).__name__, e))
    except Exception:  # noqa: BLE001
        pass


def field(tac):
    """True on the field path of Tactician.step (no siege model; the same test step uses before its siege returns)."""
    try:
        return not (tac.siege_att() or tac.siege_def())
    except Exception:  # noqa: BLE001
        return True


def on(tac):
    return VIS1C_ON and VI.VIS1_ON and tac is not None and field(tac)


def shooters(tac, st):
    """{id: VIS1 view} of the current hidden shooters (alive, not routing, no ships). Empty when off."""
    if not on(tac) or st is None or st.get("units") is None:
        return {}
    return {e["id"]: e for e in VI.known(tac, st) if e.get("shooting") and e.get("visible") is False
            and not e.get("ghost") and e.get("kind") != "ship" and (e.get("men") or 0) > 0 and not e.get("routing")}


def extra(tac, st):
    """The st["units"] entries of the current hidden shooters, for Tactician.foes. Never raises."""
    try:
        sh = shooters(tac, st)
        sh = {k: e for k, e in sh.items() if RK.zone_at(tac, st, _p(e)) is None}   # VIS1d: a zone spot is no target
        if not sh:
            return []
        return [u for u in st["units"] if u.get("id") in sh and u.get("side") == "E"]
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
        return []


def chased(tac):
    """Enemy ids a live VIS1c chase goes for (SEEK1b: no second hunter on them)."""
    m = (tac.__dict__.get("_vis1c") or {}) if tac is not None else {}
    return {c["foe"] for c in (m.get("chase") or {}).values()}


def targeted(tac, st, groups):
    """Hidden shooters an attack group targets now or a live chase goes for (empty when off)."""
    if not on(tac):
        return set()
    sh = shooters(tac, st)
    out = {g.get("target") for g in groups or () if g.get("task") == "attack" and g.get("target") in sh}
    by = st.get("by_id") or {}
    return out | {f for f in chased(tac) if (by.get(f) or {}).get("visible") is False}


def _face(spot, units):
    ps = [_p(u) for u in units]
    if ps:
        c = (sum(p[0] for p in ps) / len(ps), sum(p[1] for p in ps) / len(ps))
        dx, dz = spot[0] - c[0], spot[1] - c[1]
        n = math.hypot(dx, dz)
        if n > 1.0:
            return [spot[0] + dx / n * VIS1C_FACE_M, spot[1] + dz / n * VIS1C_FACE_M]
    return [spot[0], spot[1] + VIS1C_FACE_M]


def _move(g, spot, units):
    new = {k: v for k, v in g.items() if k not in ATTACK_KEYS}
    new.update({"task": "move", "to": [spot[0], spot[1]], "face": _face(spot, units), "shape": "line",
                "run": bool(g.get("run")), "engage_within_m": None})
    new.pop("positions", None)
    return new


def _busy(tac, st, g, uid, now):
    """Name of the writer that holds uid (the chase must end), or None."""
    if g is None:
        return None if AC.may_take(tac, uid, SRC, now) else "a claim"
    name = str(g.get("name") or "")
    if name.startswith(PRE):
        return None
    if g.get("task") == "withdraw" or AC.cls_of(name)[0] in BUSY_CLS:
        return name or g.get("task")
    if g.get("task") == "attack":
        t = (st.get("by_id") or {}).get(g.get("target") or "")
        if t is not None and t.get("side") == "E" and (t.get("men") or 0) > 0 and t.get("visible") is not False:
            return name or "attack"
    if not AC.may_take(tac, uid, SRC, now):
        return name or "a claim"
    return None


def apply(tac, st, groups):
    """Hook at the end of the field step (after the last group writer). Changes groups in place. Never raises."""
    if not VIS1C_ON or st is None or groups is None or tac is None:
        return groups
    try:
        _apply(tac, st, groups)
    except Exception as e:  # noqa: BLE001
        _err(tac, e)
    return groups


def _end(tac, m, uid, c, why):
    m["chase"].pop(uid, None)
    _log(tac, "VIS1c: chase of %s by %s ends (%s)" % (c["foe"], uid, why))
    try:
        cl = AC.claim_of(tac, uid)
        if cl is not None and cl.get("src") == SRC:
            AC.release(tac, uid)
    except Exception:  # noqa: BLE001
        pass


def _apply(tac, st, groups):
    now = _now(st)
    m = _mem(tac, now)
    chase = m["chase"]
    if not on(tac):
        for uid, c in list(chase.items()):
            _end(tac, m, uid, c, "VIS1c or VIS1 off, or siege")
        return
    by = st.get("by_id") or {}
    sh = shooters(tac, st)
    gh = {e["id"]: e for e in VI.ghosts(tac, st)}
    sent = set()
    for i, g in enumerate(list(groups)):
        if g.get("task") != "attack" or g.get("target") not in sh:
            continue
        e = sh[g["target"]]
        spot = _p(e)
        if RK.zone_at(tac, st, spot) is not None:
            groups[i] = dict(g, on_target_lost="halt")   # VIS1d: a danger zone: no walk, the group holds
            continue
        us = [by[x] for x in g.get("units") or () if x in by]
        groups[i] = _move(g, spot, us)
        for uid in g.get("units") or ():
            c = chase.get(uid)
            if c is None or c["foe"] != e["id"]:
                if c is not None:
                    _end(tac, m, uid, c, "new target %s" % e["id"])
                c = chase[uid] = {"foe": e["id"], "t0": now}
                _log(tac, "VIS1c: %s goes for hidden shooter %s at (%d, %d)" % (uid, e["id"], round(spot[0]),
                                                                                round(spot[1])))
            c.update(last=now, spot=spot, run=bool(g.get("run")))
            sent.add(uid)
    gm = {}
    for g in groups:
        for uid in g.get("units") or ():
            gm.setdefault(uid, g)
    for uid, c in sorted(chase.items()):
        if uid in sent:
            continue
        u, e, fid = by.get(uid), by.get(c["foe"]), c["foe"]
        why = None
        if u is None or (u.get("men") or 0) <= 0 or u.get("routing"):
            why = "unit gone or routing"
        elif e is None or (e.get("men") or 0) <= 0 or e.get("routing"):
            why = "%s gone or routing" % fid
        elif e.get("visible") is not False:
            why = "%s visible, the normal logic takes over" % fid
        elif fid in sh:
            why = "%s still shoots, the normal logic sends the unit elsewhere" % fid
        elif fid not in gh:
            why = "%s not at its last seen spot, VIS1 dropped it" % fid
        else:
            spot = _p(gh[fid])
            c["spot"] = spot
            dd = _d(_p(u), spot)
            if dd <= VI.VIS1_REVEAL_M:
                why = "at the spot (%d m), %s not seen" % (round(dd), fid)
            elif now - c["last"] > VIS1C_MAX_S:
                why = "time limit %d s" % VIS1C_MAX_S
            else:
                why = _busy(tac, st, gm.get(uid), uid, now)
                why = "taken by %s" % why if why else None
                if why is None:
                    g = {"name": PRE + uid, "units": [], "task": "move", "to": [spot[0], spot[1]],
                         "face": _face(spot, [u]), "shape": "line", "run": c.get("run", False),
                         "engage_within_m": None}
                    AC.take(tac, groups, uid, g, SRC, "walks to the last seen spot of %s" % fid, now)
                    continue
        _end(tac, m, uid, c, why)
    RK.after(tac, st, groups, chase, lambda uid, why: _end(tac, m, uid, chase[uid], why))   # VIS1d
