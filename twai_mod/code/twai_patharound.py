"""twai_patharound.py - PA1 (owner decisions part 3, 17.11.): units path round own and enemy units on the way to an
attack or move target and never walk through a unit block.

Before: Executor.path_detour (Z13z8, PATH_CHECK) set one side point beside the first ENEMY on the straight line, only for
cavalry and the general and only on attack orders, and attacked straight after PATH_DETOUR_MAX_S. Own units were never
checked, waypoints and slots of move orders not at all, and the engage_within reflex could charge a spear front.
Now, in field battles (the tactician's field branch sets st["pa1_field"]; sieges and the deployment are left out):
- One detour for move orders (next waypoint or slot), the attack_from run-up and attack orders, foot and cavalry,
  around own and enemy units. Blocker size: half its width from the state, else a default by kind (cavalry 30 m as the
  old fallback, foot DEFAULT_WIDTH). The corridor is the blocker's half width plus PATH_CLEAR_M (at least the mover's own
  half width), plus the spear margin for enemy spears and pikes.
- Neighbours closer than the mover can pass form one block with the first blocker (a line is passed at its end, not
  through a gap). Of the two sides the shorter free one is taken: the side point and the leg to it must be clear.
  With no free side (a melee scrum) the shorter side point is taken anyway until the time limit.
- Re-evaluated every tick with hysteresis: the block being passed keeps blocking within PA1_STAY_M more, and the side
  only changes when the other is PA1_FLIP_M shorter or the kept side is no longer free.
- No detour in the last PA1_FINAL_M to the target or slot, none for a unit in melee, none around units of the own
  group. An own blocker that moves and leaves the corridor before the mover gets there (or keeps ahead) does not count.
  Missile foot passes through own units (screen and retire, review 17.11.); enemies still block it. Fix 18.11.: own
  units far from every enemy (PA1_CROSS_M) are crossed; missile cavalry with keep_range_m is not detoured.
- After PA1_MAX_S round one block the side is fixed: never straight through, the other side only when the fixed one is
  not free, else hold. After PA1_WIDE_S of holding a wider side point (PA1_WIDE times the offset); none free after
  PA1_WIDE_S more: "PA1: no free way", the order goes back to the tactician (own units no longer block this unit for
  this goal, enemies are still gone round, never held again).
- Attack: a spear or pike target facing a rider or the general gets the old side approach (path_detour part 2, its
  time limit, then twai_spearguard.guard). Missile foot attacks are not detoured (they shoot over own units).
- engage_within: cavalry does not pick a spear or pike front (may_engage), unless already in contact.
Hooks: twai_exec (import, path_detour top, detour gait, flank run-up, move return, two engage lines), twai_tactics (one
line in the field branch). This module does not import twai_exec or twai_tactics. Never raises.
"""
import math
import twai_gamespeed as SPD   # SPD1: step windows at every battle speed

import twai_spearguard as SPG
import twai_pikes as PK   # PK1: foot engage reflex not into a pike front
import twai_spearwait as SWT   # SW1: plain spears take the charge standing (st["sw1_wait"])
import twai_shieldwait as UFC   # UF2c: a waiting shield unit takes the charge standing (st["uf2c_wait"])
import twai_linewait as LW   # LA1c: no side free keeps the kept side, a near tie goes toward the own line centre
import twai_pikefront as PF   # PIKE1: no side through an enemy pike or spear front (PF.PIKE1_ON)
import twai_linedirect as PAD   # PA2: a line member walks straight to the enemy in front of its slot
import twai_ownrear as OR   # PA3: an all own block is passed on its rear side (OR.PA3_ON)
import twai_dplroute as DPC   # DPL3c: deployables (switch DPC.DPL3C_ON)
import twai_dplthru as DT   # DPL6: a rider of a rider-heavy army with no way round the traps rides through them (switch DT.DPL6_ON)

PA1_ON = True             # PA1 (owner 17.11.: new switches on): field moves and attacks go round unit blocks, never through

