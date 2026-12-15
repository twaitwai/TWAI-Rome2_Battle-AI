"""twai_formrun.py - RN1: the forming phase is run at a run (owner 23.11., game test 20261123_151227: walking to the slots
took 126 s of battle time before the line advanced).

Rule: field battle, phase form, nearest living enemy more than RN1_ENEMY_M away: every move group with own foot gets
"run": True. Not for groups of which at least half the units are tired (twai_fatigue.group_tired, as calm_groups; owner
12.12., before: one tired unit stopped the group; B1b), not for exit groups (those run
already or must not). The phalanx stays on while running (owner rule PH3). Hook: Tactician.step after the late pass
(2 lines). Never raises. Switch RN1_ON (False: the groups exactly as before).

RN1b (owner rule 02.12.2026, game test 20261202_003728 battle 2: reinforcements A1.13-26 walked 290 m to their wall
slots at 0.7-1.5 m/s once RN1 stopped at "Phase form -> hold"; his foot could have been there first): field battle,
phase form or hold (not the deployment; not in RN1B_NO_PHASES: in an advance, engage or pursuit the goals lie toward
him, so he is always "there first" and a run would only carry lines and pike blocks into contact, fix 02.12.2026),
every own foot unit of a move group whose goal (its slot in "positions", else "to") is more than RN1B_FAR_M away: own
ETA = distance / its walk pace (twai_marchline.speed: the PKW2 observed walk for its phalanx state, else the db
speed_walk, x PKW2_PHAL_K with the phalanx on) against the ETA of the non-routing enemy land unit nearest to that goal
at its db speed_run (twai_noretreat.speed). Runs when his ETA < own ETA + RN1B_MARGIN_S. Latched per unit until it is
within RN1B_FAR_M / 2 of the goal or his ETA reaches own ETA + RN1B_MARGIN_S + RN1B_HYST_S. Never for tired units (B1b
test as RN1), units in melee (an enemy within CONTACT or twai_fatigue melee), the general, exit or skirmish groups,
missile units in a missile job (group class safety: MS1 cover). The gait is PER UNIT: the group key "rn1b" (list of
ids) is read by the executor for move groups only (twai_exec.unit_order), so a block whose other members stand at
their wall slots keeps walking (PKW2's common march). The phalanx is not touched (PH3 latch, twai_phalanx "marches").
Log once per latch "RN1b:". State tac._rn1b. Switch RN1B_ON (False: no "rn1b" key, orders as before). The hook runs
while RN1_ON or RN1B_ON.
"""
import twai_tripwire as TRIP   # P2b tripwires (log only)
RN1_ON = True
RN1_ENEMY_M = 200.0      # the nearest enemy land unit is farther than this from every unit of the group

RN1B_ON = True           # owner 17.11.: new switches on
RN1B_FAR_M = 80.0        # guessed, owner to tune: a goal farther than this is a long way (the latch ends at half of it)
RN1B_MARGIN_S = 20.0     # guessed, owner to tune: run when he could be at the goal less than this after us (or before)
RN1B_HYST_S = 20.0       # guessed, owner to tune: the latch ends when his ETA rises this much above the start rule
RN1B_NO_PHASES = ("advance", "engage", "pursuit")   # fix 02.12.: moves toward him, no race to a slot (latches end)
# ARB7e: with twai_gaitrule.ARB7E_MODE "live" (and ARB5's slot on) the phase pace policy decides; this list is unread


def apply(tac, st, groups, foes):
    if RN1_ON:
        try:
            _apply(tac, st, groups)
        except Exception as e:  # noqa: BLE001
            try:
                tac.log("RN1 error: %s: %s" % (type(e).__name__, e))
            except Exception:  # noqa
                pass
    if RN1B_ON:
        try:
            _apply_b(tac, st, groups)
        except Exception as e:  # noqa: BLE001
            try:
                tac.log("RN1b error: %s: %s" % (type(e).__name__, e))
            except Exception:  # noqa
                pass


def _apply(tac, st, groups):
    if getattr(tac, "phase", None) != "form":
        return
    import twai_defattack as DA
    if not DA.PS.is_field(tac):
        return
    import twai_fatigue as FA
    his = DA.his_units(tac, st)
    by = st.get("by_id") or {u["id"]: u for u in st["units"]}
    n = 0
    for g in groups:
        if g.get("task") not in ("move", None) or g.get("run"):
            continue
        us = [by[x] for x in g.get("units") or [] if x in by]
        if not us:
            continue
        if not any(u.get("kind") == "inf" for u in us):
            continue   # riders and ranged units only walk to their slots in a few seconds anyway (IV3 scene 4: I4)
        if any(DA._d(DA._p(u), DA._p(e)) < RN1_ENEMY_M for u in us for e in his):
            continue
        try:
            fat = getattr(tac, "fatigue", None)
            if fat is not None and FA.group_tired(fat, [u["id"] for u in us]):   # owner 12.12.: half tired, not one
                continue
        except Exception:  # noqa: BLE001
            pass
        g["run"] = True
        n += 1
    s = tac.__dict__.setdefault("_rn1", {"said": False})
    if n and not s["said"]:
        s["said"] = True
        tac.log("RN1: forming phase at a run (%d groups)" % n)


