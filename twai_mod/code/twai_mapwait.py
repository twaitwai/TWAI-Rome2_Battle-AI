"""twai_mapwait.py - MPW1: no field orders in a siege while the city map is still open, and rams whose crew TWAI commanded
(owner siege test 21.12. 07:06, session 20261221_070320).

What happened: the battle started 25 s after it was loaded, the search of the city map (CFP1) needed 33 s. The only hold of
the first plan (Package S, Commander.hold_s) is for field battles (twai_startplan.is_field), SO1b only puts off the sally
check, so the default FIELD plan took all 17 units for 8 s. Both ram crews pushed their rams to their field slots (ram 2
stood on the slot of A1.3 to the metre), away from the gate. Then the siege plan left them "with the game AI (never
commanded)", an assumption nobody checked: a unit with one TWAI order stays with TWAI until a release line goes out.

1. hold(): battle type siege or settlement, battle started, map decision open (CFP1 search, village map pick, PB1 fit, map
   evaluation): the Commander sends nothing at all, the units stay with the game AI (it keeps the ram crews). No halt: a
   halt takes control of a unit as well. Ends with the decision or after MPW1_MAX_S real seconds (the search runs in real
   time, a fast forward does not shorten it), then everything goes on as before (map: siege, none: no-map behaviour).
   It happens once, at the battle start.
2. note() / commanded(): which units got an order in this battle (every line the Commander returns, except release).
3. rams() and push(): a commanded ram crew is not left to the game AI. It gets its gate job at once (also in the phase
   approach): occupy when it is off its ram, attack_building on the gate; no progress in RAM_PUSH_S: a move order pushes
   the ram to the gate (in all recorded tests attack_building alone never moved a ram, a move order did every time), there
   attack_building again (old rule). takeover(): the same start after the 120 s rule.
Hooks: twai_general2 (tick, deploy), twai_siege (approach, _new_jobs, _job_gate, _update_job, _job_ram_direct).
Switches MPW1_ON (wait), MPW1_RAM_ON (commanded crews), MPW1_PUSH_ON (the move order alone). State cmd._mpw1, tac._mpw1_cmd. Log "MPW1:". Never raises.
"""
import math
import time

MPW1_ON = True
MPW1_RAM_ON = True
MPW1_PUSH_ON = True   # owner 21.12.: a stuck ram (under 5 m in 20 s) is pushed by a move order, at the gate attack_building again
MPW1_MAX_S = 45.0     # guessed: real seconds after the battle start without orders at most
RAM_PUSH_S = 20       # as twai_siege.ATT_RAM_WALK_S: attack_building without RAM_PUSH_GAIN_M of progress this long: push
RAM_PUSH_GAIN_M = 5.0
RAM_STOP_S = 4        # guessed: at the gate the push goes on until the crew came no metre closer for this long
RAM_PUSH_FAIL_S = 40  # as ATT_RAM_DIRECT_S: pushed this long without ATT_RAM_DIRECT_GAIN_M of progress: the game AI
LBL = "MPW1: "


# ---------------------------------------------------------------- 1. the wait for the map
# the map modules are imported inside: twai_siege imports this module and they import twai_siege

def _village_open(tac, st, now):
    """True while the village map pick runs (or waits for the units). A finished pick decides, with or without a map; the
    sally check may still read the game's battle setup then, no reason to wait."""
    import twai_village as VL
    s = VL.state(tac)
    if s.get("model") is not None or isinstance(s.get("load"), dict):
        return False
    ev = VL.so1_evidence(tac, st, now)   # starts the pick when nobody did yet
    return not isinstance(s.get("load"), dict) and (ev == VL.PENDING or s.get("load") == "running")


