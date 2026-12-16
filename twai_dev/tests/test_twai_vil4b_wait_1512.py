"""test_twai_vil4b_wait_1512.py - VIL4b fix + MTP1 fix 15.12. (session 20261215_083702, roman_minor_city_c, AI attacker).

Cause: the Cel_Youths missile unit A1.8 (VIL1) walked alone from (404, 32) to the stage spot of its North gap while its gap
group was still 1100 m away, and died at the north edge. twai_village._follow_shoot sent it to the stage spot at once and
VIL4D_PACE_ON paces foot only. Also "MTP1: A1.8 has no own foot within 70 m of its firing place (nearest A2.2 475 m)" while
A2.2 still stood at the off-map placeholder (-412, 981): MTP1 counted units that had not entered.
Fix: twai_vilfill.wait_spot (before the go the missile goes only as far as the own foot of its gap that is nearest to it,
until the group is at its stage; switch VIL4B_WAIT_ON), twai_missiletarget.entered (a unit outside tac.map_bounds is no
cover unit; switch MTP1_ENTER_ON).
A: wait_spot. B: _follow_shoot. C: MTP1 entered and cover. D: full Tactician.step guard. E: hooks and defaults.
Start: python twai_dev\\tests\\test_twai_vil4b_wait_1512.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib
import inspect
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_mcover as MC  # noqa: E402
import twai_missiletarget as MT  # noqa: E402
import twai_proxyfight as PF  # noqa: E402
import twai_siegecav as _SCV  # noqa: E402
import twai_streets as _SN  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_vilfill as VF  # noqa: E402
import twai_village as V  # noqa: E402
_SN.SN_VIL_ON = _SCV.SCV1_VIL_ON = False
V.VIL4A_WP_ON = False
V.VIL4G_ON = False

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
GL = {g["name"]: g for g in VM.gaps}
NG = GL["North gap"]
HAST, ARCH = "Rom_Hastati", "3c_Aux_Archers"
STAGE = V._add(NG["pt"], NG["out"], 40.0)


def tac_state():
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = (600.0, 200.0), (-124.0, -178.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {}
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s.update({"amode": "mass", "go": False, "t0": None, "men": (1000, 1200), "cpm": 3.0})
    return t, s, lg


def foot_at(x, z, n=3, i0=2):
    return [PF.un("A1.%d" % (i0 + i), HAST, x + 12 * i, z, men=160, kind="inf") for i in range(n)]


MISS = PF.un("A1.8", ARCH, 404.0, 32.0, men=80, kind="ranged")
FAR_FOOT = foot_at(950.0, 380.0)
SPOT = V._add(NG["pt"], NG["out"], 40.0 + 3 * V.VIL1_STAGE_STEP_M)

try:
    print("--- A. wait_spot")
    t, s, lg = tac_state()
    sp = VF.wait_spot(t, s, MISS, NG, FAR_FOOT, SPOT, STAGE)
    check("A1 foot 1100 m from the stage: the missile goes to the nearest own foot, not to the stage spot",
          d(sp, (950.0, 380.0)) < 30 and d(sp, SPOT) > 500, sp)
    near = min(FAR_FOOT + foot_at(700.0, 100.0, 1, 9), key=lambda x: d((x["x"], x["z"]), (404, 32)))
    sp = VF.wait_spot(t, s, MISS, NG, FAR_FOOT + foot_at(700.0, 100.0, 1, 9), SPOT, STAGE)
    check("A2 with two groups of foot it picks the one nearest to the missile", d(sp, (near["x"], near["z"])) < 1.0, sp)
    m2 = PF.un("A1.8", ARCH, SPOT[0] + 50, SPOT[1], men=80, kind="ranged")
    check("A3 a missile within 120 m of its spot is not held back", VF.wait_spot(t, s, m2, NG, FAR_FOOT, SPOT, STAGE) == SPOT)
    at = foot_at(STAGE[0], STAGE[1] + 20, 1, 20) + FAR_FOOT
    check("A4 the group is at its stage (a foot within 45 m): the old stage spot", VF.wait_spot(t, s, MISS, NG, at, SPOT, STAGE) == SPOT)
    s["go"] = True
    check("A5 after the go: the old spot", VF.wait_spot(t, s, MISS, NG, FAR_FOOT, SPOT, STAGE) == SPOT)
    s["go"] = False
    check("A6 no foot in its gap group: the old spot", VF.wait_spot(t, s, MISS, NG, [], SPOT, STAGE) == SPOT)
    VF.VIL4B_WAIT_ON = False
    check("A7 switch off: the old spot", VF.wait_spot(t, s, MISS, NG, FAR_FOOT, SPOT, STAGE) == SPOT)
    VF.VIL4B_WAIT_ON = True
    check("A8 never raises on rubbish", VF.wait_spot(t, s, None, NG, FAR_FOOT, SPOT, STAGE) == SPOT)

    print("--- B. _follow_shoot")

    def follow(foot, go=False):
        t, s, lg = tac_state()
        s["go"] = go
        s["stage_m"] = {"North gap": 40.0}
        out, used = [], set()
        V._follow_shoot(t, s, out, used, MISS, NG, foot, VM, [], 0, 10)
        return out

    o = follow(FAR_FOOT)
    to = (o[0].get("to") or [0, 0]) if o else [0, 0]
    check("B1 the missile order goes to its nearest own foot (950, 380), a move", o and o[0]["task"] == "move" and d(to, (950, 380)) < 30, o)
    VF.VIL4B_WAIT_ON = False
    o = follow(FAR_FOOT)
    to = (o[0].get("to") or [0, 0]) if o else [0, 0]
    check("B2 switch off: the old stage spot behind the column", o and abs(d(NG["pt"], to) - (40.0 + 3 * V.VIL1_STAGE_STEP_M)) < 1.0, o)
    VF.VIL4B_WAIT_ON = True
    o = follow(FAR_FOOT + foot_at(STAGE[0], STAGE[1] + 10, 1, 20))
    to = (o[0].get("to") or [0, 0]) if o else [0, 0]
    check("B3 the group at its stage: the stage spot", o and d(NG["pt"], to) > 40.0 and d(to, (950, 380)) > 300, o)
    o = follow(FAR_FOOT, go=True)
    VF.VIL4B_WAIT_ON = False
    o_off = follow(FAR_FOOT, go=True)
    VF.VIL4B_WAIT_ON = True
    check("B4 after the go the order is the old lead rule (the same with the switch off)", o and o_off and o[0]["to"] == o_off[0]["to"], (o, o_off))

    print("--- C. MTP1 entered and cover")
    t, s, lg = tac_state()
    t.map_bounds = (-959.0, 959.0, -959.0, 959.0)
    ph = {"x": -412.0, "z": 981.0}
    check("C1 the placeholder (-412, 981) has not entered", MT.entered(t, ph) is False)
    check("C2 a unit on the map has", MT.entered(t, {"x": 100.0, "z": -300.0}) is True)
    check("C3 5 m outside the edge counts as entered (tolerance)", MT.entered(t, {"x": 964.0, "z": 0.0}) is True)
    t.map_bounds = None
    check("C4 no bounds known: entered", MT.entered(t, ph) is True)
    t.map_bounds = (-959.0, 959.0, -959.0, 959.0)
    MT.MTP1_ENTER_ON = False
    check("C5 switch off: entered", MT.entered(t, ph) is True)
    MT.MTP1_ENTER_ON = True
    check("C6 rubbish: entered (never raises)", MT.entered(t, {"x": "a"}) is True)

    SPEAR, SWORD, JAV, GEN = "Rom_Hastati", "Gal_Shortswordsmen", "Rom_Velites", "Rom_General"

    def mu(uid, typ, x, z, men=150):
        role = PF.DB.role_of({"type": typ})
        return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role)
                else "inf", "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men,
                "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": 40.0,
                "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}

    def cover(bounds, tick=60):
        us = [mu("A1.1", GEN, 0, -90, 100), mu("A1.2", SPEAR, -60, 0), mu("A1.3", SWORD, 0, 0), mu("A1.4", SWORD, 60, 0),
              mu("A1.8", SPEAR, 0, -30), mu("A1.10", JAV, 0, -20, 80), mu("A2.2", SPEAR, 0, 140), mu("E1.1", SWORD, 0, 600)]
        st_ = {"tick": tick, "units": us, "buildings": {}, "phase": "battle"}
        st_["by_id"] = {u["id"]: u for u in us}
        lg = []
        t = T.Tactician(PF.DB, log=lg.append)
        t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": "defend"}
        t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.8": "line2", "A1.10": "missile",
                   "A2.2": "line1"}
        t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
        t.init_men, t.notes = {u["id"]: u["men"] for u in us}, {}
        t.map_bounds, t.tick = bounds, tick
        gs = [{"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, 0], "shape": "line", "face": [0, 300]},
              {"name": "Missiles", "units": ["A1.10"], "task": "move", "to": [0, 300], "shape": "free",
               "positions": [{"unit": "A1.10", "x": 0, "z": 300}], "face": [0, 600], "run": False}]
        MC.cover_groups(t, st_, gs, t.foes(st_))
        return {u: g for g in gs for u in g["units"]}, lg

    o, lg = cover((-100.0, 100.0, -100.0, 100.0))
    g = o["A1.10"]
    check("C7 A2.2 off the map (50 m outside) is no cover: the missile goes to cover near A1.3",
          g["name"] == "Missiles covered MTP1 A1.10" and abs(g["to"][1] - 55.0) < 0.01, g)
    check("C8 the log names A1.3, not A2.2", any("nearest A1.3" in x for x in lg) and not any("A2.2" in x for x in lg if "MTP1" in x), lg[-3:])
    MT.MTP1_ENTER_ON = False
    o, lg = cover((-100.0, 100.0, -100.0, 100.0))
    check("C9 switch off: the off-map unit covers (no MTP1 move), as before", o["A1.10"]["name"] != "Missiles covered MTP1 A1.10", o["A1.10"]["name"])
    MT.MTP1_ENTER_ON = True
    o, lg = cover(None)
    check("C10 no bounds known: as before (the unit at (0, 140) covers)", o["A1.10"]["name"] != "Missiles covered MTP1 A1.10", o["A1.10"]["name"])

    print("--- D. full Tactician.step guard")

    def scene(on):
        VF.VIL4B_WAIT_ON = on
        own = [PF.un("A1.1", "Rom_General", 640, 230, men=100, kind="cav")]
        own += [PF.un("A1.%d" % i, HAST, 560 + 14 * (i % 10), 200 + 20 * (i // 10), men=160, kind="inf") for i in range(2, 14)]
        own += [PF.un("A1.20", ARCH, 404, 32, men=80, kind="ranged")]
        for u in own:
            u["general"] = u["id"] == "A1.1"
        his = [PF.un("E1.%d" % (40 + i), "Rom_Principes_Early_Allied", -24 + 8 * (i % 3), -162 + 8 * (i // 3), men=145, kind="inf")
               for i in range(6)]
        t, s, lg = tac_state()
        t.roles = {u["id"]: "line1" for u in own}
        t.roles["A1.1"] = "general"
        t.roles["A1.20"] = "missile"
        s["amode"] = None
        res = {}
        for k in range(1, 9):
            t.step(PF.mkst(own + his, k), {})
            for g in t.last_groups or []:
                if "A1.20" in (g.get("units") or ()) and g.get("to"):
                    res = g
        return t, lg, res, own
    t, lg, g, own = scene(True)
    errs = [x for x in lg if "error" in x.lower() or "Traceback" in x]
    foot = [u for u in own if u["id"] not in ("A1.1", "A1.20")]
    nearest = min(d((u["x"], u["z"]), g["to"]) for u in foot) if g else 9999
    check("D1 switch on, 8 ticks: no error line, the missile is ordered to a place within 40 m of an own foot unit",
          not errs and g and nearest < 40, (errs[:2], g, nearest))
    t, lg, g, own = scene(False)
    nearest = min(d((u["x"], u["z"]), g["to"]) for u in own if u["id"] not in ("A1.1", "A1.20")) if g else 0
    check("D2 switch off: the old rule, the missile spot lies far from every foot unit", g and nearest > 150, (g, nearest))
    VF.VIL4B_WAIT_ON = True

    print("--- E. hooks and defaults")
    check("E1 one wait_spot hook in twai_village", inspect.getsource(V).count("VF.wait_spot(") == 1)
    check("E2 one entered filter in twai_missiletarget", inspect.getsource(MT).count("and entered(tac, a)") == 1)
    importlib.reload(VF)
    importlib.reload(MT)
    check("E3 defaults: both switches on, 120 m and 45 m", VF.VIL4B_WAIT_ON and MT.MTP1_ENTER_ON and VF.VIL4B_WAIT_FAR_M == 120.0
          and VF.VIL4B_WAIT_READY_M == 45.0)
finally:
    VF.VIL4B_WAIT_ON = True
    MT.MTP1_ENTER_ON = True

print("RESULT vil4b_wait_1512: %s (%d fails)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
