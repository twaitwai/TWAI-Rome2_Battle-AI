"""twai_elchain.py - EL4: elephants chain from melee to melee (owner 23.11., switch EL4_ON; hooks in twai_elshock.py
and twai_noretreat.py).

Owner (owner 23.11., DeI, after game test 20261123_014110): elephants stay in the melee until the melee unit that
acts as backup enters right after them, then they attack the next target instead of waiting, to cause chaos there
too. If a unit the elephants attack is already in melee, they attack it too, stay in 10 s, then attack the next unit,
and so on, and back again. They do not attack free units that would not be attacked in melee soon.

Rules here (hook in twai_elshock.one, in melee after the EL2 break exit, so "leave near break" comes first):
1. T free at the hit (no own melee unit in contact with it at the first contact tick): the elephant stays until an
   own melee unit (json role melee, spear or pike foot, shock or melee rider; not the general, elephants, missile
   roles, routing) is in contact with T (EL2 contact measure twai_elephant.touching) for EL4_CONFIRM_S.
2. T bound at the hit: the elephant stays EL4_BOUND_S, then moves on. Rule 1 does not apply to a bound T.
3. Next target: enemy foot (no cavalry, chariots or elephants, pikes only from outside their front: EL2 allowed)
   within EL2_REACH_M, not routing. First foot bound in melee with own melee units, else foot an own melee unit
   within EL4_SOON_M is approaching (tac.approaching). Never a free enemy nobody engages soon. Among them: not hit by
   this elephant in the last EL4_REHIT_S first, then the nearest. With EL3 on, EL3 must find a backup for a free
   one; for a bound one the own units in contact are the backup, whatever they are (fix 23.11., EL3 bound_by).
4. No next target: it stays in T (EL2 behaviour) and checks again every tick; T itself is the last "back again".
5. Switch-over: EL2 chase clock restarts on the new target; T is barred for EL2's pick and its bump rule for
   EL4_BACK_S; NR1 skips the elephant for EL4_FREE_S (nr_free), so the order is not turned back into an attack on T.
State tac._el4. Never raises: an error logs once and EL2 runs unchanged.
"""
import math

import twai_elephant as EL
import twai_elescort as E3
import twai_gamespeed as SPD

EL4_ON = True              # EL4 switch (owner 23.11.); False = EL2/EL3 exactly as before
EL4_BOUND_S = 10           # owner value: stay this long in a target that was already in melee with own units
EL4_CONFIRM_S = 2          # guessed: the backup is in contact this long before the elephant leaves
EL4_REHIT_S = 20           # guessed: a target hit by this elephant this recently comes after the others
EL4_SOON_M = 40.0          # guessed: an own melee unit this close and approaching will fight the target soon
EL4_BACK_S = 10            # guessed: the target just left is barred this long (no bounce back while still close)
EL4_FREE_S = 10            # guessed: NR1 lets the switching elephant go for this long


def _d(a, b):
    return math.hypot(a["x"] - b["x"], a["z"] - b["z"])


def _es():
    import twai_elshock as ES   # lazy: twai_elshock imports this module
    return ES


def _mem(tac):
    return tac.__dict__.setdefault("_el4", {"jobs": {}, "hits": {}, "free": {}, "left": {}, "broken": False})


def _broken(tac, ex):
    mem = _mem(tac)
    if not mem["broken"]:
        mem["broken"] = True
        try:
            tac.log("EL4 error: %s: %s (EL2 stays in the melee this time)" % (type(ex).__name__, ex))
        except Exception:  # noqa
            pass


def melee_mate(tac, a, u):
    """True when own unit a counts as melee backup of elephant u (json role via eff_role)."""
    if a["id"] == u["id"] or a.get("routing") or a.get("men", 0) <= 0 or tac.is_general(a) or EL.is_elephant(tac, a):
        return False
    return tac.eff_role(a) in E3.FOOT_ROLES + E3.RIDER_ROLES   # EL3's melee roles (read at call time: import cycle)


def in_contact(tac, e, u, own, reach):
    """Own melee units (not u) in contact with enemy e."""
    return [a for a in own if melee_mate(tac, a, u) and EL.touching(a, e, reach)]


def nr_free(tac, now):
    """NR1 hook: elephants that just switched to the next target (EL4_FREE_S), empty with EL4_ON False."""
    if not EL4_ON:
        return set()
    try:
        return {uid for uid, until in _mem(tac)["free"].items() if until >= now}
    except Exception:  # noqa
        return set()


