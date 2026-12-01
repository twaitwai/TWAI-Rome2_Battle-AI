"""test_twai_cmd2b.py - CMD2b (twai_cmdgoal.CMD2B_ON, read by twai_command too): the board shows held units, the
stand-off needs no contact, the main sector needs own line 1 and an enemy (or the hammer's live target).
Scenes from 20261123_200448 battle 2 (CH1 held A1.5, GE4 the general, SP3b a guard) and 20261124_000650 (stand-off
with 3 in contact at 00:19:11, "main right" from roles with 0 against 0). Switch off = the old lines.
Start: python twai_dev\tests\test_twai_cmd2b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import contextlib
import io
import os
import sys

import twai_cmdgoal as G
import twai_command as CMD
import twai_genpos  # noqa: F401  (GE4_ON is read from sys.modules)

SAVE = (G.CMD2_ON, G.CMD2B_ON, CMD.CMD1_ON)
G.CMD2_ON = G.CMD2B_ON = CMD.CMD1_ON = True   # pinned on, restored at the end
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# the CMD2 test fakes (Tac, sec, form, board) and the CMD1 test scene and tactician, their own checks silent
HERE = os.path.dirname(os.path.abspath(__file__))
C2, C1 = {"__name__": "c2_reuse"}, {"__name__": "c1_reuse"}
for env, f in ((C2, "test_twai_cmd2.py"), (C1, "test_twai_cmd1.py")):
    env["__file__"] = os.path.join(HERE, f)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            exec(compile(open(env["__file__"], encoding="utf-8").read(), env["__file__"], "exec"), env)
        except SystemExit:
            pass
sys.modules["twai_cmdgoal"] = G   # test_twai_cmd1 check 22 removed it
CMD._EXT.clear()
G.CMD2_ON = G.CMD2B_ON = CMD.CMD1_ON = True
Tac, sec, form, board = C2["Tac"], C2["sec"], C2["form"], C2["board"]

print("--- 1 held units (20261123_200448 battle 2)")
t = Tac()
check("1 CH1 wait and break off groups: CH1", CMD.held_by(t, "A1.5", {"name": "CH1 A1.5 waits"}) == "CH1" and
      CMD.held_by(t, "A1.5", {"name": "CH1 A1.5 breaks off"}) == "CH1")
check("2 GE4 escort, SP3b guard, BF1 groups", CMD.held_by(t, "A1.4", {"name": "Guard general GE4 escort A1.4"}) == "GE4"
      and CMD.held_by(t, "A1.4", {"name": "Spear guard SP3b A1.4"}) == "SP3b" and
      CMD.held_by(t, "A1.3", {"name": "BF1 wait A1.3"}) == "BF1")
t.notes = {"A1.1": "General behind the centre of the line (GE4)", "A1.5": "Hammer: E1.2 not bound (FL1), waits at A1.3"}
t._bf1 = {"units": {"A1.6"}}
t._cmd5 = {"loans": {"A1.7": "centre"}}
check("3 GE4 slot of the general, FL1 wait note, BF1 unit set, CMD5 loan",
      CMD.held_by(t, "A1.1", {"name": "General"}) == "GE4" and CMD.held_by(t, "A1.5", {"name": "Hammer right"}) == "FL1"
      and CMD.held_by(t, "A1.6", {"name": "Line 2"}) == "BF1" and CMD.held_by(t, "A1.7", None) == "CMD5")
check("4 a free unit is not held (plain role group, Claude directive)", CMD.held_by(t, "A1.2", {"name": "Line 1"}) is None
      and CMD.held_by(Tac(), "A1.5", {"name": "Claude: A1.5 attacks E1.1"}) is None)

GROUPS = [{"name": "CH1 A1.5 waits", "units": ["A1.5"], "task": "move", "to": [0, -60]},
          {"name": "CH1 A1.6 waits", "units": ["A1.6"], "task": "move", "to": [0, -60]},
          {"name": "General", "units": ["A1.1"], "task": "move", "to": [0, -70]},
          {"name": "Spear guard SP3b A1.8", "units": ["A1.8"], "task": "move", "to": [60, -20]},
          {"name": "Line 1", "units": ["A1.2", "A1.3", "A1.4"], "task": "move", "to": [0, 0]},
          {"name": "Line 2", "units": ["A1.7"], "task": "move", "to": [0, -40]}]


def tick(on, k=100):
    G.CMD2B_ON = on
    lg = []
    tt = C1["tactician"](lg)
    tt.notes = {"A1.1": "General behind the centre of the line (GE4)"}
    b = CMD.update(tt, C1["scene"](k), GROUPS)
    G.CMD2B_ON = True
    return b, lg


b, lg = tick(True)
F = b["formations"]
check("5 board: held members per formation", F["cavalry"]["held"] == [["A1.5", "CH1"], ["A1.6", "CH1"]] and
      F["general"]["held"] == [["A1.1", "GE4"]] and F["reserve"]["held"] == [["A1.8", "SP3b"]] and
      F["line1"]["held"] == [] and F["cavalry"]["units"]["A1.5"]["held"] == "CH1", {k: v.get("held") for k, v in F.items()})
cav = [l for l in lg if l.startswith("CMD1: cavalry")]
check("6 CMD1 formation line: held 2/2 (CH1 A1.5, CH1 A1.6)", cav and cav[0].endswith(", held 2/2 (CH1 A1.5, CH1 A1.6)"),
      cav)
gl = [l for l in lg if l.startswith("CMD2: goal")]
check("7 CMD2: fully held cavalry says held (CH1), no hammer or cover, general held (GE4)",
      gl and "cavalry held (CH1)" in gl[0] and "general held (GE4)" in gl[0] and "reserve held (SP3b)" in gl[0] and
      "cavalry hammer" not in gl[0] and "cavalry cover" not in gl[0], gl)
b0, lg0 = tick(False)
cav0 = [l for l in lg0 if l.startswith("CMD1: cavalry")]
gl0 = [l for l in lg0 if l.startswith("CMD2: goal")]
check("8 switch off: no held on the board, old formation line and old CMD2 line",
      not any("held" in v for v in b0["formations"].values()) and cav0 and "held" not in cav0[0] and
      cav0[0] == cav[0][:cav[0].index(", held")] and gl0 and "held" not in gl0[0], (cav0, gl0))

print("--- 1b partly held formation")
fc = form(["A5", "A8"], ["right"])
fc["units"]["A5"]["target"] = "E2"   # the hammer's live target in the right
fc["held"] = [["A5", "CH1"]]
g = C2["goal"](Tac(), board(forms={"cavalry": fc}, right=sec(["A5", "A8", "A1"], ["E2"], "even", 0)))
check("9 partly held cavalry keeps its task (the CMD1 line shows held 1/2)", g["formations"]["cavalry"] == "hammer right",
      g["formations"])
fc["held"] = [["A5", "CH1"], ["A8", "GE4"]]
g = C2["goal"](Tac(), board(forms={"cavalry": fc}, right=sec(["A5", "A8", "A1"], ["E2"], "even", 0)))
check("10 two holders: held (CH1,GE4)", g["formations"]["cavalry"] == "held (CH1,GE4)", g["formations"])

print("--- 2 stand-off needs no contact (20261124_000650 00:19:11)")
SO = dict(so=60)
centre3 = sec(["A1", "A2", "A6", "A7", "A0", "A5"], ["E1"], "strong", 3)   # the hammer A5 stands in the centre
check("11 stand-off held 40 s but 3 in contact in the centre: attack, why names the contact",
      G.army_goal(Tac(**SO), 100, board(centre=centre3)) == ("attack", "posture attack, state even, contact 3 (no stand-off)"))
check("12 no contact: break the stand-off", G.army_goal(Tac(**SO), 100, board(centre=sec(["A1"], ["E1"], "even", 0)))[0]
      == "break the stand-off")
check("13 nearly none (1 in contact): still break the stand-off",
      G.army_goal(Tac(**SO), 100, board(centre=sec(["A1"], ["E1"], "even", 1)))[0] == "break the stand-off")
check("14 contact in a sector without enemies does not count", G.army_goal(Tac(**SO), 100, board(
    centre=sec(["A1"], ["E1"], "even", 0), left=sec(["A3"], [], "empty", 2)))[0] == "break the stand-off")

print("--- 3 main sector needs own line and enemy (20261124_000650 main right 0 vs 0)")
empty_r = sec([], [], "empty", 0)
m = G.main_sector(Tac(), board(centre=centre3, right=empty_r, forms={"cavalry": form(["A5"], ["centre"])}), "attack")
check("15 hammer_right role, right 0 against 0: main falls back to the sector with the most contact (centre)",
      m[0] == "centre" and "main from contact 3" in m[1], m)
fh = form(["A5"], ["right"])
fh["units"]["A5"]["target"] = "E2"
m = G.main_sector(Tac(), board(forms={"cavalry": fh}, right=sec(["A5"], ["E2"], "even", 0)), "attack")
check("16 no line 1 in the right, but the hammer's live target E2 is there: main right", m[0] == "right" and
      "hammer target E2" in m[1], m)
l1r = form(["A1", "A2"], ["right"])
m = G.main_sector(Tac(), board(forms={"line1": l1r}, right=sec(["A1", "A2", "A5"], ["E2"], "even", 2)), "attack")
check("17 own line 1 and an enemy in the right: main right from roles", m == ("right", "main from roles hammer_right"), m)
bp = board(left=empty_r, centre=sec(["A1"], ["E1"], "even", 0), right=sec(["A5"], ["E2", "E3"], "even", 0))
bp["sectors"]["right"]["enemy_power"] = 900
m = G.main_sector(Tac(roles={"A1": "line1"}, intent="press on the left"), bp, "attack")
check("18 intent left with an empty left, no contact anywhere: the most enemy power (right)", m[0] == "right" and
      "intent" in m[1], m)
none = board(left=empty_r, centre=sec(["A1"], [], "empty", 0), right=empty_r)
m = G.main_sector(Tac(), none, "attack")
check("19 no enemy in any sector: no main effort", m[0] is None, m)

print("--- switch off: old rules")
G.CMD2B_ON = False
off_so = G.army_goal(Tac(**SO), 100, board(centre=centre3))[0]
off_main = G.main_sector(Tac(), board(centre=centre3, right=empty_r), "attack")
fc["held"] = [["A5", "CH1"], ["A8", "CH1"]]
off_cav = C2["goal"](Tac(), board(forms={"cavalry": fc}))["formations"]["cavalry"]
G.CMD2B_ON = True
check("20 off: stand-off with contact is break the stand-off, main right from roles, held cavalry hammer right",
      off_so == "break the stand-off" and off_main == ("right", "main from roles hammer_right") and
      off_cav == "hammer right", (off_so, off_main, off_cav))

print("--- full Tactician.step: identical groups with CMD2b off and on")
import twai_tactics as T  # noqa: E402
h1 = T.H1_ON
T.H1_ON = False   # the CMD1 test stub stands in for tac.h1
G.CMD2B_ON = False
_, out_off, lg_off = C1["run"](True)
G.CMD2B_ON = True
t_on, out_on, lg_on = C1["run"](True)
T.H1_ON = h1
check("21 identical groups, abilities, roles, assignments and claims every tick with CMD2b off and on",
      out_off == out_on and bool(t_on.last_groups), [k for k in range(len(out_on)) if out_on[k] != out_off[k]])
check("22 on-run: goal written, no CMD error line", "goal" in t_on.board and
      any(l.startswith("CMD2: goal") for l in lg_on) and not any("error" in l for l in lg_on),
      [l for l in lg_on if "error" in l][:3])
check("23 default: the stand-off allows 1 own unit in contact", G.CMD2B_SO_CONTACT == 1, G.CMD2B_SO_CONTACT)
G.CMD2_ON, G.CMD2B_ON, CMD.CMD1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
