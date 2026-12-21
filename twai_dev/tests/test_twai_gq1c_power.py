"""test_twai_gq1c_power.py - GQ1c fix e (owner 21.12.2026): the units inside the city split over the enemies by power
(twai_gatequeue.teams, switch GQP_ON, hold bar GQP_HOLD, beat bar GQP_BEAT, guessed), not two per enemy; too few for
every way: all onto one enemy. Used by wave_orders, twai_siege city_clear and clear_step. Synthetic, no map data.
Start: python twai_dev\\tests\\test_twai_gq1c_power.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_gatequeue as GQ
import twai_siege as SG

HERE = os.path.dirname(os.path.abspath(__file__))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:600]))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- synthetic city: wall z = 0, the city north (z > 0)
class City:
    def __init__(self):
        self.gates = [{"name": "N gate", "pos": (0.0, 0.0), "k": 10, "outside": (0.0, -10.0)},
                      {"name": "W gate", "pos": (-200.0, 0.0), "k": 12, "outside": (-200.0, -10.0)}]
        self.plaza = (0.0, 300.0)
        self.tower_pts = []

    def is_inside(self, x, z):
        return z > 0

    def wall_dist(self, x, z):
        return abs(z)


class DB:
    def get(self, typ):
        return {"speed_walk": 1.5, "speed_run": 3.5}


class Tac:
    def __init__(self):
        self.city, self.db, self.logs, self.hands_off, self.notes = City(), DB(), [], set(), {}

    def log(self, s):
        self.logs.append(s)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]

    def contacts(self, u, units):
        return [x for x in units if math.hypot(x["x"] - u["x"], x["z"] - u["z"]) < 35.0]

    def elevated(self, u):
        return False

    def is_general(self, u):
        return bool(u.get("general"))

    def is_cav_unit(self, u):
        return u.get("kind") == "cav"

    def foe_role(self, e):
        return "melee_inf"

    def inner_spot(self, g, d):
        return (g["pos"][0], g["pos"][1] + d)

    def gate_route(self, g):
        return [tuple(g["pos"]), tuple(self.city.plaza)]


def U(uid, x, z, kind="inf", side="A", men=160):
    return {"id": uid, "side": side, "type": "x", "kind": kind, "x": float(x), "z": float(z), "men": men,
            "routing": False, "width": 24.0, "alt": 10.0, "visible": True}


STAGE = (0.0, -400.0)


def setup(units, health=None, phase="breach"):
    tac = Tac()
    sa = SG.SiegeAttack(tac)
    sa.phase = phase
    sa.sector = {"gate": tac.city.gates[0], "stage": STAGE, "docks": []}
    hp = {10: 0.0, 12: 1.0}
    hp.update(health or {})
    st = {"tick": 100, "units": units, "buildings": {k: {"health": h, "owner": 1.0} for k, h in hp.items()}}
    return tac, sa, st


def tick(st, t):
    st["tick"] = t
    return st


def foes_of(st):
    return [u for u in st["units"] if u["side"] == "E"]


print("--- A. teams(): power per way instead of two per enemy (bars %.1f hold, %.1f beat, guessed)" % (GQ.GQP_HOLD,
                                                                                                    GQ.GQP_BEAT))
tac = Tac()
own4 = [U("A1.%d" % i, i * 10, 50) for i in range(1, 5)]
two = [U("E1.1", 0, 100, side="E"), U("E1.2", 40, 100, side="E")]
tg = GQ.teams(tac, own4, two)
check("A1 four units against two equal enemies: two each (each way beats its enemy)",
      sorted(tg.values()) == ["E1.1", "E1.1", "E1.2", "E1.2"], tg)
big = [U("E1.1", 0, 100, side="E", men=500), U("E1.2", 40, 100, side="E", men=500)]
mem = {}
tg = GQ.teams(tac, own4[:2], big, mem=mem)
check("A2 two units (320) against two enemies of 500: no way can be held, both go onto ONE enemy (log: too few)",
      len(tg) == 2 and len(set(tg.values())) == 1 and mem.get("mode") == "focus"
      and any("too few to hold the ways" in l for l in tac.logs), (tg, mem, tac.logs))
mixed = [U("E1.1", 0, 100, side="E", men=160), U("E1.2", 40, 100, side="E", men=1000)]
tg = GQ.teams(tac, own4[:3], mixed)
check("A3 three units: the weak enemy gets a beating team, the strong one (no hold possible) waits, the third unit joins",
      tg == {"A1.1": "E1.1", "A1.2": "E1.1", "A1.3": "E1.1"}, tg)
far = [U("E1.1", 0, 100, side="E", men=900), U("E1.2", 400, 300, side="E", men=250)]
tg = GQ.teams(tac, own4[:2], far)
check("A4 the first enemy is too strong to hold: they take the one they can beat (E1.2), not the first in order",
      set(tg.values()) == {"E1.2"} and len(tg) == 2, tg)
tg = GQ.teams(tac, own4[:2], [U("E1.1", 0, 100, side="E", men=600), U("E1.2", 500, 500, side="E", men=600)],
              mem={"focus": "E1.2"})
check("A5 all onto one: the kept focus stays while it lives (no flicker)", set(tg.values()) == {"E1.2"}, tg)
tg = GQ.teams(tac, own4, two, old={"A1.4": "E1.1"})
check("A6 a kept target stays first (A1.4 keeps E1.1)", tg.get("A1.4") == "E1.1", tg)
tg = GQ.teams(tac, own4, [two[0]])
tg2 = GQ.teams(tac, own4, [two[0]], rest="near")
check("A7 more units than needed: the rest goes on (old: to the square); with rest 'near' it takes the nearest enemy",
      len(tg) == 2 and len(tg2) == 4, (tg, tg2))
tg = GQ.teams(tac, own4, two, ok=lambda u, e: e["id"] == "E1.2")
check("A8 the filter ok(u, e) holds: only E1.2 may be taken", set(tg.values()) <= {"E1.2"} and tg, tg)
tac.power = lambda u: 3.0 * (u.get("men") or 0) if u["side"] == "A" else (u.get("men") or 0)
tg = GQ.teams(tac, own4, two)
del tac.power
check("A9 the STR1 power (tac.power) counts, not the head count: strong units, one per enemy",
      sorted(tg.values()) == ["E1.1", "E1.2"], tg)

print("--- B. city_clear and clear_step in twai_siege use the teams")
units = [U("A1.%d" % i, i * 10, 30) for i in range(1, 5)] + [U("E1.1", 0, 160, side="E", men=500),
                                                            U("E1.2", 60, 160, side="E", men=500)]
tac, sa, st = setup(units, phase="city")
entry = tac.city.gates[0]
got = []
sa.city_clear(st, foes_of(st), tac.own(st)[:2], entry, lambda g, w: got.append(g))
check("B1 city_clear: two units against two enemies of 500 attack the SAME one (old: one each, 2 per enemy cap)",
      len(got) == 2 and len({g["target"] for g in got}) == 1, [(g["name"], g.get("target")) for g in got])
got = []
sa.city_tg = {}
sa._gqp_city = {}
units2 = [U("A1.%d" % i, i * 10, 30) for i in range(1, 6)] + [U("E1.1", 0, 160, side="E"), U("E1.2", 60, 160, side="E")]
tac, sa, st = setup(units2, phase="city")
sa.city_clear(st, foes_of(st), tac.own(st), entry, lambda g, w: got.append(g))
tgt = [g["target"] for g in got]
check("B2 city_clear: five units, two equal enemies: two per way (beat bar), the fifth goes on to the square",
      sorted(tgt) == ["E1.1", "E1.1", "E1.2", "E1.2"], tgt)
units3 = [U("A1.1", 0, 30), U("A1.2", 10, 30), U("A1.3", 20, 30), U("E1.1", 0, 80, side="E", men=500),
          U("E1.2", 40, 80, side="E", men=500)]
tac, sa, st = setup(units3, phase="city")
used, got = set(), []
sa.clear_step(st, foes_of(st), tac.own(st), used, lambda g, w: got.append(g))
check("B3 clear_step: three units near two strong enemies all go onto one (old: 2 + 1 split)",
      len(got) == 3 and len({g["target"] for g in got}) == 1, [(g["name"], g.get("target")) for g in got])
tac, sa, st = setup([dict(u) for u in units3], phase="city")
sa.clear = {"A1.1": "E1.1", "A1.2": "E1.2", "A1.3": "E1.2"}
got = []
sa.clear_step(st, foes_of(st), tac.own(st), set(), lambda g, w: got.append(g))
check("B5 clear_step: running teams that fell below the hold bar on two enemies join on one", len(got) == 3
      and len({g["target"] for g in got}) == 1, [(g["name"], g.get("target")) for g in got])
GQ.GQP_ON = False
tac, sa, st = setup([dict(u) for u in units3], phase="city")
got = []
sa.clear_step(st, foes_of(st), tac.own(st), set(), lambda g, w: got.append(g))
GQ.GQP_ON = True
check("B4 control, switch GQP_ON off: the old 2 per enemy split (2 + 1)",
      sorted([g["target"] for g in got]).count("E1.1") == 2 or sorted([g["target"] for g in got]).count("E1.2") == 2,
      [(g["name"], g.get("target")) for g in got])

print("--- C. wave_orders: the wave inside fights by power")
units = [U("A1.2", 0, 20), U("A1.4", 10, 25), U("A1.5", -10, 25), U("E1.1", 0, 60, side="E", men=400),
         U("E1.2", 20, 70, side="E", men=400)]
tac, sa, st = setup(units)
w = {"gate": "N gate", "ids": {"A1.2", "A1.4", "A1.5"}, "t0": 90, "go": 95, "done": None, "slot": {}, "in": {},
     "second": False, "crew": set(), "until": 200, "n": 3}
got = []
GQ.wave_orders(sa, st, foes_of(st), w, [tac.city.gates[0]], {}, lambda g, why: got.append(g))
at = [g for g in got if g["task"] == "attack"]
check("C1 three units (480) against two enemies of 400 behind the gate: all three onto one (old: 2 + 1)",
      len(at) == 3 and len({g["target"] for g in at}) == 1, [(g["name"], g.get("target")) for g in got])

print("RESULT gq1c_power: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
