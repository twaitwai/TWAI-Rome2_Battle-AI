"""test_twai_dw1.py - DW1: the battle defender waits for the timer, the power ratio re-check turns defence into attack,
a faster army keeps away (twai_defwait.py, hooks in Tactician.update_phase and Tactician.step). Synthetic situations
(types from twai_units.json). Start: python test_twai_dw1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_defattack as DA
import twai_defwait as DW
import twai_posture as PO
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
DA.DA1_ON = False   # pin: DA1 owns the ratio check before the main contact; this test checks the DW1 re-check alone


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# own: general 6.5 m/s, two lancers 7.0 m/s; enemy foot 2.0 m/s, archers range 185 m; A1.4 slow foot 2.0 m/s
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "A1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "A1.4": ("Aux_Ita_Socii_Extraordinarii", "inf"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.3": ("3c_Aux_Armenian_Archers", "ranged")}
BOX = (-1000.0, 1000.0, -1000.0, 1000.0)


def unit(uid, x, z, men=150):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(pos, tick=200):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


FAR = {"A1.1": (0, -40), "A1.2": (-30, 0), "A1.3": (30, 0), "E1.1": (-30, 400), "E1.2": (30, 400), "E1.3": (0, 420)}


def tactician(ai="defender", kind="field", posture="defend", intent="Default plan: form a line, hold.",
              ratio=None, logs=None, bounds=BOX):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 30.0), (0.0, 330.0)
    t.plan = {"intent": intent, "posture": posture}
    t.roles = {"A1.1": "general", "A1.2": "hammer_left", "A1.3": "hammer_right", "A1.4": "line1"}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.battle = {"kind": kind, "ai": ai} if ai or kind else None
    t.map_bounds = bounds
    if ratio is not None:
        t.power = lambda u: (ratio if u["side"] == "A" else 1.0) / 3.0
    return t


def phase_tick(t, st, tick):
    st["tick"] = tick
    line1 = [u for u in t.own(st) if u["id"] in ("A1.2", "A1.3")]
    foes = t.foes(st)
    front = t.front_dist(line1, foes, t.axes()[0])
    t.update_phase(st, line1, foes, front, {})


def waits_case(ai, kind="field", on=True):
    logs = []
    DW.DW1_ON = on
    t = tactician(ai=ai, kind=kind, ratio=0.9, logs=logs)
    st = scene(FAR)
    phase_tick(t, st, 200)
    DW.DW1_ON = True
    return t, logs


print("--- 1. the battle defender waits, the attacker and the unknown side keep the 120 s rule")
t, logs = waits_case("defender")
check("defender: no attack after 120 s (defend, hold), DW1 wait line once", t.posture() == "defend"
      and t.phase == "hold" and not any("Enemy waits" in s for s in logs)
      and sum("DW1: battle defender, the timer works for us" in s for s in logs) == 1, logs)
t, logs = waits_case("attacker")
check("attacker: 120 s rule (attack, advance)", t.posture() == "attack" and t.phase == "advance"
      and any("Enemy waits" in s for s in logs), logs)
t, logs = waits_case(None, kind=None)
check("unknown side: 120 s rule", t.posture() == "attack" and t.phase == "advance")
t, logs = waits_case("defender", kind="siege")
t0, logs0 = waits_case("defender", kind="siege", on=False)
check("siege kind: update_phase identical on and off, no DW1 line", (t.phase, t.posture()) == (t0.phase, t0.posture())
      and not any("DW1" in s for s in logs))
t, logs = waits_case("defender", on=False)
check("switch off: defender attacks after 120 s as before", t.phase == "advance" and not any("DW1" in s for s in logs))

print("--- 2. power ratio re-check every 10 s")
logs = []
t = tactician(ai="attacker", ratio=1.08, logs=logs)
st = scene(FAR, tick=50)   # battle attacker: the re-check runs for any side (tick < 120: no 120 s rule)
phase_tick(t, st, 50)
phase_tick(t, st, 55)
check("no re-check before 10 s", t.posture() == "defend" and t.phase == "hold")
phase_tick(t, st, 60)
check("no Claude: ratio 1.08 over 1.0 -> attack, advance, log line", t.posture() == "attack"
      and t.phase == "advance" and any("DW1: power ratio 1.08 now over 1.0 (no Claude): defence becomes attack" in s
                               for s in logs), logs)
t = tactician(ratio=1.0)
st = scene(FAR, tick=50)
for k in range(50, 100):
    phase_tick(t, st, k)
check("exactly 1.0 stays defend (defender, 50 s)", t.posture() == "defend" and t.phase == "hold")
t = tactician(ratio=1.2, intent="Claude: hold the river")
st = scene(FAR, tick=50)
for k in range(50, 80):
    phase_tick(t, st, k)
check("plan from Claude: 1.2 stays defend", t.posture() == "defend")
t.power = lambda u: (1.3 if u["side"] == "A" else 1.0) / 3.0
for k in range(80, 91):
    phase_tick(t, st, k)
check("plan from Claude: 1.3 attacks", t.posture() == "attack" and t.phase == "advance")
t.power = lambda u: (0.3 if u["side"] == "A" else 1.0) / 3.0
for k in range(91, 140):
    phase_tick(t, st, k)
check("never back to defend (ratio 0.3 later)", t.posture() == "attack")
logs = []
t = tactician(ratio=1.08, logs=logs)
st = scene(FAR, tick=50)
for k in range(50, 61):
    phase_tick(t, st, k)
    DW.groups(t, st, t.foes(st), set())   # as in Tactician.step: the guard sees the hold -> advance switch
t.plan["posture"], t.plan["intent"] = "defend", PO.intent_of("defend")   # F1 on a repeated start ask
DW.groups(t, st, t.foes(st), set())
check("engine defend after the switch is turned back to attack", t.posture() == "attack"
      and t.plan["intent"] == PO.intent_of("attack"), (t.plan, logs[-2:]))
t.plan["posture"] = "defend"   # a quick answer from Claude changes only the posture
DW.groups(t, st, t.foes(st), set())
check("a Claude quick answer defend is left alone", t.posture() == "defend")

print("--- 3. keep away")
NEAR = {"A1.1": (0, -40), "A1.2": (-30, 0), "A1.3": (30, 0), "E1.1": (-30, 150), "E1.2": (30, 150), "E1.3": (0, 170)}


def keep_case(pos, ai="defender", kind="field", bounds=BOX, logs=None):
    t = tactician(ai=ai, kind=kind, logs=logs, bounds=bounds)
    st = scene(pos)
    used = set()
    g = DW.groups(t, st, t.foes(st), used)
    return t, st, g, used


def far_enough(t, g, st, keep):
    foes = t.foes(st)
    return all(min(math.hypot(p["x"] - e["x"], p["z"] - e["z"]) for e in foes) >= keep for p in g[0]["positions"])


def inside(g, box=BOX, m=DW.DW1_EDGE_M):
    return all(box[0] + m - 0.01 <= p["x"] <= box[1] - m + 0.01 and box[2] + m - 0.01 <= p["z"] <= box[3] - m + 0.01
               for p in g[0]["positions"])


logs = []
t, st, g, used = keep_case(NEAR, logs=logs)
check("all own faster, enemy close: one DW1 keep away group with every own unit, start log line",
      len(g) == 1 and g[0]["name"].startswith("DW1 ") and set(g[0]["units"]) == {"A1.1", "A1.2", "A1.3"}
      and used == {"A1.1", "A1.2", "A1.3"} and any("DW1: all own units faster (slowest 6.5 m/s vs his fastest "
                                                    "2.0 m/s): keeps 235 m away" in s for s in logs), (g, logs))
check("targets restore the keep distance (archers 185 + 50 = 235 m) and stay inside the map",
      abs(DW.keep_m(t, st) - 235.0) < 0.1 and g and far_enough(t, g, st, 235.0) and inside(g))
t2 = tactician()
st2 = scene({k: v for k, v in NEAR.items() if k != "E1.3"})
check("keep distance without enemy missiles over 150 m: at least 200 m", abs(DW.keep_m(t2, st2) - 200.0) < 0.1,
      DW.keep_m(t2, st2))
t, st, g, used = keep_case(FAR)
check("enemy far (400 m): no move, units stay with the engine", g == [] and not used and t._dw1["active"])
EDGE = {"A1.1": (0, -900), "A1.2": (-30, -880), "A1.3": (30, -880), "E1.1": (-30, -760), "E1.2": (30, -760),
        "E1.3": (0, -740)}
t, st, g, used = keep_case(EDGE)
foes = t.foes(st)
near0 = min(math.hypot(u["x"] - e["x"], u["z"] - e["z"]) for u in t.own(st) for e in foes)
got = min(math.hypot(p["x"] - e["x"], p["z"] - e["z"]) for p in (g[0]["positions"] if g else []) for e in foes) \
    if g else 0
check("at the map edge: slides along it, inside the map, gains distance", g and inside(g) and got > near0 + 20,
      (g, near0, got))
CORNER = {"A1.1": (-950, -950), "A1.2": (-940, -930), "A1.3": (-930, -940), "E1.1": (-950, -820),
          "E1.2": (-820, -950), "E1.3": (-860, -860)}
logs = []
t, st, g, used = keep_case(CORNER, logs=logs)
check("cornered: no way left, the normal defence goes on", g == [] and not used
      and any("no way left" in s for s in logs), (g, logs))
logs = []
t, st, g, used = keep_case(NEAR, logs=logs)
st3 = scene(dict(NEAR, **{"A1.4": (0, -60)}), tick=201)
used3 = set()
g3 = DW.groups(t, st3, t.foes(st3), used3)
check("a slow own unit appears: keep away ends with a log line", g3 == [] and not used3 and not t._dw1["active"]
      and any("DW1: keep away ends (a slower own unit" in s for s in logs), (g3, logs[-1:]))
t, st, g, used = keep_case(NEAR, ai="attacker")
ts, sts, gs, useds = keep_case(NEAR, kind="siege")
check("battle attacker and siege: no keep away", g == [] and not used and gs == [] and not useds)
logs = []
t, st, g, used = keep_case(NEAR, bounds=None, logs=logs)
check("map edge unknown: no keep away, logged", g == [] and any("map edge unknown" in s for s in logs), logs)
DW.DW1_ON = False
t, st, g, used = keep_case(NEAR)
DW.DW1_ON = True
check("switch off: no keep away", g == [] and not used)

print("--- 4. hook in Tactician.step")
t = tactician()
st = scene(NEAR)
t.gabil.avail, t.gabil.known = {}, True
try:
    plan, _ = t.step(st, {})
    names = [x["name"] for x in (plan or {}).get("groups", [])] if plan else []
    ok = any(n.startswith("DW1 keep away") for n in names)
except Exception as ex:  # noqa
    ok, names = False, "%s: %s" % (type(ex).__name__, ex)
check("Tactician.step keeps the DW1 keep away group to the end", ok, names)

print("%d checks failed" % len(fails) if fails else "all checks passed")
raise SystemExit(len(fails))
