"""test_twai_sgb1b.py - SGB1b: in a siege attack the waiting foot (spears, pikes, heavy foot) helps the general too
(twai_siegegenbox.py, switch SGB1B_ON, SGB1_FOOT_M 150 m). Same scene as test_twai_sgb1.py: our general A1.1 at (374,-451),
the defender's general E1.1 at (502,-334) (173 m), a tower at (300,-200) with 220 m range. City, force check and unit data
are stubs, the rest (twai_enemyview, twai_stageslot, SiegeAttack, twai_towerwalk) is real.
Start: python twai_dev\\tests\\test_twai_sgb1b.py"""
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
DATA = {"horse": {"role": "melee_cav", "speed_run": 10.0},
        "spear": {"role": "spear_inf", "spear": True, "speed_run": 6.0, "armour_ref": 20},
        "heavy": {"role": "melee_inf", "speed_run": 6.0, "armour_ref": 60},
        "light": {"role": "melee_inf", "speed_run": 6.0, "armour_ref": 10},
        "bow": {"role": "missile_inf", "speed_run": 6.0, "armour_ref": 60}}


class City:
    tower_pts = TOWERS
    pieces = []

    def is_inside(self, x, z):
        return -300 < x < 300 and -200 < z < 200


class DB:
    def get(self, typ):
        return DATA.get(typ) or {}

    def role_of(self, u):
        return self.get(u["type"]).get("role")


class Tac:
    def __init__(self):
        self.city, self.logs, self.db, self.up, self.hands_off = City(), [], DB(), set(), set()

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def elevated(self, u):
        return u["id"] in self.up

    def contacts(self, u, units):
        return [x for x in units if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < 35.0]


def U(uid, x, z, **k):
    return dict({"id": uid, "side": uid[0], "type": "horse", "kind": "cav", "x": float(x), "z": float(z), "men": 80,
                 "routing": False, "visible": True, "ammo": None}, **k)


OWN = {"A1.1": (374, -451), "A1.12": (590, -560)}     # the rider stands 242 m from E1.1 (it is a flank guard slot too)
SPEAR = {"A1.9": (502, -414)}                          # 80 m from E1.1, 133 m from the general


class Battle:
    def __init__(self, own=None, foot=None, phase="assault"):
        self.tac = Tac()
        self.sa = SG.SiegeAttack(self.tac)
        self.sa.phase = phase
        self.sa.locked = lambda st: set()
        self.own, self.foot = dict(OWN if own is None else own), dict(SPEAR if foot is None else foot)
        self.ftype, self.fx = {}, {}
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

    def step(self, e=(502, -334), dt=1, extra=(), foes_extra=(), **ek):
        self.tick += dt
        units = [U(k, *p, general=(k == "A1.1")) for k, p in self.own.items()]
        foot = [U(k, *p, **dict({"type": self.ftype.get(k, "spear"), "kind": "inf", "width": 25.0}, **self.fx.get(k, {})))
                for k, p in self.foot.items()]
        if e is not None:
            units.append(U("E1.1", e[0], e[1], **ek))
        units += list(foes_extra)
        st = {"tick": self.tick, "units": units + foot + list(extra), "by_id": {}}
        st["by_id"] = {u["id"]: u for u in st["units"]}
        foes = [u for u in st["units"] if u["side"] == "E" and u["visible"] is not False]
        cav = [u for u in units if u["side"] == "A" and u["id"] != "A1.1"]
        gen = [u for u in units if u["id"] == "A1.1"]
        self.sa._sgb1_foot = foot
        self.busy = set()
        out = SGB.groups(self.sa, st, foes, cav, self.busy, self.tick, gen)
        return out, self.busy

    def lines(self):
        return [s for s in self.tac.logs if s.startswith("SGB1: ")]


def helpers(out):
    return [g["units"][0] for g, _w in out if g["name"].startswith("SGB1 help")]


def general_order(out):
    return next((g for g, _w in out if g["name"].startswith("SGB1 general")), None)


print("--- 1. a waiting spear 80 m from the threat goes before a rider 242 m away")
b = Battle()
out, busy = b.step()
check("need 1: the spear (13 s) goes, the rider (24 s) stays", helpers(out) == ["A1.9"], helpers(out))
g = out[0][0]
check("attack order with run on E1.1, the spear is busy (the siege code skips it), the rider is not",
      g["task"] == "attack" and g["target"] == "E1.1" and g["run"] is True and "A1.9" in busy and "A1.12" not in busy, (g, busy))
check("force check asked for the spear alone first", b.calls[0] == ("A1.9", ()), b.calls)
b = Battle()
b.need = 2
out, busy = b.step()
check("need 2: the spear is the attacker, the rider the mate", helpers(out) == ["A1.9", "A1.12"]
      and b.calls[-1] == ("A1.9", ("A1.12",)), (helpers(out), b.calls))
