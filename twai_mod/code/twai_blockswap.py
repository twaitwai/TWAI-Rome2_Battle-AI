"""twai_blockswap.py - BO2 (owner 23.11.): the BO1 block order may swap units only while the enemy foot is far, and a
swap goes behind the wall.

Why: game test G-FX23 (20261122_231325) battle 1 GL123/124: "BO1: line order with the block in its order: A1.3, A1.2,
A1.6, A1.7 (was A1.2, A1.3, A1.7, A1.6)" at the 100 m fixing; the swaps became detours in front of the enemy ("PA1:
A1.3 goes round A1.2", "A1.7 goes round A1.6").

Rule (field only, twai_linekeep.gate; switch BO2_ON):
- decide (twai_blockorder, when BO1 decides the block order): the order BO1 wants differs from the lateral order the
  members stand in. Nearest enemy foot (not routing) within BO2_SWAP_M of a member: the members keep the order they
  stand in ("BO2: keeps the deployed order (enemy 180 m)"). Beyond it: the swap starts.
- freeze_order (twai_blockorder.freeze, the 100 m fixing): with the enemy foot within BO2_SWAP_M the block keeps the
  order of its members in PR1's order (no swap inside the block); BO1's memory takes that order.
- The swap (apply, end of twai_pikewall._apply): the members that must cross (those outside the longest common
  subsequence of the old and the new order) walk first to a waypoint BO2_BEHIND_M behind the wall line at their new
  slot lateral (BO1 slot_lat, "Line 1 BO2 swap <uid>"); meanwhile every other "Line 1" unit holds (pure halt "Line 1
  BO2 holds"). When the crossing members are within BO2_WP_M of their waypoints they wait there while the other
  members shift sideways to their slot laterals at their depth ("Line 1 BO2 to slots"), then they walk forward into
  their slots with the wall. The
  anchor waits the whole swap (tac.anchor and face kept), until every member is within BO2_SLOT_M of its slot lateral
  or BO2_MAX_S passed. Ends early when PR1 fixes the line or a member is in melee. Logs "BO2: ...".
Never raises ("BO2 error: ..."); switch off: BO1 as before.
"""
import twai_enemyview as VI   # VIS1: known enemies only
import twai_linekeep as LK

BO2_ON = True            # owner 23.11.: new switches on
BO2_SWAP_M = 250.0       # owner value: the block order may swap units only while the nearest enemy foot is beyond this
BO2_BEHIND_M = 35.0      # owner value: a crossing member's waypoint lies this far behind the wall line
BO2_SLOT_M = 10.0        # owner value: the anchor waits until every member is this close to its slot lateral ...
BO2_MAX_S = 60           # owner value: ... or this many game seconds passed
BO2_WP_M = 15.0          # chosen: a crossing member this close to its waypoint walks on into its slot
BO2_ADOPT_COS = 0.99985  # FACE1 fix: a face turned more than about 1 deg (cos) counts as a new facing
BO2B_ON = True           # GT2 (game test 20261129_172557, chosen by us): the waypoint depth is taken from the wall
                         # line of the members that do not cross, each tick, as an absolute depth (a new plan anchor
                         # 64 m ahead put A1.3's "behind" waypoint 40 m in front of the wall, onto A1.6); a swap that
                         # times out with members still off their slots keeps the order the block stands in (BO1 memory)
HOLD = "Line 1 BO2 holds"
SWAP = "Line 1 BO2 swap %s"
SHIFT = "Line 1 BO2 to slots"


from twai_unitq import tick_or0 as _now
from twai_unitq import mem_tick as _mem_tick   # P2b B mem


def _mem(tac, now):
    return _mem_tick(tac, "_bo2", now, lambda: {"tick": None, "swap": None, "said": {}})


def _frame(tac):
    fwd, lat = LK.axes(tac)
    return tuple(getattr(tac, "anchor", None) or (0.0, 0.0)), fwd, lat


