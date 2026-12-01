"""test_twai_nr1.py - NR1: a unit in melee never leaves it unless relieved or much faster (twai_noretreat.py).
Session 20261112_190916 (siege of Brundisium, TWAI defends): the rearguard A1.3 (hoplites, 131 men) was sent to the
next line at t=773 while E1.4 was on it and routed; A1.6 the same at t=838 against E1.6.
Scenes: testdata/nr1_state_t773.txt and nr1_state_t838.txt (own positions from twai_trace_log.txt at t=773 / t=838,
enemy positions from twai_plans_log.txt plans 5 and 6 (ticks 654 and 927), E1.4 at (-92, 96) and E1.6 at (-50, 86)
from the investigation; E1.4's men estimated between 57 (tick 654) and 17 (end), E1.1 put back at the gate).
Speeds from twai_units.json: hoplites 2.5, archers 4.0, Campanian cavalry 7.0, Principes 2.8, Hastati 3.2.
Start: python test_twai_nr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import types

import twai_exec as X
import twai_general2 as G2
import twai_noretreat as NR
NR.NR_PHALANX_HOLD = False   # NR1d has its own checks (test_twai_nr1b.py D)
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TEXT = {}
for k in (773, 838):
    with open(os.path.join(TD, "nr1_state_t%d.txt" % k), "r", encoding="utf-8") as f:
        TEXT[k] = f.read()
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def scene(k=773):
    return X.parse_state(TEXT[k])


def put(st, uid, **kw):
    st["by_id"][uid].update(kw)


def tactician(logs):
    return T.Tactician(DB, log=logs.append)


def melee(t, st, uid, losses=True):
    """Melee evidence for uid at st's tick: 5 men lost in the last 12 s (losses=False: the same men, no losses)."""
    u, now = st["by_id"][uid], st["tick"]
    t.hist[uid] = [(now - 12, u["men"] + (5 if losses else 0)), (now, u["men"])]


def gate(t, st, orders, ex=None):
    return NR.gate(t, ex or X.Executor(), st, orders)


BACK = ("move", -41.0, 78.0, "run", None, None)          # the fall back order of t=773 (to the passage at (-41, 78))

# T1: t=773, rearguard A1.3 released and sent to (-41, 78) while E1.4 is on it
logs = []
t, st, ex = tactician(logs), scene(), X.Executor()
melee(t, st, "A1.3")
o = gate(t, st, {"A1.3": BACK, "A1.6": ("halt",)}, ex)
check("T1 A1.3 in melee with E1.4: the march back becomes an attack", o["A1.3"] == ("attack", "E1.4", "melee"), o)
check("T1 log line once: no relief, 2.5 vs 2.8 m/s",
      logs.count("NR1: A1.3 stays in melee with E1.4 (no relief; 2.5 vs 2.8 m/s)") == 1, logs)
gate(t, st, {"A1.3": BACK}, ex)
check("T1 second tick: no second log line, status and note set",
      len([l for l in logs if l.startswith("NR1:")]) == 1 and "E1.4" in ex.status.get("A1.3", "")
      and t.notes.get("A1.3", "").startswith("NR1:"), (logs, ex.status, t.notes))

# T2: t=838, A1.6 (choke, 150 -> 139 men) against E1.6 (13.6 m), sent to (86, 45)
t, st = tactician([]), scene(838)
melee(t, st, "A1.6")
o = gate(t, st, {"A1.6": ("move", 86.0, 45.0, "run", None, None)})
check("T2 A1.6 losing men in contact with E1.6: the move is gated", o["A1.6"] == ("attack", "E1.6", "melee"), o)
t, st = tactician([]), scene(838)
put(st, "E1.6", x=-58.0, z=88.0)                         # idle enemy 20 m away
melee(t, st, "A1.6", losses=False)
o = gate(t, st, {"A1.6": ("move", 86.0, 45.0, "run", None, None)})
check("T2 standing unit, idle enemy at 20 m, no losses: no gate", o["A1.6"][0] == "move", o)
put(st, "E1.6", x=-44.0, z=82.0)                         # 6 m: close contact
o = gate(t, st, {"A1.6": ("move", 86.0, 45.0, "run", None, None)})
check("T2 no losses but the enemy within 8 m (close contact): gated", o["A1.6"][0] == "attack", o)

