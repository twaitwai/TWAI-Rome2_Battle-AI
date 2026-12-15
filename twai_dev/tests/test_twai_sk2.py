"""test_twai_sk2.py - SK2 (twai_skirmfoot.py, owner rule 07.12.): missile foot skirmishes like missile cavalry (SK1)
while the enemy has no rider or every free enemy rider in reach is answered by own riders at ratio >= 1.3; hysteresis;
the executor path in twai_skirmcav; CMD7 leaves held units out. Synthetic scenes (positions in metres, types from
twai_units.json picked by role), the real Tactician. Start: python twai_dev\\tests\\test_twai_sk2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_skirmfoot").SK2_FOOT_OFF_ON = False   # SK2 fix 14.12. pin (no foot skirmish in field battles): this file checks the SK2 rule itself; guarded in test_twai_missfix_1412.py
import os

import twai_cmdmiss as CM7
import twai_exec as X
import twai_forecast as FC
import twai_skirmcav as SK
import twai_skirmfoot as SKF
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
T.H1_ON = False   # the H1 level store needs a live game (stub below), as test_twai_cmd7d
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


BOW, JAV, PILA = "GAR_Gre_Local_Archers", "Rom_Velites", "Rom_Hastati"
MCAV_T = next(k for k in sorted(DB.data) if DB.role_of({"type": k}) == "missile_cav"
              and (DB.get(k).get("missile") or {}).get("range"))   # a real missile rider, picked by role
TYPES = {"A1.1": "Rom_General", "A1.2": "Rom_Principes_Early_Allied", "A1.3": "Rom_Principes_Early_Allied",
         "A1.11": BOW, "A1.10": JAV, "A1.12": PILA, "A1.20": "Gre_Light_Cav", "A1.5": MCAV_T,
         "E1.1": "Gre_Light_Cav", "E1.2": "Gal_Shortswordsmen"}


def unit(uid, x, z, ammo=10.0, **kw):
    typ = TYPES[uid]
    kind = "cav" if T.is_cav(DB.role_of({"type": typ})) else "inf"
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 100, "routing": False, "moving": False,
         "visible": True, "ammo": ammo if uid in ("A1.10", "A1.11", "A1.12", "A1.5") else None,
         "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
         "ctl": True, "spear": False}
    u.update(kw)
    return u


def state(pos, tick=300, caps=("skirmish", "fire"), extra=None):
    us = [unit(uid, x, z, **((extra or {}).get(uid) or {})) for uid, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "caps": set(caps), "pj2_db": DB}


def tac(lg):
    t = T.Tactician(DB, log=lg.append)
    t.caps, t.battle, t.phase = {"skirmish", "fire"}, {"kind": "field", "ai": "attacker"}, "engage"
    t.test_lg = lg
    return t


class Ratio:
    """Stand-in for twai_forecast.decide: a fixed ratio, the calls kept."""
    def __init__(self, r):
        self.r, self.calls = r, []

    def __call__(self, tac_, st, u, x, foes, own, mates=(), urgent=False, who="GN1", span=None):
        self.calls.append((u["id"], x["id"], tuple(sorted(mates)), who))
        return self.r >= 1.2, self.r


REAL_DECIDE = FC.decide


def run(pos, tt=None, tick=300, ratio=None, extra=None, caps=("skirmish", "fire")):
    tt = tt or tac([])
    FC.decide = ratio if ratio is not None else REAL_DECIDE
    try:
        st = state(pos, tick, caps, extra)
        SKF.apply(tt, st)
    finally:
        FC.decide = REAL_DECIDE
    return tt, st


def logs(tt):
    return [x for x in tt.test_lg if x.startswith("SK2")]


# ---------------------------------------------------------------- 1. defaults, members by real role
check("1 defaults: switch on, cover 1.3 (owner), on again at 1.4, 10 s gap (guessed)",
      (SKF.SK2_ON, SKF.SK2_COVER_R, SKF.SK2_ON_R, SKF.SK2_GAP_S) == (True, 1.3, 1.4, 10))
check("2 real roles: archers missile_inf, velites javelin_inf, hastati (pila) a melee role",
      DB.role_of({"type": BOW}) == "missile_inf" and DB.role_of({"type": JAV}) == "javelin_inf"
      and DB.role_of({"type": PILA}) not in SKF.SK2_ROLES, [DB.role_of({"type": t}) for t in (BOW, JAV, PILA)])

FOOT = {"A1.2": (-60, 0), "A1.3": (60, 0), "A1.11": (0, -20), "A1.10": (40, -20), "A1.12": (-40, -20),
        "E1.2": (0, 250)}
tt, st = run(FOOT)
check("3 no enemy cavalry: archers and velites skirmish", set(st["sk2_skirm"]) == {"A1.10", "A1.11"}, st["sk2_skirm"])
check("4 one log line per unit: 'SK2: A1.11 skirmishes (no enemy cavalry)'",
      "SK2: A1.11 skirmishes (no enemy cavalry)" in logs(tt) and len(logs(tt)) == 2, logs(tt))
check("5 melee foot with pila never (hastati with javelins)", "A1.12" not in st["sk2_skirm"])
tt2, st2 = run(FOOT, extra={"A1.11": {"ammo": 0.0}})
check("6 no ammunition: no skirmish", "A1.11" not in st2["sk2_skirm"] and "A1.10" in st2["sk2_skirm"])

# ---------------------------------------------------------------- 2. enemy riders and cover
CAV = dict(FOOT, **{"E1.1": (0, 140)})
tt3, st3 = run(CAV)
check("7 enemy rider 160 m away, no own rider: no skirmish", not st3["sk2_skirm"], st3["sk2_skirm"])
tt4, st4 = run(FOOT)
run(CAV, tt4, 301)
check("8 skirmishing, then enemy cavalry and no cover: off at once with the reason",
      "SK2: A1.11 skirmish off: E1.1 free, no own rider in reach under 1.3" in logs(tt4) and not SKF.holds(tt4, "A1.11"),
      logs(tt4))
COV = dict(CAV, **{"A1.20": (20, 30)})
r15 = Ratio(1.5)
tt5, st5 = run(COV, ratio=r15)
check("9 cover ratio 1.5: on; the forecast asked with who SK2, own rider A1.20 leading against E1.1",
      set(st5["sk2_skirm"]) == {"A1.10", "A1.11"} and ("A1.20", "E1.1", ("A1.20",), "SK2") in r15.calls,
      (st5["sk2_skirm"], r15.calls))
check("10 the on line names the threat and the cover",
      any(x.startswith("SK2: A1.11 skirmishes (E1.1 free, cover A1.20 ratio 1.5") for x in logs(tt5)), logs(tt5))
tt6, st6 = run(COV, ratio=Ratio(1.1))
check("11 cover ratio 1.1: no skirmish", not st6["sk2_skirm"], st6["sk2_skirm"])
run(COV, tt5, 301, ratio=Ratio(1.1))
check("12 skirmishing at 1.5, ratio falls to 1.1: off, 'cover A1.20 ratio 1.1 under 1.3'",
      any("A1.11 skirmish off: E1.1 free, cover A1.20 ratio 1.1 under 1.3" in x for x in logs(tt5)), logs(tt5))

tt_r, st_r = run(COV)
check("12b real forecast wiring: own A1.20 against E1.1 is judged without error, a ratio in the reason",
      not any("error" in x for x in tt_r.test_lg) and ("A1.11" in st_r["sk2_skirm"]) == any(
          x.startswith("SK2: A1.11 skirmishes (E1.1 free, cover A1.20 ratio") for x in tt_r.test_lg),
      [x for x in tt_r.test_lg if "SK2" in x or "error" in x][:4])

# ---------------------------------------------------------------- 3. hysteresis
tt7, _ = run(COV, ratio=Ratio(1.5))
seq = [(301, 1.35), (302, 1.25), (303, 1.5), (308, 1.5), (313, 1.35), (314, 1.45)]
on = []
for tk, r in seq:
    _, s7 = run(COV, tt7, tk, ratio=Ratio(r))
    on.append("A1.11" in s7["sk2_skirm"])
check("13 hysteresis: stays on at 1.35, off at 1.25, not on again within 10 s, not at 1.35, on at 1.45 after 10 s",
      on == [True, False, False, False, False, True], on)
offs = [x for x in logs(tt7) if x.startswith("SK2: A1.11")]
check("14 no flapping: one on, one off, one on line for A1.11 over 7 ticks", len(offs) == 3, offs)

# ---------------------------------------------------------------- 4. what counts as a threat
tt8, st8 = run(dict(FOOT, **{"E1.1": (0, 900)}))
check("15 enemy rider far beyond the forecast window: skirmish (no free rider within reach)",
      "A1.11" in st8["sk2_skirm"] and "no free enemy rider within reach" in st8["sk2_skirm"]["A1.11"], st8["sk2_skirm"])
_, st9 = run(CAV, extra={"E1.1": {"visible": False}})
_, st10 = run(CAV, extra={"E1.1": {"routing": True}})
check("16 a hidden (known) rider counts, a routing rider does not",
      not st9["sk2_skirm"] and "A1.11" in st10["sk2_skirm"], (st9["sk2_skirm"], st10["sk2_skirm"]))
_, st11 = run(FOOT, caps=("fire",))
tsg = tac([])
tsg.siege_def = lambda: True
_, st12 = run(FOOT, tsg)
check("17 gates: no skirmish call in the bridge, a siege: nobody", not st11["sk2_skirm"] and not st12["sk2_skirm"])

# ---------------------------------------------------------------- 5. CMD7 skip
board = {"formations": {"missiles": {"members": ["A1.10", "A1.11"]}}}
tt13, st13 = run(FOOT)
mem_on = CM7._members(tt13, st13, board)
SKF.SK2_ON = False
mem_off = CM7._members(tt13, st13, board)
SKF.SK2_ON = True
check("18 CMD7 members: SK2 units left out, all back with the switch off", mem_on == set() and mem_off == {"A1.10",
                                                                                                         "A1.11"},
      (mem_on, mem_off))

# ---------------------------------------------------------------- 6. executor (twai_skirmcav)


def exe_run(ticks):
    """Executor ticks: (tick, units, sk2 set, group) -> (orders, lines) per tick."""
    ex, out = X.Executor(), []
    for tk, pos, held, g in ticks:
        st = state(pos, tk)
        st.update(pa1_field=True, sk2_skirm={k: "test" for k in held})
        if not out:
            ex.set_plan({"intent": "t", "groups": [g]}, st)
        o = ex.step(st)
        out.append((o, ex.order_lines(st, o)))
    return ex, out


MV = {"name": "Missiles back A1.11", "units": ["A1.11"], "task": "move", "to": [0.0, -40.0]}
P = {"A1.11": (0, -20), "E1.2": (0, 120)}
ex, out = exe_run([(1, P, {"A1.11"}, MV), (2, P, {"A1.11"}, MV), (3, P, {"A1.11"}, MV), (4, P, set(), MV)])
mine = [[x for x in ln if x.startswith("o=A1.11,")] for _, ln in out]
check("19 executor: skirmish line, then one fire attack on the nearest (no group target), then silence",
      mine[0] == ["o=A1.11,skirmish,1"] and mine[1] == ["o=A1.11,attack,E1.2,fire"] and mine[2] == [], mine)
check("20 executor: SK2 drops the unit: skirmish off at once and the normal move order",
      "o=A1.11,skirmish,0" in mine[3] and any(x.startswith("o=A1.11,move") for x in mine[3]), mine[3])
MCAV = {"name": "Plan: A1.5", "units": ["A1.5"], "task": "attack", "target": "E1.2", "run": True, "keep_range_m": 70,
        "on_target_lost": "nearest"}
PC = {"A1.5": (0, 0), "E1.2": (0, 200)}
_, oc = exe_run([(1, PC, set(), MCAV), (2, PC, set(), MCAV)])
check("21 missile cavalry SK1 unchanged: skirmish line, then the fire attack on its group target",
      [x for x in oc[0][1] if x.startswith("o=A1.5,")] == ["o=A1.5,skirmish,1"]
      and [x for x in oc[1][1] if x.startswith("o=A1.5,")] == ["o=A1.5,attack,E1.2,fire"], oc)

# ---------------------------------------------------------------- 7. full Tactician.step on and off


class H1:
    def score(self, uid):
        return None
    level = score

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


FULL = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (60, 0), "A1.11": (0, -20), "A1.10": (40, -20),
        "E1.2": (0, 250)}


def full(on, ticks=3):
    old = SKF.SK2_ON
    SKF.SK2_ON = on
    lg, sts = [], []
    try:
        tt = tac(lg)
        tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
        tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, {"A1.1": "general", "A1.2": "line1",
                                                                   "A1.3": "line1", "A1.10": "missile",
                                                                   "A1.11": "missile"}
        tt.phase, tt.phase_since = "hold", 0
        tt.init_men = {k: 100 for k in FULL}
        tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
        for k in range(ticks):
            st = state(FULL, 300 + k)
            tt.step(st)
            sts.append(st)
    finally:
        SKF.SK2_ON = old
    return lg, sts


lg_on, s_on = full(True)
check("22 full Tactician.step on: archers and velites in st['sk2_skirm'], SK2 lines in the general log",
      {"A1.10", "A1.11"} <= set(s_on[-1].get("sk2_skirm") or {}) and any(x.startswith("SK2: A1.11 skirmishes")
                                                                          for x in lg_on),
      (s_on[-1].get("sk2_skirm"), [x for x in lg_on if "SK2" in x][:5]))
lg_off, s_off = full(False)
check("23 full Tactician.step off: no sk2 set, no SK2 line (old behaviour)",
      not s_off[-1].get("sk2_skirm") and not any("SK2" in x for x in lg_off))

# ---------------------------------------------------------------- 7. fix 09.12.: the cover race (owner, battle 2)
# Battle 2 (session 20261208_111206): A1.11 skirmished 150 m ahead of line 1 because free riders were outside the
# 25 s window; caught by E1.10 at 11:36:18. Now a rider counts when it is there before the unit is back under cover.
RACE_AHEAD = {"A1.2": (0, 0), "A1.3": (40, 0), "A1.11": (0, 170), "E1.1": (0, 420)}
tg1, sg1 = run({k: v for k, v in RACE_AHEAD.items() if k != "E1.1"})
run(RACE_AHEAD, tg1, 301)
bk1 = SKF.back_s(tg1, sg1, sg1["by_id"]["A1.11"], [], [u for u in sg1["units"] if u["side"] == "A"])
check("G1 170 m ahead of the line, free rider 250 m away (beyond 25 s), no cover: off with the race reason",
      not SKF.holds(tg1, "A1.11") and any("A1.11 skirmish off" in x and "back under cover" in x for x in logs(tg1)),
      (bk1, logs(tg1)))
old_race = SKF.SK2_RACE_ON
SKF.SK2_RACE_ON = False
try:
    _, sg1b = run(RACE_AHEAD)
finally:
    SKF.SK2_RACE_ON = old_race
check("G2 the same scene with SK2_RACE_ON off: skirmish (the old 25 s window, the battle 2 fault)",
      "A1.11" in sg1b["sk2_skirm"], sg1b["sk2_skirm"])
_, sg3 = run(dict(RACE_AHEAD, **{"A1.11": (0, 30)}))
check("G3 forward allowed: 30 m ahead, line foot within 70 m, the same rider: skirmish",
      "A1.11" in sg3["sk2_skirm"], sg3["sk2_skirm"])
_, sg4 = run({k: v for k, v in RACE_AHEAD.items() if k != "E1.1"})
check("G4 no enemy rider: a unit 170 m ahead still skirmishes (owner rule a)",
      sg4["sk2_skirm"].get("A1.11") == "no enemy cavalry", sg4["sk2_skirm"])
tg5, sg5 = run({k: v for k, v in RACE_AHEAD.items() if k != "E1.1"})
own5 = [u for u in sg5["units"] if u["side"] == "A"]
b_alone = SKF.back_s(tg5, sg5, sg5["by_id"]["A1.11"], [], own5)
tg5.__dict__["mc_escort"] = {"A1.11": "A1.2"}
b_esc = SKF.back_s(tg5, sg5, sg5["by_id"]["A1.11"], [], own5)
check("G5 back_s: an MS1 escort hurrying to the unit shortens the race (both speeds)",
      b_alone and b_esc and b_esc < b_alone, (b_alone, b_esc))
COVR = dict(RACE_AHEAD, **{"A1.20": (80, 150)})
_, sg6 = run(COVR, ratio=Ratio(1.5))
check("G6 forward with own rider cover at 1.5: skirmish (the race passes through the cover forecast)",
      "A1.11" in sg6["sk2_skirm"] and "cover A1.20" in sg6["sk2_skirm"]["A1.11"], sg6["sk2_skirm"])
FULLR = {"A1.1": (0, -80), "A1.2": (-60, 0), "A1.3": (60, 0), "A1.11": (0, 170), "A1.10": (40, -20),
         "E1.2": (0, 600), "E1.1": (0, 420)}


def full_race(ticks=3):
    lg, sts = [], []
    tt = tac(lg)
    tt.anchor, tt.face, tt.front_ref = (0.0, 0.0), (0.0, 300.0), None
    tt.plan, tt.roles = {"intent": "x", "posture": "attack"}, {"A1.1": "general", "A1.2": "line1", "A1.3": "line1",
                                                               "A1.10": "missile", "A1.11": "missile"}
    tt.phase, tt.phase_since = "hold", 0
    tt.init_men = {k: 100 for k in FULLR}
    tt.gabil.avail, tt.gabil.known, tt.h1 = {}, True, H1()
    for k in range(ticks):
        st = state(FULLR, 300 + k)
        tt.step(st)
        sts.append(st)
    return lg, sts


lg_r, s_r = full_race()
check("G7 full Tactician.step: the unit 170 m ahead with a free rider 250 m out is not in st['sk2_skirm']",
      "A1.11" not in (s_r[-1].get("sk2_skirm") or {}), (s_r[-1].get("sk2_skirm"), [x for x in lg_r if "SK2" in x][:4]))

print("RESULT %d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
