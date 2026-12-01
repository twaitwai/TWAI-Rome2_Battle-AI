"""test_twai_h2.py - H2: one unit per enemy side, unfaced enemies and gaps, suicide check (twai_front2.py, switch
FRONT2_ON in twai_tactics.py). Scenes rebuilt from the session logs (metres, bearing 0 = facing +z, types from
twai_units.json): A = 20261111_005834 01:04:19 (pike A1.2 fights pike E1.2, A1.3 comes up behind it, E1.3 free 49 m
from the fight, A1.4 line 2 idle; also with the module flag H2_SIDE_WALK); B = one enemy with all four sides taken;
C = gap of 90 m between two fighting units; D = cavalry against braced pikes; E = 20261112_190916 19:14:48 (garrison spears attack a Principes block).
Losses by hand in tac.hist (two entries 10 s apart) mark melee as the NR1 rule does. Start: python test_twai_h2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import math
import os

import twai_front2 as F2
import twai_tactics as T
__import__("twai_flankrule").FL1_ON = __import__("twai_flankrule").FL1B_ON = False   # FL1 22.11.: old walk-round scenes pinned (R-FL1 in test_twai_fl1a/b)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
DEFAULT_ON = T.FRONT2_ON
T.FRONT2_ON = True           # this test sets the switch itself (default off)
F2.H2_SIDE_WALK = False      # module flag on since 17.11. (owner); the A checks test H2 without the walk (A3 sets it)
__import__("twai_linekeep").LC3_ON = False   # LC3 (22.11.): H2's own rules; LC1's rule before the take: test_twai_lc3
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men, bearing=None, width=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": (0.0 if uid[0] == "A" else 180.0) if bearing is None else bearing, "men": men,
            "routing": False, "moving": False, "visible": True, "ammo": None, "general": False, "width": width,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


def tactician(logs, roles, st, min_reserve=1, melee=()):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.plan, t.roles = "engage", {"min_reserve": min_reserve}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), (0.0, 0.0)
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    hurt(t, st, melee)
    return t


def hurt(t, st, melee):
    """Own units in melee: 4 men lost in the last 10 s (the NR1 evidence of real fighting)."""
    for uid in melee:
        m = st["by_id"][uid]["men"]
        t.hist[uid] = [(st["tick"] - 10, m + 4), (st["tick"], m)]


def attack(uid, eid, name=None, **kw):
    g = {"name": name or "Pair %s" % uid, "units": [uid], "task": "attack", "target": eid, "run": True,
         "on_target_lost": "nearest"}
    g.update(kw)
    return g


def line(name, uids, to=(0, -40)):
    return {"name": name, "units": list(uids), "task": "move", "to": list(to), "shape": "line", "face": [0, 300]}


def run(t, st, groups):
    F2.apply(t, st, groups, t.foes(st))
    return {u: g for g in groups for u in g["units"]}


# --- A: blob behind one fighting unit (20261111_005834 01:04:19), unfaced E1.3 49 m from the fight
ROLES_A = {"A1.2": "line1", "A1.3": "line1", "A1.4": "line2", "A1.6": "reserve"}


def scene_a(tick, a3=(22, 0), drop=()):
    us = [unit("A1.2", "Rom_Pedites_Extraordinarii_Early_Allied", 24, 22, 150),
          unit("A1.3", "Rom_Principes_Early_Allied", a3[0], a3[1], 132),
          unit("A1.4", "Rom_Hastati_Early_Allied", -11, -28, 150), unit("A1.6", "Rom_Hastati_Early_Allied", 0, -60, 150),
          unit("E1.2", "Gre_Bronze_Shield_Pike", 30, 33, 189), unit("E1.3", "Syr_Greek_Levies", 52, 62, 225, 200.0),
          unit("E1.4", "AOR_10_Sicily_Lucanian_Light_Infantry", 22, 52, 117)]
    return scene(tick, [u for u in us if u["id"] not in drop])


def groups_a(drop=()):
    gs = [attack("A1.2", "E1.2"), attack("A1.3", "E1.2"), line("Line 2", ["A1.4"]), line("Reserve", ["A1.6"], (0, -60))]
    return [dict(g, units=[x for x in g["units"] if x not in drop]) for g in gs if set(g["units"]) - set(drop)]


logs = []
st = scene_a(100)
t = tactician(logs, ROLES_A, st, melee=("A1.2",))
out = run(t, st, groups_a())
check("A1 A1.3 queued behind fighting A1.2 on E1.2: spreads along the front to the unfaced E1.3 (49 m from the fight)",
      out["A1.3"]["task"] == "attack" and out["A1.3"]["target"] == "E1.3"
      and any("H2: A1.3 queued behind A1.2 vs E1.2: A1.3 takes E1.3 (unfaced)" in x for x in logs), (out["A1.3"], logs))
check("A2 A1.2 in melee keeps its pairing; E1.3 is faced now, line 2 A1.4 stays",
      out["A1.2"]["name"] == "Pair A1.2" and out["A1.2"]["target"] == "E1.2" and out["A1.4"]["name"] == "Line 2")
logs = []
F2.H2_SIDE_WALK = True        # the walk round to a free side point (module flag, default off)
st = scene_a(100)
t = tactician(logs, ROLES_A, st, melee=("A1.2",))
out = run(t, st, groups_a())
g3 = out["A1.3"]
check("A3 with H2_SIDE_WALK: A1.3 walks to E1.2's left side point (no straight attack), log names it",
      g3["task"] == "move" and g3["name"] == "H2 A1.3"
      and any("H2: A1.3 queued behind A1.2 vs E1.2: A1.3 takes E1.2 left side" in x for x in logs), (g3, logs))
p, e2, a2 = g3.get("to") or (0, 0), (30.0, 33.0), (24.0, 22.0)
f = (a2[0] - e2[0], a2[1] - e2[1])
cosf = ((p[0] - e2[0]) * f[0] + (p[1] - e2[1]) * f[1]) / (math.hypot(*f) * math.hypot(p[0] - e2[0], p[1] - e2[1]))
check("A4 side point 35 m beside E1.2, square to its front (towards A1.2)",
      abs(math.hypot(p[0] - e2[0], p[1] - e2[1]) - 35.0) < 0.5 and abs(cosf) < 0.05, (p, cosf))
g4 = out["A1.4"]
check("A5 idle line 2 A1.4 takes the unfaced E1.3, its line group is gone",
      g4["task"] == "attack" and g4["target"] == "E1.3" and not any(g["name"] == "Line 2" for g in out.values())
      and any("H2: E1.3 unfaced 49 m from the fight: A1.4 takes it" in x for x in logs), (g4, logs))
st = scene_a(105, a3=(p[0] + 5, p[1] - 5))
hurt(t, st, ("A1.2",))
out = run(t, st, groups_a())
check("A6 side point reached: A1.3 attacks E1.2 from there; the fill job of A1.4 holds",
      out["A1.3"]["task"] == "attack" and out["A1.3"]["target"] == "E1.2" and out["A1.4"].get("target") == "E1.3",
      (out["A1.3"], out["A1.4"]))
st = scene_a(110, a3=(36, 30))
hurt(t, st, ("A1.2", "A1.3"))
out = run(t, st, groups_a())
check("A7 A1.3 in melee (NR1 evidence): never changed, its pairing stays, the job ends",
      out["A1.3"]["name"] == "Pair A1.3" and "A1.3" not in t._h2["job"], out["A1.3"])
st = scene_a(100)
st["units"].append(unit("E1.5", "Gre_Bronze_Shield_Pike", 62, 18, 150))   # line neighbour on E1.2's left
st["by_id"]["E1.5"] = st["units"][-1]
t = tactician(logs, ROLES_A, st, melee=("A1.2",))
out = run(t, st, groups_a())
check("A8 a side point with the enemy's line neighbour on it is not open: no walk, A1.3 takes a free enemy",
      out["A1.3"]["task"] == "attack" and out["A1.3"]["target"] in ("E1.3", "E1.5"), out["A1.3"])
F2.H2_SIDE_WALK = False
logs = []
st = scene_a(100, drop=("A1.3", "A1.4"))
t = tactician(logs, ROLES_A, st, melee=("A1.2",))
out = run(t, st, groups_a(drop=("A1.3", "A1.4")))
ok1 = out["A1.6"]["name"] == "Reserve"
t = tactician(logs, ROLES_A, st, min_reserve=0, melee=("A1.2",))
out = run(t, st, groups_a(drop=("A1.3", "A1.4")))
check("A9 the reserve keeps min_reserve 1 (A1.6 stays); with min_reserve 0 A1.6 takes E1.3",
      ok1 and out["A1.6"].get("target") == "E1.3", out["A1.6"])

# --- B: all four sides of E1.5 taken
ROLES_B = {k: "line1" for k in ("A1.2", "A1.3", "A1.7", "A1.8", "A1.9")}


def scene_b(e6=(60, 80)):
    us = [unit(k, "Rom_Hastati", x, z, 150) for k, x, z in (("A1.2", 0, 85), ("A1.7", -17, 100), ("A1.8", 17, 100),
                                                              ("A1.9", 0, 117), ("A1.3", 5, 60))]
    return scene(200, us + [unit("E1.5", "Rom_Principes", 0, 100, 150), unit("E1.6", "Rom_Principes", e6[0], e6[1], 120)])


def groups_b(claude=False):
    gs = [attack(k, "E1.5") for k in ("A1.2", "A1.7", "A1.8", "A1.9")]
    return gs + [attack("A1.3", "E1.5", name="Claude: A1.3" if claude else None)]


logs = []
st = scene_b()
t = tactician(logs, ROLES_B, st, melee=("A1.2", "A1.7", "A1.8", "A1.9"))
out = run(t, st, groups_b())
check("B1 front, both flanks and rear of E1.5 taken: A1.3 takes the unfaced E1.6",
      out["A1.3"]["task"] == "attack" and out["A1.3"]["target"] == "E1.6"
      and any("A1.3 takes E1.6 (unfaced)" in x for x in logs), (out["A1.3"], logs))
st = scene_b(e6=(120, 60))
t = tactician(logs, ROLES_B, st, melee=("A1.2", "A1.7", "A1.8", "A1.9"))
out = run(t, st, groups_b())
check("B2 E1.6 free but 110 m from the fight: not taken, A1.3 keeps its attack (no idle wait), logged",
      out["A1.3"]["name"] == "Pair A1.3" and out["A1.3"]["target"] == "E1.5"
      and any("A1.3 stays, no free enemy or side near" in x for x in logs), (out["A1.3"], logs))
t = tactician(logs, ROLES_B, st, melee=("A1.2", "A1.7", "A1.8", "A1.9"))
out = run(t, st, groups_b(claude=True))
check("B3 Claude's directive is never retargeted or stopped", out["A1.3"]["name"] == "Claude: A1.3"
      and out["A1.3"]["task"] == "attack" and out["A1.3"]["target"] == "E1.5", out["A1.3"])

# --- C: gap of 90 m between two fighting units, E1.7 in it
ROLES_C = {"A1.2": "line1", "A1.5": "line1", "A1.4": "line2", "A1.6": "reserve"}


def scene_c(drop=()):
    us = [unit("A1.2", "Rom_Hastati", -60, 0, 150, width=30), unit("A1.5", "Rom_Hastati", 60, 0, 150, width=30),
          unit("A1.4", "Rom_Hastati", 0, -50, 150), unit("A1.6", "Rom_Hastati", 0, -70, 150),
          unit("E1.2", "Rom_Principes", -60, 15, 150), unit("E1.5", "Rom_Principes", 60, 15, 150),
          unit("E1.7", "Rom_Principes", 0, 20, 150)]
    return scene(300, [u for u in us if u["id"] not in drop])


logs = []
st = scene_c()
t = tactician(logs, ROLES_C, st, melee=("A1.2", "A1.5"))
out = run(t, st, [attack("A1.2", "E1.2"), attack("A1.5", "E1.5"), line("Line 2", ["A1.4"]),
                  line("Reserve", ["A1.6"], (0, -70))])
check("C1 gap 90 m between A1.2 and A1.5: idle A1.4 fills against E1.7, the reserve stays",
      out["A1.4"].get("target") == "E1.7" and out["A1.6"]["name"] == "Reserve"
      and any("H2: gap 90 m between A1.2 and A1.5: A1.4 fills (E1.7)" in x for x in logs), (out["A1.4"], logs))
st = scene_c()
t = tactician(logs, ROLES_C, st, melee=("A1.5",))
t.hist["A1.2"] = []
st["by_id"]["A1.2"]["x"], st["by_id"]["A1.2"]["z"] = -60.0, -20.0   # 35 m from E1.2, no losses: not in melee
out = run(t, st, [attack("A1.2", "E1.2"), attack("A1.5", "E1.5"), line("Line 2", ["A1.4"])])
check("C2 a unit in melee is never pulled out to fill: only idle units fill (A1.5 keeps E1.5)",
      out["A1.5"]["name"] == "Pair A1.5" and out["A1.5"]["target"] == "E1.5", out["A1.5"])

# --- D: cavalry against braced pikes (E1.2 faces the rider)
ROLES_D = {"A1.9": "hammer_left", "A1.2": "line1"}


def scene_d(cav=(0, -100), melee_foot=False):
    us = [unit("A1.9", "Rom_Equites", cav[0], cav[1], 90), unit("E1.2", "Gre_Bronze_Shield_Pike", 0, 0, 189)]
    if melee_foot:
        us.append(unit("A1.2", "Rom_Hastati", 0, -15, 150))
    return scene(400, us)


logs = []
st = scene_d()
t = tactician(logs, ROLES_D, st)
out = run(t, st, [attack("A1.9", "E1.2", name="Hammer A1.9")])
g9 = out["A1.9"]
check("D1 veto: A1.9 never charges braced pikes frontally, it rides to a side point 35 m beside E1.2",
      g9["task"] == "move" and abs(math.hypot(*g9["to"]) - 35.0) < 0.5 and abs(g9["to"][1]) < 0.5
      and any("H2: veto A1.9 charge into E1.2 (braced pikes, frontal)" in x for x in logs), (g9, logs))
st = scene_d(cav=(-100, 0))
t = tactician(logs, ROLES_D, st)
out = run(t, st, [attack("A1.9", "E1.2", name="Hammer A1.9")])
check("D2 from the flank (90 degrees off its front) the charge stays", out["A1.9"]["task"] == "attack", out["A1.9"])
st = scene_d()
t = tactician(logs, ROLES_D, st)
out = run(t, st, [attack("A1.9", "E1.2", name="Hammer A1.9", attack_from="rear")])
check("D3 with attack_from rear (the executor goes round) the charge stays",
      out["A1.9"]["task"] == "attack" and out["A1.9"]["attack_from"] == "rear", out["A1.9"])
st = scene_d(melee_foot=True)
t = tactician(logs, ROLES_D, st, melee=("A1.2",))
out = run(t, st, [attack("A1.9", "E1.2", name="Hammer A1.9"), attack("A1.2", "E1.2")])
check("D4 pikes in melee with own foot are not braced: the charge stays", out["A1.9"]["task"] == "attack", out["A1.9"])

# --- E: lone attack on a Principes block (20261112_190916 19:14:48)
ROLES_E = {"A1.1": "line1", "A1.3": "line1", "A1.4": "line1"}


def scene_e():
    us = [unit("A1.1", "GAR_Ita_Garrisoned_Swordsmen", -20, 354, 143), unit("A1.3", "GAR_Ita_Town_Guard", 33, 349, 132),
          unit("A1.4", "GAR_Ita_Town_Guard", 4, 347, 143)]
    us += [unit(k, "Rom_Principes", x, z, m, 20.0) for k, x, z, m in (("E1.5", -6, 272, 128), ("E1.3", -37, 290, 97),
                                                                      ("E1.4", -52, 270, 63), ("E1.6", 21, 244, 129))]
    return scene(500, us)


logs = []
st = scene_e()
t = tactician(logs, ROLES_E, st)
out = run(t, st, [attack("A1.3", "E1.5"), line("Line 1", ["A1.1", "A1.4"], (0, 350))])
check("E1 A1.3 alone against E1.5 and three more Principes (power 8 x its own): vetoed, holds and defends",
      out["A1.3"]["task"] == "halt" and out["A1.3"].get("engage_within_m") == F2.H2_HOLD_ENGAGE_M
      and any("H2: veto A1.3 attack on E1.5 (alone against E1.5, E1.3, E1.4, E1.6" in x for x in logs), (out, logs))
logs = []
t = tactician(logs, ROLES_E, st)
out = run(t, st, [attack("A1.3", "E1.5"), attack("A1.4", "E1.3"), attack("A1.1", "E1.4")])
check("E2 the whole line attacks together (power 2.6 x): no veto",
      all(out[k]["task"] == "attack" for k in ("A1.1", "A1.3", "A1.4")) and not any("veto" in x for x in logs), logs)

# --- hook, switch, safety
logs = []
st = scene_a(100)
t = tactician(logs, ROLES_A, st, melee=("A1.2",))
t.phase = "advance"
gs = groups_a()
before = [dict(g) for g in gs]
F2.apply(t, st, gs, t.foes(st))
check("F1 not engaged: nothing changes", gs == before, gs)
t = tactician(logs, ROLES_A, st, melee=("A1.2",))
t.own = None   # broken: the tick context raises
gs = groups_a()
before = [dict(g) for g in gs]
F2.apply(t, st, gs, t.foes(st))
check("F2 an error leaves the groups as they were, one log line", gs == before
      and sum("H2: error" in x for x in logs) == 1, logs[-2:])
src = inspect.getsource(T.Tactician.step)
check("F3 hook in the field branch only: after the siege returns, behind FRONT2_ON",
      src.find("F2.apply(") > src.find("return self.siege_finish") > 0 and "if FRONT2_ON:" in src
      and "F2." not in inspect.getsource(T.Tactician.siege_finish), "")
check("F4 switch FRONT2_ON is a plain bool (on since 13.11. for the owner's game test)", isinstance(DEFAULT_ON, bool),
      DEFAULT_ON)
print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