def enemy_d(tac, st, us):
    """Distance of the nearest enemy foot (not routing) to any of the units us, or None."""
    try:
        foes = tac.foes(st)
        if VI.VIS1_ON:   # VIS1: known enemies (visible, hidden shooters, ghosts at the last seen spot)
            foes = [e for e in VI.known(tac, st) if (e.get("men") or 0) > 0 and e.get("kind") != "ship"]
    except Exception:  # noqa
        foes = [e for e in VI.units(None, st) if e.get("side") == "E"]
    ff = [e for e in foes if not e.get("routing") and LK.foot(tac, e) and e.get("x") is not None]
    if not ff or not us:
        return None
    return min(LK.d_(LK.p_(u), LK.p_(e)) for u in us for e in ff)


def stand_order(tac, us):
    a, _fwd, lat = _frame(tac)
    return [u["id"] for u in sorted(us, key=lambda u: (LK.dot((u["x"] - a[0], u["z"] - a[1]), lat), u["id"]))]


def movers(old, new):
    """Members outside the longest common subsequence of old and new: the ones that must cross."""
    n, k = len(old), len(new)
    L = [[0] * (k + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(k - 1, -1, -1):
            L[i][j] = L[i + 1][j + 1] + 1 if old[i] == new[j] else max(L[i + 1][j], L[i][j + 1])
    keep, i, j = set(), 0, 0
    while i < n and j < k:
        if old[i] == new[j]:
            keep.add(old[i])
            i, j = i + 1, j + 1
        elif L[i + 1][j] >= L[i][j + 1]:
            i += 1
        else:
            j += 1
    return [x for x in new if x not in keep]


def decide(tac, st, decided, us):
    """twai_blockorder hook when BO1 decides the order: the order to use (decided, or the order the members stand
    in when the enemy foot is near). Starts a swap when the enemy is far. Never raises (decided on an error)."""
    if not BO2_ON or not decided:
        return decided
    try:
        cur = stand_order(tac, [u for u in us if u["id"] in decided])
        if cur == list(decided):
            return decided
        now = _now(st)
        m = _mem(tac, now)
        d = enemy_d(tac, st, us)
        if d is not None and d <= BO2_SWAP_M:
            tac.log("BO2: keeps the deployed order (enemy %d m): %s" % (round(d), ", ".join(cur)))
            return cur
        mv = movers(cur, list(decided))
        m["swap"] = {"t0": now, "order": list(decided), "cross": mv, "done": set(),
                     "anchor": getattr(tac, "anchor", None), "face": getattr(tac, "face", None),
                     "plan": id(getattr(tac, "plan", None))}
        tac.log("BO2: swaps the block to %s behind the wall (enemy %s): %s cross%s behind it" % (
            ", ".join(decided), "not seen" if d is None else "%d m" % round(d), ", ".join(mv),
            "es" if len(mv) == 1 else ""))
        return decided
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BO2", e)
        return decided


def freeze_order(tac, st, bo, order, bo_mem):
    """twai_blockorder.freeze hook (the 100 m fixing): the block order to use. With the enemy foot within BO2_SWAP_M the
    members keep their order in PR1's order (bo_mem, BO1's memory, takes it). Never raises (bo on an error)."""
    if not BO2_ON or not bo:
        return bo
    try:
        mine = [x for x in order if x in bo]
        if mine == list(bo):
            return bo
        by = st.get("by_id") or {}
        d = enemy_d(tac, st, [by[x] for x in bo if x in by])
        if d is None or d > BO2_SWAP_M:
            return bo
        full = list(bo_mem.get("order") or [])
        pos = [k for k, x in enumerate(full) if x in mine]
        if len(pos) == len(mine):
            for k, x in zip(pos, mine):
                full[k] = x
            bo_mem["order"] = full
        tac.log("BO2: keeps the deployed order (enemy %s): %s" % (
            "not seen" if d is None else "%d m" % round(d), ", ".join(mine)))
        return mine
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BO2", e)
        return bo


def keep_order(tac, st, members):
    """GT2: BO1's memory takes the lateral order the members stand in (the others keep their places in it)."""
    bo = tac.__dict__.get("_bo1")
    if not bo or not bo.get("order"):
        return None
    cur = stand_order(tac, members)
    ids = set(cur)
    it = iter(cur)
    bo["order"] = [next(it) if x in ids else x for x in bo["order"]]
    tac.log("BO2: the block keeps the order it stands in: %s" % ", ".join(bo["order"]))
    return bo["order"]


def running(tac):
    m = tac.__dict__.get("_bo2")
    return bool(BO2_ON and m and m.get("swap"))


def apply(tac, st, groups, foes, pkw_mem):
    """Hook at the end of twai_pikewall._apply: the swap behind the wall while one runs. Never raises."""
    if not BO2_ON:
        return
    try:
        m = tac.__dict__.get("_bo2")
        if not m or not m.get("swap") or not LK.gate(tac, st):
            return
        _apply(tac, st, groups, foes, pkw_mem or {}, _mem(tac, _now(st)))
    except Exception as e:  # noqa: BLE001
        LK.err(tac, "BO2", e)


def _end(tac, m, why):
    tac.log("BO2: swap %s" % why)
    m["swap"] = None


def _adopt(tac, rec):
    """FACE1 fix 26.11.: a new plan (Claude's start plan) since the swap start gives its anchor and face to the
    record; a face turned from outside (LA1, FC1, FACE1, an advance step re-aim) gives its direction (the anchor
    still waits). A pure shift of anchor and face (an advance step) is still undone. The newest face stays after
    the end."""
    if tac.anchor is None or tac.face is None:
        return
    if rec.get("plan") != id(getattr(tac, "plan", None)):
        rec["plan"] = id(getattr(tac, "plan", None))
        rec["anchor"], rec["face"] = tuple(tac.anchor), tuple(tac.face)
        tac.log("BO2: takes the new plan's anchor and face")
        return
    if rec.get("face") is None:
        return
    a, f = rec["anchor"], rec["face"]
    old = LK._mod("twai_tactics").norm(f[0] - a[0], f[1] - a[1])
    new = LK._mod("twai_tactics").norm(tac.face[0] - tac.anchor[0], tac.face[1] - tac.anchor[1])
    if new == (0.0, 0.0) or old == (0.0, 0.0):
        return
    if old[0] * new[0] + old[1] * new[1] < BO2_ADOPT_COS:
        rec["face"] = (a[0] + new[0] * 300.0, a[1] + new[1] * 300.0)
        if not rec.get("said_face"):
            rec["said_face"] = True
            tac.log("BO2: keeps the turned facing, the anchor waits")


def _apply(tac, st, groups, foes, pkw_mem, m):
    rec, now = m["swap"], _now(st)
    by = st.get("by_id") or {}
    VF = LK._mod("twai_vilfill")   # VIL4d fix 15.12.: a unit of the village or fort plan is no swap member
    members = [by[x] for x in rec["order"] if x in by and tac.alive(by[x]) and not VF.plan_unit(groups, x)]
    if not members:
        return _end(tac, m, "ends: no block left")
    try:
        if LK._mod("twai_pairfront").owns(tac):
            return _end(tac, m, "ends: the line order is fixed (PR1)")
    except Exception:  # noqa
        pass
    if any(LK.melee(u, foes) for u in members):
        return _end(tac, m, "ends: a member is in melee")
    if rec.get("anchor") is not None:   # the anchor waits for the swap
        if getattr(LK._mod("twai_tactics"), "FACE1_ON", False):   # FACE1: a new plan or a turned face is kept
            _adopt(tac, rec)
        tac.anchor = rec["anchor"]
        if rec.get("face") is not None:
            tac.face = rec["face"]
        if hasattr(tac, "step_since"):
            tac.step_since = now
    a, fwd, lat = _frame(tac)
    lat_of = lambda p: LK.dot((p[0] - a[0], p[1] - a[1]), lat)   # noqa: E731
    BO = LK._mod("twai_blockorder")
    slot = {}
    for u in members:
        v = BO.slot_lat(tac, st, u["id"], pkw_mem)
        if v is not None:
            slot[u["id"]] = v
    off = {x: abs(lat_of(LK.p_(by[x])) - v) for x, v in slot.items()}
    if now - rec["t0"] >= BO2_MAX_S:
        late = ", ".join("%s %d m off its slot" % (x, round(v)) for x, v in sorted(off.items()) if v > BO2_SLOT_M)
        _end(tac, m, "ends after %d s (%s)" % (BO2_MAX_S, late or "on slots"))
        if BO2B_ON and late:   # GT2: the block keeps the order it stands in (no crossing after a failed swap)
            keep_order(tac, st, members)
        return None
    if BO2B_ON:   # GT2: absolute depth from the members that do not cross (they hold), never in front of the wall
        stay = [u for u in members if u["id"] not in rec["cross"]] or members
        t_wp = LK._mod("twai_pikewall").wall_line(stay, fwd) - BO2_BEHIND_M - LK.dot(a, fwd)
        rec["t_wp"] = None
    else:
        t_wp = LK._mod("twai_pikewall").wall_line(members, fwd) - BO2_BEHIND_M - LK.dot(a, fwd)
    wps = {x: (a[0] + lat[0] * slot[x] + fwd[0] * t_wp, a[1] + lat[1] * slot[x] + fwd[1] * t_wp)
           for x in rec["cross"] if x in slot}
    if rec.get("t_wp") is not None:   # the waypoint depth is fixed once (the wall line moves with the crossing unit)
        wps = {x: (a[0] + lat[0] * slot[x] + fwd[0] * rec["t_wp"], a[1] + lat[1] * slot[x] + fwd[1] * rec["t_wp"])
               for x in wps}
    else:
        rec["t_wp"] = t_wp
    for x, wp in wps.items():
        if x not in rec["done"] and LK.d_(LK.p_(by[x]), wp) <= BO2_WP_M:
            rec["done"].add(x)
            tac.log("BO2: %s behind its new slot: the others close up" % x)
    going = {x: wp for x, wp in wps.items() if x not in rec["done"]}
    rest = [u for u in members if u["id"] not in wps]
    shift = [u for u in rest if off.get(u["id"], 0.0) > BO2_SLOT_M]
    if going or shift:
        line = {x for g in groups if str(g.get("name") or "").startswith("Line 1") for x in g.get("units") or []}
        for x, wp in sorted(wps.items()):   # phase 1: to the waypoint; phase 2: it waits there
            LK.take_out(groups, x)
            groups.append({"name": SWAP % x, "units": [x], "task": "move", "shape": "free",
                           "positions": [{"unit": x, "x": wp[0], "z": wp[1]}], "to": [wp[0], wp[1]],
                           "face": [wp[0] + fwd[0] * 2000.0, wp[1] + fwd[1] * 2000.0], "run": False})
            LK.note(tac, x, "BO2: crosses behind the wall")
        pos = []
        if not going:   # phase 2: the others shift sideways to their slot laterals at their depth
            for u in rest:
                t = LK.dot(LK.p_(u), fwd) - LK.dot(a, fwd)
                pos.append({"unit": u["id"], "x": a[0] + lat[0] * slot.get(u["id"], 0.0) + fwd[0] * t,
                            "z": a[1] + lat[1] * slot.get(u["id"], 0.0) + fwd[1] * t})
                LK.take_out(groups, u["id"])
            if pos:
                cx, cz = sum(q["x"] for q in pos) / len(pos), sum(q["z"] for q in pos) / len(pos)
                groups.append({"name": SHIFT, "units": [q["unit"] for q in pos], "task": "move", "shape": "free",
                               "positions": pos, "to": [cx, cz], "face": [cx + fwd[0] * 2000.0, cz + fwd[1] * 2000.0],
                               "run": False})
        hold = sorted(line - set(wps) - {q["unit"] for q in pos})
        for x in hold:
            LK.take_out(groups, x)
            LK.held(tac, st, x)
        if hold:
            groups.append({"name": HOLD, "units": hold, "task": "halt", "pure": True,
                           "face": [a[0] + fwd[0] * 2000.0, a[1] + fwd[1] * 2000.0]})
        return None
    if off and all(v <= BO2_SLOT_M for v in off.values()):
        return _end(tac, m, "done in %d s: %s" % (now - rec["t0"], ", ".join(rec["order"])))
    return None
