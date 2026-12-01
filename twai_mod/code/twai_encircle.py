"""twai_encircle.py - RL2 (23.11., game test 20261123_014110): relief for an encircled phalanx.

Why: the pikes A1.2, A1.3 and A1.6 were hit in the front and in the rear and died. NR1d (owner 13.11.) holds a phalanx
in melee, so only other units can help. H2b's flank fill picked the fresh line 1 unit A1.8 26 times and LC1 sent it
back every time (51 to 54 m, line 1 only within 40 m); SW1 parked it for cavalry; H4 had no reliever free.

Rule (switch RL2_ON, runs inside twai_front2b.after before H2b's flank fill, so H2b's groups, claims and H2's suicide
check are used):
1. Encircled: an own phalanx or block unit (PKW1/PHX1 block member, or a unit with a phalanx key as NR1d detects it) in
   melee (H2's melee set, NR1 rule) with an enemy in contact outside its front (twai_front2b._facing, H2B_FLANK_DEG) for
   RL2_REAR_S or more. That enemy is the encircler (side "rear" by twai_front2b._behind, else "flank"). A unit without a
   bearing is never encircled.
2. Covered: an own unit in contact that faces the encircler, or an attacker on its way that the gates below let pass.
3. Reliever: free units only (not in contact or melee, not routing, no block member or phalanx, no general, no unit
   another module holds). Order: foot of line 2, reserve and support (IDLE_GROUPS moves and halts), then shock and
   melee riders not bound in a rider fight (contact, or an attack on an enemy rider within FL1_BOUND_M; they come from
   the rear: attack_from "rear", the encircler is bound, so FL1 allows it), then line 1 foot only while LH1's line is
   not closed. Nearest first within RL2_REACH_M; the reliever of the last tick stays first while it is valid.
   The executor routes the attack round enemies (PA1).
4. Gates, tried lazily on the sorted list (only the unit actually tried is logged): the ARB1 claim, H2's suicide odds,
   for line 1 LH1 (closed line: no reliever, read from tac._lh1 of the last pass, missing or stale = not closed), LC2
   may_side and LC1's verdict on the very group. A refused unit is skipped for RL2_SKIP_S against this encircler, the
   next candidate is taken. A pick that a late pass undid (LC1, LH1, SW1, CS1, CH1 ...: tac.last_groups shows no
   attack on the encircler next tick) is skipped the same way. The same skip memory and line 1 gates also guard H2b's
   flank fill (fill_ok, picked), so H2b no longer picks a refused unit again and again.
5. The phalanx itself is never moved (NR1d stays): it is never a candidate.
Logs: "RL2: A1.2 encircled by E1.7 (rear) for 3 s: A1.7 attacks it", "RL2: A1.8 refused by LC1, next candidate".
Switch off: fill_ok is True, relieve and picked return at once, no memory is made (byte-identical groups).
No import of twai_tactics or twai_front2 at load (twai_front2b imports this module).
"""
import sys

RL2_ON = True              # RL2 (23.11.): relief for an encircled phalanx
RL2_REAR_S = 3             # guessed: flank or rear contact this long makes the phalanx encircled
RL2_SKIP_S = 10            # guessed: a refused reliever is not tried again for this encircler this long
RL2_REACH_M = 150.0        # guessed: a reliever at most this far from the encircler
RL2_SAY_S = 30             # the same encircled / refused line again after this long at the earliest
RIDER_ROLES = ("shock_cav", "melee_cav")   # riders that relieve (they hit the rear of the encircler)
NAME = "H2b relieve %s"


def _m(name):
    return sys.modules.get(name) or __import__(name)


