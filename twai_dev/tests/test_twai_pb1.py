"""test_twai_pb1.py - PB1: stale twai_prebattle.txt (twai_prebattle_check.py, hooks in twai_general2.Commander, mark in
twai_campaign3.lua). Synthetic files in a temp folder (numbers from game test 20261113_012904: battle 1 had the
Arretium file of an encircle, 9 against 10 units, in a Brundisium battle with 14 player units). Never the game folder."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import tempfile
import time
import types

import twai_general2 as G2
import twai_prebattle_check as PC
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"cav": "Rom_General", "inf": "Rom_Hastati_Early_Allied", "ranged": "3c_Aux_Archers", "ship": "Rom_General"}


def unit(uid, x, z, kind="inf"):
    return {"id": uid, "side": uid[0], "type": TYPES[kind], "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0, "men": 120, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, counts, ships=0, ai_at=(0.0, 0.0), pl_at=(0.0, 300.0)):
    """counts = {"A1": 16, "E1": 14, ...}; AI units on a 10 m grid round ai_at, player units round pl_at."""
    us = []
    for army, n in counts.items():
        cx, cz = ai_at if army[0] == "A" else pl_at
        for i in range(n):
            us.append(unit("%s.%d" % (army, i + 1), cx + 10 * (i % 5) - 20, cz + 10 * (i // 5) - 10,
                           "ranged" if i % 4 == 3 else "inf"))
    for i in range(ships):
        us.append(unit("A1.%d" % (100 + i), 500, 500, "ship"))
    return {"tick": tick, "phase": "deploy", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def prebattle(d, att_units, def_units, player="rom_rome", marked=False, age_s=0.0):
    p = os.path.join(d, PC.PREBATTLE)
    L = ["time=1794529536", "clock=01:24:41", "event=PendingBattle", "pending_battle=ok", "pb.seige_battle=true",
         "pb.battle_type=settlement_unfortified", "attacker.faction=rom_rome", "attacker.region=emp_latium_arretium",
         "attacker.units=%d" % att_units, "defender.faction=rom_etruscan", "defender.region=emp_latium_arretium",
         "defender.in_settlement=true", "defender.units=%d" % def_units, "player_faction=" + player, "end"]
    if marked:
        L.append("not_fought=button_retreat 01:24:46")
    with open(p, "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    if age_s:
        t = time.time() - age_s
        os.utime(p, (t, t))
    return p


class FakeCity:
    """Square walled city for Tactician.city_fit: inside = |x - cx|, |z - cz| <= r."""

    def __init__(self, tile, cx, cz, r=60.0, walls=True):
        self.tile, self.size, self.cx, self.cz, self.r = tile, "small", cx, cz, r
        self.inside = object() if walls else None
        self.city = types.SimpleNamespace(deploy={})
        self.plaza, self.plaza_r = (cx, cz), 10.0
        self.bounds = (cx - 300, cx + 300, cz - 300, cz + 300)
        self.gates = []

    def is_inside(self, x, z):
        return abs(x - self.cx) <= self.r and abs(z - self.cz) <= self.r

    def wall_dist(self, x, z):
        return abs(max(abs(x - self.cx), abs(z - self.cz)) - self.r)

    def place_of(self, x, z):
        return "in %s" % self.tile

    def text(self):
        return "City %s (test)." % self.tile


def commander(d, logs):
    return G2.Commander(G2.NoBackend(), DB, d, logs.append, G2.NullDiag())


# --- 1. switch and roster rules
with open(PC.__file__, "r", encoding="utf-8") as f:
    check("switch PB1_ON is on by default (module source, owner wish 17.11.)", "\nPB1_ON = True\n" in f.read())
st1 = scene(2, {"A1": 16, "E1": 14}, ships=2)          # Brundisium battle 1: 16 AI units + 2 ships, 14 player units
arm = PC.armies(st1)
check("armies per side and army number, ships not counted", arm == {"A": {1: 16}, "E": {1: 14}}, arm)
kv = {"player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "rom_etruscan",
      "attacker.units": "9", "defender.units": "10"}
check("player role from player_faction", PC.player_role(kv) == "attacker" and PC.player_role(
    dict(kv, player_faction="rom_etruscan")) == "defender" and PC.player_role(dict(kv, player_faction="nil")) is None)
check("13.11. battle 1: 14 player units against 9 in the file is no roster verdict (extra units are fine)",
      PC.roster_reason(kv, st1) is None)
check("reinforcements already in army 1 at tick 15 (own and enemy) do not make the file stale",
      PC.roster_reason(kv, scene(PC.ROSTER_MAX_TICK, {"A1": 26, "E1": 17})) is None)
r = PC.roster_reason(kv, scene(2, {"A1": 16, "E1": 7}))
check("player army with fewer units than the file minus ROSTER_TOL is stale, one lost unit is fine",
      r and "player" in r and PC.roster_reason(kv, scene(2, {"A1": 16, "E1": 8})) is None, r)
kv2 = dict(kv, **{"defender.faction": "rom_epirus", "attacker.units": "14", "defender.units": "2"})
check("13.11. battle 2: 14 player units fit, AI 2 + garrison 16 fits",
      PC.roster_reason(kv2, scene(2, {"A1": 18, "E1": 14})) is None)
kv3 = {"player_faction": "rom_epirus", "attacker.faction": "rom_rome", "defender.faction": "rom_epirus",
       "attacker.units": "20", "defender.units": "12"}
check("player defends the city: AI attacker 20 = 20, player 12 + garrison = 14 fits",
      PC.roster_reason(kv3, scene(1, {"A1": 20, "E1": 14})) is None)
check("AI attacker with 13 instead of 20 units is stale", PC.roster_reason(kv3, scene(1, {"A1": 13, "E1": 14})))
check("AI attacker with 27 instead of 20 units (reinforcements in army 1) fits",
      PC.roster_reason(kv3, scene(1, {"A1": 27, "E1": 14})) is None)
kvx = dict(kv, player_faction="rom_carthage")
check("role mismatch: noted, but alone not stale (allied reinforcement)",
      PC.role_reason(kvx) and not any("neither attacker" in x for x in PC.reasons(kvx, None))
      and PC.role_reason(kv) is None and PC.role_reason(dict(kv, player_faction="nil")) is None)
check("player army of the file as a second army (E2) fits",
      PC.roster_reason(dict(kv, **{"attacker.units": "12"}), scene(2, {"A1": 16, "E1": 9, "E2": 12})) is None)
check("no roster verdict after ROSTER_MAX_TICK (reinforcements join army 1)",
      PC.roster_reason(kv, scene(PC.ROSTER_MAX_TICK + 5, {"A1": 16, "E1": 14})) is None)
check("no roster verdict with an unknown player or an empty side",
      PC.roster_reason(dict(kv, player_faction="nil"), st1) is None
      and PC.roster_reason(kv, scene(2, {"E1": 14})) is None)

# --- 2. file reasons and the move aside (temp folder)
with tempfile.TemporaryDirectory() as d:
    kvm, mt = PC.read_kv(prebattle(d, 14, 2, marked=True))
    check("campaign mark not_fought makes the file stale", any("not fought" in x for x in PC.reasons(kvm, None, mt)))
    check("break siege (besieger withdraws) counts as gone like withdraw, whatever the button is called",
          all(any("not fought" in x for x in PC.reasons(dict(kvm, not_fought=b + " 01:24:46"), None, mt))
              for b in ("button_withdraw", "button_break_siege", "button_lift_siege")))
    kvo, mt = PC.read_kv(prebattle(d, 14, 2, age_s=PC.PB_MAX_AGE_S + 60))
    check("file older than 30 min is stale", any("min before" in x for x in PC.reasons(kvo, None, mt)))
    kvf, mt = PC.read_kv(prebattle(d, 14, 2))
    check("fresh file with a fitting roster is plausible", PC.reasons(kvf, scene(2, {"A1": 18, "E1": 14}), mt) == [])

    logs = []
    prebattle(d, 20, 10)          # 20 player units in the file, 14 in the battle: fewer is stale
    PC.PB1_ON = True
    cm = commander(d, logs)
    cm.setup(st1)
    check("switch on: stale file moved aside, battle type unknown, warning in the log",
          not os.path.exists(os.path.join(d, PC.PREBATTLE)) and os.path.exists(os.path.join(d, PC.STALE))
          and cm.tac.battle is None and any("PB1 WARNING" in s for s in logs), [s for s in logs if "PB1" in s])
    os.remove(os.path.join(d, PC.STALE))
    prebattle(d, 9, 10)
    PC.PB1_ON = False
    cm = commander(d, [])
    cm.setup(st1)
    check("switch off: the file stays and is read as before (siege, AI defends)",
          os.path.exists(os.path.join(d, PC.PREBATTLE)) and (cm.tac.battle or {}).get("kind") == "siege"
          and (cm.tac.battle or {}).get("ai") == "defender", cm.tac.battle)
    prebattle(d, 14, 10)
    PC.PB1_ON = True
    cm = commander(d, [])
    cm.setup(st1)
    PC.PB1_ON = False
    check("switch on, fitting file: kept and read", os.path.exists(os.path.join(d, PC.PREBATTLE))
          and (cm.tac.battle or {}).get("kind") == "siege")

# --- 3. city map from the deployment (Tactician.city_fit)
tac = T.Tactician(DB)
right, wrong = FakeCity("fake/brundisium", 0.0, 0.0), FakeCity("fake/arretium", 600.0, 600.0)
us, them = PC.deployment(st1)
best = PC.pick_city(tac, [wrong, right], us, them)
check("pick_city: the city with the AI inside wins", best and best[1] is right and best[0][1] >= 0.99, best)
check("pick_city: no city fits -> None", PC.pick_city(tac, [wrong], us, them) is None)
check("deployment: AI placeholder (all within 20 m) -> None",
      PC.deployment(scene(1, {"A1": 4, "E1": 4}, ai_at=(0.0, 0.0))) is not None
      and PC.deployment({"units": [unit("A1.%d" % i, 1.0 * i, 0.0) for i in range(1, 5)] + [unit("E1.1", 0, 300)]})
      is None)
b = PC.battle_for(right)
check("battle_for: walled city -> siege, AI defends", b["kind"] == "siege" and b["ai"] == "defender", b)

with tempfile.TemporaryDirectory() as d:
    logs = []
    cm = commander(d, logs)
    cm._pb1_gone = True
    old = PC.candidates
    PC.candidates = lambda game_dir: [("fake/arretium", "small"), ("fake/brundisium", "small")]
    loader = lambda game_dir, pairs: [wrong, right]   # noqa: E731
    gt1 = PC.CP.CITYPROOF_ON
    PC.CP.CITYPROOF_ON = False   # GT1 (twai_cityproof) holds a pick without zone share; its own test covers that
    try:
        PC.city_fallback(cm, st1, now=1000.0, loader=loader)
        cm._pb1_fit.thread.join(5.0)
        got = PC.city_fallback(cm, st1, now=1001.0, loader=loader)
    finally:
        PC.candidates = old
        PC.CP.CITYPROOF_ON = gt1
    check("fallback: loader thread, then the fitting city map and siege/AI defends on the tactician",
          got is right and cm.tac.city is right and cm.tac.city_ok is None
          and (cm.tac.battle or {}).get("ai") == "defender" and "fake/brundisium" in (cm.terrain_text or ""),
          [s for s in logs if "PB1" in s])

    cm4 = commander(d, [])
    cm4._pb1_gone = True
    cm4.tac.city, cm4.tac.city_ok = right, None    # photo city loaded, battle type unknown: check_city never runs
    PC.candidates = lambda game_dir: [("fake/arretium", "small")]
    try:
        PC.city_fallback(cm4, st1, now=1000.0, loader=lambda game_dir, pairs: [wrong])
        cm4._pb1_fit.thread.join(5.0)
        got = PC.city_fallback(cm4, st1, now=1001.0)
    finally:
        PC.candidates = old
    check("fallback: an unchecked photo city map is tested too and gives siege/AI defends",
          got is right and (cm4.tac.battle or {}).get("kind") == "siege", cm4.tac.battle)

    cm2 = commander(d, [])
    cm2.tac.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard", "text": "x"}
    PC.city_fallback(cm2, st1, now=2000.0)
    early = cm2._pb1_fit.thread is None and cm2._pb1_fit.snap is None
    cm3 = commander(d, [])
    cm3.tac.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal", "text": "x"}
    PC.city_fallback(cm3, st1, now=2000.0 + PC.PB_FIT_WAIT_S + 1)
    check("valid siege file waits PB_FIT_WAIT_S; a field battle never starts the fallback",
          early and cm3._pb1_fit.thread is None and cm3._pb1_fit.snap is None)

# --- 3b. fix 28.11.: city targets file of an earlier siege
with tempfile.TemporaryDirectory() as d:
    zp, pp = os.path.join(d, "twai_stadt_ziele.txt"), os.path.join(d, "twai_prebattle.txt")
    stub = types.SimpleNamespace(dir=d, log=lambda t: None)
    now = time.time()
    open(zp, "w").write("gate 1 2")
    open(pp, "w").write("pb.battle_type=land_normal")
    os.utime(zp, (now - 1000, now - 1000))
    check("targets older than the current prebattle file: moved aside", PC.screen_targets(stub) is True
          and not os.path.exists(zp) and os.path.exists(os.path.join(d, PC.TARGETS_STALE)))
    open(zp, "w").write("gate 1 2")
    os.utime(pp, (now - 100, now - 100))
    check("targets newer than the prebattle file (same siege): kept", PC.screen_targets(stub) is False and os.path.exists(zp))
    os.remove(pp)
    check("no prebattle file, targets fresh: kept", PC.screen_targets(stub, now) is False)
    os.utime(zp, (now - 4000, now - 4000))
    check("no prebattle file, targets older than 30 min: moved aside", PC.screen_targets(stub, now) is True)
    check("no targets file: nothing happens", PC.screen_targets(stub) is False)

# --- 4. campaign script source (the pack itself is rebuilt by the owner)
with open(os.path.join(MOD_CODE, "twai_campaign3.lua"), "r", encoding="utf-8") as f:
    lua = f.read()
i_mark, i_close = lua.find("local function mark_not_fought"), lua.find("local function on_panel_closed")
check("Lua: mark_not_fought defined before on_panel_closed and called in pcall",
      0 < i_mark < i_close and "pcall(mark_not_fought, last_click, not kept)" in lua)
check("Lua: encircle (button_surround) is no fight, and the mark resets the write gap",
      'string.find(last_click, "surround")' in lua and "last_write = -1000" in lua[i_mark:i_close])

if fails:
    print("RESULT pb1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT pb1: OK (0 errors)")
