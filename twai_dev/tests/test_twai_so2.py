"""test_twai_so2.py - SO2: a city map that PB1 only guessed from the deployment is no settlement evidence for SO1
(twai_sallyfix.py; hooks twai_prebattle_check.apply_city, twai_battlefield.check, twai_general2.Commander.so1).
Session 20261118_221526 battle 2: testdata/so2_prebattle.txt is the file PB1 moved aside (written 22:49:19, player
army 9 units; the battle had one player army of 6 units), testdata/so2_terrain.json the terrain pass 2 of the battle
(open ground, three woods). Start: python twai_dev\\tests\\test_twai_so2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import tempfile
import time
import types

import twai_battlefield as BF
BF.SO1R_ON = False   # SO1 fix 15.12.: this test is about the old attacker/defender flip of a sally (see test_twai_so1r.py for the kept role)
import twai_general2 as G2
import twai_giveup as GU
import twai_prebattle_check as PC
import twai_sallyfix as SF
import twai_startplan as SP
import twai_tactics as T
import twai_terrain

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KV, MT = PC.read_kv(os.path.join(TD, "so2_prebattle.txt"))
with open(os.path.join(TD, "so2_terrain.json"), "r", encoding="utf-8") as f:
    TERRAIN = json.load(f)
PC.PB1_ON = BF.FIELD_CHECK_ON = SF.SALLYFIX_ON = True   # the test of PB1 leaves PB1_ON False
MAPS = {"city": None, "terrain": None}                   # what the fake twai_terrain.newest_map gives
twai_terrain.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": (
    MAPS["city"] if pattern == "*_city.json" else MAPS["terrain"])
twai_terrain.map_pending = lambda game_dir, now=None: False
fails = []
TYPES = {"inf": "Rom_Hastati_Early_Allied", "ranged": "3c_Aux_Archers"}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, kind="inf"):
    return {"id": uid, "side": uid[0], "type": TYPES[kind], "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0, "men": 120, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, counts, buildings=None):
    """counts = {"A1": 16, "E1": 6, ...}; AI units on a 10 m grid round (0, 0), player units round (0, 300)."""
    us = []
    for army, n in counts.items():
        cz = 0.0 if army[0] == "A" else 300.0
        for i in range(n):
            us.append(unit("%s.%d" % (army, i + 1), 10 * (i % 5) - 20, cz + 10 * (i // 5) - 10,
                           "ranged" if i % 4 == 3 else "inf"))
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us},
            "buildings": buildings or {}}


class FakeCity:
    """Square walled city: inside = |x|, |z| <= r round (0, 0)."""

    def __init__(self, r=80.0):
        self.tile, self.size, self.r = "settlement_persian_cities/persian_city_a", "large", r
        self.inside, self.walled = object(), True
        self.city = types.SimpleNamespace(deploy={})
        self.plaza, self.plaza_r = (0.0, 0.0), 10.0
        self.bounds = (-300, 300, -300, 300)
        self.gates = []

    def is_inside(self, x, z):
        return abs(x) <= self.r and abs(z) <= self.r

    def wall_dist(self, x, z):
        return abs(max(abs(x), abs(z)) - self.r)

    def place_of(self, x, z):
        return "in the city"

    def text(self):
        return "City %s (test)." % self.tile


def game():
    """Game folder as in the session: no twai_prebattle.txt (moved aside), twai_stadt_ziele.txt 5 hours old."""
    d = tempfile.mkdtemp(prefix="twai_so2_")
    p = os.path.join(d, "twai_stadt_ziele.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write("tile=settlement_greek_ports/greek_port_a|small\n")
    t = time.time() - 5 * 3600
    os.utime(p, (t, t))
    return d


def guessed(zone=None, battle=None):
    """Commander after PB1 apply_city picked FakeCity (as 22:50:15); siege mode has run (wall roles, a gate block)."""
    logs = []
    cm = G2.Commander(G2.NoBackend(), DB, game(), logs.append, G2.NullDiag())
    cm.tac.battle = battle
    m = FakeCity()
    PC.apply_city(cm, (1.62, 0.81, zone), m)
    cm.tac.siege_on, cm.tac.siege_roles, cm.tac.gates_hot = True, {"A1.14": ("wall", None)}, {"west"}
    return cm, m, logs


def bf(cm, logs, st, pending=False, now=None):
    return BF.check(cm.tac, st=st, game_dir=cm.dir, log=logs.append, pending=pending, now=now)


ST = scene(30, {"A1": 16, "E1": 6})
NOW_MAP = dict(TERRAIN, created=time.time())          # the session map, made for this battle

# --- 1. PB1 roster (goal 1): the session file was rightly moved aside, reinforcements still fit
r = PC.reasons(KV, scene(5, {"A1": 16, "E1": 6}), MT, now=MT + 48)
check("session file vs battle 2 (E1 6, A1 16): stale, the player army of 9 is not in the battle",
      len(r) == 1 and "has 9 units in the file, armies in the battle 6" in r[0], r)
check("reinforcement army on top (E1 9 + E2 5, AI 16): accepted",
      PC.reasons(KV, scene(5, {"A1": 16, "E1": 9, "E2": 5}), MT, now=MT + 48) == [])
check("reinforcements merged into army 1 (E1 14) and extra AI armies (A1 3 + A2 12): accepted",
      PC.reasons(KV, scene(5, {"A1": 3, "A2": 12, "E1": 14}), MT, now=MT + 48) == [])
check("one unit already lost (E1 8 of 9): accepted (ROSTER_TOL)",
      PC.reasons(KV, scene(5, {"A1": 16, "E1": 8}), MT, now=MT + 48) == [])
r = PC.reasons(KV, scene(5, {"A1": 16, "E1": 9}), MT, now=MT + PC.PB_MAX_AGE_S + 60)
check("fitting roster but 31 min old: stale (time check kept)", len(r) == 1 and "min before the battle" in r[0], r)
r = PC.reasons(dict(KV, not_fought="button_autoresolve 22:49:21"), scene(5, {"A1": 16, "E1": 9}), MT, now=MT + 48)
check("fitting roster but marked not fought: stale", len(r) == 1 and "not fought" in r[0], r)

# --- 2. the session chain: PB1 guess without zone check, terrain map of this battle shows open ground
with open(SF.__file__, "r", encoding="utf-8") as f:
    check("switch SALLYFIX_ON is on by default (module source)", "\nSALLYFIX_ON = True\n" in f.read())
MAPS["terrain"] = NOW_MAP
cm, m, logs = guessed()
b = cm.tac.battle
check("PB1 guess as in the session: siege, AI defends, pb1, pick without zone, siege_def, city text",
      b["kind"] == "siege" and b["ai"] == "defender" and b.get("pb1") and cm.tac._so2_pick == (m, None)
      and SF.weak_guess(cm.tac) and cm.tac.siege_def() and "City settlement_persian_cities" in cm.terrain_text, b)

cp, _m, lp = guessed()
check("map evaluation still running: undecided",
      not bf(cp, lp, ST, pending=True) and BF.decision(cp.tac) is None and cp.tac.city is _m)

cm.terrain = lambda st, quiet=False: "FIELD MAP (test)"   # what twai_terrain.terrain_text renders from pass 2
cm.so1(ST)
b = cm.tac.battle
check("Commander.so1: field battle, AI attacks, sally, text without campaign data",
      b["kind"] == "field" and b["ai"] == "attacker" and b.get("sally") is True and BF.decision(cm.tac) == "field"
      and b["text"].startswith("BATTLE TYPE FIELD (no campaign data; the city map was only guessed"), b)
t = cm.tac
check("guessed city and siege state dropped: city, places, bounds, siege_on, roles, gate blocks",
      t.city is None and t.place_fn is None and t.map_bounds is None and t.siege_on is False
      and not t.siege_def() and not t.siege_known_def() and t.siege_roles == {} and t.gates_hot == set(),
      (t.city, t.siege_on, t.siege_roles, t.gates_hot))
check("twai_terrain LAST_CITY / LAST_PLACE / LAST_BOUNDS of this game folder cleared",
      all(cm.dir not in c for c in (twai_terrain.LAST_CITY, twai_terrain.LAST_PLACE, twai_terrain.LAST_BOUNDS)))
check("commander: PB1 city text replaced by the field terrain map, not sent yet, no city from it",
      cm.terrain_text.endswith("FIELD MAP (test)") and cm.terrain_sent is False and cm.tac.city is None,
      cm.terrain_text)
want = ["SO2: city map settlement_persian_cities/persian_city_a large was only guessed",
        "SO2: city map settlement_persian_cities/persian_city_a large was only guessed from the deployment and the "
        "terrain map of this battle shows open ground",
        "Sally out: campaign said settlement_standard (PB1 guess, no campaign data), battlefield is open ground",
        "SO2: guessed city text removed, terrain map of this battle loaded"]
check("log lines SO2 (note, drop, terrain) and SO1 (labelled PB1 guess)",
      all(any(l.startswith(w) for l in logs) for w in want), [l for l in logs if "SO2" in l or "Sally" in l])
p = GU.profile(t)
check("give-up profile field attack, field strategy for the start plan",
      (p["kind"], p["side"]) == ("field", "attack")
      and SP.strategy_files(b["kind"], b["ai"])[0] == "strategy_field.md", p)
check("PB1 fallback does not pick again (field battle)", not PC._wants(t) and PC.city_fallback(cm, ST) is None)

# --- 3. the guess stays when the battlefield may be a settlement
MAPS["terrain"] = None
c2, _m, l2 = guessed()
check("no terrain map of this battle: siege stays", not bf(c2, l2, ST) and c2.tac.battle["kind"] == "siege"
      and c2.tac.city is _m and any("SO2: city map only guessed, no terrain map" in l for l in l2), l2)
MAPS["terrain"] = dict(TERRAIN, created=time.time() - 1200)
c2, _m, l2 = guessed()
check("terrain map from an earlier battle: siege stays", not bf(c2, l2, ST) and c2.tac.battle["kind"] == "siege"
      and any("from an earlier battle" in l for l in l2), l2)
MAPS["terrain"] = dict(NOW_MAP, points=[{"kind": "gate", "cell": [10, 10]}])
c2, _m, l2 = guessed()
check("terrain map with a gate: siege stays", not bf(c2, l2, ST) and c2.tac.battle["kind"] == "siege", l2)
MAPS["terrain"] = NOW_MAP
c2, _m, l2 = guessed()
st_b = scene(30, {"A1": 16, "E1": 6}, buildings={1: {"health": 1.0}})
c3, _m3, l3 = guessed()
os.utime(os.path.join(c3.dir, "twai_stadt_ziele.txt"), None)    # written now: for this battle
check("b= building lines / fresh twai_stadt_ziele.txt: siege stays",
      not bf(c2, l2, st_b) and c2.tac.battle["kind"] == "siege" and not bf(c3, l3, ST)
      and c3.tac.battle["kind"] == "siege", (l2, l3))
MAPS["city"] = {"tile": "settlement_persian_cities/persian_city_a", "size": "large"}
c2, _m, l2 = guessed()
check("city map file of this battle (*_city.json): siege stays", not bf(c2, l2, ST)
      and c2.tac.battle["kind"] == "siege" and c2.tac.city is _m, l2)
MAPS["city"] = None
c2, _m, l2 = guessed(zone=0.9)
check("PB1 pick with a zone match: a city map, siege stays", not SF.weak_guess(c2.tac) and not bf(c2, l2, ST)
      and c2.tac.battle["kind"] == "siege" and any("(city map loaded)" in l for l in l2), l2)
SIEGE = T.battle_kind(kv={"pb.battle_type": "settlement_standard", "pb.seige_battle": "true",
                          "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})
logs4 = []
t4 = T.Tactician(DB, log=logs4.append)
t4.battle, t4.city = dict(SIEGE), FakeCity()
check("campaign siege with a real city map (no PB1 pick): siege stays (SO1 unchanged)",
      not BF.check(t4, st=ST, game_dir=game(), log=logs4.append, pending=False) and t4.battle["kind"] == "siege"
      and t4.city is not None and not SF.weak_guess(t4), logs4)
c2, _m, l2 = guessed(battle=dict(SIEGE))
check("campaign siege, PB1 pick without zone, open ground: field battle (SO1 as designed), city dropped",
      bf(c2, l2, ST) and c2.tac.battle["kind"] == "field" and c2.tac.city is None
      and any("(city map guessed by PB1)" in l for l in l2), l2)

# --- 4. switch off: the guessed city map counts as a city map (old behaviour)
SF.SALLYFIX_ON = False
c2, _m, l2 = guessed()
check("switch off: PB1 guess = city map loaded, siege stays, no pick remembered",
      not bf(c2, l2, ST) and c2.tac.battle["kind"] == "siege" and BF.decision(c2.tac) == "kept"
      and getattr(c2.tac, "_so2_pick", None) is None and any("(city map loaded)" in l for l in l2)
      and not any("SO2" in l for l in l2), l2)
SF.SALLYFIX_ON = True

print("RESULT so2: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
