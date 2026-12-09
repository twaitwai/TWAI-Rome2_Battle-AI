"""test_twai_ph5.py - PH5 (owner rules 05.12.): when the phalanx goes off (twai_phaloff.py, hook in twai_phalanx.unit
after TR.adjust). Synthetic scenes in metres: the hoplite A1.3 stands at (0, 0) and faces +z, types from
twai_units.json. Section 6 is a full-step guard: the real Commander over a SceneSim, PH5 on and off.
Start: python twai_dev\\tests\\test_twai_ph5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as SC   # sets TWAI_GAME to a fresh temp folder before any runtime import

import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_phalanx as PH  # noqa: E402
import twai_phaloff as PHO  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
HOP, VEL, SLING, SWORD, HAST, EVO, CAV, HA, GEN = (
    "AOR_9_lucanian_hoplites", "Rom_Velites", "Gre_Slingers", "Gal_Shortswordsmen", "Rom_Hastati",
    "3c_Rom_Evocati_Cohort", "Rom_Equites", "3c_Ala_Alani_Horse_Skirmishers", "Rom_General")
KEEP = PHO.PH5_ON


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 40.0 * men / 150.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def tactician(units_, tick=500):
    st = {"tick": tick, "units": units_, "by_id": {u["id"]: u for u in units_}, "buildings": {}}
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "advance", 0, {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.3": "line1"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in units_}
    t.notes, t.tick = {}, tick
    return t, st, logs


def run(enemies, g=None, on=True, moving=None, belief="on", men=150):
    """One PH.unit call for A1.3. Returns (ability lines, logs, tactician)."""
    us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.3", HOP, 0, 0, men)] + list(enemies)
    t, st, logs = tactician(us)
    if moving is not None:
        t.siege_motion.speed = lambda uid, span=4: moving
    S = PH.state(t)
    PH._set(t, S, "A1.3", belief)
    PHO.PH5_ON = on
    out = []
    try:
        u = st["by_id"]["A1.3"]
        g = g or {"name": "Line 1", "units": ["A1.3"], "task": "halt"}
        PH.unit(t, u, g, set(DB.get(HOP).get("active_abilities") or []), t.foes(st), st, out)
    finally:
        PHO.PH5_ON = KEEP
    return out, logs, t


def ph5(logs):
    return [x for x in logs if x.startswith("PH5")]


OFF = "o=A1.3,ability,dylans_test_2"

print("--- 1. many light troops (owner rule 1)")
o, lg, _t = run([unit("E1.2", VEL, 0, 100, 350)])
check("1a 350 velites 100 m in front of 150 hoplites: phalanx off, one PH5 line with the reason",
      o == [OFF] and any("light foot E1.2" in x or "only missiles" in x for x in ph5(lg)), (o, ph5(lg)))
o, lg, _t = run([unit("E1.2", SWORD, 0, 100, 300)])
check("1b 300 light melee foot (melee_inf, armour 1) 100 m in front: off by rule 1",
      o == [OFF] and any("light foot E1.2 (melee_inf, 300 men vs 150" in x and "width 80 vs 40 m" in x for x in ph5(lg)), ph5(lg))
o, lg, _t = run([unit("E1.2", SWORD, 0, 100, 300)], on=False)
check("1c switch off: today's wish, no toggle, no PH5 line", o == [] and not ph5(lg), (o, ph5(lg)))
o, lg, _t = run([unit("E1.2", SWORD, 0, 100, 300), unit("E1.5", CAV, 40, 40, 100)])
check("1d enemy cavalry within 60 m: the phalanx stays on", o == [] and not ph5(lg), (o, ph5(lg)))
o, lg, _t = run([unit("E1.2", SWORD, 0, 100, 300), unit("E1.6", HAST, 50, 20, 160)])
o2, lg2, _t = run([unit("E1.2", SWORD, 0, 100, 300), unit("E1.6", HAST, 30, 5, 160)])
check("1e a free heavy melee unit (spear_inf) within 60 m, also 30 m beside us (not engaged by us): stays on",
      o == [] and not ph5(lg) and o2 == [] and not ph5(lg2), (o, ph5(lg), o2, ph5(lg2)))
o, lg, _t = run([dict(unit("E1.2", SWORD, 0, 100, 300), width=50.0)])
o2, lg2, _t = run([dict(unit("E1.2", SWORD, 0, 100, 150), width=56.0)])
check("1f width rule (owner 05.12.): 300 light foot only 50 m wide vs our 40 m (1.25 x) stays on; "
      "150 men but 56 m wide (1.4 x) switches off",
      o == [] and not ph5(lg) and o2 == [OFF], (o, ph5(lg), o2, ph5(lg2)))
o, lg, _t = run([dict(unit("E1.2", SWORD, 0, 100, 300), width=0)])
o2, lg2, _t = run([dict(unit("E1.2", SWORD, 0, 100, 200), width=0)])
check("1f2 no width in the state: fallback to men (300 vs 150 off, 200 vs 150 stays on)",
      o == [OFF] and o2 == [] and not ph5(lg2), (o, o2, ph5(lg2)))
o, lg, _t = run([unit("E1.2", EVO, 0, 100, 400)])
check("1g melee_inf with json armour 43 is not light: stays on", o == [] and not ph5(lg), (o, ph5(lg)))
check("1h light(): javelin and missile foot yes, unknown type no; switch default on, hold 10 s, rear arc 90 degrees, width 1.3",
      PHO.light(_t, {"type": VEL}) and PHO.light(_t, {"type": SLING}) and not PHO.light(_t, {"type": "no_such_x"})
      and KEEP is True and PHO.PH5_HOLD_S == 10 and PHO.PH5_REAR_DEG == 90.0 and PHO.PH5_LIGHT_WIDTH_K == 1.3)

print("--- 2. pursuit, relief, gap fill (owner rule 2)")
REL = {"name": "Relief A1.3", "units": ["A1.3"], "task": "attack", "target": "E1.2", "run": True}
o, lg, _t = run([unit("E1.2", HAST, 0, 120, 160)], g=REL, moving=3.0, on=False)
check("2a without PH5 a moving H4 relief 120 m from heavy foot keeps the phalanx on (march off lost to PH2/PH4)",
      o == [], o)
o, lg, _t = run([unit("E1.2", HAST, 0, 120, 160)], g=REL, moving=3.0)
check("2b with PH5 the moving relief goes off with a march reason",
      o == [OFF] and any("marches" in x and "PH5 relief" in x for x in ph5(lg)), (o, ph5(lg)))
us = [unit("A1.1", GEN, 0, -150, 100), unit("A1.3", HOP, 0, 0), unit("E1.2", HAST, 0, 120, 160)]
t, st, lg = tactician(us)
PH._set(t, PH.state(t), "A1.3", "off")
out = []
for tk, sp in ((500, 0.0), (503, 0.0), (510, 3.0), (517, 3.0)):
    st = dict(st, tick=tk)
    t.siege_motion.speed = lambda uid, span=4, v=sp: v
    PH.unit(t, st["by_id"]["A1.3"], REL, set(DB.get(HOP).get("active_abilities") or []), t.foes(st), st, out)
check("2c a relief that does not run yet gets no on (no on then off at its start), then stays off while it runs",
      out == [] and PH.state(t).belief["A1.3"] == "off" and any("relief starts" in x for x in ph5(lg)), (out, ph5(lg)))
PUR = {"name": "Pursue", "units": ["A1.3"], "task": "attack", "target": "E1.2", "run": True, "pursue": True}
o, lg, _t = run([unit("E1.2", HAST, 0, 120, 160)], g=PUR, moving=3.0)
check("2d a moving pursuit job: off (PH5 pursuit)", o == [OFF] and any("PH5 pursuit" in x for x in ph5(lg)), ph5(lg))

print("--- 3. only missiles in front (owner rule 3)")
o, lg, _t = run([unit("E1.2", SLING, 0, 110, 100)])
check("3a only slingers 110 m in front, no melee within 80 m: off",
      o == [OFF] and any("only missiles in front (E1.2" in x for x in ph5(lg)), (o, ph5(lg)))
o, lg, _t = run([unit("E1.2", HA, 30, 120, 80)])
check("3b only missile cavalry in front: off", o == [OFF] and any("only missiles" in x for x in ph5(lg)), ph5(lg))
o, lg, _t = run([unit("E1.2", SLING, 0, 110, 100), unit("E1.6", HAST, -70, 30, 160)])
o2, lg2, _t = run([dict(unit("E1.2", SLING, 0, 110, 100), ammo=0.0)])
check("3c slingers in front with heavy foot 76 m to the side, or slingers without ammunition: stays on",
      o == [] and not ph5(lg) and o2 == [] and not ph5(lg2), (o, ph5(lg), o2, ph5(lg2)))

o, lg, _t = run([unit("E1.2", VEL, 0, 110, 100)])
check("3d only javelin foot (velites, few) in front: not 'only missiles' (owner 05.12.), stays on",
      o == [] and not ph5(lg) and not PHO.shooter(_t, {"type": VEL, "ammo": 1.0}), (o, ph5(lg)))

print("--- 4. melee, hit in the rear (owner rule 4)")
o, lg, _t = run([unit("E1.2", HAST, 0, -15, 160)])
check("4a an enemy in contact behind: off to turn and defend",
      o == [OFF] and any("hit in the rear by E1.2" in x for x in ph5(lg)), (o, ph5(lg)))
o, lg, _t = run([unit("E1.2", HAST, 0, -15, 160)], on=False)
check("4b switch off: NR1d keeps it (no toggle in melee)", o == [] and not ph5(lg), (o, ph5(lg)))
o, lg, _t = run([unit("E1.2", HAST, 18, 0, 160)])
check("4c an enemy in contact at the side only: no PH5 off", o == [] and not ph5(lg), (o, ph5(lg)))
o, lg, _t = run([unit("E1.2", HAST, 15, -6, 160)])
check("4c2 contact about 112 degrees off the facing (rear arc 90, owner 05.12.): off",
      o == [OFF] and any("hit in the rear by E1.2" in x for x in ph5(lg)), (o, ph5(lg)))
_keep_siege = PH._siege
PH._siege = lambda tac: True
try:
    o, lg, _t = run([unit("E1.2", SWORD, 0, 100, 300)])
    o2, lg2, _t = run([unit("E1.2", HAST, 0, -15, 160)])
finally:
    PH._siege = _keep_siege
check("4e siege (owner 05.12.: field battles only): no PH5 off for light foot or rear contact",
      o == [] and o2 == [] and not ph5(lg) and not ph5(lg2), (o, o2, ph5(lg), ph5(lg2)))
o, lg, _t = run([unit("E1.2", HAST, 0, -15, 160), unit("E1.6", HAST, 0, 15, 160)])
check("4d front and rear contact together: today's on stays", o == [] and not ph5(lg), (o, ph5(lg)))

print("--- 5. hold, gates, errors")


class _S:
    belief, sure = {"A1.3": "on"}, {"A1.3": True}


us = [unit("A1.3", HOP, 0, 0), unit("E1.2", HAST, 0, -15, 160)]
t, st, lg = tactician(us, tick=100)
w1 = PHO.adjust(t, _S, st["by_id"]["A1.3"], {}, t.foes(st), st, None, "holds, flanked by E1.2 (NR1d)")
us2 = [unit("A1.3", HOP, 0, 0), unit("E1.6", HAST, 0, 40, 160)]
seq = []
for tk in (103, 106, 109, 111):
    st2 = {"tick": tk, "units": us2, "by_id": {u["id"]: u for u in us2}, "buildings": {}}
    seq.append(PHO.adjust(t, _S, st2["by_id"]["A1.3"], {}, t.foes(st2), st2, "on", "holds the line")[0])
t3, st3, lg3 = tactician([unit("A1.3", HOP, 0, 0), unit("E1.2", SLING, 0, 110, 100)], tick=100)
w3 = PHO.adjust(t3, _S, st3["by_id"]["A1.3"], {}, t3.foes(st3), st3, "on", "holds the line")
us3 = [unit("A1.3", HOP, 0, 0), unit("E1.2", SLING, 0, 110, 100), unit("E1.5", CAV, 30, 50, 100)]
st3 = {"tick": 102, "units": us3, "by_id": {u["id"]: u for u in us3}, "buildings": {}}
w4 = PHO.adjust(t3, _S, st3["by_id"]["A1.3"], {}, t3.foes(st3), st3, "on", "braces against cavalry E1.5 58 m")
check("5a after a rear off the on waits PH5_HOLD_S (10 s), then the normal rule; after a missiles off cavalry near "
      "lets the on pass at once", w1[0] == "off" and seq == [None, None, None, "on"] and w3[0] == "off"
      and w4[0] == "on" and any("on again at once: E1.5" in x for x in lg3), (w1, seq, w3, w4, ph5(lg3)))
check("5b each PH5 decision logged once (off, rule over, hold)",
      len([x for x in lg if x.startswith("PH5: A1.3 phalanx off")]) == 1
      and len([x for x in lg if "hold: no phalanx back on" in x]) == 1
      and len([x for x in lg if "rule over" in x]) == 1, ph5(lg))


class _U:
    belief, sure = {"A1.3": "unknown"}, {}


class _N:
    belief, sure = {"A1.3": "on"}, {"A1.3": False}


t, st, lg = tactician([unit("A1.3", HOP, 0, 0), unit("E1.2", HAST, 0, -15, 160)])
a = PHO.adjust(t, _U, st["by_id"]["A1.3"], {}, t.foes(st), st, None, "x")
t.battle = {"kind": "naval"}
b = PHO.adjust(t, _S, st["by_id"]["A1.3"], {}, t.foes(st), st, None, "x")
t.battle = {}
c = PHO.adjust(t, _S, st["by_id"]["A1.3"], {}, t.foes(st), st, "off", "marches 80 m")
n = PHO.adjust(t, _N, st["by_id"]["A1.3"], {}, t.foes(st), st, None, "x")
check("5c unknown or not sure belief, naval battle, today's off: wish unchanged",
      a == (None, "x") and b == (None, "x") and c == ("off", "marches 80 m") and n == (None, "x"), (a, b, c, n))
t2, st, lg2 = tactician([unit("A1.3", HOP, 0, 0), unit("E1.2", HAST, 0, -15, 160)])
t2.db = None
r1 = PHO.adjust(t2, _S, st["by_id"]["A1.3"], {}, [dict(st["by_id"]["E1.2"], x=None)], st, "on", "y")
r2 = PHO.adjust(t2, _S, st["by_id"]["A1.3"], {}, [dict(st["by_id"]["E1.2"], x=None)], st, "on", "y")
check("5d a broken input never raises: wish unchanged, one PH5 error line",
      r1 == ("on", "y") and r2 == ("on", "y") and len([x for x in lg2 if x.startswith("PH5 error")]) == 1, lg2)

print("--- 6. full step: real Commander over a SceneSim")


def run_sim(on, role="AI attacker", ticks=40):
    for fn in os.listdir(SC.GAME_DIR):
        p = os.path.join(SC.GAME_DIR, fn)
        if fn != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    SC._write_prebattle(role)
    u = SC.unit
    A = [u("A1.1", "Rom_General", 0, -360), u("A1.2", "Gre_Hoplites", -30, -300, men=120),
         u("A1.3", "Gre_Hoplites", 30, -300, men=120)]
    E = [u("E1.1", "Rom_General", 0, 360), u("E1.2", "Rom_Velites", -30, -190, men=400, width=80),
         u("E1.3", "Rom_Velites", 30, -190, men=400, width=80)]
    sim = SC.SceneSim(A + E, {"E1.2": SC.hold(), "E1.3": SC.hold()})
    logs, sent = [], []
    PHO.PH5_ON = on
    try:
        GF.new_battle(SC.DB, logs.append, None)
        cmd = G2.Commander(G2.NoBackend(), SC.DB, SC.GAME_DIR, logs.append, G2.NullDiag())
        cmd.level = "easy"
        seq_ = 1000
        for _ in range(ticks):
            sim.step()
            st_ = X.parse_state(sim.state_text())
            lines_ = cmd.tick(st_) or []
            sent.append(sorted(lines_))
            if lines_:
                seq_ += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq_, "\n".join(lines_)))
        cmd.close()
    finally:
        PHO.PH5_ON = KEEP
    return sent, logs


s_on, l_on = run_sim(True)
s_off, l_off = run_sim(False)
s_d, l_d = run_sim(True, "AI defender", 30)
bad = [x for x in l_on + l_off if "PH5 error" in x or "Traceback" in x]
ph_on = [x for x in l_on if x.startswith("PH5:")]
off_lines = [x for t_ in s_on for x in t_ if ",ability," in x]
check("6a PH5 on (TWAI attacks, the block toggles on first: a sure belief): no error line, the light velites switch "
      "the hoplites off (a PH5 line and more ability lines than with PH5 off)",
      not bad and ph_on and len(off_lines) > sum(1 for t_ in s_off for x in t_ if ",ability," in x), (bad[:2], ph_on[:3]))
check("6b PH5 off: no PH5 line (today's behaviour); PH5 on with only the start assumption (defender): no PH5 line",
      not [x for x in l_off + l_d if x.startswith("PH5")], [x for x in l_off + l_d if x.startswith("PH5")][:3])
for x in ph_on[:2]:
    print("      " + x)
print("      SceneSim: %d of %d ticks differ between PH5 on and off, PH5 lines on: %d" % (
    sum(1 for a_, b_ in zip(s_on, s_off) if a_ != b_), len(s_on), len(ph_on)))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
