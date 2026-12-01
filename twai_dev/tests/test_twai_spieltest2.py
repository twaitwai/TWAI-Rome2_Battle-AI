"""test_twai_spieltest2.py - checks for the changes after game test 2 (2026-11-05 04:30):
hammer into the rear instead of the side, order calm for Claude's directives, chaser hysteresis, short report.
Start: python test_twai_spieltest2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_tactics as T
import twai_grouporder as GO

GO.ADV7_ON = False   # ADV7 (01.12.) swaps the briefing; this test checks the old text

DB = T.UnitDB(data={
    "cav": {"role": "shock_cav", "melee_attack": 12, "melee_defence": 6, "men": 80},
    "inf": {"role": "melee_inf", "melee_attack": 8, "melee_defence": 10, "men": 120},
})


def unit(uid, typ, x, z, bearing=0.0, men=100):
    return {"id": uid, "side": uid[0], "type": typ, "x": x, "z": z, "bearing": bearing, "men": men,
            "routing": False, "kind": "cav" if typ == "cav" else "inf", "visible": True}


def state(units, tick=100):
    st = {"tick": tick, "units": units}
    st["by_id"] = {u["id"]: u for u in units}
    return st


def tactician():
    t = T.Tactician(DB)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.2": "line1", "A1.5": "hammer_left"}
    t.phase = "engage"
    return t


fails = []

# 1. Target E1.1 stands at (0, 30), faces south (bearing 180) and fights A1.2 at (0, 10).
#    Hammer A1.5 stands exactly to the side (90 degrees) at (-60, 30).
def hammer_case(rear_blocker):
    t = tactician()
    us = [unit("A1.2", "inf", 0, 10), unit("A1.5", "cav", -60, 30),
          unit("E1.1", "inf", 0, 30, bearing=180.0)]
    if rear_blocker:
        us.append(unit("E1.2", "inf", 0, 100, bearing=180.0))   # stands on the run-up point behind the target
    st = state(us)
    t.assign["A1.5"] = ("E1.1", 95)
    fwd, lat = t.axes()
    return t.flank_order(st, st["by_id"]["A1.5"], [u for u in us if u["side"] == "E"], -1, fwd, lat)

g = hammer_case(False)
if g["task"] != "move":
    fails.append("rear free, hammer at the side: should ride on into the rear, does %s" % g["task"])
g = hammer_case(True)
if g["task"] != "attack":
    fails.append("rear taken, hammer at the side: should attack the side, does %s" % g["task"])

# 2. Order calm: attack E1.1 and 4 s later move -> second directive ignored; accepted after 13 s.
t = tactician()
us = [unit("A1.5", "cav", -60, 30), unit("E1.1", "inf", 0, 30), unit("E1.4", "inf", 50, 30)]
t.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.1", "seconds": 20}], state(us, 100))
if t.directives["A1.5"][1] < 130:
    fails.append("a rider directive should hold for at least 30 s")
t.set_directives([{"unit": "A1.5", "action": "move", "x": -200, "z": -100, "seconds": 30}], state(us, 104))
if t.directives["A1.5"][0]["action"] != "attack":
    fails.append("order calm: the turn back after 4 s was accepted")
t.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.4"}], state(us, 114))
if t.directives["A1.5"][0].get("target") != "E1.4":
    fails.append("after the order calm the new directive should hold")

# 3. Chaser hysteresis: an enemy rider at 65 m triggers the reaction; at 90 m (below CHASER_OUT) it stays.
t = tactician()
def chase_at(dz, tick):
    us = [unit("A1.2", "inf", 0, 300), unit("A1.5", "cav", -200, 0), unit("E1.9", "cav", -200, dz, bearing=0)]
    st = state(us, tick)
    fwd, lat = t.axes()
    return t.flank_order(st, st["by_id"]["A1.5"], [u for u in us if u["side"] == "E"], -1, fwd, lat)
g1 = chase_at(65, 100)
g2 = chase_at(90, 110)
if g1.get("target") != "E1.9" and "chaser" not in t.notes.get("A1.5", ""):
    fails.append("chaser at 65 m not found: %s" % g1)
if not ("E1.9" in str(g2.get("target")) or "chaser" in t.notes.get("A1.5", "")):
    fails.append("hysteresis: reaction at 90 m ended too early: %s" % t.notes.get("A1.5"))

# 4. Short report: since Z15b (G15) every line in every report has name and values, old and new enemies
t = tactician()
us = [unit("A1.5", "cav", -60, 30), unit("E1.1", "inf", 0, 30)]
st = state(us)
full = t.briefing(st, ["x"], full=True)
us.append(unit("E1.7", "inf", 10, 60))
short = t.briefing(state(us), ["y"], full=False)
if ("Att12" not in full or "E1.1 inf | melee_inf" not in short or "E1.7 inf | melee_inf" not in short
        or short.count("Att8 Def10") != 2):
    fails.append("short report wrong:\n" + short)

print("RESULT: OK" if not fails else "RESULT: FAILED\n- " + "\n- ".join(fails))
