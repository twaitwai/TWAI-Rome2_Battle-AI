"""test_twai_cmd2.py - CMD2 (twai_cmdgoal.py): the commander's goal on board["goal"], measure only (Plan_CMD.md).
Hand-built boards (CMD1 shape) and a small fake tactician for the rules, one full Tactician.step run (CMD2 off and
on) for the proof that no group changes.
Start: python twai_dev\tests\test_twai_cmd2.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import sys

import twai_cmdgoal as G
import twai_command as CMD

SAVE = (G.CMD2_ON, CMD.CMD1_ON)
G.CMD2_ON = CMD.CMD1_ON = True   # the regression may run this file with the switches off: pinned on, restored at the end
SAVE_B = G.CMD2B_ON
G.CMD2B_ON = False   # CMD2b changes these rules on purpose: this file checks the CMD2 rules (test_twai_cmd2b.py the new ones)
DEF = (G.CMD2_LOG_S, G.CMD2_HOLD_S, G.CMD2_STANDOFF_S)
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


class Verdict:
    def __init__(self, level="even", lost=False, won=False):
        self.level, self.lost, self.won = level, lost, won


class DB:
    def role_of(self, u):
        return u.get("role")


class Tac:
    def __init__(self, posture="attack", phase="engage", level="even", intent="x", roles=None, **kw):
        self.plan = {"intent": intent, "posture": posture}
        self.phase = phase
        self.verdict = Verdict(level, kw.get("lost", False), kw.get("won", False))
        self.roles = roles if roles is not None else {"A1": "line1", "A2": "line1", "A5": "hammer_right", "A6": "reserve"}
        self.db = DB()
        self.logs = []
        if "so" in kw:
            self._so1 = {"tick": None, "since": kw["so"], "last": -10 ** 9}
        if kw.get("hopeless"):
            self.hopeless = True

    def posture(self):
        return self.plan.get("posture", "attack")

    def log(self, s):
        self.logs.append(s)


def sec(own, enemy, cls, contact=0, ratio=1.0, free=()):
    return {"own": list(own), "enemy": list(enemy), "routing": [], "hidden": [], "own_power": 1.0, "enemy_power": 1.0,
            "ratio": ratio, "cls": cls, "cls_stable": cls, "contact": contact,
            "free_riders": [{"id": f, "near": None, "dist": 99.0} for f in free], "lost": 0}


def form(members, sectors, unit_sector=None):
    return {"members": list(members), "units": {m: {"sector": unit_sector or sectors[0], "men": 100, "contact": 0,
                                                    "owner": None, "target": None} for m in members},
            "sectors": list(sectors), "contact": 0, "power": 1.0}


def board(tick=100, left=None, centre=None, right=None, forms=None):
    f = {"line1": form(["A1", "A2"], ["centre"]), "line2": form([], []), "reserve": form(["A6"], ["centre"]),
         "cavalry": form(["A5"], ["right"]), "missiles": form(["A7"], ["centre"]), "general": form(["A0"], ["centre"])}
    f.update(forms or {})
    return {"tick": tick, "band": [-40, 40], "formations": f, "sectors": {
        "left": left or sec([], [], "empty"), "centre": centre or sec(["A1", "A2", "A6", "A7", "A0"], ["E1"], "even", 2),
        "right": right or sec(["A5"], ["E2"], "even", 0)}}


def goal(tac, b=None, st=None):
    b = b or board()
    G.update(tac, st, b)
    return b.get("goal")


print("--- army goal")
check("1 posture attack, state even: attack", goal(Tac())["army"] == "attack")
check("2 posture defend: hold", goal(Tac(posture="defend"))["army"] == "hold")
g = goal(Tac(so=60))
check("3 attack and stand-off since 40 s: break the stand-off; 20 s: attack",
      g["army"] == "break the stand-off" and goal(Tac(so=80))["army"] == "attack", g)
check("4 state behind (and critical): win time, general rally",
      goal(Tac(level="behind"))["army"] == "win time" and goal(Tac(level="critical", posture="defend"))["army"] ==
      "win time" and goal(Tac(level="behind"))["formations"]["general"] == "rally")
g = goal(Tac(lost=True, level="lost"))
check("5 lost (and hopeless): save the army, no main, line1 fall back, reserve covers the retreat",
      g["army"] == "save the army" and g["main"] is None and g["formations"]["line1"] == "fall back" and
      g["formations"]["reserve"] == "cover the retreat" and
      goal(Tac(hopeless=True))["army"] == "save the army", g)
check("6 phase pursuit or verdict won: pursue",
      goal(Tac(phase="pursuit"))["army"] == "pursue" and goal(Tac(won=True, level="won"))["army"] == "pursue")

print("--- main effort sector")
check("7 only hammer_right roles: main right, right breaks", goal(Tac())["main"] == "right" and
      goal(Tac())["sectors"]["right"] == "break")
check("8 only hammer_left: main left", goal(Tac(roles={"A1": "line1", "A5": "hammer_left"}),
                                          board(right=sec(["A5"], ["E2"], "even")))["main"] == "left")
both = {"A1": "line1", "A5": "hammer_right", "A3": "hammer_left"}
b8 = board(left=sec(["A3"], ["E3"], "even"))
check("9 both hammers: the intent decides",
      goal(Tac(roles=both, intent="Cavalry breaks through on the left wing"), b8)["main"] == "left" and
      goal(Tac(roles=both, intent="Cavalry breaks through on the right"), board(left=sec(["A3"], ["E3"], "even")))["main"] ==
      "right")
b9 = board(left=sec(["A3"], ["E3"], "strong", 0, 2.0), right=sec(["A5"], ["E2"], "strong", 0, 3.0))
check("10 ambiguous roles and intent: best strong ratio with enemies (right 3.0)",
      goal(Tac(roles={"A1": "line1"}, intent="hold and win"), b9)["main"] == "right")
check("11 no hammer, no side, nothing strong: main None, missiles support centre",
      goal(Tac(roles={"A1": "line1"}))["main"] is None and
      goal(Tac(roles={"A1": "line1"}))["formations"]["missiles"] == "support centre")

print("--- sector and formation tasks")
b = board(left=sec(["A3"], ["E3"], "weak", 1, 0.4), centre=sec(["A1"], ["E1"], "even", 2))
g = goal(Tac(), b)
check("12 sectors: weak with contact hold, centre with line 1 in contact pin, main break",
      g["sectors"] == {"left": "hold", "centre": "pin", "right": "break"}, g["sectors"])
g = goal(Tac(level="behind"), board(left=sec(["A3"], ["E3"], "weak", 1, 0.4)))
check("13 win time: weak sector delays, empty sector watches", g["sectors"]["left"] == "delay" and
      goal(Tac(posture="defend", roles={}))["sectors"]["left"] == "watch", g["sectors"])
check("14 reserve commits to the weak sector with contact, else waits",
      goal(Tac(), board(left=sec(["A3"], ["E3"], "weak", 1, 0.4)))["formations"]["reserve"] == "commit left" and
      goal(Tac())["formations"]["reserve"] == "wait")
g = goal(Tac())
check("15 attack with main: line1 pin, line2 none (empty), cavalry hammer right, missiles support right",
      g["formations"]["line1"] == "pin" and g["formations"]["line2"] == "none" and
      g["formations"]["cavalry"] == "hammer right" and g["formations"]["missiles"] == "support right", g["formations"])
st = {"by_id": {"A5": {"id": "A5", "role": "missile_cav"}}}
bf = board(right=sec(["A5"], ["E2"], "even", 0, 1.0, free=["E9"]))
g1 = goal(Tac(posture="defend", roles={"A5": "hammer_right"}), bf, st)
g2 = goal(Tac(posture="defend", roles={}), board(right=sec(["A5"], ["E2"], "even", 0, 1.0, free=["E9"])),
          {"by_id": {"A5": {"id": "A5", "role": "melee_cav"}}})
g3 = goal(Tac(roles={"A5": "hammer_right"}), bf, st)   # attacking with main right: cover still comes first
check("16 cavalry: cover with a missile rider and free riders in its sector (also when attacking), screen otherwise",
      g1["formations"]["cavalry"] == "cover" and g2["formations"]["cavalry"] == "screen" and
      g3["formations"]["cavalry"] == "cover" and g1["formations"]["line1"] == "hold",
      (g1["formations"], g2["formations"], g3["formations"]))

print("--- log, hold, switch, errors")
t = Tac()
G.update(t, None, board(100))
G.update(t, None, board(101))
n1 = len(t.logs)
t.plan["posture"] = "defend"
r = [G.update(t, None, board(k))["army"] for k in range(102, 108)]
check("17 first goal logged at once, a change published only after 5 s held, then logged once",
      n1 == 1 and t.logs[0].startswith("CMD2: goal attack main right | left watch, centre pin, right break | line1 pin")
      and r == ["attack"] * 5 + ["hold"] and len(t.logs) == 2 and "goal hold" in t.logs[1], (r, t.logs))
t.plan["posture"] = "attack"
r2 = [G.update(t, None, board(k))["army"] for k in range(108, 111)]
t.plan["posture"] = "defend"
r3 = [G.update(t, None, board(k))["army"] for k in range(111, 114)]
check("18 a flicker shorter than 5 s changes nothing and logs nothing", r2 + r3 == ["hold"] * 6 and len(t.logs) == 2,
      (r2, r3, t.logs[2:]))
for k in range(114, 168):
    G.update(t, None, board(k))
check("19 periodic log every 60 s", len(t.logs) == 3 and t.logs[2].startswith("CMD2: goal hold"), t.logs[2:])
G.CMD2_ON = False
t0 = Tac()
b0 = board()
r0 = G.update(t0, None, b0)
G.CMD2_ON = True
check("20 switch off: nothing written, nothing logged", r0 is None and "goal" not in b0 and not t0.logs and
      "_cmd1" not in vars(t0))
tb = Tac()
bad = board()
del bad["sectors"]["right"]["cls_stable"]
bad["formations"] = None
r1, r2 = G.update(tb, None, bad), G.update(tb, None, {"tick": 5})
check("21 broken board: no raise, one CMD2 error line", r1 is None and r2 is None and len(tb.logs) == 1 and
      tb.logs[0].startswith("CMD2 error"), tb.logs)
before = (json.dumps(Tac().plan), dict(Tac().roles))
t2 = Tac()
G.update(t2, None, board())
check("22 measure only: plan, roles unchanged, only _cmd1 memory added",
      (json.dumps(t2.plan), dict(t2.roles)) == before and set(vars(t2)) - set(vars(Tac())) == {"_cmd1"})

print("--- full Tactician.step: identical groups with CMD2 off and on")
import contextlib  # noqa: E402
import io  # noqa: E402
import os  # noqa: E402
import twai_tactics as T  # noqa: E402
C1 = {"__name__": "c1_reuse", "__file__": os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_twai_cmd1.py")}
with contextlib.redirect_stdout(io.StringIO()):   # its own checks run silently; only its run() is reused
    try:
        exec(compile(open(C1["__file__"], encoding="utf-8").read(), C1["__file__"], "exec"), C1)
    except SystemExit:
        pass
sys.modules["twai_cmdgoal"] = G   # its check 22 removed the module from sys.modules
CMD._EXT.clear()
CMD.CMD1_ON = True
h1 = T.H1_ON
T.H1_ON = False   # its stub stands in for tac.h1
G.CMD2_ON = False
_, out_off, lg_off = C1["run"](True)
G.CMD2_ON = True
t_on, out_on, lg_on = C1["run"](True)
T.H1_ON = h1
check("23 identical groups, abilities, roles, assignments and claims every tick with CMD2 off and on",
      out_off == out_on and bool(t_on.last_groups), [k for k in range(len(out_on)) if out_on[k] != out_off[k]])
check("24 the on-run wrote a goal and CMD2 lines, the off-run none, no error",
      "goal" in t_on.board and any(l.startswith("CMD2: goal") for l in lg_on) and
      not any(l.startswith("CMD2") for l in lg_off) and not any("error" in l for l in lg_on),
      [l for l in lg_on if "CMD2" in l or "error" in l][:3])
check("25 defaults: log every 60 s, hold 5 s, stand-off 25 s", DEF == (60, 5, 25), DEF)
G.CMD2_ON, CMD.CMD1_ON = SAVE
G.CMD2B_ON = SAVE_B
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