def _mem(tac, now):
    m = tac.__dict__.get("_rl2")
    if m is None or (m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_rl2"] = {"tick": None, "since": {}, "skip": {}, "pick": {}, "last": {}, "said": {}}
    m["tick"] = now
    return m


def _say(tac, m, key, now, text):
    t = m["said"].get(key)
    if t is None or not 0 <= now - t < RL2_SAY_S:
        m["said"][key] = now
        tac.log(text)


def _block(c):
    b = c.__dict__.get("rl2_block")
    if b is None:
        try:
            b = set(_m("twai_pikewall").block_ids(c.tac, c.st))
        except Exception:  # noqa
            b = set()
        c.rl2_block = b
    return b


def phalanx(c, u):
    """A PKW1/PHX1 block member or a unit with a phalanx key (NR1d's test)."""
    return u["id"] in _block(c) or bool(_m("twai_noretreat").phalanx(c.tac, u))


def _outside(c, u, e):
    """(True, side) when e touches u outside its front cone; u without a bearing: (False, None)."""
    F2B = _m("twai_front2b")
    if u.get("bearing") is None or F2B._facing(u, e):
        return False, None
    return True, "rear" if F2B._behind(c, e, u) else "flank"


def encircled(c, m):
    """[(phalanx, encircler, side, seconds)] for this tick; keeps the first-seen time of each pair."""
    now, out, seen = c.now, [], set()
    for u in c.own:
        if u["id"] not in c.melee or u.get("routing") or not phalanx(c, u):
            continue
        for e in c.touch.get(u["id"]) or ():
            hit, side = _outside(c, u, e)
            if not hit:
                continue
            k = (u["id"], e["id"])
            seen.add(k)
            t0 = m["since"].setdefault(k, now)
            if now - t0 >= RL2_REAR_S:
                out.append((u, e, side, now - t0))
    for k in [k for k in m["since"] if k not in seen]:
        m["since"].pop(k)
    return sorted(out, key=lambda t: (t[1]["id"], t[0]["id"]))


def _lh1_closed(c):
    """LH1's verdict of its last pass (it runs after H2 in the same step): True while the line is closed. Missing,
    switched off or stale memory: False (line 1 allowed)."""
    try:
        LH = _m("twai_lineintact")
        mm = c.tac.__dict__.get("_lh1")
        if not LH.LH1_ON or not mm or mm.get("tick") is None:
            return False
        fresh = _m("twai_pikewall").fresh_ticks(c.tac)
        return bool(mm.get("closed")) and 0 <= c.now - mm["tick"] <= fresh
    except Exception:  # noqa
        return False


def _gate(c, u, e, g, lh1=True, arb=True):
    """None when u may take group g on e, else the refusing gate (ARB1, H2, LH1, LC2, LC1). arb False: no claim test
    (an attacker already on its way comes whoever owns it)."""
    F2 = _m("twai_front2")
    if arb and not F2.arb_ok(c, u["id"], "H2b", _m("twai_front2b").H2B_ARB_ON):
        return "ARB1"
    if F2._odds(c, u, e)[0]:
        return "H2"
    if c.tac.roles.get(u["id"]) != "line1":
        return None
    if lh1 and _lh1_closed(c):
        return "LH1"
    LK = _m("twai_linekeep")
    if LK.LC1_ON and LK.LC2_ON and not LK.may_side(c.tac, c.st, u, e):
        return "LC2"
    if LK.LC1_ON and not LK.group_ok(c.tac, c.st, u, g):
        return "LC1"
    return None


def _skipped(m, uid, eid, now):
    t = m["skip"].get((uid, eid))
    return t is not None and 0 <= now - t < RL2_SKIP_S


def _refuse(c, m, uid, eid, gate):
    m["skip"][(uid, eid)] = c.now
    _say(c.tac, m, ("no", uid, eid, gate), c.now, "RL2: %s refused by %s, next candidate" % (uid, gate))


def _late(c, m):
    """A pick of an earlier tick that the late passes undid (no attack on the encircler in tac.last_groups)."""
    pick, m["pick"] = m["pick"], {}
    last = getattr(c.tac, "last_groups", None)
    if not pick or not last or c.tac.__dict__.get("h2b_broken") or c.tac.__dict__.get("h2_broken"):
        return
    gof = _m("twai_linekeep").group_of(last)
    for uid, (eid, t0) in sorted(pick.items()):
        if t0 >= c.now or eid not in c.foes:
            continue
        g = gof.get(uid)
        if g is not None and g.get("task") == "attack" and g.get("target") == eid:
            continue
        note = str((c.tac.notes or {}).get(uid) or "")
        gate = note.split(":")[0] if ":" in note and not note.startswith(("RL2", "H2b")) else None
        if not gate:
            name = str((g or {}).get("name") or "a late pass")
            gate = name.rsplit(" ", 1)[0] if name.endswith(uid) else name
        _refuse(c, m, uid, eid, gate)


def _free(c, u):
    uid = u["id"]
    return not (u.get("routing") or uid in c.melee or c.touch.get(uid) or uid in c.skip or c.tac.is_general(u)
                or phalanx(c, u) or _m("twai_front2b").busy(c, u) or not c.tac.alive(u))


def _rider_bound(c, u, g):
    """A rider in a rider fight: its attack target is an enemy rider within FL1_BOUND_M."""
    if g.get("task") != "attack":
        return False
    t = c.foes.get(g.get("target"))
    if t is None:
        return False
    LK, FL, F2 = _m("twai_linekeep"), _m("twai_flankrule"), _m("twai_front2")
    return LK.mounted(c.tac, t) and F2._d(F2._p(u), F2._p(t)) <= FL.FL1_BOUND_M


def candidates(c, e, taken):
    """[(tier, distance, uid, unit, group index)] sorted: 0 foot (not line 1), 1 riders, 2 line 1 foot."""
    F2, F2B = _m("twai_front2"), _m("twai_front2b")
    no = F2.KEEP_PREFIX + F2.CLAUDE + F2B.NO_TOUCH
    out = []
    for i, g in enumerate(c.groups):
        name = str(g.get("name") or "")
        if name.startswith(no):
            continue
        idle = name in F2.IDLE_GROUPS and g.get("task") in ("move", "halt")
        for uid in g.get("units") or ():
            u = c.st["by_id"].get(uid)
            if u is None or uid in taken or not _free(c, u):
                continue
            role, r = c.role(u), c.tac.roles.get(uid)
            if role in F2.FOOT_ROLES and idle:
                tier = 2 if r == "line1" else 0
            elif role in RIDER_ROLES and not _rider_bound(c, u, g):
                tier = 1
            else:
                continue
            d = F2._d(F2._p(u), F2._p(e))
            if d <= RL2_REACH_M:
                out.append((tier, d, uid, u, i))
    return sorted(out, key=lambda t: t[:3])


def _group(c, u, e, tier):
    F2 = _m("twai_front2")
    g = dict(F2._grp(u["id"], e, "attack"), name=NAME % u["id"])
    if tier == 1:
        g["attack_from"] = "rear"
    return g


def _covered(c, m, e, vics):
    """Someone faces the encircler in contact, or an attacker on its way passes the gates."""
    F2B = _m("twai_front2b")
    if any(F2B._facing(a, e) for a in c.near_own.get(e["id"]) or () if a["id"] not in vics):
        return True
    by = c.st["by_id"]
    for g in c.groups:
        if g.get("task") != "attack" or g.get("target") != e["id"]:
            continue
        for uid in g.get("units") or ():
            u = by.get(uid)
            if (u is not None and uid not in vics and uid not in c.melee and not _skipped(m, uid, e["id"], c.now)
                    and _gate(c, u, e, g, arb=False) is None):
                return True
    return False


def relieve(c, mem=None):
    """Hook in twai_front2b.after before the flank fill: one reliever per encircler. Never raises."""
    if not RL2_ON:
        return
    try:
        _relieve(c)
    except Exception as x:  # noqa
        if not c.tac.__dict__.get("rl2_broken"):
            c.tac.rl2_broken = True
            c.tac.log("RL2: error (%s: %s), no relief this tick" % (type(x).__name__, x))


def _relieve(c):
    F2 = _m("twai_front2")
    m = _mem(c.tac, c.now)
    _late(c, m)
    cases = encircled(c, m)
    if not cases:
        m["last"] = {}
        return
    vics = {}
    for p, e, side, secs in cases:
        vics.setdefault(e["id"], set()).add(p["id"])
    taken, last, done = set(), m["last"], set()
    m["last"] = {}
    for p, e, side, secs in cases:
        eid = e["id"]
        if eid in done or eid not in c.foes:
            continue
        done.add(eid)
        if _covered(c, m, e, vics[eid]):
            continue
        cand = sorted(candidates(c, e, taken), key=lambda t: (t[2] != last.get(eid),) + t[:3])
        for tier, d, uid, u, i in cand:
            if tier == 2 and _lh1_closed(c):
                continue   # LH1: no line 1 reliever while the line is closed (not a refusal of the unit)
            if _skipped(m, uid, eid, c.now):
                continue
            g = _group(c, u, e, tier)
            gate = _gate(c, u, e, g, lh1=False)
            if gate:
                _refuse(c, m, uid, eid, gate)
                continue
            F2._take(c, u, i, g)
            c.add(eid, c.side(e, F2._p(u)), uid)
            taken.add(uid)
            m["pick"][uid] = (eid, c.now)
            m["last"][eid] = uid
            c.tac.notes[uid] = "RL2: into %s, which hits %s in the %s" % (eid, p["id"], side)
            _say(c.tac, m, ("rl2", p["id"], eid, uid), c.now, "RL2: %s encircled by %s (%s) for %d s: %s attacks it"
                 % (p["id"], eid, side, secs, uid))
            break


def _encircler(c, e):
    """e touches an own phalanx or block unit in melee outside its front (no time limit)."""
    for a in c.near_own.get(e["id"]) or ():
        if a["id"] in c.melee and phalanx(c, a) and _outside(c, a, e)[0]:
            return True
    return False


def fill_ok(c, u, e, g=None):
    """Hook in twai_front2b._flank_fill's lazy pick: False when u is skipped for e or a gate refuses it (logged, then
    skipped RL2_SKIP_S). For line 1, LH1 refuses only against an encircler of a phalanx. Switch off: True."""
    if not RL2_ON:
        return True
    try:
        m = _mem(c.tac, c.now)
        if _skipped(m, u["id"], e["id"], c.now):
            return False
        if c.tac.roles.get(u["id"]) != "line1":
            return True
        F2 = _m("twai_front2")
        g = g or dict(F2._grp(u["id"], e, "attack"), name="H2b flank %s" % u["id"])
        LK = _m("twai_linekeep")
        gate = "LH1" if _lh1_closed(c) and _encircler(c, e) else None
        if gate is None and LK.LC1_ON and LK.LC2_ON and not LK.may_side(c.tac, c.st, u, e):
            gate = "LC2"
        if gate is None and LK.LC1_ON and not LK.group_ok(c.tac, c.st, u, g):
            gate = "LC1"
        if gate:
            _refuse(c, m, u["id"], e["id"], gate)
            return False
        return True
    except Exception:  # noqa
        return True


def picked(c, uid, eid):
    """Hook after H2b's flank fill pick: remembered, so a late pass that undoes it skips the unit next tick."""
    if not RL2_ON:
        return
    try:
        _mem(c.tac, c.now)["pick"][uid] = (eid, c.now)
    except Exception:  # noqa
        pass