# T3: A1.9 (120 men, not routing) within 20 m of E1.4 for 3 s relieves A1.3
logs = []
t, st = tactician(logs), scene()
put(st, "A1.9", x=-98.0, z=112.0, men=120, routing=False, alt=2.3,
    type="GAR_Gre_Citizen_Militia")                     # slow (2.5), else Armed Citizens (4.0) may leave by speed
for tick in (770, 771):
    st["tick"] = tick
    melee(t, st, "A1.3")
    o = gate(t, st, {"A1.3": BACK})
check("T3 reliever only 1 s in contact: still gated", o["A1.3"][0] == "attack", o)
st["tick"] = 773
melee(t, st, "A1.3")
o = gate(t, st, {"A1.3": BACK})
check("T3 reliever 3 s in contact: the move is allowed", o["A1.3"] == BACK and any("relieved by A1.9" in l for l in logs),
      (o, logs))
melee(t, st, "A1.9")
o = gate(t, st, {"A1.3": BACK, "A1.9": ("move", 50.0, 20.0, "run", None, None)})
check("T3 a reliever that leaves itself relieves nobody (both stay)",
      o["A1.3"][0] == "attack" and o["A1.9"] == ("attack", "E1.4", "melee"), o)

# T4: cavalry may always ride off (role), also the exec cycle against equally fast cavalry
t, st = tactician([]), scene()
put(st, "E1.5", x=70.0, z=60.0, alt=2.2)
melee(t, st, "A1.2")
o = gate(t, st, {"A1.2": ("move", 150.0, 90.0, "run", None, None)})
check("T4 cavalry (missile_cav) in contact with Principes: the move stays", o["A1.2"][0] == "move", o)
put(st, "E1.5", type="AOR_9_Campanian_Cav", kind="cav")   # enemy cavalry 7.0 = own 7.0
o = gate(t, st, {"A1.2": ("move", 40.0, 30.0, "run", None, None)})
check("T4 cavalry cycle run-up against equally fast cavalry: not gated", o["A1.2"][0] == "move", o)

# T5: missile foot by role; the 1.4 x speed rule for the rest (Armed Citizens 4.0, melee_inf)
t, st = tactician([]), scene()
put(st, "E1.8", x=-15.0, z=66.0, alt=2.4)
melee(t, st, "A1.12")
o = gate(t, st, {"A1.12": ("move", 100.0, 40.0, "run", None, None)})
check("T5 archers (missile_inf) 4.0 vs Hastati 3.2: released by role", o["A1.12"][0] == "move", o)
t, st = tactician([]), scene()
put(st, "A1.7", x=-150.0, z=150.0, alt=2.2)
put(st, "E1.5", x=-145.0, z=154.0)
melee(t, st, "A1.7")
o = gate(t, st, {"A1.7": ("move", -41.0, 78.0, "run", None, None)})
put(st, "E1.5", x=-200.0)
put(st, "E1.8", x=-145.0, z=154.0)
o2 = gate(t, st, {"A1.7": ("move", -41.0, 78.0, "run", None, None)})
check("T5 melee foot 4.0: from Principes 2.8 (x1.43) allowed, from Hastati 3.2 (x1.25) gated",
      o["A1.7"][0] == "move" and o2["A1.7"] == ("attack", "E1.8", "melee"), (o, o2))

# T6: withdraw / rout tuples, withdrawn units and the hopeless battle are never touched
t, st = tactician([]), scene()
melee(t, st, "A1.3")
melee(t, st, "A1.6")
put(st, "A1.6", x=-88.0, z=100.0)                       # A1.6 into the same melee
o = gate(t, st, {"A1.3": ("withdraw",), "A1.6": ("rout",)})
check("T6 withdraw and rout untouched", o == {"A1.3": ("withdraw",), "A1.6": ("rout",)}, o)
t.withdrawn.add("A1.3")
o = gate(t, st, {"A1.3": BACK})
t.withdrawn.clear()
t.hopeless = True
o2 = gate(t, st, {"A1.3": BACK})
check("T6 unit in tac.withdrawn and the hopeless battle: untouched", o["A1.3"] == BACK and o2["A1.3"] == BACK, (o, o2))

