"""twai_z15row.py - ZR1: Z15b made visible as a ladder row (rebuild package 11, stage 1, log only).

Why: ARCHITECTURE_TARGET section 12 (owner answers A6 and H of 04.12.2026), CRITIC_2 (Z15b fires at 60 m and at
80 m in the cavalry cycle and was invisible to the ladder). Z15b (G15) turns a rider that cannot outrun a charging
enemy rider to fight it, in two executor branches: the keep_range reflex of Executor.unit_order (catcher within
NO_EVADE_M, 60 m: "fight") and Executor.cycle_order (catcher within NO_EVADE_M + 20, 80 m: the pull out is cancelled
or the rider stays in melee: "stay"). Stage 1 publishes that decision as the executor stage row "Z15b" of the
ladder (twai_ladder.EXEC, twai_ladder.note into tac._rx) and logs it. The executor still decides with its own values
(owner H: riders keep 60 m; the 30 m / 20 m band is for foot missiles only and comes with ZR2). Owner A6: B5 evade,
B7 own slot defence and B8 retarget stay in the executor; ZR1 logs them, so the shadow diff sees them.

Rules (switch ZR1_ON, field battles only, st["pa1_field"]):
1. `rec(ex, st, uid, case, row, foe, radius)`: executor hook. Puts the decision into a buffer for this tick (ex._zr1q;
   the executor has no tactician). Cases: Z15b (fight, stay), B5 (evade, lure), B7 (defend), B8 (retarget, hold).
2. `flush(tac, ex, st)`: Commander.tick right after ex.step. A Z15b decision goes to twai_ladder.note(tac, uid,
   "Z15b", row, now) (until = now: the executor decides it every tick). Every decision gets one "ZR1:" line when its
   (row, foe) changes, at most once per unit and case per ZR1_LOG_S s; a "ZR1: exec rows" count line at most every
   ZR1_SUM_S s.
3. Changes no order, no executor memory (m["retreat"], m["cyc"]) and no status text. Never raises.
ZR2 (rebuild package 23, stage 2, owner A6 and H; switch ZR2_ON): the ladder's Z15b row decides and the executor
reads the verdict. `verdict(ex, st, u, catcher, row)` is called in both Executor branches right after the executor
found its own catcher (unit_order 60 m "fight", cycle_order 80 m "stay") and returns the catcher the unit turns to or
stays with, or None. Riders and every unit that is no foot missile keep today's catcher (H: 60 m and 80 m). Foot
missiles (kind inf or ranged with TP1b's roles from the tactician's unit data st["pj2_db"]; no unit data: today's
catcher) get the owner band of LAD2 (band(): TP1_TURN_M 20 m, LAD2_RUN_M 30 m): turn under 20 m, run over 30 m, keep
the last choice between (no choice within ZR2_KEEP_S: run, it came in running). None lets the executor's B5 evade run
it (m["retreat"] True); a fight sets m["retreat"] False as before, so the executor memory follows the verdict. Active
only while the ladder runs (twai_ladder.on: LAD1 on, field battle). A foot verdict gives the ZR1 row its band radius;
flush logs "ZR2:" once per (choice, catcher) change, at most once per unit per ZR2_LOG_S s. Errors: today's catcher,
one "ZR2 error" line per battle.
ZR1 fix 09.12. (village sim Beneventum, A1.10; switch ZR1_DRY_ON): a foot missile unit with no ammunition left on a
shoot order (attack in fire mode with keep_range_m, e.g. VIL4b) walked in to its target, the B5 evade pulled it back
past the shoot range, the shoot order came again: attack / move every few seconds. `dry_hold(ex, u, g, nearest, kr)`
(hook at the top of the executor's keep_range reflex) holds such a unit where it stands while no enemy is within
keep_range_m and it does not evade already (B5 runs as before when an enemy comes closer). Not in melee groups.
Logs "ZR1:", "ZR2:". State tac._zr1, ex._zr1q, ex._zr2. No import of twai_tactics or twai_exec at module level
(twai_exec imports this).
"""
import math
import sys