PA1_CLEAR_M = 20.0        # a unit blocks within its half width plus this (as twai_exec PATH_CLEAR_M), at least the mover's half
PA1_FREE_SPEAR_ON = True  # PA1 fix 16.12. (kf1_replay R6): no slot defence reflex of a rider against spears no own foot binds
PA1_BOUND_M = 35.0        # ... bound: own foot within this of them (as twai_spearring SR1_PIN_M)
PA1_SPEAR_CLEAR_M = 35.0  # ... an enemy spear or pike unit within its half width plus this (as twai_exec PATH_SPEAR_CLEAR_M)
PA1_SIDE_M = 45.0         # side point this far beside the outermost blocker, plus its half width (as twai_exec PATH_DETOUR_M)
PA1_SPEAR_SIDE_M = 55.0   # ... beside an enemy spear or pike unit (as twai_exec PATH_SPEAR_DETOUR_M)
PA1_FINAL_M = 30.0        # last stretch to the own target or slot: no detour; for a move blockers this close to the slot
#                           do not count either (relief, foot back to its line spot)
PA1_GOAL_GAP_M = 15.0     # a blocker less than this before the goal along the line does not count (as path_detour)
PA1_MELEE_M = 25.0        # an enemy this close: the mover is in melee and untouched (as twai_exec CYCLE_CONTACT)
PA1_REACHED_M = 25.0      # a side point counts as reached (as twai_exec WAYPOINT_REACHED)
PA1_MAX_S = 40            # seconds round one block, then the side is fixed (as twai_exec PATH_DETOUR_MAX_S)
PA1_WIDE_S = 15           # hold this long, then a wider side point (PA1_WIDE times the offset); this long again with no
PA1_WIDE = 1.5            # free way: the order goes back to the tactician (own units no longer block, enemies still do)
PA1_STAY_M = 10.0         # hysteresis: the block being passed keeps blocking within this much more clearance
PA1_FLIP_M = 40.0         # hysteresis: the side changes only when the other side is this much shorter
PA1_DEB_ON = True         # PA1 fix 09.12. (village sim Beneventum): a side that turns free counts only when it was free
#                           the tick before too (no one-tick change of side, no one-tick walk out of a hold); off: as before
#                           Fix 09.12. (regression 0.1.7): village battles only (st["vil1"], set by twai_village.groups);
#                           in field battles it raised the fx1 scene 4 flips 57 -> 78 (test_twai_reply1b, limit 60)
PA1_CROSS_M = 90.0        # fix 18.11. (owner): own units are crossed while all enemies are this far (0 = always block)
PA1_LATCH_M = 20.0        # ... a crossed one stays crossed for the order until an enemy is within PA1_CROSS_M minus this
PA1_CROSS_FREE_M = 30.0   # ... only toward a goal this far from every other own unit (else they block as before)
PA1_CLUSTER_M = 40.0      # units within this (plus their half width) along the line of the first blocker can join its block
PA1_TOWN_ON = True        # PA1T (owner 19.12.): in villages, towns and forts own units walk through own units that are not
#                           in melee (st["vil1"] / st["fort1"]; game test 20261219_101944: a relief stuck 60 s going round
#                           an own missile unit); False = own units block there as in the field
PA1_MOVING_MS = 0.5       # an own blocker slower than this (m/s) stands
CAV_WIDTH_M = 30.0        # width when the state has none: cavalry (as the old path_detour fallback)
FOOT_WIDTH_M = 40.0       # ... foot and others (as twai_exec DEFAULT_WIDTH)


from twai_unitq import dist_pt as _d


from twai_unitq import bearing_deg as _bearing


def half_width(u):
    w = u.get("width")
    try:
        w = float(w)
    except (TypeError, ValueError):
        w = 0.0
    if w <= 0:
        w = CAV_WIDTH_M if u.get("kind") == "cav" else FOOT_WIDTH_M
    return 0.5 * w


def active(st):
    """PA1 on, field battle (flag from the tactician's field branch), not the deployment."""
    st = st or {}
    return PA1_ON and bool(st.get("pa1_field")) and st.get("phase") != "deploy"


def _bound(e, st):
    """Own foot stands at the spears e (PA1_BOUND_M): they cannot turn to a rider."""
    side = e.get("side")
    return any(o.get("side") != side and o.get("kind") not in ("cav", "ship", "ranged") and not o.get("routing") and (o.get("men") or 0) > 0
               and _d((o["x"], o["z"]), (e["x"], e["z"])) <= PA1_BOUND_M for o in st.get("units") or ())


