"""test_twai_scv1_pack.py - SCV1 fix 21.12. (owner game test 21.12.: 9 riders, 2 spears, 2 ram crews; only the spears
fought, the riders waited). 1. A unit that carries or holds siege equipment is no fit foot (twai_siegecav.crew in rh
and rh_burn). 3. Riders and missiles only: the riders as one pack weigh the gate area (twai_forecast.decide, stubbed
here); yes: gate open = the free riders attack the gate area, gate closed = the old burn path; two "no" in a row: the
SG1 city.11 withdraw path of twai_cityatt.step. Stub tactician and siege attack: runs without map data.
Start: python twai_dev\\tests\\test_twai_scv1_pack.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import sys

import twai_cityatt as CAT
import twai_siegecav as SCV

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:400]))
    if not ok:
        fails.append(name)


SCV.STR1M.ratio_power = lambda tac, u: float(u.get("men") or 0)    # head count power
SCV.CA.is_spear = lambda tac, e: e.get("role") == "spear_inf"
DECIDE = {"go": True, "calls": 0}


def fake_decide(tac, st, u, x, foes, own, mates=(), who="", **k):
    DECIDE["calls"] += 1
    DECIDE["last"] = (u["id"], x["id"], tuple(mates), who)
    return DECIDE["go"], (1.5 if DECIDE["go"] else 0.4)


SCV.FC.decide = fake_decide
GU = {"ok": True}
__import__("twai_giveup").contact_ok = lambda tac, st: GU["ok"]   # GU2 gate, stubbed


def un(uid, x, z, men=100, kind="inf", role="melee_inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "x": float(x), "z": float(z), "men": men, "routing": False,
            "visible": True, "role": role, "general": uid == "A1.1"}


class City:
    plaza = (0.0, 200.0)
    gates = [{"name": "Northwest gate", "k": 7, "pos": (0.0, 100.0)}]

    def is_inside(self, x, z):
        return z > 100


class Tac:
    def __init__(self, units, caps=("withdraw",)):
        self.units, self.logs, self.caps, self.city = units, [], set(caps), City()
        self.withdrawn = set()

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def is_cav_unit(self, u):
        return u["kind"] == "cav"

    def eff_role(self, u):
        return u["role"]

    def elevated(self, e):
        return False

    def contacts(self, u, foes):
        return []

    def cap(self, c):
        return c in self.caps

    def log(self, s):
        self.logs.append(s)

    def wd_group(self, st, u, foes, why):
        return {"name": "Withdraw %s" % u["id"], "units": [u["id"]], "task": "withdraw"}


class SA:
    def __init__(self, tac, phase="breach", opened=True):
        self.tac, self.phase, self.sector = tac, phase, {"gate": City.gates[0], "stage": (0.0, 0.0)}
        self.open_gates = {"Northwest gate"} if opened else set()
        self.kinds, self.jobs, self.reocc, self.no_equip, self.veh_crew, self.veh_kind = {}, {}, {}, set(), {}, {}
        self.docked, self.burn, self.follow, self.burn_done = {}, None, {}, set()
        tac.siege_attack = self


GEN = un("A1.1", 0, -50, 40, "cav", "general")
RID = [un("A1.%d" % (6 + i), -40 + 10 * i, 40, 130 - i, "cav", "melee_cav") for i in range(9)]
SPEARS = [un("A1.4", 0, 60, 120, role="spear_inf"), un("A1.5", 10, 60, 120, role="spear_inf")]
CREWS = [un("A1.2", 0, 70, 60), un("A1.3", 20, 70, 60)]
BOW = [un("A1.16", 0, 20, 80, "ranged", "missile_inf")]
FOES = [un("E1.6", 0, 120, 120, role="spear_inf"), un("E1.8", 5, 125, 100, role="melee_inf"),
        un("E1.9", 0, 400, 100, role="missile_inf")]


def st_of(units, tick, veh=None):
    return {"tick": tick, "units": [dict(u) for u in units], "vehicles": veh or {}}


def scene(units, tick=10, **kw):
    ta = Tac(units)
    sa = SA(ta, **kw)
    return ta, sa


# ---------------------------------------------------------------- A. rule 1: crews are no fit foot
print("--- A. equipment crews")
SCV.SCV1_RAMFOOT_ON = True
ALL0 = [GEN] + RID + SPEARS + CREWS + BOW
ta, sa = scene(ALL0)
sa.kinds, sa.veh_crew, sa.veh_kind = {"A1.2": "ram", "A1.3": "ram"}, {1: "A1.2", 2: "A1.3"}, {1: "ram", 2: "ram"}
sa.jobs = {"A1.2": {"what": "gate"}}
r = SCV.rh(ta, st_of(ALL0 + FOES, 1, veh={1: {}, 2: {}}))
check("A0 owner 21.12.c: ram crews are fit foot too (4 fit), no bypass, no withdraw while they ram", r["fit"] == 4
      and not r["bypass"], r)
SCV.SCV1_RAMFOOT_ON = False   # A1 to A9: the crew rules under the switch
ALL = [GEN] + RID + SPEARS + CREWS + BOW
ta, sa = scene(ALL)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
r = SCV.rh(ta, st_of(ALL + FOES, 1))
check("A1 game test army (2 spears, 2 ram crews by width): only the 2 spears are fit, no bypass", r["on"] and r["fit"] == 2
      and not r["bypass"], r)
check("A2 the log line counts 2 fit foot units (was 4)", any("2 fit foot units" in s for s in ta.logs), ta.logs)
ta, sa = scene(ALL)
sa.veh_crew, sa.veh_kind = {1: "A1.2", 2: "A1.3"}, {1: "ram", 2: "ram"}
r = SCV.rh(ta, st_of(ALL + FOES, 1, veh={1: {}, 2: {}}))
check("A3 crews of live ram vehicles (veh_crew, no width guess) are no fit foot", r["fit"] == 2, r)
ta, sa = scene(ALL)
sa.veh_crew = {1: "A1.2", 2: "A1.3"}
r = SCV.rh(ta, st_of(ALL + FOES, 1, veh={}))
check("A4 vehicles gone: the crews are fit foot again", r["fit"] == 4, r)
ta, sa = scene(ALL)
sa.kinds, sa.no_equip = {"A1.2": "ram", "A1.3": "ladder"}, {"A1.3"}
sa.jobs = {"A1.4": {"what": "gate"}}
r = SCV.rh(ta, st_of(ALL + FOES, 1))
check("A5 a gate job holder is a crew, a unit shown empty (no_equip) is fit again", r["fit"] == 2, r)
# SCV1 fix 21.12.b (owner test 20261221_134418): all foot carried towers or ladders, 0 fit foot, the army withdrew at once
ta, sa = scene(ALL)
sa.kinds = {"A1.2": "tower", "A1.3": "ladder", "A1.4": "unknown", "A1.5": "tower"}
sa.veh_crew, sa.veh_kind = {1: "A1.2", 2: "A1.3"}, {1: "tower", 2: "tower"}
sa.jobs = {"A1.2": {"what": "wall piece"}}
r = SCV.rh(ta, st_of(ALL + FOES, 1, veh={1: {}, 2: {}}))
check("A8 owner test 21.12.b: tower and ladder carriers storm the wall, they are fit foot (4), no bypass, no withdraw",
      r["fit"] == 4 and not r["bypass"], r)
SCV.SCV1_WALLFOOT_ON = False
ta, sa = scene(ALL)
sa.kinds = {"A1.2": "tower", "A1.3": "ladder"}
r = SCV.rh(ta, st_of(ALL + FOES, 1))
check("A9 switch SCV1_WALLFOOT_ON off: the old count (tower and ladder carriers no fit foot)", r["fit"] == 2, r)
SCV.SCV1_WALLFOOT_ON = True
SCV.SCV1_RH_PACK_ON = False
ta, sa = scene(ALL)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
check("A6 switch off: the crews count as before (4 fit)", SCV.rh(ta, st_of(ALL + FOES, 1))["fit"] == 4)
SCV.SCV1_RH_PACK_ON = True
NOFOOT = [GEN] + RID + CREWS + BOW
ta, sa = scene(NOFOOT)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
r = SCV.rh(ta, st_of(NOFOOT + FOES, 1))
check("A7 spears gone, only crews, riders and archers: bypass on", r["on"] and r["bypass"] and r["fit"] == 0, r)


SCV.SCV1_RAMFOOT_ON = True
ta, sa = scene(NOFOOT)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
r = SCV.rh(ta, st_of(NOFOOT + FOES, 1))
check("A10 owner 21.12.c: riders, ram crews and archers: the crews are the foot, no rider-only pack, no withdraw",
      r["fit"] == 2 and not r["bypass"], r)
SCV.SCV1_RAMFOOT_ON = False   # B to D: the rider pack of an army without foot (crews not counted stands for no foot)


# ---------------------------------------------------------------- B. rule 3: the pack decision, gate open
print("--- B. the rider pack, gate open")


def step(ta, sa, units, tick):
    st = st_of(units + FOES, tick)
    gs = []

    def add(g, why):
        gs.append(g)
    free = [u for u in st["units"] if u["side"] == "A"]
    res = CAT.step(sa, st, free, [u for u in st["units"] if u["side"] == "E"], add)
    return res, gs


DECIDE["go"] = True
ta, sa = scene(NOFOOT)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
res, gs = step(ta, sa, NOFOOT, 10)
pack = [g for g in gs if g["name"].startswith("Rider pack")]
check("B1 pack strong enough: no withdraw", res is False and not any(g.get("task") == "withdraw" for g in gs), gs)
check("B2 every rider (not the general) attacks the gate spear E1.6 as one pack",
      sorted(u for g in pack for u in g["units"]) == sorted(u["id"] for u in RID)
      and all(g["target"] == "E1.6" and g["task"] == "attack" for g in pack), pack)
check("B3 one decision: lead is the strongest rider, the other 8 riders are mates, who SCV1 pack",
      DECIDE["last"][1] == "E1.6" and len(DECIDE["last"][2]) == 8 and DECIDE["last"][3] == "SCV1 pack", DECIDE["last"])
n = DECIDE["calls"]
step(ta, sa, NOFOOT, 12)
check("B4 one log line 'SCV1 fix rider pack: ... the pack takes the gate', no new decision within SCV1_RH_PACK_S", sum(
    "SCV1 fix rider pack: " in s and "the pack takes the gate" in s for s in ta.logs) == 1 and DECIDE["calls"] == n, ta.logs)
FOES_SAVE = FOES[:]
FOES[:] = [un("E1.20", 50, 20, 100, role="spear_inf"), FOES[2]]
res, gs = step(ta, sa, NOFOOT, 25)
check("B5 an enemy only at the riders' spot outside (is_open's near, 94 m from the gate) is in the pack's gate area",
      any(g.get("target") == "E1.20" for g in gs), gs)
FOES[:] = FOES_SAVE
FOES_SAVE = FOES[:]
FOES[:] = [FOES[2]]
res, gs = step(ta, sa, NOFOOT, 30)
check("B6 gate area clear: no pack orders (is_open lets the riders in, gate secured as before)", res is False and not gs, gs)
FOES[:] = FOES_SAVE

# ---------------------------------------------------------------- C. too weak: withdraw (SG1 city.11 path)
print("--- C. the pack too weak")
DECIDE["go"] = False
ta, sa = scene(NOFOOT)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
res, gs = step(ta, sa, NOFOOT, 10)
res2, _ = step(ta, sa, NOFOOT, 15)
check("C1 first 'no' and within SCV1_RH_PACK_S: no withdraw yet, no pack orders", res is False and not gs and res2 is False, gs)
GU["ok"] = False
res, gs = step(ta, sa, NOFOOT, 20)
check("C2 second 'no' but GU2 (first contact + 120 s) not passed: no withdraw", res is False and not gs, gs)
GU["ok"] = True
res, gs = step(ta, sa, NOFOOT, 21)
check("C3 second 'no' after SCV1_RH_PACK_S: the army withdraws (every unit, SG1 path)", res is True and len(gs) == len(
    NOFOOT) and all(g["task"] == "withdraw" for g in gs), gs)
check("C4 the reason is logged once with 'SCV1 rider pack'", sum("the army withdraws (SCV1 rider pack)" in s
                                                                  for s in ta.logs) == 1, ta.logs)
res, gs = step(ta, sa, NOFOOT, 22)
check("C5 the withdraw is sticky", res is True)
ta, sa = scene(NOFOOT)
ta.caps = set()
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
step(ta, sa, NOFOOT, 10)
res, gs = step(ta, sa, NOFOOT, 21)
check("C6 no withdraw cap: the army waits as before (logged)", res is False and any("would withdraw" in s for s in ta.logs))

# ---------------------------------------------------------------- D. no pack question
print("--- D. no pack question")
DECIDE["go"], n = False, DECIDE["calls"]
ta, sa = scene(ALL)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
step(ta, sa, ALL, 10)
res, gs = step(ta, sa, ALL, 30)
check("D1 fit spears alive: no pack decision, no withdraw (the foot takes the gate)", res is False and DECIDE["calls"] == n)
ta, sa = scene(NOFOOT)
sa.jobs = {"A1.2": {"what": "gate"}}
step(ta, sa, NOFOOT, 10)
res, gs = step(ta, sa, NOFOOT, 30)
check("D2 a ram still works at the gate: no pack decision", res is False and DECIDE["calls"] == n)
ta, sa = scene(NOFOOT, opened=False)
sa.kinds = {"A1.2": "ram", "A1.3": "ram"}
DECIDE["go"] = True
res, gs = step(ta, sa, NOFOOT, 10)
check("D3 gate closed, pack strong enough: no attack orders, the old burn path (rh_burn) takes the gate",
      res is False and not gs and any("burns it" in s for s in ta.logs), ta.logs)
SCV.SCV1_RH_PACK_ON = False
DECIDE["go"], n = False, DECIDE["calls"]
ta, sa = scene(NOFOOT)
step(ta, sa, NOFOOT, 10)
res, gs = step(ta, sa, NOFOOT, 30)
check("D4 switch off: no pack decision, no withdraw", res is False and DECIDE["calls"] == n)
SCV.SCV1_RH_PACK_ON = True
check("D5 no error line in any run", not any("error" in s for s in ta.logs))

SCV.SCV1_RAMFOOT_ON = True
print("RESULT scv1_pack: %s (%d failures)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
