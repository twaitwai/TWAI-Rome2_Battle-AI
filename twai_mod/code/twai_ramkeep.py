"""twai_ramkeep.py - RM1: the ram crew keeps its ram and its gate.

Session 20261116_175936 (siege attack, ram crew A1.6, ram = vehicle 4, West gate = building 65). The game AI (never
commanded, record G13r2) brought the ram to the gate, health 1.00 -> 0.71. At 18:09:17 the gate "counted open" (taken
from inside by A1.3, health still 0.71): twai_siege.update_jobs ended the ram job, cleared hands_off, and the city clear
sent A1.6 against E1.3 (its first order: take_control). 28 s later the gate was "not open (any more)": TWAI occupied the
ram and gave attack_building, 30 s at the gate with no damage, released it to the game AI, which left the ram at once
(width 9 -> 25 at 18:10:59, its javelins thrown) and walked 117 m away. The ram stayed at the gate; A1.5 and A1.8 were
sent to take it over while A1.6 was alive.
Owner: a crew pulled into a melee takes the ram up again at once when the melee is over and rams the same gate.

Rules (switch RAMKEEP_ON in twai_siege.py, hooks in SiegeAttack.gate_update, update_jobs and update_vehicles):
1. keep(): a gate that only counts open (taken from inside) ends no ram job. The job ends when the gate is broken, the
   attacker owns the gate building (owner >= 0 and not the start owner), or the gate counted open for RM_OPEN_S. The
   never commanded crew stays with the game AI (hands_off): no TWAI order takes control of it.
2. tend(): a crew that TWAI commands and that is off its ram (more than ATT_VEH_CREW_M from its vehicle, or wide) is
   never dropped while it fights; RM_FREE_S after the melee it occupies its ram again, then the ram order on the same
   gate (the existing claim and direct steps). A crew the game AI got after a stall that leaves its ram, or is taken
   RM_AWAY_M farther from the gate, is taken back the same way. After such a take-back no second hand-over: a stall at
   the gate sends the ram order once more (tac.kick), at most every RM_RETRY_S. A never commanded crew is taken only
   after it reached the gate once, then RM_HANDS_GRACE_S off its ram and out of melee (control cannot be given back).
3. crew_able(): no other unit is sent to take over a ram whose known crew is alive, not routing and has RM_ABLE_FRAC of
   its men, while that crew keeps its gate job.
4. ram_crew(): the kept crew at the gate is no unit "waiting in front of it" (gate_update's "not open after all").
Fix 21.12. (session 20261221_011021, eastern_port_b): A1.5 was sent to take over the ram at the Northeast gate, stood
14 m from it still wide when its 90 s ran out, mounted it 2 s later (width 24 -> 9) and, with no job, marched to the
staging line with the ram. The game AI drove A1.3's ram to the Northwest gate (23 m away); the 120 s rule read it as
"no progress to the Northeast gate" and re-aimed it 200 m away. Switches RAMHOLD_ON and RAMGATE_ON in twai_siege.py:
5. late() / adopt_holder(): a unit that mounts vehicle i after its take-over of i timed out gets the vehicle's job, as
   the take-over does ("took over vehicle"). Sally takes no take-over walker.
6. follow_gate(): while the game AI drives the ram (hands or game) and the crew is on it, a ram that came
   SG.ATT_RAM_HANDS_GAIN_M closer to another closed gate while not closer to its own gate takes that gate as its job gate
   (the take-over and RM1 use it); the 120 s clock starts again.
Log lines start with "Siege attack: RM1:". The module gets the SiegeAttack (sa); it never imports twai_siege or
twai_tactics at module level (twai_siege imports this module).
"""
import math
import sys

