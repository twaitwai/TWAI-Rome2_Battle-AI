"""test_twai_sgm1_duel.py - SGM1 duel (owner 21.12.): waiting missiles of the siege attack stay and shoot enemy missile
units on the wall when they win the missile duel (MD1 forecast, wall factor 2.0), else they go out of its range. Synthetic.
Start: python twai_dev\\tests\\test_twai_sgm1_duel.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math

import twai_tactics  # noqa: F401
import twai_siege as SG
import twai_siegemiss as SGM
import twai_stageslot as STS

SG.ammo_json = lambda: {"proj": {"arrow_tower": [190]}}
fails, count = [], [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


class City:
    """Wall z = 0, the city lies north (z > 0), towers far away unless given."""
    def __init__(self, towers):
        self.wall_segs, self.tower_pts = [((-300.0, 0.0), (300.0, 0.0))], list(towers)
        self.gates, self.plaza = [GATE], (0.0, 200.0)

    def is_inside(self, x, z):
        return z > 0


def data(rng, reload_=10.0, role="missile_inf"):
    return {"role": role, "accuracy": 20, "hp": 100, "armour": 10, "shield_block": 0,
            "missile": {"range": rng, "damage": 30, "ap": 5, "reload": reload_, "ammo": 20}}


class DB:
    T = {"bow": data(150), "good": data(150, 4.0), "long": data(200), "spear": {"role": "spear_inf"}}

    def get(self, t):
        return self.T.get(t, {})

    def role_of(self, u):
        return self.get(u["type"]).get("role")


class Tac:
    def __init__(self, towers):
        self.city, self.db, self.logs = City(towers), DB(), []

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return st["own"]

    def elevated(self, e):
        return bool(e.get("up"))

    def foe_role(self, e):
        return self.db.role_of(e)


GATE = {"name": "South gate", "pos": (0.0, 0.0), "k": 2}
STAGE, FWD, LAT, FAR = (0.0, -300.0), (0.0, 1.0), (1.0, 0.0), [(-900.0, 0.0), (900.0, 0.0)]


def U(uid, x, z, men=100, typ="bow", side="A", up=False, **k):
    return dict({"id": uid, "side": side, "type": typ, "kind": "inf", "x": float(x), "z": float(z), "men": men, "up": up,
                 "width": 30.0, "ammo": 1000}, **k)


class B:
    def __init__(self, miss, phase="assault", towers=FAR, extra=()):
        self.tac = Tac(towers)
        self.sa = SG.SiegeAttack(self.tac)
        self.sa.phase, self.miss, self.extra, self.tick = phase, miss, list(extra), 100
        self.sa.on_wall = lambda st: []

    def step(self, foes):
        """Through SiegeAttack._other_groups: {unit: group}."""
        self.tick += 1
        groups = []
        st = {"tick": self.tick, "own": self.miss + self.extra, "vehicles": {}}
        self.sa._other_groups({"docks": [], "gate": GATE, "stage": STAGE}, foes, self.tac, self.miss, set(), STAGE, FWD, LAT,
                              lambda g, why: groups.append(dict(g, why=why)), GATE, self.tac.city, [], st, [], None, [], [],
                              groups)
        return {g["units"][0]: g for g in groups}


def shoots(g, eid):
    return g["task"] == "attack" and g["target"] == eid


def out_of(g, e, r):
    return g["task"] == "move" and math.dist(g["to"], (e["x"], e["z"])) > r


def three(men=100, typ="bow"):
    return [U("A1.%d" % (6 + i), -40 + 40 * i, -120, men, typ) for i in range(3)]


print("--- 1. the duel decides")
e1 = U("E1.1", 0, 5, side="E", up=True)
for ph in ("approach", "assault"):
    b = B(three(), ph)
    o = b.step([e1])
    check("%s: three units against one equal one on the wall: they win and all shoot it from where they stand" % ph,
          all(shoots(o[u], "E1.1") for u in o) and len(o) == 3, o)
b = B([U("A1.6", 0, -120)])
o = b.step([e1])
check("one against one equal unit on the wall: it would lose (wall factor 2), it goes out of its range", out_of(o["A1.6"], e1, 150), o)
check("the log names the duel and the ratio", any("missile duel A1.6 against E1.1: ratio 0.50" in s for s in b.tac.logs), b.tac.logs)
o = B([U("A1.6", 0, -120)]).step([dict(e1, up=False, z=-1.0)])
check("the same enemy not on a wall: ratio 1.0, it stays and shoots", shoots(o["A1.6"], "E1.1"), o)
o = B([U("A1.6", 0, -120, typ="good")]).step([e1])
check("better missile stats (2.5 x the rate of fire) win against the wall", shoots(o["A1.6"], "E1.1"), o)
o = B([U("A1.6", 0, -120, 40)]).step([dict(e1, up=False, z=-1.0)])
check("40 men against 100 lose", out_of(o["A1.6"], e1, 150), o)
fo = [e1, U("E1.2", 20, 5, side="E", up=True), U("E1.3", -20, 5, side="E", up=True)]
o = B(three()).step(fo)
check("three against three on the wall: all go out of range of all", all(out_of(o[u], e, 150) for u in o for e in fo), o)

print("--- 2. who counts")
mix = [U("A1.6", 0, -120), U("A1.7", 200, -300), U("A1.8", -200, -300)]
o = B(mix).step([e1])
check("own units that cannot reach the enemy do not count: the one near the wall steps back", out_of(o["A1.6"], e1, 150), o)
o = B([U("A1.6", 0, -180)]).step([dict(e1, type="long", up=False, z=-1.0, men=20)])
check("an enemy with a longer range that it cannot reach itself: no duel, it steps back", out_of(o["A1.6"], e1, 200), o)
o = B([U("A1.6", 0, -120)]).step([dict(e1, ammo=0)])
check("an enemy without ammunition: no duel, it shoots as before", shoots(o["A1.6"], "E1.1"), o)
o = B([U("A1.6", 0, -120)]).step([dict(e1, type="spear")])
check("an enemy that has no missiles: no duel, it shoots as before", shoots(o["A1.6"], "E1.1"), o)
e2 = U("E1.2", 5, 5, side="E", up=True, visible=False)
o = B(three()).step([e1, e2])
check("an unseen enemy missile unit does not count", all(shoots(o[u], "E1.1") for u in o), o)

print("--- 3. towers stay first")
b = B(three(), towers=[(0.0, 0.0)])
o = b.step([e1])
check("inside the range of a live tower they go out even when they win the duel",
      all(o[u]["task"] == "move" and STS.clear(b.sa, o[u]["to"], 15.0, GATE["pos"]) for u in o), o)

print("--- 4. no to and fro")
b = B(three(65))
s = [all(shoots(g, "E1.1") for g in b.step([e1]).values())]        # ratio (195 / 100) ^ 2 / 2 = 1.9
for u in b.miss:
    u["men"] = 45                                                  # 0.91: under 1.0, over 0.8
s.append(all(shoots(g, "E1.1") for g in b.step([e1]).values()))
for u in b.miss:
    u["men"] = 40                                                  # 0.72
s.append(all(g["task"] == "move" for g in b.step([e1]).values()))
for u in b.miss:
    u["men"] = 45
s.append(all(g["task"] == "move" for g in b.step([e1]).values()))
check("a duel that is won is given up only under 0.8, and taken up again only from 1.0 on", s == [True] * 4, s)

print("--- 5. switch and errors")
SGM.SGM1_DUEL_ON = False
o = B(three()).step([e1])
check("switch off: they go out of range (STS1 as before)", all(out_of(o[u], e1, 150) for u in o), o)
SGM.SGM1_DUEL_ON = True
import twai_missileduel as MD  # noqa: E402
keep, MD.forecast = MD.forecast, None
b = B(three())
o = b.step([e1])
MD.forecast = keep
check("an error in the forecast: a log line, they go out of range", all(out_of(o[u], e1, 150) for u in o)
      and any("error" in s and "duel" in s for s in b.tac.logs), b.tac.logs)
print("RESULT sgm1_duel: %s (%d checks, %d failures)" % ("OK" if not fails else "FAILED", count[0], len(fails)))
raise SystemExit(len(fails))
