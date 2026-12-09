"""test_twai_arb7e.py - ARB7e: gait under the phase pace policy (twai_gaitrule.py, switch ARB7E_MODE).
Form and hold: a unit may run to its slot (RN1b). Advance: the line walks together (no run into contact). Engage and
pursuit: the job sets the gait. Escapes, exits, SV1, reflexes, attack runs and riders keep running. RN1B_NO_PHASES is
unread when live. Section G runs Tactician.step plus the Executor (the RN1b F2 to F4 scene, hold and advance).
Synthetic positions in metres, types and speeds from twai_units.json.
Start: python twai_dev\\tests\\test_twai_arb7e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
import twai_arbiter as ARB  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_flankrule as FLR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_pikefront as PF  # noqa: E402
import twai_formrun as RN  # noqa: E402
import twai_gaitrule as GR  # noqa: E402
import twai_propose as PRO  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, SWORD, GEN, ECAV = ("AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General", "Car_General")
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": width, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, us, field=True):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": "battle"}
    if field:
        st["pa1_field"] = True
    return st


class Tac:
    def __init__(self, phase):
        self.phase, self.logs = phase, []

    def log(self, s):
        self.logs.append(s)


def mv(name, ids, run=True, task="move"):
    g = {"name": name, "units": list(ids), "task": task, "to": [0.0, 0.0], "run": run}
    if task == "attack":
        g = {"name": name, "units": list(ids), "task": "attack", "target": "E1.2", "run": run}
    return g


US = [unit("A1.2", HOP, -40, 0), unit("A1.3", HOP, 0, 0), unit("A1.5", ECAV, 80, 0), unit("A1.1", GEN, 0, -80),
      unit("E1.2", SWORD, 0, 300)]


def run_pass(phase, groups, mode="live", field=True):
    old = GR.ARB7E_MODE
    GR.ARB7E_MODE = mode
    try:
        t = Tac(phase)
        GR.apply(t, scene(100, US, field), groups, [])
        return groups, t.logs
    finally:
        GR.ARB7E_MODE = old


# ---------------------------------------------------------------- A. policy table
check("A1 policy: form and hold may run to the slot, advance walks in line, engage and pursuit by job, deploy none",
      [GR.policy(Tac(p)) for p in ("form", "hold", "advance", "engage", "pursuit", "deploy")]
      == ["slot", "slot", "line", "job", "job", None] and GR.ARB7E_MODE == "live")   # owner 04.12.: live

# ---------------------------------------------------------------- B. RN1b gate (u_run_blocked)
FST = scene(1, US)
check("B1 live, slot on: hold allows a unit-level run, advance, engage and pursuit block it",
      [GR.u_run_blocked(Tac(p), FST, ("x",)) for p in ("hold", "form", "advance", "engage", "pursuit")]
      == [False, False, True, True, True])
GR.ARB7E_MODE = "off"
b2 = GR.u_run_blocked(Tac("advance"), FST, ()) is False and GR.u_run_blocked(Tac("advance"), FST, ("advance",))
GR.ARB7E_MODE = "live"
check("B2 off, or live without a field slot (siege): the old list decides (an empty list lets advance run)",
      b2 and GR.u_run_blocked(Tac("advance"), scene(1, US, field=False), ()) is False)


def rn_direct(phase):
    """RN.apply on a far reinforcement with E1.2 there first (the RN1b E scene), phase as given."""
    us = [unit("A1.15", HOP, 0, -300), unit("E1.2", SWORD, 0, 330)]
    st = scene(200, us)
    t = T.Tactician(DB, log=lambda s: None)
    t.battle = {"kind": "field", "ai": "defender"}
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": "defend"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in us}
    t.notes, t.tick = {}, 200
    g = [{"name": "Line 1", "units": ["A1.15"], "task": "move", "to": [0.0, 0.0], "shape": "line", "face": [0, 300],
          "run": False}]
    RN.apply(t, st, g, [us[1]])
    return g[0]


old_list = RN.RN1B_NO_PHASES
RN.RN1B_NO_PHASES = ()
try:
    live_adv, live_hold = rn_direct("advance"), rn_direct("hold")
    GR.ARB7E_MODE = "off"
    off_adv = rn_direct("advance")
finally:
    GR.ARB7E_MODE = "live"
    RN.RN1B_NO_PHASES = old_list
check("B4 live: RN1B_NO_PHASES unread (emptied list, advance still gives no rn1b), hold still runs",
      not live_adv.get("rn1b") and live_hold.get("rn1b") == ["A1.15"], (live_adv, live_hold))
check("B5 off: the emptied list is read again (advance gives rn1b: proof the gate switched)",
      off_adv.get("rn1b") == ["A1.15"], off_adv)

# ---------------------------------------------------------------- C. the slot pass
g, lg = run_pass("advance", [mv("Line 1", ["A1.2", "A1.3"])])
check("C1 advance, live: a running foot line group walks, one ARB7e line",
      g[0]["run"] is False and sum(1 for x in lg if x.startswith("ARB7e: ")) == 1, (g, lg))
g2, lg2 = run_pass("advance", [{"name": "Line 1", "units": ["A1.2"], "task": "move", "to": [0, 0], "run": False,
                                 "rn1b": ["A1.2"]}])
check("C2 advance, live: an rn1b list on a line group is dropped", "rn1b" not in g2[0] and g2[0]["run"] is False, g2)
g, lg = run_pass("advance", [mv("Line 1", ["A1.2", "A1.3"])], mode="shadow")
check("C3 shadow: the group keeps its run, one 'ARB7e shadow:' line",
      g[0]["run"] is True and any(x.startswith("ARB7e shadow:") for x in lg), (g, lg))
base = [mv("Line 1", ["A1.2", "A1.3"])]
g, lg = run_pass("advance", [mv("Line 1", ["A1.2", "A1.3"])], mode="off")
g5, lg5 = run_pass("advance", [mv("Line 1", ["A1.2", "A1.3"])], field=False)
check("C4 off, and pa1_field false (siege): groups identical, no log",
      json.dumps(g) == json.dumps(base) and not lg and json.dumps(g5) == json.dumps(base) and not lg5, (g, g5))
outs = []
for ph in ("form", "hold", "engage", "pursuit"):
    g, lg = run_pass(ph, [mv("Line 1", ["A1.2", "A1.3"]), mv("Reserve", ["A1.2"])])
    outs.append(all(x["run"] is True for x in g) and not lg)
check("C5 form, hold, engage, pursuit: running line and reserve groups keep their run (slot and job policy)", all(outs),
      outs)

# ---------------------------------------------------------------- D. exceptions keep running in the advance
EXC = [mv("Escape A1.2", ["A1.2"]), mv("ESC1 A1.3 to spears", ["A1.3"]), mv("Escape SV1 A1.2", ["A1.2"]),
       mv("Retreat A1.3", ["A1.3"]), mv("General escapes GE1 A1.1", ["A1.1"]), mv("CX1 exit A1.5", ["A1.5"]),
       mv("Hammer", ["A1.2"], task="attack"), mv("Claude: A1.3", ["A1.3"]), mv("Plan: hill", ["A1.2"]),
       mv("PIKE1 A1.2 out", ["A1.2"]), mv("Relief MX1 A1.3", ["A1.3"])]
g, lg = run_pass("advance", [dict(x) for x in EXC])
check("D1 advance: escapes, ESC1, SV1, RW1, GE1, CX1 exit, hammer attack, Claude, plan, PIKE1 reflex and F jobs keep "
      "running", all(x["run"] is True for x in g) and not lg, [x["name"] for x in g if x["run"] is not True])
g, lg = run_pass("advance", [mv("Line 1", ["A1.2", "A1.5"]), mv("Flank", ["A1.5"]), mv("General", ["A1.1"])])
check("D2 advance: riders and the general keep their pace (a line group with a rider, a rider flank, the general)",
      all(x["run"] is True for x in g), g)
RID = [mv("JG1 hunt E1.1", ["A1.5"]), mv("Cover MC1 A1.5", ["A1.5", "A1.2"]), mv("Cav group hunt E1.1", ["A1.1", "A1.5"]),
       mv("CS1 sweep", ["A1.5"]), mv("Escape SV2 A1.5", ["A1.5"]), mv("GH2 mass E1.1", ["A1.5"]),
       mv("Hammer left", ["A1.5"]), mv("Pursuit", ["A1.5"]), mv("Hunt E1.1", ["A1.5"])]
g, lg = run_pass("advance", [dict(x) for x in RID])
check("D4 advance (owner): rider jobs ahead of the army keep their gait (JG1, MC1 cover, CMD4 with the general, CS1, "
      "SV2, GH2, hammer, pursuit, hunt)", all(x["run"] is True for x in g) and not lg,
      [x["name"] for x in g if x["run"] is not True])
g, lg = run_pass("advance", [mv("Line 1", ["A1.2", "A1.3"], run=False)])
check("D3 fatigue limit as today: the pass never sets a run (a walking group, e.g. B1b tired, stays walking)",
      g[0]["run"] is False and "rn1b" not in g[0] and not lg, g)


# ---------------------------------------------------------------- G. full step (Tactician.step + Executor)
def g_scene(tick, ez=330.0):
    return scene(tick, [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", HOP, -40, 0), unit("A1.3", HOP, 0, 0),
                        unit("A1.4", HOP, 40, 0), unit("A1.15", HOP, 300, -280), unit("E1.1", ECAV, 0, 420, 100),
                        unit("E1.2", SWORD, 60, ez)], field=False)


def g_run(phase="hold", posture="defend", inject=False, ez=330.0):
    logs = []
    st = g_scene(200, ez)
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender" if posture == "defend" else "attacker"}
    t.phase, t.phase_since, t.plan = phase, 0, {"intent": "x", "posture": posture}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.15": "line1"}
    ex, o, sigs = X.Executor(), {}, []
    orig = T.AQ.run_groups

    def u_writer(tac, st_, groups, foes):   # a unit-level gait writer that ignores the phase (sets run on move groups)
        for gg in groups:
            if gg.get("task") == "move" and "A1.15" in (gg.get("units") or ()):
                gg["run"] = True
        return 1
    if inject:
        T.AQ.run_groups = u_writer
    try:
        for k in range(3):
            st = g_scene(200 + k, ez)
            plan, _ = t.step(st)
            if plan:
                ex.set_plan(plan, st)
                sigs.append(json.dumps(plan["groups"], sort_keys=True, default=str))
            o = ex.step(st)
    finally:
        T.AQ.run_groups = orig
    return o, logs, t.phase, sigs


def both(**kw):
    on = g_run(**kw)
    GR.ARB7E_MODE = "off"
    try:
        off = g_run(**kw)
    finally:
        GR.ARB7E_MODE = "live"
    return on, off


(o_on, l_on, _p, s_on), (o_off, l_off, _p2, s_off) = both()
check("G1 full step (RN1b F2, F3), hold, live: reinforcement A1.15 still runs to its slot, RN1b logged; the block walks",
      o_on["A1.15"][0] == "move" and o_on["A1.15"][3] == "run" and any(x.startswith("RN1b: A1.15") for x in l_on)
      and all(o_on[u][0] == "move" and o_on[u][3] == "walk" for u in ("A1.2", "A1.3", "A1.4")),   # F3: block walks
      (o_on.get("A1.15"), [x for x in l_on if "RN1" in x or "ARB7e" in x]))
check("G2 full step, hold: identical groups and orders with ARB7e off and live (policy slot = today's RN1b list)",
      s_on == s_off and o_on == o_off, (o_on, o_off))
(a_on, al_on, ph_on, as_on), (a_off, al_off, ph_off, as_off) = both(phase="advance", posture="attack", inject=True,
                                                                     ez=200.0)
check("G3 full step, advance with a unit-level run on A1.15 (RN1b F4 scene): off runs (today), live walks in line",
      ph_on == "advance" and a_off["A1.15"][3] == "run" and a_on["A1.15"][3] == "walk"
      and any(x.startswith("ARB7e: ") and "A1.15" in x for x in al_on),
      (ph_on, a_on.get("A1.15"), a_off.get("A1.15"), [x for x in al_on if "ARB7e" in x]))
(b_on, bl_on, ph_b, bs_on), (b_off, bl_off, _p3, bs_off) = both(phase="advance", posture="attack", ez=200.0)
check("G4 full step, advance without a run writer: identical groups and orders off and live, no RN1b run",
      ph_b == "advance" and bs_on == bs_off and b_on == b_off and not any(x.startswith("RN1b:") for x in bl_on),
      (ph_b, b_on.get("A1.15"), b_off.get("A1.15")))
old5 = PRO.ARB5_MODE
PRO.ARB5_MODE = "off"
try:
    c_on = g_run(phase="advance", posture="attack", inject=True, ez=200.0)
finally:
    PRO.ARB5_MODE = old5
check("G5 full step, ARB5 'off' (no slot): ARB7e skipped, today's orders (A1.15 runs as with ARB7e off)",
      c_on[0] == a_off and c_on[3] == as_off, (c_on[0].get("A1.15"), a_off.get("A1.15")))



# ---------------------------------------------------------------- J. riders on their own jobs ahead of the army (owner)
def j_run(mode):
    """Tactician.step + Executor, phase advance: a phase-blind writer adds a JG1 javelin hunt (A1.7, run) and a CMD4
    cavalry group with our general riding ahead (A1.1, A1.8, run), and sets run on the line. -> executor orders."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", HOP, -40, 0), unit("A1.3", HOP, 0, 0), unit("A1.4", HOP, 40, 0),
          unit("A1.7", "Car_Cav", -150, 60), unit("A1.8", "Car_Cav", 150, 60), unit("E1.1", ECAV, 0, 420, 100),
          unit("E1.2", SWORD, 60, 200)]
    t = T.Tactician(DB, log=lambda x: None)
    t.battle = {"kind": "field", "ai": "attacker"}
    t.phase, t.phase_since, t.plan = "advance", 0, {"intent": "x", "posture": "attack"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in us}
    t.notes, t.tick = {}, 200
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.7": "hammer",
               "A1.8": "hammer"}

    def writer(tac, st_, groups, foes):
        take = {"A1.1", "A1.7", "A1.8"}
        for gg in groups:
            gg["units"] = [x for x in gg.get("units") or () if x not in take]
            if gg.get("task") == "move" and ARB.group_owner(gg)[1] == "role":
                gg["run"] = True
        groups[:] = [gg for gg in groups if gg.get("units")]
        groups.append({"name": "JG1 hunt E1.1", "units": ["A1.7"], "task": "move", "to": [-100.0, 380.0],
                       "shape": "free", "positions": [{"unit": "A1.7", "x": -100.0, "z": 380.0}], "run": True})
        groups.append({"name": "Cav group hunt E1.1", "units": ["A1.1", "A1.8"], "task": "move", "to": [60.0, 380.0],
                       "shape": "free", "positions": [{"unit": "A1.1", "x": 40.0, "z": 380.0},
                                                      {"unit": "A1.8", "x": 80.0, "z": 380.0}], "run": True})
        return 1
    old, orig = GR.ARB7E_MODE, T.AQ.run_groups
    GR.ARB7E_MODE, T.AQ.run_groups = mode, writer
    ex, o = X.Executor(), {}
    try:
        for k in range(3):
            st = scene(200 + k, [dict(u) for u in us], field=False)
            plan, _ = t.step(st)
            if plan:
                ex.set_plan(plan, st)
            o = ex.step(st)
    finally:
        GR.ARB7E_MODE, T.AQ.run_groups = old, orig
    return o, t.phase