RM_FREE_S = 3           # out of melee this long: the melee is over, the crew takes its ram again
RM_HANDS_GRACE_S = 10   # a never commanded crew off its ram and out of melee this long is taken by TWAI
RM_RETRY_S = 30         # at most one take-back or ram order resend per this span (unless a new melee came between)
RM_AWAY_M = 25.0        # the game AI took the crew this much farther from the gate than when it got it: take it back
RM_OPEN_S = 60          # a gate that counts open (taken from inside) this long ends the ram job
RM_CLOSE_M = 10.0       # melee: a living, not routing enemy on the same level this close ...
RM_CONTACT_M = 25.0     # ... or own losses in the last RM_LOSS_S s with such an enemy this close
RM_LOSS_S = 5
RM_ALT_M = 5.0          # height gap above this: wall against ground, no melee
RM_ABLE_FRAC = 0.3      # the crew is able while it has this share of its men at the start
RM_OWN_ON = True        # RM1 fix 21.12. (battle of 03:33): a second ram the game AI drives gets its gate as job (own_gate)
RM_OWN_M = 60.0         # owner 21.12.: a ram this close to its own closed gate finishes it when another gate opens
RM_TURN_M = 8.0         # guessed: a ram that goes this much away from the main gate again heads for another gate
RM_STALL_LOG_S = 60     # a never commanded crew at the gate with no damage this long is logged (no order)


from twai_unitq import module_of as _sg


from twai_unitq import dist_pt as _d


from twai_unitq import xz_pos as _p


def _mem(sa):
    m = getattr(sa, "rk", None)
    if m is None:
        m = sa.rk = {"crew": {}, "said": set()}
    return m


def _log(sa, text):
    sa.tac.log("Siege attack: RM1: " + text)


def _once(sa, key, text):
    said = _mem(sa)["said"]
    if key not in said:
        said.add(key)
        _log(sa, text)


def _health(st, k):
    h = ((st.get("buildings") or {}).get(k) or {}).get("health")
    return h


def _hs(h):
    return "%.2f" % h if h is not None else "?"


def is_ram_job(sa, uid, j):
    return bool(j) and j.get("what") == "gate" and sa.kinds.get(uid) == "ram"


def ram_vehicle(sa, st, uid):
    """The ram (vehicle number) whose known crew is uid, or None."""
    veh = st.get("vehicles") or {}
    mine = [i for i, c in sa.veh_crew.items() if c == uid and sa.veh_kind.get(i) == "ram" and i in veh]
    return min(mine) if mine else None


def ram_crew(sa, st, u):
    """Hook 4 (gate_update): a crew with its ram gate job and its ram is no unit "waiting in front of the gate" (else
    the crew RM1 keeps at the gate turns a taken gate into "not open" after ATT_GATE_STUCK_S)."""
    return is_ram_job(sa, u["id"], sa.jobs.get(u["id"])) and ram_vehicle(sa, st, u["id"]) is not None


def in_melee(sa, st, u):
    """Melee as NR1 sees it: an enemy on the same level within RM_CLOSE_M, or own losses in the last RM_LOSS_S s
    while such an enemy is within RM_CONTACT_M."""
    a, near = u.get("alt"), []
    for e in st.get("units") or []:
        if e.get("side") == u.get("side") or e.get("routing") or (e.get("men") or 0) <= 0 or e.get("kind") == "ship":
            continue
        if a is not None and e.get("alt") is not None and abs(a - e["alt"]) > RM_ALT_M:
            continue
        dd = _d(_p(u), _p(e))
        if dd <= RM_CLOSE_M:
            return True
        if dd <= RM_CONTACT_M:
            near.append(e)
    if not near:
        return False
    try:
        return sa.tac.losses(u["id"], st["tick"], RM_LOSS_S) > 0
    except Exception:  # noqa
        return False


def owner_open(sa, st, g):
    """The attacker owns the gate building: owner >= 0 and not the owner at the start (gate_update's owner0)."""
    s = sa.gate_state.get(g["name"]) or {}
    ow = ((st.get("buildings") or {}).get(g.get("k")) or {}).get("owner")
    o0 = s.get("owner0")
    return ow is not None and o0 is not None and ow >= 0 and ow != o0


def stably_open(sa, st, g):
    """Broken, owned by the attacker, or counted open (taken) for RM_OPEN_S."""
    if sa.gate_broken(st, g) or owner_open(sa, st, g):
        return True
    s = sa.gate_state.get(g["name"]) or {}
    return bool(s.get("taken")) and s.get("since") is not None and st["tick"] - s["since"] >= RM_OPEN_S


