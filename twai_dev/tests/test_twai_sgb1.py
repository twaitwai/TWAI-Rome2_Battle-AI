"""test_twai_sgb1.py - SGB1: in a siege attack the flank guard riders help the general (twai_siegegenbox.py).

Scene of the owner test 20261221_195615: our general A1.1 at his staging slot (374,-451), flank guard riders A1.12 (305,-606),
A1.13 (354,-284), A1.14 (357,-239); the defender's general E1.1 rides round the city and comes at 135 to 200 m, then
fights A1.1 in melee. The city and the force check are stubs, the rest (twai_enemyview, twai_stageslot, SiegeAttack) is real.
Start: python twai_dev\\tests\\test_twai_sgb1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_siege as SG
import twai_siegegenbox as SGB
import twai_stageslot as STS

fails, count = [], [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


SG.ammo_json = lambda: {"proj": {"att_arrow_tower_stone_normal": [220, 0, 30, 5, 0, 0]}}   # the MK1212 tower: 220 m
TOWERS = [(-300.0, 200.0), (300.0, 200.0), (-300.0, -200.0), (300.0, -200.0), (0.0, 200.0)]


class City:
    tower_pts = TOWERS
    pieces = []

    def is_inside(self, x, z):
        return -300 < x < 300 and -200 < z < 200


class Tac:
    def __init__(self):
        self.city, self.logs = City(), []

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def elevated(self, u):
        return False

    def contacts(self, u, units):
        return [x for x in units if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < 35.0]


def U(uid, x, z, **k):
    return dict({"id": uid, "side": uid[0], "type": "horse", "kind": "cav", "x": float(x), "z": float(z), "men": 80,
                 "routing": False, "visible": True, "ammo": None}, **k)


OWN = {"A1.1": (374, -451), "A1.12": (305, -606), "A1.13": (354, -284), "A1.14": (357, -239)}


class Battle:
    def __init__(self, own=None, phase="assault"):
        self.tac = Tac()
        self.sa = SG.SiegeAttack(self.tac)
        self.sa.phase = phase
        self.sa.locked = lambda st: set()
        self.own = dict(own or OWN)
        self.tick = 1000
        sl = STS.mem(self.sa)["slots"]
        for k, p in self.own.items():
            if k != "A1.1":
                sl[k] = {"pos": p, "hw": 20, "cav": True, "what": "riders", "t": 0}
        self.busy = set()
        self.ratio, self.need, self.calls = 1.4, 1, []
        SGB.FC.decide = self.decide

    def decide(self, tac, st, u, x, foes, own, mates=(), who="", **k):
        self.calls.append((u["id"], tuple(mates)))
        return (1 + len(mates) >= self.need), self.ratio

    def step(self, e=None, dt=1, extra=(), **ek):
        """One tick: e = (x, z) of E1.1 (None: not on the map). Returns (groups, busy)."""
        self.tick += dt
        units = [U(k, *p, general=(k == "A1.1")) for k, p in self.own.items()]
        if e is not None:
            units.append(U("E1.1", e[0], e[1], **ek))
        units += list(extra)
        st = {"tick": self.tick, "units": units, "by_id": {u["id"]: u for u in units}}
        foes = [u for u in units if u["side"] == "E" and u["visible"] is not False]
        cav = [u for u in units if u["side"] == "A" and u["id"] not in ("A1.1", "A1.2")]
        gen = [u for u in units if u["id"] == "A1.1"]
        self.busy = set()
        out = SGB.groups(self.sa, st, foes, cav, self.busy, self.tick, gen)
        return out, self.busy

    def lines(self):
        return [s for s in self.tac.logs if s.startswith("SGB1: ")]


def helpers(out):
    return [g["units"][0] for g, _w in out if g["name"].startswith("SGB1 help")]


def general_order(out):
    return next((g for g, _w in out if g["name"].startswith("SGB1 general")), None)


print("--- 1. the scene of the log: E1.1 comes at 173 m, helpers by the force check, nearest first")
b = Battle()
b.need = 2
out, busy = b.step((502, -334))
check("helpers A1.13 and A1.14, nearest to E1.1 first, A1.12 stays", helpers(out) == ["A1.13", "A1.14"], helpers(out))
g = out[0][0]
check("attack job on E1.1 with run, helpers busy for the later flank guard loop", g["task"] == "attack"
      and g["target"] == "E1.1" and g["run"] is True and {"A1.13", "A1.14"} <= busy and "A1.12" not in busy, (g, busy))
check("force check asked for the first helper with the second rider as mate", b.calls[-1] == ("A1.13", ("A1.14",)), b.calls)
go = general_order(out)
check("general not in melee, no helper near: he rides to the nearest helper (run)", go is not None and go["run"] is True
      and go["to"] == [354.0, -284.0], go)
check("one log line for the threat, one for the general", len(b.lines()) == 2 and "A1.13, A1.14 help" in b.lines()[0]
      and "A1.1 rides to A1.13 (no helper near, not in melee)" in b.lines()[1], b.lines())
n = len(b.calls)
for _ in range(4):
    out, busy = b.step((502, -334))
check("same state again: no new log line and no new force check within 10 s", len(b.lines()) == 2 and len(b.calls) == n,
      (b.lines(), len(b.calls), n))

print("--- 2. 200 m: the owner's distance")
got = []
for d in (199.0, 201.0):
    b = Battle({"A1.1": (0, -600), "A1.13": (900, -900)})   # only the general counts, the rider is far
    got.append(helpers(b.step((0, -600 + d))[0]))
check("enemy 199 m from the general: help, 201 m: none", got == [["A1.13"], []], got)
b = Battle({"A1.1": (0, -900), "A1.13": (260, -1000)})   # the slot of the rider counts too
slot_d = 199.0
out, _ = b.step((260 + slot_d, -1000))
check("an enemy 199 m from a flank guard slot also starts the help", helpers(out) == ["A1.13"], helpers(out))

print("--- 3. up to SGB1_MAX helpers")
b = Battle(dict(OWN, **{"A1.15": (400, -300), "A1.16": (420, -320)}))
b.need = 99
b.step((502, -334))
out, _ = b.step((502, -334), dt=11)
nobody = helpers(out)
b2 = Battle(dict(OWN, **{"A1.15": (400, -300), "A1.16": (420, -320)}))
b2.need = 99
out, _ = b2.step((380, -440))   # E1.1 in melee with A1.1 (14 m)
check("force check never yes: nobody goes, but in melee with the general the 3 nearest still go", nobody == []
      and len(helpers(out)) == 3 and set(helpers(out)) <= {"A1.13", "A1.14", "A1.15", "A1.16"}, (nobody, helpers(out)))
b3 = Battle()
b3.need = 1
out, _ = b3.step((502, -334))
check("a won force check with one rider: one helper", helpers(out) == ["A1.13"], helpers(out))

print("--- 4. the general: rides, holds near a helper, holds in melee")
b = Battle(dict(OWN, **{"A1.13": (374, -420)}))   # a helper 31 m from the general
out, _ = b.step((502, -334))
go = general_order(out)
ho = go is not None and go["run"] is False and go["to"] == [374.0, -451.0]
b.own["A1.13"] = (500, -340)
out, _ = b.step((502, -334))
hold2 = general_order(out)["run"] is False
check("a helper within 40 m: he holds his place (no run), and keeps holding when it rode off", ho and hold2, (go, hold2))
b = Battle()
out, _ = b.step((380, -440))
check("in melee with E1.1: no order for the general (his reflex fights), help sent", general_order(out) is None
      and helpers(out) != [], (general_order(out), helpers(out)))
b = Battle()
b.need = 99
b.own["A1.2"] = (374, -380)
out, _ = b.step((502, -334), extra=[U("A1.2", 374, -380, kind="inf")])
go = general_order(out)
check("no helper (force check lost), not in melee: he rides to the nearest own unit", go is not None
      and go["to"] == [374.0, -380.0] and "A1.1 rides to A1.2 (no helper, not in melee)" in " ".join(b.lines()),
      (go, b.lines()))

print("--- 5. never into danger")
b = Battle({"A1.1": (300, -460), "A1.13": (300, -330)})
out, _ = b.step((300, -400))   # 200 m from the tower at (300,-200): inside its 220 m range
check("threat in tower range, no melee: no helper, log names the tower", helpers(out) == []
      and any("range of a tower" in s for s in b.lines()), (helpers(out), b.lines()))
b = Battle({"A1.1": (300, -420), "A1.13": (300, -330)})
out, _ = b.step((300, -400))
check("the same place but in melee with the general: help goes", helpers(out) == ["A1.13"], helpers(out))
b = Battle({"A1.1": (0, -300), "A1.13": (0, -260)})
out, _ = b.step((0, -150))
check("an enemy inside the walls is no threat", out == [] and b.lines() == [], (out, b.lines()))
b = Battle({"A1.1": (374, -451), "A1.13": (354, -284), "A1.14": (357, -239)})
b.sa.jobs["A1.13"] = {"job": "tower"}
del b.own["A1.14"]
out, _ = b.step((502, -334), extra=[U("A1.14", 357, -239, routing=True)])
check("a rider with a job or a routing rider is no helper", "A1.13" not in helpers(out) and "A1.14" not in helpers(out),
      helpers(out))

print("--- 6. the end")
b = Battle()
b.need = 2
b.step((502, -334))
out, busy = b.step((502, -334), routing=True)
check("E1.1 routs: no job, nobody busy, one end line with the helpers back to the flank guard", out == [] and not busy
      and b.lines()[-1] == "SGB1: E1.1 is gone (routs): A1.13, A1.14 back to the flank guard", (out, b.lines()[-1]))
b = Battle()
b.step((502, -334))
out, _ = b.step((502 + 300, -334 - 200))   # 360 m from the general, 300 from the slots: out
check("the threat left beyond 250 m: released, one line", out == [] and "is gone (is out of reach)" in b.lines()[-1], b.lines())
b = Battle()
b.step((502, -334))
out, _ = b.step((490 + 60, -334 - 40))     # 247 m from A1.13: inside the keep distance, still on
check("inside THREAT_M + 50 m the help goes on", helpers(out) != [], (helpers(out), b.lines()))
b = Battle({"A1.1": (0, -900), "A1.13": (0, -1000)})
b.step((0, -800))
out, _ = b.step((0, 0 + 150))
check("E1.1 back inside the walls: end line says so", out == [] and "back inside the walls" in b.lines()[-1], b.lines())

print("--- 7. out of sight: the last seen spot counts for SGB1_SEEN_S")
b = Battle()
b.step((502, -334))
out, _ = b.step((502, -334), dt=10, visible=False)
gh = [g for g, _w in out if g["name"].startswith("SGB1 help")]
out2, _ = b.step((502, -334), dt=25, visible=False)
check("lost sight: helpers ride to the general (no attack at a ghost); 30 s after the last sighting it ends",
      gh and gh[0]["task"] == "move" and gh[0]["to"] == [374.0, -451.0] and out2 == []
      and "is out of sight" in b.lines()[-1], (out, b.lines()))

print("--- 8. switch, phase, error, hook")
SGB.SGB1_ON = False
b = Battle()
out, busy = b.step((502, -334))
ok_off = out == [] and not busy and b.lines() == []
SGB.SGB1_ON = True
b = Battle(phase="city")
out, busy = b.step((502, -334))
check("switch off and phase city: no group, nobody busy (the riders stay on their slots)", ok_off and out == [] and not busy)
b = Battle()
SGB._candidates, keep = (lambda *a, **k: 1 / 0), SGB._candidates
out, busy = b.step((502, -334))
SGB._candidates = keep
check("an error gives no groups and one SGB1 error line", out == [] and any("SGB1: error" in s for s in b.tac.logs))
src = open(os.path.join(_twaipath.MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
i, j, k = src.find("# sally: enemies outside the city"), src.find("SGB.groups(self, st, foes, cav, busy, now, general)"), \
    src.find("foot = [u for u in foot if u[\"id\"] not in busy]")
check("hook in SiegeAttack.step: after the sally loop, before the foot and rider filters and the flank guard loop",
      0 < i < j < k < src.find("guards the flank of the staging line"), (i, j, k))

print("RESULT sgb1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAILED", count[0], len(fails)))
raise SystemExit(len(fails))
