"""test_twai_uf3f.py - UF3f: the UF3 sortie runs together as a field battle in front of the settlement and comes back
together (twai_firesortie.py, owner answers 21.12.). Synthetic unit data, no game files, the same in both repos.
The shelter step and the old per-unit sortie (UF3F_ON off) are in test_twai_uf3.py.
Start: python twai_dev\\tests\\test_twai_uf3f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_enemyview as VI
import twai_fireshelter as FSH
import twai_firesortie as FSO
import twai_stayin as SD
import twai_tactics as T
import twai_village as VIL

fails = []
UNITS = {
    "T_Gen": {"role": "shock_cav", "men": 60, "speed_run": 9.0, "cost": 900},
    "T_Sword": {"role": "melee_inf", "men": 120, "speed_run": 4.5, "cost": 600},
    "T_Best": {"role": "melee_inf", "men": 120, "speed_run": 4.5, "cost": 700, "melee_attack": 40, "melee_defence": 40},
    "T_Spear": {"role": "spear_inf", "men": 120, "speed_run": 4.2, "cost": 500},
    "T_Cav": {"role": "shock_cav", "men": 80, "speed_run": 9.0, "cost": 700},
    "T_Bow": {"role": "missile_inf", "men": 120, "speed_run": 4.0, "cost": 400, "missile": {"range": 150}},
    "T_Long": {"role": "missile_inf", "men": 120, "speed_run": 4.0, "cost": 450, "missile": {"range": 200}},
    "T_HA": {"role": "missile_cav", "men": 80, "speed_run": 10.0, "cost": 600, "missile": {"range": 140}},
    "T_Far": {"role": "missile_inf", "men": 120, "speed_run": 4.0, "cost": 450, "missile": {"range": 420}},
}
DB = T.UnitDB(data=dict(UNITS))
KIND = {"T_Gen": "cav", "T_Cav": "cav", "T_HA": "cav", "T_Bow": "ranged", "T_Long": "ranged", "T_Far": "ranged"}


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, **kw):
    u = {"id": uid, "side": uid[0], "type": typ, "kind": KIND.get(typ, "inf"), "x": float(x), "z": float(z),
         "bearing": 180.0 if uid[0] == "E" else 0.0, "men": UNITS[typ]["men"], "routing": False, "moving": False,
         "visible": True, "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": typ == "T_Spear"}
    u.update(kw)
    return u


def mkst(units, tick):
    us = [dict(u) for u in units]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": set()}


def tac(battle, hit=()):
    td = T.Tactician(DB, log=None)
    td.logs = []
    td.log = td.logs.append
    td.battle = battle
    td.plan = {"intent": "x", "posture": "defend"}
    td.anchor, td.face, td.phase, td.phase_since = (0.0, 50.0), (0.0, 400.0), "hold", 0
    td.losses = lambda uid, now, span=10: 5 if uid in hit else 0
    return td


def run(td, units, t0, t1):
    out = None
    for k in range(t0, t1):
        st = mkst(units, k)
        VI.update(td, st)
        out = [{"name": "hold %s" % u["id"], "units": [u["id"]], "task": "halt"} for u in td.own(st)]
        FSH.apply(td, st, out)
    return out


def of(groups, uid):
    return next((g for g in groups if uid in g["units"]), None) or {}


def name(groups, uid):
    return of(groups, uid).get("name", "")


def moved(units, **pos):
    """units with new positions: A1_2=(x, z)."""
    p = {k.replace("_", "."): v for k, v in pos.items()}
    return [dict(u, x=float(p[u["id"]][0]), z=float(p[u["id"]][1])) if u["id"] in p else u for u in units]


class Box:   # a small walled place: inside = a square of +-half m round the plaza (0, 60)
    walled = inside = True

    def __init__(self, half):
        self.half, self.plaza, self.ring_r, self.gaps = half, (0.0, 60.0), half, [{"pt": (0.0, 60.0 + half)}]
        self.gates = [{"pos": (0.0, 60.0 + half)}, {"pos": (0.0, 60.0 - half)}]

    def is_inside(self, x, z):
        return abs(x) <= self.half and abs(z - self.plaza[1]) <= self.half

    def wall_dist(self, x, z):
        return max(abs(x), abs(z - self.plaza[1])) - self.half if not self.is_inside(x, z) else 100.0


# his 200 m bows at z 245 reach the whole box of 30: no shelter spot anywhere
FORT = [un("A1.1", "T_Gen", 0, 40), un("A1.2", "T_Sword", -25, 88), un("A1.3", "T_Sword", 25, 88),
        un("A1.5", "T_Cav", 0, 70), un("A1.4", "T_Bow", 0, 85, ammo=0), un("E1.1", "T_Long", 0, 245)]
HIT = ("A1.2", "A1.3")


def fort(units, t1=6, hit=HIT):
    td = tac({"kind": "field", "ai": "defender", "fort": "defender"}, hit)
    td._fort1 = {"fort": "defender", "model": Box(30.0), "f2mode": "in"}
    return td, run(td, units, 1, t1)


# 1-3 the decision
far = [un("A1.%d" % k, "T_Sword", 1000 + 40 * k, 60) for k in range(6, 11)]   # out of reach: 3 of 8 = 37 % exposed ...
td, g = fort(FORT + far)
ok_go = td._uf3["field"] is not None
td, g = fort(FORT + far + [un("A1.%d" % k, "T_Sword", 1000 + 40 * k, 60) for k in range(11, 14)])   # ... 3 of 11 = 27 %
check("1 below a third of the melee units without a spot: they hold, no lone sortie; from a third: the force goes",
      ok_go and td._uf3["field"] is None and not any(x["name"].startswith("UF3") for x in g)
      and any("no lone sortie" in x for x in td.logs), (ok_go, td.logs[-3:]))
td, g = fort(FORT + [un("E1.3", "T_Sword", 0, 120)])
check("2 no start while his foot assaults the gap", td._uf3["field"] is None, td.logs[-3:])
td = tac({"kind": "field", "ai": "defender", "fort": "defender"}, HIT)
td._fort1, td.hopeless = {"fort": "defender", "model": Box(30.0), "f2mode": "in"}, True
run(td, FORT, 1, 6)
lost = td._uf3["field"] is None
td = tac({"kind": "siege", "ai": "defender"}, HIT)
td.city, td.withdrawn = Box(30.0), {"A1.5"}
run(td, FORT, 1, 6)
f = td._uf3["field"]
check("3 no sortie on a lost battle; one withdrawn unit does not stop the others and never joins",
      lost and f is not None and "A1.5" not in f["units"] and {"A1.2", "A1.3"} <= set(f["units"]), (lost, f))

# 4-8 field path (fort): the existing field step takes over
td, g = fort(FORT)
f = td._uf3["field"]
check("4 fort: FORT2 goes 'out', the anchor stands in front of the palisade towards his shooters, posture attack, "
      "phase form", td._fort1["f2mode"] == "out" and td.anchor == (0.0, 150.0) and td.face == (0.0, 245.0)
      and td.posture() == "attack" and td.phase == "form", (td._fort1["f2mode"], td.anchor, td.face, td.phase))
check("5 no UF3 order for the force: the field step's own groups stay",
      not any(name(g, x).startswith("UF3") for x in ("A1.2", "A1.3", "A1.5")), [x["name"] for x in g])
td.anchor, td.phase = (0.0, 180.0), "advance"   # the field step advanced
run(td, FORT, 6, 7)
td.plan = {"intent": "review", "posture": "defend"}
td.anchor, td.face, td.phase = (5.0, 60.0), (5.0, 300.0), "form"   # what set_plan does with a new plan inside
run(td, FORT, 7, 8)
check("6 a new defend plan meanwhile: the attack goes on from the reached line",
      td.posture() == "attack" and td.anchor == (0.0, 180.0) and td.phase == "advance", (td.anchor, td.phase))
g = run(td, [u if u["id"] != "E1.1" else dict(u, ammo=0) for u in FORT], 8, 9)
check("7 his shooters dry: back together: FORT2 mode, anchor, face and posture of the plan again",
      td._uf3["field"] is None and td._fort1["f2mode"] == "in" and td.anchor == (5.0, 60.0)
      and td.face == (5.0, 300.0) and td.posture() == "defend", (td.anchor, td.posture(), td.logs[-2:]))
run(td, FORT, 9, 9 + 20)
no = td._uf3["field"] is None
run(td, FORT, 29, 45)
check("8 a new sortie only UF3F_AGAIN_S after the return", no and td._uf3["field"] is not None, td.logs[-3:])

# 9-10 return on an assault, not on the field fight
td, g = fort(FORT)
OUT = moved(FORT, A1_2=(-25, 130), A1_3=(25, 130), A1_5=(60, 130))
run(td, OUT + [un("E1.3", "T_Sword", 25, 138)], 6, 8)
fight = td._uf3["field"] is not None   # E1.3 stands 48 m from the gap and fights A1.3
run(td, OUT + [un("E1.3", "T_Sword", 25, 118)], 8, 9)
fight = fight and td._uf3["field"] is not None   # 40 m from the gap, still in melee with A1.3
check("9 his foot in melee with the force outside is no assault", fight, td.logs[-2:])
run(td, OUT + [un("E1.4", "T_Sword", 0, 100)], 9, 10)
check("10 his foot past the force at the gap: the whole force comes back", td._uf3["field"] is None
      and td._fort1["f2mode"] == "in" and any("comes back together" in x for x in td.logs), td.logs[-2:])

# 11 shooters: a target from the post: stay; none: they follow the field line
shoot = [u for u in FORT if u["id"] != "A1.4"] + [un("A1.4", "T_Bow", 0, 75), un("A1.6", "T_Bow", -20, 45, ammo=0),
                                                  un("E1.7", "T_Spear", 0, 215)]
td, g = fort(shoot)
p4 = of(run(td, shoot, 6, 7), "A1.4")
g2 = run(td, [u for u in shoot if u["id"] != "E1.7"], 7, 8)
check("11 own bows with a target from their post stay and shoot; without one they follow the field line",
      p4.get("name") == "UF3 post A1.4" and p4.get("target") == "E1.7" and not name(g2, "A1.4").startswith("UF3"),
      (p4, name(g2, "A1.4"), td.logs[-3:]))

# 12 village: VIL1's field mode and back
MG = FSH.sys.modules.get("twai_mapgate") or __import__("twai_mapgate")
REAL, BOX = MG.confirmed_model, Box(30.0)
MG.confirmed_model = lambda tac, who="?", st=None: BOX
td = tac({"kind": "settlement", "battle_type": "settlement_unfortified", "ai": "defender"}, HIT)
VIL.state(td)["mode"] = "hold"
run(td, FORT, 1, 6)
m1 = (VIL.state(td)["mode"], td.anchor)
run(td, [dict(u, routing=u["id"] == "E1.1") for u in FORT], 6, 7)
check("12 village: VIL1 fights in the open while the force is out, holds again after", m1 == ("field", (0.0, 150.0))
      and VIL.state(td)["mode"] == "hold" and td.anchor == (0.0, 50.0), (m1, VIL.state(td)["mode"], td.anchor))
MG.confirmed_model = REAL


# 13-19 city path with UF3FW_ON off: lines in front of the gate, then the attack together (on: test_twai_uf3fw.py)
FSO.UF3FW_ON = False
def city(units, t1=6):
    td = tac({"kind": "siege", "ai": "defender"}, HIT)
    td.city = Box(30.0)
    return td, run(td, units, 1, t1)


CITY = [un("A1.1", "T_Gen", 0, 40), un("A1.2", "T_Sword", -25, 88), un("A1.3", "T_Best", 25, 88),
        un("A1.6", "T_Best", 0, 80), un("A1.5", "T_Cav", 0, 70), un("A1.7", "T_HA", 10, 70, ammo=20),
        un("A1.4", "T_Bow", 0, 75), un("E1.1", "T_Long", 0, 245), un("E1.2", "T_Long", 20, 245)]
td, g = city(CITY)
l1, l2, w1, w2 = of(g, "A1.3"), of(g, "A1.2"), of(g, "A1.5"), of(g, "A1.7")
check("13 city: line 1 (the best foot) forms as one line 60 m in front of the gate, facing him",
      l1.get("name") == "UF3 sortie line 1" and l1["units"] == ["A1.3", "A1.6"] and l1["shape"] == "line"
      and l1["to"] == [0.0, 150.0] and l1["face"][1] > 150, l1)
check("14 city: line 2 behind, the riders (missile riders too) on both wings, anchor and plan untouched",
      l2.get("name") == "UF3 sortie line 2" and abs(l2["to"][1] - 100.0) < 2 and w1["to"][0] * w2["to"][0] < 0
      and min(abs(w1["to"][0]), abs(w2["to"][0])) >= 60 and td.anchor == (0.0, 50.0) and td.posture() == "defend",
      (l2, w1, w2))
check("15 city: the general and the bows on the wall get no sortie order",
      not name(g, "A1.1").startswith("UF3 sortie") and not name(g, "A1.4").startswith("UF3"),
      (name(g, "A1.1"), name(g, "A1.4")))
fence = SD.fence
td.outside_sure, td.elevated = (lambda x, z: z > 90.0), (lambda u: False)
fg = fence(td, mkst(moved(CITY, A1_3=(-20, 150), A1_6=(20, 150)), 6), [dict(x, units=list(x["units"])) for x in g])
check("16 SD1 leaves the whole force outside", name(fg, "A1.3") == "UF3 sortie line 1", [x["name"] for x in fg])
half = run(td, moved(CITY, A1_3=(-20, 150)), 6, 7)
full = run(td, moved(CITY, A1_3=(-20, 150), A1_6=(20, 150)), 7, 8)
tg = {x: of(full, x).get("target") for x in ("A1.2", "A1.3", "A1.5", "A1.6", "A1.7")}
check("17 city: line 1 half formed: nobody attacks; formed: all attack his shooters together",
      not any(x["task"] == "attack" for x in half) and all(v in ("E1.1", "E1.2") for v in tg.values())
      and FSH.open_target(td, {"id": tg["A1.3"]}), (tg, [x["name"] for x in half]))
back = run(td, [dict(u, routing=u["side"] == "E") for u in CITY], 8, 9)
check("18 city: his shooters fled: the whole force is released at once",
      not any(x["name"].startswith("UF3") for x in back) and not FSO.holds(td, "A1.3"), [x["name"] for x in back])
td, g = city(CITY)
g = run(td, CITY, 6, 8 + FSO.UF3F_FORM_S)
check("19 city: the line is not reached: the force attacks after UF3F_FORM_S",
      of(g, "A1.3").get("task") == "attack", of(g, "A1.3"))

FSO.UF3FW_ON = True

# 20 full Tactician.step, siege defence without a map: his 420 m bows reach every spot round the plaza
NOMAP = [un("A1.1", "T_Gen", 0, -20), un("A1.2", "T_Sword", -40, 20), un("A1.3", "T_Sword", 40, 20),
         un("A1.6", "T_Spear", 0, 20), un("A1.5", "T_Cav", 60, 0), un("A1.4", "T_Bow", 0, 25), un("E1.1", "T_Far", 0, 330),
         un("E1.2", "T_Far", 60, 330)]
td = tac({"kind": "siege", "ai": "defender"}, HIT)
td.plan = None
for k in range(1, 12):
    td.step(mkst(NOMAP, k), {})
    if k == 1:
        td.plan["posture"] = "defend"
gr = td.last_groups
f = td._uf3["field"]
check("20 Tactician.step: the field step forms the line outside, no UF3 order for the force",
      f is not None and td.posture() == "attack" and td.anchor[1] > 150
      and any(x.get("to") and x["to"][1] > 120 and {"A1.2", "A1.3", "A1.6"} & set(x["units"]) for x in gr)
      and not name(gr, "A1.2").startswith("UF3"), (f, td.anchor, td.phase, gr, td.logs[-6:]))
for k in range(12, 85):
    td.step(mkst(NOMAP, k), {})
check("21 Tactician.step: the line advances after the form phase", td.phase in ("advance", "engage")
      and td._uf3["field"] is not None, (td.phase, td.anchor))
gone = [dict(u, routing=u["side"] == "E" and u["id"] == "E1.1", ammo=0 if u["id"] == "E1.2" else u["ammo"]) for u in NOMAP]
td.step(mkst(gone, 85), {})
check("22 Tactician.step: his shooters fled or dry: defend again round the old anchor", td.posture() == "defend"
      and td.anchor[1] < 150 and td._uf3["field"] is None, (td.posture(), td.anchor, td.phase))

print("RESULT %d fails" % len(fails))
raise SystemExit(len(fails))