check("log line names the kinds: spear + rider", any("A1.9 (spear) + A1.12 (rider) help (force check" in s for s in b.lines()),
      b.lines())

print("--- 2. 150 m: the owner OK distance for foot")
got = []
for d in (149.0, 151.0):
    b = Battle(foot={"A1.9": (502, -334 - d)})
    got.append("A1.9" in helpers(b.step()[0]))
check("spear 149 m from the threat helps, 151 m does not (the rider then goes alone)", got == [True, False], got)
b = Battle(foot={"A1.9": (502, -334 - 200)})
b.need = 2
out, _ = b.step()
check("a spear 200 m away does not go (the rider alone cannot win: no helper at need 2)", "A1.9" not in helpers(out), helpers(out))
b = Battle(foot={"A1.9": (502, -334 - 140)})
b.step()
b.foot["A1.9"] = (502, -334 - 190)
out, _ = b.step(dt=11)   # the force check is asked again: a helper already, so up to 150 + 50 m
stays = helpers(out) == ["A1.9"]
b.foot["A1.9"] = (502, -334 - 215)
out, _ = b.step(dt=11)
check("a foot helper already on the job stays up to 150 + 50 m (no flicker), is released beyond 200 m at the next check",
      stays and "A1.9" not in helpers(out), (stays, helpers(out)))

print("--- 3. who is never a foot helper")


bad = []


def never(name, setup, e=(502, -334), **kw):
    b = Battle(**kw)
    setup(b)
    out, _ = b.step(e)
    if "A1.9" in helpers(out):
        bad.append(name)


never("a carrier (siege kinds: tower) never goes", lambda b: b.sa.kinds.update({"A1.9": "tower"}))
never("a unit with a siege job (ram crew) never goes", lambda b: b.sa.jobs.update({"A1.9": {"what": "gate", "mpw1": True}}))
never("a TW1 tower walk escort never goes", lambda b: b.sa.__dict__.setdefault("_tw1", {}).update({"A1.9": 3}))
never("a narrow unit (it carries equipment) never goes", lambda b: b.fx.update({"A1.9": {"width": 8.0}}))
never("a unit locked to the wall assault never goes", lambda b: setattr(b.sa, "locked", lambda st: {"A1.9"}))
never("a unit on the wall (elevated) never goes", lambda b: b.tac.up.add("A1.9"))
never("a unit inside the walls never goes (no towers here: only that rule can stop it)",
      lambda b: setattr(b.tac.city, "tower_pts", []), e=(340, 0), own={"A1.1": (330, -20), "A1.12": (700, -500)},
      foot={"A1.9": (280, 0)})
never("a routing unit never goes", lambda b: b.fx.update({"A1.9": {"routing": True}}))
never("a unit that follows up a tower never goes", lambda b: b.sa.follow.update({"A1.9": {"k": 1}}))
never("a unit that left the game AI alone (hands off) never goes", lambda b: b.tac.hands_off.add("A1.9"))
never("a unit that stands in tower range itself never goes", lambda b: None, e=(300, -520), foot={"A1.9": (300, -400)},
      own={"A1.1": (300, -600), "A1.12": (590, -700)})
never("a gate is open (the foot marches)", lambda b: setattr(b.sa, "open_gates", {"gate 1"}))


class Q:
    fwd = {"gate": {"name": "g"}}


never("a gate about to break (GQ1 forward march)", lambda b: setattr(b.sa, "_gq1", Q()))
check("none of these goes: carrier, ram crew, TW1 escort, narrow, locked, on the wall, inside, routing, follower, hands off, "
      "in tower range, open gate, GQ1 march", not bad, bad)
b = Battle(foot={"A1.9": (600, -250)})   # 129 m from E1.1, in contact with E1.2 (no threat itself: 323 m from the general)
b.need = 1
out, _ = b.step(foes_extra=[U("E1.2", 610, -230, type="spear", kind="inf")])
b2 = Battle(foot={"A1.9": (600, -250)})
b2.need = 1
check("a unit in melee with another enemy never goes (the rider does); without that enemy the same spear goes",
      helpers(out) == ["A1.12"] and "A1.9" in helpers(b2.step()[0]), helpers(out))

print("--- 4. which foot: spears and pikes, heavy foot; not light foot, not missile foot")
got = {}
for t in ("spear", "heavy", "light", "bow"):
    b = Battle()
    b.ftype["A1.9"] = t
    got[t] = "A1.9" in helpers(b.step()[0])