def may_engage(u, e, st):
    """engage_within: False for cavalry and a non-routing spear or pike front over SP1_CONTACT_M away."""
    try:
        if SWT.no_engage(u, e, st):   # SW1: a plain spear starts no charge on a threat it waits for (also with PA1 off)
            return False
        if UFC.no_engage(u, e, st):   # UF2c: a waiting shield unit starts no charge on his foot before the melee
            return False
        if not active(st):
            return True
        if u.get("kind") != "cav":
            return PK.may_engage(u, e, st)   # PK1: foot never engages a pike front over 25 m away
        if _d((u["x"], u["z"]), (e["x"], e["z"])) < SPG.SP1_CONTACT_M:
            return True
        if PA1_FREE_SPEAR_ON and not e.get("routing") and SPG.spear(e, st) and not _bound(e, st):
            return False   # PA1 fix 16.12.: a waiting rider never rides at free spears by reflex, from no side (they turn)
        return not SPG.spear_front(e, u, st)
    except Exception:  # noqa
        return True


# ---------------------------------------------------------------- per tick memory on the executor

def _mem(ex):
    m = ex.__dict__.get("_pa1")
    if m is None:
        m = ex._pa1 = {"key": None, "bl": [], "pos": {}, "u": {}, "rel": {}}
    return m


def _blockers(ex, st):
    """Once per tick: every unit that can block (men, not routing, no ship, enemies visible), its size and velocity."""
    mem = _mem(ex)
    key = (st.get("tick"), id(st))
    if mem["key"] == key:
        return mem["bl"]
    now = st.get("tick") or 0
    old, new, bl = mem["pos"], {}, []
    spears = st.get("sp1_spears") or ()
    for u in st.get("units") or ():
        uid = u["id"]
        new[uid] = (now, u["x"], u["z"])
        if (u.get("men") or 0) <= 0 or u.get("routing") or u.get("kind") == "ship":
            continue
        own = u.get("side") == "A"
        if not own and u.get("visible") is False:
            continue
        v, p0 = None, old.get(uid)
        if p0 is not None and 0 < now - p0[0] <= SPD.window(None, 3, now):   # SPD1
            v = ((u["x"] - p0[1]) / (now - p0[0]), (u["z"] - p0[2]) / (now - p0[0]))
        bl.append({"id": uid, "x": u["x"], "z": u["z"], "r": half_width(u), "own": own, "v": v,
                   "spear": (not own) and (bool(u.get("spear")) or uid in spears)})
    mem["pos"], mem["key"], mem["bl"] = new, key, bl
    return bl


def _speed(ex, u, mem):
    """Run speed of the mover (tactician's speed table), else its measured speed, else None."""
    sp = (getattr(ex, "speeds", None) or {}).get(u["id"])
    if sp and sp[0]:
        return float(sp[0])
    for b in mem["bl"]:
        if b["id"] == u["id"] and b["v"] is not None and math.hypot(*b["v"]) > PA1_MOVING_MS:
            return math.hypot(*b["v"])
    return None


def _clears(b, a, c, lim, dr, n, speed):
    """An own blocker that moves and leaves the corridor (or keeps ahead) before the mover reaches it."""
    v = b["v"]
    if not b["own"] or v is None or speed is None or math.hypot(*v) < PA1_MOVING_MS:
        return False
    va, vl = v[0] * dr[0] + v[1] * dr[1], v[0] * n[0] + v[1] * n[1]
    closing = speed - va
    if closing <= PA1_MOVING_MS:
        return True   # it keeps ahead of us
    t = max(0.0, a - b["r"]) / closing
    return abs(c + vl * t) >= lim


def _on_leg(b, p, q, lim):
    """b lies on the segment p -> q within lim of it."""
    L = _d(p, q)
    if L < 1e-6:
        return _d(p, (b["x"], b["z"])) < lim
    dx, dz = (q[0] - p[0]) / L, (q[1] - p[1]) / L
    rx, rz = b["x"] - p[0], b["z"] - p[1]
    a = rx * dx + rz * dz
    return 0.0 < a < L and abs(dx * rz - dz * rx) < lim


# ---------------------------------------------------------------- the detour

def town_pass(st, b, bl):
    """PA1T (owner 19.12.): True when b (an own blocker) may be walked through: a village or fort tick (st["vil1"] or
    st["fort1"]) and no enemy within PA1_MELEE_M of b (not in melee). Walled sieges never run PA1 (no pa1_field)."""
    st = st or {}
    if not PA1_TOWN_ON or not (st.get("vil1") or st.get("fort1")):
        return False
    return not any(not e["own"] and _d((e["x"], e["z"]), (b["x"], b["z"])) < PA1_MELEE_M for e in bl)


