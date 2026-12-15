"""test_twai_w1_vilprep.py - W1.1: village attack below army power ratio 0.8 (attrition): up to VIL4D_PREP_S s of missile
fire on the gap holders before the assault (V._prep_hold, V._prep_shoot, switch VIL4D_PREP_ON). Synthetic situations
(positions in metres, types from twai_units.json). The attack mode is pinned (V.attack_mode) and the ratio is set in
the state (s["va_pr"], as twai_vilattr.attack_mode stores it).
Start: python twai_dev\\tests\\test_twai_w1_vilprep.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import importlib
import os

import twai_paths as P
import twai_tactics as T
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE = "Gre_Bronze_Shield_Pike"
FOOT = ["A1.%d" % i for i in range(2, 12)]            # ten foot units
ARCH = "A1.12"                                        # 3c_Aux_Archers, range 152 m
TYPES = {"A1.1": ("Rom_General", "cav"), ARCH: ("3c_Aux_Archers", "ranged")}
TYPES.update({u: (PIKE, "inf") for u in FOOT})
for _i in range(1, 13):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied", "inf")


def unit(uid, x, z, men=150, ammo=200):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": ammo if uid == ARCH else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, ammo=200):
    us = [unit(k, x, z, 200 if k[0] == "E" else 150, ammo) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def square(c, r):
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def fake_model(gaps, centre=(0.0, 0.0), zone_r=220.0):
    m = V.VillageModel.__new__(V.VillageModel)
    m.tile, m.size, m.houses, m.plaza, m.plaza_r = "settlement_test/test_minor_city_a", "minor_a", [], centre, 20
    m.nodes, m.streets, m.links, m.entries = {}, [], [], []
    for i, (x, z, w) in enumerate(gaps):
        inner = (centre[0] + (x - centre[0]) * 0.6, centre[1] + (z - centre[1]) * 0.6)
        m.nodes[100 + i] = {"id": 100 + i, "kind": "entry", "c": (x, z), "poly": []}
        m.nodes[200 + i] = {"id": 200 + i, "kind": "area", "c": inner, "poly": []}
        m.entries.append(100 + i)
        m.streets.append({"a": 100 + i, "b": 200 + i, "width": w, "len": V._d((x, z), inner)})
    m.zones = {0: [square((0, 0), 950), square(centre, zone_r)], 1: [square(centre, zone_r)]}
    m.finish()
    return m


VM = fake_model([(0, 150, 20), (150, 0, 20), (0, -150, 20), (-150, 0, 20)])
OWN = dict({"A1.1": (0, -560), ARCH: (60, -470)}, **{u: (-135 + 30 * i, -420) for i, u in enumerate(FOOT)})
GAPS = [(0, 150), (150, 0), (0, -150), (-150, 0)]
HOLD = {"E1.%d" % (3 * gi + k + 1): (gx * 0.7 + (k - 1) * 12 * (1 if gx == 0 else 0), gz * 0.7 + (k - 1) * 12 * (1 if gz == 0 else 0))
        for gi, (gx, gz) in enumerate(GAPS) for k in range(3)}   # three of his men inside each gap


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -420.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general", ARCH: "missile"}
    t.roles.update({u: "line1" for u in FOOT})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    return t


CENTRE = {"E1.1": (0, 0), "E1.2": (10, 0), "E1.3": (-10, 0)}   # his men all at the plaza, none at a gap
PIN = {"mode": "attrition"}
REAL_MODE = V.attack_mode
V.attack_mode = lambda tac, st, s: PIN["mode"]   # the mode is pinned, the ratio is set by hand


def fresh(pr=0.5, no_arch=False, mode="attrition"):
    """(tactician, state dict, log list, own positions) ready for V._attack."""
    PIN["mode"] = mode
    lg = []
    t = tactician(lg)
    s = dict(V.state(t), src="VIL1", place="village", said=set(), mine=set(), mine_now=set(), through={},
             aplan=None, amode=None, va_pr=pr, t0=0, men=(1000, 1200), cpm=1.0)
    pos = dict(OWN)
    if no_arch:
        pos.pop(ARCH)
    return t, s, lg, pos


def tick(t, s, pos, now, ammo=200, hold=HOLD):
    st = scene(now, dict(pos, **hold), ammo)
    foes = [u for u in st["units"] if u["side"] == "E"]
    return V._attack(t, st, s, VM, foes, set(), now)


def archer_name(out):
    g = next((g for g in out if ARCH in g["units"]), None)
    return g["name"] if g else ""


def archer(out):
    return next((g for g in out if ARCH in g["units"]), None)


def logs(lg, key):
    return [x for x in lg if key in x]


try:
    # ---------------------------------------------------------------- 1. below 0.8: the assault waits, then goes
    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 10)
    check("before the go clock (10 s): no go, no prep line", not s["go"] and not logs(lg, "VIL4D prep"), lg[-3:])
    o60 = tick(t, s, pos, 60)
    check("go due at 60 s, pr 0.5: the assault waits (no go)", s["go"] is False, s["go"])
    check("prep start line, one, with the ratio", len(logs(lg, "VIL4D prep: start")) == 1
          and "0.50" in logs(lg, "VIL4D prep: start")[0], logs(lg, "VIL4D prep"))
    g60 = archer(o60)
    check("the missile unit is tasked on a gap holder during prep", g60 is not None and g60["name"].endswith("prep shoot")
          and g60.get("task") == "attack" and str(g60.get("target", "")).startswith("E1."), g60)
    check("the shot order keeps its own range (keep_range_m)", g60 is not None and g60.get("keep_range_m", 0) > 0, g60)
    tick(t, s, pos, 100)
    check("40 s into prep: still waiting", s["go"] is False)
    tick(t, s, pos, 119)
    check("59 s into prep: still waiting", s["go"] is False)
    tick(t, s, pos, 120)
    check("60 s passed: the assault goes", s["go"] is True)
    check("one end line, naming the 60 s", len(logs(lg, "VIL4D prep: end")) == 1
          and "60 s passed" in logs(lg, "VIL4D prep: end")[0], logs(lg, "VIL4D prep"))
    tick(t, s, pos, 125)
    tick(t, s, pos, 130)
    check("one start and one end per battle", len(logs(lg, "VIL4D prep")) == 2, logs(lg, "VIL4D prep"))
    check("after the go the prep order is gone", not archer_name(tick(t, s, pos, 135)).endswith("prep shoot"))

    # ---------------------------------------------------------------- 2. 0.8 and more: unchanged
    t, s, lg, pos = fresh(0.8)
    tick(t, s, pos, 60)
    check("pr 0.80: the go comes at 60 s as before, no prep line", s["go"] is True and not logs(lg, "VIL4D prep"), lg[-2:])
    t, s, lg, pos = fresh(1.1)
    o = tick(t, s, pos, 60)
    check("pr 1.10: the go comes at 60 s, the archer is not on a prep order",
          s["go"] is True and not archer_name(o).endswith("prep shoot"))
    t, s, lg, pos = fresh(0.5, mode="mass")
    tick(t, s, pos, 60)
    check("mode mass (not attrition) with pr 0.5: no prep line", not logs(lg, "VIL4D prep"), logs(lg, "VIL4D prep"))

    # ---------------------------------------------------------------- 3. early ends
    t, s, lg, pos = fresh(0.5, no_arch=True)
    tick(t, s, pos, 60)
    check("no missile units: no wait, no prep lines", s["go"] is True and not logs(lg, "VIL4D prep"), lg[-2:])
    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 60, ammo=0)
    check("no ammunition at the go: no wait", s["go"] is True and not logs(lg, "VIL4D prep: start"), lg[-2:])
    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 60)
    tick(t, s, pos, 80, ammo=0)
    check("ammunition spent during prep: the assault goes at once, end line says so",
          s["go"] is True and "no ammunition" in "".join(logs(lg, "VIL4D prep: end")), logs(lg, "VIL4D prep"))
    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 60)
    tick(t, s, pos, 70, hold=CENTRE)
    check("the gap holders gone during prep: the assault goes at once",
          s["go"] is True and "no gap holders" in "".join(logs(lg, "VIL4D prep: end")), logs(lg, "VIL4D prep"))
    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 60, hold=CENTRE)
    check("no gap holders at the go: no wait", s["go"] is True and not logs(lg, "VIL4D prep"))
    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 60)
    tick(t, s, dict(pos, **{"A1.2": (0, -150)}), 70)
    check("contact during prep: the assault goes at once",
          s["go"] is True and "contact" in "".join(logs(lg, "VIL4D prep: end")), logs(lg, "VIL4D prep"))

    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 60)
    s["va_pr"] = 0.9   # attack_mode re-decides every tick before the go: the ratio rose
    o = tick(t, s, pos, 70)
    check("the ratio rises to 0.8 or more during prep: prep ends, the archer is off its prep order, the go is as before",
          "mode or ratio changed" in "".join(logs(lg, "VIL4D prep: end")) and not archer_name(o).endswith("prep shoot"),
          (logs(lg, "VIL4D prep"), archer_name(o)))
    t, s, lg, pos = fresh(0.5)
    tick(t, s, pos, 60)
    PIN["mode"] = "mass"
    o = tick(t, s, pos, 65)
    check("the mode turns mass during prep: no prep order any more", not archer_name(o).endswith("prep shoot"), archer_name(o))
    PIN["mode"] = "attrition"

    # ---------------------------------------------------------------- 4. switch off = old, pr from the state
    V.VIL4D_PREP_ON = False
    t, s, lg, pos = fresh(0.5)
    o = tick(t, s, pos, 60)
    check("switch off: the go at 60 s as before, no prep line, no prep order",
          s["go"] is True and not logs(lg, "VIL4D prep") and not archer_name(o).endswith("prep shoot"))
    V.VIL4D_PREP_ON = True
    t, s, lg, pos = fresh(None)
    tick(t, s, pos, 60)
    check("no ratio stored (VIL4D_PR_ON off): no prep", s["go"] is True and not logs(lg, "VIL4D prep"))
    t, s, lg, pos = fresh(0.5)
    for now in range(10, 130, 10):
        tick(t, s, pos, now)
    errs = [x for x in lg if "prep error" in x]
    check("full run 10 to 120 s: no prep error line", not errs, errs[:3])
    check("full run: the assault went exactly after the prep", s["go"] is True and len(logs(lg, "VIL4D prep")) == 2)
    check("switch default on, 60 s, 0.8", importlib.reload(V).VIL4D_PREP_ON is True
          and V.VIL4D_PREP_S == 60 and V.VIL4D_PREP_PR == 0.8)
finally:
    V.VIL4D_PREP_ON = True
    V.attack_mode = REAL_MODE

if fails:
    print("RESULT w1_vilprep: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT w1_vilprep: OK (0 errors)")