(j_on, jp_on), (j_off, _jp) = j_run("live"), j_run("off")
gait = lambda o, u: (list(o.get(u) or ()) + [None] * 4)[3]   # noqa: E731
check("J1 full step, advance, live: javelin riders on a JG1 hunt keep their order (the hunt's charge or run, as off)",
      jp_on == "advance" and j_on.get("A1.7") == j_off.get("A1.7")
      and (gait(j_on, "A1.7") == "run" or (j_on.get("A1.7") or ("",))[0] == "attack"),
      (jp_on, j_on.get("A1.7"), j_off.get("A1.7")))
check("J2 full step, advance, live: a CMD4 cavalry group with our general riding ahead keeps its run (same as off)",
      all(gait(j_on, u) == "run" and gait(j_on, u) == gait(j_off, u) for u in ("A1.1", "A1.8")),
      (j_on.get("A1.1"), j_on.get("A1.8"), j_off.get("A1.1")))
check("J3 full step, advance, live: the line foot in the same step walks (off: it runs)",
      all(gait(j_on, u) == "walk" for u in ("A1.2", "A1.3", "A1.4"))
      and any(gait(j_off, u) == "run" for u in ("A1.2", "A1.3", "A1.4")),
      ({u: j_on.get(u) for u in ("A1.2", "A1.3", "A1.4")}, {u: j_off.get(u) for u in ("A1.2", "A1.3")}))


