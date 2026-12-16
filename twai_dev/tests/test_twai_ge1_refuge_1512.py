"""test_twai_ge1_refuge_1512.py - GE1 fix 15.12. (game test 20261215_083702, village battle): 08:48:14 "GE1: general A2.1
rides from E1.17 (as fast as he or faster) to own foot A1.13, 163 m". His "own foot" was the other lone general; 42 s
later "counter-charges E1.17 (no own foot within 250 m)" and "stays in melee (alone)" until the end, men 100 to 47.
Fix: twai_genescape._foot (the one place GE1, GE2 and GE3 take the refuge from) skips every general (switch
GE1_REFUGE_ON). A lone foot unit stays a refuge (it fights); a real foot unit is taken as before.
The scene (numbers chosen): general A1.1 at (60,-120), the faster light rider E1.6 rides at him from the north
(8 m per tick), the other general A1.13 (a foot unit with the general flag) 163 m behind him, own line units far away.
All full-step checks run Tactician.step. The guards fail with GE1_REFUGE_ON False (run the file with "off").
Start: python twai_dev\\tests\\test_twai_ge1_refuge_1512.py [off]"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os
import sys

import twai_genescape as GE
import twai_genfight as GX
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SWITCH = "off" not in sys.argv[1:]
fails, done = [], []
T.H1_ON = False
OLD = (GE.GE1_ON, GX.GE2_ON, GE.GE1_REFUGE_ON)
GE.GE1_ON = GX.GE2_ON = True


def check(name, ok, info=""):
    done.append(name)
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)[:300]))
    if not ok:
        fails.append(name)


TY = {"A1.1": ("Rom_General", "cav"), "A1.13": ("Rom_Principes_Early_Allied", "inf"),
      "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.2": ("Gal_Axewarriors", "inf"),
      "A2.1": ("Rom_Principes_Early_Allied", "inf"), "A1.9": ("Rom_Principes_Early_Allied", "inf"),
      "A1.10": ("Rom_Principes_Early_Allied", "inf"), "E1.6": ("Gre_Light_Cav", "cav"),
      "E1.2": ("Gre_Bronze_Shield_Pike", "inf")}


def unit(uid, x, z, men=100, general=None):
    typ, kind = TY[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": (uid in ("A1.1", "A1.13") if general is None else general), "width": None,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, flags=None):
    us = [unit(k, *v, general=(flags or {}).get(k)) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (20.0, -60.0), (20.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line2", "A1.13": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


POS = {"A1.1": (60, -120), "A1.13": (60, -283), "A1.2": (-400, -20), "E1.6": (60, 40), "E1.2": (-150, 300)}


def play(extra=None, flags=None, switch=True, ticks=14):
    """Tactician.step over `ticks` ticks, E1.6 closing 8 m per tick; [(tick, final group of A1.1)] and the logs."""
    GE.GE1_REFUGE_ON = switch and SWITCH
    logs = []
    t = tactician(logs)
    out = []
    for k in range(ticks):
        pos = dict(POS, **(extra or {}))
        pos["E1.6"] = (60, 40 - 8 * k)
        st = scene(k, pos, flags)
        st["by_id"]["E1.6"]["moving"] = True
        t.step(st)
        out.append((k, copy.deepcopy(next((g for g in t.last_groups if "A1.1" in g["units"]), {}))))
    return out, logs, t


def foot_ids(extra=None, flags=None, switch=True, chaser=(60, -60)):
    GE.GE1_REFUGE_ON = switch and SWITCH
    logs = []
    t = tactician(logs)
    st = scene(0, dict(POS, **dict(extra or {}, **{"E1.6": chaser})), flags)
    t.tick = 0
    t.observe(st)
    return sorted(a["id"] for a, _c in GE._foot(t, st, st["by_id"]["A1.1"], st["by_id"]["E1.6"]))


check("1 defaults: GE1_REFUGE_ON on, GE1 on, GE2 on", OLD[2] is True and OLD[0] is True)
check("2 _foot: the other general (foot, 163 m) is no candidate", foot_ids() == [], foot_ids())
check("3 _foot switch off: he is (the old rule, the bug)", foot_ids(switch=False) == ["A1.13"], foot_ids(switch=False))
check("4 _foot: a general known only by its id ('.1' of the other army, no flag) is no candidate either",
      foot_ids({"A2.1": (60, -300)}, {"A2.1": False}) == [], foot_ids({"A2.1": (60, -300)}, {"A2.1": False}))
check("5 _foot: the same unit without the general flag is a plain foot unit and a candidate",
      foot_ids(flags={"A1.13": False}) == ["A1.13"], foot_ids(flags={"A1.13": False}))
check("6 _foot: a real foot unit stays a candidate next to the lone general (A1.3 at 175 m)",
      foot_ids({"A1.3": (60, -295)}) == ["A1.3"], foot_ids({"A1.3": (60, -295)}))

out, lo, _t = play()
last = out[-1][1]
check("7 full step, lone general only: GE2 counter-charge on E1.6 (an attack), no ride to A1.13",
      last.get("name") == "General GE2 counter-charge" and last.get("task") == "attack" and last.get("target") == "E1.6", last)
check("8 logged: counter-charges E1.6 (chaser faster, no own foot within 250 m)",
      any("GE1: A1.1 counter-charges E1.6 (chaser faster, no own foot within 250 m)" in x for x in lo), lo[:4])
check("9 never logged: 'rides from E1.6 ... to own foot A1.13'", not any("to own foot A1.13" in x for x in lo), lo)
check("10 no GE1 move to a point behind A1.13 at any tick",
      not any(g.get("task") == "move" and g.get("name") == "General escapes GE1" for _k, g in out), [g["name"] for _k, g in out])
oo, lo0, _t = play(switch=False)
check("11 switch off: he rides to own foot A1.13 (the bug of the game test is reproduced)",
      oo[-1][1].get("name") == "General escapes GE1" and any("to own foot A1.13, 163 m" in x for x in lo0), (oo[-1][1], lo0[:3]))
ticks_on = [k for k, g in out if g.get("name") != "General GE3 holds"][:1]
ticks_off = [k for k, g in oo if g.get("name") != "General GE3 holds"][:1]
check("12 the reaction time is the same: the same tick starts the escape or the counter-charge",
      ticks_on == ticks_off and ticks_on, (ticks_on, ticks_off))
out2, lo2, _t = play({"A1.3": (60, -295)})
g2 = out2[-1][1]
check("13 a real foot unit A1.3 (175 m) next to the lone general: he rides to A1.3 (logged), not to A1.13",
      g2.get("name") == "General escapes GE1" and any("to own foot A1.3" in x for x in lo2)
      and not any("to own foot A1.13" in x for x in lo2), (g2, lo2[:3]))
check("14 the ride point lies behind A1.3 (z below 295, behind it), not at A1.13",
      g2.get("to") and g2["to"][1] < -295.0, g2.get("to"))
oo2, lo3, _t = play({"A1.3": (60, -295)}, switch=False)
check("15 switch off with A1.3 at 175 m: the nearer general A1.13 (163 m) still wins (what the owner saw)",
      any("to own foot A1.13" in x for x in lo3), lo3[:3])
out3, lo4, _t = play(flags={"A1.13": False})
check("16 the same scene with A1.13 a plain foot unit: he rides to it (regression guard of the refuge)",
      out3[-1][1].get("name") == "General escapes GE1" and any("to own foot A1.13" in x for x in lo4), (out3[-1][1], lo4[:3]))
check("17 no error line in any run", not any("error" in x.lower() for x in lo + lo0 + lo2 + lo4), [x for x in lo if "error" in x.lower()])
t_cost = tactician([])
st_c = scene(0, dict(POS, **{"A1.3": (60, -295)}))
t_cost.tick = 0
t_cost.observe(st_c)


def costs(sw):
    GE.GE1_REFUGE_ON = sw and SWITCH
    return {a["id"]: round(c, 1) for a, c in GE._foot(t_cost, st_c, st_c["by_id"]["A1.1"], st_c["by_id"]["E1.6"])}


cost_on, cost_off = costs(True), costs(False)
check("18 a lone candidate (A1.3: no other foot unit within 250 m, the general does not count) costs GE1_SPEAR_M more with the "
      "switch; nothing else changes its cost", cost_on.get("A1.3") == cost_off.get("A1.3") + GE.GE1_SPEAR_M
      and "A1.13" not in cost_on and "A1.13" in cost_off or not SWITCH, (cost_on, cost_off))
# a grouped unit beats a nearer lone unit: A1.3 lone at 150 m (cost 150 + 60), A1.9 with the mate A1.10 at 191 m (cost 191)
t_g = tactician([])
st_g = scene(0, dict(POS, **{"A1.3": (-90, -120), "A1.9": (200, -250), "A1.10": (230, -270), "A1.13": (-300, -300)}),
             {"A1.13": False})
t_g.tick = 0
t_g.observe(st_g)


def first(sw):
    GE.GE1_REFUGE_ON = sw and SWITCH
    c = sorted(GE._foot(t_g, st_g, st_g["by_id"]["A1.1"], st_g["by_id"]["E1.6"]), key=lambda x: x[1])
    return [(a["id"], round(k)) for a, k in c]


on_c, off_c = first(True), first(False)
check("19 a unit with a foot mate within 250 m is taken before a nearer lone unit (A1.9 191 before A1.3 150 + 60)",
      on_c[0][0] == "A1.9" and off_c[0][0] == "A1.3" or not SWITCH, (on_c, off_c))
check("20 a lone unit stays a candidate when it is the only one (never 'no foot' only because it stands alone)",
      [x[0] for x in on_c] and "A1.3" in [x[0] for x in on_c] and foot_ids({"A1.3": (60, -295)}) == ["A1.3"], on_c)
check("21 the mate must be a foot unit that is no general: a lone unit with only the general or a rider next to it is lone",
      not GE._mate(t_g, st_g, st_g["by_id"]["A1.3"], set()) and GE._mate(t_g, st_g, st_g["by_id"]["A1.9"], set()), None)

GE.GE1_ON, GX.GE2_ON, GE.GE1_REFUGE_ON = OLD
print("%d checks, %d failed" % (len(done), len(fails)))
sys.exit(len(fails))