ZR1_ON = True
ZR1_LOG_S = 10    # chosen (as the ARB5 shadow lines): one line per unit and case at most this often
ZR1_SUM_S = 60    # chosen (as LAD1): one "ZR1: exec rows" count line at most this often
ZR1_DRY_ON = True   # ZR1 fix 09.12.: a dry foot missile on a shoot order holds instead of walking in (off: as before)
ZR2_ON = True
ZR2_KEEP_S = 5    # chosen: a foot missile's last band choice counts this long (the executor decides every tick)
ZR2_LOG_S = 10    # chosen (as ZR1): one "ZR2:" line per unit at most this often
MISSILE_FOOT = ("missile_inf", "javelin_inf")   # foot missiles of owner H: TP1b's roles (twai_turnchaser.MISSILE_FOOT)
ZR2_TEXT = {"fight": "foot missile turns on catcher", "run": "foot missile runs from catcher"}
CASES = {"Z15b": ("fight", "stay"), "B5": ("evade", "lure"), "B7": ("defend",), "B8": ("retarget", "hold")}
TEXT = {("Z15b", "fight"): "Z15b turns to fight catcher", ("Z15b", "stay"): "Z15b keeps the melee (no pull out), catcher",
        ("B5", "evade"): "B5 evades", ("B5", "lure"): "B5 lures away", ("B7", "defend"): "B7 defends its slot against",
        ("B8", "retarget"): "B8 target lost, retargets to", ("B8", "hold"): "B8 target lost, holds"}


def _mod(name):
    return sys.modules.get(name) or __import__(name)


def dry_hold(ex, u, g, nearest, kr):
    """ZR1 fix 09.12.: ("halt",) for a ranged foot unit without ammunition on a fire attack with keep_range_m while no
    enemy is within kr and no evade runs; else None (the executor as before). Never raises."""
    try:
        if not ZR1_DRY_ON or not kr or g.get("task") != "attack" or g.get("melee") or u.get("kind") != "ranged":
            return None
        ammo = u.get("ammo")
        if ammo is None or ammo > 0 or nearest is None:
            return None
        if math.hypot(u["x"] - nearest["x"], u["z"] - nearest["z"]) < kr or (ex.mem.get(u["id"]) or {}).get("retreat"):
            return None
        ex.status[u["id"]] = "ZR1 fix: holds, no ammunition for the shoot order on %s" % g.get("target")
        return ("halt",)
    except Exception:  # noqa: BLE001
        return None


def rec(ex, st, uid, case, row, foe=None, radius=None):
    """Executor hook: records the decision of unit uid for this tick (ex._zr1q). Field only. Never raises."""
    try:
        if not ZR1_ON or ex is None or not st or not st.get("pa1_field"):
            return
        now = st.get("tick")
        q = ex.__dict__.get("_zr1q")
        if q is None or q.get("tick") != now:
            q = ex.__dict__["_zr1q"] = {"tick": now, "ev": {}}
        if case == "B5":
            row = "lure" if str((ex.status or {}).get(uid) or "").startswith("lures") else "evade"
        if case == "Z15b":   # ZR2: a foot missile's band verdict this tick gives the row its radius (20 m or 30 m)
            z2 = ex.__dict__.get("_zr2")
            v = z2["ev"].get(uid) if z2 is not None and z2.get("evt") == now else None
            radius = v[3] if v is not None and v[0] == "fight" else radius
        q["ev"][(uid, case)] = (row, foe, radius)
    except Exception:  # noqa: BLE001
        pass


def _mem(tac, now):
    m = tac.__dict__.get("_zr1")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = tac.__dict__["_zr1"] = {"tick": None, "said": {}, "n": {}, "sum": now, "err": False}
    m["tick"] = now
    return m


def _log(tac, text):
    try:
        tac.log(text)
    except Exception:  # noqa: BLE001
        pass


def _dist(a, b):
    return math.hypot(float(a["x"]) - float(b["x"]), float(a["z"]) - float(b["z"]))