# ---------------------------------------------------------------- H. full step, real Commander over scene 1
def h_run(mode):
    """Scene 1 (line against line, AI attacker) 150 ticks; a unit-level gait writer that ignores the phase sets run on
    every role move group (TERR2c's slot). Returns (logs, [(tick, phase, sent lines)])."""
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    del FLR._LINES[:]
    del PF._LINES[:]
    PF._SAID.clear()

    def u_writer(tac, st_, groups, foes):
        for gg in groups:
            if gg.get("task") == "move" and ARB.group_owner(gg)[1] == "role":
                gg["run"] = True
        return 1
    old, orig = GR.ARB7E_MODE, T.AQ.run_groups
    GR.ARB7E_MODE, T.AQ.run_groups = mode, u_writer
    try:
        sim, role = S.scene1()
        S._write_prebattle(role)
        logs, rec, seq = [], [], 1000
        GF.new_battle(S.DB, logs.append, None)
        cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
        cmd.level = "easy"
        for i in range(150):
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            cls = {x: ARB.group_owner(gg)[1] for gg in (cmd.tac.last_groups or ()) for x in gg.get("units") or ()}
            rec.append((i, cmd.tac.phase, [x for x in lines if cls.get(x.split(",")[0][2:]) == "role"]))
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        cmd.close()
        return logs, rec
    finally:
        GR.ARB7E_MODE, T.AQ.run_groups = old, orig


