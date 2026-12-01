"""test_twai_lf1c.py - LF1c (twai_linefront.py, switch LF1C_ON): no LF1 loop with the engage pair attack and no pull out
of a fight. Game test 20261123_151227 battle 1 (15:16:49 to 15:20:36): "LF1: A1.7 back level with the phalanx block" 34
times; A1.7 (225 men and 225 javelins unchanged, never in melee) had the pair attack "Pair A1.7" on E1.3; LF1 pulled it
back, released it by position when flush, the pair sent it forward again. Helpers of test_twai_lf1.py.
Start: python twai_dev/tests/test_twai_lf1c.py"""
import _twaipath  # noqa: F401,E402
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "test_twai_lf1.py"), encoding="utf-8").read()
_ns = {"__file__": os.path.join(_here, "test_twai_lf1.py"), "__name__": "lf1_helpers"}
exec(compile(_src.split('print("--- 1. battle 1')[0], "test_twai_lf1_helpers", "exec"), _ns)
H = type("H", (), _ns)
LF = H.LF

fails, n = [], [0]


def check(name, ok, info=""):
    n[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


PAIR = {"name": "Pair A1.7", "units": ["A1.7"], "task": "attack", "target": "E1.2", "on_target_lost": "nearest",
        "run": True}


def loop(on, ticks=8, step=4):
    """The session loop: the pair attack every tick; A1.7 8 m ahead after a tick with its pair attack, flush after a
    tick held back. One tick = `step` game seconds (the session ran at about 4 ticks per step)."""
    LF.LF1C_ON = on
    logs = []
    st = H.battle(10, a7=(84.0, 8.0))
    t = H.tactician(logs, H.ROLES, st)
    names = []
    for k in range(ticks):
        z = 8.0 if not names or names[-1] == "Pair A1.7" else -1.0
        st = H.battle(10 + step * k, a7=(84.0, z))
        gs = H.lf(t, st, H.groups(g7=dict(PAIR)))
        names.append(H.gof(gs)["A1.7"]["name"])
    LF.LF1C_ON = True
    return names, logs


print("--- 1. Session loop: pair attack against LF1")
names, logs = loop(True)
BACK = "Line 1 LF1 back A1.7"
check("1a switch on: back, released once as before, taken again within 20 s: held for the rest (8 ticks of 4 s)",
      names[:3] == [BACK, "Pair A1.7", BACK] and all(x == BACK for x in names[2:]), names)
check("1b two 'back level' lines, one 'level again', one LF1c loop line naming the 4 s",
      sum(l.startswith("LF1: A1.7 back level") for l in logs) == 2
      and sum("level with the phalanx block again" in l for l in logs) == 1
      and any(l.startswith("LF1c: A1.7 taken back again 4 s after its release: held until contact") for l in logs),
      logs)
names0, logs0 = loop(False)
check("1c switch off: the session loop (released when flush, pulled again)",
      "Pair A1.7" in names0 and sum(l.startswith("LF1: A1.7 back level") for l in logs0) >= 2
      and any("level with the phalanx block again" in l for l in logs0), (names0, logs0))
logs = []
st = H.battle(10, a7=(84.0, 8.0))
t = H.tactician(logs, H.ROLES, st)
H.lf(t, st, H.groups(g7=dict(PAIR)))
st = H.battle(11, a7=(84.0, -1.0))
gs = H.lf(t, st, H.groups(slot7=(85.0, -1.0)))
check("1d a held unit with a move group is released by its slot as before (LF1b unchanged)",
      H.gof(gs)["A1.7"]["name"] == "Line 1 right" and any("level with the phalanx block again" in l for l in logs),
      (H.gof(gs)["A1.7"]["name"], logs))

names2, logs2 = loop(True, ticks=4, step=25)
check("1e a take more than LF1C_LOOP_S after the release is no loop (released again as before)",
      names2 == [BACK, "Pair A1.7", BACK, "Pair A1.7"] and not any(l.startswith("LF1c") for l in logs2), names2)

print("--- 2. The fight starts: held units are free")
logs = []
st = H.battle(10, a7=(84.0, 8.0))
t = H.tactician(logs, H.ROLES, st)
for k, z in enumerate((8.0, -1.0, 8.0, -1.0)):   # back, released, back again (loop), held
    H.lf(t, H.battle(10 + 4 * k, a7=(84.0, z)), H.groups(g7=dict(PAIR)))
st = H.battle(30, a7=(84.0, -1.0), enemy=((0.0, 220.0), (0.0, 20.0)))   # E1.3 hits the pike A1.2 (20 m: contact)
gs = H.lf(t, st, H.groups(g7=dict(PAIR)))
check("2a block contact: the held attacker is free (its pair attack goes out), 'free again (contact)', loop memory "
      "cleared", H.gof(gs)["A1.7"]["name"] == "Pair A1.7" and any("A1.7 free again (contact)" in l for l in logs)
      and not t.__dict__["_lf1"].get("loop"), (H.gof(gs)["A1.7"]["name"], logs))

print("--- 3. Never out of a fight")
st = H.battle(10, a7=(84.0, 20.0), enemy=((0.0, 220.0), (84.0, 52.0)))   # E1.3 32 m before A1.7, its pair target
t = H.tactician([], H.ROLES, st)
g = dict(PAIR, target="E1.3")
check("3a fighting(): attack target 32 m away (within CONTACT x 1.4 = 35 m): in the fight",
      LF.fighting(t, st, st["by_id"]["A1.7"], g, t.foes(st)) is True)
check("3b fighting(): the same unit with a move group and no enemy within 25 m: not in the fight",
      LF.fighting(t, st, st["by_id"]["A1.7"], H.groups()[1], t.foes(st)) is False)
check("3c fighting(): an enemy within 25 m (NR1 touching): in the fight, whatever its group",
      LF.fighting(t, H.battle(10, a7=(84.0, 20.0), enemy=((84.0, 40.0),)), H.battle(10, a7=(84.0, 20.0))["by_id"][
          "A1.7"], H.groups()[1], [H.unit("E1.2", H.SPEAR, 84.0, 40.0)]) is True)
logs = []
gs = H.lf(t, st, H.groups(g7=g))
check("3d LF1 does not take A1.7 20 m ahead while its target is 32 m away (it strikes)",
      H.gof(gs)["A1.7"]["name"] == "Pair A1.7" and not any(l.startswith("LF1: A1.7 back") for l in logs),
      H.gof(gs)["A1.7"]["name"])
LF.LF1C_ON = False
t = H.tactician([], H.ROLES, st)
gs = H.lf(t, st, H.groups(g7=dict(g)))
check("3e switch off: it was taken back (the old rule)", H.gof(gs)["A1.7"]["name"] == "Line 1 LF1 back A1.7",
      H.gof(gs)["A1.7"]["name"])
LF.LF1C_ON = True
cands = LF.candidates(t, st, H.groups(g7=dict(g)), t.foes(st), set(H.BLOCK["phal"]))
check("3f candidates(): the striking A1.7 is no LF1 candidate", all(u["id"] != "A1.7" for u in cands),
      [u["id"] for u in cands])
st = H.battle(10, a7=(84.0, 20.0), enemy=((0.0, 220.0), (84.0, 120.0)))   # target 100 m away: no strike yet
t = H.tactician([], H.ROLES, st)
gs = H.lf(t, st, H.groups(g7=dict(PAIR, target="E1.3")))
check("3g a target 100 m away: A1.7 20 m ahead is taken back as before",
      H.gof(gs)["A1.7"]["name"] == "Line 1 LF1 back A1.7", H.gof(gs)["A1.7"]["name"])

print("--- 4. Robustness and switch")
try:
    ok = LF.fighting(t, {}, {"id": "A1.7", "x": 0.0, "z": 0.0}, {"task": "attack", "target": "E1.9"}, []) is False
except Exception as ex:  # noqa: BLE001
    ok = ex
check("4a fighting() with a missing target never raises", ok is True, ok)
check("4b switch on by default", LF.LF1C_ON is True and LF.LF1_ON is True)
src = open(LF.__file__, encoding="utf-8").read()
check("4c the module text names the session finding", "LF1c" in src and "34 times" in src)

print("%d checks, %d failed" % (n[0], len(fails)))
sys.exit(len(fails))
