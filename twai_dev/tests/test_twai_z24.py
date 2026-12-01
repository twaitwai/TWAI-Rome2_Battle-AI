"""test_twai_z24.py - Z24: ammunition by target (heavy, whistling, poison, flaming, explosive pots) and artillery in the
field and the siege attack (twai_artillery.py). Synthetic situations (positions in metres, types from twai_units.json
and twai_ammo.json). Start: PYTHONPATH=. python3 test_twai_z24.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile

import twai_artillery as ART
import twai_siege as SG
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.6": ("3c_Afr_Ballista", "ranged"),
         "A1.7": ("3c_Aux_Armenian_Archers", "ranged"), "A1.8": ("dk_kush_kushite_bowwomen", "ranged"),
         "A1.9": ("3c_Afr_Onager", "ranged"), "A1.10": ("3c_Aux_Archers", "ranged"),
         "E1.1": ("Aux_Ita_Socii_Extraordinarii", "inf"), "E1.2": ("3c_Ala_Alani_Axemen", "inf"),
         "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "E1.4": ("3c_Sas_Armoured_Indian_War_Elephants", "other"),
         "E1.5": ("3c_Afr_Ballista", "ranged")}


def unit(uid, x, z, men=150, ammo=None):
    typ, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": ammo, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos, men=None, ammo=None):
    men, ammo = men or {}, ammo or {}
    us = [unit(k, x, z, men.get(k, 150), ammo.get(k)) for k, (x, z) in pos.items()]
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(game_dir=None, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "missile", "A1.7": "missile",
               "A1.8": "missile", "A1.9": "missile", "A1.10": "missile"}
    t.phase = "deploy"
    t.phase_since = 0
    t.game_dir = game_dir
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def attack(uid, target):
    return {"name": "x", "units": [uid], "task": "attack", "target": target}


def ammo_lines(t, a, st, groups, carriers=None, only=None):
    out = [l for l in a.lines(t, st, groups, carriers or {}) if ",ammo," in l]
    return [l for l in out if l.startswith("o=%s," % only)] if only else out


print("--- 1. data: artillery in twai_ammo.json, shot types")
A = SG.ammo_table()
check("ballista: stone, flaming stone, explosive pots", A.get("3c_Afr_Ballista") == {
    "d": "stone", "art": 1, "explosive": "explosive_pot_artillery", "flaming": "stone_flammable"}, A.get("3c_Afr_Ballista"))
check("onager: carcass (poison) and flaming rock, no pots", "poison" in A["3c_Afr_Onager"] and "explosive" not in A["3c_Afr_Onager"])
check("175 artillery types", sum(1 for v in A.values() if v.get("art")) == 175)
check("shot type of stone_flammable = artillery_flammable", ART.shot_of("stone_flammable", "flaming", True) == "artillery_flammable")
check("shot type of the heavy arrow = small_arm_heavy", ART.shot_of("arrow_recurve_heavy", "heavy", False) == "small_arm_heavy")
check("artillery range from the stone: 435 m, minimum 60 m", ART.ranges(tactician(), unit("A1.6", 0, 0)) == (435.0, 60.0))

print("--- 2. heavy arrows against armour, switch through normal")
t, a = tactician(), ART.Ammo()
P = {"A1.2": (0, -40), "A1.7": (0, -60), "E1.1": (0, 60), "E1.2": (80, 60)}
st = scene(0, P)
l = ammo_lines(t, a, st, [attack("A1.7", "E1.1")])
check("armoured target 120 m (armour 60): heavy arrows", l == ["o=A1.7,ammo,flaming,small_arm_heavy"], l)
st = scene(2, P)
check("same target: nothing new", ammo_lines(t, a, st, [attack("A1.7", "E1.1")]) == [])
t, a = tactician(), ART.Ammo()
P2 = dict(P)
P2["E1.1"] = (0, 100)
l = ammo_lines(t, a, scene(0, P2), [attack("A1.7", "E1.1")])
check("armoured target 160 m (heavy arrows reach 145 m): default", l == [], l)
l = ammo_lines(t, a, scene(0, P), [attack("A1.7", "E1.2")])
check("light target (armour 15): default", l == [], l)
t, a = tactician(), ART.Ammo()
ammo_lines(t, a, scene(0, P), [attack("A1.7", "E1.1")])
car = {"E1.1": {"kind": "tower", "why": "test"}}
l3 = ammo_lines(t, a, scene(3, P), [attack("A1.7", "E1.1")], car)
l9 = ammo_lines(t, a, scene(9, P), [attack("A1.7", "E1.1")], car)
l13 = ammo_lines(t, a, scene(13, P), [attack("A1.7", "E1.1")], car)
l17 = ammo_lines(t, a, scene(17, P), [attack("A1.7", "E1.1")], car)
check("target becomes a carrier: no switch within 8 s", l3 == [], l3)
check("... then back to normal first (bridge keeps one on/off state)", l9 == ["o=A1.7,ammo,normal,small_arm_default"], l9)
check("... then flaming 8 s later", l13 == [] and l17 == ["o=A1.7,ammo,flaming,small_arm_flaming"], (l13, l17))

print("--- 3. whistling in melee, poison before the clash, elephants")
t, a = tactician(), ART.Ammo()
P = {"A1.2": (80, 45), "A1.7": (0, -40), "E1.2": (80, 60)}
l = ammo_lines(t, a, scene(0, P), [attack("A1.7", "E1.2")])
check("light target in melee with A1.2: whistling arrows", l == ["o=A1.7,ammo,flaming,small_arm_whistling"], l)
t, a = tactician(), ART.Ammo()
P = {"A1.2": (0, -40), "A1.8": (0, -60), "E1.2": (0, 50)}
l = ammo_lines(t, a, scene(0, P), [attack("A1.8", "E1.2")])
check("foot 90 m from our line, not in melee: poison arrows", l == ["o=A1.8,ammo,flaming,small_arm_poison"], l)
t, a = tactician(), ART.Ammo()
P = {"A1.2": (0, -40), "A1.10": (0, -60), "E1.4": (0, 40)}
l = ammo_lines(t, a, scene(0, P), [attack("A1.10", "E1.4")])
check("elephants: flaming arrows", l == ["o=A1.10,ammo,flaming,small_arm_flaming"], l)

print("--- 4. artillery ammunition")
t, a = tactician(), ART.Ammo()
P = {"A1.6": (0, -100), "A1.9": (40, -100), "E1.1": (0, 200), "E1.2": (20, 215), "E1.3": (-150, 150)}
st = scene(0, P)
l = ammo_lines(t, a, st, [attack("A1.6", "E1.1"), attack("A1.9", "E1.1")])
check("ballista at packed foot: explosive pots", "o=A1.6,ammo,flaming,artillery_explosive" in l, l)
check("onager (no pots) at packed foot: carcass (poison)", "o=A1.9,ammo,flaming,artillery_poison" in l, l)
t, a = tactician(), ART.Ammo()
l = ammo_lines(t, a, scene(0, P), [attack("A1.6", "E1.3")], only="A1.6")
check("ballista at cavalry: default stone", l == [], l)
t, a = tactician(), ART.Ammo()
bl = {"name": "x", "units": ["A1.6"], "task": "assault", "building": 7, "building_pos": [0, 300]}
l = ammo_lines(t, a, scene(0, P), [bl], only="A1.6")
check("ballista at a gate (assault): flaming stones", l == ["o=A1.6,ammo,flaming,artillery_flammable"], l)
l = ammo_lines(t, a, scene(10, P), [attack("A1.6", "E1.3")], only="A1.6")
check("... back to the stone with its shot type", l == ["o=A1.6,ammo,normal,artillery_default"], l)

print("--- 5. markers, refusals")
gd = tempfile.mkdtemp()
open(os.path.join(gd, ART.RAIN_MARKER), "w").close()
t, a = tactician(gd), ART.Ammo()
l = ammo_lines(t, a, scene(0, P), [bl], only="A1.6")
check("twai_rain.txt: no flaming stones", l == [], l)
os.remove(os.path.join(gd, ART.RAIN_MARKER))
open(os.path.join(gd, ART.AMMO_OFF_MARKER), "w").close()
t, a = tactician(gd), ART.Ammo()
P = {"A1.2": (0, -40), "A1.7": (0, -60), "E1.1": (0, 60)}
l = ammo_lines(t, a, scene(0, P), [attack("A1.7", "E1.1")])
check("twai_ammochoice_off.txt: no heavy arrows", l == [], l)
l = ammo_lines(t, a, scene(1, P), [attack("A1.7", "E1.1")], {"E1.1": {"kind": "tower", "why": "t"}})
check("... but the Z13y flaming rule still works", l == ["o=A1.7,ammo,flaming,small_arm_flaming"], l)
os.remove(os.path.join(gd, ART.AMMO_OFF_MARKER))
t, a = tactician(), ART.Ammo()
a.report("A1.7", "small_arm_heavy", "x")
check("a unit that refused a shot type gets no more switches", ammo_lines(t, a, scene(0, P), [attack("A1.7", "E1.1")]) == [])
a = ART.Ammo()
a.report("*", "", "x")
check("bridge switched ammo off: no lines", ammo_lines(t, a, scene(0, P), [attack("A1.7", "E1.1")]) == [])
check("log line: refused shot type", ART.parse_log_line(
    "12:00:01 Ammo A1.7 small_arm_heavy failed: unit '7' does not support this shot type")[:2] == ("A1.7", "small_arm_heavy"))
check("log line: all off", ART.parse_log_line(
    "Ammo: the first 3 units all refused flaming, flaming orders are ignored for the rest of the battle")[0] == "*")
lp = os.path.join(gd, "twai_log.txt")
open(lp, "w").write("old line\n")
tail = ART.LogTail(lp, every_s=0)
tail.poll(1)
open(lp, "a").write("Ammo A1.9 artillery_poison failed: no\nAmmo A1.6 flaming (artillery_flammable)\n")
check("log tail reads only new refusals", tail.poll(2) == [("A1.9", "artillery_poison", "Ammo A1.9 artillery_poison failed: no")])

print("--- 6. artillery in the field battle")


def art_group(groups, uid="A1.6"):
    return next((g for g in groups if uid in g["units"]), None)


def step(t, k, P, **kw):
    t.step(scene(k, P, **kw))
    return t.last_groups


logs = []
t = tactician(logs=logs)
P = {"A1.1": (0, -120), "A1.2": (-20, -40), "A1.3": (20, -40), "A1.6": (0, -90), "E1.1": (0, 250), "E1.2": (90, 260),
     "E1.3": (-200, 150)}
g = art_group(step(t, 0, P))
check("enemy foot in range (340 m): artillery attacks it, no keep_range", g and g["task"] == "attack" and
      g["target"] in ("E1.1", "E1.2") and not g.get("keep_range_m"), g)
check("not in a missile group", g and g["name"].startswith("Artillery"), g)
P2 = dict(P)
P2["E1.4"] = (-60, 300)
TYPES["E1.4"] = ("3c_Afr_Ballista", "ranged")
t = tactician()
g = art_group(step(t, 0, P2))
check("enemy artillery in range comes first (counter-battery)", g and g.get("target") == "E1.4", g)
TYPES["E1.4"] = ("3c_Sas_Armoured_Indian_War_Elephants", "other")
t = tactician()
P3 = dict(P)
P3["A1.2"] = (0, 240)
P3["E1.2"] = (300, 400)
g = art_group(step(t, 0, P3))
check("no target with an own unit within 35 m (friendly fire)", g and g.get("target") != "E1.1", g)
t = tactician()
P4 = {"A1.1": (0, -160), "A1.2": (-20, -40), "A1.3": (20, -40), "A1.6": (0, -90), "E1.2": (0, -20)}
P4["E1.2"] = (0, -45)
g = art_group(step(t, 0, P4))
check("enemy inside the minimum range and held by A1.2/A1.3: no attack", g and g["task"] != "attack", g)
t = tactician(logs=logs)
P5 = {"A1.1": (0, -160), "A1.2": (-20, -40), "A1.3": (20, -40), "A1.6": (0, -90), "E1.3": (-130, -150)}
g = art_group(step(t, 0, P5))
check("enemy cavalry 140 m away, nobody holds it: the artillery pulls back (move, walking)",
      g and g["task"] == "move" and not g.get("run"), g)
check("... behind its own foot (away from the cavalry)", g and g["to"][1] > -90, g)
check("... logged", any("pulls back from E1.3" in x for x in logs), logs[-5:])
t = tactician()
g = art_group(step(t, 0, {"A1.1": (0, -160), "A1.2": (-20, -40), "A1.3": (20, -40), "A1.6": (200, -300),
                          "E1.1": (0, 800)}))
check("no target in range: goes to its place behind the first line", g and g["task"] == "move" and
      abs(g["to"][1] - (-85)) <= 10, g)
t = tactician()
g = art_group(step(t, 0, {"A1.1": (0, -160), "A1.2": (-20, -40), "A1.3": (20, -40), "A1.6": (0, -85),
                          "E1.1": (0, 800)}))
check("... standing there: halt", g and g["task"] == "halt", g)
t = tactician()
g = art_group(step(t, 0, P, ammo={"A1.6": 0}))
check("no ammunition: behind the army", g and g["task"] == "move" and g["to"][1] < -90, g)
gd2 = tempfile.mkdtemp()
open(os.path.join(gd2, ART.ARTY_OFF_MARKER), "w").close()
t = tactician(gd2)
g = art_group(step(t, 0, P))
check("twai_arty_off.txt: artillery is an ordinary missile unit again", g and g["name"].startswith("Missiles"), g)
t = tactician()
seen = []
for k in range(0, 12):
    t.step(scene(k, P))
    g = art_group(t.last_groups)
    seen.append(g.get("target"))
check("the target stays for ART_STICK_S", len(set(seen)) == 1, seen)
t = tactician()
_plan, abil = t.step(scene(0, P))
check("field step: the ammo line for the artillery's target comes with the step", any(",ammo," in l and l.startswith("o=A1.6")
                                                                         for l in abil), abil)

print("--- 7. siege attack: gate, then towers, then enemies outside")


class City:
    def __init__(self):
        self.pieces = [{"k": 3, "cat": "fort_tower", "pos": (40.0, 0.0), "key": "tower"},
                       {"k": 4, "cat": "fort_tower", "pos": (400.0, 0.0), "key": "tower"},
                       {"k": 5, "cat": "fort_wall", "pos": (20.0, 0.0), "key": "straight"}]

    def is_inside(self, x, z):
        return z > 0


class Att:
    def __init__(self, tac):
        self.tac = tac
        self.sector = {"docks": [({"pos": (-60.0, 0.0)}, None)]}


t = tactician()
t.city = City()
att = Att(t)
gate = {"name": "South gate", "pos": (0.0, 0.0), "k": 2}
P = {"A1.6": (0, -350), "E1.2": (0, 50)}
st = scene(0, P)
check("gate not open: None (shoots the gate as before)", t.arty.siege_job(att, st, st["by_id"]["A1.6"], gate, [], []) is None)
j = t.arty.siege_job(att, st, st["by_id"]["A1.6"], gate, [gate], t.foes(st))
check("gate open: the tower next to the gate", j and j[0]["task"] == "assault" and j[0]["building"] == 3, j)
st["buildings"] = {3: {"health": 0.0}}
P["E1.1"] = (60, -120)
st = scene(0, P)
st["buildings"] = {3: {"health": 0.0}}
j = t.arty.siege_job(att, st, st["by_id"]["A1.6"], gate, [gate], t.foes(st))
check("tower destroyed, far tower covers nothing: an enemy outside the walls", j and j[0].get("target") == "E1.1", j)

print("--- 8. siege attack on the real Brundisium map (greek_port_a small) with a ballista")
import math  # noqa: E402
import twai_paths as PTH  # noqa: E402
GAME = __import__("twai_paths").game_dir()   # TWAI_GAME, config.json or Steam auto-detect
KARTEN = PTH.data_path(GAME, "twai_karten")
city = None
if os.path.isdir(KARTEN):
    import twai_stadt as S
    try:
        city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    except Exception as ex:  # noqa
        print("city map not readable:", ex)
if city is None:
    print("SKIP  section 8 (no twai_karten in %s)" % KARTEN)
else:
    TYPES.update({"A1.4": ("Rom_Hastati_Early_Allied", "inf"), "E1.6": ("Rom_Hastati_Early_Allied", "inf")})
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE"}
    t.city, t.city_ok = city, True
    t.place_fn = city.place_of if hasattr(city, "place_of") else None
    P = {"A1.1": (-480, 160), "A1.2": (-420, 100), "A1.3": (-425, 130), "A1.4": (-430, 160), "A1.6": (-470, 120),
         "E1.6": (-60, 100)}
    st = scene(100, P)
    plan, abil = t.step(st)
    sa = t.siege_attack
    gate = sa.sector["gate"]
    g = {x: grp for grp in t.last_groups for x in grp["units"]}
    check("gate closed: the ballista shoots the main gate (%s, building %s)" % (gate["name"], gate["k"]),
          g["A1.6"]["task"] == "assault" and g["A1.6"]["building"] == gate["k"], g["A1.6"])
    check("... with burning stones", any(l == "o=A1.6,ammo,flaming,artillery_flammable" for l in abil), abil)
    st = scene(130, P)
    st["buildings"] = {gate["k"]: {"health": 0.0}}
    plan, abil = t.step(st)
    g = {x: grp for grp in t.last_groups for x in grp["units"]}
    tw = {p["k"]: p for p in city.pieces if p["cat"] == "fort_tower"}
    gk = g["A1.6"].get("building")
    check("gate broken: the ballista shoots a tower next to the gate", g["A1.6"]["task"] == "assault" and gk in tw and
          math.hypot(tw[gk]["pos"][0] - gate["pos"][0], tw[gk]["pos"][1] - gate["pos"][1]) <= ART.ART_TOWER_COVER_M,
          g["A1.6"])
    near = sorted(tw.values(), key=lambda p: math.hypot(p["pos"][0] - gate["pos"][0], p["pos"][1] - gate["pos"][1]))
    print("      towers by distance to the gate:", [(p["k"], round(math.hypot(p["pos"][0] - gate["pos"][0],
                                                                         p["pos"][1] - gate["pos"][1]))) for p in near[:4]])
    st = scene(140, P)
    st["buildings"] = {k: {"health": 0.0} for k in list(tw) + [gate["k"]]}
    plan, abil = t.step(st)
    g = {x: grp for grp in t.last_groups for x in grp["units"]}
    check("all towers down, defenders only inside: the ballista holds", g["A1.6"]["task"] == "halt", g["A1.6"])

if fails:
    print("RESULT z24: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(1)
print("RESULT z24: OK (0 errors)")