def keep(sa, st, u, j, g):
    """Hook 1 (update_jobs, the gate open test): True = the ram job stays although the gate counts open."""
    uid = u["id"]
    if g is None or not is_ram_job(sa, uid, j) or ram_vehicle(sa, st, uid) is None or stably_open(sa, st, g):
        return False          # no ram left (burnt or never seen): the old rule
    s = sa.gate_state.get(g["name"]) or {}
    _once(sa, ("open", uid, g["name"], s.get("since")),
          "%s counts open (taken from inside) but is not broken (gate health %s): %s stays at its ram%s until the gate "
          "breaks, the attacker owns it or it counted open %d s" % (
              g["name"], _hs(_health(st, g.get("k"))), uid,
              " with the game AI (never commanded, no order)" if j.get("hands") is not None else "", RM_OPEN_S))
    return True


def _retake(sa, st, u, j, g, i, d, why):
    uid, now = u["id"], st["tick"]
    for k in ("hands", "hands_moved", "game", "direct", "gate_t", "gate_h", "walk", "at_gate", "pushed", "home"):
        j.pop(k, None)
    sa.hands_off(uid, False)
    sa.hands_tried.add(uid)
    j["claim"], j["claimed"] = (i, now), True
    j["since"], j["start_d"] = now, d
    _mem(sa)["crew"][uid].update(back=now, gd=None)
    _log(sa, "%s %s: takes its ram (vehicle %d) again: occupy, then the ram order on %s (building %d), %.0f m away" % (
        uid, why, i, g["name"], g["k"], d))