def open_reason(cmd, st, now):
    """Why the map of this siege or settlement battle is not decided yet, or None (decided, or no such battle)."""
    import twai_battlefield as BF
    import twai_cityfp as CFP
    import twai_prebattle_check as PC
    import twai_village as VL
    tac = cmd.tac
    b = getattr(tac, "battle", None) or {}
    if b.get("kind") not in BF.CITY_KINDS or b.get("sally") or BF.decision(tac) == "field":
        return None
    if CFP.wants(tac) and CFP.has_file(cmd.dir) and CFP.job(tac, cmd.dir).result is None:
        return "the city map search in the game's buildings still runs"
    if tac.city is not None and tac.city_ok is None:
        tac.check_city(st)   # a map of the region memory or of PB1: does it fit the deployment (else tac.city is None)
    if tac.city is not None:
        return None
    if VL.village(tac):
        return "the village map pick is still to come" if _village_open(tac, st, now) else None
    if PC.PB1_ON and PC._wants(tac):
        f = getattr(cmd, "_pb1_fit", None)
        if f is not None and not f.done:
            return "the remembered city maps are still tested (PB1)"
    if BF.lookup_pending(cmd.dir, now):
        return "the map evaluation still runs"
    return None


def hold(cmd, st, now=None):
    """Hook of Commander.tick: True = this step sends no order at all."""
    if not MPW1_ON:
        return False
    m = cmd.__dict__.setdefault("_mpw1", {})
    if m.get("done"):
        return False
    now = time.time() if now is None else now
    t0 = m.setdefault("t0", now)
    if not hasattr(cmd.tac, "last_groups"):
        cmd.tac.last_groups = []   # a step without a plan: no groups yet
    try:
        why = open_reason(cmd, st, now)
    except Exception as e:  # noqa: BLE001
        cmd.log(LBL + "error %s: %s (no wait)" % (type(e).__name__, e))
        why = None
    if why and now - t0 < MPW1_MAX_S:
        if m.get("why") != why:
            m["why"] = why
            cmd.log(LBL + "the battle runs but %s: no unit orders yet, all units stay with the game AI (at most %.0f s)" % (
                why, MPW1_MAX_S))
        return True
    m["done"] = True
    if m.get("why"):
        c = cmd.tac.city
        cmd.log(LBL + "%s after %.0f s without orders (tick %s): TWAI takes the units now" % (
            "no decision on the map" if why else "city map %s" % c.tile.split("/")[-1] if c is not None else
            "no city map for this battle" if (cmd.tac.battle or {}).get("kind") != "field" else "field battle",
            now - t0, st.get("tick")))
    return False


# ---------------------------------------------------------------- 2. who got an order in this battle

def note(tac, lines):
    """Hook of the Commander: remember the units of these order lines. Returns lines."""
    for ln in lines or ():
        f = ln[2:].split(",") if ln.startswith("o=") else ()
        if len(f) >= 2 and f[1].strip() != "release":
            tac.__dict__.setdefault("_mpw1_cmd", set()).add(f[0])
    return lines


def commanded(tac, uid):
    """True when a TWAI order for the unit went out in this battle: the game AI does not lead it any more."""
    return MPW1_RAM_ON and uid in (tac.__dict__.get("_mpw1_cmd") or ())


# ---------------------------------------------------------------- 3. rams with a commanded crew

def _d(u, p):
    return math.hypot(u["x"] - p[0], u["z"] - p[1])


def leads(sa, uid):
    """True for a ram crew whose gate job rams() made: twai_siege gives it no carrier halt in the approach."""
    return bool((sa.jobs.get(uid) or {}).get("mpw1"))


