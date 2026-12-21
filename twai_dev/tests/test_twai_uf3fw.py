"""test_twai_uf3fw.py - UF3FW: in a walled city with a map the UF3f force outside plays the real field step, the units
inside keep the siege defence (twai_firesortie.siege_out, owner answer 2 of 21.12.). Part A: synthetic city and units,
Tactician.step with a stand-in for siege_finish (the same in both repos). Part B: the real map of Brundisium through
Tactician.step, siege_finish and the executor; skipped without map data. Losses are stubbed.
Start: python twai_dev\\tests\\test_twai_uf3fw.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_engineposture as PS
import twai_fireshelter as FSH
import twai_firesortie as FSO
import twai_gamespeed as SPD
import twai_paths as P
import twai_tactics as T
import twai_tripwire as TRIP

fails = []
UNITS = {
    "T_Gen": {"role": "shock_cav", "men": 60, "speed_run": 9.0, "cost": 900},
    "T_Sword": {"role": "melee_inf", "men": 120, "speed_run": 4.5, "cost": 600},
    "T_Cav": {"role": "shock_cav", "men": 80, "speed_run": 9.0, "cost": 700},
    "T_Bow": {"role": "missile_inf", "men": 120, "speed_run": 4.0, "cost": 400, "missile": {"range": 100}},
    "T_Long": {"role": "missile_inf", "men": 120, "speed_run": 4.0, "cost": 450, "missile": {"range": 300}},
}
KIND = {"T_Gen": "cav", "T_Cav": "cav", "T_Bow": "ranged", "T_Long": "ranged"}
HIT = ("A1.2", "A1.3", "A1.6")
FORCE = {"A1.2", "A1.3", "A1.5", "A1.6"}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=None, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": KIND.get(typ, "inf"), "x": float(x), "z": float(z),
         "bearing": 180.0 if uid[0] == "E" else 0.0, "men": men or UNITS[typ]["men"], "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def mkst(units, tick):
    us = [dict(u) for u in units]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": {"withdraw"}}


class Box:   # a walled city stub: inside = a square of +-half m round the plaza (0, 60), gate North (0, 90)
    walled = inside = True
    tile, half, plaza, ring_r = "box", 30.0, (0.0, 60.0), 30.0
    gates = [{"name": "North gate", "pos": (0.0, 90.0), "outside": (0.0, 120.0)}]

    def is_inside(self, x, z):
        return abs(x) <= 30.0 and abs(z - 60.0) <= 30.0

    def wall_dist(self, x, z):
        return 100.0 if self.is_inside(x, z) else max(abs(x), abs(z - 60.0)) - 30.0


def tac():
    td = T.Tactician(T.UnitDB(data=dict(UNITS)), log=None)
    td.logs, td.seen = [], []
    td.log = td.logs.append
    td.battle, td.city = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}, Box()
    td.outside_sure = lambda x, z: not td.city.is_inside(x, z)
    td.plan = {"intent": "siege", "posture": "defend"}
    td.anchor, td.face, td.siege_on = (0.0, 60.0), (0.0, 400.0), True
    td.losses = lambda uid, now, span=10: 5 if uid in HIT else 0

    def siege_finish(st, foes, groups, used):   # stand-in: one hold per unit it sees, then the UF3 hook
        td.seen = sorted(u["id"] for u in td.own(st))
        gs = groups + [{"name": "hold %s" % x, "units": [x], "task": "halt"} for x in td.seen if x not in used]
        st["mcav1"] = {"A1.1"}
        FSH.apply(td, st, gs, foes)
        td.last_groups = gs
        sig = json.dumps(gs, sort_keys=True, default=str)
        same, td.last_groups_sig = sig == td.last_groups_sig, sig
        return (None if same else {"intent": "siege", "groups": gs}), ["a:A1.4,siege"]
    td.siege_finish, td.check_city = siege_finish, lambda st: None
    return td


BASE = [un("A1.1", "T_Gen", 0, 40), un("A1.2", "T_Sword", -20, 85), un("A1.3", "T_Sword", 20, 85),
        un("A1.6", "T_Sword", 0, 80), un("A1.5", "T_Cav", 0, 70), un("A1.4", "T_Bow", 0, 88),
        un("E1.1", "T_Long", 0, 330), un("E1.2", "T_Long", 40, 330)]


def at(units, **pos):
    p = {k.replace("_", "."): v for k, v in pos.items()}
    return [dict(u, x=float(p[u["id"]][0]), z=float(p[u["id"]][1])) if u["id"] in p else u for u in units]


OUT = at(BASE, A1_2=(-40, 170), A1_3=(40, 170), A1_6=(0, 120), A1_5=(-100, 140))


def run(td, units, t0, t1, status=None):
    r = None
    for k in range(t0, t1):
        td.st = mkst(units, k)
        r = td.step(td.st, status or {})
    return r


def grp(td, uid):
    gs = [g for g in td.last_groups if uid in g["units"]]
    return gs[0] if len(gs) == 1 else {"n": len(gs)}


def fld(td):
    return (td.__dict__.get("_uf3") or {}).get("field")


# ---------------------------------------------------------------- part A
td = tac()
plan, abil = run(td, BASE, 1, 8)
f = fld(td)
check("1 the siege defence only sees the units inside: the general and the bows", f is not None
      and set(f["units"]) == FORCE and td.seen == ["A1.1", "A1.4"], (td.seen, f and f["units"], td.logs[-4:]))
w = grp(td, "A1.2")
check("2 a unit still inside walks alone through the gate: waypoints over the gate to its outside point",
      w.get("name") == "UF3 way out A1.2" and w["units"] == ["A1.2"] and [0.0, 90.0] in w["waypoints"]
      and w["to"] == [0.0, 120.0], w)
sub = f["tac"]
run(td, BASE, 8, 80)
check("3 the form phase waits for the units in the gate (UF3FW_GATE_S)", sub.phase == "form", sub.phase)
check("4 is_field (UF1, UF4 ...) only for the force: its tactician plays a field battle, the city stays a siege",
      PS.is_field(sub) and not PS.is_field(td) and sub.battle["ai"] == "attacker" and td.battle["kind"] == "siege")
run(td, OUT, 80, 82)
gs = {x: grp(td, x) for x in FORCE}
check("5 outside the field step leads every unit of the force: line 1 in front of the gate, a hammer, no way out",
      any(g.get("name", "").startswith("Line 1") for g in gs.values())
      and any("ammer" in g.get("name", "") for g in gs.values())
      and all(g.get("name") and not g["name"].startswith("UF3") for g in gs.values()), gs)
check("6 every own unit has exactly one group, the plan of the siege defence stays as it was",
      all(grp(td, u["id"]).get("name") for u in BASE if u["id"][0] == "A") and td.anchor == (0.0, 60.0)
      and td.posture() == "defend", [(g["name"], g["units"]) for g in td.last_groups])
run(td, OUT, 82, 160)
check("7 the field step advances to the attack", sub.phase in ("advance", "engage"), sub.phase)
sub.plan["posture"] = "defend"
run(td, OUT, 160, 161)
check("8 the force stays on attack", sub.posture() == "attack")
check("9 the module memories belong to the main tactician again after the step",
      TRIP._BOUND[0] is td and SPD._LAST is td.__dict__.get("_spd1"))
keep = {"mcav1": {"A1.1"}, "x": {"A1.4": 1}}
FSO._marks(keep, {"tick": 5, "mcav1": {"A1.5", "A1.4"}, "x": {"A1.2": 2, "A1.4": 3}, "e": {"E1.1"}, "flag": True}, {"A1.1", "A1.4"})
check("10 marks for the executor: the force's and his units, none of the units inside, no army-wide flag",
      keep == {"mcav1": {"A1.1", "A1.5"}, "x": {"A1.4": 1, "A1.2": 2}, "e": {"E1.1"}}, keep)
g = FSO._before_wall(td, f, {"to": [10.0, 60.0], "waypoints": [[10.0, 200.0]], "positions": [{"unit": "A1.2", "x": 5, "z": 70}]})
check("11 a field goal inside the walls is moved in front of the gate, one outside stays",
      g["to"] == [10.0, 120.0] and g["waypoints"] == [[10.0, 200.0]] and g["positions"][0]["z"] == 120.0, g)
still = tac()
run(still, BASE, 1, 9)
a = run(still, BASE, 9, 10)[0]
still.last_groups_sig = None
b = run(still, BASE, 10, 11)[0]
check("12 unchanged orders give no new plan; forced (the commander) the whole plan goes out", a is None and b is not None
      and {x for q in b["groups"] for x in q["units"]} == {u["id"] for u in BASE if u["id"][0] == "A"}, (a, b))

# return
td = tac()
run(td, BASE, 1, 8)
run(td, OUT + [un("E1.4", "T_Sword", 40, 75)], 8, 9)
ended = fld(td) is None
run(td, OUT, 9, 10)
check("13 his foot assaults the gate: everybody comes back together, the siege defence has all units again",
      ended and set(td.seen) >= FORCE and any("assaults" in x for x in td.logs), (td.seen, td.logs[-3:]))


def lossy(men, hopeless):
    td = tac()
    run(td, BASE, 1, 8)
    calls = []
    real = T.Tactician.hopeless_groups

    def judge(self, st, foes, used):
        calls.append(1)
        self.hopeless = hopeless
        return []
    T.Tactician.hopeless_groups = judge
    run(td, [dict(u, men=men) if u["id"] in FORCE else u for u in OUT], 8, 10)
    T.Tactician.hopeless_groups = real
    return td, calls


td, c = lossy(100, True)
td2, c2 = lossy(50, False)
td3, c3 = lossy(50, True)
check("14 a lost fight (SN5b's loss bar and the field step's hopeless rule) brings the force back; before it fights on",
      fld(td) is not None and not c and fld(td2) is not None and c2 and fld(td3) is None
      and any("the fight outside is lost" in x for x in td3.logs), (len(c), len(c2), td3.logs[-2:]))
td = tac()
run(td, BASE, 1, 8)
fld(td)["tac"].withdrawn.add("A1.3")
run(td, OUT, 8, 10)
check("15 a unit the field rules would send off the map goes back in instead, the others fight on",
      "A1.3" in td.seen and "A1.3" not in fld(td)["units"] and not any(g["task"] == "withdraw" for g in td.last_groups)
      and not td.withdrawn, (td.seen, fld(td)["units"]))
td = tac()
run(td, BASE, 1, 8)
fld(td)["tac"].step = lambda st, ex=None: 1 / 0
run(td, OUT, 8, 10)
check("16 an error in the field step: the force comes back, the siege defence goes on",
      fld(td) is None and set(td.seen) >= FORCE and any("error in the field step" in x for x in td.logs), td.logs[-3:])
td = tac()
run(td, BASE, 1, 8)
fld(td)["units"].append("A1.4")
td.directive_groups = lambda st, foes, used: used.add("A1.5") or [{"name": "Claude", "units": ["A1.5"], "task": "halt"}]
run(td, OUT, 8, 9)
check("17 a unit with a directive of Claude's stays with the siege step", "A1.5" in td.seen
      and grp(td, "A1.5").get("name") == "Claude", (td.seen, grp(td, "A1.5")))
FSO.UF3FW_ON = False
td = tac()
run(td, BASE, 1, 8)
FSO.UF3FW_ON = True
check("18 switch off: UF3f's own lines, the siege defence sees everybody", set(td.seen) >= FORCE
      and grp(td, "A1.2").get("name", "").startswith("UF3 sortie"), (td.seen, grp(td, "A1.2")))

# ---------------------------------------------------------------- part B: the real siege path
KARTEN, JS = P.data_path(P.game_dir(), "twai_karten"), P.data_path(P.game_dir(), "twai_units.json")
if not (os.path.exists(JS) and os.path.isdir(KARTEN)):
    print("SKIP  part B (no twai_units.json or no map data)")
else:
    import twai_exec as E
    import twai_stadt as S
    city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    DB = T.UnitDB(JS)
    ROY, CAV, HOP, SWO, BOW = ("Gre_Royal_Cav", "Rom_Equites", "GAR_Gre_Garrisoned_Hoplites", "MERC_Ita_Mercenary_Swordsmen",
                               "GAR_Gre_Local_Archers")
    UNITS.update({k: {"men": 150} for k in (ROY, CAV, HOP, SWO, BOW)})
    KIND.update({ROY: "cav", CAV: "cav"})
    U = [un("A1.1", ROY, 139, 36, 39), un("A1.2", CAV, 139, 60), un("A1.3", CAV, 120, 60), un("A1.4", HOP, 100, 40),
         un("A1.5", SWO, 130, 20), un("A1.7", SWO, 140, 20), un("A1.9", BOW, 110, 235, ammo=20),
         un("E1.7", BOW, 101, 400, ammo=20), un("E1.8", BOW, 130, 400, ammo=20)]
    GF, spot, reach = FSH.GF, FSH._spot, FSH.GF._reach
    FSH._spot = lambda *a: None   # no shelter anywhere
    GF._reach = lambda tac, e: 420.0 if e["id"][0] == "E" else 100.0
    td = T.Tactician(DB, log=None)
    td.logs = []
    td.log = td.logs.append
    td.battle, td.city, td.city_ok, td.place_fn = {"kind": "siege", "ai": "defender", "text": "x"}, city, True, city.place_of
    td.losses = lambda uid, now, span=10: 5 if uid in ("A1.4", "A1.5", "A1.7") else 0
    ex = E.Executor()
    warns, orders, one = [], {}, True
    for k in range(51, 60):
        st = mkst(U, k)
        plan, _ab = td.step(st, ex.status)
        if plan:
            warns += ex.set_plan(plan, st) or []
        orders = ex.step(st)
    w = grp(td, "A1.5")
    check("19 real city, real siege step: the force walks through the North gate, the bows and the general stay under it",
          w.get("name") == "UF3 way out A1.5" and [106, 248] in [list(p) for p in w["waypoints"]]
          and not grp(td, "A1.9")["name"].startswith("UF3") and not grp(td, "A1.1")["name"].startswith("UF3"),
          [(g["name"], g["units"]) for g in td.last_groups])
    check("20 the executor takes the plan and sends every unit of the force", not warns
          and all(x in ex.status for x in ("A1.2", "A1.4", "A1.5", "A1.7")), (warns, ex.status))
    out = {"A1.2": (170, 330), "A1.3": (30, 330), "A1.4": (90, 330), "A1.5": (60, 330), "A1.7": (125, 330)}
    V = [dict(u, x=float(out[u["id"]][0]), z=float(out[u["id"]][1])) if u["id"] in out else u for u in U]
    names = set()
    for k in range(60, 150):
        st = mkst(V, k)
        plan, _ab = td.step(st, ex.status)
        if plan:
            warns += ex.set_plan(plan, st) or []
        ex.step(st)
        ids = sorted(x for g in td.last_groups for x in g["units"])
        one = one and ids == sorted(u["id"] for u in V if u["id"][0] == "A")
        names |= {g["name"].split(" A1")[0] for g in td.last_groups if set(g["units"]) & set(out)}
    check("21 outside: the field step's line and rider hunts run on his shooters, nothing is pulled back "
          "in, every own unit is in exactly one group on every tick",
          any(n.startswith("Line 1") for n in names) and "Hunt" in names and not warns and one
          and not any(n.startswith(("SD1", "Back in")) for n in names), (sorted(names), warns[:2]))
    for k in range(150, 153):
        td.step(mkst([dict(u, ammo=0) if u["id"][0] == "E" else u for u in V], k), {})
    check("22 his shooters dry: the siege defence calls the whole force back in", fld(td) is None
          and all(city.is_inside(*grp(td, x)["to"]) for x in out if grp(td, x).get("to"))
          and all(grp(td, x).get("name") for x in out), [(g["name"], g["units"], g.get("to")) for g in td.last_groups])
    FSH._spot, GF._reach = spot, reach

print("RESULT %d fails" % len(fails))
raise SystemExit(len(fails))