def line_runs(rec):
    """Sent run orders of the line foot (A1.2 to A1.5) in a role group while the phase is advance (F jobs such as FLD7
    overlap or SP3 spear guard keep their own gait)."""
    return [(i, x) for i, p, ls in rec if p == "advance" for x in ls
            if x.split(",")[0] in ("o=A1.2", "o=A1.3", "o=A1.4", "o=A1.5") and ",run," in x]


h_on, h_off = h_run("live"), h_run("off")
adv_on = [i for i, p, _ in h_on[1] if p == "advance"]
check("H1 full step (Commander, scene 1), control off: the line foot gets run orders in the advance (the old fault)",
      len(line_runs(h_off[1])) > 0, line_runs(h_off[1])[:3])
check("H2 full step, live: the line walks together in the advance (no run order to the role foot A1.2 to A1.5), ARB7e logged",
      len(adv_on) > 20 and not line_runs(h_on[1]) and any(x.startswith("ARB7e: ") for x in h_on[0]),
      (len(adv_on), line_runs(h_on[1])[:3]))
check("H3 full step, live: riders and the general keep running in the advance (hammers, general)",
      any(x.split(",")[0] in ("o=A1.1", "o=A1.7", "o=A1.8") and ",run," in x
          for i, p, ls in h_on[1] if p == "advance" for x in ls), adv_on[:3])   # role groups of riders and general

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