def _crossable(mem, uid, here, bl, key, goal=None):
    """Own units to cross: every seen enemy over PA1_CROSS_M from mover and unit, latched per order (key) to PA1_LATCH_M
    less; none when the goal is within PA1_CROSS_FREE_M of an own unit (pass through, never end on top of one)."""
    k0, prev = mem.setdefault("x", {}).pop(uid, (None, ()))
    prev = prev if k0 == key else ()
    foes = [(b["x"], b["z"]) for b in bl if not b["own"]]
    lim = lambda i: PA1_CROSS_M - (PA1_LATCH_M if i in prev else 0.0)   # noqa: E731
    free = goal is None or all(_d(goal, (b["x"], b["z"])) >= PA1_CROSS_FREE_M for b in bl if b["own"] and b["id"] != uid)
    out = {b["id"] for b in bl if PA1_CROSS_M > 0 and free and b["own"] and b["id"] != uid
           and all(min(_d(here, f), _d((b["x"], b["z"]), f)) > lim(b["id"]) for f in foes)}
    mem["x"][uid] = (key, out)
    return out


def route(ex, u, m, goal, tid, st, foes, move=False):
    """Next point on the way from u to goal: None = straight (no block, or PA1 does not apply here), a point (x, z) round
    a block, or "hold" (no free way round). tid = the attacked unit (never a blocker). Never raises."""
    try:
        return _route(ex, u, m, goal, tid, st, foes, move)
    except Exception:  # noqa
        return None


