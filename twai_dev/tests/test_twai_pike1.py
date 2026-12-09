"""test_twai_pike1.py - PIKE1 (twai_pikefront.py, owner rule 26.11., session 20261126_125743 battle 3): against an enemy
pike front TWAI first kills the other units and avoids the pikes, no ride through the pike front; only then one unit
pins the pikes from a wall end without attacking while another goes round that end into their flank.
Part A: the wall model on the battle 3 scene (the pike wall E1.3-E1.8 at x 160 facing east, spears at both ends, the
javelins E1.10 behind it). Part B: PA1 with the replay of A1.3 at t=275 (the old side point (89, 194) through the wall
end, switch off), switch on: no way through the wall. Part C: hunt and hammer prey behind the wall. Part D: BF1 riders.
Part E: F5's pull-out over BF1's claim. Part F: missiles and the hammer take the other units first. Part G: Tactician
and executor over 70 ticks on a three pike wall: no case while cover stands, then pin at a wall end and flank.
Geometry checks use plain rectangles in world coordinates, not twai_pikefront's own test. Types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_pike1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os

import twai_arbclaim as ARB
import twai_bindfirst as BF
import twai_cavcycle as CC
import twai_exec as X
import twai_flankrule as FL
import twai_patharound as PA
import twai_pikefront as PF
import twai_pikepin as PP
import twai_pikes as PK
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PF.PIKE1_ON = True   # this test sets the switch itself (also under a regression run with it off)
PIKE, SPEAR, JAV, ARCH = "Gre_Bronze_Shield_Pike", "Car_Libyan_Spears", "Arm_Javelinmen", "Gre_Archers"
CAMEL, HAST, PRIN, HCAV, GEN = ("MERC_Ara_Camel_Riders", "Rom_Hastati_Early_Allied", "Rom_Principes_Early_Allied",
                                "AOR_9_Campanian_Cav", "Rom_General")


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, b, men=None, w=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": float(b),
            "men": men or (DB.get(typ) or {}).get("men") or 100, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": typ == GEN, "width": w or (30.0 if kind == "cav" else 40.0), "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
            "ability": None}


def scene(tick, us):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, us, roles, anchor, face):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = dict(roles)
    t.anchor, t.face, t.front_ref = anchor, face, None
    t.init_men = {u["id"]: u["men"] for u in us}
    t.notes, t.tick = {}, 1
    return t


def seg_box(p, q, x0, x1, z0, z1, n=200):
    """The segment p -> q touches the box (sampled, plain world coordinates)."""
    for i in range(n + 1):
        x, z = p[0] + (q[0] - p[0]) * i / n, p[1] + (q[1] - p[1]) * i / n
        if x0 <= x <= x1 and z0 <= z <= z1:
            return True
    return False


WALL = (144.0, 176.0, -45.0, 117.0)   # the pike bodies of battle 3 (x 158 to 167, width 31)
FRONT = (176.0, 206.0, -45.0, 117.0)  # 30 m in front of them (east)


# ---------------------------------------------------------------- battle 3 scene (game log t=275 to 300)
def b3(e10=(95.0, 40.0), a13=(216.0, 44.0), men13=90):
    us = [unit("A1.3", CAMEL, a13[0], a13[1], 270, men13), unit("A1.4", HAST, 228, 65, 270),
          unit("A1.5", HAST, 213, 68, 270), unit("A1.6", HAST, 220, -24, 270), unit("A1.16", ARCH, 301, -44, 270)]
    for i, z in (("E1.7", -29), ("E1.6", -3), ("E1.5", 23), ("E1.4", 49), ("E1.3", 75), ("E1.8", 101)):
        us.append(unit(i, PIKE, 160, z, 90, w=31.0))
    us += [unit("E1.12", SPEAR, 160, 151, 90), unit("E1.13", SPEAR, 170, 167, 90), unit("E1.14", SPEAR, 152, -73, 90),
           unit("E1.15", SPEAR, 155, -101, 90), unit("E1.10", JAV, e10[0], e10[1], 90),
           unit("E1.17", ARCH, 136, -50, 90), unit("E1.18", ARCH, 137, -65, 90), unit("E1.1", HCAV, 116, -144, 90)]
    return us


B3_ROLES = {"A1.3": "hammer_right", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1", "A1.16": "missile"}


def b3_tac(us, tick=5, logs=None):
    st = scene(tick, us)
    t = tactician(logs if logs is not None else [], us, B3_ROLES, (230.0, 40.0), (0.0, 40.0))
    t.tick = tick
    PF.update(t, st)
    return t, st


print("--- A. the pike wall of battle 3")
t, st = b3_tac(b3())
d = st.get("pike1") or {}
w = (d.get("walls") or [{}])[0]
check("A1: one wall W1 of the six pikes in their order along the front, ends E1.7 and E1.8",
      len(d.get("walls") or []) == 1 and w.get("m") == ["E1.7", "E1.6", "E1.5", "E1.4", "E1.3", "E1.8"]
      and [e["id"] for e in w.get("ends") or []] == ["E1.7", "E1.8"], d.get("walls"))
cov = {e["id"]: set(e["cover"]) for e in w.get("ends") or []}
check("A2: the spears at the ends are their cover (E1.14 south, E1.12 north), other enemies are in reach",
      "E1.14" in cov.get("E1.7", ()) and "E1.12" in cov.get("E1.8", ()) and d.get("others") is True, (cov, d.get("others")))


# ---------------------------------------------------------------- B. PA1 replay of A1.3 at t=275
OWN = ("A1.1 371 -39 22;A1.2 270 -210 28;A1.3 216 44 28;A1.4 228 65 26;A1.5 213 68 49;A1.6 220 -24 49;A1.7 282 -139 49;"
       "A1.8 204 122 49;A1.9 246 -100 49;A1.10 275 18 49;A1.11 282 73 36;A1.12 228 -78 36;A1.13 214 120 36;"
       "A1.14 201 108 36;A1.15 251 94 36;A1.16 301 -44 37;A1.17 316 45 37;A1.18 286 24 37;A1.19 333 72 37;A1.20 341 68 37")
EN = [("E1.3", 164, 75, True), ("E1.4", 163, 49, True), ("E1.5", 163, 23, True), ("E1.6", 160, -3, True),
      ("E1.7", 158, -29, True), ("E1.8", 167, 101, True), ("E1.9", 125, 115, False), ("E1.11", 126, 89, False),
      ("E1.12", 160, 151, True), ("E1.13", 170, 167, True), ("E1.14", 152, -73, True), ("E1.15", 155, -101, True),
      ("E1.17", 136, -50, False), ("E1.18", 137, -65, False), ("E1.19", 142, -84, False), ("E1.20", 135, -104, False),
      ("E1.1", 116, -144, False), ("E1.16", 121, -167, False)]


def _etype(uid):
    n = int(uid.split(".")[1])
    return PIKE if 3 <= n <= 8 else SPEAR if 12 <= n <= 15 else ARCH if 17 <= n <= 20 else HCAV if n in (1, 16) else JAV


class _Ex(object):
    def __init__(self):
        self.status, self.speeds = {}, {"A1.3": (7.0,)}


def replay(e10, on):
    PF.PIKE1_ON = on
    try:
        units = []
        for part in OWN.split(";"):
            uid, x, z, wd = part.split()
            cav = uid in ("A1.1", "A1.2", "A1.3")
            units.append({"id": uid, "x": float(x), "z": float(z), "width": float(wd), "men": 100, "side": "A",
                          "type": CAMEL if cav else HAST, "kind": "cav" if cav else "inf", "routing": False,
                          "visible": True, "bearing": 270.0})
        for uid, x, z, sp in EN + [("E1.10", e10[0], e10[1], False)]:
            units.append({"id": uid, "x": float(x), "z": float(z), "width": 31.0, "men": 150, "side": "E",
                          "kind": "inf", "type": _etype(uid), "routing": False, "visible": True, "spear": sp,
                          "bearing": 90.0})
        st = {"tick": 275, "units": units, "by_id": {u["id"]: u for u in units}, "pa1_field": True, "phase": "engage",
              "sp1_spears": [x[0] for x in EN if x[3]]}
        t = tactician([], units, {}, (300.0, 7.0), (0.0, 7.0))
        t.tick = 275
        PF.update(t, st)
        foes = [u for u in units if u["side"] == "E"]
        ex = _Ex()
        r = PA._route(ex, st["by_id"]["A1.3"], {"group": {"name": "Hammer A1.3", "units": ["A1.3"]}}, e10, "E1.10",
                      st, foes, False)
        return r, ex.status.get("A1.3")
    finally:
        PF.PIKE1_ON = True


print("--- B. PA1: A1.3 on its way to E1.10 behind the pike wall (replay t=275)")
r_off, s_off = replay((103.0, -14.0), False)
check("B1: switch off: the old side point (89, 194) through the north wall end (game behaviour)",
      r_off is not None and (round(r_off[0]), round(r_off[1])) == (89, 194), (r_off, s_off))
r_on, s_on = replay((103.0, -14.0), True)
ok_b2 = r_on is not None and r_on != "hold" and not seg_box((216.0, 44.0), r_on, *WALL) \
    and not seg_box(r_on, (103.0, -14.0), *WALL) if r_on not in (None, "hold") else False
check("B2: switch on: no way through the wall (the point and the way on to the goal cut no pike body; here: hold)",
      ok_b2 or (r_on is not None and (round(r_on[0]), round(r_on[1])) == (216, 44)), (r_on, s_on))
r_off2, _s = replay((110.0, 40.0), False)
r_on2, s_on2 = replay((110.0, 40.0), True)
check("B3: goal right behind the wall: off rides along the front and then through it, on holds out of the front",
      r_off2 is not None and seg_box(r_off2, (110.0, 40.0), *WALL) and r_on2 is not None
      and not seg_box((216.0, 44.0), r_on2, *FRONT) and "PIKE1" in str(s_on2), (r_off2, r_on2, s_on2))


# ---------------------------------------------------------------- C. prey behind the wall
def hammer(on, go):
    PF.PIKE1_ON = on
    try:
        us = b3()
        t, st = b3_tac(us)
        t.hammer_go = {"hammer_right": go}
        fwd, lat = t.axes()
        gs = t.hammer_groups(st, t.foes(st), [st["by_id"][i] for i in ("A1.4", "A1.5", "A1.6")], fwd, lat, set())
        return next((g for g in gs if "A1.3" in g["units"]), {}), t.notes.get("A1.3")
    finally:
        PF.PIKE1_ON = True


print("--- C. the javelins E1.10 behind the wall: no hunt, no soft prey")
g_off, _n = hammer(False, False)
g_on, _n = hammer(True, False)
check("C1: hunt before contact: off hunts E1.10 through the wall (battle 3), on not",
      g_off.get("target") == "E1.10" and g_on.get("target") != "E1.10", (g_off, g_on))
g_off, n_off = hammer(False, True)
g_on, n_on = hammer(True, True)
check("C2: hammer after the start: off attacks E1.10 straight as soft prey, on refuses it (waits)",
      g_off.get("target") == "E1.10" and g_on.get("target") != "E1.10" and g_on.get("task") == "move",
      (g_off, n_off, g_on, n_on))


# ---------------------------------------------------------------- D. BF1 riders
print("--- D. BF1 takes no weak, wavering or pike front rider")


class _H1(object):
    def __init__(self, sc, lv):
        self.sc, self.lv = sc, lv

    def score(self, uid):
        return self.sc

    def level(self, uid):
        return self.lv


us = b3(a13=(260.0, 44.0), men13=27)
t, st = b3_tac(us)
t.init_men["A1.3"] = 90
check("D1: the camel riders at 27 of 90 men are no BF1 rider (battle 3, contact 2)",
      BF._rider_ok(t, st["by_id"]["A1.3"]) is False)
us = b3(a13=(260.0, 44.0), men13=80)
t, st = b3_tac(us)
t.init_men["A1.3"], t.h1 = 90, _H1(64, 3)
ok1 = BF._rider_ok(t, st["by_id"]["A1.3"]) is False
t.h1 = _H1(10, 1)
ok2 = BF._rider_ok(t, st["by_id"]["A1.3"]) is True
PF.PIKE1_ON = False
t.h1 = _H1(64, 3)
ok3 = BF._rider_ok(t, st["by_id"]["A1.3"]) is True
PF.PIKE1_ON = True
check("D2: break score 64 refused, a fit rider taken, switch off: the old rule (no floor)", ok1 and ok2 and ok3,
      (ok1, ok2, ok3))
us = b3(a13=(186.0, 23.0))
t, st = b3_tac(us)
check("D3: a rider 23 m in front of the pikes E1.5 touches the pike front: no BF1 rider",
      "A1.3" in (st["pike1"] or {}).get("touch", ()) and BF._rider_ok(t, st["by_id"]["A1.3"]) is False,
      (st["pike1"] or {}).get("touch"))


# ---------------------------------------------------------------- E. the pull-out wins over BF1
def pull_out(on):
    PF.PIKE1_ON = on
    try:
        us = b3(a13=(186.0, 23.0))
        t, st = b3_tac(us, tick=300)
        ARB.write(t, "A1.3", "BF1", "BF1 flank A1.3", 296)
        o = {"why": "spears", "to": (240.0, 30.0), "face": (163.0, 23.0), "t0": 300}
        groups = [{"name": "BF1 flank A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.8"}]
        gof = CC._group_of(groups)
        ok = CC._arb_put(t, groups, gof, "A1.3", CC._out_group("A1.3", o), {"out": {"A1.3": o}, "c": {}}, 300)
        g = next((x for x in groups if "A1.3" in x["units"]), {})
        return ok, g.get("name"), (ARB.claim_of(t, "A1.3", 300) or {}).get("src"), BF._may(t, "A1.3", 301)
    finally:
        PF.PIKE1_ON = True


print("--- E. F5 / SR1 pull the rider out of the pike front over BF1's claim")
ok_off, g_off, c_off, _m = pull_out(False)
ok_on, g_on, c_on, may_on = pull_out(True)
check("E1: switch off: BF1 (prio 50) refuses F5's out move (prio 40), the rider stays (battle 3, GL2609)",
      ok_off is False and g_off == "BF1 flank A1.3" and c_off == "BF1", (ok_off, g_off, c_off))
check("E2: switch on: the out move goes out as a PIKE1 safety claim (60) and BF1 may not take the rider back",
      ok_on is True and str(g_on).startswith("F5 out") and c_on == "PIKE1" and may_on is False,
      (ok_on, g_on, c_on, may_on))


# ---------------------------------------------------------------- F. other units first
print("--- F. missiles and the hammer take the other units first")


def front_scene(jav=(70.0, 110.0)):
    """Three pikes at z 110 facing south (the own line), javelins E1.5 beside the east end, own archers and riders."""
    us = [unit("A1.1", GEN, -40, -70, 0), unit("A1.2", HAST, -40, 0, 0), unit("A1.3", PRIN, 0, 0, 0),
          unit("A1.6", HAST, 40, 0, 0), unit("A1.4", HAST, 0, -45, 0), unit("A1.5", HCAV, 90, -30, 0),
          unit("A1.7", ARCH, 20, 10, 0),
          unit("E1.2", PIKE, -36, 110, 180, w=31.0), unit("E1.3", PIKE, 0, 110, 180, w=31.0),
          unit("E1.4", PIKE, 36, 110, 180, w=31.0)]
    if jav:
        us.append(unit("E1.5", JAV, jav[0], jav[1], 180))
    return us


F_ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.4": "line2",
           "A1.5": "hammer_right", "A1.7": "missile"}


def missiles(on, phase):
    PF.PIKE1_ON = on
    MTYP = __import__("twai_missiletype")   # pin 07.12. (MTY1): with MTY1 the archer prefers the javelins E1.5 even
    keep_mty, MTYP.MTY1_ON = MTYP.MTY1_ON, False   # with PIKE1 off (owner list: bows on skirmishers)
    try:
        us = front_scene()
        st = scene(5, us)
        t = tactician([], us, F_ROLES, (0.0, 0.0), (0.0, 300.0))
        t.tick, t.phase = 5, phase
        PF.update(t, st)
        fwd, lat = t.axes()
        line1 = [st["by_id"][i] for i in ("A1.2", "A1.3", "A1.6")]
        gs = t.missile_groups(st, t.foes(st), line1, (0.0, 0.0), fwd, lat, set())
        return next((g.get("target") for g in gs if "A1.7" in g["units"]), None)
    finally:
        PF.PIKE1_ON = True
        MTYP.MTY1_ON = keep_mty


m_off, m_on = missiles(False, "advance"), missiles(True, "advance")
check("F1: missiles: off shoot the nearer pikes, on the javelins E1.5 in reach", m_off in ("E1.3", "E1.4")
      and m_on == "E1.5", (m_off, m_on))
us = front_scene()
st = scene(5, us)
t = tactician([], us, F_ROLES, (0.0, 0.0), (0.0, 300.0))
t.tick = 5
PF.update(t, st)
tm = PF.missile_target(t, st, st["by_id"]["A1.7"], st["by_id"]["E1.3"], 165)
tp = PF.missile_target(t, st, st["by_id"]["A1.7"], st["by_id"]["E1.3"], 20)
check("F2: engage branch: a pike target gives way to the javelins in reach, the pikes stay when nothing else is",
      tm is not None and tm["id"] == "E1.5" and tp is not None and tp["id"] == "E1.3", (tm, tp))
pool = [st["by_id"]["E1.3"], st["by_id"]["E1.4"], st["by_id"]["E1.5"]]
hp = PF.hammer_pool(t, st, st["by_id"]["A1.5"], pool)
hp2 = PF.hammer_pool(t, st, st["by_id"]["A1.5"], pool[:2])
check("F3: hammer pool: while the javelins are reachable the pikes are left out; pikes only when nothing else is",
      [e["id"] for e in hp] == ["E1.5"] and {e["id"] for e in hp2} <= {"E1.3", "E1.4"}, (hp, hp2))


def side_case(on):
    """BF1 _flankers on E1.2 with the rider A1.5 attacking it from the front (50 m out): a side attacker or not."""
    PF.PIKE1_ON = on
    try:
        us = front_scene(jav=None)
        by = {u["id"]: u for u in us}
        by["A1.5"]["x"], by["A1.5"]["z"] = -36.0, 60.0
        st = scene(5, us)
        t = tactician([], us, F_ROLES, (0.0, 0.0), (0.0, 300.0))
        t.tick = 5
        PF.update(t, st)
        groups = [{"name": "Hammer A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2"},
                  {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.6", "A1.4"], "task": "halt"}]
        ctx = {"T": T, "PK": PK, "PP": PP, "FL": FL, "by": st["by_id"], "own": t.own(st),
               "gof": CC._group_of(groups), "forms": None, "skip": set(), "taken": set(), "ordered": set(),
               "hold": T.CONTACT + PP.off(), "foes": t.foes(st)}
        c = {"f": [], "frec": set()}
        F = BF._flankers(t, st, groups, st["by_id"]["E1.2"], st["by_id"]["A1.2"], c, ctx, [], 5)
        return [f["id"] for f in F], set(c["frec"])
    finally:
        PF.PIKE1_ON = True


F_off, rec_off = side_case(False)
F_on, rec_on = side_case(True)
check("F4: a rider charging the pikes from the front is no side attacker (off: counted as one, on: no free pass)",
      "A1.5" in F_off and "A1.5" not in rec_off and not ("A1.5" in F_on and "A1.5" not in rec_on),
      (F_off, rec_off, F_on, rec_on))


def kept(on):
    """The hammer A1.5 keeps the bound middle pike E1.3 (own A1.3 in contact); soft javelins E1.5 stand free 74 m
    beside the east wall end."""
    PF.PIKE1_ON = on
    try:
        us = front_scene(jav=(110.0, 100.0))
        by = {u["id"]: u for u in us}
        by["A1.3"]["z"] = 85.0
        st = scene(5, us)
        t = tactician([], us, F_ROLES, (0.0, 0.0), (0.0, 300.0))
        t.tick = 5
        PF.update(t, st)
        t.assign["A1.5"] = ("E1.3", 1)
        t.hammer_go = {"hammer_right": True}
        fwd, lat = t.axes()
        gs = t.hammer_groups(st, t.foes(st), [st["by_id"][i] for i in ("A1.2", "A1.3", "A1.6")], fwd, lat, set())
        g = next((x for x in gs if "A1.5" in x["units"]), {})
        return (t.assign.get("A1.5") or (None,))[0], g.get("target"), t.notes.get("A1.5")
    finally:
        PF.PIKE1_ON = True


k_off, k_on = kept(False), kept(True)
check("F5: a kept bound middle pike is re-checked every tick: off the hammer stays on E1.3, on it takes the javelins",
      k_off[0] == "E1.3" and k_on[0] == "E1.5", (k_off, k_on))


# ---------------------------------------------------------------- G. pin and flank after the others are gone
def _mv(u, to, v):
    dx, dz = to[0] - u["x"], to[1] - u["z"]
    n = math.hypot(dx, dz)
    if n >= 0.5:
        s = min(v, n)
        u["x"], u["z"] = u["x"] + dx / n * s, u["z"] + dz / n * s
        u["bearing"] = math.degrees(math.atan2(dx, dz)) % 360


def run(us, ticks=70, on=True):
    PF.PIKE1_ON = on
    logs, rows = [], []
    t = tactician(logs, us, F_ROLES, (0.0, 0.0), (0.0, 300.0))
    ex = X.Executor()
    try:
        for k in range(1, ticks + 1):
            st = scene(k, us)
            plan, _ab = t.step(st)
            if plan:
                ex.set_plan(plan, st)
            o = ex.step(st)
            gof = {u: g for g in t.last_groups for u in g["units"]}
            rows.append({"k": k, "g": {u: str(g.get("name")) for u, g in gof.items()},
                         "pos": {u["id"]: (u["x"], u["z"]) for u in us}})
            for u in us:
                od = o.get(u["id"]) if u["side"] == "A" else None
                fast = u["kind"] == "cav"
                if od and od[0] == "move":
                    _mv(u, (od[1], od[2]), (7 if od[3] == "run" else 3.5) if fast else (3 if od[3] == "run" else 1.5))
                elif od and od[0] == "attack":
                    tg = st["by_id"].get(od[1])
                    if tg and math.hypot(tg["x"] - u["x"], tg["z"] - u["z"]) > 20:
                        _mv(u, (tg["x"], tg["z"]), 7 if fast else 3)
    finally:
        PF.PIKE1_ON = True
    return t, rows, logs


print("--- G. three pike wall: other units first, then pin at a wall end and flank round it")
cov = front_scene(jav=None) + [unit("E1.6", SPEAR, -90, 115, 180), unit("E1.7", SPEAR, 90, 115, 180)]
t, rows, logs = run(cov, ticks=30)
pins = [s for s in logs if s.startswith("BF1:") and "pikes" in s]
check("G1: cover spears at both ends: no BF1 pike case yet, a PIKE1 line says why (other units first)",
      not pins and any(s.startswith("PIKE1: W1 not pinned yet: cover at both ends") for s in logs),
      (pins[:2], [s for s in logs if s.startswith("PIKE1")][:4]))
t, rows, logs = run(front_scene(jav=None))
bf = [s for s in logs if s.startswith("BF1:")]
case = next((s for s in bf if " pins the pikes " in s), "")
eid = case.split(" pins the pikes ")[1].split()[0] if case else None
binder = case.split()[2] if case else None
check("G2: no other enemy: one BF1 case on a wall END pike (never the middle one E1.3)", eid in ("E1.2", "E1.4"),
      bf[:3])
spot = None
for r in rows:
    if binder and r["g"].get(binder, "").startswith("BF1 pin"):
        spot = r["pos"][binder]
ex_ = {"E1.2": -36.0, "E1.4": 36.0}.get(eid)
ang = None
if spot and ex_ is not None:
    v = (spot[0] - ex_, spot[1] - 110.0)
    ang = math.degrees(math.atan2(abs(v[0]), -v[1]))
check("G3: the pinner stands off the end at about 30 deg on the outer side, never a BF1 bind (no attack)",
      ang is not None and 15 <= ang <= 45 and (spot[0] - ex_) * ex_ > 0
      and not any(n.startswith("BF1 bind") for r in rows for n in r["g"].values()), (binder, spot, ang))
done = next((s for s in logs if s.startswith("BF1: %s done" % eid) and "hit its flank" in s), None) if eid else None
mid = [r["k"] for r in rows if -25.5 <= r["pos"]["A1.5"][0] <= 25.5 and 70.0 <= r["pos"]["A1.5"][1] <= 98.0]
check("G4: the flanker goes round the outer end and the flank lands; the rider never stands in front of E1.3",
      done is not None and not mid, (done, mid[:5], [s for s in logs if "A1.5" in s][:4]))
check("G5: PIKE1 log lines for the wall, the pinner and the flanker",
      any(s.startswith("PIKE1: pike wall W1") for s in logs) and any(s.startswith("PIKE1: %s pins W1" % binder)
                                                                     for s in logs)
      and any(s.startswith("PIKE1: A1.5 waits on the outer side of the wall end") for s in logs),
      [s for s in logs if s.startswith("PIKE1")][:6])
t, rows, logs = run(front_scene(jav=None), ticks=40, on=False)
check("G6: switch off: no PIKE1 line and the old BF1 case on the middle pike E1.3 (no way round it) comes back",
      not any(s.startswith("PIKE1") for s in logs) and any(s.startswith("BF1: ") and " pins the pikes E1.3 " in s
                                                           for s in logs), [s for s in logs if s.startswith("BF1")][:4])

PF.PIKE1_ON = True   # owner 02.12.: the general rides round a wall end a little wider than a rider
_us = front_scene(jav=None)
st = scene(5, _us)
t = tactician([], _us, F_ROLES, (0.0, 0.0), (0.0, 300.0))
t.tick = 5
PF.update(t, st)
_d = st.get("pike1")
_wr, _wg = PF.way(_d, (-20.0, 60.0), (10.0, 170.0), True), PF.way(_d, (-20.0, 60.0), (10.0, 170.0), True, gen=True)
check("G7: the general's way round the west wall end lies PIKE1_GEN_END_M farther out than a rider's",
      bool(_wr) and bool(_wg) and abs((_wr[0][0] - _wg[0][0]) - PF.PIKE1_GEN_END_M) < 0.5, (_wr, _wg))

# fix 02.12. (la1 scene 6, A1.7 zigzag t=198-208): a mover keeps the side / wall end PIKE1 chose (PIKE1_SIDE_KEEP_ON)
print("--- G8-G13. PIKE1_SIDE_KEEP_ON: the chosen side, wall end and hammer arc push are kept (no zigzag)")
_rider = {"id": "A1.9", "kind": "cav", "width": 30.0, "general": False}
_SP = {1.0: ((-60.0, 100.0), 90.0, set(), True), -1.0: ((60.0, 20.0), 90.0, set(), True)}   # + north, - south
_blocked = set()


def _fake_crossed(d, a, b, cav, tid=None, free_t=False):
    return "E1.3" if (tuple(a) in _blocked or tuple(b) in _blocked) else None


def side_run(plan, keep_on=True, uid="A1.9"):
    """plan: [(tick, blocked side signs, goal)] with PA1's pick always +1 -> the sides pa1 returns, the log lines."""
    _crossed, PF.crossed, PF.PIKE1_SIDE_KEEP_ON = PF.crossed, _fake_crossed, keep_on
    PF._SAID.clear()
    del PF._LINES[:]
    ex, out = _Ex(), []
    try:
        for tk, blk, goal in plan:
            _blocked.clear()
            _blocked.update(_SP[sg][0] for sg in blk)
            out.append(PF.pa1(ex, dict(_rider, id=uid, x=0.0, z=60.0), {"tick": tk, KEYP: _d}, (0.0, 60.0), goal, None,
                              _SP, 1.0, [])[0])
    finally:
        PF.crossed, PF.PIKE1_SIDE_KEEP_ON = _crossed, True
    return out, list(PF._LINES)


