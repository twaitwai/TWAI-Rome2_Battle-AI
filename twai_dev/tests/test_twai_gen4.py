"""test_twai_gen4.py - GEN4: the general leaves a cavalry group whose screen evades, safe screen slot and fall back,
javelin riders evade faster riders early and shoot in guard jobs, the general pulls out of pike reach (twai_gen4.py,
hooks in twai_cmdcav, twai_escape, twai_evadeturn, twai_skirmevade, twai_spearguard, Tactician.general_guard_groups
and Tactician.general_escape; switches twai_gen4.GEN4_ON, GEN4_SCREEN_ON).
Scenes from session 20261126_151722 (GL1805-1886 and GL980-991, GL1610-1648), real DeI values: A1.1 Rom_General,
A1.5 and A1.6 AOR_9_Campanian_Cav (javelins, run 7 m/s), E1.1 Gre_Royal_Cav (charge 10 m/s), E1.2 Macedonian pikes,
E1.3 spears. Line 1 at z 0, fwd +z, the general's slot (0, -70).
Start: python twai_dev/tests/test_twai_gen4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_judge").KU1_MODE = "shadow"   # KU1 fix 15.12.: pinned to shadow, this scene asserts the old CMD4 bar 1.5; the live KU1 bars are tested in test_twai_ku1_live_1512
import copy
import os

import twai_cavhold as CH
import twai_cmdcav as C4
import twai_escape as ESC
import twai_evadeturn as TV
import twai_gen4 as G4
import twai_skirmevade as SV
import twai_spearguard as SPG
import twai_tactics as T
import twai_exitpoint as EP  # noqa: E402
EP.ARB7C_MODE = "off"   # ARB7c pin: GEN4 F6 pull_point is under test (ARB7c live retires it)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(os.path.dirname(MOD_CODE), "data", "twai_units_dei.json"))
T.H1_ON = False
fails = []
count = [0]


def check(name, ok, info=""):
    count[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Principes_Early_Allied", "inf"),
         "A1.3": ("Gre_Hoplites", "inf"), "A1.4": ("Gre_Royal_Cav", "cav"), "A1.5": ("AOR_9_Campanian_Cav", "cav"),
         "A1.6": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"),
         "E1.2": ("AOR_36_Greek_Pikemen", "inf"), "E1.3": ("Rom_Principes_Early_Allied", "inf")}
MEN = {"A1.1": 60, "A1.2": 150, "A1.3": 150, "A1.4": 75, "A1.5": 100, "A1.6": 100, "E1.1": 118, "E1.2": 160,
       "E1.3": 150}


def unit(uid, x, z, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": MEN[uid], "routing": False, "moving": False,
         "visible": True, "ammo": 100.0 if uid in ("A1.5", "A1.6") else None, "general": uid == "A1.1",
         "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos, kw=None):
    us = [unit(k, v[0], v[1], **dict((kw or {}).get(k, {}))) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": {"skirmish", "fire"}, "pa1_field": True}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "hammer_left", "A1.5": "hammer_left",
               "A1.6": "hammer_left"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.init_men = dict(MEN)
    return t


def mv(name, uid, x, z):
    return {"name": name, "units": [uid], "task": "move", "to": [x, z], "shape": "free",
            "positions": [{"unit": uid, "x": x, "z": z}]}


def holder(gs, uid):
    return next((g for g in gs if uid in (g.get("units") or ())), None) or {}


def g4(lg):
    return [x for x in lg if x.startswith("GEN4")]


LINE = {"A1.2": (-40, 0), "A1.3": (40, 0)}
S1 = dict(LINE, **{"A1.1": (-60, 60), "A1.5": (-100, 80), "A1.6": (-70, 80), "E1.1": (-90, 230)})
GROUPS = [mv("Hammer left waits A1.5", "A1.5", -100.0, 100.0), mv("Hammer left waits A1.6", "A1.6", -70.0, 100.0),
          mv("General", "A1.1", 0.0, -70.0), {"name": "Line 1", "units": ["A1.2", "A1.3"], "task": "halt"}]
OLD = (G4.GEN4_ON, G4.GEN4_SCREEN_ON, C4.CMD4_ON, C4.CMD4B_ON)
C4.CMD4_ON = C4.CMD4B_ON = True
G4.GEN4_ON = G4.GEN4_SCREEN_ON = True

print("--- F1: an evading member never counts (GL1805-1807, GL1842)")
st1 = scene(100, S1)
tac1 = tactician([])
by = st1["by_id"]
ctx = CH.Ctx(tac1, st1, {"u": {}})
ev_groups = [mv("Escape SV1 A1.5", "A1.5", 0.0, -120.0)] + GROUPS[1:]
ctx.g4_groups = ev_groups
gen_only = C4.value(ctx, [by["A1.1"]], [by["E1.1"]])
both = C4.value(ctx, [by["A1.1"], by["A1.5"]], [by["E1.1"]])
G4.GEN4_ON = False
both_off = C4.value(ctx, [by["A1.1"], by["A1.5"]], [by["E1.1"]])
G4.GEN4_ON = True
check("1 F1: A1.5 in 'Escape SV1' adds nothing to the ratio (general alone %.2f, with A1.5 %.2f; off %.2f)" % (
      gen_only, both, both_off), abs(both - gen_only) < 1e-9 and both_off > gen_only + 0.3, (gen_only, both, both_off))
far = scene(100, dict(S1, **{"A1.6": (-70, -400)}))
ctxf = CH.Ctx(tac1, far, {"u": {}})
ctxf.g4_groups = GROUPS
r_far = C4.value(ctxf, [far["by_id"]["A1.1"], far["by_id"]["A1.6"]], [far["by_id"]["E1.1"]])
r_gen = C4.value(ctxf, [far["by_id"]["A1.1"]], [far["by_id"]["E1.1"]])
check("2 F1: a member 630 m from the enemy (out of the 25 s charge window) is not counted",
      abs(r_far - r_gen) < 1e-9, (r_far, r_gen))
cl = scene(100, dict(LINE, **{"A1.1": (-60, -60), "A1.5": (-100, 80), "E1.1": (-100, 120)}))
ctxc = CH.Ctx(tac1, cl, {"u": {}})
ctxc.g4_groups = [mv("Escape SV1 A1.5", "A1.5", 0.0, -120.0)]
cm_on = C4._commit(ctxc, [cl["by_id"]["A1.5"]], [cl["by_id"]["E1.1"]], 100)[0]
G4.GEN4_ON = False
cm_off = C4._commit(ctxc, [cl["by_id"]["A1.5"]], [cl["by_id"]["E1.1"]], 100)[0]
G4.GEN4_ON = True
check("3 F1: E1.1 40 m from the evading A1.5 is no charge reason (off: charge)", cm_on is None and cm_off is not None,
      (cm_on, cm_off))


def c4run(t, st, groups):
    gs = copy.deepcopy(groups)
    gs = [g for g in gs if all(u in st["by_id"] for u in g["units"])]
    C4.apply(t, st, gs, t.foes(st))
    return gs


lg5 = []
tac5 = tactician(lg5)
gs = c4run(tac5, scene(100, S1), GROUPS)
joined = tac5._cmd4.get("gen") == "A1.1" and tac5._cmd4["state"] in C4.ACTIVE
gs = c4run(tac5, scene(101, S1), [mv("Escape SV1 A1.5", "A1.5", 0.0, -120.0), GROUPS[1],
                                  mv("General", "A1.1", -60.0, 60.0), GROUPS[3]])
gen_g = holder(gs, "A1.1")
check("4 F1: the general joined round A1.5; when A1.5 evades the group falls back that tick (log names the core)",
      joined and tac5._cmd4["state"] == "fall" and any("core A1.5 evades" in x for x in lg5),
      (joined, tac5._cmd4["state"], [x for x in lg5 if x.startswith("CMD4")]))
to = gen_g.get("to") or [0, 0]
check("5 F1+F3: his hold group at his own position becomes a ride to his slot behind the centre (0, -70)",
      gen_g.get("task") == "move" and abs(to[0]) < 5 and abs(to[1] + 70) < 30, gen_g)
check("6 F1: the leave is logged with GEN4", any("general A1.1 leaves the cavalry group" in x for x in g4(lg5)), g4(lg5))
lg7 = []
tac7 = tactician(lg7)
c4run(tac7, scene(100, S1), [mv("Escape SV1 A1.5", "A1.5", 0.0, -120.0)] + GROUPS[1:])
check("7 F1: no general joins round an evading core (hold, or a group without him)", tac7._cmd4.get("gen") is None,
      [x for x in lg7 if x.startswith("CMD4")])

print("--- F3: never his own position, a zero length way is judged (GL1882-1883)")
sz = scene(200, dict(LINE, **{"A1.1": (-30, 60), "E1.1": (-30, 100)}))
gz = sz["by_id"]["A1.1"]
tacz = tactician([])
d0 = G4.fall_dest(tacz, sz, gz, (-30.0, 60.0), tacz.foes(sz))
d1 = G4.fall_dest(tacz, sz, gz, (10.0, -50.0), tacz.foes(sz))
check("8 F3: the fall back point at his own position becomes his slot behind the centre; a real point stays",
      d0 != (-30.0, 60.0) and d0[1] < -40 and d1 == (10.0, -50.0), (d0, d1))
lgz = []
tacz2 = tactician(lgz)
res_on = ESC.can_escape(tacz2, sz, gz, (-30.0, 60.0), tacz2.foes(sz), now=200)
G4.GEN4_ON = False
res_off = ESC.can_escape(tacz2, sz, gz, (-30.0, 60.0), tacz2.foes(sz), now=200)
G4.GEN4_ON = True
check("9 F3: can_escape on a zero length way judges the way back (E1.1 40 m in front); off: None as before",
      res_on is not None and res_on[1]["id"] == "E1.1" and res_off is None and any("zero length way" in x for x in lgz),
      (res_on, res_off, g4(lgz)))

print("--- F4: a guard job of javelin riders shoots (GL1885-1886)")
sg = scene(300, dict(LINE, **{"A1.1": (0, -60), "A1.5": (40, -40), "A1.4": (-40, -40), "E1.1": (0, -20)}))
lgg = []
tacg = tactician(lgg)
guards = [{"name": "Guard general A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.1", "run": True,
           "on_target_lost": "nearest"},
          {"name": "Guard general A1.4", "units": ["A1.4"], "task": "attack", "target": "E1.1", "run": True,
           "on_target_lost": "nearest"},
          {"name": "Guard general A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.1", "run": True,
           "on_target_lost": "nearest"}]
gg = copy.deepcopy(guards)
G4.guard_fire(tacg, sg, gg)
check("10 F4: the guard job of A1.5 (javelins, ammo 100) is a keep range fire job without melee",
      gg[0].get("keep_range_m") and not gg[0].get("melee") and any("guards the general by fire" in x for x in g4(lgg)),
      gg[0])
sgm = scene(300, dict(LINE, **{"A1.1": (0, -60), "A1.5": (5, -25), "E1.1": (0, -20)}))
ggm = copy.deepcopy(guards[:1])
G4.guard_fire(tactician([]), sgm, ggm)
check("11 F4: guard jobs of the shock rider A1.4, the foot A1.2 and of A1.5 in melee (5 m) stay as they are",
      gg[1] == guards[1] and gg[2] == guards[2] and ggm[0] == guards[0], (gg[1:], ggm))
gs12 = copy.deepcopy(guards[1:2]) + [{"name": "Hammer A1.6", "units": ["A1.6"], "task": "attack", "target": "E1.1"}]
st12 = scene(300, dict(LINE, **{"A1.1": (0, -60), "A1.4": (-40, -40), "A1.6": (60, 0), "E1.1": (0, -20)}))
tac12 = tactician([])
SPG.apply(tac12, st12, gs12, tac12.foes(st12))
check("12 F4: SP1 puts no 'hammer' melee mark on a guard job, a real hammer group still gets it",
      not gs12[0].get("melee") and gs12[1].get("melee") is True, gs12)

print("--- F5: no side leg from a faster rider, early evade (GL980-991)")
lgl = []
tacl = tactician(lgl)
r5 = unit("A1.5", 0, 100, bearing=0.0)
e11, e12 = unit("E1.1", 0, 170), unit("E1.2", 0, 150)
sl = scene(400, {"A1.5": (0, 100), "E1.1": (0, 170)}, {"A1.5": {"bearing": 0.0}})
leg_on = TV.side_leg(tacl, sl, r5, (0.0, -60.0), e11, [e11])
G4.GEN4_ON = False
leg_off = TV.side_leg(tacl, sl, r5, (0.0, -60.0), e11, [e11])
G4.GEN4_ON = True
check("13 F5: no SV3 side leg from E1.1 (charges 10 m/s, A1.5 runs 7 m/s); off: the old side leg",
      leg_on is None and leg_off is not None and any("no side leg" in x for x in g4(lgl)), (leg_on, leg_off))
check("14 F5: against the pikes E1.2 (slower) the side leg rule is unchanged", not G4.no_leg(tacl, r5, e12))


def early(pos, kw=None, rec=None, t=None, g=None, tac=None):
    tac = tac or tactician([])
    st = scene(500, pos, kw)
    return G4.early_cav(tac, st, st["by_id"]["A1.5"], tac.foes(st), 500, rec, t, g)


base = dict(LINE, **{"A1.1": (0, -70), "A1.5": (100, 100)})
t110 = early(dict(base, **{"E1.1": (100, 210)}))
t130 = early(dict(base, **{"E1.1": (100, 230)}))
check("15 F5: a standing E1.1 110 m off starts the evade (4th field: also in a fire attack); 130 m does not",
      t110 is not None and t110[0]["id"] == "E1.1" and t110[3] is True and t130 is None, (t110, t130))
tb = early(dict(base, **{"A1.6": (100, 230), "E1.1": (100, 210)}))
check("16 F5: E1.1 bound in melee with an own unit (A1.6 20 m) is no early threat", tb is None, tb)
tacr = tactician([])
tacr._fc3 = {"mode": "ring", "ring_units": ["A1.5"]}
tr = early(dict(base, **{"E1.1": (100, 210)}), tac=tacr)
tr2 = early(dict(base, **{"E1.1": (100, 210)}), g={"name": "FC3 inside A1.5", "units": ["A1.5"], "task": "move"})
tr3 = early(dict(base, **{"E1.1": (100, 210)}), g={"name": "FC2 back to back A1.5", "units": ["A1.5"]})
check("17 F5: inside an own ring or back to back (FC3 memory, FC3 inside, FC2 group) no early evade",
      tr is None and tr2 is None and tr3 is None, (tr, tr2, tr3))
tm = early(dict(base, **{"E1.3": (100, 115), "E1.1": (100, 210)}))
check("18 F5: a rider in melee (E1.3 15 m) gets no early evade from this rule", tm is None, tm)
G4.GEN4_ON = False
toff = early(dict(base, **{"E1.1": (100, 210)}))
G4.GEN4_ON = True
check("19 F5: switch off: no early threat", toff is None, toff)

print("--- F2: the general's screen point off riders and spears (owner 27.11.: in front of the line allowed)")
sc = scene(600, dict(LINE, **{"A1.1": (-60, 60), "A1.5": (-100, 80), "E1.1": (-90, 230), "E1.2": (150, 250)}))
tacs = tactician([])
ctxs = CH.Ctx(tacs, sc, {"u": {}})
gu = sc["by_id"]["A1.1"]
p_front = G4.screen_at(ctxs, gu, (-90.0, 140.0))
p_rider = G4.screen_at(ctxs, gu, (-90.0, 200.0))
p_pike = G4.screen_at(ctxs, gu, (150.0, 220.0))
G4.GEN4_SCREEN_ON = False
p_off = G4.screen_at(ctxs, gu, (-90.0, 200.0))
G4.GEN4_SCREEN_ON = True
check("20 F2: a point 140 m in front of the line, 90 m from E1.1, is kept (the ratio decides, owner 27.11.)",
      p_front == (-90.0, 140.0), p_front)
check("21 F2: 30 m from E1.1 or 30 m from the pikes E1.2: no screen; GEN4_SCREEN_ON off: the point as before",
      p_rider is None and p_pike is None and p_off == (-90.0, 200.0), (p_rider, p_pike, p_off))
ctxs.g4_groups = []
gs22 = [mv("General", "A1.1", -60.0, 60.0)]
C4._orders(ctxs, gs22, {"ids": []}, [sc["by_id"]["A1.5"], gu], {"A1.5": (sc["by_id"]["A1.5"], GROUPS[0], False)},
           gu, gs22[0], {"id": "A1.5", "x": -90.0, "z": 175.0}, [sc["by_id"]["E1.1"]], None)
g22 = holder(gs22, "A1.1")
check("22 F2: in the screen the general's slot 40 m from the core lies 15 m from E1.1: he rides to his slot instead",
      g22.get("name") == "General" and (g22.get("to") or [0, 0])[1] < -40, g22)

print("--- F6: the general pulls out of pike reach in one held order (GL1610-1648)")
lg6 = []
tac6 = tactician(lg6)
P6 = dict(LINE, **{"A1.1": (0, 80), "E1.2": (0, 95)})   # E1.2 faces south (180): he stands in its front at 15 m
s6 = scene(700, P6)
grp = tac6.general_escape(s6, s6["by_id"]["A1.1"], tac6.foes(s6))
p6 = tuple((grp or {}).get("to") or (0, 0))
check("23 F6: in contact with the pikes in their front: one point straight out along their facing, 80 m off",
      grp is not None and abs(p6[0]) < 2 and abs(p6[1] - 15.0) < 3 and any("pulls out" in x for x in g4(lg6)), (grp, g4(lg6)))
s6b = scene(704, dict(P6, **{"A1.1": (0, 55)}))
grp2 = tac6.general_escape(s6b, s6b["by_id"]["A1.1"], tac6.foes(s6b))
runs = [x for x in lg6 if "runs 30 m away" in x]
check("24 F6: 4 s later, 40 m off the pikes, the same point is held (no new 30 m hop)",
      grp2 is not None and tuple(grp2["to"]) == p6 and len(runs) == 1, (grp2, runs))
lg6o = []
tac6o = tactician(lg6o)
G4.GEN4_ON = False
tac6o.general_escape(s6, s6["by_id"]["A1.1"], tac6o.foes(s6))
tac6o.general_escape(s6b, s6b["by_id"]["A1.1"], tac6o.foes(s6b))
G4.GEN4_ON = True
check("25 F6: switch off: the old 30 m leg (no GEN4 line)", not g4(lg6o) and any("runs 30 m away" in x for x in lg6o),
      lg6o)

G4.GEN4_ON, G4.GEN4_SCREEN_ON, C4.CMD4_ON, C4.CMD4B_ON = OLD
print("GEN4: %d checks, %d fails" % (count[0], len(fails)))
raise SystemExit(len(fails))
