"""test_twai_uf4.py - UF4: under missile fire the army attacks, it does not just reposition (twai_uf4.py, hooks in
twai_underfire.py): UF1 re-arm, ATR1 away cap, no leaving at the same speed. Synthetic situations (types from
twai_units.json; speeds, shooters and the power ratio are stubbed). Start: python test_twai_uf4.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_defwait as DW
import twai_tactics as T
import twai_uf4 as U4
import twai_underfire as UF

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PLAIN = "Aux_Ita_Socii_Extraordinarii"
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.2": (PLAIN, "inf"), "A1.3": (PLAIN, "inf"), "A1.4": (PLAIN, "inf"),
         "E1.1": (PLAIN, "inf"), "E1.2": ("3c_Aux_Armenian_Archers", "ranged")}
POS = {"A1.1": (0, -40), "A1.2": (-30, 0), "A1.3": (0, 0), "A1.4": (30, 0), "E1.1": (-30, 400), "E1.2": (0, 420)}
FIRE = ("A1.2", "A1.3")
RATIO, SHOOT, SPEED = [0.9], [True], {"own": 3.0, "his": 2.0}
UF.PO.ratio = lambda tac, st: RATIO[0]
DW.shooters = lambda tac, st: [e for e in tac.foes(st) if e["id"] == "E1.2"] if SHOOT[0] else []
DW._speed = lambda tac, u: SPEED["own" if u["side"] == "A" else "his"]


def scene(tick, fire=FIRE):
    us = []
    for uid, (x, z) in POS.items():
        typ, kind = TYPES[uid]
        us.append({"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
                   "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": False, "moving": False,
                   "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
                   "under_fire": uid in fire, "range": None, "idle": False, "ctl": True, "spear": False})
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, ratio=0.9, bounds=True):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 30.0), (0.0, 330.0)
    t.plan = {"intent": "Default plan: form a line, hold.", "posture": "defend"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1"}
    t.phase, t.phase_since, t.step_since = "hold", 0, 0
    t.battle = {"kind": "field", "ai": "attacker"}
    t.map_bounds = (-1000.0, -1000.0, 1000.0, 1000.0) if bounds else None
    RATIO[0], SHOOT[0], SPEED["own"], SPEED["his"] = ratio, True, 3.0, 2.0
    return t


def run(t, a, b, fire=FIRE):
    """Ticks a..b-1 under fire; returns the first tick where UF.attack fired, else None."""
    for k in range(a, b):
        if UF.attack(t, scene(k, fire)):
            return k
    return None


def back_to_defend(t):
    t.plan["posture"], t.phase = "defend", "hold"


def lines(L, key):
    return [x for x in L if key in x]


print("--- 1. facts")
check("switch on, constants 60 s", U4.UF4_ON is True and U4.UF4_REARM_S == 60 and U4.UF4_AWAY_MAX_S == 60)

print("--- 2. UF1 re-arm")
L = []
t = tactician(L)
k1 = run(t, 10, 40)
check("first fire: posture attack, phase advance (whole army: plan posture, no unit filter)",
      k1 is not None and t.posture() == "attack" and t.phase == "advance", (k1, t.posture(), t.phase))
back_to_defend(t)
check("no second fire within 60 s of the first", run(t, k1 + 1, k1 + 59) is None and t.posture() == "defend")
k2 = run(t, k1 + 59, k1 + 140)
check("defend again, trigger holds again: second fire after the re-arm and a fresh 15 s fire history",
      k2 is not None and t.posture() == "attack" and k2 - k1 >= 60 + 14, (k1, k2))
check("log: re-arm line and two UF1 fires", len(lines(L, "UF4: defend posture again")) == 1 and
      sum("UF1:" in x and "becomes attack" in x for x in L) == 2, L)
back_to_defend(t)
k3 = run(t, k2 + 1, k2 + 59)
check("again 60 s pause after the second fire", k3 is None)
L = []
t = tactician(L)
k1 = run(t, 10, 40)
t.plan["posture"] = "attack"
check("posture stays attack: no re-arm", run(t, k1 + 70, k1 + 140) is None and t.posture() == "attack" and not
      lines(L, "UF4:"))
L = []
t = tactician(L)
k1 = run(t, 10, 40)
back_to_defend(t)
U4.UF4_ON = False
check("switch off: once per battle as before", run(t, k1 + 70, k1 + 160) is None and not lines(L, "UF4:"))
U4.UF4_ON = True
L = []
ok = True
for flag, val in (("hopeless", True), ("withdrawn", {"A1.%d" % i for i in range(1, 41)})):
    t = tactician(L)
    k1 = run(t, 10, 40)
    back_to_defend(t)
    setattr(t, flag, val)
    ok = ok and run(t, k1 + 70, k1 + 130) is None
check("safety wins: no re-arm on a lost battle or an army withdraw", ok and not lines(L, "UF4:"), L[-2:])
L = []
t = tactician(L)
k1 = run(t, 10, 40)
back_to_defend(t)
t.withdrawn = {"A1.2"}
check("one withdrawn unit does not stop UF4 (fix 21.12.)", run(t, k1 + 70, k1 + 130) is not None, L[-2:])

print("--- 3. ATR1 away cap")
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
a0 = t.__dict__["_uf1"]["away"]
check("ratio 0.5: the army leaves his range (away state)", t._atr1_away is True and a0 is not None and
      t.posture() == "defend", (L[-2:]))
k = run(t, 40, 400)
check("away cap: attack 60 s after the away start", k == a0 + 60 and t.posture() == "attack" and t.phase == "advance",
      (a0, k))
check("log: UF4 away cap line, away state cleared", lines(L, "UF4: the army was away for 60 s") and
      t._atr1_away is False and t._uf1["away"] is None, L[-3:])
U4.UF4_ON = False
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
check("switch off: still away after 300 s (old behaviour)", run(t, 40, 340) is None and t._atr1_away is True)
U4.UF4_ON = True
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
a0 = t._uf1["away"]
RATIO[0] = 0.95
k = run(t, 40, 400)
check("ratio rising still ends the away state by ATR1 (old rule kept)", k is not None and k <= a0 + 31 and
      lines(L, "ATR1: power ratio"), (a0, k, L[-2:]))
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
t._dw1 = {"said": {"noway": 43}}
check("DW1 says no way left: attack at once", run(t, 40, 60) is not None and
      lines(L, "UF4: DW1 has no way left"), L[-2:])
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
t.map_bounds = None
k = run(t, 40, 45)
check("keep away cannot run (no map edge): attack at once", k == 40 and lines(L, "UF4: the keep away cannot run"), L[-2:])
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
SHOOT[0] = False
k = run(t, 40, 45)
check("no shooter of his left while away: attack at once", k == 40 and lines(L, "UF4: no shooter of his is left"), L[-2:])
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
SPEED["his"] = 3.5
k = run(t, 40, 45)
check("his shooters become faster while away: attack at once", k == 40 and lines(L, "UF4: his shooters are as fast"),
      L[-2:])
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
t.hopeless = True
check("safety wins: no UF4 attack on a lost battle", run(t, 40, 200) is None and t._atr1_away is True)
L = []
t = tactician(L, ratio=0.5)
run(t, 10, 40)
a0 = t._uf1["away"]
UF._away_end(t, t._uf1, "test")
check("away end clears the UF4 away clock", t._uf4["away0"] is None)

print("--- 4. no leaving at the same speed")
for own, his, what, leaves in ((3.0, 3.0, "equal speed", False), (2.0, 4.0, "faster shooters", False),
                               (3.0, 2.0, "slower shooters", True), (0.0, 4.0, "unknown own speed", True)):
    L = []
    t = tactician(L, ratio=0.5)
    SPEED["own"], SPEED["his"] = own, his
    run(t, 10, 40)
    check("%s: %s" % (what, "the army leaves" if leaves else "the army attacks instead"),
          (t._atr1_away is True and t.posture() == "defend") if leaves else
          (t.posture() == "attack" and not getattr(t, "_atr1_away", False) and lines(L, "his shooters are as fast")), L[-2:])
U4.UF4_ON = False
L = []
t = tactician(L, ratio=0.5)
SPEED["own"], SPEED["his"] = 3.0, 3.0
run(t, 10, 40)
check("switch off: leaves at equal speed (old behaviour)", t._atr1_away is True)
U4.UF4_ON = True

print("%d checks failed" % len(fails) if fails else "all checks passed")
raise SystemExit(len(fails))
