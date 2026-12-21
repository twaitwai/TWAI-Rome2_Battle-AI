"""test_twai_xb1.py - XB1 (owner game test 20261221_162317): crossbows count as missiles, no occupy resend at the vehicle,
a late tower holder becomes a carrier, TW1 takes no crew, TS1 holds the carriers in the first ticks.
Start: python twai_dev\\tests\\test_twai_xb1.py"""
import _twaipath  # noqa: F401,E402

import twai_exec as EX
import twai_ramkeep as RK
import twai_towersync as TS
import twai_towerwalk as TW

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit_line(uid, kind, key, ammo, rng):
    return "u=%s,%s,%s,10.0,20.0,90.0,120,false,false,1,false,true,false,%d,%d,40,true,nil,0.0,none" % (
        uid, kind, key, ammo, rng)


txt = "\n".join(["tick=5", unit_line("A1.9", "inf", "mk_hre_t1_landsturms_armbrustschutzen", 3483, 108),
                 unit_line("A1.2", "inf", "mk_hre_t1_burgerwehr_streitaxte", 0, 0),
                 unit_line("A1.3", "inf", "some_unnamed_shooters", 200, 104),
                 unit_line("A1.4", "inf", "some_heavy_foot", 40, 85),
                 unit_line("A1.5", "inf", "x_arbalestiers", 300, 90),
                 unit_line("A1.6", "inf", "x_javelinmen", 60, 85),
                 "v=2,252.0,-462.0", "end"]) + "\n"
st = EX.parse_state(txt)
k = {u["id"]: u["kind"] for u in st["units"]}
check("1 owner test: MK1212 armbrustschutzen (range 108) are missiles, not foot", k["A1.9"] == "ranged", k)
check("2 an axe foot unit stays foot", k["A1.2"] == "inf", k)
check("3 an unnamed foot unit with 104 m range counts as missiles (bar 100 m)", k["A1.3"] == "ranged", k)
check("4 a foot unit with pila or javelins (85 m) and no missile name stays foot (PJ1 throws, then charges)",
      k["A1.4"] == "inf", k)
check("5 arbalest by name is missiles", k["A1.5"] == "ranged", k)
check("6 javelin men by name stay missiles as before", k["A1.6"] == "ranged", k)

# occupy resend
ex = EX.Executor()
ex.order_lines(st, {})
ex.last["A1.3"] = ("occupy", 2, "run")
ex.sent["A1.3"] = 0
u = {"id": "A1.3", "x": 275.0, "z": -461.0, "moving": False}
check("7 owner test: a unit standing 23 m from its vehicle gets no occupy resend (it is boarding)",
      not ex.changed("A1.3", ("occupy", 2, "run"), u, 100))
far = dict(u, x=330.0)
check("8 a unit standing 78 m from its vehicle gets the resend as before",
      ex.changed("A1.3", ("occupy", 2, "run"), far, 100))
check("9 another vehicle number goes out at once", ex.changed("A1.3", ("occupy", 3, "run"), u, 100))
check("10 a moving unit gets no resend", not ex.changed("A1.3", ("occupy", 2, "run"), dict(far, moving=True), 100))


# RM1 adopt without the old crew's job
class Tac:
    def __init__(self):
        self.logs = []

    def log(self, s):
        self.logs.append(s)


class SA:
    def __init__(self):
        self.tac = Tac()
        self.veh_job, self.veh_kind, self.veh_crew = {}, {2: "tower"}, {}
        self.jobs, self.kinds, self.no_equip, self.no_reocc, self.reocc = {}, {}, {"A1.3"}, {"A1.3"}, {}


sa = SA()
RK.late(sa, "A1.3", 2)
ok = RK.adopt_holder(sa, {"tick": 175}, 2, {"id": "A1.3", "x": 252.0, "z": -460.0})
check("11 owner test: A1.3 mounted tower 2 after its 90 s, the old crew (missiles) had no job: it becomes the carrier",
      ok and sa.veh_crew.get(2) == "A1.3" and sa.kinds.get("A1.3") == "tower", (ok, sa.veh_crew, sa.kinds))
check("12 ... it is no longer blocked (no_equip, no_reocc) and gets its target from the normal hand-out (no job here)",
      "A1.3" not in sa.no_equip and "A1.3" not in sa.no_reocc and "A1.3" not in sa.jobs)
sa2 = SA()
check("13 a holder whose take-over did not time out is not adopted here",
      not RK.adopt_holder(sa2, {"tick": 175}, 2, {"id": "A1.3", "x": 252.0, "z": -460.0}))

