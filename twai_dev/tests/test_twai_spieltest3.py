"""test_twai_spieltest3.py - checks for the changes after game test 3 (2026-11-05 04:40, Rome against Epirus).
Situations rebuilt from the real log (positions from twai_plans_log.txt). Needs twai_units.json in the same folder.
Start: python test_twai_spieltest3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_grouporder as _GO   # ADV7b/c/p: this test checks the per-unit Claude interface
_GO.ADV7_ON = False
import json
import os
import tempfile

import twai_tactics as T
T.CLAUDE_OBJECTIVES = False   # Z13z7: this test checks the old ask pace and directive lengths
T.GENERAL_ONLY_ROUTING = False   # Z13z6 (owner rule: only into fleeing units) off here: the old strike on skirmishers is checked
T.RW.RETREAT_WD_ON = False   # RW1 off here: check 8 tests the old endgame flight to the flee point (RW1: withdraw instead)
import twai_exec as X
import twai_terrain as TT

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("Gre_Bronze_Shield_Pike", "inf"), "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"),
         "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "ranged")}


def unit(uid, x, z, men=150, bearing=0.0, ammo=None):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": x, "z": z, "bearing": bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def state(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def tactician(roles=None):
    t = T.Tactician(DB)
    t.anchor, t.face = (200.0, 250.0), (200.0, 550.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = roles or {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left"}
    t.phase = "engage"
    t.phase_since = 0
    t.hammer_go = {"hammer_left": True}
    return t


# Situation at 04:47:47 (plan 36): A1.3 fights alone against E1.3 and E1.2, A1.4 stands 32 m beside it paired with E1.1,
# A1.2 crawls after E1.4, A1.5 without ammunition, general 95 m behind.
def lage(tick, a14=(237, 326), e11=(210, 385)):
    return [unit("A1.1", 241, 262, 75), unit("A1.2", 166, 339, 150), unit("A1.3", 213, 331, 125),
            unit("A1.4", a14[0], a14[1], 150), unit("A1.5", 109, 334, 74, ammo=0.0),
            unit("E1.1", e11[0], e11[1], 74), unit("E1.2", 205, 339, 192, bearing=180.0),
            unit("E1.3", 205, 326, 211, bearing=180.0), unit("E1.4", 161, 414, 100, ammo=0.0)]


# 1. Hastati paired with enemy riders stand still: after IDLE_KICK_S the order again, after IDLE_BLOCK_S a new target,
#    and the new target is an enemy that already fights A1.3.
t = tactician()
t.assign = {"A1.4": ("E1.1", 0), "A1.3": ("E1.3", 0), "A1.2": ("E1.4", 0)}
kicked, notes, first = False, [], None
for k in range(40):
    st = state(lage(100 + k), 100 + k)
    t.step(st, {"A1.4": "attacks E1.1"})
    kicked = kicked or "A1.4" in t.kick
    t.kick.clear()
    notes.append(t.notes.get("A1.4"))
    first = first or (t.assign.get("A1.4") or (None,))[0]
check("idle Hastati: the order is sent again", kicked)
tgt = first   # (the situation stands still in the test; later new targets get blocked too, in the game the unit starts walking)
check("idle Hastati: the new target is a bound enemy (E1.2 or E1.3)", tgt in ("E1.2", "E1.3"), (tgt, notes[-3:]))
check("reason for Claude: idle or outnumbered reported",
      any("idle" in r or "Outnumbered" in r for r in t.ask_reasons), t.ask_reasons)

# 2. New pairing: fresh situation, A1.4 without a pair -> help into the flank preferred over enemy riders
t = tactician()
st = state(lage(200), 200)
t.step(st, {})
tgt = (t.assign.get("A1.4") or (None,))[0]
check("pairing: Hastati help A1.3 (outnumbered) instead of chasing enemy riders", tgt in ("E1.2", "E1.3"), tgt)
check("report: A1.3 paired as melee against E1.3", (t.assign.get("A1.3") or (None,))[0] in ("E1.2", "E1.3"),
      t.assign.get("A1.3"))

# 3. Phalanx: Pedites with a target 75 m away -> no phalanx; enemy infantry 30 m in front -> phalanx
#    RT1 30.11.: that was the PH1 rule of game test 3 (05.11.). The owner rule of 23.11. (PH4, twai_phaltruth) says
#    "on in time before the melee": an attack order on an enemy within PH4_ATTACK_M switches on with the order, and the
#    phalanx stays on while running. So the old pair runs with PH4 pinned off; the defaults check the owner rule.
import twai_pikewall as PKW  # noqa: E402
import twai_phaltruth as PTR  # noqa: E402
import twai_phalanx as PHM  # noqa: E402


def phalanx_pair():
    t = tactician()
    us = [unit("A1.2", 166, 339), unit("E1.4", 166, 414, 100, ammo=0.0)]
    st = state(us, 50)
    ab1 = t.abilities(st, [{"units": ["A1.2"], "task": "attack", "target": "E1.4"}], [u for u in us if u["side"] == "E"])
    us = [unit("A1.2", 166, 339), unit("E1.3", 166, 369, 200)]
    st = state(us, 60)
    ab2 = t.abilities(st, [{"units": ["A1.2"], "task": "attack", "target": "E1.3"}], [u for u in us if u["side"] == "E"])
    return ab1, ab2, PHM.state(t).belief.get("A1.2")


PKW.PH2_ON = False   # PH2 pin: the old PH1 rule (PH2 keeps the phalanx on within 150 m of his foot, test_twai_ph2)
PTR.PH4_ON = False   # PH4 pin (RT1): the old PH1 rule (PH4 switches on with the attack order, checked below)
ab1, ab2, _b = phalanx_pair()
PTR.PH4_ON = True
check("phalanx off for a far target (PH1 rule, PH4 off)", not any("dylans_test_2" in a for a in ab1), ab1)
check("phalanx on for enemy infantry 30 m in front (PH1 rule, PH4 off)", any("dylans_test_2" in a for a in ab2), ab2)
ab1, ab2, b = phalanx_pair()
check("PH4 (owner 23.11.): the attack order on E1.4 75 m away switches the phalanx on before the melee",
      any("dylans_test_2" in a for a in ab1), ab1)
check("PH4: with enemy infantry 30 m in front the phalanx stays on (no toggle, belief on)",
      not any("dylans_test_2" in a for a in ab2) and b == "on", (ab2, b))
PKW.PH2_ON = True

# 4. Javelin rider without ammunition: Claude's attack becomes a real attack (no keep_range)
t = tactician()
st = state(lage(300), 300)
t.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.4", "seconds": 40}], st)
gs = t.directive_groups(st, t.foes(st), set())
g = [x for x in gs if "A1.5" in x["units"]][0]
check("rider without ammunition: attack without distance", not g.get("keep_range_m"), g)
# with ammunition: the distance stays (ADV45 pin: the old shoot group; the hint is checked in test_twai_adv45)
ADV45_KEEP, __import__("twai_advhint").ADV45_ON = __import__("twai_advhint").ADV45_ON, False
us = lage(300)
us[4]["ammo"] = 200.0
st = state(us, 300)
t = tactician()
t.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.4", "seconds": 40}], st)
g = [x for x in t.directive_groups(st, t.foes(st), set()) if "A1.5" in x["units"]][0]
check("rider with ammunition: shoots from a distance", g.get("keep_range_m") == 70, g)
__import__("twai_advhint").ADV45_ON = ADV45_KEEP

# 5. The directive goes on while the target fights
t = tactician()
st = state(lage(400), 400)
t.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.4", "seconds": 30}], st)
st = state(lage(445), 445)
gs = t.directive_groups(st, t.foes(st), set())
check("attack directive goes on after it ran out", any("A1.5" in x["units"] for x in gs), t.directives)
st = state(lage(530), 530)
gs = t.directive_groups(st, t.foes(st), set())
check("... but at most 120 s", not any("A1.5" in x["units"] for x in gs))

# 6. Hammer with a guard: chaser twice at the same target -> target blocked, no swinging back and forth
t = tactician()
t.assign["A1.5"] = ("E1.2", 0)
for k, (cz, tick) in enumerate([(30, 500), (300, 530), (35, 560)]):
    us = lage(tick)
    us[4]["ammo"] = 0.0
    us[4]["x"], us[4]["z"] = 60.0, 250.0
    us[5]["x"], us[5]["z"] = 60.0, 250.0 + cz         # E1.1 as chaser, free (no own unit beside it)
    st = state(us, tick)
    t.chase.clear() if k == 1 else None
    fwd, lat = t.axes()
    t.flank_order(st, st["by_id"]["A1.5"], t.foes(st), -1, fwd, lat)
check("hammer: guarded target E1.2 is blocked", t.blocked("A1.5", "E1.2", 561), t.block)

# 7. General: strike on skirmishers without ammunition, but not when free enemy riders stand at the target
t = tactician()
t.personality = {"aggression": 5}
us = lage(600, e11=(400, 500))         # enemy riders far away
for u in us:
    t.init_men.setdefault(u["id"], u["men"])
us[8]["x"], us[8]["z"] = 250.0, 380.0   # E1.4 without ammunition 120 m in front of the general
st = state(us, 600)
t.step(st, {})
check("general: strike on skirmishers without ammunition", "strike" in (t.notes.get("A1.1") or ""), t.notes.get("A1.1"))
t = tactician()
t.personality = {"aggression": 5}
us = lage(600, e11=(260, 400))         # enemy riders right at E1.4
us[8]["x"], us[8]["z"] = 250.0, 380.0
for u in us:
    t.init_men.setdefault(u["id"], u["men"])
st = state(us, 600)
t.step(st, {})
check("general: no strike when enemy riders are at the target", "strike" not in (t.notes.get("A1.1") or ""), t.notes.get("A1.1"))

# 8. Endgame mode by fighting spirit: only the general left, the enemy far stronger
def endgame(aggr):
    t = tactician({"A1.1": "general"})
    t.personality = {"aggression": aggr}
    t.map_bounds = (-500, 650, -490, 660)
    t.start_center = (14.0, -200.0)
    us = [unit("A1.1", 450, 250, 75), unit("E1.1", 300, 330, 61), unit("E1.2", 200, 330, 173, bearing=0.0),
          unit("E1.3", 100, 250, 118), unit("E1.4", 330, 460, 40, ammo=0.0)]
    for u in us:
        t.init_men[u["id"]] = {"E1.1": 75, "E1.2": 192, "E1.3": 225, "E1.4": 132}.get(u["id"], u["men"])
    st = state(us, 900)
    t.step(st, {})
    return t
t = endgame(2)
p = t.flee_pt
check("endgame mode low fighting spirit: retreat", t.endgame == "flight" and "pulls back" in t.notes.get("A1.1", ""), t.notes)
check("retreat away from the enemies and not into the corner",
      p is not None and min(T.dist(p, (e[0], e[1])) for e in ((300, 330), (200, 330))) > 150
      and min(p[0] - (-500), 650 - p[0], p[1] - (-490), 660 - p[1]) > 40, p)
t = endgame(9)
check("endgame mode high fighting spirit: attacks the weak", t.endgame == "strike" and "attacks" in t.notes.get("A1.1", ""), t.notes)
check("endgame mode reports to Claude", any("Endgame mode" in r for r in t.ask_reasons), t.ask_reasons)

# 9. The short report shows what the unit really does, and idleness
t = tactician()
t.assign = {"A1.4": ("E1.1", 0)}
for k in range(12):
    st = state(lage(700 + k), 700 + k)
    t.step(st, {"A1.4": "attacks E1.1"})
txt = t.briefing(st, ["x"], full=False)
line = [l for l in txt.splitlines() if l.startswith("A1.4")][0]
check("short report: doing and IDLE", "doing: attacks E1.1" in line and "IDLE" in line, line)
line3 = [l for l in txt.splitlines() if l.startswith("A1.3")][0]
check("short report: melee with", "melee with" in line3, line3)

# 10. The executor resends standing attacks from 40 m on
ex = X.Executor()
ex.last["A1.4"] = ("attack", "E1.1", None)
ex.sent["A1.4"] = 0
ex._foe_pos = {"E1.1": (298.0, 372.0)}
u = unit("A1.4", 237, 326)
check("executor: resend an attack from standing (76 m)", ex.changed("A1.4", ("attack", "E1.1", None), u, 20))

# 11. Map: legend, road instead of river, rounding of the rotation, status
leg = TT.load_legend()
check("legend loaded (road, water, wall, gate)", all(k in [c["key"] for c in leg["cells"]]
                                                           for k in ("road", "water", "wall", "gate")))
pr = TT.terrain_prompt("x.png")
check("the task says: a dark line is a road", "ROAD" in pr and "not call a dark line" in pr)
ter = {"terrain": ["." * 24] * 24, "heights": ["4" * 24] * 24, "hills": [], "woods": [{"cell": [3, 3], "radius": 1.5}],
       "crossings": [], "armies": [{"cell": [3, 12], "color": "yellow", "side": "unknown"},
                                   {"cell": [19, 12], "color": "red", "side": "unknown"}],
       "lines": [{"kind": "road", "cells": [[0, 8], [8, 9], [14, 11], [23, 15]]}], "points": []}
ter = TT.clean_terrain(ter)
check("forest in the grid too", ter["terrain"][3][3] == "T", ter["terrain"][3])
st = state([unit("A1.1", 14, -216), unit("A1.3", 14, -200), unit("E1.1", 283, 347), unit("E1.2", 300, 380)], 11)
fr, why = TT.calibrate(ter, st, {})
check("rotation rounded to 0 degrees", "rotation 0 degrees" in why, why)
txt = TT.render(ter, fr)
check("road in the text for Claude", "Road via" in txt and "R Road" not in txt.split("Terrain:")[0] or "Road via" in txt, txt[:400])
d = tempfile.mkdtemp()
TT.write_status(d, state="analyzing", fight=__import__("time").time())
check("map status: analysis running", TT.map_pending(d))
TT.write_status(d, state="done", fight=__import__("time").time())
check("map status: done", not TT.map_pending(d))

# 12. Fighting spirit from twai_prebattle.txt
d = tempfile.mkdtemp()
with open(os.path.join(d, "twai_prebattle.txt"), "w") as f:
    f.write("player_faction=rom_epirus\nattacker.faction=rom_rome\ndefender.faction=rom_epirus\n"
            "attacker.skill=general_ferocious_warrior_1\nattacker.trait=dei_changing_trait_brawler level=2 points=2\n")
eff = os.path.join(d, "eff.json")
with open(eff, "w") as f:
    json.dump({"skills": {"general_ferocious_warrior_1": {"name": "Ferocious Warrior", "levels": {"1": [
        {"effect": "rom_general_attribute_mod_zeal", "value": 1.0}]}}}, "traits": {}}, f)
p = T.general_personality(d, eff)
check("fighting spirit: zeal 2+1, brawler 2 -> 5", p and p["aggression"] == 5, p)

print("RESULT: OK" if not fails else "RESULT: FAILED (%d)" % len(fails))


# 13. The battle plan waits for the map (twai_general2.Commander)
import time as _time
import twai_general2 as G2


class FakeBackend:
    model = "fake"
    usage = None
    tokens = None

    def __init__(self):
        self.asked = []

    def start(self):
        pass

    def stop(self):
        pass

    def ask(self, text, timeout=None):
        self.asked.append(text)
        return {"intent": "plan", "keep_plan": True}, None


d = tempfile.mkdtemp()
TT.write_status(d, state="analyzing", fight=_time.time())
box = {"txt": None}
be = FakeBackend()
cmd = G2.Commander(be, DB, d, lambda s: None, G2.NullDiag(), terrain=lambda st, quiet=False: box["txt"])
st = state(lage(11), 11)
cmd.tick(st)
_time.sleep(0.05)
check("the plan waits while the map is analysed", cmd.pending is None and not be.asked and cmd.map_gate == "wait",
      cmd.map_gate)
box["txt"] = "TERRAIN MAP test"
cmd.tick(state(lage(12), 12))
for _ in range(50):
    if cmd.pending is None and be.asked:
        break
    _time.sleep(0.02)
    cmd.collect(state(lage(12), 12))
check("the plan comes with the map", be.asked and "TERRAIN MAP test" in be.asked[0], be.asked[:1])
print("RESULT 13: OK" if not fails else "RESULT: FAILED (%d)" % len(fails))