KEYP = PF.KEY
G0 = (200.0, 60.0)
_r8, _l8 = side_run([(10, (1.0,), G0), (11, (), G0), (12, (), G0), (14, (), G0)])
check("G8: both sides free again: the mover keeps the other side PIKE1 chose first, one 'keeps' line",
      _r8 == [-1.0, -1.0, -1.0, -1.0] and sum(" keeps the south side (%d s)" % PF.PIKE1_SIDE_KEEP_S in x for x in _l8) == 1,
      (_r8, _l8))
_r9, _l9 = side_run([(10, (1.0,), G0), (11, (-1.0,), G0), (12, (), G0)])
check("G9: the kept side is blocked: decide again (PA1's free side), no way back to the old latch", _r9 == [-1.0, 1.0, 1.0],
      _r9)
_r10a, _l = side_run([(10, (1.0,), G0), (11, (), (200.0, 60.0 + PF.PIKE1_SIDE_GOAL_M + 5.0))])
_r10b, _l = side_run([(10, (1.0,), G0), (10 + PF.PIKE1_SIDE_KEEP_S, (), G0)])
check("G10: the goal moved more than PIKE1_SIDE_GOAL_M, or PIKE1_SIDE_KEEP_S passed: decide again",
      _r10a == [-1.0, 1.0] and _r10b == [-1.0, 1.0], (_r10a, _r10b))
