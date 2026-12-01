"""test_twai_sn3b.py - SN3b: Claude reads and uses the street net (twai_streetnet.py). Real city model of Brundisium
(settlement_greek_ports/greek_port_a, small), scenes of session 20261112_190916 battle 2 (TWAI = Epirus A1 defends):
19:30 A1.2 at the square, E1.4 fights A1.3 at the West gate (n20); 19:33:00 Claude's "A1.2 attack E1.5" was silently
replaced by the fall back order. Start: python twai_dev\\tests\\test_twai_sn3b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_cavdefence as _CD  # noqa: E402
_CD.CD_ON = False   # SN3a/SN3b/SN4 behaviour without SN5a (SN5a has its own checks in test_twai_sn5a.py)
import json
import math
import os
import sys

import twai_noretreat  # noqa: F401  (NR1 in sys.modules, as in the game via twai_general2)
import twai_paths as P
import twai_stadt as S
import twai_startplan as SP
import twai_streetcav as SC
import twai_streetnet as SNN
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
T.STREETNET_ON = True                        # this package's switch (the tests below turn it off where they say so)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
fails = []
CAV, HOP, MIL, PRI, HAS, ARC = ("AOR_9_Campanian_Cav", "GAR_Gre_Garrisoned_Hoplites", "GAR_Gre_Citizen_Militia",
                                "Rom_Principes_Early_Allied", "Rom_Hastati", "GAR_Gre_Local_Archers")


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf", alt=2.3):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": alt, "bearing": 0.0, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def side(units, ai="defender", tick=50):
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": ai, "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    td.step(mkst(units, tick), {})
    return td, log


def group(td, uid):
    return next((g for g in td.last_groups or [] if uid in g["units"]), None)


def near(p, q, m=12.0):
    return math.hypot(p[0] - q[0], p[1] - q[1]) <= m


def step_to(u, tg, speed=7.0):
    d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
    if d > 0.5:
        s = min(speed, d)
        u["x"] += (tg[0] - u["x"]) / d * s
        u["z"] += (tg[1] - u["z"]) / d * s


GEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")
A12 = un("A1.2", CAV, 85, 37, 47, kind="cav")
A13, A16 = un("A1.3", HOP, -85, 90), un("A1.6", MIL, -38, 80)
E14 = un("E1.4", PRI, -71, 84)
E14["bearing"] = math.degrees(math.atan2(-85 - -71, 90 - 84))   # SN4: a pinned unit faces its pinner A1.3
SCENE = [GEN, A12, A13, A16, E14]

# ---------------------------------------------------------------- 1. the briefing text
print("--- 1. street net text (19:30 scene)")
T.STREETCAV_ON = False                       # no ride running: the text shows the planner's suggestion
td, LOG = side(SCENE)
st = mkst(SCENE, 51)
txt = SNN.text(td, st)
check("text names n20 West gate inside, n35 square, n40 North gate inside", all(
    s in txt for s in ("n20 West gate inside", "n35 square", "n40 North gate inside")), txt[:300])
check("text: fight E1.4 vs A1.3 at n20", "E1.4 vs A1.3 at n20" in txt, txt)
check("text: cavalry route A1.2: n35-n23-n40-n20 with metres and seconds",
      "A1.2: n35-n23-n40-n20, " in txt and " m, ~" in txt and "into the rear of E1.4" in txt, txt)
check("text at most 25 lines (%d lines, %d chars)" % (len(txt.splitlines()), len(txt)), 0 < len(txt.splitlines()) <= 25)
br = td.briefing(st, ["test"])
tf = T.Tactician(DB, log=[].append)
tf.step(mkst([dict(GEN, x=0.0, z=-300.0), dict(A12, x=20.0, z=-300.0), un("E1.4", PRI, 0, 200)], 1), {})
check("briefing of the siege defence carries it, field battle: no street text", "STREET NET (the game's own" in br
      and SNN.text(tf, mkst([GEN], 2)) == "" and "STREET NET" not in tf.briefing(mkst([GEN], 2), ["test"]))

# ---------------------------------------------------------------- 2. via and route auto
print("--- 2. directives over knots")
rt, why = SC.plan_route(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.4"], st["by_id"]["A1.3"])
d = {"unit": "A1.2", "action": "attack", "target": "E1.4", "via": ["n23", "North gate inside", "n20"]}
K, names, w = SNN.plan(td, st, st["by_id"]["A1.2"], d, st["by_id"]["E1.4"])
check("via n23, North gate inside, n20 gives the knots of SN3a's planner (%s)" % names,
      rt is not None and K is not None and names == rt["names"] == "n35-n23-n40-n20"
      and len(K) == len(rt["knots"]) and all(near(a, b, 1.0) for a, b in zip(K, rt["knots"])), (why, w))
K2, n2, w2 = SNN.plan(td, st, st["by_id"]["A1.2"], {"action": "attack", "route": "auto"}, st["by_id"]["E1.4"])
check("route auto: SN3a's route (%s)" % n2, K2 is not None and n2 == "n35-n23-n40-n20", w2)
warn = td.set_directives([dict(d), {"unit": "A1.3", "action": "move", "via": ["n19", "n99"]}], st)
check("unknown knot n99 rejected with a note back to Claude", any("unknown knot n99" in x for x in warn)
      and "A1.3" not in td.directives, warn)
rider = dict(A12)
units = [GEN, rider, A13, A16, E14]
seen, hit = [], None
for tick in range(52, 160):
    td.step(mkst(units, tick), {})
    g = group(td, "A1.2")
    seen.append((tick, g and g["name"], g and g["task"]))
    if tick == 52:
        check("first order: walk to the first knot (126, 47) as Claude", g is not None and g["name"] == "Claude: A1.2"
              and g["task"] == "move" and near(g["to"], rt["knots"][0], 6.0), g)
    if g is None:
        break
    if g["task"] == "attack":
        hit = g
        break
    step_to(rider, g["to"])
check("after the knots it attacks E1.4 from the arrival side (%s s)" % (seen[-1][0] - 52), hit is not None
      and hit["target"] == "E1.4" and near((rider["x"], rider["z"]), rt["knots"][-1], 30.0), seen[-4:])
check("log: walks n35-n23-n40-n20 (Claude's directive)", any("Street net: A1.2 walks n35-n23-n40-n20" in s for s in LOG),
      [s for s in LOG if "Street net" in s])
mover = un("A1.6", MIL, -38, 80)
td, LOG = side([GEN, dict(A12), A13, mover, E14])
warn = td.set_directives([{"unit": "A1.6", "action": "move", "via": ["n19", "square"]}], mkst([GEN, A12, A13, mover, E14], 51))
dd = (td.directives.get("A1.6") or ({},))[0]
check("move via without x, z: accepted, goes to the last knot (n35)", not warn and near((dd.get("x", 0), dd.get("z", 0)),
                                                                                    city.nodes[35]["c"], 1.0), (warn, dd))
tasks = []
for tick in range(52, 140):
    td.step(mkst([GEN, A12, A13, mover, E14], tick), {})
    g = group(td, "A1.6")
    tasks.append(g and g["task"])
    if g is None or g["task"] == "halt":
        break
    step_to(mover, g["to"], 4.0)
check("move via walks the knots and halts at the end", tasks[-1] == "halt" and "move" in tasks
      and near((mover["x"], mover["z"]), city.nodes[35]["c"], SNN.SN_HALT_M + 1), (tasks[-3:], mover["x"], mover["z"]))

# ---------------------------------------------------------------- 3. directive survival (19:33:00)
print("--- 3. 19:33:00 A1.2 attack E1.5 survives the fall back")
S33 = [un("A1.1", "Gre_Royal_Cav", 139, 35, 39, kind="cav"), un("A1.2", CAV, 145, 94, 47, kind="cav"),
       un("A1.12", ARC, 108, 42, 132), un("A1.14", ARC, 138, 36, 132), un("A1.3", HOP, 39, 17, 71),
       un("E1.5", PRI, 35, 14, 130), un("E1.7", PRI, 38, 25, 150), un("E1.8", HAS, 7, 46, 124)]
res = {}
for on in (False, True):
    T.STREETNET_ON = on
    t3, L3 = side(S33, tick=889)
    t3.fb = {"line": None, "since": 880, "rear": None, "rear_t": None, "n": 1, "why": "test"}
    s3 = mkst(S33, 891)
    t3.siege_roles["A1.3"] = ("reserve", None)    # a reserve unit (a gate block refuses moves)
    t3.set_directives([{"unit": "A1.2", "action": "attack", "target": "E1.5", "attack_from": "rear", "seconds": 45},
                       {"unit": "A1.3", "action": "move", "x": 130.0, "z": 40.0}], s3)
    t3.step(s3, {})
    res[on] = (group(t3, "A1.2"), group(t3, "A1.3"), L3)
T.STREETNET_ON = True
check("switch off: the old bug, A1.2 gets the fall back order (%s)" % (res[False][0] and res[False][0]["name"]),
      res[False][0] is not None and res[False][0]["name"] != "Claude: A1.2")
g = res[True][0]
check("switch on: A1.2 keeps Claude's attack on E1.5", g is not None and g["name"] == "Claude: A1.2"
      and g.get("target") == "E1.5", g)
check("log: directive kept over the fall back order", any(
    "Claude's directive A1.2 attack E1.5 kept over the fall back order" in s for s in res[True][2]),
    [s for s in res[True][2] if "Street net" in s or "Fall" in s][:4])
check("A1.3 in melee with E1.5, moved away: logged as held by NR1", any(
    "directive A1.3 move" in s and "may be held by NR1" in s for s in res[True][2]),
    [s for s in res[True][2] if "Street net" in s])

# ---------------------------------------------------------------- 4. siege attack, switch off, schema and prompt
print("--- 4. siege attack, switch off, schema and prompt")
ta, LA = side([GEN, dict(A12), un("A1.3", HOP, -60, 80), un("E1.4", PRI, -71, 84)], ai="attacker")
sa = mkst([GEN, A12, un("A1.3", HOP, -60, 80), un("E1.4", PRI, -71, 84)], 51)
ta.set_directives([{"unit": "A1.2", "action": "attack", "target": "E1.4", "via": ["n23", "n40"]}], sa)
da = (ta.directives.get("A1.2") or ({},))[0]
ta.step(sa, {})
check("siege attack: knots become RT's {x, z} via, RT path, no SN3b walker", [v.get("knot") for v in da.get("via", [])]
      == ["n23", "n40"] and near((da["via"][1]["x"], da["via"][1]["z"]), city.nodes[40]["c"], 1.0)
      and getattr(ta, "_streetnet", None) is None, (da, getattr(ta, "_streetnet", None)))
T.STREETNET_ON = False
to, LO = side(SCENE)
w0 = to.set_directives([{"unit": "A1.2", "action": "attack", "target": "E1.4", "via": ["n23", "n40", "n20"]}],
                       mkst(SCENE, 51))
to.step(mkst(SCENE, 52), {})
g0 = group(to, "A1.2")
s_off = SP.schema(to)
p_off = SP.build_system_prompt("normal", {"kind": "siege", "ai": "defender"}, os.path.dirname(T.__file__))[0]
b_off = to.briefing(mkst(SCENE, 52), ["test"])
T.STREETNET_ON = True
check("switch off: no via handling, plain directive, no street text", getattr(to, "_streetnet", None) is None
      and g0 is not None and g0["task"] == "attack" and "STREET NET (the game's own" not in b_off and not any(
          "Street net" in s for s in LO), (g0, w0))
s_on = SP.schema(to)
dp_on, dp_off = (s["properties"]["directives"]["items"]["properties"] for s in (s_on, s_off))
check("schema: via item knot and route auto only with the switch on, no anyOf", "route" in dp_on
      and dp_on["via"]["items"]["properties"].get("knot") == {"type": "string"} and "route" not in dp_off
      and "knot" not in dp_off["via"]["items"]["properties"] and "anyOf" not in json.dumps(dp_on),
      (dp_on.get("via"), dp_off.get("via")))
p_on = SP.build_system_prompt("normal", {"kind": "siege", "ai": "defender"}, os.path.dirname(T.__file__))[0]
p_fd = SP.build_system_prompt("normal", {"kind": "field", "ai": "defender"}, os.path.dirname(T.__file__))[0]
check("prompt note only with the switch on and in sieges", SNN.PROMPT_NOTE in p_on and SNN.PROMPT_NOTE not in p_off
      and SNN.PROMPT_NOTE not in p_fd and "pull out along the street" in SNN.PROMPT_NOTE)
T.STREETCAV_ON = True

print("\n%d failures" % len(fails))
sys.exit(len(fails))
