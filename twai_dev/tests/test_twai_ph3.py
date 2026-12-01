"""Package test PH3 (phalanx latch near his foot) and PH4 (phalanx state from the bridge), twai_phaltruth.py.
Owner rules 23.11.: the phalanx stays on when running or charging; the battle defender's phalanx units start ON,
the attacker's OFF; on in time before the melee; off when the unit pulls out of a melee.
Scene: testdata/ph1_state_t667.txt (A1.6 GAR_Gre_Citizen_Militia, enemy foot Rom_Triarii, rider Rom_General).
Run: python twai_dev\\tests\\test_twai_ph3.py
"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy
import os

import twai_exec as X
import twai_phalanx as PH
import twai_linekeep as LK
import twai_tactics as T
import twai_phaltruth as PHT

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
with open(os.path.join(TD, "ph1_state_t667.txt"), "r", encoding="utf-8") as f:
    TEXT = f.read()
KEY = "dylans_test_2"
PK = (KEY,)
PHT.PH3_ON = True
PHT.PH4_ON = True
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def scene(tick, own_sa=True):
    st = X.parse_state(TEXT)
    st["tick"] = tick
    if own_sa:
        st["caps"] = set(st["caps"]) | {"own_sa"}
    return st


def tactician(logs, kind="field", ai="defender"):
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": kind, "ai": ai}
    return t


def foe(st, eid, u, dist):
    """A copy of enemy eid placed dist m in front of u (along the tactician's forward axis)."""
    e = copy.deepcopy(st["by_id"][eid])
    fwd = LK.axes(None)[0]
    e["x"], e["z"] = u["x"] + fwd[0] * dist, u["z"] + fwd[1] * dist
    return e


def adj(t, st, uid, foes, g=None, wish=None, why="no wish"):
    return PHT.adjust(t, PH.state(t), st["by_id"][uid], g or {"task": "hold"}, foes, st, wish, why)


# 1. start belief: defender ON, attacker OFF (owner 23.11.)
logs = []
t = tactician(logs, ai="defender")
check("1a field defender starts on", PHT.start(t)[0] == "on", PHT.start(t))
t2 = tactician([], ai="attacker")
check("1b attacker starts off", PHT.start(t2) == ("off", "battle attacker (PH4)"), PHT.start(t2))

# 2. PH4 reading from bridge field 20
st = scene(700)
u = st["by_id"]["A1.6"]
u["sa_read"], u["ability"] = True, KEY
check("2a own unit shows the key: reading on", PHT.reading(t, u, PK, st) == "on")
t3 = tactician([])
u2 = dict(u, ability="-")
check("2b empty value before the key was proven: no reading", PHT.reading(t3, u2, PK, st) is None)
check("2c empty value after the key was proven: reading off", PHT.reading(t, u2, PK, st) == "off")
st_old = scene(700, own_sa=False)
check("2d old pack (no cap own_sa): fallback, no reading", PHT.reading(t, st_old["by_id"]["A1.6"], PK, st_old) is None)
u3 = dict(u, sa_read=False)
check("2e field not read (nil): no reading", PHT.reading(t, u3, PK, st) is None)

# 3. truth: the belief follows the bridge
logs = []
t = tactician(logs)
S = PH.state(t)
PH._set(t, S, "A1.6", "off", None, None)
r = PHT.truth(t, S, u, PK, st)
check("3a bridge on corrects belief off", r == "on" and S.belief.get("A1.6") == "on", (r, S.belief))
check("3b log PH4 belief corrected", any("PH4: A1.6 belief corrected to on (bridge)" in x for x in logs), logs[-3:])
logs = []
t = tactician(logs)
S = PH.state(t)
PH._set(t, S, "A1.6", "off", None, None)
r = PHT.truth(t, S, st_old["by_id"]["A1.6"], PK, st_old)
check("3c old pack: truth gives None, belief kept", r is None and S.belief.get("A1.6") == "off", (r, S.belief))

# 4. PH3 latch near his foot, no flicker
logs = []
t = tactician(logs)
S = PH.state(t)
PH._set(t, S, "A1.6", "on", None, None)
seq = []
for k, dist in zip(range(800, 812), (140, 155, 148, 160, 145, 170, 150, 190, 140, 165, 149, 180)):
    s = scene(k)
    seq.append(adj(t, s, "A1.6", [foe(s, "E1.2", s["by_id"]["A1.6"], dist)])[0])
check("4a latched on with his foot at 140 m", any("PH3: A1.6 latched on" in x for x in logs), logs[-3:])
check("4b hovering 140 to 190 m: on every tick, no flicker", seq == ["on"] * len(seq), seq)
check("4c no release while hovering", not any("latch released" in x for x in logs))
far = []
for k in range(812, 826):
    s = scene(k)
    far.append(adj(t, s, "A1.6", [foe(s, "E1.2", s["by_id"]["A1.6"], 260)])[0])
check("4d released after his foot is beyond 200 m for 10 s", far[0] == "on" and far[-1] is None, far)
check("4e release logged", any("latch released (his foot beyond 200 m" in x for x in logs), logs[-2:])

# 5. an enemy rider (general) alone does not latch nor count for the 150 m rule
logs = []
t = tactician(logs)
S = PH.state(t)
PH._set(t, S, "A1.6", "on", None, None)
s = scene(830)
gen = foe(s, "E1.1", s["by_id"]["A1.6"], 100)
w = adj(t, s, "A1.6", [gen])[0]
check("5a hovering enemy general alone: no latch", w is None and not any("latched" in x for x in logs), (w, logs))
check("5b wish_foes drops the rider", PHT.wish_foes(t, [gen], s) == [], PHT.wish_foes(t, [gen], s))

# 6. running or charging: stays on (latch holds on a run move, attack order switches on before the melee)
logs = []
t = tactician(logs)
S = PH.state(t)
PH._set(t, S, "A1.6", "on", None, None)
s = scene(840)
uu = s["by_id"]["A1.6"]
f = foe(s, "E1.2", uu, 120)
adj(t, s, "A1.6", [f])
s = scene(841)
g_run = {"task": "move", "to": [uu["x"] + LK.axes(None)[0][0] * 30, uu["z"] + LK.axes(None)[0][1] * 30], "run": True}
check("6a running toward his foot: stays on", adj(t, s, "A1.6", [foe(s, "E1.2", s["by_id"]["A1.6"], 120)], g_run)[0] == "on")
t = tactician([])
PH._set(t, PH.state(t), "A1.6", "off", None, None)
s = scene(850)
tgt = foe(s, "E1.2", s["by_id"]["A1.6"], 180)
s["by_id"]["E1.2"] = tgt
w, why = adj(t, s, "A1.6", [tgt], {"task": "attack", "target": "E1.2", "run": True})
check("6b charge order within 200 m: on before the melee", w == "on" and "on before the melee" in why, (w, why))

# 7. pull-out of a melee switches off
logs = []
t = tactician(logs)
PH._set(t, PH.state(t), "A1.6", "on", None, None)
s = scene(860)
w, why = adj(t, s, "A1.6", [foe(s, "E1.2", s["by_id"]["A1.6"], 10)], {"task": "withdraw", "name": "W"}, "on", "x")
check("7a withdraw from contact: off, reason pulls out", w == "off" and why.startswith(PHT.PULL), (w, why))
check("7b pull-out may undo a toggle at once (hard)", PHT.hard(why))

# 8. switches off = old behaviour
PHT.PH3_ON = PHT.PH4_ON = False
try:
    t = tactician([])
    PH._set(t, PH.state(t), "A1.6", "on", None, None)
    s = scene(870)
    f = foe(s, "E1.2", s["by_id"]["A1.6"], 120)
    check("8a adjust passes the wish through", adj(t, s, "A1.6", [f], wish=None, why="w") == (None, "w"))
    check("8b no bridge reading", PHT.reading(t, u, PK, st) is None)
    check("8c wish_foes unchanged, hard False", PHT.wish_foes(t, [gen], s) == [gen] and not PHT.hard("pulls out (x)"))
finally:
    PHT.PH3_ON = PHT.PH4_ON = True

print("%d checks, %d failed" % (24, len(fails)))
raise SystemExit(len(fails))