_r11, _l11 = side_run([(10, (1.0,), G0), (11, (), G0)], keep_on=False)
check("G11: switch off: the old behaviour (PA1's free side next tick, no 'keeps' line)",
      _r11 == [-1.0, 1.0] and not any(" keeps " in x for x in _l11), (_r11, _l11))
_both = {1.0: ((20.0, 140.0), 90.0, set(), True), -1.0: ((-20.0, 140.0), 90.0, set(), True)}   # both through the wall


def end_run(keep_on):
    PF.PIKE1_SIDE_KEEP_ON = keep_on
    ex, out = _Ex(), []
    try:
        for tk, x in ((20, 0.0), (21, -5.0)):
            out.append(PF.pa1(ex, dict(_rider, x=x, z=60.0), {"tick": tk, KEYP: _d}, (x, 60.0), (0.0, 170.0), None,
                              _both, 1.0, [])[1])
    finally:
        PF.PIKE1_SIDE_KEEP_ON = True
    return out


_e_on, _e_off = end_run(True), end_run(False)
check("G12: round a wall end: the first end (east) is kept when the west end gets shorter; off: the west end",
      _e_on[0] is not None and _e_on[0][0] > 0 and _e_on[1][0] > 0 and _e_off[1] is not None and _e_off[1][0] < 0,
      (_e_on, _e_off))


