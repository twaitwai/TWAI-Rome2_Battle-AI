"""test_twai_late1.py - LATE1 (twai_late.py): late own or allied units get their role at once, Claude is asked on own
reinforcements, the GATHER1 meeting point in Claude's briefing; ARB0b (twai_arbiter.py): sent-order churn meter.
Game test 20261202_003728: A1.22 arrived after the plan and held "task: -" in "others" until the next full plan.
Synthetic positions in metres (the main army faces west to him). Section D runs the real Commander over a SceneSim.
Start: python twai_dev\\tests\\test_twai_late1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_arbiter as ARB  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_late as LT  # noqa: E402
import twai_quickask as QA  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, GEN, HAS, CAV = "Gre_Hoplites", "Rom_General", "Rom_Hastati", "Rom_Equites"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=90, general=False):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) or role == "general" else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 270.0 if uid[0] == "A" else 90.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": general or uid in ("A1.1", "E1.1"), "width": 30.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def main_army():
    return [unit("A1.1", GEN, 340, 0, 40)] + [unit("A1.%d" % (i + 2), HOP, 270, -60 + 30 * i) for i in range(5)]


def enemy(x=-450.0):
    return [unit("E1.1", GEN, x - 60, 0, 40), unit("E1.2", HAS, x, -30), unit("E1.3", HAS, x, 30)]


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


def glog(logs, word="LATE1"):
    return [x for x in logs if word in str(x)]


def run(extra_at, n=4, late_on=True):
    """n full Tactician.step from tick 10; from tick 11 the units of extra_at(tick) stand on the field too."""
    logs = []
    t = tactician(logs)
    old = LT.LATE1_ON
    LT.LATE1_ON = late_on
    plans = []
    try:
        for k in range(n):
            us = main_army() + enemy() + (extra_at(10 + k) if k else [])
            st = scene(10 + k, us)
            t.init_men = {u["id"]: u["men"] for u in us}
            plan, _ = t.step(st, {})
            plans.append(plan)
    finally:
        LT.LATE1_ON = old
    return t, logs, plans, st


def others(plan, uid):
    return any(g.get("name") == "others" and uid in (g.get("units") or []) for g in (plan or {}).get("groups") or [])


print("--- A. roles of late units (full Tactician.step)")
late = lambda k: [unit("A1.22", HAS, 600, -250)]   # noqa: E731
t, logs, plans, st = run(late)
dflt = {r["unit"]: r["role"] for r in t.default_plan(st)["roles"]}
check("A1 a late unit gets the set_plan default role on its first tick",
      t.roles.get("A1.22") and t.roles.get("A1.22") == dflt.get("A1.22", "line1"), (t.roles, dflt.get("A1.22")))
check("A2 the late unit is not in the 'others' hold group on its first tick",
      plans[1] is not None and not others(plans[1], "A1.22"), plans[1] and [g.get("name") for g in plans[1]["groups"]])
check("A3 logged once per unit: 'LATE1: A1.22 arrived without a role, gets <role>'",
      len(glog(logs, "LATE1: A1.22 arrived without a role, gets %s" % t.roles.get("A1.22"))) == 1, glog(logs))
check("A4 the roles of the start army stay as planned",
      all(t.roles[u] == r for u, r in tactician([]).roles.items()), t.roles)
t0, logs0, plans0, _ = run(late, late_on=False)
check("A5 switch off: old behaviour, the late unit has no role and holds in 'others', no LATE1 state or log",
      "A1.22" not in t0.roles and others(plans0[1], "A1.22") and not glog(logs0) and "_late1" not in t0.__dict__,
      (t0.roles.get("A1.22"), glog(logs0)))
allied = lambda k: [unit("A2.1", GEN, 600, -280, 40, general=True), unit("A2.2", HOP, 600, -250),   # noqa: E731
                    unit("A2.3", HOP, 600, -220)]
t, logs, plans, st = run(allied)
check("A6 an allied army A2: the late general gets the general rule (role general)", t.roles.get("A2.1") == "general",
      t.roles)
check("A7 its foot (A2.2, A2.3) gets default roles, not 'others'",
      t.roles.get("A2.2") and t.roles.get("A2.3") and not others(plans[1], "A2.2") and not others(plans[1], "A2.3"),
      (t.roles, plans[1] and [g.get("name") for g in plans[1]["groups"]]))
logs = []
t = tactician(logs)
calls = [0]
dp = t.default_plan
t.default_plan = lambda st: (calls.__setitem__(0, calls[0] + 1), dp(st))[1]
st = scene(12, main_army() + enemy())
LT.roles(t, st)
LT.roles(t, st)
n_calls = calls[0]
rout = unit("A1.23", HOP, 600, -250)
rout["routing"] = True
LT.roles(t, scene(12, main_army() + enemy() + [rout]))
t.plan = None
LT.roles(t, scene(12, main_army() + enemy() + [unit("A1.24", HOP, 600, -250)]))
check("A8 cheap: no role-less unit, no default plan computed; a routing unit and a tactician without a plan get no role",
      n_calls == 0 and "A1.23" not in t.roles and "A1.24" not in t.roles, (n_calls, t.roles))
sim = S.SceneSim([S.unit("A1.1", GEN, 0, 0), S.unit("A2.3", HOP, 50, 0), S.unit("E1.2", HAS, 0, 400)])
ps = X.parse_state(sim.state_text())
a2 = ps["by_id"].get("A2.3") or {}
check("A9 parse_state: an allied A2.x unit is side A (own army, merged), not a ship", a2.get("side") == "A"
      and a2.get("kind") != "ship" and a2 in T.Tactician(DB).own(ps), a2)

print("--- B. Claude occasion 'Own reinforcements'")


def obs_run(extra_at, ticks=(10, 11, 12), deploy=False):
    logs = []
    t = tactician(logs)
    if deploy:
        t.observe(scene(5, main_army() + enemy(), "deploy"))
    for k in ticks:
        t.ask_reasons = [] if k == ticks[0] else t.ask_reasons
        t.observe(scene(k, main_army() + enemy() + extra_at(k)))
    return t, logs


def own_r(t):
    return [r for r in t.ask_reasons if r.startswith("Own reinforcements")]


two = lambda k: [unit("A1.13", HOP, 605, -300), unit("A1.14", HOP, 605, -280)] if k >= 11 else []   # noqa: E731
t, logs = obs_run(two, deploy=True)
r = own_r(t)
check("B1 2 new own units after the battle start: one reason 'Own reinforcements: A1.13, A1.14 ... near (605, -290)'",
      len(r) == 1 and "A1.13, A1.14" in r[0] and "near (605, -290)" in r[0] and "m from the main army" in r[0], r)
check("B2 the reason is an OBJ_REASONS and a QUICK_REASONS prefix (asked at once, quick ask too)",
      r and r[0].startswith(T.OBJ_REASONS) and r[0].startswith(QA.QUICK_REASONS), r)
t.last_ask = 0
want, why = t.want_claude(200, None)
check("B3 want_claude asks Claude with it (objectives mode)", want and any(w.startswith("Own reinforcements") for w in why),
      (want, why))
t.ask_reasons = []
for k in (13, 14, 15):
    t.observe(scene(k, main_army() + enemy() + two(k)))
check("B4 asked once: the same units never ask again", not own_r(t), t.ask_reasons)
one = lambda k: [unit("A1.13", HOP, 605, -300)] if k >= 11 else []   # noqa: E731
t, logs = obs_run(one, ticks=(10, 11, 12, 40, 80))
t6, _ = obs_run(lambda k: [unit("A1.13", HOP, 605, -300), unit("A1.14", HOP, 605, -280)])
check("B5 1 new unit: no ask, after LATE1_PEND_S dropped ('arrived alone'); units of the first battle tick: no ask",
      not own_r(t) and glog(logs, "LATE1: A1.13 arrived alone, no Claude ask") and not own_r(t6),
      (t.ask_reasons, glog(logs), t6.ask_reasons))
a2one = lambda k: [unit("A2.1", GEN, 605, -300, 40, general=True)] if k >= 11 else []   # noqa: E731
t, logs = obs_run(a2one)
r = own_r(t)
check("B6 the first unit of a new army A2 asks at once ('new army A2')", len(r) == 1 and "new army A2" in r[0], r)
logs = []
t = tactician(logs)
t._gather1 = {"base": set(), "init": True, "done": set(), "said": {},
              "ep": {"ids": {"A1.13", "A1.14", "A1.15"}, "pt": (437.0, -149.0)}}
for k in (10, 11):
    t.observe(scene(k, main_army() + enemy() + two(k)))
r = own_r(t)
st = scene(11, main_army() + enemy() + two(11))
br = t.briefing(st, ["Own reinforcements: x"], full=False)
gl = [x for x in br.split("\n") if x.startswith("GATHER1: own reinforcements")]
t._gather1["ep"] = None
br0 = t.briefing(st, ["Review"], full=False)
check("B7 GATHER1 runs: the reason names its meeting point, the briefing has one GATHER1 line (none without a gather)",
      r and "GATHER1 meeting point (437, -149)" in r[0] and len(gl) == 1 and "A1.13-A1.15" in gl[0]
      and "(437, -149)" in gl[0] and "GATHER1: own" not in br0, (r, gl))
LT.LATE1_ON = False
try:
    t, logs = obs_run(two, deploy=True)
finally:
    LT.LATE1_ON = True
check("B8 switch off: no reason, no LATE1 state", not own_r(t) and "_late1" not in t.__dict__, t.ask_reasons)

print("--- C. ARB0b sent-order meter")


class Tac:
    def __init__(self):
        self.logs = []

    def log(self, s):
        self.logs.append(s)


def feed(tac, seq, gate_at=None, t0=100):
    """seq: per tick the executor order of A1.4 (and A1.5); gate_at: tick index -> (gate, order it sets)."""
    for i, o in enumerate(seq):
        orders = {"A1.4": o, "A1.5": ("attack", "E1.9")}
        ARB.mark(tac, "exec", orders)
        if gate_at and i in gate_at:
            g, o2 = gate_at[i]
            orders = dict(orders)
            orders["A1.4"] = o2
            ARB.mark(tac, g, orders)
        ARB.sent(tac, {"tick": t0 + i}, orders)


tac = Tac()
feed(tac, [("attack", "E1.2"), ("move", 190.0, -53.0, "run"), ("attack", "E1.2"), ("attack", "E1.16")],
     gate_at={2: ("NR1", ("halt",)), 3: ("WS1b", ("attack", "E1.16"))})
churn = [x for x in tac.logs if x.startswith("ARB0b: A1.4")]
check("C1 3 changes of the sent order in 10 s: one line with the 4 orders and the gates; a steady unit is not counted",
      churn == ["ARB0b: A1.4 sent 4 different orders in 10 s: attack E1.2, move (190, -53), halt, attack E1.16 "
                "(gates: NR1)"] and not glog(tac.logs, "A1.5") and "A1.5" not in tac._arb0b["n"], tac.logs)
tac = Tac()
feed(tac, [("move", 190.0, -53.0, "walk"), ("move", 195.0, -50.0, "run"), ("keep",), ("move", 200.0, -55.0, "walk"),
           ("move", 201.0, -48.0, "walk")])
n_jit = dict(tac._arb0b["n"])
tac = Tac()
feed(tac, [("attack", "E1.2"), ("halt",), ("attack", "E1.2"), ("halt",), ("attack", "E1.2"), ("halt",)])
n_win = (len(glog(tac.logs, "ARB0b: A1.4")), tac._arb0b["n"]["A1.4"])
feed(tac, [("attack", "E1.3"), ("halt",), ("attack", "E1.3")], t0=112)
check("C2 rate limit: 5 changes in 6 s give one line per unit and window; after the window a new line may come",
      n_win == (1, 5) and len(glog(tac.logs, "ARB0b: A1.4")) == 2, (n_win, tac.logs))
tac = Tac()
feed(tac, [("attack", "E1.2"), ("halt",), ("attack", "E1.2")])
check("C3 move jitter under ARB0B_MOVE_M and 'keep' are no new orders; 2 changes only: no line",
      not n_jit and not glog(tac.logs, "ARB0b:"), (n_jit, tac.logs))
tac = Tac()
orders = {"A1.4": ("attack", "E1.2"), "A1.5": ("move", 1.0, 2.0, "walk")}
keep = dict(orders)
ARB.mark(tac, "exec", orders)
ARB.mark(tac, "NR1", orders)
ARB.sent(tac, {"tick": 5}, orders)
ARB.sent_summary(tac)
check("C4 the meter never changes the orders dict", orders == keep, orders)
tac = Tac()
feed(tac, [("attack", "E1.2"), ("halt",), ("attack", "E1.2"), ("halt",)])
ARB.sent_summary(tac)
check("C5 end-of-battle summary: 'ARB0b summary t=103: most sent-order changes A1.4 x3; 1 churn lines on 1 units'",
      tac.logs[-1] == "ARB0b summary t=103: most sent-order changes A1.4 x3; 1 churn lines on 1 units", tac.logs)

print("--- D. real Commander over a SceneSim (full step), ARB0b on and off")


def run_sim(ticks=14):
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    u = S.unit
    A = [u("A1.1", GEN, 0, -300), u("A1.2", HOP, -40, -150), u("A1.3", HOP, 0, -150), u("A1.4", HOP, 40, -150),
         u("A2.1", CAV, 120, -200), u("A2.2", HOP, 80, -150)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", HAS, -30, 60), u("E1.3", HAS, 30, 60)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    logs, sent = [], []
    GF.new_battle(S.DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq = 1000
    for _ in range(ticks):
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        sent.append(sorted(lines))
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    cmd.close()
    return sent, logs, cmd


s_on, l_on, c_on = run_sim()
ARB.ARB0B_ON = False
try:
    s_off, l_off, c_off = run_sim()
finally:
    ARB.ARB0B_ON = True
check("D1 no behaviour change: the order lines of every tick are identical with ARB0B_ON on and off", s_on == s_off,
      [(i, a, b) for i, (a, b) in enumerate(zip(s_on, s_off)) if a != b][:2])
check("D2 the meter ran in the full Commander (state, no error) and stays silent when off",
      "_arb0b" in c_on.tac.__dict__ and not glog(l_on, "ARB0b error") and "_arb0b" not in c_off.tac.__dict__
      and not glog(l_off, "ARB0b"), glog(l_on, "ARB0b"))
check("D3 allied A2.x units get order lines like A1.x (o=A2.x,...; the bridge looks the full id up)",
      any(x.startswith("o=A2.") for ls in s_on for x in ls), [x for ls in s_on for x in ls][:8])

print("\n%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
