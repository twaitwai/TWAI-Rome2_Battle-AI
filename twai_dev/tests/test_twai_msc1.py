"""test_twai_msc1.py - MSC1 (owner 21.12., game test 20261221_152207): a missile unit that pushes a tower or ladder drops it
(GAL1 drop line), a melee unit takes it over (Z13x reocc, melee only). Start: python twai_dev\\tests\\test_twai_msc1.py"""
import _twaipath  # noqa: F401,E402
import os

import twai_galdrop as GD
import twai_misscrew as MC

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


ROLE = {"A1.5": "infantry", "A1.7": "missile_inf", "A1.8": "missile_inf", "A1.9": "javelin_inf"}


class Tac:
    def __init__(self, drop=True):
        self.logs, self.drop = [], drop

    def own(self, st):
        return st["units"]

    def eff_role(self, u):
        return ROLE.get(u["id"], "infantry")

    def cap(self, k):
        return self.drop and k == "drop"

    def log(self, s):
        self.logs.append(s)


class SA:
    def __init__(self, phase="assault", drop=True):
        self.tac, self.phase = Tac(drop), phase
        self.veh_crew = {1: "A1.6", 2: "A1.7", 3: "A1.8", 4: "A1.5", 5: "A1.3"}
        self.veh_kind = {1: "tower", 2: "tower", 3: "tower", 4: "tower", 5: "gallery"}
        self.kinds = {"A1.7": "tower", "A1.8": "tower", "A1.6": "tower"}
        self.jobs = {"A1.7": {"what": "wall piece", "k": 9}}
        self.no_reocc, self.no_equip, self.veh_free = set(), set(), {}


def st_of(tick=10):
    units = [{"id": i, "kind": "inf", "x": 0, "z": 0} for i in ("A1.3", "A1.5", "A1.6", "A1.7", "A1.8", "A1.9")]
    return {"tick": tick, "units": units, "vehicles": {i: {"x": 0, "z": 0} for i in range(1, 6)}}


sa = SA()
MC.step(sa, st_of())
lines = GD.lines(sa.tac) if False else list(sa.gal1["lines"])
check("1 owner game test: the two crossbow crews get a drop line each, the melee crews none",
      sorted(lines) == ["o=A1.7,drop", "o=A1.8,drop"], lines)
check("2 they leave veh_crew, guess and job, never take a vehicle again", 2 not in sa.veh_crew and 3 not in sa.veh_crew
      and "A1.7" not in sa.jobs and "A1.7" not in sa.kinds and {"A1.7", "A1.8"} <= sa.no_reocc and {"A1.7", "A1.8"} <= sa.no_equip)
check("3 their vehicles are free at once for the take-over", sa.veh_free.get(2) == 0 and sa.veh_free.get(3) == 0, sa.veh_free)
check("4 one log line each", sum("is a missile unit: it drops its tower" in s for s in sa.tac.logs) == 2, sa.tac.logs)
check("5 the melee crews keep their vehicles, a gallery is never touched", sa.veh_crew.get(1) == "A1.6"
      and sa.veh_crew.get(4) == "A1.5" and sa.veh_crew.get(5) == "A1.3")
sa.veh_crew[2] = "A1.7"          # still narrow next to it: crew_at gives it back
sa.gal1["lines"] = []
MC.step(sa, st_of(15))
check("6 no second line before MSC1_RETRY_S", sa.gal1["lines"] == [], sa.gal1["lines"])
sa.veh_crew[2] = "A1.7"
MC.step(sa, st_of(21))
check("7 one retry after MSC1_RETRY_S", sa.gal1["lines"] == ["o=A1.7,drop"], sa.gal1["lines"])
sa.veh_crew[2] = "A1.7"
sa.gal1["lines"] = []
MC.step(sa, st_of(40))
check("8 at most MSC1_TRIES lines", sa.gal1["lines"] == [], sa.gal1["lines"])
sa = SA(drop=False)
MC.step(sa, st_of())
check("9 a bridge without the drop call: nothing", getattr(sa, "gal1", None) is None and sa.veh_crew.get(2) == "A1.7")
sa = SA(phase="city")
MC.step(sa, st_of())
check("10 not in the city phase", getattr(sa, "gal1", None) is None)
MC.MSC1_ON = False
sa = SA()
MC.step(sa, st_of())
check("11 switch off: nothing", getattr(sa, "gal1", None) is None)
MC.MSC1_ON = True
t = Tac()
check("12 melee(): a spear unit yes, crossbows, javelins and riders no",
      MC.melee(t, {"id": "A1.5", "kind": "inf"}) and not MC.melee(t, {"id": "A1.7", "kind": "inf"})
      and not MC.melee(t, {"id": "A1.9", "kind": "inf"}) and not MC.melee(t, {"id": "A1.12", "kind": "cav"}))
check("13 a ranged kind is a missile unit too", MC.missile(t, {"id": "A1.4", "kind": "ranged"}))
src = open(os.path.join(MOD_CODE, "twai_siege.py"), encoding="utf-8").read()
check("14 hooks: the drop before update_vehicles, melee only in the take-over",
      src.find('__import__("twai_misscrew").step(self, st)') < src.find("        self.update_vehicles(st, rest)")
      and src.find('__import__("twai_misscrew").step(self, st)') > 0 and '__import__("twai_misscrew").melee(self.tac, u)' in src)
sa = SA()
sa.tac.own = lambda st: 1 / 0
MC.step(sa, st_of())
check("15 an error: one log line, no exception", any("MSC1: error" in s for s in sa.tac.logs))
print("RESULT msc1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", 15, len(fails)))
raise SystemExit(len(fails))
