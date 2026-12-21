"""test_twai_gw3.py - GW3 (owner rules general.9 22.11. and GN2 21.11., game test 20261122_133832): Claude's orders for
the general follow the owner's general rules in a field battle (twai_genclaude.py). (a) Claude's withdraw of the general
in a battle not lost goes through GW2's last-resort check (hook in twai_retreat.directives); (b) Claude's attack
directive for the general obeys GN2's radius and the way back (hook in twai_genplus.final). Synthetic scenes, full
Tactician.step plus executor, types from twai_units.json. Start: python test_twai_gw3.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_withdrawaway as _WAFX
_WAFX.WAF1_ON = False   # WAF1 off here (this file checks the first withdraw line, WAF1 puts a run move before it; test_twai_waf1.py checks WAF1)
import os

import twai_exec as X
import twai_genclaude as GC
import twai_genradius as GR
import twai_genstay as GW
import twai_tactics as T
import twai_retreat as _RT_PIN   # noqa: E402
_RT_PIN.CLAUDE_WD_BAL, _RT_PIN.CLAUDE_WD_LOSS = 100.0, 0.0   # owner 08.12.: Claude's withdraw plausibility check pinned open here
__import__("twai_advhint").ADV45_ON = False   # ADV45 (on since FX1 01.12.): A1.5's rider attack becomes TWAI's rear
#   job "Flank A1.5"; this file checks the locked "Claude:" group beside the general (hints: test_twai_adv45)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
CHECKS = [0]
SW = (GC.GW3_ON, GW.GW2_ON, GW.GW1_ALONE, GR.GN2_ON)
T.H1_ON = False
__import__("twai_cavhold").CH1_ON = False   # CH1 (22.11.): A1.5 would wait behind the spears; this test checks GW3 only


def check(name, ok, info=""):
    CHECKS[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def kind(bt="land_normal", siege="false"):
    return T.battle_kind(kv={"pb.battle_type": bt, "pb.seige_battle": siege, "pb.naval_battle": "false",
                             "player_faction": "rom_rome", "attacker.faction": "rom_rome", "defender.faction": "x"})


TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
         "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.5": ("Rom_Equites", "cav"),
         "E1.3": ("Syr_Greek_Levies", "inf"), "E1.6": ("Gre_Light_Cav", "cav"), "E1.7": ("Gre_Light_Cav", "cav"),
         "E1.9": ("Gal_Medium_Cav", "cav")}
CAPS = {"withdraw", "rout", "shot", "fire", "skirmish", "guard"}


def unit(uid, x, z, men=120):
    typ, kd = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": typ, "kind": kd, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 20.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None):
    us = [unit(k, *v, **({"men": men[k]} if men and k in men else {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": set(CAPS)}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tac(level="critical", logs=None, siege="false"):
    t = T.Tactician(DB, log=(logs.append if logs is not None else None))
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "line2"}
    t.phase, t.phase_since = "engage", 0
    t.gabil.avail, t.gabil.known = {}, True
    t.caps, t.caps_told = set(CAPS), True
    t.h1 = H1()
    t.battle = kind("land_normal")
    t.verdict.level, t.verdict.lost = level, level == "lost"
    t.verdict.update = lambda *a, **kw: None
    if siege == "true":
        t.siege_def = lambda: True
    return t


def gname(t):
    return next((g["name"] for g in t.last_groups if "A1.1" in g["units"]), None)


def run(t, pos, ticks=2, t0=100, men=None, d=None):
    """Directive (optional) plus full step plus executor: (warnings, A1.1 lines, A1.1 group names)."""
    ex = X.Executor()
    lines, names, warn = [], [], []
    if d is not None:
        warn = t.set_directives([d], scene(t0, pos, men))
    for k in range(ticks):
        st = scene(t0 + k, pos, men)
        plan, _ab = t.step(st)
        if plan:
            ex.set_plan(plan, st)
        lines += [x for x in ex.order_lines(st, ex.step(st)) if x.startswith("o=A1.1,")]
        names.append(gname(t))
    return warn, lines, names


def gl(L, w):
    return [x for x in L if x.startswith(w)]


# ---------------------------------------------------------------- (a) Claude's withdraw
LINE = {"A1.2": (-30, 0), "A1.3": (30, 0), "E1.3": (0, 22)}
POS_A = dict(LINE, **{"A1.1": (0, -300), "E1.6": (0, -440)})                       # foot A1.3 reachable in time
POS_N = dict(LINE, **{"A1.1": (0, -500), "E1.9": (0, -360)})                       # no way at all (20 men)
WD = {"unit": "A1.1", "action": "withdraw"}
GC.GW3_ON, GW.GW2_ON, GW.GW1_ALONE = True, True, False
check("defaults: GW3_ON on", SW[0] is True)
L = []
t = tac("critical", L)
warn, lines, names = run(t, POS_A, d=WD)
check("critical, not lost, foot reachable: Claude's withdraw refused, no withdraw line (%s)" % lines,
      "A1.1" not in t.withdrawn and "o=A1.1,withdraw" not in lines, (t.withdrawn, lines))
check("... log GW3 refused (battle critical, not lost): own foot A1.2 in time",
      any("GW3: Claude's withdraw of the general A1.1 refused (battle critical, not lost): own foot A1.2 in time" in x
          for x in L), gl(L, "GW3"))
check("... Claude is told (warning 'Directive refused')", any("Directive refused" in w and "A1.1" in w for w in warn), warn)
check("... the general takes GW2's way: a move order to the foot",
      any(",move," in x for x in lines), (names, lines))
check("... no 'Withdraw: A1.1 leaves the battlefield' line", not any("Withdraw: A1.1" in x for x in L), gl(L, "Withdraw"))
L = []
t = tac("lost", L)
warn, lines, names = run(t, POS_A, d=WD)
check("battle lost: Claude's withdraw allowed as before", "A1.1" in t.withdrawn and not gl(L, "GW3"), (t.withdrawn, L))
L = []
t = tac("critical", L)
warn, lines, names = run(t, POS_N, d=WD, men={"A1.1": 20, "E1.9": 120})
check("critical, not lost, GW2 finds no way: Claude's withdraw allowed", "A1.1" in t.withdrawn and not gl(L, "GW3"),
      (t.withdrawn, L))
POS_U = dict(LINE, **{"A1.1": (0, -300), "E1.6": (0, -440), "A1.5": (0, -100)})
L = []
t = tac("critical", L)
warn, lines, names = run(t, POS_U, d={"unit": "A1.5", "action": "withdraw"})
check("a withdraw of another unit is unchanged (A1.5 withdraws, no GW3 line)", "A1.5" in t.withdrawn and not gl(L, "GW3"),
      (t.withdrawn, L))
L = []
t = tac("critical", L, siege="true")
warn, lines, names = run(t, POS_A, ticks=0, d=WD)     # directive only: the siege step needs a map
check("siege: Claude's withdraw of the general unchanged (GW3 does not apply)", "A1.1" in t.withdrawn and not gl(L, "GW3"),
      (t.withdrawn, L))
GC.GW3_ON = False
L = []
t = tac("critical", L)
warn, lines, names = run(t, POS_A, d=WD)
check("GW3_ON off: the old withdraw", "A1.1" in t.withdrawn and "o=A1.1,withdraw" in lines and not gl(L, "GW3"),
      (t.withdrawn, lines, L))
GC.GW3_ON, GW.GW2_ON = True, False
L = []
t = tac("critical", L)
warn, lines, names = run(t, POS_A, d=WD)
check("GW2_ON off: GW3 does not apply, the old withdraw", "A1.1" in t.withdrawn and not gl(L, "GW3"), (t.withdrawn, L))
GW.GW2_ON = True
t = tac("critical")
st = scene(100, POS_A)
real = GW.ways


def boom(*a, **k):
    raise RuntimeError("boom")


GW.ways = boom
check("an error in the check: no raise, the withdraw is not blocked",
      GC.withdraw_refused(t, st, st["by_id"]["A1.1"], t.foes(st)) is None)
GW.ways = real

# ---------------------------------------------------------------- (b) Claude's attack
# line 1 A1.2 / A1.3 at z = 0 around x = 0: his home is (0, -70); the targets lie around it
BASE = {"A1.1": (0, -70), "A1.2": (-30, 0), "A1.3": (30, 0), "E1.3": (0, 400)}
ATK = {"unit": "A1.1", "action": "attack", "target": "E1.6"}
GR.GN2_ON = True


def atk(pos, ticks=3, level="critical", siege="false"):
    L = []
    t = tac(level, L, siege)
    warn, lines, names = run(t, dict(BASE, **pos), ticks=ticks, d=ATK)
    return t, L, warn, lines, names


t, L, warn, lines, names = atk({"E1.6": (0, 20)})
check("attack on a target 90 m from his place: allowed, a Claude group (%s)" % names,
      (names[-1] or "").startswith("Claude:"), (names, L))
check("... no GW3 line", not gl(L, "GW3"), L)
t, L, warn, lines, names = atk({"E1.6": (0, 120)})
check("attack on a target 190 m from his place: refused (%s)" % names,
      not any((n or "").startswith("Claude:") for n in names) and "General GW3 back" in names, (names, L))
check("... log GW3 attack E1.6 refused (190 m from his place behind the centre, limit 100 m)",
      any("GW3: Claude's attack E1.6 for the general refused (190 m from his place behind the centre, limit 100 m)" in x
          for x in L), gl(L, "GW3"))
check("... Claude is told like PT1 ('Plan task broken: A1.1 (attack refused')",
      any(a.startswith("Plan task broken: A1.1 (attack refused") for a in t.ask_reasons), t.ask_reasons)
check("... ADV3 (switch on): the refusal waits for Claude's next briefing (ENGINE REFUSED)",
      not __import__("twai_advtell").ADV3_ON
      or ("A1.1", "attack", "E1.6") in (t.__dict__.get("_adv3") or {}).get("pending", {}), t.__dict__.get("_adv3"))
check("... the directive is dropped", "A1.1" not in t.directives, list(t.directives))
check("... the general rides to his place (move line)", any(",move," in x for x in lines), lines)
# a faster rider cutting off the way back: the target is near, E1.7 stands behind him
t, L, warn, lines, names = atk({"E1.6": (0, 20), "E1.7": (0, -140)})
check("a faster rider E1.7 cuts off the way back: refused (%s)" % names,
      "General GW3 back" in names and any("cuts off the way back" in x for x in gl(L, "GW3")), (names, gl(L, "GW3")))
# ends when he leaves the radius
L = []
t = tac("critical", L)
p1 = dict(BASE, **{"E1.6": (0, 20)})
t.set_directives([ATK], scene(100, p1))
t.step(scene(100, p1))
n1 = gname(t)
t.step(scene(101, dict(p1, **{"A1.1": (0, 75)})))       # 145 m from home: beyond 100 + 30
n2 = gname(t)
check("running directive: allowed at the start (%s), ends 145 m from his place (%s)" % (n1, n2),
      (n1 or "").startswith("Claude:") and n2 == "General GW3 back", (n1, n2))
check("... log GW3 attack ends (145 m from his place)",
      any("GW3: Claude's attack for the general ends (145 m from his place)" in x for x in L), gl(L, "GW3"))
# in melee the running attack is kept (GN2 never ends a job while he touches the enemy)
L = []
t = tac("critical", L)
t.set_directives([ATK], scene(100, p1))
t.step(scene(100, p1))
t.step(scene(101, dict(p1, **{"A1.1": (0, 75), "E1.6": (0, 80)})))
n3 = gname(t)
check("in melee beyond the radius the attack is kept (%s)" % n3, (n3 or "").startswith("Claude:"), (n3, L))
# not the general: unchanged
L = []
t = tac("critical", L)
far = dict(BASE, **{"E1.6": (0, 120), "A1.5": (0, -20)})
t.set_directives([{"unit": "A1.5", "action": "attack", "target": "E1.6"}], scene(100, far))
t.step(scene(100, far))
n5 = next((g["name"] for g in t.last_groups if "A1.5" in g["units"]), None)
check("another unit's far attack is unchanged (%s)" % n5, (n5 or "").startswith("Claude:") and not gl(L, "GW3"), (n5, L))
t, L, warn, lines, names = atk({"E1.6": (0, 120)}, level="lost")
check("battle lost: no GW3 refusal (%s)" % names, not gl(L, "GW3"), L)
GC.GW3_ON = False
t, L, warn, lines, names = atk({"E1.6": (0, 120)})
check("GW3_ON off: the far attack runs as before (%s)" % names, not gl(L, "GW3") and "General GW3 back" not in names,
      (names, L))
GC.GW3_ON = True
L = []
t = tac("critical", L, siege="true")
st = scene(100, dict(BASE, **{"E1.6": (0, 120)}))
grp = {"name": "Claude: A1.1 attack E1.6", "units": ["A1.1"], "task": "attack", "target": "E1.6"}
t.observe(st)
check("siege: the far attack is not refused (GW3 does not apply)", GC.attack(t, st, st["by_id"]["A1.1"], grp, []) is False
      and not gl(L, "GW3"), L)
GC.GW3_ON, GW.GW2_ON, GW.GW1_ALONE, GR.GN2_ON = SW
print("%d checks, %d failed" % (CHECKS[0], len(fails)))
print("RESULT gw3: %s" % ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), "; ".join(fails))))
raise SystemExit(len(fails))
