"""test_twai_se1.py - SE1: the crew of a lost siege engine goes back to the staging line and waits with the others
(twai_enginelost.py, switch twai_enginelost.SE1_ON, hook in twai_siege.SiegeAttack.step before update_jobs).
Scene of the game test 20261118_164847 (greek_port_a, siege attack): tower crew A1.2 (vehicle 1) with the job on
wall piece 62 at (-164, 18) stood at (-207, 57), 58 m before the wall, width 7 m, 144 men, for minutes. Tower crew
A1.3 (vehicle 2) pushes its tower to wall piece 21 at 0.5 m/s. Switch off: the old behaviour. Needs the maps
(TWAI_GAME with twai_karten) and twai_units.json. Start: python twai_dev\\tests\\test_twai_se1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_towersync as _TS  # noqa: E402
_TS.TS1_ON = False   # TS1 (21.12.) holds a tower ahead; this scene checks the SE1 lost-engine rule alone
import twai_towerwalk as _TW  # noqa: E402
_TW.TW1_ON = False   # TW1 (21.12.) sends waiting melee behind the towers; this scene checks the waiting groups
import math
import os

import twai_enginelost as SE
import twai_paths as P
import twai_siege as SG
SG.ATT_GATE_QUEUE = False   # GQ1 (01.12.2026) default on: this file checks the old gate flow (test_twai_gq1.py checks GQ1)
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json"))
              if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  no twai_karten in %s or no twai_units.json" % KARTEN)
    raise SystemExit(1)
import twai_stadt as S  # noqa: E402

DB = T.UnitDB(UNITS)
bru = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
SPEAR, GROUND = "Rom_Hastati", 2.4
GATE_K = 65
P62, P21 = (-164.0, 18.0), (-144.0, 68.0)
A12, A13 = (-207.0, 57.0), (-180.0, 100.0)
L13 = math.hypot(P21[0] - A13[0], P21[1] - A13[1])
U13 = ((P21[0] - A13[0]) / L13, (P21[1] - A13[1]) / L13)


def a13(t):
    """A1.3 pushes its tower at 0.5 m/s towards wall piece 21 (a live crew that moves)."""
    return (A13[0] + 0.5 * t * U13[0], A13[1] + 0.5 * t * U13[1])


def vehs(t, v1=True, v2=True, extra=None):
    out = {}
    if v1:
        out[1] = {"x": A12[0] + 7.0, "z": A12[1] - 7.0}
    if v2:
        q = a13(t)
        out[2] = {"x": q[0] + 6.0, "z": q[1] - 6.0}
    out.update(extra or {})
    return out


def un(uid, x, z, men=144, width=30.0, kind="inf", typ=SPEAR):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": False, "alt": GROUND, "bearing": 0.0,
            "general": uid == "A1.1"}


def army(t, a12=A12, a15=(-330, 160), foe=None):
    q = a13(t)
    us = [un("A1.1", -423, 338, 48, 21.0, "cav", "Rom_General"), un("A1.2", a12[0], a12[1], 144, 7.0),
          un("A1.3", q[0], q[1], 144, 7.0), un("A1.5", a15[0], a15[1]), un("A1.8", -340, 200),
          un("E1.1", 136, 37, 60, 21.0, "cav", "Rom_General")]
    if foe:
        us.append(un("E1.3", foe[0], foe[1], 120))
    return us


def mk(units, tick, veh, h=0.9):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units],
          "vehicles": {i: dict(v) for i, v in veh.items()},
          "buildings": {GATE_K: {"health": h, "owner": 1.0}}, "caps": {"zone", "skirmish", "planner", "teleport"}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def fresh(on=True):
    """A SiegeAttack in the assault: A1.2 crew of vehicle 1 (wall piece 62), A1.3 crew of vehicle 2 (wall piece 21)."""
    SE.SE1_ON = on
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = bru, True, bru.place_of
    ta.step(mk(army(0, (-323.0, 125.0)), 1, vehs(0)))
    sa = ta.siege_attack
    sa.step(mk(army(0, (-323.0, 125.0)), 2, vehs(0)), [], set())
    sa.phase, sa.phase_t = "assault", 2
    sa.veh_crew, sa.veh_kind, sa.kinds = {1: "A1.2", 2: "A1.3"}, {1: "tower", 2: "tower"}, {"A1.2": "tower", "A1.3": "tower"}
    sa.jobs = {"A1.2": {"what": "wall piece", "k": 62, "pos": P62, "since": 3, "start_d": 230.0, "claimed": True},
               "A1.3": {"what": "wall piece", "k": 21, "pos": P21, "since": 3, "start_d": 200.0, "claimed": True}}
    return ta, sa, log


def run(sa, t, veh, units=None, h=0.9):
    st = mk(units or army(t), t, veh, h)
    gr = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
    return {x: g for g in gr for x in g["units"]}


def se1(log):
    return [s for s in log if s.startswith("SE1:")]


def staged(g, uid):
    x = g.get(uid) or {}
    return x.get("name", "").startswith("Stage foot") and x.get("task") == "move"


print("--- 1. slow pushing crew with its vehicle: unchanged")
ta, sa, log = fresh(True)
start = (-237.0, 84.0)
dv = ((P62[0] - start[0]) / 100.0, (P62[1] - start[1]) / 100.0)
for t in range(3, 3 + SE.SE1_STUCK_S + 10):
    p = (start[0] + dv[0] * (t - 3), start[1] + dv[1] * (t - 3))      # about 1 m/s towards wall piece 62
    g = run(sa, t, vehs(t, v1=False, extra={1: {"x": p[0] + 7.0, "z": p[1] - 7.0}}), army(t, p))
check("crew pushing at 1 m/s for %d s: keeps its job and the assault order" % (SE.SE1_STUCK_S + 10),
      "A1.2" in sa.jobs and g.get("A1.2", {}).get("task") == "assault" and not se1(log), (g.get("A1.2"), se1(log)))

print("--- 2. A1.2 replay: vehicle 1 still in the state, A1.2 stands out of melee: released after SE1_STUCK_S")
ta, sa, log = fresh(True)
for t in range(3, 3 + SE.SE1_STUCK_S - 1):
    run(sa, t, vehs(t))
check("stands %d s: the job stays" % (SE.SE1_STUCK_S - 2), "A1.2" in sa.jobs, se1(log))
for t in range(t + 1, t + 4):
    g = run(sa, t, vehs(t))
check("stands %d s: the job ends, A1.2 in no_equip and no_reocc" % SE.SE1_STUCK_S, "A1.2" not in sa.jobs
      and "A1.2" in sa.no_equip and "A1.2" in sa.no_reocc, sa.jobs.get("A1.2"))
check("log: 'SE1: A1.2 stands N s with its tower, engine destroyed or stuck (vehicle 1 still in the state ...'",
      any("A1.2 stands" in s and "destroyed or stuck" in s and "vehicle 1 still in the state" in s for s in se1(log)),
      se1(log))
check("A1.2 goes to the staging line in the group of the waiting A1.5", staged(g, "A1.2") and g["A1.2"] is g.get("A1.5")
      and math.hypot(g["A1.2"]["to"][0] - sa.sector["stage"][0], g["A1.2"]["to"][1] - sa.sector["stage"][1]) <= 60.0,
      (g.get("A1.2"), (g.get("A1.5") or {}).get("name")))
check("vehicle 1 counts dead in SE1 (its wreck gets no new crew)", 1 in sa.se1["dead"], sa.se1["dead"])
check("A1.3 (pushing, vehicle 2 alive) keeps its job and its vehicle", sa.jobs.get("A1.3", {}).get("k") == 21
      and sa.veh_crew.get(2) == "A1.3", (sa.jobs.get("A1.3"), sa.veh_crew))
w = (A12[0] + 7.0 + 15.0, A12[1] - 7.0)          # A1.5 waits 15 m from the wreck, A1.2 went back
for t in range(t + 1, t + 25):
    g = run(sa, t, vehs(t), army(t, (-320.0, 180.0), w))
check("25 s later: nobody takes over the wreck, A1.2 has no job again", "A1.2" not in sa.jobs
      and not any(r["i"] == 1 for r in sa.reocc.values()) and "A1.5" not in sa.jobs and 1 not in sa.veh_kind,
      (sa.reocc, sorted(sa.jobs), [s for s in log if "take over" in s][-2:]))

print("--- 3. vehicle 1 gone from the state: the faster path (SE1_GONE_S)")
ta, sa, log = fresh(True)
run(sa, 3, vehs(3))
for t in range(4, 4 + SE.SE1_GONE_S - 1):
    run(sa, t, vehs(t, v1=False))
check("gone shorter than SE1_GONE_S: the job stays", "A1.2" in sa.jobs, se1(log))
for t in range(t + 1, t + 4):
    g = run(sa, t, vehs(t, v1=False))
check("gone SE1_GONE_S: the job ends, A1.2 in no_equip, no longer the crew of vehicle 1", "A1.2" not in sa.jobs
      and "A1.2" in sa.no_equip and "A1.2" not in sa.veh_crew.values(), (sa.jobs.get("A1.2"), sa.veh_crew))
check("log: 'vehicles in the state 2 -> 1' and 'A1.2 lost its tower ... back to the staging line'",
      any("vehicles in the state 2 -> 1" in s for s in se1(log))
      and any("A1.2 lost its tower" in s and "staging line" in s for s in se1(log)), se1(log))
check("A1.2 goes to the staging line", staged(g, "A1.2"), g.get("A1.2"))
for t in range(t + 1, t + 20):
    g = run(sa, t, vehs(t, v1=False))
check("20 s later A1.2 still waits at the staging line, no new job", "A1.2" not in sa.jobs and staged(g, "A1.2"),
      (sa.jobs.get("A1.2"), g.get("A1.2")))

print("--- 4. later a tower docks: A1.2 joins the follow-up like the others")
sa.docked[21] = {"pos": P21, "to": (-142.0, 64.0), "since": t, "by": "A1.3", "sent": 0}
g = run(sa, t + 1, vehs(t + 1, v1=False))
check("docked tower at wall piece 21: A1.2 is sent up (update_follow) with the Follow order",
      sa.follow.get("A1.2", {}).get("k") == 21 and (g.get("A1.2") or {}).get("name", "").startswith("Follow"),
      (sa.follow, g.get("A1.2")))

print("--- 5. a gate opens: A1.2 goes in with the others")
ta, sa, log = fresh(True)
for t in range(3, 3 + SE.SE1_GONE_S + 3):
    run(sa, t, vehs(t, v1=False))
g = run(sa, t + 1, vehs(t + 1, v1=False), h=0.0)
ga, g5 = g.get("A1.2") or {}, g.get("A1.5") or {}
check("gate broken: A1.2 no longer waits at the staging line", "A1.2" not in sa.jobs and not staged(g, "A1.2"), ga)
check("gate broken: A1.2 gets the same kind of order as the waiting A1.5", ga.get("task") is not None
      and ga.get("task") == g5.get("task") and ga.get("name", "").split(" ")[0] == g5.get("name", "").split(" ")[0],
      (ga.get("name"), g5.get("name")))

print("--- 6. switch off: the old behaviour (the crew keeps its job and stands)")
ta, sa, log = fresh(False)
for t in range(3, 3 + SE.SE1_STUCK_S + 10):
    g = run(sa, t, vehs(t, v1=(t < 8)))
check("switch off: A1.2 keeps its job and the assault order, no SE1 line", "A1.2" in sa.jobs
      and g.get("A1.2", {}).get("task") == "assault" and not se1(log), (g.get("A1.2"), se1(log)))
SE.SE1_ON = True

print("--- 7. no false release")
ta, sa, log = fresh(True)
for t in range(3, 3 + SE.SE1_STUCK_S + 10):
    run(sa, t, vehs(t), army(t, foe=(A12[0] + 15.0, A12[1] + 5.0)))
check("A1.2 stands %d s in melee (enemy 16 m away): no release" % (SE.SE1_STUCK_S + 10), "A1.2" in sa.jobs, se1(log))
ta, sa, log = fresh(True)
sa.jobs["A1.2"]["start_d"] = 60.0                 # it never gained 10 m: the refuse rule of update_jobs is in charge
for t in range(3, 3 + SE.SE1_STUCK_S + 5):
    run(sa, t, vehs(t))
check("tower crew that never gained SE1_GAIN_M stands %d s: no SE1 release (refuse rule, 60 s for towers)"
      % (SE.SE1_STUCK_S + 5), "A1.2" in sa.jobs and not se1(log), se1(log))
ta, sa, log = fresh(True)
for t in range(3, 3 + SE.SE1_GONE_S + 10):
    run(sa, t, vehs(t, v1=False), army(t, (A12[0] - 30.0 + 1.0 * (t - 3), A12[1] + 27.0 - 0.9 * (t - 3))))
check("vehicle 1 missing but the crew moves (list cut by the bridge): no release", "A1.2" in sa.jobs, se1(log))
ta, sa, log = fresh(True)
for t in range(3, 3 + SE.SE1_GONE_S + 5):
    run(sa, t, vehs(t, v1=False, extra={5: {"x": A12[0] + 7.0, "z": A12[1] - 7.0}}))
check("vehicle 1 renumbered as 5 at the same place (%d s): no release" % (SE.SE1_GONE_S + 5), "A1.2" in sa.jobs, se1(log))
ta, sa, log = fresh(True)
for t in range(3, 3 + SE.SE1_GONE_S + 3):
    run(sa, t, {})
check("all vehicles gone (empty list): the standing A1.2 is released", "A1.2" not in sa.jobs, se1(log))
ta, sa, log = fresh(True)
sa.jobs["A1.6"] = {"what": "gate", "k": GATE_K, "pos": (-104.0, 108.0), "since": 3, "start_d": 219.0}
sa.veh_crew[4] = "A1.6"
sa.jobs["A1.3"]["docked"] = 3
for t in range(3, 3 + SE.SE1_STUCK_S + 3):
    SE.release(sa, {"tick": t, "vehicles": {}, "units": []},
               [un("A1.2", -180.0, 20.0, 144, 7.0), un("A1.6", -200.0, 150.0, 144, 9.0), un("A1.3", -170.0, 120.0, 144, 7.0)])
check("crew at the foot of the wall (16 m), gate job (ram A1.6) and docked job (A1.3): untouched %d s"
      % (SE.SE1_STUCK_S + 2), all(x in sa.jobs for x in ("A1.2", "A1.6", "A1.3")), se1(log))
ta, sa, log = fresh(True)
sa.veh_crew = {2: "A1.3"}
for t in range(3, 3 + SE.SE1_GONE_S + 3):
    run(sa, t, vehs(t, v1=False))
ok1 = "A1.2" in sa.jobs
for t in range(t + 1, 3 + SE.SE1_STUCK_S + 1):
    run(sa, t, vehs(t, v1=False))
check("a ladder crew (no known vehicle): no 'vehicle gone' release, released when it stands SE1_STUCK_S",
      ok1 and "A1.2" not in sa.jobs and any("A1.2 stands" in s and "no vehicle near it" in s for s in se1(log)),
      (ok1, se1(log)))
ok = True
try:
    r = SE.release(sa, {"tick": 50, "vehicles": {1: {"x": None}}}, [un("A1.3", -170.0, 120.0)])
except Exception as e:      # noqa: BLE001
    ok, r = False, e
check("bad input: release never raises, logs one SE1 error line", ok and r == []
      and any("SE1: error" in s for s in log), (r, se1(log)))

if fails:
    print("RESULT se1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT se1: OK (0 errors)")