class _AT(object):
    def __init__(self):
        self.tick, self.log = 30, None


_at, _hu, _tg = _AT(), {"id": "A1.9"}, {"id": "E1.7"}
_a1 = PF.arc_keep(_at, _hu, _tg, (-140.0, 70.0), (-320.0, 70.0))   # clear_path pushed it 180 m out
_at.tick = 31
_a2 = PF.arc_keep(_at, _hu, _tg, (-140.0, 67.0), (-140.0, 67.0))   # one tick later no push: the push is kept
_at.tick = 31 + PF.PIKE1_SIDE_KEEP_S
_a3 = PF.arc_keep(_at, _hu, _tg, (-140.0, 67.0), (-140.0, 67.0))   # the time passed: decide again
PF.PIKE1_SIDE_KEEP_ON = False
_at2 = _AT()
PF.arc_keep(_at2, _hu, _tg, (-140.0, 70.0), (-320.0, 70.0))
_a4 = PF.arc_keep(_at2, _hu, _tg, (-140.0, 67.0), (-140.0, 67.0))
PF.PIKE1_SIDE_KEEP_ON = True
check("G13: hammer arc: clear_path's push is kept PIKE1_SIDE_KEEP_S when the next tick has none, then decided again; "
      "off: no keep", _a1 == (-320.0, 70.0) and _a2 == (-320.0, 67.0) and _a3 == (-140.0, 67.0) and _a4 == (-140.0, 67.0),
      (_a1, _a2, _a3, _a4))

print("RESULT pike1: %d checks, %s" % (N[0], "OK (0 failed)" if not fails else "%d FAILED: %s" % (
    len(fails), "; ".join(fails))))
raise SystemExit(len(fails))