# ---------------------------------------------------------------- RN1b
def _slots(g, st):
    """{uid: (x, z)}: the executor's own slots of move group g (twai_exec.normalize_plan + compute_slots, the same
    layout the executor marches to), {} when they cannot be computed."""
    try:
        import twai_exec as X
        gs = X.normalize_plan({"intent": "", "groups": [g]}, st)[0]
        return X.compute_slots(gs[0], st) if gs and gs[0].get("task") == "move" else {}
    except Exception:  # noqa: BLE001
        return {}


def _goal(g, uid, slots=None):
    """(x, z, "slot"|"goal") of uid's move goal: the executor's slot, else its slot in positions, else the group point
    "to"; None if none."""
    if slots and uid in slots:
        return float(slots[uid][0]), float(slots[uid][1]), "slot"
    p = next((p for p in g.get("positions") or [] if p.get("unit") == uid), None)
    if p is not None:
        return float(p["x"]), float(p["z"]), "slot"
    to = g.get("to")
    if isinstance(to, (list, tuple)) and len(to) == 2:
        return float(to[0]), float(to[1]), "goal"
    return None


def _tired(tac, uid):
    import twai_fatigue as FA
    fat = getattr(tac, "fatigue", None)
    try:
        return fat is not None and (fat.level(uid) or 0) > FA.WALK_ABOVE_LEVEL
    except Exception:  # noqa: BLE001
        return False


def _melee(tac, u, his):
    import twai_noretreat as NR
    if NR.touching(u, his):
        return True
    fat = getattr(tac, "fatigue", None)
    try:
        return bool(fat is not None and fat.in_melee(u["id"]))
    except Exception:  # noqa: BLE001
        return False


def race(tac, u, goal, his):
    """(own ETA, enemy, his ETA, distance) of u's walk to goal against the non-routing enemy nearest to the goal (with
    a known run speed); None without such an enemy or without an own pace."""
    import twai_marchline as MLN
    import twai_noretreat as NR
    d = ((u["x"] - goal[0]) ** 2 + (u["z"] - goal[1]) ** 2) ** 0.5
    v = MLN.speed(tac, tac.__dict__.get("_pkw2") or {"obs": {}}, u)   # walk pace, never the measured run
    if not v or v <= 0:
        return None
    for e in sorted(his, key=lambda e: (((e["x"] - goal[0]) ** 2 + (e["z"] - goal[1]) ** 2) ** 0.5, e["id"])):
        if TRIP.rt(e, "T01-197", "twai_formrun.race"):
            continue
        r = NR.speed(tac, e)
        if r and r > 0:
            de = ((e["x"] - goal[0]) ** 2 + (e["z"] - goal[1]) ** 2) ** 0.5
            return d / v, e, de / r, d
    return None


def _apply_b(tac, st, groups):
    S = tac.__dict__.setdefault("_rn1b", {})
    import twai_defattack as DA
    blocked = __import__("twai_gaitrule").u_run_blocked(tac, st, RN1B_NO_PHASES)   # ARB7e: the phase pace policy
    if st.get("phase") == "deploy" or not DA.PS.is_field(tac) or blocked:
        S.clear()
        return
    import twai_arbiter as ARB
    import twai_tactics as T
    his = DA.his_units(tac, st)
    by = st.get("by_id") or {u["id"]: u for u in st["units"]}
    seen = set()
    for g in groups:
        if g.get("task") != "move":
            continue
        cls = ARB.owner_of(g.get("name"))[1]
        if cls in ("exit", "skirmish"):
            continue
        if g.get("run"):
            seen.update(x for x in g.get("units") or [] if x in S)   # runs anyway: the latch stays, no new log
            continue
        runs, slots = [], None
        for uid in g.get("units") or []:
            u = by.get(uid)
            if u is None or u.get("kind") != "inf" or u.get("general"):
                continue
            if T.is_missile(tac.db.role_of(u)) and (cls == "safety" or uid in (getattr(tac, "skirm", None) or {})):
                continue   # a missile unit in a missile job keeps that job's pace
            if _tired(tac, uid) or _melee(tac, u, his):
                continue
            if slots is None:
                slots = _slots(g, st)
            goal = _goal(g, uid, slots)
            if goal is None:
                continue
            r = race(tac, u, goal, his)
            if r is None:
                continue
            own, e, eta, d = r
            if uid in S:
                keep = d > RN1B_FAR_M / 2.0 and eta < own + RN1B_MARGIN_S + RN1B_HYST_S
            else:
                keep = d > RN1B_FAR_M and eta < own + RN1B_MARGIN_S
                if keep:
                    S[uid] = {"t": st.get("tick"), "foe": e["id"]}
                    tac.log("RN1b: %s runs to its %s (%d m, own ETA %d s vs %s %d s)" % (
                        uid, goal[2], round(d), round(own), e["id"], round(eta)))
            if keep:
                runs.append(uid)
                seen.add(uid)
        if runs:
            g["rn1b"] = runs
    for uid in [x for x in S if x not in seen]:
        S.pop(uid, None)