def _route(ex, u, m, goal, tid, st, foes, move):
    mem = _mem(ex)
    direct = not move and PAD.direct(st, u, tid, goal)   # PA2: a line member on the enemy in front of its slot
    uid = u["id"]
    here = (u["x"], u["z"])
    goal = (float(goal[0]), float(goal[1]))
    s = mem["u"].get(uid)
    if s is not None and (s["tid"] != tid or _d(s["goal"], goal) > 2 * PA1_REACHED_M):
        s = None
    mem["u"].pop(uid, None)
    rel = mem["rel"].get(uid)
    released = rel is not None and rel[0] == tid and _d(rel[1], goal) <= 2 * PA1_REACHED_M
    mem["rel"].pop(uid, None)
    if released:
        mem["rel"][uid] = (tid, goal)
    d = _d(here, goal)
    dp = DT.field_dp(mem, uid, tid, goal, DPC.blockers(st, u), 2 * PA1_REACHED_M)   # DPL3c: traps (riders) and barricades seen in memory, no side; never through on the last metres (DPL6: unless marked through)
    fin = d < PA1_FINAL_M and not DPC.ahead(dp, here, goal, max(PA1_CLEAR_M, half_width(u)))
    if fin or any(_d(here, (e["x"], e["z"])) < PA1_MELEE_M for e in foes or ()):
        return None
    # missile foot passes through own units (screen and retire); so does a unit whose order went back to the tactician
    ign = released or (u.get("kind") == "ranged" and not ((m or {}).get("group") or {}).get("melee"))
    ign = ign or uid in ((st or {}).get("gn1_through") or ())   # GN1 rule c: the general on a strike, own units no block
    ign = ign or uid in ((st or {}).get("vil4h_through") or ())   # VIL4h (a): a village defence unit walks its street
    bl = _blockers(ex, st)
    cross = _crossable(mem, uid, here, bl, (tid, ((m or {}).get("group") or {}).get("name")), goal)   # fix 18.11.
    mates = set(((m or {}).get("group") or {}).get("units") or ())
    lh1 = set((st or {}).get("lh1_line") or ())   # LH1 (twai_lineintact): a closed line member never walks round
    mates |= lh1 if uid in lh1 else set()          # another line member
    dr = ((goal[0] - here[0]) / d, (goal[1] - here[1]) / d)
    n = (-dr[1], dr[0])                    # left normal of the line
    clear0 = max(PA1_CLEAR_M, half_width(u))
    prev = set(s["cl"]) if s else set()
    speed = _speed(ex, u, mem)
    cand, block = [], []
    for b in bl + dp:
        if b["id"] == uid or b["id"] == tid or b["id"] in mates or (ign and b["own"]) or b["id"] in cross:
            continue
        if b["own"] and town_pass(st, b, bl):   # PA1T: in a settlement or fort an own unit out of melee is no block
            continue
        if direct and not b["own"] and not b.get("dpl"):   # PA2: a line member on the enemy in front of its slot, no walk round his line
            continue
        rx, rz = b["x"] - here[0], b["z"] - here[1]
        a, c = rx * dr[0] + rz * dr[1], rx * n[0] + rz * n[1]
        if DPC.skip(b, a, d) if b.get("dpl") else (   # DPL3c fix 19.12.: deployables count from level with the mover to the goal
                a <= 0.0 or a > d - PA1_GOAL_GAP_M or (move and _d((b["x"], b["z"]), goal) < PA1_FINAL_M)):
            continue
        clr = clear0 + (PA1_SPEAR_CLEAR_M - PA1_CLEAR_M if b["spear"] else 0.0)
        if _clears(b, a, c, b["r"] + clr, dr, n, speed):
            continue
        e = (a, c, b, clr)
        cand.append(e)
        if abs(c) < b["r"] + clr + (PA1_STAY_M if b["id"] in prev else 0.0):
            block.append(e)
    vil = PA1_DEB_ON and bool((st or {}).get("vil1"))   # PA1 fix 09.12. (regression 0.1.7): village battles only
    if vil:   # PA1 fix 09.12.: a block seen or gone for one tick only changes nothing
        k = _debounce(mem, uid, s, bool(block), here, goal, st.get("tick") or 0)
        if k is not True:
            return k
    if not block:
        return None
    a0, c0, b0, clr0 = min(block, key=lambda e: e[0])
    now = st.get("tick") or 0
    args = (here, goal, dr, n, (a0, c0, b0, clr0), cand, bl + dp, (uid, tid) + tuple(cross), mates, clear0, half_width(u), ign)
    wide = bool(s and s.get("wide"))
    sides = {sg: _side(sg, PA1_WIDE if wide else 1.0, *args) for sg in (1.0, -1.0)}
    same = s is not None and bool(prev & (sides[1.0][2] | sides[-1.0][2]))
    if wide and not same:
        wide = False
        sides = {sg: _side(sg, 1.0, *args) for sg in (1.0, -1.0)}
    t0 = s["t0"] if same else now
    deb = vil and s is not None and (same or s.get("side") is not None)   # PA1 fix 09.12.: the walk round goes on
    keep = s["side"] if same or deb else None   # (also when the block's members change, e.g. A1.6 / A1.7 in turn)
    late = now - t0 > PA1_MAX_S and not released
    was = set(s.get("fr") or ()) if deb else None   # PA1 fix 09.12.: a side free for one tick only is no reason to change
    ps = sides if not deb else {sg: v if (not v[3] or sg in was or sg == keep) else v[:3] + (False,) + tuple(v[4:])
                                for sg, v in sides.items()}
    pick = LW.pick(ps, keep, late, LW.toward(st, uid, here, n), _pick) if LW.LA1C_ON else _pick(ps, keep, late)
    # LA1c: with no side free the kept side stays; a near tie goes toward the own line centre
    pick = OR.rear(ex, st, uid, sides, b0, bl, pick, keep, here, goal)   # PA3: an own line passed behind it
    h0 = s.get("h0") if same else None
    if pick is None:   # after the time limit no free side: hold, after PA1_WIDE_S a wider point, then the order goes back
        h0 = now if h0 is None else h0
        if not wide and now - h0 >= PA1_WIDE_S:
            wide = True
            sides = {sg: _side(sg, PA1_WIDE, *args) for sg in (1.0, -1.0)}
            pick = _pick(sides, None, True)
    elif not wide:
        h0 = None
    if PF.PIKE1_ON:   # PIKE1: never a side through a pike or spear front: the other side, a wall end, or hold
        pick, pf = PF.pa1(ex, u, st, here, goal, tid, sides, pick, bl)
        if pf is not None:
            return pf
    if pick is None and DT.field_thru(mem, st, u, tid, goal, block, wide):   # DPL6: rider army, no way round the traps: through
        return _route(ex, u, m, goal, tid, st, foes, move)
    who = "%s (%s)" % (b0["id"], "own" if b0["own"] else "enemy")
    if pick is None and now - h0 >= 2 * PA1_WIDE_S:
        mem["rel"][uid] = (tid, goal)
        r = _route(ex, u, m, goal, tid, st, foes, move)   # own units no longer block, enemies still do (never held)
        ex.status[uid] = "PA1: no free way round %s to %s, the order goes back to the tactician%s" % (
            who, tid or "the slot", "" if r is None else " (still round the enemy)")
        return r
    ns = {"tid": tid, "goal": goal, "t0": t0, "side": pick if pick is not None else keep,
          "cl": tuple(sides[1.0][2] | sides[-1.0][2]), "hold": None, "wide": wide, "h0": h0,
          "fr": tuple(sg for sg in sides if sides[sg][3]),   # PA1 fix 09.12.: the sides free this tick ...
          "pt": sides[pick][0] if pick is not None else None}   # ... and the side point walked to
    mem["u"][uid] = ns
    if pick is None:
        ns["hold"] = (s or {}).get("hold") or here
        ex.status[uid] = "PA1: holds, no free way round %s to %s" % (who, tid or "the slot")
        return "hold"
    ex.status[uid] = OR.status(ex, uid, who, tid or "the slot") or "PA1: goes round %s on the way to %s%s" % (
        who, tid or "the slot", " (wider)" if wide else "")
    return sides[pick][0]


