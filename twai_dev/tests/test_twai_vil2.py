"""test_twai_vil2.py - VIL2: the player's undeployed defender block on the capture point tells two village layouts
apart (twai_village.block_centre, tie_break, pick, VIL2_ON; fix 06.12.: only a plus, never a map taken away).
Replays of the logged village battles of 30.11. (testdata/vil2_deployments.json): 231709 (the AI attacks
Beneventum, the player's garrison stands as one block) and the three Arretium battles (an open-ground sally,
the AI defends) at their battle start; synthetic layouts for the rules. The region memory goes to a temporary
file, never to the real map folder. Needs the map dump (twai_karten)
for the replays; without it those checks pass empty.
Start: python twai_dev\\tests\\test_twai_vil2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os
import shutil
import tempfile
import time

import twai_battlefield as BF
import twai_giveup as GU
import twai_paths as P
import twai_tactics as T
import twai_terrain as TT
import twai_village as V

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TMP = tempfile.mkdtemp(prefix="twai_vil2_")
V.VIL1B_FILE = os.path.join(TMP, "_villages.json")        # absolute: os.path.join(karten, it) gives this temp file
MEM = V.VIL1B_FILE
DATA = json.load(open(os.path.join(HERE, "testdata", "vil2_deployments.json"), encoding="utf-8"))
ON = V.VIL2_ON
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, x, z, typ="Rom_Principes_Early_Allied", kind="inf", men=150):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def square(c, r):
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def fake_model(gaps, centre=(0.0, 0.0), tile="settlement_test/test_minor_city_a"):
    """A village model by hand (as test_twai_vil1b): gaps [(x, z, width)], deployment zones 0 (attacker) and 1."""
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


def tactician(ai="attacker"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": ai, "battle_type": "settlement_unfortified", "text": "x"}
    t.game_dir = None
    GU.profile(t)
    return t, logs


def short(m):
    return m.tile.split("/")[-1] if m is not None else None


def replay(key):
    """(defenders, attackers, ai) of a logged battle; the defenders are the side that holds the village."""
    b = DATA[key]
    if "units" in b:
        dside = "A" if b["ai"] == "defender" else "E"
        d = [(r[4], r[5]) for r in b["units"] if r[0][0] == dside]
        a = [(r[4], r[5]) for r in b["units"] if r[0][0] != dside]
        return d, a, b["ai"]
    return [tuple(p) for p in b["defenders"]], [tuple(p) for p in b["attackers"]], b["ai"]


def run_choose(models, key, on):
    """The loader result of a replay with VIL2 on or off (block only when the AI attacks, as model() passes it)."""
    V.VIL2_ON = on
    try:
        d, a, ai = replay(key)
        t, _ = tactician(ai)
        return V.choose(models, d, a, None, None, V.defender_block(t, d))
    finally:
        V.VIL2_ON = ON


try:
    KARTEN = P.data_path(P.game_dir(), "twai_karten")
    REAL = [V.load(KARTEN, tl, sz) for tl, sz in V.minor_maps(KARTEN)]
except Exception:  # noqa
    REAL = []
BY = {short(m): m for m in REAL}
TT.newest_map = lambda game_dir, now=None, pattern="*_terrain.json": None   # no city or terrain map of this battle

# ---------------------------------------------------------------- 1. switch, block, replay 231709 (Beneventum)
check("switch VIL2_ON default True; block within 80 m, at least 4 units, centre points fall to 0 at 45 m, both "
      "contenders within 60 m (guessed)",
      V.VIL2_ON is True and V.VIL2_BLOCK_R == 80.0 and V.VIL2_BLOCK_MIN == 4 and V.VIL2_PZ_R == 45.0
      and V.VIL2_PZ_W == 1.0 and V.VIL2_NEAR_M == 60.0)
D9, A9, _ = replay("20261130_231709")
blk = V.block_centre(D9)
check("231709: the player's 11 garrison units stand as one block (centre about (-110,-165)); 19 m from the capture "
      "point of egyptian_minor_city_a / roman_minor_city_c, 42 m from persian_minor_city_c",
      blk is not None and len(D9) == 11 and abs(blk[0] + 110.5) < 1 and abs(blk[1] + 164.7) < 1
      and (not REAL or (round(V._d(blk, BY["roman_minor_city_c"].plaza)) == 19
                        and round(V._d(blk, BY["persian_minor_city_c"].plaza)) == 42)), blk)
r_off = run_choose(REAL, "20261130_231709", False)
logged = DATA["20261130_231709"]["logged"]
check("231709, switch off: exactly the logged line (egyptian_minor_city_a 3.70, next persian_minor_city_c 3.51, too "
      "close to the next map, no map)",
      not REAL or (r_off["model"] is None and ("not found: " + r_off["text"] + " (28 minor maps checked)") in logged),
      (r_off.get("text"), logged))
r_on = run_choose(REAL, "20261130_231709", True)
check("231709, VIL2 on: egyptian_minor_city_a (the layout of roman_minor_city_c) picked and sure (lead 0.70 >= "
      "VIL1B_SURE_MARGIN), the log names the block and the lead before and after",
      not REAL or (short(r_on["model"]) == "egyptian_minor_city_a" and r_on["sure"] == "deployment"
                   and V.layout(r_on["model"]) == V.layout(BY["roman_minor_city_c"])
                   and abs(r_on["lead"] - 0.70) < 0.02
                   and "VIL2 defender block 19 m from its centre, 42 m from the next: lead 0.19 -> 0.70" in r_on["text"]),
      r_on)
far = max([V.fit(m, D9, A9)[0] for m in REAL if V._d(blk, m.plaza) > V.VIL2_NEAR_M] or [0.0])
check("231709: the block decides only between the two near layouts, every layout whose centre lies over 60 m from "
      "the block is already behind by VIL1B_SURE_MARGIN (3.70 against at most %.2f)" % far,
      not REAL or 3.70 - far >= V.VIL1B_SURE_MARGIN, far)
if os.path.exists(MEM):
    os.remove(MEM)
V.VIL2_ON = True
d, a, _ = replay("20261130_231709")
rr = V.choose(REAL, d, a, "emp_italia_beneventum", MEM, V.block_centre(d))
mem = json.load(open(MEM, encoding="utf-8")) if os.path.exists(MEM) else {}
check("231709: the sure pick is remembered for Beneventum in the temporary memory file only",
      not REAL or (mem.get("emp_italia_beneventum", {}).get("tile", "").endswith("egyptian_minor_city_a")
                   and "remembered for the region emp_italia_beneventum" in rr["text"]), (mem, rr.get("text")))
r2 = V.choose(REAL, d, a, "emp_italia_beneventum", MEM, V.block_centre(d))
check("next Beneventum battle: the region map is taken as in VIL1b (sure 'region'), the block does not change it",
      not REAL or (r2["sure"] == "region" and short(r2["model"]) == "egyptian_minor_city_a"), r2.get("text"))
V.VIL2_ON = ON
check("fit without a block keeps the VIL1 score of the log: egyptian_minor_city_a 3.70, persian_minor_city_c 3.51",
      not REAL or (round(V.fit(BY["egyptian_minor_city_a"], D9, A9)[0], 2) == 3.70
                   and round(V.fit(BY["persian_minor_city_c"], D9, A9)[0], 2) == 3.51))

# ---------------------------------------------------------------- 2. block rules
t_att, _ = tactician("attacker")
t_def, _ = tactician("defender")
V.VIL2_ON = False
off_blk = V.defender_block(t_att, D9)
V.VIL2_ON = ON
check("defender_block: a block only when the AI attacks (the player's units); AI defender and switch off: none",
      V.defender_block(t_att, D9) is not None and V.defender_block(t_def, D9) is None and off_blk is None)
spread = list(D9) + [(D9[0][0] + 100.0, D9[0][1])]
check("no block: fewer than VIL2_BLOCK_MIN units, or one unit 100 m out of the block (the player deployed)",
      V.block_centre(D9[:3]) is None and V.block_centre(spread) is None)
GAPS4 = [(0, 150, 40), (150, 0, 20), (0, -150, 20), (-150, 0, 20)]
VM = fake_model(GAPS4)
SHIFT = fake_model([(40 + x, z, w) for x, z, w in GAPS4], centre=(40.0, 0.0), tile="settlement_test/shift_minor")
FAR = fake_model([(600 + x, z, w) for x, z, w in GAPS4], centre=(600.0, 0.0), tile="settlement_test/far_minor")
BLOCK = [(x, z) for x in (-15.0, 0.0, 15.0) for z in (-25.0, 0.0, 25.0)]
ATT = [(-60, 400), (0, 400), (60, 400), (120, 400)]
V.VIL2_ON = False
b_off, t_off = V.pick([VM, SHIFT], BLOCK, ATT)
V.VIL2_ON = ON
b_on, t_on, lead_on = V.pick([VM, SHIFT], BLOCK, ATT, full=True, block=V.block_centre(BLOCK))
check("two layouts whose centres lie 40 m apart: switch off too close (no map); VIL2 takes the one under the block "
      "(lead about 0.89)", b_off is None and "too close" in t_off and b_on is VM and abs(lead_on - 0.89) < 0.01,
      (t_off, t_on, lead_on))
off100 = [(x + 100.0, z) for x, z in BLOCK]
r100 = V.pick([VM, FAR], off100, ATT, full=True, block=V.block_centre(off100))
check("only a plus: a block 100 m from every capture point changes nothing (same map, text and lead as without it)",
      r100[0] is VM and r100 == V.pick([VM, FAR], off100, ATT, full=True, block=None), r100)
OTHER = fake_model([(100 + x, z, w) for x, z, w in GAPS4], centre=(100.0, 0.0), tile="settlement_test/other_minor")
r_far = V.pick([VM, SHIFT, OTHER], BLOCK, ATT, full=True, block=V.block_centre(BLOCK))
check("only a plus: a layout 100 m from the block only 0.20 behind (under VIL1B_SURE_MARGIN): the block does not "
      "decide, too close as without it", r_far[0] is None and "too close" in r_far[1] and "VIL2" not in r_far[1]
      and r_far == V.pick([VM, SHIFT, OTHER], BLOCK, ATT, full=True, block=None), r_far)

# ---------------------------------------------------------------- 3. Arretium: open-ground sally, no village map
for key, n in (("20261130_151845_b3", 21), ("20261130_220542", 16), ("20261130_232141_b2", 16)):
    d, a, ai = replay(key)
    r1, r0 = run_choose(REAL, key, True), run_choose(REAL, key, False)
    check("%s Arretium battle start (AI defends, a %d-unit line, no block): no village map with VIL2 on and off, "
          "same text" % (key, n),
          len(d) == n and V.block_centre(d) is None and (not REAL or (r1["model"] is None and r0["model"] is None
                                                                       and r1["text"] == r0["text"])),
          (r1.get("text"), r0.get("text")))
check("Arretium logs: the pick ran before the game's Deployment event, its numbers differ from the battle start "
      "(greek_minor_city_b: logged defenders in the ring 90-100 %, at the battle start 0 %)",
      not REAL or (V.fit(BY["greek_minor_city_b"], *replay("20261130_220542")[:2])[1] == 0.0
                   and "defenders in the ring 100 %" in DATA["20261130_220542"]["logged"]))

# ---------------------------------------------------------------- 4. model() passes the block to the loader
got = []
real_loader = V._loader
V._loader = lambda s, karten, d, a, region=None, block=None: got.append(block) or s.update(load={"model": None,
                                                                                                "text": "x", "n": 0})
try:
    st9 = {"tick": 3, "phase": "deploy", "units": [unit("A1.%d" % (i + 1), x, z) for i, (x, z) in enumerate(A9)]
           + [unit("E1.%d" % (i + 1), x, z) for i, (x, z) in enumerate(D9)], "buildings": {}}
    for ai, on in (("attacker", True), ("defender", True), ("attacker", False)):
        V.VIL2_ON = on
        t, _ = tactician(ai)
        t.game_dir = TMP
        V.model(t, st9)
        for _i in range(200):
            if isinstance(V.state(t).get("load"), dict):
                break
            time.sleep(0.02)
finally:
    V._loader, V.VIL2_ON = real_loader, ON
check("model(): the loader gets the block centre when the AI attacks; none when the AI defends or the switch is off",
      len(got) == 3 and got[0] is not None and abs(got[0][0] + 110.5) < 1 and got[1] is None and got[2] is None, got)

# ---------------------------------------------------------------- 5. end to end: SO1 keeps the village, VIL1 attacks
types9 = {r[0]: (r[1], r[2], r[3]) for r in DATA["20261130_231709"]["units"]}
st = {"tick": 3, "phase": "deploy", "buildings": {},
      "units": [unit(r[0], r[4], r[5], typ=r[1], kind=r[2], men=r[3]) for r in DATA["20261130_231709"]["units"]]}
st["by_id"] = {u["id"]: u for u in st["units"]}
res = {}
D_ON = V.VIL2D_ON
for on in (True, False):
    V.VIL2D_ON = D_ON if on else False   # VIL2d (06.12.): two fitting villages keep 231709 too; off: the logged flip
    try:
        t, logs = tactician("attacker")
        V.state(t)["load"] = run_choose(REAL, "20261130_231709", on)
        BF.check(t, terrain_json={}, st=st, game_dir=TMP, log=logs.append, pending=False, now=1000.0)
        res[on] = (t, logs)
    finally:
        V.VIL2D_ON = D_ON
t1, l1 = res[True]
check("231709 end to end, VIL2 on: the sally check keeps the village (kind siege, the AI attacks), log 'Sally check "
      "... VIL1 village map egyptian_minor_city_a minor_a sure from the deployment'",
      not REAL or (t1.battle.get("kind") == "siege" and t1.battle.get("ai") == "attacker" and not t1.battle.get("sally")
                   and any("Sally check" in x and "VIL1 village map egyptian_minor_city_a minor_a sure from the "
                           "deployment" in x for x in l1)), (t1.battle, l1))
t0, l0 = res[False]
# SO1 fix 15.12. (owner): a sally keeps the campaign role, so the switch-off field battle keeps the AI attacker
check("231709 end to end, switch off: a field battle in which the AI keeps its campaign role (attacker, SO1 fix)",
      not REAL or (t0.battle.get("kind") == "field" and t0.battle.get("ai") == "attacker"
                   and any("Sally out" in x and "AI attacks" in x for x in l0)), (t0.battle, l0))
plan = V.local_plan(t1, st) if REAL else {"posture": "attack", "intent": "VIL1 attack by"}
check("231709 with VIL2: VIL1 runs the village attack (village() true, level easy plan posture attack through the "
      "gaps)", not REAL or (V.village(t1) and plan and plan.get("posture") == "attack"
                            and "attack by" in plan.get("intent", "")), plan)

got = {}
for on in (True, False):   # full step (KNOWN_FIXES guard): the battle start of 231709 through Tactician.step
    V.VIL2_ON = on
    try:
        t, logs = tactician("attacker")
        d, a, _ = replay("20261130_231709")
        V.state(t)["load"] = V.choose(REAL, d, a, None, None, V.defender_block(t, d))
        t.anchor, t.face = (430.0, 20.0), (-112.0, -165.0)
        t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
        t.roles = {u["id"]: ("general" if u["id"] == "A1.1" else "line1") for u in st["units"] if u["side"] == "A"}
        t.phase, t.phase_since, t.step_since = "form", 0, 0
        t.gabil.avail, t.gabil.known = {}, True
        t.step(dict(st, tick=30, phase="battle"))
        got[on] = ([g["name"] for g in t.last_groups if g["name"].startswith("VIL1 ")], logs)
    finally:
        V.VIL2_ON = ON
g1, lg1 = got[True]
check("231709 full step: VIL2 on gives VIL1 gap attack groups (staging outside a gap, 'village attack by'); switch "
      "off none (today's field step)",
      not REAL or (any(x.endswith(" stage") for x in g1) and any("village attack by" in x for x in lg1)
                   and got[False][0] == []), (g1, [x for x in lg1 if "VIL1" in x]))

shutil.rmtree(TMP, ignore_errors=True)
print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
