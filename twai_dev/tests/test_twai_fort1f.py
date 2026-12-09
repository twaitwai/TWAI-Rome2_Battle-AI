"""test_twai_fort1f.py - FORT1f (game test 20261207_114542, battle A, fort defence): the executor's resolve_overlaps
shifted the stacked FORT1 reserve, general and missile points 35-200 m back, out of the palisade (general A1.1 and
seven reserves stood at z 570-650, the north wall is at z 519). Fix: free single points, reserve and waiting riders on
VIL4e's sticky ring round the reserve point, the general on the plaza (twai_fort.FORT1F_ON). Owner addition: ALN1 ran
the East gap holder A1.14 100 m to the South gap ("closes up beside lone A1.16"): a VIL1 / FORT1 holder is never an
ALN1 helper (twai_alone.FORT1F_HOLD_ON). Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_fort1f.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os

import twai_alone as AL
import twai_exec as X
import twai_fort as F
import twai_mcover as MC
import twai_fort2 as F2
import twai_paths as P
import twai_tactics as T
import twai_village as V
import twai_vilsquare as SQ

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
F2.FORT2_GENERAL = False   # FORT1 rule "the general stays at the centre" (as test_twai_fort1)
fails = []
DEF0 = (F.FORT1F_ON, AL.FORT1F_HOLD_ON, MC.FORT1F_MS1_ON, F.FORT1F_FIGHT_ON)   # the defaults as shipped


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE, HOPL, SPEAR = "Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Car_Libyan_Spears"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PIKE, "inf"), "A1.3": (PIKE, "inf"), "A1.4": (HOPL, "inf"),
         "A1.7": ("3c_Aux_Archers", "ranged"), "A1.8": ("3c_Ara_Arabian_Slingers", "ranged"),
         "A1.19": ("3c_Ara_Arabian_Slingers", "ranged"), "A1.9": ("3c_Ala_Armoured_Steppe_Lancers", "cav")}
for _i in (5, 6, 10, 11, 12, 13, 14, 15, 16, 17, 18):
    TYPES["A1.%d" % _i] = (SPEAR if _i % 2 else HOPL, "inf")
for _i in range(1, 25):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied", "inf")
TYPES["E1.25"] = ("3c_Ala_Armoured_Steppe_Lancers", "cav")
OWN = sorted((k for k in TYPES if k[0] == "A"), key=lambda k: int(k.split(".")[1]))
# battle A: everybody inside the palisade (x -79..60, z 381..519) round the plaza; his army far west and south
DEF = {u: (-50 + 9 * (i % 9), 420 + 22 * (i // 9)) for i, u in enumerate(OWN)}
HIS = {"E1.%d" % i: (-480, 300 + 30 * i) for i in range(1, 13)}   # a big army: the defender stays in (FORT2)
HIS.update({"E1.%d" % i: (-150 + 25 * (i - 13), 40) for i in range(13, 25)})


def unit(uid, x, z, men=150, visible=True):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": visible,
            "ammo": 20 if kind == "ranged" else None, "general": uid == "A1.1", "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, phase="battle"):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": phase, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.game_dir = GAME
    t.anchor, t.face = (-15.0, 445.0), (-15.0, 0.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {u: "line1" for u in OWN}
    t.roles.update({"A1.1": "general", "A1.7": "missile", "A1.8": "missile", "A1.19": "missile", "A1.9": "hammer_right"})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal", "text": "BATTLE TYPE FIELD BATTLE"}
    t.gabil.avail = {}
    t.gabil.known = True
    return t


def executor(t, st):
    """The executor's path over the tactician's groups: normalize, slots, resolve_overlaps. -> (groups, notes)."""
    gs, _w = X.normalize_plan({"groups": json.loads(json.dumps(t.last_groups))}, st)
    for g in gs:
        if g["task"] == "move":
            g["slots"] = X.compute_slots(g, st)
    return gs, X.resolve_overlaps(gs, st)


def kind_of(name):
    return name.split()[1] if name.startswith("FORT1 ") else None


def fort_run(on, ticks=(10, 11)):
    old = F.FORT1F_ON
    F.FORT1F_ON = on
    try:
        lg = []
        t = tactician(lg)
        res = []
        for k in ticks:
            st = scene(k, dict(DEF, **HIS))
            t.step(st)
            res.append((st, [dict(g) for g in t.last_groups], executor(t, st)))
        return t, lg, res
    finally:
        F.FORT1F_ON = old


m = F.encampment(KARTEN)
t1, lg1, res1 = fort_run(True)
st, gl, (gs, notes) = res1[0]
fg = {g["units"][0]: g for g in gl if g["name"].startswith("FORT1 ")}
WAIT = ("reserve", "general", "missiles", "archers", "riders")
ins = {u: g for u, g in fg.items() if kind_of(g["name"]) in WAIT}
print("--- 1. free single points inside the palisade (FORT1F_ON)")
check("fort found as defender, no FORT1 error, at least 6 reserve units and the general planned",
      F.fort(t1) is not None and F.state(t1)["fort"] == "defender" and not any("FORT1 error" in x for x in lg1)
      and sum(kind_of(g["name"]) == "reserve" for g in ins.values()) >= 6 and "A1.1" in ins,
      ({u: g["name"] for u, g in fg.items()}, lg1[-3:]))
check("every reserve, general and missile group is a free single point for its own unit",
      all(g.get("shape") == "free" and [p["unit"] for p in g.get("positions") or []] == [u] for u, g in ins.items()),
      {u: (g["name"], g.get("shape")) for u, g in ins.items()})
pts = [tuple(g["to"]) for g in ins.values()]
check("no two of these points stack (all at least 5 m apart)",
      all(math.dist(a, b) >= 5.0 for i, a in enumerate(pts) for b in pts[i + 1:]), pts)
check("all these points lie inside the palisade", all(m.is_inside(*p) for p in pts),
      [(u, g["to"]) for u, g in ins.items() if not m.is_inside(*g["to"])])
fn = [n for n in notes if n.startswith("FORT1 ") and kind_of(n.split(":")[0]) in WAIT]
check("resolve_overlaps shifts none of them (0 FORT1 reserve / general / missile notes)", not fn, fn[:3])
ex = {g["units"][0]: g for g in gs if g.get("name", "").startswith("FORT1 ") and g.get("units")}
check("after the executor every one of them still stands inside (its sent position)",
      all(m.is_inside(*((ex[u].get("positions") or [{}])[0].get("x", 1e9), (ex[u].get("positions") or [{}])[0].get(
          "z", 1e9))) for u in ins if u in ex and ex[u].get("shape") == "free"), "outside")
s1 = F.state(t1)
holders = [g for g in fg.values() if kind_of(g["name"]) == "hold"]
ranked = sorted(m.gaps, key=lambda g: g["name"])
res = [g for g in ins.values() if kind_of(g["name"]) == "reserve"]
gp = s1["model"].plaza
check("the general stands on the plaza", math.dist(ins["A1.1"]["to"], gp) < 1.0, (ins["A1.1"]["to"], gp))
c = (sum(g["to"][0] for g in res) / len(res), sum(g["to"][1] for g in res) / len(res))
check("the reserve stands on the ring round one reserve point (each at most %d m from the ring centre)" %
      SQ.VIL4E_RING_M, len({round(math.dist(g["to"], c)) for g in res}) >= 1
      and all(math.dist(g["to"], c) <= SQ.VIL4E_RING_M + 6 for g in res), [g["to"] for g in res])
_st2, gl2, _x2 = res1[1]
fg2 = {g["units"][0]: g for g in gl2 if g["name"].startswith("FORT1 reserve")}
check("the ring slots are sticky: the next tick every reserve unit keeps its point",
      all(math.dist(fg2[u]["to"], g["to"]) < 0.5 for u, g in ins.items() if u in fg2 and kind_of(g["name"]) == "reserve")
      and fg2, (fg2, ins))
check("the gap holders keep their line shape and their gap places (unchanged by FORT1f)",
      holders and all(g.get("shape") == "line" for g in holders), [(g["name"], g.get("shape")) for g in holders])

print("--- 2. switch off: the old stacked points (the game test bug)")
t0, lg0, res0 = fort_run(False, ticks=(10,))
_st0, gl0, (gs0, notes0) = res0[0]
fg0 = {g["units"][0]: g for g in gl0 if g["name"].startswith("FORT1 ")}
r0 = [g for g in fg0.values() if kind_of(g["name"]) == "reserve"]
check("off: the reserve groups are lines on one shared point", r0 and all(g.get("shape") == "line" for g in r0)
      and len({tuple(g["to"]) for g in r0}) == 1, [(g["name"], g["to"]) for g in r0])
fn0 = [n for n in notes0 if n.startswith("FORT1 reserve")]
check("off: resolve_overlaps shifts the stacked reserve (MX3 notes 'slots lay on those of')", len(fn0) >= 3, notes0[:4])

print("--- 3. a rider back inside (state 'in') waits on a ring slot, not on the reserve point")
old = F.FORT1F_ON
F.FORT1F_ON = True
tw = tactician([])
tw.step(scene(10, dict(DEF, **HIS)))
F.state(tw)["riders"]["A1.9"] = {"st": "in", "gap": None, "spot": None, "ways": [], "men0": 150}
tw.step(scene(11, dict(DEF, **HIS)))
rg = next((g for g in tw.last_groups if g["units"] == ["A1.9"]), None)
rs = [g for g in tw.last_groups if g["name"].startswith("FORT1 reserve")]
F.FORT1F_ON = old
check("rider A1.9 inside: 'FORT1 riders A1.9' on a free point inside, not on any reserve point",
      rg is not None and rg["name"] == "FORT1 riders A1.9" and rg.get("shape") == "free" and m.is_inside(*rg["to"])
      and all(math.dist(rg["to"], g["to"]) >= 5.0 for g in rs), rg)

print("--- 4. ALN1: a VIL1 / FORT1 gap holder is never a helper (owner 07.12.)")
PK = "Gre_Bronze_Shield_Pike"
SW = "Gal_Shortswordsmen"


def aunit(uid, typ, x, z):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": False, "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def aln_run(hold_name, on):
    us = [aunit("A1.4", SW, -90, 0), aunit("A1.3", PK, -30, 0), aunit("A1.2", PK, 0, 130), aunit("A1.6", PK, 30, 0),
          aunit("A1.7", SW, 100, 10), aunit("E1.3", SW, 0, 145), aunit("E1.4", SW, 20, 140)]
    st_ = {"tick": 400, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan = "engage", 0, {"intent": "x", "posture": "defend"}
    t.roles = {"A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.4": "line1", "A1.7": "line2"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in us}
    t.notes, t.tick = {}, 400
    exe = X.Executor()
    if hold_name:
        exe.mem = {"A1.3": {"group": {"name": hold_name}}}
    orders = {"A1.2": ("attack", "E1.3", "melee"), "A1.3": ("move", -30.0, 0.0, "walk", 0.0),
              "A1.6": ("move", 30.0, 0.0, "walk", 0.0)}
    oldh = AL.FORT1F_HOLD_ON
    AL.FORT1F_HOLD_ON = on
    try:
        return AL.apply(t, exe, st_, dict(orders)), orders, logs
    finally:
        AL.FORT1F_HOLD_ON = oldh


o, base, lga = aln_run("FORT1 hold East gap A1.3", True)
check("FORT1 holder A1.3 (nearest) keeps its gap order, no 'closes up'", o["A1.3"] == base["A1.3"]
      and not any(x.startswith("ALN1: A1.3 closes up") for x in lga), (o["A1.3"], lga[-3:]))
check("the next free block member A1.6 closes up instead", o["A1.6"][0] == "move" and o["A1.6"][3] ==
      AL.ALN1_CLOSE_PACE and math.dist((o["A1.6"][1], o["A1.6"][2]), (0.0, 130.0)) < 40.0, o["A1.6"])
o, base, _l = aln_run("VIL1 hold West gap A1.3", True)
check("a VIL1 holder is no helper either", o["A1.3"] == base["A1.3"] and o["A1.6"][0] == "move", o)
o, base, _l = aln_run("FORT1 hold East gap A1.3", False)
check("switch FORT1F_HOLD_ON off: the holder A1.3 runs to help (the game test bug)",
      o["A1.3"][0] == "move" and math.dist((o["A1.3"][1], o["A1.3"][2]), (0.0, 130.0)) < 40.0, o["A1.3"])
o, base, _l = aln_run("FORT1 reserve A1.3", True)
check("a FORT1 reserve unit still closes up (only holders stay)", o["A1.3"][0] == "move", o["A1.3"])

print("--- 6. MS1 / ML1 leave FORT1 missiles alone (coordinator 07.12., owner 26.11.: archers behind the walls)")
MC.FORT1F_MS1_ON = False
off_keep = MC._vil4b_keeps({"name": "FORT1 missiles South gap A1.8", "units": ["A1.8"]})
MC.FORT1F_MS1_ON = True
check("_vil4b_keeps: a FORT1 missiles / archers group stays FORT1's, a field missile group not; switch off: not kept",
      MC._vil4b_keeps({"name": "FORT1 missiles South gap A1.8", "units": ["A1.8"]})
      and MC._vil4b_keeps({"name": "FORT1 archers Southwest tower A1.7", "units": ["A1.7"]})
      and not MC._vil4b_keeps({"name": "Missiles front A1.8", "units": ["A1.8"]}) and not off_keep)


def cav_run(on):
    MC.FORT1F_MS1_ON = on
    try:
        lgc = []
        tc = tactician(lgc)
        pos = dict(DEF, **HIS)
        for k in (10, 11, 12):
            if k > 10:
                pos["E1.25"] = (60, 600)   # free enemy riders north of the fort (the ML1 trigger)
            tc.step(scene(k, pos))
        return {g["units"][0]: g for g in tc.last_groups if len(g["units"]) == 1}
    finally:
        MC.FORT1F_MS1_ON = True


gc = cav_run(True)
mis = [u for u in ("A1.8", "A1.19") if u in gc]
check("free enemy riders near: the FORT1 missiles keep their FORT1 groups inside (no 'Missiles covered')",
      mis and all(gc[u]["name"].startswith("FORT1 ") and (gc[u]["task"] != "move" or m.is_inside(*gc[u]["to"]))
                  for u in mis), {u: (gc[u]["name"], gc[u].get("to")) for u in mis})

print("--- 7. a gap holder fights only an enemy in its gap (owner 07.12.)")
sg = next(g for g in m.gaps if g["name"] == "South gap")


def hold_run(e_out, on):
    F.FORT1F_FIGHT_ON = on
    try:
        th = tactician([])
        th.step(scene(10, dict(DEF, **HIS)))
        hs = [g["units"][0] for g in th.last_groups if g["name"].startswith("FORT1 hold South gap")]
        h0 = hs[0]
        pos = dict(DEF, **HIS)
        pos[h0] = (sg["pt"][0], sg["pt"][1] + 3.0)
        pos["E1.13"] = (sg["pt"][0] + 2.0, sg["pt"][1] - e_out)
        th.step(scene(11, pos))
        return h0, next(g for g in th.last_groups if h0 in g["units"])
    finally:
        F.FORT1F_FIGHT_ON = True


h0, g22 = hold_run(22.0, True)
check("an enemy 22 m outside the South gap (game test: E1.10 pulled A1.16 11 m out): the holder holds its place, "
      "facing out", g22["task"] == "move" and g22["name"] == "FORT1 hold South gap %s" % h0
      and g22["face"][1] < sg["pt"][1] - 30, g22)
h0, g5 = hold_run(5.0, True)
check("an enemy 5 m outside, in the gap: the holder fights it ('... fight')",
      g5["task"] == "attack" and g5["target"] == "E1.13" and g5["name"].endswith(" fight")
      and not F.in_gap(sg, {"x": sg["pt"][0] + 30.0, "z": sg["pt"][1] - 2.0})   # 30 m beside the opening: not in it
      and F.in_gap(sg, {"x": sg["pt"][0], "z": sg["pt"][1] + 25.0}), g5)   # inside at any depth: in it
h0, goff = hold_run(22.0, False)
check("switch FORT1F_FIGHT_ON off: the old 30 m rule attacks the enemy 22 m out (the game test chase)",
      goff["task"] == "attack" and goff["target"] == "E1.13", goff)
print("--- 5. full Tactician.step guard, switches on and off")
ok = True
for on in (False, True):
    F.FORT1F_ON, AL.FORT1F_HOLD_ON, MC.FORT1F_MS1_ON, F.FORT1F_FIGHT_ON = on, on, on, on
    try:
        lgg = []
        tg = tactician(lgg)
        for k in (10, 11, 12):
            tg.step(scene(k, dict(DEF, **HIS)))
        ok = ok and not any("error" in x.lower() and ("FORT1" in x or "ALN1" in x) for x in lgg)
    except Exception as e:  # noqa
        ok = False
        print("  step raised %s: %s" % (type(e).__name__, e))
F.FORT1F_ON, AL.FORT1F_HOLD_ON, MC.FORT1F_MS1_ON, F.FORT1F_FIGHT_ON = True, True, True, True
check("full step: 3 ticks with all FORT1f switches off and on, no exception, no FORT1 / ALN1 error", ok)
check("defaults: FORT1F_ON, FORT1F_HOLD_ON, FORT1F_MS1_ON, FORT1F_FIGHT_ON are on", DEF0 == (True, True, True, True), DEF0)

print("RESULT: OK" if not fails else "FAILED (%d): %s" % (len(fails), ", ".join(fails)))
raise SystemExit(len(fails))