def _line(ex, st, uid, case, row, foe, radius):
    by = st.get("by_id") or {}
    u, e = by.get(uid), by.get(foe) if foe else None
    txt = "ZR1: t=%s %s %s" % (st.get("tick"), uid, TEXT.get((case, row), "%s %s" % (case, row)))
    if foe:
        txt += " %s" % foe
    if u is not None and e is not None:
        txt += " at %.0f m" % _dist(u, e)
    if case == "Z15b":
        su, se = (ex.speeds or {}).get(uid) or (None,), (ex.speeds or {}).get(foe) or (None, None)
        run, charge = su[0] if su else None, se[1] if len(se) > 1 else None
        txt += " (radius %s m, it charges %s, we run %s; %s)" % (
            "%.0f" % radius if radius is not None else "?", "?" if charge is None else charge, "?" if run is None else run,
            "ladder decides (ZR2)" if on(st) else "executor decides")
    return txt


def flush(tac, ex, st):
    """Commander.tick after ex.step: Z15b to the ladder (tac._rx), the rate-limited "ZR1:" lines (ZR1_ON) and the
    "ZR2:" lines of this tick's band verdicts (ZR2_ON). Never raises."""
    try:
        if tac is None or ex is None or not st or not st.get("pa1_field"):
            return
    except Exception:  # noqa: BLE001
        return
    if ZR1_ON:
        _flush1(tac, ex, st)
    if ZR2_ON:
        _flush2(tac, ex, st)