# T7: no contact: routing enemy, enemy on the wall above, enemy 30 m away in another street
for name, kw in (("routing enemy", {"routing": True}), ("wall above (17.1 m vs 2.3 m)", {"alt": 17.1}),
                 ("30 m away", {"x": -84.0, "z": 118.0})):
    t, st = tactician([]), scene()
    put(st, "E1.4", **kw)
    melee(t, st, "A1.3")
    o = gate(t, st, {"A1.3": BACK})
    check("T7 %s: no gate" % name, o["A1.3"] == BACK, o)

# T8: zone order away and an attack on a far target are leaving orders; a short step is not
t, st = tactician([]), scene()
melee(t, st, "A1.3")
o = gate(t, st, {"A1.3": ("zone", -41.0, 78.0, "run")})
o2 = gate(t, st, {"A1.3": ("attack", "E1.14", "melee")})
check("T8 zone order to (-41, 78) and attack on E1.14 (30 m, on the wall): both gated",
      o["A1.3"] == ("attack", "E1.4", "melee") and o2["A1.3"] == ("attack", "E1.4", "melee"), (o, o2))
o = gate(t, st, {"A1.3": ("move", -80.0, 92.0, "run", 300.0, None)})
check("T8 a short step (6 m, slot correction) is not leaving", o["A1.3"][0] == "move", o)

# T9: the gated attack lands in ex.last, so disengage repeats nothing
t, st, ex = tactician([]), scene(), X.Executor()
melee(t, st, "A1.3")
ex.last["A1.3"] = BACK
ex.sent["A1.3"] = 760
com = types.SimpleNamespace(ex=ex, tac=t, log=lambda s: None, _dis_t={}, _dis_n={}, _dis_prev={"A1.3": (-84.0, 88.0)})
before = G2.Commander.disengage(com, st, [])
o = gate(t, st, {"A1.3": BACK}, ex)
lines = ex.order_lines(st, o)
com._dis_prev, com._dis_t = {"A1.3": (-84.0, 88.0)}, {}
after = G2.Commander.disengage(com, st, [])
check("T9 control: without the gate disengage repeats the march", any(l.startswith("o=A1.3,") for l in before), before)
check("T9 with the gate: attack line sent, ex.last = attack, no disengage repeat",
      lines == ["o=A1.3,attack,E1.4,melee"] and ex.last["A1.3"][0] == "attack" and not after, (lines, ex.last, after))

# T10: switch off = unchanged; hook and prompt texts
t, st = tactician([]), scene()
melee(t, st, "A1.3")
orders = {"A1.3": BACK}
try:
    T.NORETREAT_ON = False
    off = gate(t, st, orders)
    p_off = NR.adapt_prompt("X\n")
finally:
    T.NORETREAT_ON = True
check("T10 switch off: orders unchanged, no prompt note", off is orders and off["A1.3"] == BACK and p_off == "X\n",
      (off, p_off))
with open(os.path.join(MOD_CODE, "twai_general2.py"), "r", encoding="utf-8") as f:
    src = f.read()
check("T10 hook in Commander.tick behind the switch, prompt note on",
      "if T.NORETREAT_ON:" in src and "orders = NR.gate(self.tac, self.ex, st, orders)" in src
      and NR.PROMPT_NOTE.strip() in NR.adapt_prompt("X\n") and NR.adapt_prompt(NR.adapt_prompt("X\n")).count("MELEE:") == 1,
      src.count("NR.gate"))
with open(os.path.join(MOD_CODE, "strategy_siege_def.md"), "r", encoding="utf-8") as f:
    md = f.read()
check("T10 strategy_siege_def.md: no step back in melee unless relieved or much faster",
      "never steps back unless it is relieved" in md and "and step back;" not in md)

print("%d checks, %d FAIL" % (N[0], len(fails)))
print("RESULT nr1: " + ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
