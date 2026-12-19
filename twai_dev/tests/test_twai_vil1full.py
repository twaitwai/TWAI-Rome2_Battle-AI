"""test_twai_vil1full.py - VIL1 / ARMY1 fix 16.12. (found in the Attila port, session 20261216_184550; same code here):
the village defence counted only the enemies in sight, took itself for much stronger, went out of the village and the
field step built line groups. Owner rule: TWAI always knows how many units there are, only not where a hidden one
stands. Full Tactician steps on a real Rome II village map, with a control run (switch off = old fault). Without the
map dump the full steps print PASS with SKIP."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_defattack as DA
import twai_fullarmy as FAR
import twai_paths as P
import twai_river as RIV
import twai_tactics as T
import twai_village as V

DB = T.UnitDB(os.path.join(os.path.dirname(os.path.abspath(P.__file__)), "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, kind="inf", visible=True):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0, "men": 160,
            "routing": False, "moving": False, "visible": visible, "ammo": None, "range": None, "general": uid[2:] == "1",
            "width": None, "hidden": False, "under_fire": False, "idle": False, "ctl": True, "spear": kind == "inf"}


def army(c=(0.0, 0.0), shift=0.0):
    """12 own units round c, 12 equal enemies 350 m north, only 6 of them in sight; shift moves the hidden ones."""
    us = [unit("A1.%d" % i, "Rom_General" if i == 1 else "Gre_Hoplites", c[0] + 25 * (i % 4) - 40, c[1] + 25 * (i // 4) - 40,
               "cav" if i == 1 else "inf") for i in range(1, 13)]
    for i in range(1, 13):
        hid = i > 6
        us.append(unit("E1.%d" % i, "Rom_General" if i == 1 else "Gre_Hoplites", c[0] + 30 * i - 180 + (shift if hid else 0),
                       c[1] + 350 + (shift if hid else 0), "cav" if i == 1 else "inf", not hid))
    return {"tick": 8, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tact():
    t = T.Tactician(DB, log=lambda x: None)
    t.battle = {"kind": "field", "ai": "defender"}
    return t


# ---------------------------------------------------------------- the rule
st = army()
seen = [u for u in st["units"] if u["side"] == "E" and u["visible"]]
check("switches on by default", V.VIL1_FULL_ON is True and FAR.ARMY1_ON is True and FAR.ARMY1_ALL_ON is True)
check("all 12 enemies are counted, 6 in sight", len(FAR.all_his(st, seen)) == 12 and len(seen) == 6)
bad = [dict(u, routing=True) if u["id"] == "E1.3" else dict(u, men=0) if u["id"] == "E1.8" else u for u in st["units"]]
check("routing and dead units do not count", len(FAR.all_his({"units": bad}, seen)) == 10)
check("equal armies: village ratio about 1.0", 0.95 < V.power_ratio(tact(), st) < 1.05, V.power_ratio(tact(), st))
check("foot ratio of the counter attack about 1.0", 0.95 < DA.foot_ratio(tact(), st) < 1.05, DA.foot_ratio(tact(), st))


def ratios(shift):
    s, m = army(shift=shift), {"mode": None, "cpm": None, "men": None}
    RIV.army_mode(tact(), s, m)
    return round(V.power_ratio(tact(), s), 3), round(DA.foot_ratio(tact(), s), 3), m["mode"], m["men"]


a, b = ratios(0.0), ratios(500.0)
check("river check counts all his men", a[3] == (1920, 1920), a)
check("moving the hidden units changes nothing: no place leaks into the checks", a == b, (a, b))
FAR.ARMY1_ALL_ON = V.VIL1_FULL_ON = False
check("switches off: the old visible view", FAR.all_his(st, seen) is seen and V.power_ratio(tact(), st) > 1.5
      and DA.foot_ratio(tact(), st) > 1.5, (V.power_ratio(tact(), st), DA.foot_ratio(tact(), st)))
FAR.ARMY1_ALL_ON = V.VIL1_FULL_ON = True

# ---------------------------------------------------------------- full steps on a real village map
MAPS = [x for x in (V.minor_maps(KARTEN) if os.path.isdir(KARTEN) else []) if "roman_minor_city_c" in x[0]]


def battle(full):
    m = V.load(KARTEN, *MAPS[0])
    logs, s = [], army(m.plaza)
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = tuple(m.plaza), (m.plaza[0], m.plaza[1] + 350.0)
    t.plan, t.phase, t.phase_since, t.step_since = {"intent": "x", "posture": "defend"}, "form", 0, 0
    t.roles = {"A1.%d" % i: "general" if i == 1 else "line1" for i in range(1, 13)}
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail, t.gabil.known = {}, True
    V.state(t)["model"] = m
    V.VIL1_FULL_ON = full
    try:
        for tick in (8, 9, 10):
            t.step(dict(s, tick=tick))
    finally:
        V.VIL1_FULL_ON = True
    return V.state(t), logs, [g["name"] for g in t.last_groups], m


if not MAPS:
    print("PASS  SKIP: no Rome II map dump on this PC, the full steps are left out")
else:
    s0, l0, g0, m = battle(False)
    check("control (switch off): the old fault, field fight", s0["mode"] == "field" and s0["ratio"] > 1.5, (s0["mode"], s0["ratio"]))
    check("control: no gap holder", not [n for n in g0 if n.startswith("VIL1 hold")], g0)
    s1, l1, g1, m = battle(True)
    check("fix: village defence at about 1.0", s1["mode"] == "hold" and 0.9 < s1["ratio"] < 1.1, (s1["mode"], s1["ratio"]))
    check("fix: every gap of the map is held (VIL6: by a holder at the gap or at its street block, more on the hot ones)",
          len([n for n in g1 if n.startswith("VIL1 hold ")]) >= len(m.gaps), (g1, [g["name"] for g in m.gaps]))
    check("fix: no line group of the field step", not [n for n in g1 if n.startswith("Line")], g1)
    check("no VIL1 error", not [x for x in l0 + l1 if "VIL1 error" in x])

if fails:
    print("RESULT vil1full: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil1full: OK (0 errors)")
