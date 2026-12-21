"""test_twai_gw1.py - GW1 (owner 21.11.): the general leaves the field only in a lost battle or on Claude's explicit
withdraw directive, never because of a short step back (twai_genstay.py, hooks in twai_retreat.directives and
twai_genfight.decides). Bug scene: field battle, verdict critical (not lost), Claude moves the general 70 m back behind
his line; RW1 made that a withdraw and he left the field. Also: switch off (old), lost battle, endgame flight, Claude's
withdraw, siege and hold profile unchanged, other units unchanged, a far march, Z13z7 alone (GW1_ALONE off and on).
Synthetic scenes, types from twai_units.json. Start: python test_twai_gw1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_withdrawaway as _WAFX
_WAFX.WAF1_ON = False   # WAF1 off here (this file checks the first withdraw line, WAF1 puts a run move before it; test_twai_waf1.py checks WAF1)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import os

import twai_exec as X
import twai_genclaude as GC
import twai_genstay as GW
import twai_retreat as RW
import twai_tactics as T
import twai_retreat as _RT_PIN   # noqa: E402
_RT_PIN.CLAUDE_WD_BAL, _RT_PIN.CLAUDE_WD_LOSS = 100.0, 0.0   # owner 08.12.: Claude's withdraw plausibility check pinned open here
import twai_whiteflag as WD   # WD3: a move away in a critical battle not lost stays a move (test_twai_wd3)
WDS = WD.WD3_ON   # restored after the sections that pin the old RW1 path

GC.GW3_ON = False   # GW3 (Claude's withdraw only as the last resort) has its own test; here the old withdraw is pinned

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
CHECKS = [0]
SWITCH, ALONE = GW.GW1_ON, GW.GW1_ALONE   # the regression may run this file with the switch off: set per section here


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def kind(bt="land_normal"):
    return T.battle_kind(kv={"pb.battle_type": bt, "pb.seige_battle": "false", "pb.naval_battle": "false",
                             "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})


FIELD, VILLAGE = kind(), kind("settlement_unfortified")   # the AI defends in both
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.3": ("Rom_Principes_Early_Allied", "inf"),
         "A1.4": ("Gal_Axewarriors", "inf"), "E1.3": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Light_Cav", "cav")}
CAPS = {"withdraw", "rout", "shot", "fire", "skirmish", "guard"}
# the line A1.3 / A1.4 fights E1.3 at z = 0..22; the general stands 70 m behind it
POS = {"A1.1": (0, -70), "A1.3": (-30, 0), "A1.4": (30, 0), "E1.3": (0, 22), "E1.6": (250, 150)}
BACK = {"unit": "A1.1", "action": "move", "x": 0, "z": -140, "seconds": 60}   # Claude: 70 m back behind the line


def unit(uid, x, z, men=120):
    typ, kd = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kd, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, *v) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": set(CAPS)}


def tac(level="critical", battle=FIELD, logs=None):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.3": "line1", "A1.4": "line1"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = set(CAPS), True
    t.battle = battle
    t.verdict.level, t.verdict.lost = level, level == "lost"
    t.verdict.update = lambda *a, **kw: None   # the scene keeps its verdict level
    return t


def run(t, pos, ticks=3, t0=100):
    """Full step plus executor: (A1.1 group names, A1.1 tasks, executor lines for A1.1)."""
    ex = X.Executor()
    names, tasks, lines = [], [], []
    for k in range(ticks):
        st = scene(t0 + k, pos)
        plan, _ab = t.step(st)
        if plan:
            ex.set_plan(plan, st)
        lines += [x for x in ex.order_lines(st, ex.step(st)) if x.startswith("o=A1.1,")]
        g = next((g for g in t.last_groups if "A1.1" in g["units"]), None) or {}
        names.append(g.get("name"))
        tasks.append(g.get("task"))
    return names, tasks, lines


def claude(t, d, pos=POS):
    return t.set_directives([dict(d)], scene(99, pos))


# ---------------------------------------------------------------- 1. the bug scene
print("--- 1. field, verdict critical (not lost): Claude moves the general 70 m back behind his line")
GW.GW1_ON, GW.GW1_ALONE = True, False
L = []
t = tac("critical", logs=L)
w = claude(t, BACK)
check("RW1 still calls it a retreat (70 m farther from the enemy, battle critical)",
      RW.is_retreat(t, scene(99, POS)["by_id"]["A1.1"], BACK, t.foes(scene(99, POS))))
check("GW1 on: the general is not withdrawn, no 'withdraws from the field instead' warning",
      "A1.1" not in t.withdrawn and not any("withdraws from the field" in x for x in w), (t.withdrawn, w))
check("... the directive stays a move directive", t.directives.get("A1.1", ({},))[0].get("action") == "move",
      t.directives)
names, tasks, lines = run(t, POS)
check("full step: the general gets Claude's move, never a withdraw group (%s)" % names,
      set(tasks) == {"move"} and "withdraw" not in tasks, (names, tasks))
check("executor: a move line to (0, -140), no o=A1.1,withdraw or rout (%s)" % lines,
      any(x.startswith("o=A1.1,move,0.0,-140.0") for x in lines)
      and not any(x.split(",")[1] in ("withdraw", "rout") for x in lines), lines)
check("log: 'GW1: ... stays a move, he steps back and stays in the battle'",
      any(x.startswith("GW1: Claude's move for the general A1.1") and "stays in the battle" in x for x in L), L[-3:])

# ---------------------------------------------------------------- 2. switch off: the old behaviour
print("--- 2. switch off: RW1 as before (the bug)")
GW.GW1_ON, WD.WD3_ON = False, False   # WD3 off too: the old RW1 path at critical
t = tac("critical")
w = claude(t, BACK)
names, tasks, lines = run(t, POS)
GW.GW1_ON, WD.WD3_ON = True, WDS
check("GW1 off: the same move makes the general withdraw (RW1 warning, tac.withdrawn)",
      "A1.1" in t.withdrawn and any("withdraws from the field instead" in x for x in w), (t.withdrawn, w))
check("GW1 off: withdraw group and the bridge line o=A1.1,withdraw (%s)" % lines,
      "withdraw" in tasks and "o=A1.1,withdraw" in lines, (tasks, lines))

# ---------------------------------------------------------------- 3. lost battle: withdraw stays allowed
print("--- 3. lost battle: the step back is still a withdraw")
t = tac("lost")
claude(t, BACK)
check("verdict lost: the move is a retreat, the general withdraws (RW1)", "A1.1" in t.withdrawn, t.withdrawn)
t = tac("critical")
t.hopeless = True
claude(t, BACK)
check("battle hopeless (verdict level critical): the general withdraws", "A1.1" in t.withdrawn, t.withdrawn)
t = tac("critical")
t.endgame = "flight"
check("endgame flight counts as lost for GW1 (lost() True, applies() False)",
      GW.lost(t) and not GW.applies(t, scene(99, POS)["by_id"]["A1.1"]))

# ---------------------------------------------------------------- 4. Claude's explicit withdraw
print("--- 4. Claude's withdraw directive")
t = tac("critical")
w = claude(t, {"unit": "A1.1", "action": "withdraw"})
names, tasks, lines = run(t, POS)
check("critical: Claude's withdraw for the general still takes him off the field (withdrawn, line o=A1.1,withdraw)",
      "A1.1" in t.withdrawn and "o=A1.1,withdraw" in lines, (t.withdrawn, lines))
t = tac("even")
claude(t, {"unit": "A1.1", "action": "withdraw"})
check("even battle: Claude's withdraw still works", "A1.1" in t.withdrawn, t.withdrawn)

# ---------------------------------------------------------------- 5. siege and hold profile unchanged
print("--- 5. siege and hold profile unchanged")
res = {}
WD.WD3_ON = False   # GW1 isolation in a siege on the old RW1 path (WD3 keeps it a move at critical)
for on in (True, False):
    GW.GW1_ON = on
    t = tac("critical")
    t.siege_def = lambda: True
    w = []
    left = RW.directives(t, [dict(BACK)], scene(99, POS), w)
    res[on] = (sorted(t.withdrawn), left, w)
GW.GW1_ON, WD.WD3_ON = True, WDS
check("siege defence: RW1 identical with GW1 on and off (the general withdraws)",
      res[True] == res[False] and res[True][0] == ["A1.1"], res)
res = {}
for on in (True, False):
    GW.GW1_ON = on
    t = tac("critical", VILLAGE)
    w = []
    left = RW.directives(t, [dict(BACK)], scene(99, POS), w)
    res[on] = (sorted(t.withdrawn), left, w)
GW.GW1_ON = True
check("village defence (hold profile): the move is refused as before, identical on and off",
      res[True] == res[False] and not res[True][0] and not res[True][1] and any("hold" in x for x in res[True][2]), res)

# ---------------------------------------------------------------- 6. other units, far march, no retreat
print("--- 6. other units and a far march keep RW1")
t = tac("lost")   # WD3: RW1 rule 2 for every other unit needs a lost battle now
claude(t, {"unit": "A1.3", "action": "move", "x": -30, "z": -80, "seconds": 60})
check("lost: a foot unit's move 80 m back is still a withdraw (RW1 for every other unit)", "A1.3" in t.withdrawn,
      t.withdrawn)
WD.WD3_ON = False   # GW1's 250 m edge on the old RW1 path (WD3 keeps a far march at critical a move)
t = tac("critical")
claude(t, {"unit": "A1.1", "action": "move", "x": 0, "z": -400, "seconds": 60})
WD.WD3_ON = WDS
check("critical: the general marched 400 m back (no own unit within 250 m of the spot) is a withdraw as before",
      "A1.1" in t.withdrawn, t.withdrawn)
L = []
t = tac("behind", logs=L)
claude(t, BACK)
check("verdict behind: no retreat at all, a plain move, no GW1 log",
      "A1.1" not in t.withdrawn and not any(x.startswith("GW1:") for x in L), (t.withdrawn, L))

# ---------------------------------------------------------------- 7. Z13z7 alone (GW1_ALONE)
print("--- 7. Z13z7 alone: no own unit within 250 m, a rider as fast 100 m off (not closing)")
ALONE_POS = {"A1.1": (0, -330), "A1.3": (-30, 0), "A1.4": (30, 0), "E1.3": (0, 22), "E1.6": (100, -330)}
_gw2, GW.GW2_ON = GW.GW2_ON, False   # old G13w6 rule, GW2 (owner 22.11. general.9) replaces it
t = tac("even")
names, tasks, lines = run(t, ALONE_POS)
check("GW1_ALONE off (default, owner rule Z13z7): the alone general withdraws as before (%s)" % lines,
      "A1.1" in t.withdrawn and "o=A1.1,withdraw" in lines, (names, lines))
GW.GW2_ON = _gw2
GW.GW1_ALONE = True
L = []
t = tac("even", logs=L)
names, tasks, lines = run(t, ALONE_POS)
check("GW1_ALONE on, battle even: no withdraw, he stays in the battle (%s)" % names,
      "A1.1" not in t.withdrawn and "withdraw" not in tasks and not any(",withdraw" in x for x in lines),
      (names, tasks, lines))
check("... log 'GW1: general A1.1 is alone, battle even but not lost'",
      any(x.startswith("GW1: general A1.1 is alone, battle even") for x in L), L[-3:])
t = tac("lost")
names, tasks, lines = run(t, ALONE_POS)
check("GW1_ALONE on, battle lost: the general withdraws", "A1.1" in t.withdrawn and "withdraw" in tasks, tasks)
GW.GW1_ALONE = False

# ---------------------------------------------------------------- 8. never raises
print("--- 8. errors")
GW.GW1_ALONE = True
check("keeps_move / keeps_alone on a broken tactician: False, no exception",
      GW.keeps_move(object(), {"id": "A1.1"}, BACK, [], []) is False
      and GW.keeps_alone(object(), {}, {"id": "A1.1"}, "alone") is False)
GW.GW1_ALONE = False

GW.GW1_ON, GW.GW1_ALONE = SWITCH, ALONE
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
if fails:
    print("RESULT gw1: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT gw1: OK (0 errors)")