def _debounce(mem, uid, s, blocked, here, goal, now):
    """PA1 fix 09.12. (village sim Beneventum, A1.6 / A1.3 / A1.9: a moving own blocker was in the corridor one tick
    and out the next, the unit got a side point 100 m away and the straight way in turn). True: _route goes on as
    before. Else the order of this tick: None (straight) or the kept side point (a running detour ends only when the
    block is gone two ticks in a row, only after it ran two ticks and while its side point is still ahead)."""
    if blocked:
        return True
    p = (s or {}).get("pt")
    if p is None or s.get("hold") is not None or s.get("gone") is not None or now - (s.get("t0") or now) < 2:
        return None
    if _d(here, p) <= PA1_REACHED_M or (p[0] - here[0]) * (goal[0] - here[0]) + (p[1] - here[1]) * (goal[1] - here[1]) <= 0:
        return None
    mem["u"][uid] = dict(s, gone=now)
    return p


def _pick(sides, keep, late):
    """The side to take: the kept side while free and not clearly longer, else the shorter free side; with no free side
    the shorter one anyway before the time limit (a melee scrum, never straight through), None after it."""
    free = [sg for sg in (1.0, -1.0) if sides[sg][3]]
    if keep is not None and keep in free and (late or len(free) == 1 or sides[-keep][1] > sides[keep][1] - PA1_FLIP_M):
        return keep
    if free:
        return min(free, key=lambda sg: sides[sg][1])   # also after the time limit: the next free side point
    if late:
        return None
    if keep is not None and sides[-keep][1] > sides[keep][1] - PA1_FLIP_M:
        return keep
    return min((1.0, -1.0), key=lambda sg: sides[sg][1])


def _side(sg, f, here, goal, dr, n, first, cand, bl, skip, mates, clear0, h0, ign):
    """(side point, path length, block ids, free) on side sg past the block of the first blocker (neighbours too close
    to pass joined), offsets times f. Not free: the point or the leg to it is closed (then the wider point is returned).
    Units level with or behind the mover (along the line under its half width h0, its neighbours in a line) do not close
    the leg; with ign own units close nothing."""
    a0, c0, b0, clr0 = first
    members = {b0["id"]}
    off = sg * c0 + b0["r"] + clr0
    lat = sg * c0 + b0["r"] + max(PA1_SPEAR_SIDE_M if b0["spear"] else PA1_SIDE_M, clr0)
    near = [e for e in cand if abs(e[0] - a0) < PA1_CLUSTER_M + e[2]["r"]]
    grown = True
    while grown:
        grown = False
        for a, c, b, clr in near:
            if b["id"] in members:
                continue
            if abs(off - sg * c) < b["r"] + clr or abs(lat - sg * c) < b["r"] + clr:
                members.add(b["id"])
                off = max(off, sg * c + b["r"] + clr)
                lat = max(lat, sg * c + b["r"] + max(PA1_SPEAR_SIDE_M if b["spear"] else PA1_SIDE_M, clr))
                grown = True
    a1 = max(0.0, a0 - b0["r"] - clr0) if b0.get("dpl") else a0   # DPL3c fix 19.12.: side point before a deployable,
    base = (here[0] + dr[0] * a1, here[1] + dr[1] * a1)            # the leg to it never cuts its footprint
    best = None
    for w in (lat * f, off * f):
        p = (base[0] + n[0] * sg * w, base[1] + n[1] * sg * w)
        if _d(here, p) < PA1_REACHED_M:   # at the side point and still blocked: further along the block
            p = (p[0] + dr[0] * (b0["r"] + PA1_SIDE_M), p[1] + dr[1] * (b0["r"] + PA1_SIDE_M))
        ok = True
        for b in bl:
            if b["id"] in members or b["id"] in skip or b["id"] in mates or (ign and b["own"]):
                continue
            lim = b["r"] + clear0 + (PA1_SPEAR_CLEAR_M - PA1_CLEAR_M if b["spear"] else 0.0)
            ahead = (b["x"] - here[0]) * dr[0] + (b["z"] - here[1]) * dr[1] > h0
            if _d(p, (b["x"], b["z"])) < lim or (ahead and _on_leg(b, here, p, lim)):
                ok = False
                break
        if ok:
            return p, _d(here, p) + _d(p, goal), members, True
        best = best or (p, _d(here, p) + _d(p, goal), members, False)
    return best