# TW1 takes no crew or carrier
sa3 = SA()
sa3.veh_crew = {1: "A1.6", 2: "A1.3"}
sa3.jobs = {"A1.6": {"what": "wall piece", "k": 1}}
rest = [{"id": "A1.3", "width": 35.0}, {"id": "A1.4", "width": 7.0}, {"id": "A1.2", "width": 35.0}]
c = TW._carriers(sa3, rest)
check("14 owner test: the crew of tower 2 (A1.3) and a narrow unit (A1.4 carries something) never walk behind a tower",
      "A1.3" in c and "A1.4" in c and "A1.2" not in c and "A1.6" in c, c)


# TS1 first ticks
class Tac2(Tac):
    city = None

    def own(self, st):
        return st["units"]


class SA2:
    def __init__(self):
        self.tac, self.phase, self.open_gates, self.docked = Tac2(), "assault", set(), {}
        self.veh_crew, self.veh_kind, self.veh_job = {}, {}, {}
        self.kinds = {"A1.5": "tower", "A1.6": "tower", "A1.2": "unknown"}
        self.phase_t = 44   # XB1c: the first-tick wait counts from the start of the assault phase
        self.jobs = {x: {"what": "wall piece", "k": 9, "pos": (0.0, 0.0), "since": 1, "start_d": 300.0}
                     for x in ("A1.5", "A1.6", "A1.2")}


s4 = SA2()
TS.step(s4, {"tick": 44, "units": [], "vehicles": {7: {"x": 0.0, "z": 0.0}}})
gs = []
h = TS.hold(s4, s4.jobs["A1.5"], {"id": "A1.5"}, lambda g, why: gs.append(g))
check("15 owner test: in the first tick (crews not known yet) the tower carrier halts, LG1 does not hand it over yet",
      h and gs and gs[0]["task"] == "halt" and gs[0].get("pure"), (h, gs))
check("16 a carrier of unknown equipment is not held by this wait",
      not TS.hold(s4, s4.jobs["A1.2"], {"id": "A1.2"}, lambda g, why: None))
TS.step(s4, {"tick": 44 + TS.TS1_FIRST_S, "units": [], "vehicles": {}})
check("17 after TS1_FIRST_S without a vehicle list the carrier is free (no wait for ever)",
      not TS.hold(s4, s4.jobs["A1.5"], {"id": "A1.5"}, lambda g, why: None))
TS.TS1_ON = False
s5 = SA2()
TS.step(s5, {"tick": 44, "units": [], "vehicles": {}})
check("18 switch TS1_ON off: no hold", not TS.hold(s5, s5.jobs["A1.5"], {"id": "A1.5"}, lambda g, why: None))
TS.TS1_ON = True

# XB1b (session 20261221_170416): crossbow tower pushers, TS1 step before the assault phase
import twai_siege as S


class Tac3:
    def is_general(self, u):
        return False


fake = type("SAx", (), {})()
fake.tac = Tac3()
xb = {"id": "A1.7", "kind": "ranged", "width": 7.0}
check("19 owner test: a crossbow unit 7 m wide counts as a tower pusher again (MSC1 can make it drop the tower)",
      S.SiegeAttack.start_kind(fake, xb, {}, 1.0) == "tower", S.SiegeAttack.start_kind(fake, xb, {}, 1.0))
s6 = SA2()
s6.phase = "approach"
TS.step(s6, {"tick": 44, "units": [], "vehicles": {7: {"x": 0.0, "z": 0.0}}})
s6.phase = "assault"
gs = []
h = TS.hold(s6, s6.jobs["A1.5"], {"id": "A1.5"}, lambda g, why: gs.append(g))
check("20 owner test: TS1.step ran while the phase was still approach: the first-tick wait still holds the carrier",
      h and gs and gs[0]["task"] == "halt", (h, gs))
TS.step(s6, {"tick": 44 + TS.TS1_FIRST_S, "units": [], "vehicles": {}})
check("21 ... and frees it after TS1_FIRST_S", not TS.hold(s6, s6.jobs["A1.5"], {"id": "A1.5"}, lambda g, why: None))
s7 = SA2()
s7.kinds["A1.5"] = "ladder"
TS.step(s7, {"tick": 44, "units": [], "vehicles": {}})
check("22 a ladder on a map without siege vehicles (Rome II ladders): no first-tick wait",
      not TS.hold(s7, s7.jobs["A1.5"], {"id": "A1.5"}, lambda g, why: None))

print("RESULT xb1: %s (%d checks, %d failures)" % ("OK" if not fails else "FAIL", 22, len(fails)))
raise SystemExit(len(fails))