check("spear and heavy (armour_ref 60) help; light (10) and missile foot do not",
      got == {"spear": True, "heavy": True, "light": False, "bow": False}, got)

print("--- 5. the shared pool: arrival time, spear first within 10 s against a rider threat")
own3 = {"A1.1": (374, -451), "A1.13": (354, -284)}   # the rider: 167 m = 16.7 s
b = Battle(own3, {"A1.9": (502, -452)})               # the spear: 118 m = 19.7 s
check("rider threat: the spear (3 s later, counted 10 s nearer) goes first", helpers(b.step()[0]) == ["A1.9"])
b = Battle(own3, {"A1.9": (502, -452)})
check("foot threat: no spear bonus, the rider (16.7 s) goes first", helpers(b.step(kind="inf")[0]) == ["A1.13"])
check("rider threat, a spear 8 s later (149 m = 24.8 s) than the rider is still counted nearer", helpers(
    Battle(own3, {"A1.9": (502, -334 - 149)}).step()[0]) == ["A1.9"])
b = Battle(dict(own3, **{"A1.14": (357, -239)}), {"A1.9": (502, -414), "A1.10": (520, -420)})
b.ftype["A1.10"] = "heavy"
b.need = 99
out, _ = b.step((380, -440))                          # in melee with the general: the 3 nearest go anyway
check("never more than SGB1_MAX = 3 helpers in all", len(helpers(out)) == 3, helpers(out))

print("--- 6. tower range for foot")
b = Battle({"A1.1": (300, -460), "A1.12": (590, -700)}, {"A1.9": (300, -540)})   # E1.1 at (300,-400): 200 m from a tower
out, _ = b.step((300, -400))
check("threat in tower range, no melee: no foot helper, the log names the tower", helpers(out) == []
      and any("range of a tower" in s for s in b.lines()), (helpers(out), b.lines()))
b = Battle({"A1.1": (300, -420), "A1.12": (590, -700)}, {"A1.9": (300, -540)})
out, _ = b.step((300, -400))
check("the same place in melee with the general: the foot helps", helpers(out) == ["A1.9"], helpers(out))

print("--- 7. the general rides to the nearest helper, foot included")
b = Battle({"A1.1": (374, -451), "A1.12": (590, -700)}, SPEAR)   # the rider is far, the spear is 133 m from the general
b.need = 1
out, _ = b.step()
go = general_order(out)
check("he rides (run) to the spear helper", go is not None and go["run"] is True and go["to"] == [502.0, -414.0], go)
check("log: the general rides to A1.9", any("A1.1 rides to A1.9 (no helper near, not in melee)" in s for s in b.lines()),
      b.lines())
b = Battle({"A1.1": (480, -420), "A1.12": (590, -700)}, SPEAR)   # the spear is 25 m from the general
go = general_order(b.step()[0])
check("a foot helper within 40 m: the general holds his place", go is not None and go["run"] is False, go)

print("--- 8. the threat is gone: the foot helper is free again")
b = Battle()
b.step()
out, busy = b.step(routing=True)
check("E1.1 routs: no group, nobody busy (the siege code gives A1.9 its staging line order the next tick), end line names "
      "the spear", out == [] and not busy and b.lines()[-1] == "SGB1: E1.1 is gone (routs): A1.9 back to the siege order",
      (out, busy, b.lines()[-1]))
b = Battle()
b.need = 2
b.step()
out, busy = b.step(routing=True)
check("a mixed end line names both groups", b.lines()[-1] == "SGB1: E1.1 is gone (routs): A1.12 back to the flank guard, "
      "A1.9 back to the siege order", b.lines()[-1])

print("--- 9. phase city, switch off")
b = Battle(phase="city")
out, busy = b.step()
check("phase city: nothing", out == [] and not busy)
SGB.SGB1B_ON = False
b = Battle()
b.need = 1
out, busy = b.step()
SGB.SGB1B_ON = True
check("SGB1B_ON False: riders only, as before (the spear is no helper, the rider goes, no kind tags)",
      helpers(out) == ["A1.12"] and "A1.9" not in busy and "(rider)" not in " ".join(b.lines()), (helpers(out), b.lines()))

print("--- 10. hook")
src = open(os.path.join(_twaipath.MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
i, j, k = src.find("# sally: enemies outside the city"), src.find("self._sgb1_foot = foot"), src.find("SGB.groups(self, st, foes, cav")
m = src.find("foot = [u for u in foot if u[\"id\"] not in busy]")
check("the foot is handed over after the sally loop and before the busy filter of foot", 0 < i < j < k < m, (i, j, k, m))

print("RESULT sgb1b: %s (%d checks, %d failures)" % ("OK" if not fails else "FAILED", count[0], len(fails)))
raise SystemExit(len(fails))
