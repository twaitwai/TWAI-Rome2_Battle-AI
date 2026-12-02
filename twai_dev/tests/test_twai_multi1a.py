"""test_twai_multi1a.py - MULTI1a (twai_armycensus.py): army census log, arrivals per army key and side, wing or merge
class, end summary. Log only: orders with the switch on and off are identical.
Session 20261202_003728 battle 2: "army A1 grew from 12 to 26" at 41 s (garrison folded into A1); A2/E2 never seen.
Synthetic positions in metres. Start: python twai_dev\\tests\\test_twai_multi1a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import inspect
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import

S.ensure_hashseed()

import twai_armycensus as AC  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_tactics as T  # noqa: E402

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
HOP, GEN, HAS = "Gre_Hoplites", "Rom_General", "Rom_Hastati"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=90, general=False, visible=True):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) or role == "general" else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 270.0 if uid[0] == "A" else 90.0, "men": men, "routing": False, "moving": False,
            "visible": visible, "ammo": None, "general": general or uid in ("A1.1", "E1.1"), "width": 30.0,
            "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False,
            "alt": None, "ability": None}


def main_army(n=12):
    return [unit("A1.1", GEN, 340, 0, 40)] + [unit("A1.%d" % (i + 2), HOP, 270, -150 + 30 * i) for i in range(n - 1)]


def enemy(n=10):
    return [unit("E1.1", GEN, -510, 0, 40)] + [unit("E1.%d" % (i + 2), HAS, -450, -120 + 30 * i) for i in range(n - 1)]


def scene(tick, us, phase="battle"):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": phase}


# prebattle file in the temp game folder: AI defends with 12, the player attacks with 10
PB_DIR = S.GAME_DIR
with open(os.path.join(PB_DIR, "twai_prebattle.txt"), "w", encoding="utf-8") as f:
    f.write("attacker.faction=rom_rome\nattacker.units=10\ndefender.faction=rom_epirus\ndefender.units=12\n"
            "player_faction=rom_rome\n")


class Tac:
    """Minimal tactician for the census: log, is_general, battle role, game folder."""
    is_general = staticmethod(T.Tactician.is_general)

    def __init__(self, logs, ai="defender"):
        self.log = logs.append
        self.battle = {"kind": "field", "ai": ai}
        self.gabil = type("G", (), {"dir": PB_DIR})()


def m(logs, word="MULTI1"):
    return [x for x in logs if str(x).startswith(word)]


def run(frames):
    """frames: list of (tick, units, phase). Returns (tac, logs)."""
    logs = []
    t = Tac(logs)
    for tick, us, ph in frames:
        AC.update(t, scene(tick, us, ph))
    return t, logs


print("--- A. start line and A2 arrival")
base = main_army() + enemy()
a2 = [unit("A2.1", GEN, 600, 400, 40)] + [unit("A2.%d" % i, HOP, 620, 380 + 10 * i) for i in range(2, 9)]
fr = [(0, base, "deploy"), (1, base, "battle")] + [(k, base, "battle") for k in range(2, 23)]
fr += [(23, base + a2[:5], "battle"), (24, base + a2, "battle")] + [(k, base + a2, "battle") for k in range(25, 31)]
t, logs = run(fr)
st_l = m(logs, "MULTI1: start")
check("A1 one start line on the first battle tick with A1 12 and E1 10 and the prebattle counts",
      len(st_l) == 1 and "A1 12 (general A1.1" in st_l[0] and "prebattle defender.units=12" in st_l[0]
      and "E1 10" in st_l[0] and "prebattle attacker.units=10" in st_l[0], st_l)
check("A2 no line in the deployment (tick 0 gives no start line)", not any("t=0 s" in x for x in logs), logs)
ap = m(logs, "MULTI1: army A2 appeared")
check("A3 A2 arrival logged once (5 at t=23, 3 more at t=24: one event)", len(ap) == 1, ap)
check("A4 the line has t, count, centroid, general, main army and prebattle",
      ap and ap[0].startswith("MULTI1: army A2 appeared at t=23 s: 8 units around (")
      and "general A2.1 (%s)" % GEN in ap[0] and "main army A1 has 12 (prebattle defender.units=12)" in ap[0], ap)
check("A5 class 'wing candidate' (MULTI1_WING auto)", ap and ap[0].endswith("class wing candidate"), ap)
check("A6 no log for unchanged armies (A1, E1: no grew line)", not m(logs, "MULTI1: army A1")
      and not m(logs, "MULTI1: army E1"), logs)
check("A7 the centroid is the mean of the 8 new units",
      ap and "around (618, 426)" in ap[0], ap)

print("--- B. A1 growth (merge), class merge")
gar = [unit("A1.%d" % i, HAS, -100, 300 + i) for i in range(13, 27)]
fr = [(1, base, "battle")] + [(k, base, "battle") for k in range(2, 41)] + [(41, base + gar, "battle")]
fr += [(k, base + gar, "battle") for k in range(42, 47)]
t, logs = run(fr)
gr = m(logs, "MULTI1: army A1 grew")
check("B1 'army A1 grew from 12 to 26 at t=41 s (14 new units around (x, z), no general)' once",
      len(gr) == 1 and gr[0].startswith("MULTI1: army A1 grew from 12 to 26 at t=41 s (14 new units around (-100, ")
      and "no general" in gr[0], gr)
check("B2 growth class 'merge', with the prebattle count", gr and gr[0].endswith("class merge")
      and "prebattle defender.units=12" in gr[0], gr)
AC.MULTI1_WING = "merge"
_, logs_m = run([(1, base, "battle")] + [(k, base + a2, "battle") for k in range(5, 10)])
AC.MULTI1_WING = "auto"
check("B3 MULTI1_WING 'merge': A2 is a merge too", m(logs_m, "MULTI1: army A2")
      and m(logs_m, "MULTI1: army A2")[0].endswith("class merge"), logs_m)

print("--- C. player side")
e2 = [unit("E2.%d" % i, HAS, -300, 500 + 10 * i, visible=(i != 3)) for i in range(1, 5)]
t, logs = run([(1, base, "battle")] + [(k, base + e2, "battle") for k in range(10, 15)])
ep = m(logs, "MULTI1: army E2 appeared")
check("C1 E2 arrival logged once, class 'helper candidate', main army E1 10 with prebattle attacker.units=10",
      len(ep) == 1 and ep[0].endswith("class helper candidate")
      and "main army E1 has 10 (prebattle attacker.units=10)" in ep[0], ep)
check("C2 player-side centroid from visible units only, the hidden one counted",
      ep and "4 units around (-300, 523) (1 hidden)" in ep[0], ep)
check("C3 E2.1 is the general (id .1)", ep and "general E2.1" in ep[0], ep)

print("--- D. start with A2 already there, folded-in units, end summary")
t, logs = run([(0, main_army(14) + a2 + enemy(), "deploy"), (1, main_army(14) + a2 + enemy(), "battle")])
s0 = m(logs, "MULTI1: start")
check("D1 A2 present at the start: in the start line with its general and class, A1 above the prebattle count",
      s0 and "A2 8 (general A2.1" in s0[0] and "class wing candidate" in s0[0] and "2 above it: folded in?" in s0[0],
      s0)
fr = [(1, base, "battle")] + [(k, base, "battle") for k in range(2, 41)] + [(41, base + gar, "battle")]
t, logs = run(fr)   # the battle ends one tick after the arrival: summary flushes it
AC.summary(t)
su = m(logs, "MULTI1 summary")
check("D2 end summary: pending arrival flushed first, one summary line with armies and events",
      len(m(logs, "MULTI1: army A1 grew")) == 1 and len(su) == 1
      and su[0].startswith("MULTI1 summary t=41 s: armies A1 12->26, E1 10->10; 1 arrival events: A1 grew +14 at 41 s"),
      (su, logs))
check("D3 Commander.close calls the summary", "AC.summary(self.tac)" in inspect.getsource(G2.Commander.close))

print("--- E. switch off, no behaviour change")
AC.MULTI1A_ON = False
t, logs = run([(1, base, "battle"), (24, base + a2, "battle"), (30, base + a2, "battle")])
AC.summary(t)
AC.MULTI1A_ON = True
check("E1 switch off: no MULTI1 line, no state", not m(logs) and "_multi1a" not in t.__dict__, logs)


def tactician(logs):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "field", "ai": "defender", "battle_type": "land_normal"}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.plan = {"intent": "x", "posture": "defend", "anchor": [270.0, 0.0], "face": [-30.0, 0.0]}
    t.anchor, t.face, t.front_ref = (270.0, 0.0), (-30.0, 0.0), None
    t.roles = {u["id"]: ("general" if u["id"] == "A1.1" else "line1") for u in main_army()}
    t.notes, t.tick = {}, 10
    return t


def steps(on):
    AC.MULTI1A_ON = on
    logs, plans, after = [], [], []
    t = tactician(logs)
    try:
        for k in range(4):
            us = main_army() + enemy() + (a2 if k >= 2 else [])
            st = scene(10 + k, us)
            t.init_men = {u["id"]: u["men"] for u in us}
            plan, abil = t.step(st, {})
            after.append({k: v for k, v in st.items() if k != "vis1"})
            plans.append((copy.deepcopy(plan), abil, dict(t.roles)))
    finally:
        AC.MULTI1A_ON = True
    return plans, logs, after


p_on, l_on, after_on = steps(True)
p_off, l_off, after_off = steps(False)
check("E2 Tactician.step: plans, ability lines and roles identical with the switch on and off", p_on == p_off,
      (p_on, p_off))
check("E3 the state dict after Tactician.step is the same with the switch on and off (census reads only)",
      after_on == after_off)
check("E4 in Tactician.step the hook logs the start line (on) and nothing (off)",
      m(l_on, "MULTI1: start") and not m(l_off, "MULTI1"), (m(l_on), m(l_off)))
check("E5 no MULTI1 error line", not m(l_on, "MULTI1 error"), m(l_on, "MULTI1 error"))

print("RESULT %d checks, %d fails" % (N[0], len(fails)))
raise SystemExit(len(fails))
