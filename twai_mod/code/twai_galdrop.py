"""twai_galdrop.py - GAL1 (owner 26.11.): siege attack, the gallery crews let go of their galleries once a ladder or tower
of ours is on the wall or a gate is open.

SE2 (twai_gallery) sends one waiting foot unit to push each gallery to a wall piece. Before GAL1 every end of a crew was
Python bookkeeping only (twai_gallery._free, twai_enginelost.drop_crew): the unit left the SE2 groups and veh_crew, but no
order went to the game. In the game it still held the gallery, and its next move order (update_follow, the gate, the
staging line) made it push the gallery along. The game has a button "Drop siege equipment" for this: the special ability
drop_siege_equipment (key in the special ability list of empire.retail.dll next to dismount and board_ship, English text
of ability_drop_siege_equipment in local_en.pack). The unit controller has no vehicle exit method of its own (method
table: occupy_vehicle and occupy_vehicle_q only). The bridge order o=<id>,drop (GAL1 in twai_battle4f.lua, cap drop,
crash guard twai_drop_*.txt) calls perform_special_ability("drop_siege_equipment"), else "abandon_artillery_engines"
(same button text), in the call form of the game's own e3_common.lua (ship.uc:perform_special_ability("dismount")).

Rules (switch GAL1_ON; only while the bridge reports cap drop, else SE2 frees its crews as before, one log line):
1. Trigger: a gate of the city is open (sa.open_gates: broken by the bridge health or taken from inside), a ladder or
   tower of ours reached the wall (any piece in sa.docked), or the assault is over (phase not assault or breach).
2. Then every gallery crew that holds its gallery (SE2 states settle, push, wall; in the take state only within
   ATT_VEH_NEAR_M of it) gets one line o=<id>,drop and no order (keep) for GAL1_WAIT_S, so the drop reaches the game
   before any move. Then twai_gallery frees it: a normal foot unit of the siege attack again (update_follow sends it up
   a docked tower, it goes in through an open gate, else to the staging line). A crew that never reached its gallery is
   freed at once without a line. No new gallery crew while the trigger holds. Log "GAL1: A1.x releases gallery v<i>
   (<reason>)".
3. A crew that SE2 sends back to the staging line (SE1 rules: standing, gallery stuck) while its gallery still stands
   within its take distance plus SE2_LEFT_M gets the line and the wait first, then SE1.drop_crew as before.
4. Watch: for GAL1_WATCH_S after a line the gallery should stay where it was dropped. When it moved more than
   GAL1_MOVED_M while its crew stands within its take distance plus SE2_LEFT_M, the crew still holds it: the line goes
   out again, GAL1_TRIES lines per crew at most. One closing line per crew: let go, still holds, or unclear.
Lines leave through lines(tac) (hook in Tactician.siege_attack_finish: the siege attack sends no extra_lines).
Never raises. Logs start with "GAL1:"."""
import math
import sys

import twai_galwithdraw as GW   # GAL2b: withdraw for 1 s when a crew does not let go (GW.GAL2B_ON)

GAL1_ON = True
GAL1_WAIT_S = 4        # no order this long after the drop line (the move of the free unit must not come first)
GAL1_WATCH_S = 30      # the gallery is watched this long after a line
GAL1_CHECK_S = 8       # a moved gallery counts only this long after the line (v= lines every 5 ticks)
GAL1_MOVED_M = 8.0     # the gallery moved this far from where it was dropped ...
GAL1_TRIES = 3         # ... with its crew near it: the line again, this many lines per crew at most
GAL1_HOLD_M = 15.0     # a crew this much farther from its gallery than at the take does not hold it (SE2_LEFT_M)


def _sg(sa):
    """The twai_siege module of this SiegeAttack (constants), without an import cycle."""
    return sys.modules[type(sa).__module__]


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _mem(sa):
    m = getattr(sa, "gal1", None)
    if m is None:
        m = sa.gal1 = {"lines": [], "watch": {}, "pos": {}, "now": 0, "told": False, "err": False}
    return m


def _log(sa, text):
    sa.tac.log("GAL1: " + text)


def active(sa):
    """GAL1 on and the bridge has the drop call (cap drop)."""
    tac = sa.tac
    return GAL1_ON and bool(getattr(tac, "cap", None)) and tac.cap("drop")


def trigger(sa, st):
    """Reason text when the gallery crews let go now, else None."""
    if sa.open_gates:
        gates = {g.get("name"): g for g in (getattr(sa.tac.city, "gates", None) or [])}
        name = sorted(sa.open_gates)[0]
        g = gates.get(name)
        broken = g is not None and sa.gate_broken(st, g)
        return "%s is %s" % (name, "broken" if broken else "open (taken from inside)")
    if sa.docked:
        k = min(sa.docked, key=lambda x: (sa.docked[x].get("since") or 0, x))
        by = sa.docked[k].get("by")
        return "our %s %s reached wall piece %d" % (sa.kinds.get(by) or "ladder or tower", by, k)
    if sa.phase not in ("assault", "breach"):
        return "the assault is over (phase %s)" % sa.phase
    return None


