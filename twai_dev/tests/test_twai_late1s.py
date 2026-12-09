"""test_twai_late1s.py - LATE1s (twai_late.py section 4, rebuild package 21, owner answer A9 and open item 1): late
own units in a siege. Siege attack: a late foot unit joins the nearest assault group (a docked tower or ladder with
room, else the gate queue: GQ1 with a gate open, the staging line before). Siege defence: a late reserve waits at the
main square (victory point). A late general keeps the general rule. Field LATE1 unchanged, no job for ships.
Full Tactician.step on the real city model of greek_port_a (as test_twai_gq1.py and test_twai_sn3a.py).
Start: python twai_dev\\tests\\test_twai_late1s.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import math
import os
import sys

import twai_late as LT
import twai_paths as P
import twai_siege as SG
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json"))
              if os.path.exists(p)), None)
if not os.path.isdir(KARTEN) or not UNITS:
    print("SKIP  (no twai_karten or no twai_units.json)")
    sys.exit(0)
import twai_stadt as S  # noqa: E402

DB = T.UnitDB(UNITS)
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
FOOT, GEN, CAV, ARCH = "Rom_Hastati", "Rom_General", "Rom_Equites", "3c_Aux_Archers"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, width=20.0, alt=2.4, kind=None, general=None):
    if kind is None:
        r = DB.role_of({"type": typ})
        kind = "cav" if T.is_cav(r) or r == "general" else "inf"
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": width, "idle": False, "alt": alt, "bearing": 0.0,
            "general": (uid == "A1.1") if general is None else general}


def sto(units, tick, gate_h=100.0, phase="battle"):
    st = {"tick": tick, "phase": phase, "units": [dict(v) for v in units],
          "buildings": {65: {"health": gate_h, "owner": 1.0}}, "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {v["id"]: v for v in st["units"]}
    return st


def by_unit(groups):
    out = {}
    for g in groups or []:
        for x in g.get("units") or []:
            out.setdefault(x, []).append(g)
    return out


def sig(g):
    return (g.get("name"), g.get("task"), tuple(g.get("to") or ()), g.get("target"))


def glog(logs, word="LATE1s"):
    return [x for x in logs if word in str(x)]


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------- A. siege attack (full Tactician.step)
print("--- A. siege attack on greek_port_a (West gate, docked tower at wall piece 21)")
ARM = [un("A1.1", GEN, -423, 338, 48)] + [un("A1.%d" % i, FOOT, -410 - 3 * i, 278 - 30 * i, 144, 30.0)
                                          for i in range(2, 8)]   # waiting foot 272 to 300 m from the docked piece
FOE = [un("E1.1", GEN, 136, 37, 60), un("E1.2", FOOT, 140, 60)]
WDOCK = SG.walk_point(city, -160.0, 46.0)


def attack(late, on=True, phase="assault", gate_h=100.0, docked=True, follow=None, no_follow=(), pre=None):
    """Start army at ticks 1 (deployment) and 2, then the late units from tick 9 (gate state of gate_h), result tick 10."""
    logs = []
    old = LT.LATE1S_ON
    LT.LATE1S_ON = on
    try:
        t = T.Tactician(DB, log=logs.append)
        t.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
        t.city, t.city_ok, t.place_fn = city, True, city.place_of
        t.step(sto(ARM + FOE, 1, phase="deploy"))
        t.step(sto(ARM + FOE, 2))
        sa = t.siege_attack
        sa.phase, sa.phase_t = phase, 2
        if docked:
            sa.docked = {21: {"pos": (-144.0, 68.0), "to": WDOCK, "since": 2, "by": "A1.5", "sent": 0}}
        sa.follow = dict(follow or {})
        sa.no_follow = set(no_follow)
        if pre:
            pre(sa)
        t.step(sto(ARM + FOE + late, 9, gate_h))
        t.step(sto(ARM + FOE + late, 10, gate_h))
    finally:
        LT.LATE1S_ON = old
    return t, sa, logs, by_unit(t.last_groups)


LATE_W = [un("A2.8", FOOT, -330, -200, 144, 30.0)]     # 299 m from the docked piece, 356 m from the staging point
t1, sa1, l1, g1 = attack(LATE_W)
t0, sa0, l0, g0 = attack(LATE_W, on=False)
check("A1 LATE1's rule: A2.8 came after the battle start (not in the start army), A1.x did not",
      [u["id"] for u in LT.late_units(t1, sto(ARM + FOE + LATE_W, 10))] == ["A2.8"], t1._late1.get("base"))
f = sa1.follow.get("A2.8") or {}
check("A2 docked piece nearer than the gate queue: A2.8 joins the wall group (follow, wall piece 21)",
      f.get("k") == 21 and f.get("late1s") is True and any(g["name"] == "Follow A2.8" for g in g1.get("A2.8", [])),
      (f, [sig(g) for g in g1.get("A2.8", [])]))
check("A3 ... logged once with both distances",
      len([x for x in glog(l1) if "A2.8 arrived late, joins the wall group" in x]) == 1, glog(l1))
check("A4 switch off: today's order (the follow quota goes to three nearer start units, A2.8 to the staging line)",
      "A2.8" not in sa0.follow and any(g["name"].startswith("Stage foot") for g in g0.get("A2.8", []))
      and not glog(l0), ([sig(g) for g in g0.get("A2.8", [])], sorted(sa0.follow), glog(l0)))
diff = [x for x in [u["id"] for u in ARM]
        if [(sig(g)[1], sig(g)[2]) for g in g1.get(x, [])] != [(sig(g)[1], sig(g)[2]) for g in g0.get(x, [])]]
check("A5 the start army keeps today's orders, except the one start unit whose tower place A2.8 took",
      len(diff) == 1 and diff[0] in sa0.follow and diff[0] not in sa1.follow,
      (diff, sorted(sa1.follow), sorted(sa0.follow)))

LATE_G = [un("A2.9", FOOT, -200, 160, 144, 30.0)]      # 66 m from the West gate hold point, 121 m from the dock
t2, sa2, l2, g2 = attack(LATE_G, phase="city", gate_h=0.0)
t2o, sa2o, l2o, g2o = attack(LATE_G, on=False, phase="city", gate_h=0.0)
check("A6 gate open and its hold point nearer: A2.9 joins the gate queue (GQ1 leads it, no LATE1s follow entry)",
      not (sa2.follow.get("A2.9") or {}).get("late1s") and any("joins the gate queue at West gate" in x for x in glog(l2)),
      (sa2.follow.get("A2.9"), glog(l2), sorted(sa2.open_gates)))
check("A7 ... its order is today's gate queue order (same as switch off)",
      [sig(g) for g in g2.get("A2.9", [])] == [sig(g) for g in g2o.get("A2.9", [])] and g2.get("A2.9"),
      ([sig(g) for g in g2.get("A2.9", [])], [sig(g) for g in g2o.get("A2.9", [])]))

t3, sa3, l3, g3 = attack(LATE_W, phase="approach")
t3o, sa3o, l3o, g3o = attack(LATE_W, on=False, phase="approach")
check("A8 approach (no assault group yet): the staging line, as today",
      "A2.8" not in sa3.follow and [sig(g) for g in g3.get("A2.8", [])] == [sig(g) for g in g3o.get("A2.8", [])],
      [sig(g) for g in g3.get("A2.8", [])])

FULL = {"A1.%d" % i: {"k": 21, "to": WDOCK, "since": 2} for i in (5, 6, 7)}
t4, sa4, l4, g4 = attack(LATE_W, follow=FULL)
check("A9 the docked piece is full (%d followers): no wall group, the gate queue (logged)" % SG.ATT_FOLLOW_UNITS,
      "A2.8" not in sa4.follow and any("no docked piece with room" in x for x in glog(l4)), (sorted(sa4.follow), glog(l4)))
t5, sa5, l5, g5 = attack(LATE_W, no_follow={"A2.8"})
check("A10 a unit that did not get up before (no_follow) is not sent over the tower again",
      "A2.8" not in sa5.follow, sa5.follow.get("A2.8"))

LATE_R = [un("A2.4", CAV, -230, 20, 80, 30.0), un("A2.1", GEN, -240, 30, 40, 30.0, general=True)]
t6, sa6, l6, g6 = attack(LATE_R)
t6o, sa6o, l6o, g6o = attack(LATE_R, on=False)
check("A11 a late rider keeps the siege attack's rider job (same order as switch off, logged)",
      [sig(g) for g in g6.get("A2.4", [])] == [sig(g) for g in g6o.get("A2.4", [])] and "A2.4" not in sa6.follow
      and any("A2.4 arrived late (rider)" in x for x in glog(l6)), ([sig(g) for g in g6.get("A2.4", [])], glog(l6)))
check("A12 a late general gets the general rule: role general, the siege general order (as switch off), no follow",
      t6.roles.get("A2.1") == "general" and "A2.1" not in sa6.follow
      and [sig(g) for g in g6.get("A2.1", [])] == [sig(g) for g in g6o.get("A2.1", [])]
      and all(g["name"].startswith("General") for g in g6.get("A2.1", []))
      and any("A2.1 arrived late, a general" in x for x in glog(l6)),
      (t6.roles.get("A2.1"), [sig(g) for g in g6.get("A2.1", [])], glog(l6)))

# ---------------------------------------------------------------- B. siege defence (full Tactician.step)
print("--- B. siege defence on greek_port_a (enemy before the West gate, square at (136, 37))")
DARM = [un("A1.1", GEN, 120, 40, 48), un("A1.2", FOOT, 100, 20), un("A1.3", FOOT, 150, 0), un("A1.4", FOOT, 60, 60)]
DFOE = [un("E1.1", GEN, -420, 300, 60), un("E1.2", FOOT, -380, 260), un("E1.3", FOOT, -360, 240)]


def defend(late, on=True, foe=None, ticks=(9, 10)):
    logs = []
    old = LT.LATE1S_ON
    LT.LATE1S_ON = on
    foe = DFOE if foe is None else foe
    try:
        t = T.Tactician(DB, log=logs.append)
        t.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
        t.city, t.city_ok, t.place_fn = city, True, city.place_of
        t.step(sto(DARM + foe, 1, phase="deploy"))
        t.step(sto(DARM + foe, 2))
        for k in ticks:
            t.step(sto(DARM + foe + late, k))
    finally:
        LT.LATE1S_ON = old
    return t, logs, by_unit(t.last_groups)


PLAZA = tuple(city.plaza)
LATE_D = [un("A2.3", FOOT, 43, 12), un("A2.4", FOOT, 60, -40)]
u1, k1, h1 = defend(LATE_D)
u0, k0, h0 = defend(LATE_D, on=False)
to3 = [tuple(g["to"]) for g in h1.get("A2.3", []) if g.get("to")]
to4 = [tuple(g["to"]) for g in h1.get("A2.4", []) if g.get("to")]
off3 = [tuple(g["to"]) for g in h0.get("A2.3", []) if g.get("to")]
check("B1 a late reserve waits at the main square (victory point), logged",
      to3 and d(to3[0], PLAZA) <= 40.0 and u1.siege_roles.get("A2.3", ("",))[0] == "reserve"
      and any("A2.3 arrived late, reserve at the main square" in x for x in glog(k1)), (to3, glog(k1)))
check("B2 switch off: today's reserve spot away from the square (behind the fight or a gate)",
      off3 and d(off3[0], PLAZA) > 60.0 and not glog(k0), (off3, h0.get("A2.3")))
check("B3 two late reserves stand apart at the square (%.0f m gap)" % LT.LATE1S_SQ_GAP_M,
      to4 and d(to4[0], PLAZA) <= 40.0 and d(to3[0], to4[0]) >= LT.LATE1S_SQ_GAP_M - 7.1, (to3, to4))   # 5 m grid
check("B4 the start army keeps today's orders",
      all([sig(g) for g in h1.get(x, [])] == [sig(g) for g in h0.get(x, [])] for x in ("A1.1", "A1.2", "A1.3", "A1.4")),
      [(x, [sig(g) for g in h1.get(x, [])], [sig(g) for g in h0.get(x, [])]) for x in ("A1.2", "A1.3")])
check("B5 every late unit has exactly one final order", all(len(h1.get(x, [])) == 1 for x in ("A2.3", "A2.4")),
      {x: [sig(g) for g in h1.get(x, [])] for x in ("A2.3", "A2.4")})
INTR = DFOE + [un("E1.4", FOOT, 20, 60)]          # an intruder inside, about 50 m from A2.3
u2, k2, h2 = defend(LATE_D, foe=INTR)
u2o, k2o, h2o = defend(LATE_D, foe=INTR, on=False)
check("B6 an intruder in the city: siege_step uses the late reserve as any reserve (same job as switch off)",
      [sig(g) for g in h2.get("A2.3", [])] == [sig(g) for g in h2o.get("A2.3", [])]
      and not any(g.get("name") == "reserve A2.3" for g in h2.get("A2.3", [])),
      ([sig(g) for g in h2.get("A2.3", [])], [sig(g) for g in h2o.get("A2.3", [])]))
LATE_GM = [un("A2.1", GEN, 80, -60, 40, general=True), un("A2.5", ARCH, 40, 0, 120)]
u3, k3, h3 = defend(LATE_GM)
u3o, k3o, h3o = defend(LATE_GM, on=False)
check("B7 a late general: the general rule (siege role general, role general, same order as switch off)",
      u3.siege_roles.get("A2.1", ("",))[0] == "general" and u3.roles.get("A2.1") == "general"
      and [sig(g) for g in h3.get("A2.1", [])] == [sig(g) for g in h3o.get("A2.1", [])]
      and any("A2.1 arrived late, a general" in x for x in glog(k3)), ([sig(g) for g in h3.get("A2.1", [])], glog(k3)))
check("B8 a late missile unit keeps its siege role and order (wall or inner missile), logged",
      [sig(g) for g in h3.get("A2.5", [])] == [sig(g) for g in h3o.get("A2.5", [])]
      and any("A2.5 arrived late, keeps its siege role" in x for x in glog(k3)),
      (u3.siege_roles.get("A2.5"), [sig(g) for g in h3.get("A2.5", [])], glog(k3)))

# ---------------------------------------------------------------- C. field, ships, hooks, errors
print("--- C. field LATE1 unchanged, ships, hooks, never raises")


def field_run(on):
    logs = []
    old = LT.LATE1S_ON
    LT.LATE1S_ON = on
    plans = []
    try:
        t = T.Tactician(DB, log=logs.append)
        t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
        t.phase, t.phase_since, t.step_since = "hold", 0, 0
        t.plan = {"intent": "x", "posture": "defend", "anchor": [270.0, 0.0], "face": [-30.0, 0.0]}
        t.anchor, t.face, t.front_ref = (270.0, 0.0), (-30.0, 0.0), None
        t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line2"}
        t.notes, t.tick = {}, 10
        base = [un("A1.1", GEN, 340, 0, 40), un("A1.2", FOOT, 270, -30), un("A1.3", FOOT, 270, 30),
                un("A1.4", FOOT, 300, 0), un("E1.1", GEN, -510, 0, 40), un("E1.2", FOOT, -450, -30)]
        for k in range(4):
            us = base + ([un("A2.7", FOOT, 600, -250)] if k else [])
            st = {"tick": 10 + k, "units": [dict(v) for v in us], "buildings": {}, "phase": "battle"}
            st["by_id"] = {v["id"]: v for v in st["units"]}
            t.init_men = {v["id"]: v["men"] for v in us}
            plans.append(t.step(st, {})[0])
    finally:
        LT.LATE1S_ON = old
    return t, logs, plans


fa, fla, pa = field_run(True)
fb, flb, pb = field_run(False)
check("C1 field: LATE1 unchanged (same plans with LATE1s on and off, the late unit gets its LATE1 role)",
      pa == pb and fa.roles.get("A2.7") and fa.roles.get("A2.7") == fb.roles.get("A2.7") and not glog(fla),
      (fa.roles.get("A2.7"), fb.roles.get("A2.7"), glog(fla)))
SHIP = [dict(un("A2.6", FOOT, 300, 300), kind="ship")]
u4, k4, h4 = defend(SHIP)
check("C2 no role for ships: a late ship is no late unit and gets no LATE1s line or order",
      not LT.late_units(u4, sto(DARM + DFOE + SHIP, 10)) and not glog(k4) and "A2.6" not in u4.siege_roles,
      (glog(k4), u4.siege_roles.get("A2.6")))
src_step = inspect.getsource(T.Tactician.step)
src_fin = inspect.getsource(T.Tactician.siege_finish)
ia, ra = src_step.find("LT.siege_attack("), src_step.find("return self.siege_attack_finish(")
ib, rb = src_fin.find("LT.siege_defence("), src_fin.find("SNN.keep(")
check("C3 hooks: LT.siege_attack inside the siege attack branch before its return; LT.siege_defence after siege_step",
      0 < src_step.find("if self.siege_att():") < ia < ra < src_step.find("if self.siege_def():")
      and src_fin.find("self.siege_step(") < ib < rb, (ia, ra, ib, rb))
LB = []
tb = T.Tactician(DB, log=LB.append)
tb._late1 = {"init": True, "base": set()}
tb.siege_roles = {"A2.3": ("reserve", None)}
tb.city = None
gs = [{"name": "reserve A2.3", "units": ["A2.3"], "task": "move", "to": [0.0, 0.0], "face": [1.0, 1.0]}]
stb = sto([un("A2.3", FOOT, 5, 5)], 10)
old_on, LT.LATE1S_ON = LT.LATE1S_ON, True   # the entry under test runs even in an all-switches-off run
try:
    out = LT.siege_defence(tb, stb, gs)
    LT.siege_defence(tb, stb, gs)
    LT.siege_attack(tb, stb, set())
finally:
    LT.LATE1S_ON = old_on
check("C4 never raises: a broken state logs one 'LATE1s error' line and keeps today's orders",
      out == gs and len(glog(LB, "LATE1s error")) == 1, LB)

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