def left(tac, uid, eid, now):
    """True when elephant uid left enemy eid by EL4 within EL4_BACK_S (EL2 bump rule skips it)."""
    return _mem(tac)["left"].get((uid, eid), -1e9) >= now


def choose(tac, st, u, t, foes, own, reach, used, r):
    """(enemy, why) of the next target or (None, "")."""
    ES, now, uid = _es(), st["tick"], u["id"]
    hits = _mem(tac)["hits"].get(uid, {})
    mates = [a for a in own if melee_mate(tac, a, u)]
    cands = []
    for e in foes:
        if e["id"] == t["id"] or e.get("routing") or e.get("visible") is False or not tac.alive(e) \
                or ES.is_cav(tac, e) or EL.is_elephant(tac, e) or r["bar"].get(e["id"], -1) > now:
            continue
        d = _d(u, e)
        if d > ES.EL2_REACH_M or not ES.allowed(tac, u, e, own, reach)[0]:
            continue
        bound = [a for a in mates if EL.touching(a, e, reach)]
        if bound:
            tier, why = 0, "fights %s" % bound[0]["id"]
        else:
            soon = [a for a in mates if _d(a, e) <= EL4_SOON_M and tac.approaching(a, e)]
            if not soon:
                continue                       # a free enemy nobody engages soon: never
            tier, why = 1, "%s about to fight it" % min(soon, key=lambda a: _d(a, e))["id"]
        recent = 1 if now - hits.get(e["id"], -1e9) < EL4_REHIT_S else 0
        cands.append(((tier, recent, d, e["id"]), e, "%s, %d m%s" % (why, d, ", hit before" if recent else "")))
    for _k, e, why in sorted(cands, key=lambda c: c[0]):
        if E3.EL3_ON and _k[0] > 0 and E3.find(tac, st, u, e, own, foes, used, reach)[0] is None:
            continue                           # free: EL3 would make it wait, no switch (bound: units in contact
                                               # are the backup, fix 23.11.)
        return e, why
    return None, ""


def step(el, tac, st, u, t, foes, own, reach, used, r, m):
    """Hook in twai_elshock.one (u in melee with t, not about to break): None = stays (EL2), else its groups."""
    try:
        return _step(el, tac, st, u, t, foes, own, reach, used, r, m)
    except Exception as ex:  # noqa
        _broken(tac, ex)
        return None


def _step(el, tac, st, u, t, foes, own, reach, used, r, m):
    ES, mem, uid, tid, now = _es(), _mem(tac), u["id"], t["id"], st["tick"]
    j = mem["jobs"].get(uid)
    if j is None or j["t"] != tid or now - j["seen"] > SPD.window(tac, ES.EL2_GONE_S):
        bound = in_contact(tac, t, u, own, reach)
        j = mem["jobs"][uid] = {"t": tid, "hit": now, "bound": bool(bound), "b": None, "b_since": None, "seen": now}
    j["seen"] = now
    mem["hits"].setdefault(uid, {})[tid] = now
    if j["bound"]:
        if now - j["hit"] < EL4_BOUND_S:
            return None
        text = "EL4: %s in bound %s %d s" % (uid, tid, EL4_BOUND_S)
    else:
        mates = in_contact(tac, t, u, own, reach)
        if not mates:
            j.update(b=None, b_since=None)
            return None
        e3 = (getattr(tac, "_el3", None) or {}).get("jobs", {}).get(uid) or {}
        b = next((a for a in mates if a["id"] == e3.get("b")), None) or min(mates, key=lambda a: _d(a, t))
        if j["b_since"] is None:
            j["b_since"] = now
        j["b"] = b["id"]
        if now - j["b_since"] < EL4_CONFIRM_S:
            return None
        text = "EL4: %s leaves %s (backup %s in contact %d s)" % (uid, tid, b["id"], EL4_CONFIRM_S)
    n, why = choose(tac, st, u, t, foes, own, reach, used, r)
    if n is None:
        ES._say(tac, m, ("el4", tid), now, "EL4: %s may leave %s: no next target (bound or about to be), stays" % (
            uid, tid))
        return None
    r["bar"][tid] = now + EL4_BACK_S
    mem["left"][(uid, tid)] = now + EL4_BACK_S
    mem["free"][uid] = now + EL4_FREE_S
    mem["jobs"].pop(uid, None)
    ES._start(tac, r, m, u, n, now)
    tac.log("%s -> %s (%s)" % (text, n["id"], why))
    tac.notes[uid] = "Elephant EL4: on from %s to %s" % (tid, n["id"])
    return [ES._charge(uid, n)]