# ---------------------------------------------------------------- executor entries

def attack_point(ex, u, m, t, foes, st):
    """Executor.path_detour when PA1 applies: a point round a block (the unit's own spot = hold), the side approach to a
    spear front, or None (attack straight). Missile foot (not melee) and a missing target: None."""
    g = (m or {}).get("group") or {}
    if t is None or (u.get("kind") == "ranged" and not g.get("melee")):
        return None
    if u.get("kind") == "cav" and g.get("keep_range_m") and not g.get("melee"):
        return None   # fix 18.11.: missile cavalry in fire mode (keep_range) shoots from range like missile foot
    r = route(ex, u, m, (t["x"], t["z"]), t["id"], st, foes)
    if r == "hold":
        return _mem(ex)["u"][u["id"]]["hold"]
    if r is not None:
        return r
    try:
        here, tp = (u["x"], u["z"]), (t["x"], t["z"])
        if not (u.get("kind") == "cav" or u.get("general")) or _d(here, tp) < PA1_FINAL_M or t.get("routing"):
            return None
        if not SPG.spear_front(t, u, st):
            return None
        now = st.get("tick") or 0
        if m.get("detour_for") != t["id"]:
            m["detour_for"], m["detour_t0"] = t["id"], now
        if now - (m.get("detour_t0") or now) > PA1_MAX_S:
            return None   # then twai_spearguard.guard keeps the side approach (SP1)
        p = SPG._side_point(t, u)
        if _d(here, p) < PA1_REACHED_M:
            return None
        ex.status[u["id"]] = "PA1: goes round to the side of %s (spears face us)" % t["id"]
        return p
    except Exception:  # noqa
        return None


def gait(u, g_gait, st):
    """Gait of an attack detour: riders and the general run (as before), foot keeps its group gait."""
    if active(st) and not (u.get("kind") == "cav" or u.get("general")):
        return g_gait
    return "run"


def move(ex, u, m, tgt, foes, st, g_gait):
    """Executor move to the next waypoint or slot: a move round a block, a halt (no free way round) or None."""
    if not active(st):
        return None
    g = DPC.out_goal(st, u, tgt)   # DPL3c fix 19.12. (A1.13): a slot inside a deployable footprint moves out of it
    r = route(ex, u, m, g, None, st, foes, move=True)
    if r is None:
        return None if g is tgt else ("move", g[0], g[1], g_gait, _bearing(g, tgt))
    if r == "hold":
        h = _mem(ex)["u"][u["id"]]["hold"]
        return ("halt", h[0], h[1], _bearing(h, tgt))
    return ("move", r[0], r[1], g_gait, _bearing(r, tgt))


def via(ex, u, m, p, t, foes, st, g_gait):
    """Executor attack_from run-up to the flank or rear point p of target t: a move round a block, a halt or None."""
    if not active(st) or t is None:
        return None
    r = route(ex, u, m, p, t["id"], st, foes)
    if r is None:
        return None
    if r == "hold":
        h = _mem(ex)["u"][u["id"]]["hold"]
        return ("halt", h[0], h[1], _bearing(h, (t["x"], t["z"])))
    return ("move", r[0], r[1], g_gait, _bearing(r, (t["x"], t["z"])))