def tend(sa, st, u, j, g, d):
    """Hook 2 (update_jobs, gate job, after the open test): True = RM1 handled the crew this tick (the old job steps
    are skipped), False = the old steps go on."""
    uid = u["id"]
    if g is None or not is_ram_job(sa, uid, j) or sa.gate_broken(st, g):
        return False
    i = ram_vehicle(sa, st, uid)
    if i is None:
        return False
    SG, now = _sg(sa), st["tick"]
    c = _mem(sa)["crew"].setdefault(uid, {"fight": -9999, "back": -9999, "off": None, "gd": None, "gave": False})
    v = (st.get("vehicles") or {})[i]
    on = (u.get("width") or 99) < SG.EQUIP_WIDTH_M and _d(_p(u), (v["x"], v["z"])) <= SG.ATT_VEH_CREW_M
    if in_melee(sa, st, u):
        c["fight"] = now
    c["off"] = None if on else (c["off"] if c["off"] is not None else now)
    free = now - c["fight"] >= RM_FREE_S
    off_s = now - c["off"] if c["off"] is not None else 0
    ready = now - c["back"] >= RM_RETRY_S or c["fight"] > c["back"]
    if j.get("claim"):
        return False          # the claim step occupies the ram, then gives the ram order
    if j.get("hands") is not None:
        c["dmin"] = min(c.get("dmin", d), d)
        if c["dmin"] > SG.ATT_RAM_AT_GATE_M:
            return False      # not at the gate yet: the game AI keeps it (G13r2), the old 120 s rule only
        if not on and off_s >= RM_HANDS_GRACE_S and now - c["fight"] >= RM_HANDS_GRACE_S:
            _retake(sa, st, u, j, g, i, d, "(never commanded) left its ram %d s ago and is out of melee" % off_s)
            return True
        if on and d > c["dmin"] + RM_AWAY_M and free:
            why = "(never commanded) is taken %.0f m away from %s" % (d - c["dmin"], g["name"])
            _retake(sa, st, u, j, g, i, d, why)
            return True
        h = _health(st, g.get("k"))
        hs = c.get("hs")
        if not on or d > SG.ATT_RAM_AT_GATE_M or h is None:
            c["hs"] = None
        elif hs is None or hs[1] - h >= SG.ATT_RAM_GATE_DROP:
            c["hs"] = (now, h)
        elif now - hs[0] >= RM_STALL_LOG_S:
            c["hs"] = (now, h)
            _log(sa, "%s stands at %s with its ram (game AI, never commanded), gate health %s for %d s: no order "
                 "(TWAI's attack_building never rammed)" % (uid, g["name"], _hs(h), RM_STALL_LOG_S))
        return False
    if j.get("game"):
        c["gave"] = True
        if c["gd"] is None:
            c["gd"] = d
        if (not on or d > c["gd"] + RM_AWAY_M) and free and ready:
            why = ("the game AI took it off its ram" if not on else
                   "the game AI took it %.0f m away from %s" % (d - c["gd"], g["name"]))
            _retake(sa, st, u, j, g, i, d, why)
            return True
        return False
    if not on:
        if not free:
            _once(sa, ("fight", uid, c["fight"] // 30),
                  "%s fights off its ram (vehicle %d) at %s: it takes the ram again when the melee is over" % (
                      uid, i, g["name"]))
            return True       # no "lost its ram": the order stays, NR1 turns it into the fight while in contact
        if ready:
            _retake(sa, st, u, j, g, i, d, "is off its ram and out of melee")
        return True
    ow = ((st.get("buildings") or {}).get(g.get("k")) or {}).get("owner")
    o0 = (sa.gate_state.get(g["name"]) or {}).get("owner0")
    if j.get("gate_t") is not None and ow is not None and o0 is not None and ow != o0:
        j["gate_t"] = now     # owner 16.11.: a ram cannot damage a gate the own men took: the stall clock rests
        _once(sa, ("held", uid, g["name"]), "%s waits with its ram at %s: the own men are taking the gate (owner %s), a "
              "ram cannot damage it; it rams on when the defender has it back" % (uid, g["name"], ow))
        return False
    if c["gave"] and j.get("direct") is not None:
        h = _health(st, g.get("k"))
        drop = h is not None and j.get("gate_h") is not None and j["gate_h"] - h >= SG.ATT_RAM_GATE_DROP
        at = d <= SG.ATT_RAM_AT_GATE_M
        stall = at and j.get("gate_t") is not None and now - j["gate_t"] >= SG.ATT_RAM_GATE_S and not drop
        slow = (not at and now - j["direct"] >= SG.ATT_RAM_DIRECT_S
                and j["start_d"] - d < SG.ATT_RAM_DIRECT_GAIN_M)
        if stall or slow:
            if stall:
                j["gate_t"], j["gate_h"] = now, h
            else:
                j["direct"], j["start_d"] = now, d
            sa.tac.kick.add(uid)
            _log(sa, "%s %s (gate health %s): no second hand-over to the game AI (it left the ram the first time), "
                 "the ram order once more" % (
                     uid, "stood %d s at %s with its ram" % (SG.ATT_RAM_GATE_S, g["name"]) if stall else
                     "did not get its ram %.0f m nearer to %s" % (SG.ATT_RAM_DIRECT_GAIN_M, g["name"]), _hs(h)))
            return True
    return False


def crew_able(sa, st, i):
    """Hook 3 (update_vehicles, free vehicles): True = ram i keeps its known crew (alive, not routing, at least
    RM_ABLE_FRAC of its men, with its gate job): no other unit takes it over; a take-over on the way stops."""
    if sa.veh_kind.get(i) != "ram":
        return False
    cid = sa.veh_crew.get(i)
    j = sa.jobs.get(cid) if cid else None
    if not is_ram_job(sa, cid, j):
        return False
    u = next((x for x in st.get("units") or [] if x.get("id") == cid), None)
    if u is None or u.get("routing") or (u.get("men") or 0) <= 0:
        return False
    m0 = (getattr(sa.tac, "init_men", None) or {}).get(cid) or u["men"]
    if u["men"] < RM_ABLE_FRAC * m0:
        return False
    for w, r in list(sa.reocc.items()):
        if r.get("i") == i:
            sa.reocc.pop(w)
            _log(sa, "%s stops taking over vehicle %d: its crew %s is alive (%d men) and takes it again" % (
                w, i, cid, u["men"]))
    _once(sa, ("able", i, cid), "vehicle %d keeps its crew %s (%d men, alive): no other unit takes it over" % (
        i, cid, u["men"]))
    return True


def late(sa, uid, i):
    """Hook 5a (update_vehicles, take-over timeout): uid did not take over vehicle i in time; it may still mount it."""
    _mem(sa).setdefault("late", {})[uid] = i


def adopt_holder(sa, st, i, u):
    """Hook 5b (update_vehicles, a narrow holder of vehicle i without a job): the unit whose take-over of i timed out
    gets the vehicle's job like the take-over branch (fix 21.12.: A1.5 mounted the ram 2 s after its 90 s and marched
    to the staging line with it). True = adopted."""
    uid = u["id"]
    late_i = _mem(sa).get("late") or {}
    j = sa.veh_job.get(i)
    kind = sa.veh_kind.get(i)
    if late_i.get(uid) != i or uid in sa.jobs or kind not in ("ram", "tower", "engine"):
        return False
    if not j:   # XB1 21.12. (session 20261221_162317): the old crew (a missile unit, MSC1) had no job: the holder becomes a
        late_i.pop(uid, None)   # carrier, the normal hand-out gives it a free wall piece or the gate
        sa.no_reocc.discard(uid)
        sa.reocc.pop(uid, None)
        sa.veh_crew[i] = uid
        sa.kinds[uid] = kind
        sa.no_equip.discard(uid)
        _log(sa, "%s holds vehicle %d (%s) after its take-over timed out: a carrier, it gets a free target (XB1)" % (
            uid, i, kind))
        return True
    late_i.pop(uid, None)
    sa.no_reocc.discard(uid)
    sa.reocc.pop(uid, None)
    sa.veh_crew[i] = uid
    sa.kinds[uid] = kind
    sa.no_equip.discard(uid)
    sa.jobs[uid] = {"what": j["what"], "k": j["k"], "pos": j["pos"], "since": st["tick"],
                    "start_d": _d(_p(u), j["pos"])}
    _log(sa, "%s holds vehicle %d (%s) after its take-over timed out: it takes the job of the old crew, %s %d "
         "(fix 21.12.)" % (uid, i, kind, j["what"], j["k"]))
    return True


def _ramming(st, k, m, now):
    """The health of gate k fell in the last 30 s (seen once per tick)."""
    h, seq = _health(st, k), m.setdefault("hp", {})
    if h is None:
        return False
    seq[k] = [x for x in seq.get(k, []) if now - x[0] <= 30] + [(now, h)]
    return max(x[1] for x in seq[k]) - h > 0.005


def own_gate(sa, st, foot, gate):
    """Hook 7 (_new_jobs, every tick), fix 21.12. (battle of 03:33): a second ram crew gets no job (one ram per gate) but
    stayed in tac.hands_off from the approach on: the game AI drove its ram to the Northwest gate, every TWAI order for it
    was dropped, and GQ1 held the open Northeast gate for a unit it could not move. Now:
    - such a crew gets the gate its ram heads for as its job gate, with the game AI (no order, RM1 keeps it on its ram);
    - another gate opens: within RM_OWN_M of its own closed gate, or ramming it, it finishes; else it joins the others;
    - a crew without a job that is not at a closed gate is TWAI's again as soon as a gate is open."""
    SG, now, tac = _sg(sa), st["tick"], sa.tac
    m = _mem(sa).setdefault("own", {})
    gates = [g for g in (getattr(tac.city, "gates", None) or []) if g.get("k") is not None and g.get("pos")]
    opened = [g for g in gates if sa.gate_open(st, g)]
    for g in gates:
        _ramming(st, g["k"], m, now)
    for u in foot:
        uid, p = u["id"], _p(u)
        if sa.kinds.get(uid) != "ram":
            continue
        j = sa.jobs.get(uid)
        if j is not None:
            if j.get("own") and opened and all(g["k"] != j["k"] for g in opened):
                d = _d(p, j["pos"])
                if d > RM_OWN_M and not _ramming(st, j["k"], m, now):
                    sa.jobs.pop(uid)
                    sa.hands_off(uid, False)
                    _log(sa, "%s is still %.0f m from its gate and %s is open: it leaves the ram and joins the others" % (
                        uid, d, opened[0]["name"]))
            continue
        if uid not in tac.hands_off or uid in sa.no_equip:
            continue
        ref = m.setdefault(uid, {g["k"]: _d(p, g["pos"]) for g in gates})
        d0 = _d(p, gate["pos"])
        low = ref["main"] = min(ref.get("main", d0), d0)
        best = None
        for g in gates:
            if g in opened or any(x["what"] == "gate" and x["k"] == g["k"] for x in sa.jobs.values()):
                continue
            d = _d(p, g["pos"])
            if ((d0 >= low + RM_TURN_M or opened) and d < d0 and ref[g["k"]] - d >= SG.ATT_RAM_HANDS_GAIN_M
                    and (not opened or d <= RM_OWN_M) and (best is None or d < best[1])):
                best = (g, d)
        if best is not None and (u.get("width") or 99) < SG.EQUIP_WIDTH_M and sa.phase in ("assault", "breach"):
            g, d = best
            sa.jobs[uid] = {"what": "gate", "k": g["k"], "pos": tuple(g["pos"]), "since": now, "start_d": d, "hands": now,
                            "own": True}
            sa.hands_tried.add(uid)
            _log(sa, "the game AI drives the ram of %s (no job so far) to %s: %s (building %d) is its gate now, %.0f m away" % (
                uid, g["name"], g["name"], g["k"], d))
        elif opened:
            sa.hands_off(uid, False)
            _log(sa, "%s had no ram job and %s is open: TWAI leads it again, it joins the others" % (uid, opened[0]["name"]))


def follow_gate(sa, st, j, u, d):
    """Hook 6 (update_jobs, gate job while the game AI drives the ram): the gate the ram heads for becomes its job gate
    (fix 21.12.: the game AI drove A1.3's ram to the Northwest gate, TWAI re-aimed it at the Northeast gate 200 m away).
    Returns the distance to the job gate (new or old)."""
    SG = _sg(sa)
    if sa.kinds.get(u["id"]) != "ram" or (u.get("width") or 99) >= SG.EQUIP_WIDTH_M:
        return d          # off its ram: the crew's way says nothing about the ram's gate
    gates = [g for g in (getattr(sa.tac.city, "gates", None) or []) if g.get("k") is not None and g.get("pos")]
    p = _p(u)
    ref = j.setdefault("gd0", {})
    for g in gates:
        ref.setdefault(g["k"], _d(p, g["pos"]))
    if d < ref.get(j["k"], d):
        return d          # it comes closer to its own gate
    best = None
    for g in gates:
        if g["k"] == j["k"] or sa.gate_open(st, g):
            continue
        d2 = _d(p, g["pos"])
        if ref[g["k"]] - d2 >= SG.ATT_RAM_HANDS_GAIN_M and (best is None or d2 < best[1]):
            best = (g, d2)
    if best is None:
        return d
    g, d2 = best
    old = next((x["name"] for x in gates if x["k"] == j["k"]), str(j["k"]))
    gain, away = ref[g["k"]] - d2, d - ref.get(j["k"], d)
    j["k"], j["pos"], j["start_d"] = g["k"], tuple(g["pos"]), d2
    j["gd0"] = {x["k"]: _d(p, x["pos"]) for x in gates}
    j.pop("hands_moved", None)
    if j.get("hands") is not None:
        j["hands"] = st["tick"]   # the 120 s rule judges the progress to the new gate
    c = _mem(sa)["crew"].get(u["id"])
    if c:
        c.pop("dmin", None)
        c["gd"] = None            # RM1's "taken away" test measures from the new gate
    _log(sa, "the game AI drives the ram of %s to %s (%.0f m closer, %.0f m farther from %s): %s (building %d) is its "
         "gate now, %.0f m away (fix 21.12.)" % (u["id"], g["name"], gain, away, old, g["name"], g["k"], d2))
    return d2
