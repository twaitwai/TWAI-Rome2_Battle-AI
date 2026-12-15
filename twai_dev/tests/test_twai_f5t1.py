"""test_twai_f5t1.py - F5T1: the rider melee policy table (twai_ridertable.py; hooks in twai_cavcycle._cav and
twai_cavexit.f5_out). Owner A4b and A: a losing rider against as fast or faster enemy riders stays unless own free
spears are within about 100 m and no help wins together; it leaves only when faster; against foot CX1 as today.
Night decision 2: the F5 contact time ends only F5's own jobs (task, safety and higher claims keep the rider), CX1's
losing exit still applies. Synthetic scenes (positions in metres, types from twai_units.json), H1 a stub, losses set
by the test. Start: python twai_dev\\tests\\test_twai_f5t1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_MODEL_ON = False   # STR1b pin 09.12.: red since the fitted model (70cb6b7): owner A scene measured on cost
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12.: the same scene on cost
import copy
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

import twai_tactics as T  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_strikecycle as CY  # noqa: E402
import twai_arbclaim as ACL
import twai_cavcycle as CC
import twai_cavexit as CX
import twai_cavspear as CSP
import twai_genplus as GNP
import twai_meleecav as MCV
import twai_ridertable as RT

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False
T.F5_ON = True
GNP.GN1_ON = False        # GN1's forecast is not under test here (as test_twai_cx1.py)
CX.CX1_ON = MCV.MCAV1_ON = True
CX.CX1_ESC_RATIO_ON = False   # pin 14.12.: these scenes ride out at a small speed edge (old plain faster test); the new ratio is tested in test_twai_cx1_esc_1412.py
RT.F5T1_ON = True         # the package under test (the regression may run the file with the switch off)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


# A1.5 7.0 m/s shock_cav; E1.3 7.0 (as fast), E1.5 7.5 (faster), E1.1 6.5 (slower); A1.4 spears (hastati, spear flag)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("GAR_Gre_Armed_Citizens", "inf"),
         "A1.4": ("Rom_Hastati_Early_Allied", "inf"), "A1.5": ("MERC_Sam_Hired_Riders", "cav"),
         "A1.7": ("3c_Ala_Alani_Horsemen", "cav"), "E1.1": ("Rom_General", "cav"),
         "E1.2": ("GAR_Gre_Armed_Citizens", "inf"), "E1.3": ("3c_Ala_Armoured_Steppe_Lancers", "cav"),
         "E1.4": ("Gre_Bronze_Shield_Pike", "inf"), "E1.5": ("AOR_44_Tarantine_Cav", "cav"),
         "E1.6": ("GAR_Gre_Armed_Citizens", "inf")}


def unit(uid, x, z, men=100, **kw):
    typ, kind = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
         "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, us):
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

    def update(self, tac, st):
        pass


def tactician(logs, lost=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -40.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_right", "A1.7": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    lost = lost or {}
    t.losses = lambda uid, now, span=10: lost.get(uid, 0)
    return t


def attack(uid, target, name=None):
    return {"name": name or "Hammer %s" % uid, "units": [uid], "task": "attack", "target": target, "run": True,
            "on_target_lost": "nearest"}


def run(t, tick, us, groups):
    st = scene(tick, us)
    t.notes = {}
    t.kick.clear()
    gs = copy.deepcopy(groups)
    CC.apply(t, st, gs, t.foes(st))
    return {x: g for g in gs for x in g["units"]}, st


def far_foot():
    return [unit("A1.3", 0, -300)]   # own foot far off: no help within 25 s, no spear


def lose_run(enemy, extra=(), switch=True, siege=False, lost=None):
    """A losing A1.5 (8 men in 10 s, he lost 1) in contact with enemy 15 m off; one tick. (groups, tac, logs)."""
    lg = []
    tt = tactician(lg, lost=lost or {"A1.5": 8, enemy: 1})
    if siege:
        tt.siege_def = lambda: True
    us = far_foot() + [unit("A1.5", 100, 20, men=30), unit(enemy, 100, 35)] + list(extra)   # a worn rider
    RT.F5T1_ON = switch
    try:
        gg, _ = run(tt, 1, us, [attack("A1.5", enemy)])
    finally:
        RT.F5T1_ON = True
    return gg, tt, lg


def why(t, uid="A1.5"):
    return (t._f5["out"].get(uid) or {}).get("why")


# --- 1. table rows: today's constants ---------------------------------------------------------------------------
v = RT.values()
check("rows hold today's constants: hammer 15 s, spears 5 s, no back 40 m, break 60, A4b 100 m (CX1_CHARGE_M)",
      v[("twai_cavcycle", "F5_CONTACT_S")] == CC.F5_CONTACT_S == 15 and v[("twai_cavspear", "SP2_CONTACT_S")]
      == CSP.SP2_CONTACT_S == 5 and v[("twai_cavcycle", "F5_CAV_NEAR_M")] == 40.0
      and v[("twai_cavcycle", "F5_BREAK")] == 60 and v[("twai_cavexit", "CX1_CHARGE_M")] == 100.0, v)
names = [r[0] for r in RT.ROWS]
check("the table has the rows SR1, CX1, A4b, GN1e, SP2, HAMMER, MCAV1, RX1 and NIGHT2 (in F5's order: SR1 first)",
      all(n in names for n in ("SR1", "CX1", "A4b", "GN1e", "SP2", "HAMMER", "MCAV1", "RX1", "NIGHT2"))
      and names.index("SR1") < names.index("CX1") < names.index("SP2") < names.index("HAMMER"), names)

# --- 2. A4b: a losing rider against as fast riders ----------------------------------------------------------------
g, t, logs = lose_run("E1.3")
check("A4b: losing against the as fast E1.3, no own spears or help: stays, log 'CX1: A1.5 loses against E1.3 but "
      "stays: E1.3 is as fast (7.0 vs 7.0 m/s), no own spears within 100 m'",
      g["A1.5"]["task"] == "attack" and why(t) != "losing"
      and any("CX1: A1.5 loses against E1.3 but stays: E1.3 is as fast (7.0 vs 7.0 m/s), no own spears "
              "within 100 m" in x for x in logs), logs[-3:])
g, t, logs = lose_run("E1.3", switch=False)
check("switch off: the same losing rider gets out as today (why losing, no F5T1 line)",
      why(t) == "losing" and not any(x.startswith("F5T1") for x in logs), (g["A1.5"], logs[-3:]))
g, t, logs = lose_run("E1.3", siege=True)
check("siege (field false): unchanged, out as today, no F5T1 line",
      why(t) == "losing" and not any(x.startswith("F5T1") for x in logs), (g["A1.5"], logs[-3:]))

weak_spears = unit("A1.4", 100, -40, men=3)   # free own spears 60 m off, too weak to win together
g, t, logs = lose_run("E1.3", extra=[weak_spears])
c = ACL.claim_of(t, "A1.5", 1) or {}
check("A4b: own free spears 60 m off and no help that wins: out (why losing), claim CX1 emergency",
      why(t) == "losing" and g["A1.5"]["name"] == "F5 out A1.5" and c.get("src") == "CX1"
      and c.get("cls") == "emergency", (g["A1.5"], c, logs[-3:]))
o = t._f5["out"].get("A1.5") or {}
check("A2b: it rides to ESC1's spear target behind A1.4 seen from E1.3 (beside it, the straight way passes A1.4), "
      "not the CX1 sampled way", o.get("to") is not None and o["to"][1] < -40.0 and abs(o["to"][0] - 100.0) < 70.0
      and not any("exit to" in x for x in logs), (o, logs[-3:]))
check("A4b: log 'F5T1: A1.5 loses against as fast E1.3 but own spears A1.4 are 60 m away: out (owner A4b)'",
      any(x.startswith("F5T1: A1.5 loses against as fast E1.3 but own spears A1.4 are 60 m away") for x in logs),
      logs[-4:])
g, t, logs = lose_run("E1.3", extra=[weak_spears, unit("A1.7", 130, 0)])
check("owner A: spears near and our free rider A1.7 comes, together they win: stays and fights together",
      why(t) != "losing" and g["A1.5"]["task"] == "attack"
      and any("CX1: A1.5 loses against E1.3 but stays: E1.3 is as fast" in x and "A1.7" in x for x in logs),
      (g["A1.5"], logs[-3:]))
g1, t1, l1 = lose_run("E1.3", extra=[unit("A1.4", 100, -40, men=3), unit("E1.6", 100, -52)])
g2, t2, l2 = lose_run("E1.3", extra=[unit("A1.4", 100, -120, men=3)])
check("A4b: own spears bound in melee (not free) or 140 m off (beyond 100 m) do not count: stays",
      why(t1) != "losing" and g1["A1.5"]["task"] == "attack" and why(t2) != "losing", (l1[-2:], l2[-2:]))
g, t, logs = lose_run("E1.5", extra=[unit("A1.4", 100, 95, men=3)])
check("A4b: own spears 75 m off but behind his faster rider (no cover): stays, no F5T1 out",
      why(t) != "losing" and not any(x.startswith("F5T1") for x in logs), (g["A1.5"], logs[-3:]))
lg, lost = [], {"A1.5": 0, "E1.2": 5}
tt = tactician(lg, lost=lost)
us_rx = far_foot() + [unit("A1.5", 100, 20, men=30), unit("E1.2", 100, 35)]
run(tt, 1, us_rx, [attack("A1.5", "E1.2")])   # contact begins while winning
CY._mem(tt)["a"]["A1.5"] = ((100.0, 20.0), (-1.0, 0.0), 0)   # CYC1: it charged in from the east (flank charge)
lost.update({"A1.5": 8, "E1.2": 1})
g, _ = run(tt, 2, us_rx, [attack("A1.5", "E1.2")])
o = tt._f5["out"].get("A1.5") or {}
check("losing against foot: the exit goes the RX1 way out (back the way it came in, to (180, 20))",
      o.get("why") == "losing" and abs(o["to"][0] - 180.0) < 1.0 and abs(o["to"][1] - 20.0) < 1.0, (o, lg[-3:]))

# --- 3. the plain faster test (owner A) and foot -----------------------------------------------------------------
g, t, logs = lose_run("E1.1")
check("faster than its enemy rider (7.0 vs 6.5): leaves (why losing), no F5T1 stay",
      why(t) == "losing" and not any("but stays" in x for x in logs), (g["A1.5"], logs[-3:]))
g, t, logs = lose_run("E1.5")
check("his rider is faster (7.5 vs 7.0), no spears: stays, log '... but stays: E1.5 is faster'",
      why(t) != "losing" and any("CX1: A1.5 loses against E1.5 but stays: E1.5 is faster" in x for x in logs),
      (g["A1.5"], logs[-3:]))
g, t, logs = lose_run("E1.5", extra=[weak_spears])
check("his rider is faster but own free spears are near: out toward safety (A4b 'unless own spears near')",
      why(t) == "losing", (g["A1.5"], logs[-3:]))
g, t, logs = lose_run("E1.2")
check("A4: losing against foot: out (CX1 as today, no F5T1 line)",
      why(t) == "losing" and not any(x.startswith("F5T1") for x in logs), (g["A1.5"], logs[-3:]))
lg = []
tt = tactician(lg)
st = scene(1, [unit("A1.5", 100, 20, type="no_such_unit"), unit("E1.3", 100, 35)])
check("unknown own speed: the table returns OLD (today's CX1 path)",
      RT.rider_rule(tt, st, st["by_id"]["A1.5"], [st["by_id"]["E1.3"]], tt.foes(st), tt.own(st), 1) is RT.OLD)


# --- 4. contact rows and night decision 2 ------------------------------------------------------------------------
def contact_run(uid, enemy, ticks, claim=None, switch=True, name=None):
    """A winning rider in contact for ticks; claim (src) rewritten every tick. (first out tick or None, tac, logs)."""
    lg = []
    tt = tactician(lg, lost={uid: 0, enemy: 5})
    us = far_foot() + [unit(uid, 100, 20), unit(enemy, 100, 35)]
    RT.F5T1_ON = switch
    first = None
    try:
        for k in range(1, ticks + 1):
            if claim:
                ACL.write(tt, uid, claim, "%s job" % claim, k)
            run(tt, k, us, [attack(uid, enemy, name)])
            if first is None and why(tt, uid) is not None:
                first = k
    finally:
        RT.F5T1_ON = True
    return first, tt, lg


f_on, t, logs = contact_run("A1.5", "E1.2", 20)
f_off, _, _ = contact_run("A1.5", "E1.2", 20, switch=False)
check("hammer row: out after 15 s in contact (tick 16), the same tick as with the switch off",
      f_on == 16 and f_off == 16, (f_on, f_off))
f_on, _, _ = contact_run("A1.5", "E1.4", 12)
f_off, _, _ = contact_run("A1.5", "E1.4", 12, switch=False)
f_cmd, _, l_cmd = contact_run("A1.5", "E1.4", 12, name="Cav group 1")
check("spears row (SP2, pikes): out within 5 s of contact, the same tick as with the switch off; a CMD4 'Cav group' "
      "rider on the pikes leaves too (SP2 is a safety exit, not blocked by the job)",
      f_on is not None and f_on <= 6 and f_on == f_off == f_cmd, (f_on, f_off, f_cmd, l_cmd[-3:]))
f_on, t, logs = contact_run("A1.7", "E1.2", 20)
check("MCAV1 row: the winning melee rider stays past 15 s (no out, log 'MCAV1: A1.7 stays')",
      f_on is None and any(x.startswith("MCAV1: A1.7 stays") for x in logs), (f_on, logs[-3:]))
f_on, t, logs = contact_run("A1.5", "E1.2", 20, claim="GH2")
check("night 2: a rider in a task job (GH2, prio 70) is not pulled out by the F5 contact time",
      f_on is None and any(x.startswith("F5T1: A1.5 stays in its GH2 job (task, prio 70)") for x in logs),
      (f_on, logs[-3:]))
f_on, t, logs = contact_run("A1.5", "E1.2", 20, claim="CS1")
check("night 2: a rider in a safety job (CS1, prio 60) is not pulled out by the F5 contact time",
      f_on is None and any("stays in its CS1 job (safety, prio 60)" in x for x in logs), (f_on, logs[-3:]))
res = [contact_run("A1.5", "E1.2", 20, name=n) for n in ("Cav group 1", "CS1 sweep A1.5", "JG1 hunt E1.1")]
check("owner A1: a rider in a CMD4 'Cav group', a CS1 or a JG1 group (no claim) is not pulled out by the contact time",
      all(r[0] is None for r in res) and any("stays in its CMD4 job (safety, prio 60)" in x for x in res[0][2])
      and any("stays in its JG1 job (safety, prio 60)" in x for x in res[2][2]),
      [(r[0], [x for x in r[2] if "F5T1" in x][:1]) for r in res])
lg = []
tt = tactician(lg, lost={"A1.5": 8, "E1.2": 1})
ACL.write(tt, "A1.5", "GH2", "GH2 job", 1)
g, _ = run(tt, 1, far_foot() + [unit("A1.5", 100, 20), unit("E1.2", 100, 35)], [attack("A1.5", "E1.2")])
c = ACL.claim_of(tt, "A1.5", 1) or {}
check("night 2: CX1's losing exit still takes the rider out of a task job (emergency over task 70)",
      why(tt) == "losing" and c.get("src") == "CX1", (g["A1.5"], c, lg[-3:]))

# --- 5. full step guard: real Commander over a SceneSim, losing A1.5 against the as fast E1.3 ----------------------
def g_run(on, ticks=8):
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -300), u("A1.3", "GAR_Gre_Armed_Citizens", 0, -280),
         u("A1.5", "MERC_Sam_Hired_Riders", 100, 20, men=30)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.3", "3c_Ala_Armoured_Steppe_Lancers", 100, 33, men=100)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    lg, seq = [], 1000
    GF.new_battle(S.DB, lg.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, lg.append, G2.NullDiag())
    cmd.level = "easy"
    cmd.tac.losses = lambda uid, now, span=10: {"A1.5": 8, "E1.3": 1}.get(uid, 0)
    RT.F5T1_ON = on
    try:
        for _ in range(ticks):
            sim.step()
            lines = cmd.tick(X.parse_state(sim.state_text())) or []
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    finally:
        RT.F5T1_ON = True
    return lg


l_on, l_off = g_run(True), g_run(False)
check("full step (Commander, SceneSim): the losing A1.5 stays against the as fast E1.3, no error; control switch off: "
      "it gets out (CX1 out line)",
      any(x.startswith("CX1: A1.5 loses against E1.3 but stays: E1.3 is as fast") for x in l_on)
      and not any("F5T1 error" in x or "CX1 error" in x or "F5: error" in x for x in l_on)
      and any(x.startswith("CX1: A1.5 loses against E1.3 (lost 8 men") for x in l_off),
      ([x for x in l_on if "A1.5" in x or "error" in x][:4], [x for x in l_off if "CX1" in x][:2]))

if fails:
    print("RESULT f5t1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT f5t1: OK (0 errors)")