def _hold_m(sa, g):
    """A crew within this of its gallery holds it (take distance plus GAL1_HOLD_M; before the take ATT_VEH_NEAR_M)."""
    near = getattr(_sg(sa), "ATT_VEH_NEAR_M", 22.0)
    if g.get("state") == "take" or g.get("off") is None:
        return near
    return g["off"] + GAL1_HOLD_M


def _gap(m, g, veh):
    """Distance crew to gallery now, or None."""
    v = veh.get(g["i"])
    p = m["pos"].get(g.get("uid"))
    if v is None or p is None:
        return None
    return _d(p, (v["x"], v["z"]))


def _send(sa, m, uid, i, veh, why, now, tries=1, hold=None):
    m["lines"].append("o=%s,drop" % uid)
    v = veh.get(i)
    p = (v["x"], v["z"]) if v is not None else None
    w = m["watch"].get(uid)
    if w is None or w.get("i") != i:
        w = m["watch"][uid] = {"i": i, "tries": 0}
    w.update({"t": now, "p": p, "why": why, "hold": hold, "tries": tries})


def _start(sa, m, g, veh, why, then, now):
    """The crew of g lets go: drop line, state "drop", no order for GAL1_WAIT_S, then free or lost."""
    uid, i = g["uid"], g["i"]
    g["gal1"] = {"t": now, "why": why, "then": then, "prev": g["state"]}
    hold = _hold_m(sa, g)
    g["state"] = "drop"
    _send(sa, m, uid, i, veh, why, now, 1, hold)
    _log(sa, "%s releases gallery v%d (%s)" % (uid, i, why))


def step(sa, se2, st, rest, own, add, now, free, lost):
    """GAL1 at the start of the SE2 tick. se2: the SE2 memory; own: own foot by id; free and lost: twai_gallery._free and
    _lost. True = GAL1 handled every gallery this tick (SE2 does nothing more), False = SE2 goes on. Never raises."""
    if not GAL1_ON:
        return False
    try:
        return _step(sa, se2, st, rest, own, add, now, free, lost)
    except Exception as e:      # never let GAL1 break the siege attack
        m = _mem(sa)
        if not m["err"]:
            m["err"] = True
            try:
                _log(sa, "error %s: %s (GAL1 skips this tick)" % (type(e).__name__, e))
            except Exception:
                pass
        return False


def _step(sa, se2, st, rest, own, add, now, free, lost):
    m = _mem(sa)
    m["now"] = now
    m["pos"] = {uid: (u["x"], u["z"]) for uid, u in own.items()}
    veh = st.get("vehicles") or {}
    _watch(sa, m, veh, own, now)
    by = {u["id"] for u in rest}
    m["add"], m["by"] = add, by     # for hold_lost later in this SE2 tick
    for g in sorted(se2["gal"].values(), key=lambda x: x["i"]):
        if g.get("state") == "drop":
            _dropping(sa, m, se2, g, veh, own, by, add, now, free, lost)
    why = trigger(sa, st)
    if why is None:
        return False
    if not active(sa):
        if not m["told"] and any(g.get("uid") for g in se2["gal"].values()):
            m["told"] = True
            _log(sa, "%s, but the bridge has no drop call (cap drop missing: pack older than GAL1, or twai_drop_bad.txt or "
                     "twai_drop_off.txt in the game folder): SE2 frees the gallery crews without letting go" % why)
        if GW.GAL2B_ON: GW.no_drop(sa, m, se2, veh, own, now, why)   # GAL2b: watch the crews, withdraw if they push on
        return False
    for g in sorted(se2["gal"].values(), key=lambda x: x["i"]):
        uid = g.get("uid")
        if uid is None or g.get("state") in ("done", "drop"):
            continue
        if uid not in own:
            free(sa, se2, g, "is gone (dead or routed), its gallery is free again", "free")
            continue
        dg = _gap(m, g, veh)
        if g.get("state") == "take" and (dg is None or dg > _hold_m(sa, g)):
            free(sa, se2, g, "stops before its gallery, it never held it (GAL1: %s)" % why)
            continue
        _start(sa, m, g, veh, why, "free", now)
        if uid in by:
            _keep(add, uid, g["i"])
    return True


def _keep(add, uid, i):
    add({"name": "Gallery %s" % uid, "units": [uid], "task": "keep"},
        "lets go of its gallery (vehicle %d): no order until the drop is done" % i)


