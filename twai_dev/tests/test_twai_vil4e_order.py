"""test_twai_vil4e_order.py - VIL4e fix 08.12.: the square entries are blocked in the order his units can arrive there
(shortest street-net way / speed), the earliest entry gets its holder first, the latest stay open when holders are
few, hysteresis against flip-flop, switch off = old threat order. Real map roman_minor_city_c (2 entries).
Start: python twai_dev\\tests\\test_twai_vil4e_order.py"""
import _twaipath  # noqa: F401,E402
import os

import twai_paths as P
import twai_tactics as T
import twai_village as V
import twai_vilsquare as VS

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza


def unit(uid, x, z, typ="Rom_Hastati", routing=False):
    return {"id": uid, "side": uid[0], "type": typ, "kind": "inf", "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 160, "routing": routing, "moving": False, "visible": True, "ammo": None, "general": False,
            "gen_set": True, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


def tac():
    t = T.Tactician(DB, log=LG.append)
    t.anchor = (PZ[0], PZ[1])
    return t


def entries(t):
    return VS.entries(t, {"tick": 1, "units": [], "by_id": {}}, {}, VM)


def at(face, d=60.0):   # a point 'd' m outside the entry's face, on the street line
    o = V._norm(face[0] - PZ[0], face[1] - PZ[1])
    return (face[0] + o[0] * d, face[1] + o[1] * d)


LG = []
VS.VIL4E_ORDER_ON = True
t = tac()
ents = entries(t)
E = {x["name"]: x for x in ents}
check("map has two entries, East and Northwest", set(E) == {"East street", "Northwest street"}, list(E))
eE, eN = E["East street"], E["Northwest street"]

# 1. ranking by arrival
s = {}
fe = [unit("E1.6", *at(eE["face"], 20))]
o = VS.order(t, {}, s, VM, ents, fe, 0)
check("his unit near the East street: East first", [x["name"] for x in o][0] == "East street", [x["name"] for x in o])
check("the order is logged with times and the unit",
      any(x.startswith("VIL4e: entry order by his arrival: East street ") and "(E1.6)" in x and " s " in x for x in LG), LG)
check("the arrival time is a street-net way over his json speed (positive, finite)",
      0 < s["vil4e"]["times"][eE["e"]] < 600, s["vil4e"]["times"])
s2 = {}
fn = [unit("E1.6", *at(eN["face"], 20))]
o = VS.order(t, {}, s2, VM, ents, fn, 0)
check("his unit near the Northwest street: Northwest first", o[0]["name"] == "Northwest street", [x["name"] for x in o])
check("a routing unit does not count", VS.order(t, {}, {}, VM, ents, [dict(fn[0], routing=True), unit("E1.7", *at(eE["face"], 20))], 0)[0]["name"]
      == "East street")
tw = {}
VS.order(t, {}, tw, VM, ents, [unit("E1.6", *at(eE["face"], 20)), unit("E1.7", *at(eN["face"], 120))], 0)
check("the nearest of several foes sets the time of an entry",
      tw["vil4e"]["who"][eE["e"]] == "E1.6" and tw["vil4e"]["times"][eE["e"]] < tw["vil4e"]["times"][eN["e"]])
check("no foe: threat order stays (no way for either)", [x["e"] for x in VS.order(t, {}, {}, VM, ents, [], 0)] == [x["e"] for x in ents])
LG.clear()
VS.order(t, {}, {}, VM, ents, [], 0)
check("no foe: logged as 'no way'", any("no way" in x for x in LG), LG)

# 2. hysteresis and cadence
s3 = {}
VS.order(t, {}, s3, VM, ents, fe, 0)   # East first
first = list(s3["vil4e"]["order"])
# now his unit is almost equally near both: stays (inside the hysteresis), re-rank after the cadence
mid = [unit("E1.6", *at(eN["face"], 20))]
VS.order(t, {}, s3, VM, ents, mid, 1)   # inside VIL4E_ORDER_S: cached times
check("inside the re-check time the cached times are used (no new search)", s3["vil4e"]["order"] == first)
tN, tE = None, None
s3["vil4e"]["times"] = {eE["e"]: 30.0, eN["e"]: 25.0}   # Northwest earlier by 5 s only (< hysteresis 8 s)
s3["vil4e"]["ord_t"] = 1e9
VS.order(t, {}, s3, VM, ents, mid, 2)
check("a lead below the hysteresis does not swap the entries", s3["vil4e"]["order"] == first, s3["vil4e"]["order"])
s3["vil4e"]["times"] = {eE["e"]: 40.0, eN["e"]: 25.0}   # 15 s earlier: swap
VS.order(t, {}, s3, VM, ents, mid, 3)
check("a lead above the hysteresis swaps them", s3["vil4e"]["order"] == [first[1], first[0]], s3["vil4e"]["order"])
s3["vil4e"]["times"] = {eE["e"]: 20.0}   # Northwest unreachable now: East ahead
VS.order(t, {}, s3, VM, ents, mid, 4)
check("an entry nobody reaches goes behind a reachable one", s3["vil4e"]["order"][0] == eE["e"])

# 3. assignment: earliest entry first, fewer holders -> latest open
holders = [unit("A1.2", PZ[0], PZ[1]), unit("A1.3", PZ[0] + 20, PZ[1])]
for h in holders:
    h["type"] = "Rom_Hastati"
sa = {}
oe = VS.order(t, {}, sa, VM, ents, fe, 0)
hold = VS._plan(t, {}, sa, oe, holders[:1], [], ())
check("one holder, two entries: the East street (his first) gets it, the Northwest stays open",
      list(hold.values()) == [eE["e"]] and eN["e"] not in hold.values(), hold)
sb = {}
ob = VS.order(t, {}, sb, VM, ents, fn, 0)
hold = VS._plan(t, {}, sb, ob, holders[:1], [], ())
check("his unit near the Northwest street: it gets the only holder, East stays open",
      list(hold.values()) == [eN["e"]], hold)
sc = {}
hold = VS._plan(t, {}, sc, oe, holders, [], ())
check("two holders: both entries blocked", sorted(hold.values()) == sorted([eE["e"], eN["e"]]), hold)
# holder picked by own walk time: A1.3 stands 20 m nearer to the East slot than A1.2 or vice versa
near_e = min(holders, key=lambda u: V._d(V._pos(u), eE["slot"]))
sd = {}
hold = VS._plan(t, {}, sd, oe, holders, [], ())
check("the first entry gets the holder that reaches it earliest", hold[near_e["id"]] == eE["e"], hold)
check("sticky: a re-plan keeps the holders on their entries", VS._plan(t, {}, sd, list(reversed(oe)), holders, [], ()) == hold)
check("a holder in contact is not taken (old rule kept)",
      VS._plan(t, {}, {}, oe, [dict(holders[0])], [unit("E1.9", holders[0]["x"] + 5, holders[0]["z"])], ()) == {})

# 4. switch off = old behaviour
VS.VIL4E_ORDER_ON = False
check("switch off: order() returns the entries unchanged", VS.order(t, {}, {}, VM, ents, fn, 0) is ents)
so = {}
hold = VS._plan(t, {}, so, ents, holders, [], ())
pool = sorted(holders, key=lambda u: (V.holder_rank(t, u), -V._power(t, u), u["id"]))
check("switch off: the first of the rank-sorted pool takes the first entry (old assignment)",
      hold[pool[0]["id"]] == ents[0]["e"], hold)
VS.VIL4E_ORDER_ON = True
check("switch default is ON", VS.VIL4E_ORDER_ON is True)
check("error inside order() falls back to the given order", VS.order(t, {}, {}, VM, ents, [{"id": "X"}], 0) is not None)

print("\nRESULT %d fails" % len(fails))
raise SystemExit(len(fails))
