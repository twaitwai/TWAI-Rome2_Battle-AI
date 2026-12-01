"""test_twai_sb2.py - SB2: the street blockade of the siege defence stands where the enemy's ways merge
(twai_chokepick.py). Synthetic street nets (small stub city with the CityModel methods) and the real net of greek_port_a
(small), the map of session 20261118_164847, defence at 17:51: A1.4 held S15 (n21-n22, 21 m), the enemy walked round it
on S38-S14 (E1.1, E1.5, E1.7 out at n22) and on S5 (E1.13 at (-48, -91)). Enemy positions at 17:59:28 from
twai_plans_log.txt (plan 5 briefing). Start: python twai_dev\\tests\\test_twai_sb2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

import twai_chokepick as CP
import twai_paths as P
import twai_stadt as S
import twai_tactics as T

fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- synthetic nets
class Net:
    """Stub city: nodes, streets, links, plaza, gates and the real CityModel methods node_at / street_path / chokes."""
    node_at = S.CityModel.node_at
    street_path = S.CityModel.street_path
    chokes = S.CityModel.chokes
    _pip = staticmethod(S.CityModel._pip)

    def __init__(self, nodes, streets, plaza, gates=()):
        self.nodes = {i: {"id": i, "kind": "area", "c": c, "poly": [(c[0] - 12, c[1] - 12), (c[0] + 12, c[1] - 12),
                                                                    (c[0] + 12, c[1] + 12), (c[0] - 12, c[1] + 12)]}
                      for i, c in nodes.items()}
        self.streets, self.links, self.plaza = [], [], plaza
        self.gates = [{"name": n, "pos": p} for n, p in gates]
        for sid, a, b, line, w, *pt in streets:
            L = sum(math.hypot(line[k + 1][0] - line[k][0], line[k + 1][1] - line[k][1]) for k in range(len(line) - 1))
            mid = pt[0] if pt else ((line[0][0] + line[-1][0]) / 2.0, (line[0][1] + line[-1][1]) / 2.0)
            self.streets.append({"id": sid, "kind": "street", "a": a, "b": b, "pt": mid, "width": w, "len": L,
                                 "line": line})

    def is_inside(self, x, z):
        return True


class Tac:
    def __init__(self, city):
        self.city, self.logs = city, []
        self.log = self.logs.append


def ids(lst):
    return [ch["id"] for ch in lst]


# A: one short gate street is clearly the fastest way: its narrow point near the start
netA = Net({1: (0, 0), 2: (0, 100), 9: (0, 200), 3: (150, 100)},
           [(11, 1, 2, [(0, 10), (0, 90)], 14.0), (12, 2, 9, [(0, 110), (0, 190)], 25.0),
            (13, 1, 3, [(10, 0), (150, 90)], 20.0), (14, 3, 9, [(150, 110), (10, 195)], 20.0)], (0, 200), [("G", (0, -20))])
tA = Tac(netA)
rA = CP.analyse(netA, 1, 9)
oA = CP.chokes(tA, (0, -20), 40.0, 25.0)
check("A: one clearly fastest way (the other is %.0f m against %.0f m): no merge, no other way within the tolerance"
      % (330, rA["ways"][0][0]), rA["merge"] is None and len(rA["ways"]) == 1, rA and rA["ways"])
check("A: the block is the narrow gate street S11 at (0, 50) (%s)" % ids(oA)[:2],
      oA and oA[0]["id"] == 11 and oA[0]["pt"] == (0.0, 50.0) and oA[0]["face"] == (0, 0), oA[:1])

# B: two parallel streets (same direction, 182 m and 183 m) from the gate merge at X; trunk T then U (narrow, at the square)
netB = Net({1: (0, 0), 2: (0, 200), 3: (0, 300), 9: (0, 420)},
           [(21, 1, 2, [(10, 10), (20, 100), (5, 190)], 20.0), (22, 1, 2, [(-10, 10), (-25, 100), (-5, 190)], 18.0),
            (23, 2, 3, [(0, 210), (0, 290)], 22.0), (24, 3, 9, [(0, 310), (0, 400)], 16.0, (0, 385))],
           (0, 420), [("G", (0, -20))])
tB = Tac(netB)
rB = CP.analyse(netB, 1, 9)
oB = CP.chokes(tB, (0, -20), 40.0, 25.0)
old = netB.chokes((0, -20), min_from_m=40.0)
check("B: both parallel streets form one bundle that merges at the first common knot 2 (bundle %s, merge %s)"
      % (rB["bundle"], rB["merge"]), rB["bundle"] == [0, 1] and rB["merge"] == 2, rB)
check("B: SB2 blocks the trunk street S23 right after the merge at (0, 250), not the square street S24 (old pick S%s)"
      % old[0]["id"], oB[0]["id"] == 23 and old[0]["id"] == 24 and math.hypot(oB[0]["pt"][0], oB[0]["pt"][1] - 420) > 150,
      (ids(oB), ids(old)))
check("B: facing the merge knot (enemy side) %s" % (oB[0]["face"],), oB[0]["face"] == (0, 200), oB[0])

# C: two streets in different directions (east 379 m, west 386 m) meeting only at the square: not merged
netC = Net({1: (0, 0), 2: (-150, 150), 3: (150, 150), 9: (0, 320)},
           [(31, 1, 2, [(-10, 5), (-140, 140)], 15.0), (32, 2, 9, [(-140, 160), (-10, 310)], 28.0),
            (33, 1, 3, [(10, 5), (130, 140)], 20.0), (34, 3, 9, [(140, 160), (10, 310)], 28.0)], (0, 320), [("G", (0, -20))])
tC = Tac(netC)
rC = CP.analyse(netC, 1, 9)
oC = CP.chokes(tC, (0, -20), 40.0, 25.0)
check("C: different directions (%s deg): no bundle, no merge" % [round(h) for h in rC["head"]],
      rC["bundle"] == [0] and rC["merge"] is None and len(rC["branches"]) == 1, rC)
check("C: main pick on the fastest way near its start (S33), the west street S31 kept apart as the next pick, no "
      "street at the square (%s)" % ids(oC), ids(oC)[:2] == [33, 31], ids(oC))

# D: same direction but they meet only at the square: no merge (not blindly at the square)
netD = Net({1: (0, 0), 2: (60, 150), 3: (-20, 150), 9: (0, 300)},
           [(41, 1, 2, [(5, 10), (55, 140)], 22.0), (42, 2, 9, [(55, 160), (5, 290)], 12.0),
            (43, 1, 3, [(-5, 10), (-20, 140)], 24.0), (44, 3, 9, [(-20, 160), (-5, 290)], 12.0)], (0, 300), [("G", (0, -20))])
rD = CP.analyse(netD, 1, 9)
oD = CP.chokes(Tac(netD), (0, -20), 40.0, 25.0)
check("D: same direction, but the only common point is the square: no merge, own narrow point near the start (%s)"
      % ids(oD)[:2], rD["merge"] is None and oD[0]["id"] in (41, 43) and len(rD["branches"]) == 1, (rD, ids(oD)))

# never raises
check("broken city: chokes gives [] and fallback_line None, no exception",
      CP.chokes(Tac(object()), (0, 0), 40.0, 25.0) == [] and CP.fallback_line(Tac(object()), [], [], 50.0) is None)

# ---------------------------------------------------------------- the real net (session 20261118_164847)
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
if not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  real net (no twai_units.json or no twai_karten)")
    print("%d checks, %d failed" % (N[0], len(fails)))
    sys.exit(len(fails))
DB = T.UnitDB(UNITS)
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
gate = {g["name"]: g for g in city.gates}
r21 = CP.analyse(city, 21, 35)
bw = ["-".join(str(e["id"]) for e in r21["ways"][i][1]) for i in r21["bundle"]]
check("real n21: the ways S15 and S38-S14 form the bundle and merge at n22 (%s, merge n%s)" % (bw, r21["merge"]),
      bw == ["15-4-36", "38-14-4-36"] and r21["merge"] == 22, bw)
check("real n21: S5 (west, %.0f m) is kept apart (other direction)" % r21["ways"][2][0],
      [[e["id"] for e, _s in br] for _g, br in r21["branches"]] == [[5]], r21["branches"])
LOG = []


def dtac():
    t = T.Tactician(DB, log=LOG.append)
    t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE: you defend the city"}
    t.city, t.city_ok, t.place_fn = city, True, city.place_of
    return t


def un(uid, x, z, typ="GAR_Gre_Citizen_Militia"):
    return {"id": uid, "side": uid[0], "kind": "inf", "type": typ, "x": float(x), "z": float(z), "men": 150,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.4, "bearing": 0.0, "general": False}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set()}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


OWN = [un("A1.4", 120, 20), un("A1.6", 110, 30), un("A1.7", 100, 40)]
FOES = [un("E1.5", 80, -223, "Rom_Principes"), un("E1.14", 60, -223, "Rom_Hastati")]


def assign(t, tick, hot, foes=FOES):
    st = mkst(OWN + foes, tick)
    sr = {u["id"]: ("reserve", None) for u in OWN}
    for uid in t.choke:
        sr[uid] = ("choke", None)
    t.choke_assign(st, sr, lambda u: True, lambda u: True, hot)
    return {tuple(round(v) for v in j["pt"]) for j in t.choke.values()}


t1 = dtac()
got = assign(t1, 10, {"South gate"})
check("real: South gate attacked, the passage holder goes to S4 (69, -21), 31 m, behind the merge n22 (%s)" % got,
      got == {(69, -21)}, got)
j = next(iter(t1.choke.values()), {})
check("... facing n22 (the enemy side), width 31 m", j.get("face") and math.hypot(j["face"][0] - 128, j["face"][1] + 75) < 3
      and 30 <= (j.get("width") or 0) <= 33, j)
assign(t1, 11, {"South gate"})
assign(t1, 12, {"South gate"})
sb = [s for s in LOG if s.startswith("SB2: block at S4 n19-n22")]
check("log 'SB2: block at S4 n19-n22 ... merge at n22 ... old pick S15' once in 3 ticks (%d)" % len(sb),
      len(sb) == 1 and "merge at n22" in sb[0] and "old pick S15" in sb[0] and "S5" in sb[0], sb)
CP.SB2_ON = False
t0 = dtac()
got0 = assign(t0, 10, {"South gate"})
CP.SB2_ON = True
check("switch off: the old spot S15 (112, -92) (%s)" % got0, got0 == {(112, -92)}, got0)

# enemy units at another gate move the choice (threatened gates from the enemy positions)
tw = dtac()
hot_w = tw.hot_gates([un("E1.2", -150, 115, "Rom_Hastati"), un("E1.3", -160, 100, "Rom_Hastati")])
gw = assign(tw, 10, hot_w)
ts = dtac()
hot_s = ts.hot_gates([un("E1.2", 50, -270, "Rom_Hastati"), un("E1.3", 40, -280, "Rom_Hastati")])
gs = assign(ts, 10, hot_s)
check("enemy at the West gate: hot %s, block S0 (-41, 78) as before (no change for the 17:40 and 18:08 sieges) (%s)"
      % (sorted(hot_w), gw), hot_w == {"West gate"} and gw == {(-41, 78)}, (hot_w, gw))
check("enemy at the South gate instead: hot %s, block S4 (69, -21) (%s)" % (sorted(hot_s), gs),
      hot_s == {"South gate"} and gs == {(69, -21)}, (hot_s, gs))
old_n = city.chokes(gate["North gate"]["pos"], min_from_m=40.0)
new_n = CP.chokes(Tac(city), gate["North gate"]["pos"], 40.0, 25.0)
check("North gate: one fastest way, same pick as before (L2 (121, 91))", ids(new_n)[:1] == ids(old_n)[:1] == [2],
      (ids(new_n), ids(old_n)))


# the real fight sectors after 17:56: tower dock (10, -179) and ram at the South gate, both n21, in both orders
def sectors(first, second):
    t = dtac()
    dock = {"eid": "E1.12", "kind": "tower", "dock": (10.0, -179.0), "eta": 0.0, "t": 0}
    ram = {"E1.14": {"kind": "ram", "gate": "South gate", "eta": 0.0}}
    for k, which in enumerate((first, first + second)):
        t.dock_threats = [dock] if "D" in which else []
        t.carriers = dict(ram) if "R" in which else {}
        assign(t, 20 + k, set())
    return {tuple(round(v) for v in j["pt"]) for j in t.choke.values()}


dr = sectors("D", "R")
rd = sectors("R", "D")
check("dock first, then ram: S4 (main) and S5 (the west street, 82 m from the gate) (%s)" % dr,
      dr == {(69, -21), (24, -157)}, dr)
check("ram first, then dock: S4 and the old next pick S15 (S5 is 26 m from the dock, inside the melee) (%s)" % rd,
      rd == {(69, -21), (112, -92)}, rd)
check("never the square street S36 (86, 45) in either order", (86, 45) not in dr | rd, (dr, rd))

# fall back line, enemies inside at 17:59:28: E1.14 and E1.5 at the gate (n21), E1.13 up S5
FIN = [un("E1.14", 60, -223), un("E1.5", 80, -223), un("E1.13", -48, -91)]
tf = dtac()
fl = tf.fallback_line(FIN)
CP.SB2_ON = False
fl0 = dtac().fallback_line(FIN)
CP.SB2_ON = True
check("fall back line on S4 (69, -21) behind the merge n22 (%s)" % ((fl and tuple(round(v) for v in fl["pt"])),),
      fl and fl["id"] == 4 and tuple(round(v) for v in fl["pt"]) == (69, -21) and fl["kind"] == "street", fl)
check("switch off: the old fall back line S15 (112, -92) (%s)" % ((fl0 and tuple(round(v) for v in fl0["pt"])),),
      fl0 and fl0["id"] == 15, fl0)
check("fall back line keeps the old rules (50 m from every enemy inside, closer to the square than the nearest)",
      fl and all(math.hypot(fl["pt"][0] - e["x"], fl["pt"][1] - e["z"]) >= T.SIEGE_FB_AHEAD_M for e in FIN)
      and 25 <= math.hypot(fl["pt"][0] - 136, fl["pt"][1] - 37) < min(math.hypot(e["x"] - 136, e["z"] - 37) for e in FIN))
fin_far = [un("E1.14", 75, -30), un("E1.5", 90, -10)]
fl2 = dtac().fallback_line(fin_far)
CP.SB2_ON = False
fl2o = dtac().fallback_line(fin_far)
CP.SB2_ON = True
check("enemies already past the merge (on S4 near n19): no line in front of them, same line as the old rule (S%s, old S%s)"
      % (fl2 and fl2["id"], fl2o and fl2o["id"]), (fl2 and fl2["id"]) == (fl2o and fl2o["id"]) and (fl2 is None or
                                                                                                    fl2["id"] not in (4, 15)), (fl2, fl2o))

print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