def _dropping(sa, m, se2, g, veh, own, by, add, now, free, lost):
    uid, i, d1 = g["uid"], g["i"], g["gal1"]
    if uid not in own:
        free(sa, se2, g, "is gone (dead or routed) while it let go of its gallery", "free")
        return
    if now - d1["t"] < GAL1_WAIT_S:
        if uid in by:
            _keep(add, uid, i)
        return
    if d1["then"] == "free":
        free(sa, se2, g, "let go of its gallery (GAL1: %s): a normal foot unit again" % d1["why"])
        return
    _, d, why, short = d1["then"]
    g["state"], g["gal1_done"] = d1["prev"], True
    lost(sa, se2, g, veh, d, why, short)


def hold_lost(sa, se2, g, veh, d, why, short):
    """twai_gallery._lost: a crew that still stands at its live gallery lets go first (rule 3). True = GAL1 took it
    (the drop, then _lost again), False = _lost goes on."""
    if not GAL1_ON:
        return False
    try:
        if g.get("gal1_done") or not active(sa) or g.get("uid") is None:
            return False
        m = _mem(sa)
        dg = _gap(m, g, veh)
        if dg is None or dg > _hold_m(sa, g):
            return False
        _start(sa, m, g, veh, "%s, back to the staging line without it" % short, ("lost", d, why, short), m["now"])
        if m.get("add") is not None and g["uid"] in m.get("by", ()):
            _keep(m["add"], g["uid"], g["i"])
        return True
    except Exception as e:      # never let GAL1 break the siege attack
        try:
            _log(sa, "error %s: %s (no drop for the lost crew)" % (type(e).__name__, e))
        except Exception:
            pass
        return False


def _watch(sa, m, veh, own, now):
    """Rule 4: a gallery that moves with its crew after the drop line: the line again; one closing line per crew."""
    for uid, w in sorted(m["watch"].items()):
        if w.get("over"):
            continue
        if uid not in own:
            w["over"] = True
            continue
        if GW.GAL2B_ON and GW.pending(sa, uid, w, veh, now):
            continue        # GAL2b: withdraw and cancel pending, no judgement now
        v = veh.get(w["i"])
        q = m["pos"][uid]
        if v is None or w["p"] is None:
            if now - w["t"] >= GAL1_WATCH_S:
                w["over"] = True
                _log(sa, "%s: gallery v%d is not in the state after the drop (no check)" % (uid, w["i"]))
            continue
        gp = (v["x"], v["z"])
        moved, gap = _d(gp, w["p"]), _d(q, gp)
        hold = w.get("hold") or GAL1_HOLD_M
        if now - w["t"] >= GAL1_CHECK_S and moved > GAL1_MOVED_M and gap <= hold:
            if GW.GAL2B_ON and GW.moves(sa, m, uid, w, veh, now):
                continue    # GAL2b: one withdraw, cancelled next tick, before more drop lines
            if w["tries"] < GAL1_TRIES and active(sa):
                _log(sa, "%s still moves gallery v%d (%.0f m since the drop line, %.0f m from it): drop line again (%d of %d)"
                     % (uid, w["i"], moved, gap, w["tries"] + 1, GAL1_TRIES))
                _send(sa, m, uid, w["i"], veh, w["why"], now, w["tries"] + 1, hold)
            else:
                w["over"] = True
                _log(sa, "%s still holds gallery v%d after %d drop lines: the game did not take the drop (twai_log.txt: "
                         "'drop %s' or 'order %s,drop')" % (uid, w["i"], w["tries"], uid, uid))
            continue
        if now - w["t"] >= GAL1_WATCH_S:
            w["over"] = True
            if GW.GAL2B_ON: GW.over(sa, uid, w, moved <= GAL1_MOVED_M and gap > hold)   # GAL2b: withdraw result
            if moved <= GAL1_MOVED_M and gap > hold:
                _log(sa, "%s let go of gallery v%d: it stays at (%.0f, %.0f), the unit is %.0f m from it" % (
                    uid, w["i"], gp[0], gp[1], gap))
            else:
                _log(sa, "%s and gallery v%d: unclear whether it let go (gallery moved %.0f m, the unit is %.0f m from it)"
                     % (uid, w["i"], moved, gap))


def lines(tac):
    """Drop lines of this tick for the bridge (hook in Tactician.siege_attack_finish). Never raises."""
    try:
        m = getattr(getattr(tac, "siege_attack", None), "gal1", None)
        if GW.GAL2B_ON and m: GW.tick(tac, m)     # GAL2b: cancel of the withdraw, kick, still-withdrawing guard
        if not m or not m["lines"]:
            return []
        out, m["lines"] = list(m["lines"]), []
        return out
    except Exception:
        return []
