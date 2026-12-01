"""test_twai_vil1b.py - VIL1b: the village map by the campaign region key (learned from sure picks, the deployment
confirms), a sure pick is settlement evidence for SO1 also at level easy (twai_battlefield.check), a weak pick is not,
the settlement prompt for a village (siege, settlement_unfortified); walled sieges and field battles unchanged, switch
off restores VIL1. Synthetic situations; the region memory goes to a temporary file, never to the real map folder.
Start: python twai_dev\\tests\\test_twai_vil1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile
import threading
import time
import types

import twai_battlefield as BF
import twai_giveup as GU
import twai_paths as P
import twai_startplan as SP
import twai_tactics as T
import twai_terrain as TT
import twai_village as V

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TMP = tempfile.mkdtemp(prefix="twai_vil1b_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")        # absolute: os.path.join(karten, it) gives this temp file
MEM = V.VIL1B_FILE
REGION = "emp_latium_arretium"                            # region of testdata/so1_prebattle.txt
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z):
    kind = "cav" if uid.endswith(".1") else "inf"
    typ = "Rom_General" if uid == "A1.1" else ("Gre_Hoplites" if uid[0] == "A" else "Rom_Principes_Early_Allied")
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 150, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(d, a, phase="deploy"):
    us = [unit("A1.%d" % (i + 1), x, z) for i, (x, z) in enumerate(d)]
    us += [unit("E1.%d" % (i + 1), x, z) for i, (x, z) in enumerate(a)]
    return {"tick": 1, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def square(c, r):
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def fake_model(gaps, centre=(0.0, 0.0), tile="settlement_test/test_minor_city_a"):
    """A village model by hand (as test_twai_vil1): gaps [(x, z, width)], deployment zones 0 (attacker) and 1."""
    m = V.VillageModel.__new__(V.VillageModel)
    m.tile, m.size, m.houses, m.plaza, m.plaza_r = tile, "minor_a", [], centre, 20
    m.nodes, m.streets, m.links, m.entries = {}, [], [], []
    for i, (x, z, w) in enumerate(gaps):
        inner = (centre[0] + (x - centre[0]) * 0.6, centre[1] + (z - centre[1]) * 0.6)
        m.nodes[100 + i] = {"id": 100 + i, "kind": "entry", "c": (x, z), "poly": []}
        m.nodes[200 + i] = {"id": 200 + i, "kind": "area", "c": inner, "poly": []}
        m.entries.append(100 + i)
        m.streets.append({"a": 100 + i, "b": 200 + i, "width": w, "len": V._d((x, z), inner)})
    m.zones = {0: [square((0, 0), 950), square(centre, 220)], 1: [square(centre, 220)]}
    m.finish()
    return m


GAPS4 = [(0, 150, 40), (150, 0, 20), (0, -150, 20), (-150, 0, 20)]
VM = fake_model(GAPS4)
TWIN = fake_model(GAPS4 + [(106, 106, 20)], tile="settlement_test/twin_minor")
FAR = fake_model([(600 + x, z, w) for x, z, w in GAPS4], centre=(600.0, 0.0), tile="settlement_test/far_minor")
DFD = [(-40, 20), (0, 30), (40, 20), (-20, -20), (20, -20)]
ATT = [(-60, 400), (0, 400), (60, 400), (120, 400)]


def game():
    """Temporary game folder with a fresh prebattle file of a village battle (testdata/so1_prebattle.txt)."""
    d = tempfile.mkdtemp(prefix="twai_vil1b_g_")
    shutil.copy(os.path.join(HERE, "testdata", "so1_prebattle.txt"), os.path.join(d, "twai_prebattle.txt"))
    return d


def tactician(ai="defender", kind="siege", bt="settlement_unfortified", load=None, gd=None):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": kind, "ai": ai, "battle_type": bt, "text": "x"}
    t.game_dir = gd
    GU.profile(t)
    if load is not None:
        V.state(t)["load"] = dict(load)
    return t, logs


def so1(t, logs, st, now=1000.0):
    """SO1 at level easy: no map evaluation, no terrain map, no city map, no buildings."""
    return BF.check(t, terrain_json={}, st=st, game_dir=TMP, log=logs.append, pending=False, now=now)


def wipe():
    if os.path.exists(MEM):
        os.remove(MEM)


TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None   # no city or terrain map of this battle
ST = scene(DFD, ATT)

# ---------------------------------------------------------------- 1. region pick and region memory
wipe()
plain = V.choose([VM, TWIN], DFD, ATT)
with open(MEM, "w", encoding="utf-8") as f:
    json.dump({REGION: {"tile": VM.tile, "size": VM.size}}, f)
r1 = V.choose([VM, TWIN], DFD, ATT, REGION, MEM)
check("region pick: the map remembered for the region is taken when the deployment agrees, also when another layout "
      "is as good (the plain pick finds none)",
      plain["model"] is None and r1["model"] is VM and r1["sure"] == "region" and "from the region " + REGION in r1["text"],
      (plain["text"], r1))
far_d = [(600 + x, z) for x, z in DFD]
far_a = [(600 + x, z) for x, z in ATT]
r2 = V.choose([VM, TWIN, FAR], far_d, far_a, REGION, MEM)
check("region map that does not fit the deployment (another village): the plain pick decides, logged",
      r2["model"] is FAR and r2["sure"] != "region" and "does not fit the deployment" in r2["text"], r2)
wipe()
r3 = V.choose([VM, FAR], DFD, ATT, REGION, MEM)
mem = json.load(open(MEM, encoding="utf-8")) if os.path.exists(MEM) else {}
check("sure deployment pick (leads every other layout by VIL1B_SURE_MARGIN): taken, sure, remembered for the region",
      r3["model"] is VM and r3["sure"] == "deployment" and r3["lead"] >= V.VIL1B_SURE_MARGIN
      and mem.get(REGION, {}).get("tile") == VM.tile and "remembered for the region" in r3["text"], (r3, mem))
wipe()
V.VIL1B_SURE_MARGIN, keep = 1e9, V.VIL1B_SURE_MARGIN
r4 = V.choose([VM, FAR], DFD, ATT, REGION, MEM)
V.VIL1B_SURE_MARGIN = keep
check("weak pick (taken by the VIL1 margin, not sure): the model for VIL1, no sure flag, nothing remembered",
      r4["model"] is VM and r4["sure"] is None and not os.path.exists(MEM), r4)
check("region key from twai_prebattle.txt; village memory is its own file, not the walled-city list _regionen.json",
      V._region(game()) == REGION and os.path.basename(V.VIL1B_FILE) != TT.REGIONS_FILE
      and V._region(tempfile.mkdtemp()) is None)

# ---------------------------------------------------------------- 2. a sure pick is SO1 evidence (level easy)
SURE = {"model": VM, "text": "test", "n": 2, "sure": "region", "lead": None}
t, lg = tactician(load=SURE)
k1 = so1(t, lg, ST)
check("level easy, sure pick: SO1 keeps the village battle (kind siege), logged with the VIL1 map",
      not k1 and BF.decision(t) == "kept" and t.battle["kind"] == "siege"
      and any("Sally check" in x and "VIL1 village map" in x for x in lg), lg)
lp = V.local_plan(t, scene(DFD, [(0, 400), (60, 400)], phase="battle"))
check("then the level easy village start plan finds the map (VIL1 local plan, defend)",
      lp is not None and lp["posture"] == "defend" and "VIL1" in lp["intent"], lp)
t2, lg2 = tactician(load=dict(SURE, sure=None))
k2 = so1(t2, lg2, ST)
t3, lg3 = tactician(load={"model": None, "text": "none", "n": 2, "sure": None, "lead": 0.0})
check("weak pick or no pick: no SO1 evidence, the sally check turns it into a field battle as before",
      k2 and BF.decision(t2) == "field" and t2.battle["kind"] == "field" and so1(t3, lg3, ST) and t3.battle["kind"] == "field",
      (lg2, lg3))

# ---------------------------------------------------------------- 3. the pick starts in the deployment, SO1 waits
gd = game()
t4, lg4 = tactician(gd=gd)
first = so1(t4, lg4, ST, now=1000.0)
ld0 = V.state(t4)["load"]
for _ in range(200):
    if isinstance(V.state(t4)["load"], dict):
        break
    time.sleep(0.05)
check("the village map pick starts in the deployment (SO1 hook) and SO1 waits while it runs",
      not first and BF.decision(t4) is None and (ld0 == "running" or isinstance(ld0, dict))
      and isinstance(V.state(t4)["load"], dict), (ld0, lg4))
t5, lg5 = tactician(load=None)
V.state(t5)["load"], V.state(t5)["tries"] = "running", 1
w1 = so1(t5, lg5, ST, now=2000.0)
w2 = so1(t5, lg5, ST, now=2000.0 + V.VIL1B_WAIT_S + 5)
check("pick not ready after VIL1B_WAIT_S: SO1 decides without it (field battle, logged)",
      not w1 and w2 and t5.battle["kind"] == "field" and any("not ready after" in x for x in lg5), lg5)
t7, lg7 = tactician(ai="attacker", gd=game())
own_only = scene([], [(0, 400), (60, 400)])           # AI attacks: his defenders are not in the state yet
own_only["units"] = [dict(u, side="A") for u in own_only["units"]]
a1 = so1(t7, lg7, own_only, now=3000.0)
t8, lg8 = tactician(ai="attacker", load=SURE)
check("AI attacks the village: waits while the defenders are missing; a sure pick keeps the village battle",
      not a1 and BF.decision(t7) is None and V.state(t7)["tries"] == 0
      and not so1(t8, lg8, ST) and BF.decision(t8) == "kept" and t8.battle["ai"] == "attacker", (lg7, lg8))

# ---------------------------------------------------------------- 4. the settlement prompt at levels normal and hard
vil = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
ps, fs = SP.build_system_prompt("hard", vil, MOD_CODE)
pa, fa = SP.build_system_prompt("normal", dict(vil, ai="attacker"), MOD_CODE)
check("village (siege, settlement_unfortified), hard and normal: field + settlement strategy, the same text as the "
      "settlement prompt (nothing new added)",
      fs == ["strategy_field.md", "strategy_settlement.md"] and fa == fs and "SETTLEMENT WITHOUT WALLS:" in ps
      and ps == SP.build_system_prompt("hard", {"kind": "settlement", "ai": "defender"}, MOD_CODE)[0], (fs, fa, len(ps)))
walled = SP.build_system_prompt("hard", {"kind": "siege", "ai": "defender", "battle_type": "settlement_standard"},
                                MOD_CODE)[1]
field = SP.build_system_prompt("hard", {"kind": "field", "ai": "attacker", "battle_type": "land_normal"}, MOD_CODE)[1]
sally = SP.build_system_prompt("hard", BF.as_field(vil), MOD_CODE)[1]
check("walled siege, field battle and a sally out keep their strategy files",
      walled == ["strategy_siege_def.md"] and field == ["strategy_field.md"] and sally == ["strategy_field.md"],
      (walled, field, sally))

# ---------------------------------------------------------------- 5. walled sieges, field battles, switch off
w, lgw = tactician(load=SURE)
w.city = types.SimpleNamespace(walled=True, inside=[(0, 0)], pieces=[1], tile="x")
fb, lgf = tactician(kind="field", bt="land_normal", load=SURE)
check("walled siege and field battle: no VIL1 evidence, no loader (SO1 as before)",
      V.so1_evidence(w, ST, 0.0) is None and V.so1_evidence(fb, ST, 0.0) is None
      and not so1(fb, lgf, ST) and fb.battle["kind"] == "field" and V.state(fb)["tries"] == 0, (lgw, lgf))
V.VIL1B_ON = False
t6, lg6 = tactician(load=SURE, gd=game())
off = so1(t6, lg6, ST)
kind_off = V.prompt_kind(vil)
V.VIL1B_ON = True
check("switch VIL1B_ON off: a sure pick is no SO1 evidence (field battle at easy as before), siege prompt files",
      off and t6.battle["kind"] == "field" and kind_off == "siege" and V.state(t6)["tries"] == 0, lg6)

shutil.rmtree(TMP, ignore_errors=True)
print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
