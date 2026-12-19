"""test_twai_vil1.py - VIL1: village and fort battles (twai_village.py): gaps of a minor_* map, the map pick, defence
with 1 to 2 pikes or hoplites per gap (settlement.10), attack by mass on all gaps at once or by quality through one
gap, fight in the open with a mass advantage (settlement.11, common.10), level easy start plan; walled sieges and field
battles unchanged, switch off restores today. Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_vil1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_vilseal").VIL8_ON = False   # VIL8 pin 19.12.: measures VIL1's own deal (1 to 2 holders per gap, the spare) on its hand-made gaps; VIL8 seals wide gaps since 19.12. (test_twai_vil8)
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12. (owner: all ratios from stats): the hold branch scene (power under 1.3); on stats it fights in the open (see the STR1b flip list)
__import__("twai_spearblock").SPR1_ON = False   # SPR1 pin 19.12.: measures VIL1's own gap fight alone; spear blockers hold since SPR1 (test_twai_spr1)
import json
import math
import os
import tempfile
import threading
import types

import twai_arbclaim as AC
import twai_localplan as LP
import twai_paths as P
import twai_tactics as T
import twai_village as V
import twai_vilthreat as VT

VT.VIL6_ON = False   # VIL6 (17.12.) replaces the deal of this file for VIL1 (one holder per gap, pikes and hoplites second): test_twai_vil6

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
V.VIL4D_ON = False   # VIL4d pinned off: section 4 measures the old mass rule (one unit on every gap); test_twai_vil4d tests VIL4d
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOPL, SPEAR, SWORD = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Car_Libyan_Spears", "3c_Ala_Alani_Axemen"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PIKE, "inf"), "A1.3": (PIKE, "inf"), "A1.4": (HOPL, "inf"),
         "A1.5": (HOPL, "inf"), "A1.6": (SPEAR, "inf"), "A1.7": (SWORD, "inf"), "A1.8": ("3c_Aux_Archers", "ranged"),
         "A1.9": ("3c_Ala_Armoured_Steppe_Lancers", "cav"), "A1.10": (HOPL, "inf")}
for _i in range(1, 11):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied" if _i % 2 else SWORD, "inf")
OWN = ["A1.%d" % i for i in range(1, 11)]
HOLDERS = ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7", "A1.10")


def unit(uid, x, z, typ=None, men=150):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ or t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 20 if uid == "A1.8" else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, types_=None, men=None):
    types_, men = types_ or {}, men or {}
    us = [unit(k, x, z, types_.get(k), men.get(k, 150)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def square(c, r):
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def fake_model(gaps, centre=(0.0, 0.0), zone_r=220.0, tile="settlement_test/test_minor_city_a"):
    """A village model by hand: gaps [(x, z, width)], a street from each entry to a knot inside, deployment zones."""
    m = V.VillageModel.__new__(V.VillageModel)
    m.tile, m.size, m.houses, m.plaza, m.plaza_r = tile, "minor_a", [], centre, 20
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


GAPS4 = [(0, 150, 40), (150, 0, 20), (0, -150, 20), (-150, 0, 20)]
VM = fake_model(GAPS4)


def tactician(ai="defender", logs=None, kind="siege", bt="settlement_unfortified", model=VM):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend" if ai == "defender" else "attack"}
    t.roles = {"A1.1": "general", "A1.8": "missile", "A1.9": "hammer_left"}
    t.roles.update({u: ("line1" if i % 2 else "line2") for i, u in enumerate(HOLDERS)})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": ai, "battle_type": bt} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if model is not None:
        V.state(t)["model"] = model
    return t


def by_unit(t):
    return {x: g for g in t.last_groups for x in g["units"]}


def sig(t):
    return json.dumps(sorted(t.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)


def vil(t):
    return [g for g in t.last_groups if g["name"].startswith("VIL1 ")]


def holders_of(t):
    """{gap name: [uid]} from the VIL1 hold groups."""
    out = {}
    for g in vil(t):
        p = g["name"].split()
        if p[1] == "hold":
            out.setdefault(" ".join(p[2:4]), []).append(g["units"][0])
    return out


# ---------------------------------------------------------------- 1. village model, gaps, map pick (old D1)
try:
    karten = P.data_path(P.game_dir(), "twai_karten")
    mm = V.minor_maps(karten)
    real = [V.load(karten, tl, sz) for tl, sz in mm]
except Exception as ex:  # noqa
    mm, real = [], []
check("real minor_* maps (map dump): 28 load, each with 5 or more gaps, a ring and the defender zone",
      (not mm) or (len(real) == 28 and all(len(m.gaps) >= 5 and len(m.ring) >= 3 and m.def_zone is not None
                                           and not m.walled for m in real)),
      [(m.tile, len(m.gaps), m.def_zone) for m in real if len(m.gaps) < 5 or m.def_zone is None])
names = sorted(g["name"] for g in VM.gaps)
north = next(g for g in VM.gaps if g["name"] == "North gap")
check("gaps from the entries: named by direction, width from the street, out points away, ring inside/outside",
      names == ["East gap", "North gap", "South gap", "West gap"] and round(north["width"]) == 40
      and north["out"][1] > 0.99 and VM.is_inside(0, 0) is True and VM.is_inside(0, 300) is False, (names, north))
mg = fake_model([(0, 150, 10), (20, 150, 10), (150, 0, 20), (0, -150, 20), (-150, 0, 20)])
check("entries closer than VIL1_MERGE_M are one gap (wider by their spread)",
      len(mg.gaps) == 4 and round(next(g for g in mg.gaps if g["name"] == "North gap")["width"]) == 30,
      [(g["name"], g["width"]) for g in mg.gaps])
far = fake_model([(300 + x, z, w) for x, z, w in GAPS4], centre=(300.0, 0.0), tile="settlement_test/far_minor")
twin = fake_model(GAPS4 + [(106, 106, 20)], tile="settlement_test/twin_minor")
dfd = [(-40, 20), (0, 30), (40, 20), (-20, -20), (20, -20)]
att = [(-60, 400), (0, 400), (60, 400), (120, 400)]
b1, txt1 = V.pick([VM, far], dfd, att)
b2, txt2 = V.pick([VM, twin], dfd, att)
check("map pick: deployment zones and ring decide; another layout as good: no map (field step), log text",
      b1 is VM and b2 is None and "too close" in txt2 and "units in their zone 100 %" in txt1, (txt1, txt2))

# ---------------------------------------------------------------- 2. defence: block the gaps (settlement.10, old D2)
check("holder order pikes, hoplites, spears, swords; archers, riders and the general hold no gap",
      [V.holder_rank(tactician(), unit(u, 0, 0)) for u in ("A1.2", "A1.4", "A1.6", "A1.7", "A1.8", "A1.9", "A1.1")]
      == [0, 1, 2, 3, None, None, None])
DEF = {"A1.1": (0, -20), "A1.2": (-30, 0), "A1.3": (-10, 0), "A1.4": (10, 0), "A1.5": (30, 0), "A1.6": (-30, -15),
       "A1.7": (-10, -15), "A1.8": (10, -15), "A1.9": (30, -15), "A1.10": (0, 15)}
ENEMY_N = {"E1.%d" % i: (-200 + 40 * i, 450 if i < 9 else 350) for i in range(1, 11)}
ENEMY_N["E1.9"], ENEMY_N["E1.10"] = (330, 120), (360, 60)      # two of his units at the east gap
lg = []
t = tactician(logs=lg)
t.step(scene(10, dict(DEF, **ENEMY_N)))
hd = holders_of(t)
g = by_unit(t)
ranks = {u: V.holder_rank(t, unit(u, 0, 0)) for us in hd.values() for u in us}
check("hold (power < 1.5, owner 09.12.: 1.5 on stats ratios): every gap 1 to 2 holders, pikes and hoplites first, the second only pikes or hoplites",
      sorted(hd) == ["East gap", "North gap", "South gap", "West gap"] and all(1 <= len(v) <= 2 for v in hd.values())
      and all(ranks[v[1]] <= 1 for v in hd.values() if len(v) == 2) and set(ranks.values()) <= {0, 1}
      and any(x.startswith("VIL1: village defence, power") for x in lg), (hd, ranks))
check("the most threatened gap (north, his main army) gets a pike and the second holder",
      len(hd.get("North gap", [])) == 2 and V.holder_rank(t, unit(hd["North gap"][0], 0, 0)) == 0, hd)
spot = g[hd["West gap"][0]]
check("holders stand just inside their gap and face out",
      V._d(spot["to"], (-150 + V.VIL1_HOLD_IN_M, 0)) < 2.0 and spot["face"][0] < -150, spot)
# VIL7 pin (owner 17.12. Q3, city Z13z11f): the general no longer stands at the centre but one block behind the fight, SIEGE_BB_GEN_M
# (45 m) behind the main gap on the way to the plaza (here (0, 105) for the North gap at (0, 150)); the missiles stand as before
check("general one block behind the main gap (VIL7), missiles behind a threatened gap, spare and riders wait as reserve (common.10)",
      g["A1.1"]["name"] == "VIL1 general A1.1" and V._d(g["A1.1"]["to"], (0, 105)) < 5
      and g["A1.8"]["name"].startswith("VIL1 missiles ") and g["A1.7"]["name"] == "VIL1 reserve A1.7"
      and g["A1.9"]["name"] == "VIL1 riders A1.9", {u: g[u]["name"] for u in ("A1.1", "A1.7", "A1.8", "A1.9")})
check("arbiter: every VIL1 unit holds a claim of class task (src VIL1)",
      all((AC.claim_of(t, u) or {}).get("src") == "VIL1" and (AC.claim_of(t, u) or {}).get("cls") == "task"
          for u in OWN), {u: AC.claim_of(t, u) for u in OWN})
moved = dict(DEF, **{k: (-450, z - 400) for k, (x, z) in ENEMY_N.items()})   # he swings to the west
t.step(scene(11, moved))
check("the holder plan is fixed once: he swings to the west, nobody changes gap", holders_of(t) == hd,
      (holders_of(t), hd))
w0 = hd["West gap"][0]
st = scene(12, dict(moved, **{"E1.1": (-160, 5)}), men={w0: 0})
lg2 = []
t.log = lg2.append
t.step(st)
h2 = holders_of(t)
check("a gap whose holder fell gets the spare (logged)",
      h2.get("West gap") and w0 not in h2["West gap"] and any("are gone" in x for x in lg2), (h2, lg2))
t = tactician()
t.step(scene(10, dict(DEF, **ENEMY_N)))
hd = holders_of(t)
fight = dict(DEF, **ENEMY_N)
n0 = hd["North gap"][0]
fight[n0] = (0, 146)
fight["E1.1"] = (5, 165)                    # at his gap
fight["E1.2"] = (0, -40)                    # broke in, far from every gap
t.step(scene(11, fight))
g = by_unit(t)
check("a holder fights only the enemy at its gap; the reserve attacks the one who broke into the ring",
      g[n0]["task"] == "attack" and g[n0]["target"] == "E1.1" and g["A1.7"]["task"] == "attack"
      and g["A1.7"]["target"] == "E1.2", (g[n0], g["A1.7"]))

# ---------------------------------------------------------------- 3. mass advantage: fight in the open (settlement.11)
lg = []
t = tactician(logs=lg)
t.anchor = (0.0, 0.0)
t.step(scene(10, dict(DEF, **{"E1.1": (0, 450), "E1.2": (40, 450)})))
check("power >= 1.5 (common.10 field check, owner 09.12.: 1.5 on stats ratios): no VIL1 group, the anchor goes in front of the houses to the enemy",
      not vil(t) and V.state(t)["mode"] == "field" and t.anchor[1] > VM.ring_r
      and any("fight in the open in front of the houses" in x for x in lg), (t.anchor, [x for x in lg if "VIL1" in x]))

# ---------------------------------------------------------------- 4. attack: mass on all gaps or quality through one (D3)
ATT = {u: (-120 + 25 * i, -420) for i, u in enumerate(OWN)}
INSIDE = {"E1.%d" % i: (-50 + 20 * i, 10) for i in range(1, 7)}
lg = []
t = tactician(ai="attacker", logs=lg)
t.step(scene(10, dict(ATT, **INSIDE)))
gp = {}
for x in vil(t):
    p = x["name"].split()
    if p[-1] == "stage":
        gp.setdefault(" ".join(p[1:3]), []).append(x["units"][0])
check("mass (more men, quality even): foot on all four gaps, staged outside, nobody goes before the others",
      V.state(t)["amode"] == "mass" and sorted(gp) == ["East gap", "North gap", "South gap", "West gap"]
      and not V.state(t)["go"] and any("mass on 4 gaps at once" in x for x in lg), (gp, lg))
st_ = {u: tuple(by_unit(t)[u]["to"]) for us in gp.values() for u in us}
ready = dict(INSIDE, **{u: p for u, p in st_.items()})
ready.update({u: ATT[u] for u in OWN if u not in st_})
t.step(scene(12, ready))
check("all gap groups go at once when all stand ready, then through their gap",
      V.state(t)["go"] and all(by_unit(t)[u]["name"].endswith("through") for u in st_)
      and any(x.startswith("VIL1: all gap groups go at once (all ready)") for x in lg), [x["name"] for x in vil(t)])
QT = {u: PIKE for u in OWN if u not in ("A1.1", "A1.8", "A1.9")}
QIN = {"E1.%d" % i: (-200 + 70 * i, 40 if i % 2 else -40) for i in range(1, 10)}
QIN.update({"E1.1": (0, -140), "E1.2": (-20, -120), "E1.3": (140, 10), "E1.4": (0, 120), "E1.5": (20, 120),
            "E1.6": (-120, 30), "E1.7": (-110, -20), "E1.8": (100, 40), "E1.9": (110, -40)})
mq = fake_model([(0, 150, 20), (150, 0, 20), (0, -150, 20), (-150, 0, 20)])
lg = []
t = tactician(ai="attacker", logs=lg, model=mq)
t.step(scene(10, dict({u: ATT[u] for u in OWN if u in ("A1.1", "A1.2", "A1.3", "A1.8", "A1.9")}, **QIN),
             types_=QT))
gq = {" ".join(x["name"].split()[1:3]) for x in vil(t) if x["name"].endswith("stage")}
check("quality (fewer men, better): all foot through the one gap with the fewest of his men",
      V.state(t)["amode"] == "quality" and len(gq) == 1 and any("quality through the" in x for x in lg), (gq, lg))
lg = []
t = tactician(ai="attacker", logs=lg)
t.step(scene(10, dict(ATT, **{k: (x, z + 500) for k, (x, z) in INSIDE.items()})))
check("he came out of the village: the field step leads (no VIL1 group, logged)",
      not vil(t) and any("he came out" in x for x in lg), [x for x in lg if "VIL1" in x])

# ---------------------------------------------------------------- 5. walled sieges, field battles, switch off
w = tactician()
w.city = types.SimpleNamespace(walled=True, inside=object(), pieces=[1], tile="t")
check("walled siege (city map with a wall ring): VIL1 is out, nothing claimed",
      not V.village(w) and V.groups(w, scene(10, dict(DEF, **ENEMY_N)), [], set()) == [] and not V.state(w)["mine"])


def run(kind, on, ai="defender", bt="settlement_unfortified", pos=None, model=VM):
    V.VIL1_ON = on
    try:
        tt = tactician(ai=ai, kind=kind, bt=bt, model=model)
        for k in (10, 11, 15):
            tt.step(scene(k, pos or dict(DEF, **ENEMY_N)))
        return sig(tt)
    finally:
        V.VIL1_ON = True


check("field battle: the same groups with VIL1 on and off (defender and attacker)",
      run("field", True, bt="land_normal") == run("field", False, bt="land_normal")
      and run("field", True, "attacker", "land_normal", dict(ATT, **INSIDE))
      == run("field", False, "attacker", "land_normal", dict(ATT, **INSIDE)) and "VIL1" not in run("field", True))
n0 = threading.active_count()
off = run("siege", False)
today = run("siege", True, model=None)     # no village model: the field step as before VIL1
check("switch off: a village battle plays as today (as without a village model), no VIL1 group, no loader thread",
      "VIL1" not in off and off == today and "VIL1 " in run("siege", True) and threading.active_count() == n0,
      off[:200])
broken = tactician(logs=lg)
V.state(broken)["model"] = types.SimpleNamespace(gaps=[{"name": "x"}], tile="t")
u0 = {"X"}
check("an error inside VIL1 is caught: log line, no group, used unchanged",
      V.groups(broken, scene(10, dict(DEF, **ENEMY_N)), broken.foes(scene(10, dict(DEF, **ENEMY_N))), u0) == []
      and u0 == {"X"} and any(x.startswith("VIL1 error:") for x in lg))

# ---------------------------------------------------------------- 6. level easy: local village start plan
t = tactician()
pd = V.local_plan(t, scene(10, dict(DEF, **ENEMY_N)))
t = tactician(ai="attacker")
pa = V.local_plan(t, scene(10, dict(ATT, **INSIDE)))
t = tactician()
pf = V.local_plan(t, scene(10, dict(DEF, **{"E1.1": (0, 450)})))
V.VIL1_ON = False
poff = V.local_plan(tactician(), scene(10, dict(DEF, **ENEMY_N)))
V.VIL1_ON = True
check("local plan: hold (defend at the centre, a reserve), field (in front of the houses), attack; off, field or "
      "no village map: none",
      pd["posture"] == "defend" and V._d(pd["anchor"], (0, 0)) < 1 and pd["min_reserve"] == 1
      and pf["anchor"][1] > VM.ring_r and pa["posture"] == "attack" and "mass" in pa["intent"] and poff is None
      and V.local_plan(tactician(kind="field", bt="land_normal"), scene(10, DEF)) is None
      and V.local_plan(tactician(model=None), scene(10, dict(DEF, **ENEMY_N))) is None, (pd, pf, pa))
gdir = tempfile.mkdtemp()
lg = []
cm = types.SimpleNamespace(level="easy", tac=tactician(), log=lg.append, plan_log=os.path.join(gdir, "plans.txt"))
cm.tac.plan = None
cm.tac.step(scene(10, dict(DEF, **ENEMY_N)))
ok = LP.step(cm, scene(10, dict(DEF, **ENEMY_N)))
rec = [json.loads(x) for x in open(cm.plan_log, encoding="utf-8")] if os.path.exists(cm.plan_log) else []
check("level easy hook (twai_localplan.step): a village gets the VIL1 start plan, logged and recorded once",
      ok and cm.tac.plan["intent"].startswith("Local plan (village, VIL1)") and len(rec) == 1
      and any(x.startswith("LP1: local village start plan (VIL1)") for x in lg), (ok, lg[-3:]))

# ------------------------------------------------- fix 09.12.: field check threshold pin (owner 09.12.: 1.5 on stats ratios)
check("VIL1_FIELD_RATIO is 1.5 (owner 09.12.: 1.5 on stats ratios)", V.VIL1_FIELD_RATIO == 1.5, V.VIL1_FIELD_RATIO)
_pr = V.power_ratio
try:
    for r, want in ((1.3, "hold"), (1.4, "hold"), (1.49, "hold"), (1.5, "field"), (1.6, "field")):
        tt = types.SimpleNamespace()
        V.power_ratio = lambda tac, st, _r=r: _r
        s9 = {"mode": None}
        got = V.defence_mode(tt, {}, s9)
        check("field check at power %.2f: %s (1.3 to 1.49 no longer fight in the open)" % (r, want),
              got == want and s9["ratio"] == r, (got, s9))
finally:
    V.power_ratio = _pr

print("RESULT: %s" % ("OK" if not fails else "FAILED (%d)" % len(fails)))
raise SystemExit(len(fails))
