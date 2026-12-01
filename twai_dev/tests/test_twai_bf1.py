"""test_twai_bf1.py - BF1 (twai_bindfirst.py, owner 24.11., game test 20261124_000650): one unit binds a spear or pike
front, the next walks round; never two own units frontally on one spear or pike front; no idle wait in front of it.
Part A drives Tactician.step and the executor over 70 ticks on the end scene of the game (the rallied pikes E1.2 stand
free in front of A1.2 Pedites, A1.3 Principes, line 2 A1.4 Hastati and the missile rider A1.5 without javelins) and
moves every unit a few metres towards its order each tick. Part B is the same scene with the switch off (the old
stall). Part C checks single rules on built groups. Types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_bf1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import math
import os
import sys

import twai_arbclaim as ARB
import twai_bindfirst as BF
import twai_exec as X
import twai_linefront as LF
import twai_pikes as PK
import twai_pikefront as PF
import twai_tactics as T

PF.PIKE1_ON = False   # PIKE1 (owner 26.11.): on pikes the binder never goes in; this test keeps the BF1 rules of 24.11.

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
TY = {"A1.1": "Rom_General", "A1.2": "Rom_Pedites_Extraordinarii_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
      "A1.4": "Rom_Hastati_Early_Allied", "A1.5": "AOR_9_Campanian_Cav", "E1.2": "Gre_Bronze_Shield_Pike",
      "E1.3": "AOR_10_Greek_Colonist_Levies", "A1.6": "Rom_Hastati_Early_Allied"}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_right"}


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, men=120, ammo=None, b=None):
    typ = TY[uid]
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": b if b is not None else (0.0 if uid[0] == "A" else 180.0), "men": men, "routing": False,
            "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1", "width": 40.0, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
            "ability": None}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, us, roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = dict(roles or ROLES)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in us}
    t.notes, t.tick = {}, 1
    return t


def game_units():
    """The end scene (00:20:38): line 1 A1.2 (phalanx block) and A1.3, line 2 A1.4 behind, the rider A1.5 on the right
    wing without javelins, the rallied pikes E1.2 110 m out facing the line."""
    return [unit("A1.1", -40, -70, 70), unit("A1.2", -20, 0, 99), unit("A1.3", 25, 0, 115),
            unit("A1.4", 0, -45, 119), unit("A1.5", 90, -30, 59, 0.0), unit("E1.2", 0, 110, 120)]


def _mv(u, to, v):
    dx, dz = to[0] - u["x"], to[1] - u["z"]
    n = math.hypot(dx, dz)
    if n >= 0.5:
        s = min(v, n)
        u["x"], u["z"] = u["x"] + dx / n * s, u["z"] + dz / n * s
        u["bearing"] = math.degrees(math.atan2(dx, dz)) % 360


def run(on, ticks=70, phase="engage"):
    """Tactician + executor; each own unit moves towards its order (foot 1.5 / 3 m/s, riders 3.5 / 7 m/s)."""
    BF.BF1_ON = on
    us, logs, rows = game_units(), [], []
    t = tactician(logs, us)
    t.phase = phase
    ex = X.Executor()
    try:
        for k in range(1, ticks + 1):
            st = scene(k, us)
            plan, _ab = t.step(st)
            if plan:
                ex.set_plan(plan, st)
            o = ex.step(st)
            gof = {u: g for g in t.last_groups for u in g["units"]}
            rows.append({"k": k, "o": dict(o), "g": {u: dict(g) for u, g in gof.items()},
                         "pos": {u["id"]: (u["x"], u["z"]) for u in us}, "pin": dict(st.get("pk1_pinned") or {}),
                         "idle": {u["id"]: t.idle_for(u["id"]) for u in us if u["side"] == "A"},
                         "tasks": copy.deepcopy((getattr(t, "board", None) or {}).get("tasks") or [])})
            for u in us:
                od = o.get(u["id"]) if u["side"] == "A" else None
                fast = u["kind"] == "cav"
                if od and od[0] == "move":
                    _mv(u, (od[1], od[2]), (7 if od[3] == "run" else 3.5) if fast else (3 if od[3] == "run" else 1.5))
                elif od and od[0] == "attack":
                    tg = st["by_id"].get(od[1])
                    if tg and math.hypot(tg["x"] - u["x"], tg["z"] - u["z"]) > 20:
                        _mv(u, (tg["x"], tg["z"]), 7 if fast else 3)
    finally:
        BF.BF1_ON = True
    return t, rows, logs


def front(row, uid, eid="E1.2"):
    a, e = row["pos"][uid], row["pos"][eid]
    return PK._front({"x": e[0], "z": e[1], "bearing": 180.0}, {"x": a[0], "z": a[1]})


def dist(row, uid, eid="E1.2"):
    a, e = row["pos"][uid], row["pos"][eid]
    return math.hypot(a[0] - e[0], a[1] - e[1])


# ---------------------------------------------------------------- A: game scene, switch on
print("--- A. game scene 20261124_000650 (rallied pikes E1.2 free in front of the line), BF1 on")
t, rows, logs = run(True)
bf = [s for s in logs if s.startswith("BF1:")]
first = next((s for s in bf if " pins the pikes E1.2" in s or " binds " in s), "")
binder = first.split()[2] if first else None
check("A1: one BF1 binder on E1.2, a line 1 foot unit (never a rider)",
      binder in ("A1.2", "A1.3") and any(("BF1: line1 %s" % binder) in s or "BF1: line1 A1.3" in s for s in bf), bf[:4])
bnd = [r for r in rows if any(str((r["g"].get(u) or {}).get("name") or "").startswith("BF1 bind") for u in r["g"])]
bid = next((u for u in ("A1.2", "A1.3") if bnd and str((bnd[0]["g"].get(u) or {}).get("name") or "").startswith("BF1")), None)
pinned = next((r["k"] for r in rows if bid and r["pin"].get("E1.2") == bid), None)
pre = [str((r["g"].get(bid) or {}).get("name") or "") for r in rows if pinned and 3 <= r["k"] < pinned]
check("A2: the binder first walks to the PK2 spot (BF1 pin) and pins, the bind comes with or after the pin",
      pinned is not None and bnd and bnd[0]["k"] >= pinned and pre and all(n.startswith("BF1 pin") for n in pre),
      (bid, pinned, bnd[0]["k"] if bnd else None, sorted(set(pre))))
arc = next((r["k"] for r in rows if str((r["g"].get("A1.5") or {}).get("name") or "") == "BF1 flank A1.5"), None)
halts = [r["k"] for r in rows if r["k"] < (arc or 0) and (r["o"].get("A1.5") or ("",))[0] == "halt"]
check("A3: the flanker A1.5 never halts: it walks to its waiting point beside the binder, the walk round starts at the pin",
      arc is not None and pinned is not None and abs(arc - pinned) <= 1 and not halts, (arc, pinned, halts[:5]))
check("A4: the binder goes in at most %d s after the flanker started (bind and flank close in time)" % BF.BF1_BIND_MAX_S,
      bnd and arc is not None and bnd[0]["k"] - arc <= BF.BF1_BIND_MAX_S + 1, (arc, bnd[0]["k"] if bnd else None))
two = [r["k"] for r in rows if sum(1 for u in ("A1.2", "A1.3", "A1.4") if (r["o"].get(u) or ("",))[0] == "attack"
                                   and r["o"][u][1] == "E1.2" and front(r, u) and dist(r, u) > T.CONTACT) > 1]
check("A5: never two own foot units frontally on the pikes E1.2 in the same tick", not two, two[:5])


def standing(rows, logs_):
    """Longest stand (moved under 4 m in 15 s) of A1.2..A1.5 within 150 m of the free pikes E1.2; the binder pinning
    at its spot has a job."""
    worst = (0, "")
    for u in ("A1.2", "A1.3", "A1.4", "A1.5"):
        run_ = 0
        for i, r in enumerate(rows):
            free = all(dist(r, a) > T.CONTACT * 1.4 for a in ("A1.2", "A1.3", "A1.4", "A1.5"))
            pin = str((r["g"].get(u) or {}).get("name") or "").startswith("BF1 pin")
            still = i >= 15 and math.hypot(r["pos"][u][0] - rows[i - 15]["pos"][u][0],
                                           r["pos"][u][1] - rows[i - 15]["pos"][u][1]) < 4
            run_ = run_ + 1 if (free and still and not pin and dist(r, u) <= BF.BF1_REACH_M) else 0
            worst = max(worst, (run_ + 15 if run_ else 0, u))
    return worst


st_on = standing(rows, logs)
check("A6: no own unit stands 15 s or more in front of the free pikes, no idle pairing block on E1.2",
      st_on[0] < 15 and not any("pairing with E1.2 blocked" in s for s in logs), st_on)
bad = [r["k"] for r in rows if (r["o"].get("A1.5") or ("",))[0] == "attack" and r["o"]["A1.5"][1] == "E1.2"
       and front(r, "A1.5")]
check("A7: the rider A1.5 never attacks E1.2 from its front sector", not bad, bad[:5])
states = [x.get("state") for r in rows for x in r["tasks"] if x.get("by") == "BF1" and x.get("enemy") == "E1.2"]
task = next((x for r in rows for x in r["tasks"] if x.get("by") == "BF1"), {})
check("A8: board task (CMD1 extension): line1 binds E1.2, A1.5 walks round, binding then flanking",
      task.get("formation") == "line1" and task.get("binder") in ("A1.2", "A1.3") and "A1.5" in task.get("flankers", [])
      and "binding" in states and "flanking" in states, (task, sorted(set(states))))
check("A9: the bind held and the flank landed: case done",
      any(s.startswith("BF1: E1.2 done (A1.5 hit its flank") for s in logs), bf[-3:])
tp, rowsp, logsp = run(True, phase="pursuit")
check("A10: the same in phase pursuit (as in the game from 00:19:23): pin, bind, the flank lands",
      any(" pins the pikes E1.2" in s for s in logsp) and any(" binds E1.2, A1.5 walks round" in s for s in logsp)
      and any(s.startswith("BF1: E1.2 done (A1.5 hit its flank") for s in logsp),
      [s for s in logsp if s.startswith("BF1")][:6])

# ---------------------------------------------------------------- B: the same scene, switch off
print("--- B. the same scene with BF1 off (the old stall)")
t0, rows0, logs0 = run(False)
check("B1: switch off: no BF1 group, log or board task (old behaviour)",
      not any(str(g.get("name") or "").startswith("BF1") for r in rows0 for g in r["g"].values())
      and not any(s.startswith("BF1") for s in logs0) and not any(r["tasks"] for r in rows0))
check("B2: switch off: the old stall (PK1 holds off, idle pairing block, A1.5 waits facing the free pikes)",
      any("pairing with E1.2 blocked" in s for s in logs0) and any("A1.5 waits facing E1.2" in s for s in logs0)
      and not any(dist(r, "A1.3") < T.CONTACT + 2 or dist(r, "A1.2") < T.CONTACT + 2 for r in rows0[:45]))


# ---------------------------------------------------------------- C: single rules on built groups
def tick(t, st, groups):
    t.tick = st["tick"]
    t.observe(st)
    gs = copy.deepcopy(groups)
    foes = t.foes(st)
    PK.apply(t, st, gs, foes)
    BF.apply(t, st, gs, foes)
    return {u: g for g in gs for u in g["units"]}


def att(uid, tgt, **kw):
    g = {"name": "Pair %s" % uid, "units": [uid], "task": "attack", "target": tgt, "run": True}
    g.update(kw)
    return g


print("--- C. single rules")
# C1/C2: the end scene (00:25:54 to 00:26:06): line 2 A1.4 stays in melee with the pikes' front (NR1, its group is
# "Line 2"), then PR1 sends A1.3 at them frontally too; PK1 made A1.3 a holder 14 m off (BACK, DG1, men lost)
us = [unit("A1.1", -60, -80, 70), unit("A1.3", 20, 75), unit("A1.4", -5, 88), unit("E1.2", 0, 110)]
out = {}
for on in (True, False):
    BF.BF1_ON = on
    tt = tactician([], us)
    for k in (5, 6):
        out[on] = tick(tt, scene(k, copy.deepcopy(us)), [att("A1.3", "E1.2"), {"name": "Line 2", "units": ["A1.4"],
                                                                                "task": "halt"}])
BF.BF1_ON = True
g = out[True].get("A1.3") or {}
check("C1: A1.4 already binds the pikes' front: A1.3 walks round (BF1 flank, attack_from flank), no second front",
      g.get("name") == "BF1 flank A1.3" and g.get("attack_from") == "flank" and g.get("target") == "E1.2", g)
g0 = out[False].get("A1.3") or {}
check("C2: switch off: the old PK1 holder in front of the pikes (no BF1 group)",
      str(g0.get("name") or "").startswith("PK1 ") and not g0.get("attack_from"), g0)

# C3: plain spears E1.3 free, A1.3 and A1.4 both attack it frontally: one keeps the front, the other waits
us = [unit("A1.1", -60, -80, 70), unit("A1.3", 10, 20), unit("A1.4", -30, 25), unit("E1.3", 0, 110)]
tt = tactician([], us, {"A1.1": "general", "A1.3": "line1", "A1.4": "line1"})
gf = tick(tt, scene(5, copy.deepcopy(us)), [att("A1.3", "E1.3"), att("A1.4", "E1.3")])
fr = [u for u in ("A1.3", "A1.4") if (gf.get(u) or {}).get("task") == "attack" and not (gf.get(u) or {}).get("attack_from")]
wt = [u for u in ("A1.3", "A1.4") if str((gf.get(u) or {}).get("name") or "").startswith("BF1 wait")]
check("C3: plain spears: exactly one frontal attacker, the other waits beside the front until the bind",
      len(fr) == 1 and len(wt) == 1, gf)

# C4: a phalanx extra on bound pikes never walks round: it waits
us = [unit("A1.1", -60, -80, 70), unit("A1.2", 25, 60), unit("A1.4", -5, 88), unit("E1.2", 0, 110)]
tt = tactician([], us, {"A1.1": "general", "A1.2": "line1", "A1.4": "line2"})
gf = tick(tt, scene(5, copy.deepcopy(us)), [att("A1.2", "E1.2"), att("A1.4", "E1.2")])
check("C4: a phalanx (A1.2 Pedites) behind a bound front waits, it gets no walk round",
      str((gf.get("A1.2") or {}).get("name") or "").startswith("BF1 wait"), gf.get("A1.2"))


# C5/C6/C7: lone binder on pikes (no flanker free): pin only, a bind only on wavering or clearly weaker pikes
class H1:
    def __init__(self, lv):
        self.lv = lv

    def level(self, uid):
        return self.lv.get(uid, 0)

    def note(self, uid):
        return ""


def lone(level=0, emen=120, ticks=10):
    us = [unit("A1.1", -60, -120, 70), unit("A1.3", 0, 40, 115), unit("E1.2", 0, 110, emen)]
    tt = tactician([], us, {"A1.1": "general", "A1.3": "line1"})
    tt.h1 = H1({"E1.2": level})
    gf = {}
    for k in range(1, ticks + 1):
        tt.idle_since["A1.3"] = k - 20   # stood idle in front of the free pikes
        gf = tick(tt, scene(k, copy.deepcopy(us)), [{"name": "Line 1", "units": ["A1.3"], "task": "halt"}])
    return gf.get("A1.3") or {}, tt


g, tt = lone()
check("C5: no flanker free, steady pikes: the idle A1.3 becomes the binder and only pins (BF1 pin, no attack)",
      str(g.get("name") or "").startswith("BF1 pin") and g.get("task") == "move", g)
g, _ = lone(level=4)
check("C6: no flanker free, wavering pikes (H1 level 4): the binder goes in alone (BF1 bind)",
      g.get("name") == "BF1 bind A1.3" and g.get("target") == "E1.2", g)
g, _ = lone(emen=30)
check("C7: no flanker free, pikes with less than half its power: the binder goes in alone",
      g.get("name") == "BF1 bind A1.3", g)

# C8: PK1 yields a pike BF1 owns; LF1 does not pull a BF1 unit back; the claim class is PK1's "shape"
g, tt = lone()
st = scene(11, [unit("A1.1", -60, -120, 70), unit("A1.3", 0, 60, 115), unit("E1.2", 0, 110)])
gs = [att("A1.3", "E1.2")]
tt.observe(st)
PK.apply(tt, st, gs, tt.foes(st))
check("C8: PK1 yields the pikes BF1 owns (no PK1 state, no PK1 group); LF1 skips the BF1 unit",
      BF.owns(tt, "E1.2") and PK._state(tt, "E1.2") is None and not any(x["name"].startswith("PK1") for x in gs)
      and LF._bf1(tt, "A1.3", "Line 1") and not LF._bf1(tt, "A1.9", "Line 1"), PK._state(tt, "E1.2"))
check("C9: ARB1: BF1 groups are class shape (as PK1, H2, PR2), no new class",
      ARB.cls_of("BF1")[:2] == ("shape", 50) and ARB.cls_of("BF1 bind A1.3")[0] == "shape", ARB.cls_of("BF1"))

# C10/C11: binder and flanker by the CMD1 board: line 1 binds, line 2 walks round; a rider never binds
us = [unit("A1.1", -60, -120, 70), unit("A1.3", 30, 40, 80), unit("A1.4", -10, 30, 150), unit("A1.5", 120, 20, 59, 0.0),
      unit("E1.2", 0, 110)]
tt = tactician([], us, {"A1.1": "general", "A1.3": "line1", "A1.4": "line2", "A1.5": "hammer_right"})
c = {}
for k in range(1, 11):
    tt.board = {"tick": k, "formations": {"line1": {"members": ["A1.3"]}, "line2": {"members": ["A1.4"]},
                                          "cavalry": {"members": ["A1.5"]}, "general": {"members": ["A1.1"]}}}
    tt.idle_since["A1.3"] = k - 20   # line 1 stood idle in front of the free pikes
    gf = tick(tt, scene(k, copy.deepcopy(us)), [{"name": "Line 1", "units": ["A1.3"], "task": "halt"},
                                                {"name": "Line 2", "units": ["A1.4"], "task": "halt"},
                                                {"name": "Hammer A1.5", "units": ["A1.5"], "task": "halt"}])
    c = c or dict(tt._bf1["cases"].get("E1.2") or {})
check("C10: with the board, line 1 A1.3 binds although line 2 A1.4 has more men; A1.4 walks round before the rider",
      c.get("b") == "A1.3" and (c.get("f") or [None])[0] == "A1.4", c)
us = [unit("A1.1", -60, -120, 70), unit("A1.5", 0, 40, 59, 0.0), unit("E1.2", 0, 110)]
tt = tactician([], us, {"A1.1": "general", "A1.5": "hammer_right"})
tt.idle_since["A1.5"] = -20
gf = tick(tt, scene(5, copy.deepcopy(us)), [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "halt"}])
check("C11: a rider alone in front of the free pikes never becomes a binder",
      not (tt._bf1["cases"].get("E1.2") or {}) and not str((gf.get("A1.5") or {}).get("name") or "").startswith("BF1"),
      tt._bf1["cases"])

# C12: fast forward (SPD1, 4 ticks per step): the board of the last step (4 ticks old) is still read, as in
# twai_cmdline; at 1 tick per step the same board is stale, and at fast forward a board 3 steps old too
tt = tactician([], [])
tt.board = {"tick": 36, "formations": {"line1": {"members": ["A1.3"]}}}
slow = BF._board(tt, 40)
tt._spd1 = {"ticks": [28, 32, 36, 40], "same": 0}
fast, old = BF._board(tt, 40), BF._board(tt, 48)
check("C12: fast forward: a board one step (4 ticks) old is read; at 1 tick per step or 3 steps old it is stale",
      fast is not None and slow is None and old is None, (fast, slow, old))

# C13: the second flanker goes through the pool filter: an extra frontal attacker on a CMD5a loan never walks round
# (BF1 alone, without PK1's own flanker choice)
us = [unit("A1.1", -60, -120, 70), unit("A1.3", 0, 40, 115), unit("A1.4", -40, 40, 150), unit("A1.6", 40, 45),
      unit("E1.2", 0, 110)]
c13 = {}
for lent in (False, True):
    tt = tactician([], us, {"A1.1": "general", "A1.3": "line1", "A1.4": "line2", "A1.6": "reserve"})
    if lent:
        tt._cmd5 = {"loans": {"A1.6": {"unit": "A1.9", "task": "help"}}}
    for k in range(1, 6):
        tt.board = {"tick": k, "formations": {"line1": {"members": ["A1.3"]}, "line2": {"members": ["A1.4"]},
                                              "reserve": {"members": ["A1.6"]}, "general": {"members": ["A1.1"]}}}
        st = scene(k, copy.deepcopy(us))
        tt.tick = k
        tt.observe(st)
        BF.apply(tt, st, [att("A1.3", "E1.2"), {"name": "Line 2", "units": ["A1.4"], "task": "halt"},
                          att("A1.6", "E1.2")], tt.foes(st))
    c13[lent] = dict(tt._bf1["cases"].get("E1.2") or {})
check("C13: a free extra frontal attacker becomes the second flanker; on a CMD5a loan it does not",
      c13[False].get("f") == ["A1.4", "A1.6"] and c13[True].get("f") == ["A1.4"], c13)

print("\n%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