def rams(sa, st, foot, gate):
    """Phases approach and assault: every commanded ram crew gets a gate as its job at once, the nearest one the main gate
    (in the assault _new_jobs does that), a further one the nearest closed gate without a ram (the game AI split two rams
    the same way in 20261221_011021). RM1's "own" rule ends the job of a further ram when another gate opens. Without a
    free gate it halts where it stands. Crews that never got an order stay with the game AI (Z13z7)."""
    if not MPW1_RAM_ON or sa.phase not in ("approach", "assault"):
        return
    by, now = {u["id"]: u for u in foot}, st["tick"]
    if sa.phase == "approach":   # update_jobs runs from the assault on
        for uid in [i for i in sa.jobs if leads(sa, i)]:
            sa._update_job(by, uid, sa.jobs[uid], sa.tac, now, st)
    mine = [u for u in foot if sa.kinds.get(u["id"]) == "ram" and commanded(sa.tac, u["id"])]
    for u in mine:
        sa.hands_off(u["id"], False)
    crews = [u for u in mine if u["id"] in sa.veh_crew.values() and u["id"] not in sa.no_equip and u["id"] not in sa.jobs]
    for u in sorted(crews, key=lambda u: _d(u, gate["pos"])):
        taken = {j["k"] for j in sa.jobs.values() if j["what"] == "gate"}
        free = [g for g in sa.tac.city.gates if g.get("k") is not None and g.get("pos") and g["k"] not in taken
                and not sa.gate_open(st, g)]
        main = next((g for g in free if g["k"] == gate["k"]), None)
        if main is not None and sa.phase == "assault":
            return   # _new_jobs first
        g = main or (min(free, key=lambda g: _d(u, g["pos"])) if free else None)
        if g is None:
            return
        d = _d(u, g["pos"])
        sa.jobs[u["id"]] = {"what": "gate", "k": g["k"], "pos": tuple(g["pos"]), "since": now, "start_d": d, "mpw1": True}
        if main is None:
            sa.jobs[u["id"]]["own"] = True
        sa.tac.log(LBL + "the ram crew %s got TWAI orders before, the game AI does not lead it: it rams %s (building %d, "
                   "%.0f m) with TWAI at once" % (u["id"], g["name"], g["k"], d))
        sa.direct_claim(st, u, "ram")


def takeover(sa, st, u, j):
    """TWAI takes a ram from the game AI (120 s rule): occupy at once when the crew is off its ram, no occupy when it is
    on it (it did nothing in the sessions 20261221_011021 and _070320)."""
    i = sa.vehicle_of(st, u) if MPW1_RAM_ON else None
    if i is None or j.get("claimed"):
        return
    j["claimed"] = True
    if not sa.holds_vehicle(st, u, i):
        j["claim"] = (i, st["tick"])


def push(sa, j, d, now, uid, crew):
    """_job_ram_direct, on the way: True = attack_building does not move the ram of a commanded crew, a move order does."""
    if (not MPW1_PUSH_ON or not commanded(sa.tac, uid) or not crew or j.get("pushed") is not None or now - j["direct"] < RAM_PUSH_S
            or j["start_d"] - d >= RAM_PUSH_GAIN_M):
        return False
    j.pop("direct")
    j["walk"] = j["pushed"] = j["since"] = now
    j["start_d"] = d
    sa.tac.log(LBL + "%s did not move its ram with attack_building in %d s: pushes it to gate %d by a move order, %.0f m" % (
        uid, RAM_PUSH_S, j["k"], d))
    return True


def pushed_home(j, d, now):
    """_update_job, the crew is within ATT_RAM_AT_GATE_M of the gate: True = the push is over (it stands, the ram is at the
    gate). attack_building does not move the ram the last metres, so the move order goes on until then."""
    if j.get("pushed") is None:
        return True
    m = j.setdefault("home", [now, d])
    if d < m[1] - 1.0:
        m[:] = [now, d]
    return now - m[0] >= RAM_STOP_S


def push_failed(sa, j, d, now, uid, gain_m):
    """_update_job, the crew pushes: True = no progress either, the game AI gets it (old rule, ATT_RAM_GAME)."""
    if j.get("pushed") is None or now - j["walk"] < RAM_PUSH_FAIL_S or j["start_d"] - d >= gain_m:
        return False
    j.pop("walk")
    j["game"] = now
    sa.tac.log(LBL + "%s did not push its ram %.0f m towards gate %d in %d s: handed to the game AI" % (
        uid, gain_m, j["k"], RAM_PUSH_FAIL_S))
    return True
