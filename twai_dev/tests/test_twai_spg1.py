"""test_twai_spg1.py - SPG1 (game test 20261130_151845, battle 3): his mounted general E1.1 at (120, 482) stood 47 to
68 m in front of our spears for a minute and no spears went (twai_spearsongen.py, late pass in Tactician.step, hooks in
free_flank_groups, twai_front2._spread and twai_front2b._flank_fill); GN2 margin (twai_genradius: SU1 cover refused at
106 m). Synthetic scenes, types from twai_units.json, H1 is a stub. Start: python test_twai_spg1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_arbclaim as ACL
import twai_genradius as GR
import twai_spearsongen as SOG
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
T.H1_ON = False           # the stub below stands in for tac.h1
SOG.SPG1_ON = ACL.ARB1_ON = GR.GN2_ON = True
GR.GN2_MARGIN_M = 10.0   # G1 pins the margin (the regression may run with it at 0)
CHECKS = [0]


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.4": ("Gre_Light_Cav", "cav"), "A1.5": ("Aux_Cataphract_1", "cav"),
         "A1.11": ("Gal_Axewarriors", "inf"), "A1.12": ("Rom_Hastati_Early_Allied", "inf"),
         "A1.13": ("Rom_Hastati_Early_Allied", "inf"), "A1.16": ("Gal_Axewarriors", "inf"),
         "E1.1": ("Car_General", "cav"), "E1.3": ("Syr_Greek_Levies", "inf"), "E1.4": ("Syr_Greek_Levies", "inf"),
         "E1.5": ("Gre_Light_Cav", "cav")}
# battle 3 at t=382: our general far behind, spears A1.12 62 m and A1.13 64 m from his general, swordsmen A1.11
BASE = {"A1.1": (-54, 456, 75), "A1.11": (-6, 490), "A1.12": (63, 506), "A1.13": (70, 440),
        "E1.1": (120, 482, 60), "E1.4": (130, 640, 200)}


def unit(uid, x, z, men=150, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0 if
         uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
         "general": uid.endswith(".1"), "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    kw = kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def __init__(self, levels=None):
        self.levels = levels or {}

    def score(self, uid):
        return None

    def level(self, uid):
        return self.levels.get(uid)

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(logs, levels=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 300.0), (200.0, 500.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.4": "hammer_left", "A1.5": "hammer_right", "A1.11": "line2",
               "A1.12": "line2", "A1.13": "line2", "A1.16": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1(levels)
    return t


LINE2 = {"name": "Line 2", "units": ["A1.11", "A1.12", "A1.13"], "task": "move", "to": [20.0, 440.0], "shape": "line"}


def run(ticks, pos=None, kw=None, levels=None, groups=None, t=None, logs=None, move=None):
    """SOG.apply on fresh groups each tick; move(k, pos) may change the scene. Returns (groups per tick, tac, logs)."""
    logs = [] if logs is None else logs
    t = t or tactician(logs, levels)
    out = []
    for k in ticks:
        p = dict(pos or BASE)
        if move:
            p = move(k, p)
        st = scene(k, p, kw)
        t.tick = k
        t.observe(st)
        gs = copy.deepcopy(groups or [LINE2])
        SOG.apply(t, st, gs, t.foes(st))
        out.append(gs)
    return out, t, logs


def spg(gs):
    return sorted(g["units"][0] for g in gs if str(g.get("name")).startswith("Spears on general SPG1"))


# ---- 1 the battle 3 scene: his general 62 to 64 m in front of our spears, value 1.7 with one spear
out, tac, logs = run(range(0, 10))
check("S1 the first 8 s: no spears yet", all(not spg(gs) for gs in out[:8]), [spg(g) for g in out])
g8 = next((g for g in out[8] if "A1.12" in g["units"]), {})
check("S2 after 8 s: the nearest spear unit attacks him at a run (value 1.7 >= 1.5), halt when lost",
      spg(out[8]) == ["A1.12"] and g8.get("target") == "E1.1" and g8.get("task") == "attack"
      and g8.get("run") is True and g8.get("on_target_lost") == "halt", (spg(out[8]), g8))
check("S3 log with distance, time and value",
      any(l.startswith("SPG1: A1.12 attacks his general E1.1 (62 m from our foot for 8 s, value 1.7)") for l in logs), logs)
check("S4 the swordsmen A1.11 are never sent", all("A1.11" not in spg(gs) for gs in out), [spg(g) for g in out])
check("S5 the job holds next tick (no churn, no second unit), ARB1 claim SPG1", spg(out[9]) == ["A1.12"]
      and sum(1 for l in logs if "attacks his" in l) == 1 and (ACL.claim_of(tac, "A1.12", 9) or {}).get("src") == "SPG1",
      (logs, ACL.claim_of(tac, "A1.12", 9)))

# ---- 2 a stronger general needs two spear units; with an escort rider the value stays bad
out, tac, logs = run(range(0, 9), pos=dict(BASE, **{"E1.1": (120, 482, 100)}))
check("S6 one spear not enough (1.0): two go (2.5)", spg(out[8]) == ["A1.12", "A1.13"], (spg(out[8]), logs))
out, tac, logs = run(range(0, 9), pos=dict(BASE, **{"E1.1": (120, 482, 100), "E1.5": (125, 490, 60)}))
check("S7 bad value with his escort (1.45 with two): no spears", not spg(out[8])
      and any(l.startswith("SPG1: no spears on E1.1 (value 1.4") for l in logs), logs)

# ---- 3 in melee with our rider: at once, no 8 s wait
out, tac, logs = run(range(0, 2), pos=dict(BASE, **{"A1.4": (120, 470, 100)}))
check("S8 his general in melee with A1.4: spears at once", bool(spg(out[0])) and any("in melee with A1.4" in l
                                                                                      for l in logs), logs)

# ---- 4 approach not through another enemy front, not out of a melee
out, tac, logs = run(range(0, 9), pos=dict(BASE, **{"A1.12": (20, 520), "E1.3": (60, 505, 200)}))
check("S9 enemy foot on the way of A1.12: A1.13 goes instead", spg(out[8]) == ["A1.13"], (spg(out[8]), logs))
out, tac, logs = run(range(0, 9), pos=dict(BASE, **{"E1.3": (63, 525, 200)}))
check("S10 A1.12 in melee with E1.3 is not taken", "A1.12" not in spg(out[8]) and spg(out[8]) == ["A1.13"], spg(out[8]))
claude = [dict(LINE2, units=["A1.11", "A1.13"]), {"name": "Claude: hold", "units": ["A1.12"], "task": "halt"}]
out, tac, logs = run(range(0, 9), groups=claude)
check("S11 a spear under a Claude directive is not taken", "A1.12" not in spg(out[8]), spg(out[8]))

# ---- 5 the job ends when he rides off (no chase across the map)
out, tac, logs = run(range(0, 12), move=lambda k, p: dict(p, **{"E1.1": (120, 482 if k < 10 else 640, 60)}))
check("S12 he rides 150 m off: the job ends, logged", not spg(out[10]) and any(
    l.startswith("SPG1: A1.12 on E1.1 ends (E1.1 ") for l in logs), logs)

# ---- 6 switch off and siege: nothing
SOG.SPG1_ON = False
out, tac, logs = run(range(0, 9))
off_ok = not spg(out[8]) and not any("SPG1" in l for l in logs)
SOG.SPG1_ON = True
t = tactician([])
t.siege_def = lambda: True
out, tac, logs = run(range(0, 9), t=t, logs=[])
check("S13 switch off, and a walled siege: no spears (siege rules unchanged)", off_ok and not spg(out[8]), spg(out[8]))

# ---- 7 Free flank and H2b: spears first against riders
logs = []
t = tactician(logs)
st = scene(5, dict(BASE, **{"A1.4": (120, 470, 100), "E1.3": (0, 600, 200), "A1.16": (10, 580)}))
t.observe(st)
by = st["by_id"]
pool = [by["E1.1"], by["E1.3"]]
check("F1 a non-spear leaves the rider to an idle spear", SOG.flank_pool(t, st, by["A1.11"], pool,
      [by["A1.11"], by["A1.12"]], set()) == [by["E1.3"]] and any("leaves rider E1.1 to the spears A1.12" in l
                                                                   for l in logs), logs)
check("F2 a spear takes the rider first; no spear free: pool unchanged",
      SOG.flank_pool(t, st, by["A1.12"], pool, [by["A1.11"], by["A1.12"]], set()) == [by["E1.1"]]
      and SOG.flank_pool(t, st, by["A1.11"], pool, [by["A1.11"]], set()) == pool)
check("F3 H2b flank fill: spears first against a rider", SOG.prefer(t, [(by["A1.11"], 0), (by["A1.12"], 1)], by["E1.1"])
      == [(by["A1.12"], 1)] and SOG.prefer(t, [(by["A1.11"], 0)], by["E1.3"]) == [(by["A1.11"], 0)])

# ---- 8 H2 never redirects a helper while the rider fight it was sent to goes on
st = scene(5, dict(BASE, **{"A1.4": (130, 655, 60), "A1.16": (100, 640)}))
t.observe(st)
flank = {"name": "Flank A1.16", "units": ["A1.16"], "task": "attack", "target": "E1.4"}
check("H1 helper on E1.4 that fights our rider A1.4: kept", SOG.keeps(t, st, flank)
      and any("H2 keeps A1.16 on E1.4 (in melee with our rider A1.4)" in l for l in logs), logs)
st2 = scene(6, dict(BASE, **{"A1.13": (130, 655), "A1.16": (100, 640)}))
st3 = scene(7, dict(BASE, **{"A1.13": (120, 470), "A1.16": (100, 640)}))
check("H2 helper on foot fighting our foot: H2 may redirect; on his rider fighting our foot: kept",
      not SOG.keeps(t, st2, flank) and SOG.keeps(t, st3, dict(flank, target="E1.1")))

# ---- 9 a losing rider falls back behind our spears
pos = dict(BASE, **{"A1.4": (120, 470, 60)})
out, tac, logs = run(range(0, 2), pos=pos, levels={"A1.4": 3})
fb = next((g for g in out[0] if g.get("name") == "Fall back SPG1 A1.4"), None)
check("R1 losing A1.4 (H1 level 3) on E1.1: falls back behind the spears", fb is not None and fb.get("run") is True
      and any(l.startswith("SPG1: A1.4 losing against E1.1 falls back behind the spears A1.13") for l in logs), logs)
p, s, e = (fb or {}).get("to") or (0, 0), BASE["A1.13"], BASE["E1.1"]
check("R2 the point is behind the spears, far side from E1.1",
      ((p[0] - e[0]) ** 2 + (p[1] - e[1]) ** 2) ** 0.5 > ((s[0] - e[0]) ** 2 + (s[1] - e[1]) ** 2) ** 0.5 + 20, p)
out, tac, logs = run(range(0, 2), pos=dict(BASE, **{"A1.5": (120, 470, 60)}), levels={"A1.5": 3})
check("R3 a slower rider (5.6 vs 6.0 m/s) does not turn its back", not any(
    g.get("name") == "Fall back SPG1 A1.5" for g in out[0]), logs)
out, tac, logs = run(range(0, 2), pos=pos)
check("R4 not losing: no fall back", not any(str(g.get("name")).startswith("Fall back") for g in out[0]))
out, tac, logs = run(range(0, 8), levels={"A1.4": 3},
                     move=lambda k, p: dict(p, **{"A1.4": (120, 470, 60) if k < 3 else (51, 424, 60)}))
check("R5 at the point: over, no new fall back during the rest",
      any(l.startswith("SPG1: A1.4 fall back over (behind the spears)") for l in logs)
      and sum(1 for l in logs if "falls back behind" in l) == 1, logs)

# ---- 10 GN2: a few metres over the 100 m limit are allowed (B3 3308: SU1 cover refused at 106 m)
logs = []
t = tactician(logs)
st = scene(5, {"A1.1": (0, 0, 75), "A1.12": (0, 70)})
t.observe(st)
h = GR.home(t, st)
ok106 = GR.start_ok(t, st, st["by_id"]["A1.1"], (h[0] + 106.0, h[1]), [], "SU1 cover for A1.13")
ok115 = GR.start_ok(t, st, st["by_id"]["A1.1"], (h[0] + 115.0, h[1]), [], "SU1 cover for A1.14")
check("G1 106 m: allowed and logged, 115 m: refused", ok106 is True and ok115 is False
      and any(l.startswith("GN2: SU1 cover for A1.13 allowed: 106 m from his place, within the 10 m margin") for l in logs),
      logs)

print("%d checks, %d failed" % (CHECKS[0], len(fails)))
print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