def _flush1(tac, ex, st):
    """ZR1 part of flush. Never raises."""
    try:
        now = st.get("tick")
        q = ex.__dict__.get("_zr1q")
        ev = q.get("ev") if q is not None and q.get("tick") == now else None
        m = _mem(tac, now)
        if ev:
            LAD = _mod("twai_ladder")
            for (uid, case), (row, foe, radius) in sorted(ev.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
                if case == "Z15b":
                    LAD.note(tac, uid, "Z15b", row, now)
                k = "%s %s" % (case, row)
                m["n"][k] = m["n"].get(k, 0) + 1
                last = m["said"].get((uid, case))
                key = (row, foe)
                if last is not None and (last[0] == key or (now is not None and last[1] is not None
                                                             and now - last[1] < ZR1_LOG_S)):
                    continue
                m["said"][(uid, case)] = (key, now)
                _log(tac, _line(ex, st, uid, case, row, foe, radius))
            ev.clear()
        if m["n"] and now is not None and (m["sum"] is None or now - m["sum"] >= ZR1_SUM_S):
            _log(tac, "ZR1: exec rows t=%s (unit ticks since the last count, executor decides): %s" % (
                now, ", ".join("%s %d" % (k, v) for k, v in sorted(m["n"].items()))))
            m["n"], m["sum"] = {}, now
    except Exception as e:  # noqa: BLE001
        try:
            m = tac.__dict__.get("_zr1") or {}
            if not m.get("err"):
                m["err"] = True
                _log(tac, "ZR1 error: %s: %s, orders unchanged" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass


# ---------------------------------------------------------------- ZR2: the ladder decides Z15b (stage 2)

def on(st):
    """ZR2 decides this tick: switch on, field battle and the ladder runs (twai_ladder.on: LAD1 on, field)."""
    try:
        return bool(ZR2_ON and st and st.get("pa1_field") and _mod("twai_ladder").on(st))
    except Exception:  # noqa: BLE001
        return False


def band():
    """(turn, run) of owner H for foot missiles, the values the post stage uses for TP1b: TP1's turn gap
    (twai_turnchaser.TP1_TURN_M, 20 m) and LAD2's run gap (twai_ladrules.LAD2_RUN_M, 30 m)."""
    turn, run = 20.0, 30.0
    try:
        turn = float(_mod("twai_turnchaser").TP1_TURN_M)
    except Exception:  # noqa: BLE001
        pass
    try:
        run = float(_mod("twai_ladrules").LAD2_RUN_M)
    except Exception:  # noqa: BLE001
        pass
    return turn, run


def foot_missile(u, st):
    """H: own foot missile (kind inf or ranged and a TP1b role in the tactician's unit data st["pj2_db"]). Riders,
    elephants, chariots and units without unit data are no foot missiles (today's Z15b radius). Never raises."""
    try:
        db = (st or {}).get("pj2_db")
        if db is None or u.get("kind") not in ("inf", "ranged"):
            return False
        return db.role_of(u) in MISSILE_FOOT
    except Exception:  # noqa: BLE001
        return False


def _mem2(ex, now):
    m = ex.__dict__.get("_zr2")
    if m is None or (now is not None and m.get("tick") is not None and now < m["tick"]):   # a new battle
        m = ex.__dict__["_zr2"] = {"tick": None, "last": {}, "ev": {}, "evt": None, "said": {}, "err": None,
                                   "told": False}
    m["tick"] = now
    if m["evt"] != now:
        m["ev"], m["evt"] = {}, now
    return m


def verdict(ex, st, u, catcher, row):
    """Executor hook (both Z15b branches): the ladder's Z15b verdict for unit u. catcher = the executor's own catcher
    (unit_order: within NO_EVADE_M, row "fight"; cycle_order: within NO_EVADE_M + 20, row "stay"). Returns the catcher
    the unit turns to or stays with, or None (a foot missile runs: the executor's B5 evade). Never raises: today's
    catcher when ZR2 is off, the ladder does not run, the unit is no foot missile, or on an error."""
    try:
        if catcher is None or not on(st) or not foot_missile(u, st):
            return catcher
        now = st.get("tick")
        m = _mem2(ex, now)
        turn, run = band()
        d = _dist(u, catcher)
        uid = u["id"]
        last = m["last"].get(uid)
        prev = last[0] if last is not None and now is not None and last[2] is not None \
            and 0 <= now - last[2] <= ZR2_KEEP_S else None
        if d < turn:
            choice, radius, why = "fight", turn, "under %.0f m" % turn
        elif d > run:
            choice, radius, why = "run", run, "over %.0f m, turns under %.0f m" % (run, turn)
        else:
            choice, radius = prev or "run", run
            why = "%.0f to %.0f m band, keeps its %s" % (turn, run, "turn" if choice == "fight" else "run")
        m["last"][uid] = (choice, catcher["id"], now)
        m["ev"][uid] = (choice, catcher["id"], d, radius, why, row)
        return catcher if choice == "fight" else None
    except Exception as e:  # noqa: BLE001
        try:
            m = ex.__dict__.get("_zr2")
            if m is not None and not m.get("err"):
                m["err"] = "%s: %s" % (type(e).__name__, e)
        except Exception:  # noqa: BLE001
            pass
        return catcher


def _flush2(tac, ex, st):
    """ZR2 part of flush: one "ZR2:" line per (choice, catcher) change of a foot missile, at most once per unit per
    ZR2_LOG_S s; one "ZR2 error" line per battle. Never raises."""
    try:
        now = st.get("tick")
        m = ex.__dict__.get("_zr2")
        if m is None:
            return
        if m.get("err") and not m.get("told"):
            m["told"] = True
            _log(tac, "ZR2 error: %s, today's Z15b decision kept" % m["err"])
        if m.get("evt") != now:
            return
        for uid, (choice, foe, d, radius, why, _row) in sorted(m["ev"].items()):
            last = m["said"].get(uid)
            key = (choice, foe)
            if last is not None and (last[0] == key or (now is not None and last[1] is not None
                                                         and now - last[1] < ZR2_LOG_S)):
                continue
            m["said"][uid] = (key, now)
            su, se = (ex.speeds or {}).get(uid) or (None,), (ex.speeds or {}).get(foe) or (None, None)
            _log(tac, "ZR2: t=%s %s %s %s at %.0f m (%s; it charges %s, we run %s; ladder decides, owner H)" % (
                now, uid, ZR2_TEXT.get(choice, choice), foe, d, why,
                "?" if len(se) < 2 or se[1] is None else se[1], "?" if not su or su[0] is None else su[0]))
    except Exception as e:  # noqa: BLE001
        try:
            m = ex.__dict__.get("_zr2")
            if m is not None and not m.get("told"):
                m["told"] = True
                _log(tac, "ZR2 error: %s: %s, today's Z15b decision kept" % (type(e).__name__, e))
        except Exception:  # noqa: BLE001
            pass
