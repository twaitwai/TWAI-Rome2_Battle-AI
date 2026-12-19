"""test_twai_rear1.py - REAR1 (twai_reararrive.py): own reinforcements arriving behind his lines attack his rear at once
(owner rule 02.12.): no line role (LATE1), no GATHER1 meeting point, no walk round him; his units in melee with our
line are hit first. Arrivals on our side of him keep today's path. Synthetic positions in metres: our line faces west
to him (sections A to D, full Tactician.step); section E runs the real Commander over a SceneSim (full step, executor).
Start: python twai_dev\\tests\\test_twai_rear1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_exec as X  # noqa: E402
import twai_gather as GTR  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_late as LT  # noqa: E402
import twai_reararrive as RA  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, GEN, HAS, CAV = "Gre_Hoplites", "Rom_General", "Rom_Hastati", "Rom_Equites"
ARCH = "3c_Aux_Archers"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=90, general=False, ammo=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) or role == "general" else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 270.0 if uid[0] == "A" else 90.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": ammo, "general": general or uid in ("A1.1", "E1.1"), "width": 30.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def main_army():
    return [unit("A1.1", GEN, 340, 0, 40)] + [unit("A1.%d" % (i + 2), HOP, 270, -60 + 30 * i) for i in range(5)]


def enemy(x=250.0):
    """His line at x (default 20 m in front of our line at 270: in melee), his general behind it."""
    return [unit("E1.1", GEN, x - 80, 0, 40), unit("E1.2", HAS, x, -30), unit("E1.3", HAS, x, 30)]


def scene(tick, us, phase="battle"):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": phase}


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.plan = {"intent": "x", "posture": "defend", "anchor": [270.0, 0.0], "face": [-30.0, 0.0]}
    t.anchor, t.face, t.front_ref = (270.0, 0.0), (-30.0, 0.0), None
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2", "A1.6": "line2"}
    t.notes, t.tick = {}, 10
    return t


def glog(logs, word="REAR1"):
    return [x for x in logs if word in str(x)]


def run(extra_at, n=4, on=True, foes=enemy, prep=None):
    """n full Tactician.step from tick 10; from tick 11 the units of extra_at(tick) stand on the field too."""
    logs = []
    t = tactician(logs)
    if prep:
        prep(t)
    old = RA.REAR1_ON
    RA.REAR1_ON = on
    plans = []
    try:
        for k in range(n):
            us = main_army() + foes() + (extra_at(10 + k) if k else [])
            st = scene(10 + k, us)
            t.init_men = {u["id"]: u["men"] for u in us}
            plan, _ = t.step(st, {})
            plans.append(plan)
    finally:
        RA.REAR1_ON = old
    return t, logs, plans, st


def grp(plan, uid):
    return [g for g in (plan or {}).get("groups") or [] if uid in (g.get("units") or [])]


def rgrp(plan, uid):
    return [g for g in grp(plan, uid) if str(g.get("name", "")).startswith("REAR1")]


BEHIND = lambda k: [unit("A1.20", HAS, -100, -20), unit("A1.21", HAS, -100, 20), unit("A1.22", CAV, -90, 0)]   # noqa
FRONT = lambda k: [unit("A1.20", HAS, 600, -250)]   # noqa: E731  behind our own line (the LATE1 test spot)

print("--- A. arrivals behind his lines (full Tactician.step, his line in melee with ours)")
t, logs, plans, st = run(BEHIND)
s = t.__dict__.get("_rear1") or {}
check("A1 the three arrivals behind him are classified rear, logged once; 'REAR1: A1.20 hits E1.x in the rear'",
      all(s.get("kind", {}).get(u) == "rear" for u in ("A1.20", "A1.21", "A1.22"))
      and len(glog(logs, "arrived behind his lines")) == 1
      and any("REAR1: A1.20 hits E1." in x and "in the rear (in melee with A1." in x for x in logs),
      (s.get("kind"), glog(logs)))
check("A2 no line role for them although LATE1 ran first: foot 'rear1', the rider hammer_left or hammer_right",
      t.roles.get("A1.20") == t.roles.get("A1.21") == RA.REAR1_ROLE
      and t.roles.get("A1.22") in ("hammer_left", "hammer_right"),
      {u: t.roles.get(u) for u in ("A1.20", "A1.21", "A1.22")})
gs = [g for u in ("A1.20", "A1.21", "A1.22") for g in rgrp(plans[1], u)]
check("A3 on their first tick each gets a REAR1 attack group (existing order kind 'attack')",
      len(gs) == 3 and all(g["task"] == "attack" and g.get("target") for g in gs), gs)
check("A4 the targets are his units in melee with our line, both hit (REAR1_PER_TARGET), not his free general",
      {g["target"] for g in gs} == {"E1.2", "E1.3"}, [g["target"] for g in gs])
check("A5 rear hits: each target has a REAR1 attack_from rear, run (F3 may put a second one on its flank)",
      all(any(g["target"] == e and g.get("attack_from") == "rear" for g in gs) for e in ("E1.2", "E1.3"))
      and all(g.get("attack_from") in ("rear", "flank") and g.get("run") for g in gs), gs)
last = {u: [g for g in t.last_groups if u in (g.get("units") or [])] for u in ("A1.20", "A1.21", "A1.22")}
check("A6 two ticks later: the same targets (one hit log per unit), still one REAR1 group each (no line slot)",
      [g["target"] for g in gs] == [g["target"] for u in ("A1.20", "A1.21", "A1.22") for g in last[u]]
      and all(len(v) == 1 and v[0]["name"].startswith("REAR1") for v in last.values())
      and len([x for x in logs if "REAR1: A1.20 hits" in x]) == 1, (last, glog(logs)))

print("--- B. switch off, arrivals in front, edges")
t0, logs0, plans0, _ = run(BEHIND, on=False)
check("B1 switch off: no REAR1 state, log or group; LATE1's line role as today",
      "_rear1" not in t0.__dict__ and not glog(logs0) and not rgrp(plans0[1], "A1.20")
      and t0.roles.get("A1.20") in ("line1", "line2", "reserve"), (t0.roles.get("A1.20"), glog(logs0)))
tf, logsf, plansf, _ = run(FRONT)
tf0, _l, plansf0, _ = run(FRONT, on=False)
check("B2 an arrival behind our own line is 'front': today's role and orders (plans equal to the switch off)",
      (tf.__dict__.get("_rear1") or {}).get("kind", {}).get("A1.20") == "front" and plansf == plansf0
      and tf.roles.get("A1.20") == tf0.roles.get("A1.20")
      and any("REAR1: A1.20 arrived on our side of him: today's path" in x for x in logsf),
      (tf.roles.get("A1.20"), tf0.roles.get("A1.20"), glog(logsf)))
SIDE = lambda k: [unit("A1.20", HAS, -100, 700)]   # noqa: E731  past his centre but far beside his line
RA.REAR1A_ON = False   # GT-ATT-1812: B4 pins the box rule; the owner's angle rule 18.12. (117 deg from his facing
try:                   # = behind him) is tested in test_twai_gtatt1812.py
    ts, logss, planss, _ = run(SIDE)
finally:
    RA.REAR1A_ON = True
check("B4 an arrival past his centre but far beside his spread is not behind his lines",
      (ts.__dict__.get("_rear1") or {}).get("kind", {}).get("A1.20") == "front" and not rgrp(planss[1], "A1.20"),
      glog(logss))
FOOT = lambda x=250.0: [unit("E1.2", HAS, x, -30), unit("E1.3", HAS, x, 30), unit("E1.4", HAS, x, 0)]   # noqa: E731
FAR = lambda: FOOT(-450.0)   # noqa: E731  no free enemy riders (SW1 and MS1 safety rules would act first)
BEHIND_FAR = lambda k: [unit("A1.20", HAS, -700, -20)]   # noqa: E731
tn, logsn, plansn, _ = run(BEHIND_FAR, foes=FAR)
gn = rgrp(plansn[1], "A1.20")
check("B5 nothing in melee with our line: the rear arrival attacks his nearest unit at once, straight (no run round)",
      len(gn) == 1 and gn[0]["target"] in ("E1.2", "E1.3", "E1.4") and not gn[0].get("attack_from")
      and any("REAR1: A1.20 attacks E1." in x and "at once" in x for x in logsn), (gn, glog(logsn)))
MIS = lambda k: [unit("A1.20", ARCH, -100, -20, ammo=20), unit("A1.21", HAS, -90, -40), unit("A1.22", HAS, -90, 0)]  # noqa
tm, logsm, plansm, stm = run(MIS, foes=FOOT)
gm = [g for g in RA.groups(tm, stm, tm.foes(stm), set()) if g["units"] == ["A1.20"]]
fin = [g for g in tm.last_groups if "A1.20" in (g.get("units") or [])]
check("B7 a missile arrival shoots from where it stands (keep_range_m, no attack_from); MS1's escort rule keeps it "
      "beside its own arrived foot, on his far side (no walk to our line)",
      len(gm) == 1 and gm[0].get("keep_range_m") and not gm[0].get("attack_from") and len(fin) == 1
      and (fin[0]["name"].startswith("REAR1") or (fin[0].get("to") and fin[0]["to"][0] < 150))
      and tm.roles.get("A1.20") not in ("line1", "line2", "reserve"), (gm, fin, tm.roles.get("A1.20")))
GENA = lambda k: [unit("A2.1", GEN, -100, 0, 40, general=True), unit("A2.2", HAS, -100, 30)]   # noqa: E731
tg, logsg, plansg, _ = run(GENA)
check("B8 an arriving general keeps the general role and gets no REAR1 group; his foot attacks",
      tg.roles.get("A2.1") == "general" and not rgrp(plansg[1], "A2.1") and rgrp(plansg[1], "A2.2"),
      (tg.roles.get("A2.1"), [g.get("name") for g in grp(plansg[1], "A2.1")]))
th, logsh, plansh, _ = run(BEHIND, prep=lambda t: setattr(t, "hopeless", True))
check("B9 battle lost (hopeless): no REAR1 group, the withdrawal takes them, logged once",
      not rgrp(plansh[1], "A1.20") and len(glog(logsh, "REAR1: battle lost")) == 1, glog(logsh))

print("--- C. unit checks: precedence, deploy, siege, GATHER1 skip")
tu, lu, pu, stu = run(BEHIND, n=2)
used = {"A1.20"}
out = RA.groups(tu, stu, tu.foes(stu), used)
check("C1 a unit already used (a directive or Claude task) gets no REAR1 group",
      "A1.20" not in [u for g in out for u in g["units"]] and {"A1.21", "A1.22"} <= used, out)
td = tactician([])
std = scene(1, main_army() + enemy(), phase="deploy")
td.phase = "deploy"
RA.groups(td, std, td.foes(std), set())
check("C2 deployment: the deployed ids are the start army, nothing classified",
      td._rear1["base"] >= {"A1.2", "A1.6"} and not td._rear1["kind"], td._rear1)
sieges = []
for attr in ("siege_att", "siege_def"):
    lg = []
    tq = tactician(lg)
    setattr(tq, attr, lambda: True)
    tq.siege_attack_finish = tq.siege_finish = lambda st, foes, groups, used: ({"groups": groups}, None)
    for k in range(3):
        us = main_army() + enemy() + (BEHIND(10 + k) if k else [])
        stq = scene(10 + k, us)
        tq.init_men = {u["id"]: u["men"] for u in us}
        tq.step(stq, {})
    sieges.append("_rear1" not in tq.__dict__ and not glog(lg))
check("C3 siege attack and siege defence: the step returns before the hook (no REAR1 state, no log)",
      sieges == [True, True], sieges)
seen = []
old_cl = GTR._clusters
GTR._clusters = lambda units: seen.append(sorted(u["id"] for u in units)) or []
try:
    own = tu.own(stu)
    gs1 = GTR.state(tu)
    gs1["base"] = {u["id"] for u in main_army()}
    gs1["done"] = set()
    GTR._start(tu, stu, gs1, 11, own, tu.foes(stu))
    RA.REAR1_ON = False
    GTR._start(tu, stu, gs1, 11, own, tu.foes(stu))
finally:
    RA.REAR1_ON = True
    GTR._clusters = old_cl
check("C4 GATHER1 skips the rear arrivals (no part, no meeting point); switch off: they are an arrived part again",
      len(seen) == 1 and seen[0] == ["A1.20", "A1.21", "A1.22"], seen)

print("--- D. a later plan cannot put them back into a line slot")
td2, logsd2, plansd2, _ = run(BEHIND, n=3, prep=None)
td2.roles["A1.20"] = "line1"   # as a set_plan from Claude would
us = main_army() + enemy() + BEHIND(13)
std2 = scene(13, us)
td2.step(std2, {})
check("D1 a line role from a later plan is replaced by the REAR1 role again in the next step",
      td2.roles.get("A1.20") == RA.REAR1_ROLE, td2.roles.get("A1.20"))

print("--- E. real Commander over a SceneSim (full step, executor), his line in melee with ours")


def run_sim(on=True, ticks=50, at=4):
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    u = S.unit
    A = [u("A1.1", GEN, 0, -300), u("A1.2", HOP, -40, 35), u("A1.3", HOP, 0, 35), u("A1.4", HOP, 40, 35)]
    E = [u("E1.2", HAS, -40, 60), u("E1.3", HAS, 0, 60), u("E1.4", HAS, 40, 60)]   # foot only, in melee with ours
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    late = S.SceneSim([u("A1.20", HAS, -20, 250), u("A1.21", HAS, 20, 250)]).units
    logs, sent = [], []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    old = RA.REAR1_ON
    RA.REAR1_ON = on
    seq, start, phases = 1000, None, []
    try:
        for k in range(ticks):
            if k == at:
                sim.units.update(late)
                start = (sim.units["A1.20"].x, sim.units["A1.20"].z)
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            sent.append(sorted(lines))
            m = (getattr(cmd.ex, "mem", {}) or {}).get("A1.20") or {}
            phases.append(m.get("phase"))
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    finally:
        RA.REAR1_ON = old
    cmd.close()
    return sent, logs, cmd, sim, start, phases


s_on, l_on, c_on, sim_on, p0, ph_on = run_sim()
s_off, l_off, c_off, sim_off, _p, ph_off = run_sim(on=False)
att = [x for ls in s_on for x in ls if x.startswith("o=A1.20,attack,E1.")]
check("E1 full step: A1.20 runs to his rear and gets an attack order line on his units in melee with our line",
      bool(att), [x for ls in s_on for x in ls if x.startswith("o=A1.20")][:4])
a20 = sim_on.units["A1.20"]
check("E2 no walk round him: A1.20 closed in on his line from behind (z went down, never beside his line ends)",
      a20.z < p0[1] - 20 and abs(a20.x) < 120, (p0, a20.x, a20.z))
check("E3 the executor's run-up stays in the 'rear' phase (never 'around' his flank)",
      "rear" in ph_on and "around" not in ph_on, ph_on)
check("E4 REAR1 ran in the Commander (log, no error); switch off: no REAR1 log, other orders",
      glog(l_on, "arrived behind his lines") and not glog(l_on, "REAR1 error") and not glog(l_off, "REAR1")
      and s_on != s_off,
      (glog(l_on)[:3], [x for ls in s_off for x in ls if x.startswith("o=A1.20")][:3]))
check("E5 GATHER1 started no gather and LATE1 left no line role on them",
      not glog(l_on, "GATHER1: reinforcements") and c_on.tac.roles.get("A1.20") not in ("line1", "line2", "reserve"),
      (glog(l_on, "GATHER1"), c_on.tac.roles.get("A1.20")))

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
