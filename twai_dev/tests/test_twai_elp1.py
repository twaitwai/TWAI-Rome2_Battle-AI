"""test_twai_elp1.py - ELP1: the elephant leader before contact (twai_cmdelpre.py, a CMD1 extension after CMD9a; hook in
Tactician.hammer_groups). Game test 20261206_000910 battle 2: the hammer elephant A1.9 walked alone to the hammer wait
point and hunted the free missile rider E1.5 in phase advance. Synthetic states (positions in metres, types from
twai_units.json), always through Tactician.step (the hook reads the last tick's board, so every scene runs two or more
ticks). Start: python twai_dev\\tests\\test_twai_elp1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_cavjob").CMD4_CHESS_ON = False   # scene reason (CMD4 fix, pinned 15.12.): the scene has one cavalry hammer A1.5 and a missile rider on each wing (E1.5 left, E1.6 right) and no own rider on the left; the book's ride-over to the empty left wing (v 833 to 997, eta 40 s) outvalues CS1's even-fight hunt on E1.6 (v -0.00), so the asserted hammer hunt on E1.6 does not stay; the ELP1 elephant checks of this test are not touched by it
import os

import twai_cmdelpre as ELP
import twai_command as CMD
import twai_tactics as T
import twai_giveup as GU
GU.GIVEUP_ON = False   # as test_twai_el2: no GU1 profiles in these small scenes

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
COUNT = [0]

ELE = "MERC_Syri_Mercenary_Elephants_Start"
HA = "3c_Ala_Steppe_Horse_Archers"   # missile_cav in twai_units.json
TYP = {"gen": ("Rom_General", "cav"), "hast": ("Rom_Hastati", "inf"), "eq": ("Rom_Equites", "cav"),
       "ele": (ELE, "ranged"), "ha": (HA, "cav")}


def check(name, ok, info=""):
    COUNT[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=70, bearing=None):
    t, kind = TYP[typ]
    ranged = typ in ("ele", "ha")
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": 400 if ranged else None,
            "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False,
            "range": 150.0 if ranged else None, "idle": False, "ctl": True, "spear": False}


def scene(tick, units):
    return {"tick": tick, "phase": "battle", "units": [dict(u) for u in units],
            "by_id": {}, "buildings": {}, "vehicles": {}, "caps": {"withdraw", "rout"}}


def fix(st):
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def tactician(logs, phase="advance", posture="attack", roles=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)      # we look towards +z, lat = +x (right)
    t.plan = {"intent": "x", "posture": posture}
    t.roles = dict(roles or ROLES)
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = {"withdraw", "rout"}, True
    return t


def grp(t, uid):
    return next((g for g in t.last_groups if uid in g["units"]), None)


def run(units, ticks=(100, 101, 102), phase="advance", posture="attack", roles=None, on=True, cmd1=True, anchor=None):
    logs = []
    o0, c0 = ELP.ELP1_ON, CMD.CMD1_ON
    ELP.ELP1_ON, CMD.CMD1_ON = on, cmd1
    try:
        t = tactician(logs, phase, posture, roles)
        if anchor:   # the game case: TERR1 moved the anchor ahead of the line
            t.anchor, t.face = anchor, (anchor[0], anchor[1] + 300.0)
        for k in ticks:
            t.phase = phase if phase in ("engage", "pursuit") else t.phase
            t.step(fix(scene(k, units)))
    finally:
        ELP.ELP1_ON, CMD.CMD1_ON = o0, c0
    return t, logs


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "hammer_right", "A1.9": "hammer_left"}
GEN = unit("A1.1", "gen", 0, -200, 35)
LINE = [unit("A1.2", "hast", -25, 0, 160), unit("A1.3", "hast", 25, 0, 160)]
ELEPH = unit("A1.9", "ele", -110, -30, 13)
CAV = unit("A1.5", "eq", 110, -30, 60)
# enemy: foot far ahead (no engage), one missile rider ahead of each wing (inside 220 m of the wait points)
FOES = [unit("E1.2", "hast", 0, 260, 160), unit("E1.5", "ha", -110, 120, 60), unit("E1.6", "ha", 110, 120, 60)]
BASE = [GEN] + LINE + [ELEPH, CAV] + FOES


def front(t):
    return max(u["z"] for u in LINE)   # fwd = +z, anchor (0, 0)


print("--- 1. advance, switch on: the elephant follows the line, no hunt, no wait point")
t, L = run(BASE)
g = grp(t, "A1.9")
check("A1.9 gets no Hunt group (%s)" % (g and g["name"]), not any(x["name"] == "Hunt A1.9" for x in t.last_groups), g)
check("A1.9 is held by the ELP1 leader (group name)", g is not None and g["name"].startswith("Elephant EL2 ELP1"), g)
check("A1.9 is in no hammer wait group", not any(x["name"].startswith("Hammer") and "A1.9" in x["units"]
                                                    for x in t.last_groups), [x["name"] for x in t.last_groups])
to = (g or {}).get("to") or [ELEPH["x"], ELEPH["z"]]
check("its target point is not ahead of the own line front (z %.0f <= %.0f)" % (to[1], front(t)), to[1] <= front(t), g)
check("its target point is ELP1_BEHIND_M behind a line 1 unit", g is not None and g.get("task") == "move"
      and abs(to[1] - (0.0 - ELP.ELP1_BEHIND_M)) < 1.0 and abs(to[0] - (-25.0)) < 1.0, g)
lines = [x for x in L if x.startswith("ELP1: A1.9 elephants follow the line")]
check("one ELP1 follow line over three ticks, naming the missed hunt of E1.5", len(lines) == 1 and "no hunt of E1.5"
      in lines[0], lines)
check("no ELP1 or CMD1 error", not any("ELP1 error" in x or "CMD1 error" in x for x in L),
      [x for x in L if "error" in x])
check("the cavalry hammer A1.5 still attacks the missile rider E1.6 (hammer hunt, CS1 keeps it)", any(
    x["task"] == "attack" and x.get("target") == "E1.6" and "A1.5" in x["units"] for x in t.last_groups), grp(t, "A1.5"))
hg = []
ELP.take(t, fix(scene(103, BASE)), [u for u in BASE if u["id"] in ("A1.5", "A1.9")], set(), hg, FOES)
check("take() keeps cavalry in the hammer and holds only the elephant", [x["units"] for x in hg] == [["A1.9"]], hg)
lg = (getattr(t, "board", None) or {}).get("large") or {}
check("board: elephants_pre holds A1.9 (A1.2 followed), CMD9a's key untouched", (
    ((lg.get("elephants_pre") or {}).get("units") or {}).get("A1.9") or {}).get("behind") == "A1.2"
    and "elephants" not in lg, lg)

print("--- 2. switch off: today's behaviour (the hunt)")
t0, L0 = run(BASE, on=False)
check("switch off: A1.9 hunts E1.5 as before", any(x["name"] == "Hunt A1.9" and x.get("target") == "E1.5"
                                                  for x in t0.last_groups), grp(t0, "A1.9"))
check("switch off: no ELP1 line, no ELP1 memory", not any(x.startswith("ELP1") for x in L0)
      and "elp1" not in (t0.__dict__.get("_cmd1") or {}), [x for x in L0 if x.startswith("ELP1")])
check("full step guard: the cavalry hammer's group is the same on and off",
      grp(t0, "A1.5") == grp(t, "A1.5"), (grp(t0, "A1.5"), grp(t, "A1.5")))
tc, Lc = run(BASE, cmd1=False)
check("CMD1 off (no board): no leader, the hunt as before", any(x["name"] == "Hunt A1.9" for x in tc.last_groups),
      grp(tc, "A1.9"))

drift = [GEN] + LINE + [ELEPH, CAV, FOES[0]]   # no missile riders: only the wait point counts
ta, La = run(drift, anchor=(0.0, 150.0))
tb, Lb = run(drift, anchor=(0.0, 150.0), on=False)
ga, gb = grp(ta, "A1.9") or {}, grp(tb, "A1.9") or {}
check("anchor 150 m ahead of the line (game case): on, the point stays behind the front (z %s); off, the old wait "
      "point is ahead of it (z %s)" % ((ga.get("to") or [0, 0])[1], (gb.get("to") or [0, 0])[1]),
      ta.phase == tb.phase == "advance" and ga.get("name", "").startswith("Elephant EL2 ELP1")
      and (ga.get("to") or [0, 1e9])[1] <= front(ta) and gb.get("name", "").startswith("Hammer")
      and (gb.get("to") or [0, -1e9])[1] > front(tb), (ta.phase, tb.phase, ga, gb))

print("--- 3. self defence, hold phase, far gap run, no line 1")
t, L = run(BASE, ticks=(100, 101))   # an enemy this near flips the step to engage: the leader's group directly
near = FOES[:1] + [unit("E1.5", "ha", -130, -15, 60)]
hg = []
ELP.take(t, fix(scene(102, [GEN] + LINE + [ELEPH, CAV] + near)), [ELEPH], set(), hg, near)
g = hg[0] if hg else None
check("an enemy within 30 m: A1.9 attacks it (self defence)", g is not None and g["task"] == "attack"
      and g.get("target") == "E1.5" and g["name"].startswith("Elephant EL2 ELP1 defends"), g)
ELP.take(t, fix(scene(103, [GEN] + LINE + [ELEPH, CAV] + near)), [ELEPH], set(), [], near)
check("self defence logged once", sum(1 for x in L if x.startswith("ELP1: A1.9 defends itself against E1.5")) == 1,
      [x for x in L if x.startswith("ELP1")])
t, L = run(BASE, phase="hold", posture="defend")
g = grp(t, "A1.9")
check("phase hold (defend, E1 off): held too, no wait point (%s)" % (g and g["name"]),
      g is not None and g["name"].startswith("Elephant EL2 ELP1"), g)
far = [GEN] + LINE + [unit("A1.9", "ele", -300, -200, 13), CAV] + FOES
t, L = run(far)
g = grp(t, "A1.9")
check("far from its follow point: it runs (EL2 run mark)", g is not None and g.get("task") == "move" and g.get("run"), g)
t, L = run([GEN, ELEPH, CAV] + FOES, roles={"A1.1": "general", "A1.5": "hammer_right", "A1.9": "hammer_left"})
g = grp(t, "A1.9")
check("no own line 1: it holds (never handed back to the hunt)", g is not None and g["task"] == "halt"
      and not any(x["name"] == "Hunt A1.9" for x in t.last_groups), g)

print("--- 4. engage and pursuit unchanged, stale snapshot")
close = [GEN] + LINE + [ELEPH, CAV, unit("E1.2", "hast", 0, 40, 160), FOES[1], FOES[2]]
ton, Lon = run(close, phase="engage")
toff, Loff = run(close, phase="engage", on=False)
check("engage: A1.9's group is the same on and off (E1/EL2)", grp(ton, "A1.9") == grp(toff, "A1.9"),
      (grp(ton, "A1.9"), grp(toff, "A1.9")))
check("engage: no ELP1 line and no snapshot", not any(x.startswith("ELP1") for x in Lon)
      and not ((ton.__dict__.get("_cmd1") or {}).get("elp1") or {}).get("snap"), [x for x in Lon if x.startswith("ELP1")])
tp, Lp = run(BASE, phase="pursuit")
check("pursuit: no ELP1 group", not (grp(tp, "A1.9") or {}).get("name", "").startswith("Elephant EL2 ELP1"),
      grp(tp, "A1.9"))
t, L = run(BASE, ticks=(100, 101))
left = ELP.take(t, fix(scene(161, BASE)), [ELEPH], set(), [], FOES)
check("a stale snapshot (60 s old) holds nothing: hammer_groups goes on as before", left == [ELEPH], left)
t, L = run(BASE, ticks=(500, 501, 100, 101))
check("a new battle (time went back) starts fresh memory and holds again", (grp(t, "A1.9") or {}).get(
    "name", "").startswith("Elephant EL2 ELP1") and sum(1 for x in L if x.startswith("ELP1: A1.9 elephants")) == 2,
      [x for x in L if x.startswith("ELP1")])

print("%d checks, %d failed" % (COUNT[0], len(fails)))
if fails:
    print("RESULT elp1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT elp1: OK (0 errors)")
