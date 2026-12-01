"""test_twai_nr1b.py - NR1b: one reliever per enemy, and no march away from a free enemy closing in (twai_noretreat.py).
Session 20261113_012904, battle 2 (Brundisium, TWAI defends; the walls were lost at 01:43:46):
- t=793 (01:43:50) "NR1: A1.3 leaves the melee with E1.5, E1.12, E1.13 (relieved by A1.5)": one unit for three enemies;
  A1.3 turned its back (PH1 "flanked"), disengage repeated the march, it routed at t=807 with 117 of 126 men.
- t=878 (01:45:12) A1.5 had won the gate fight (E1.5 and E1.13 routing, E1.12 gone), the pending fall back march to the
  passage at (-41, 78) went out at once; E1.7 / E1.9 from the wall caught it 13 m short of the passage (NR1 "stays in
  melee with E1.9" at 01:45:39), it turned (PH1 "frontal melee" 01:45:45) and broke at 01:46:11 (107 of 150 men).
Scenes: testdata/nr1b_state_t793.txt and nr1b_state_t878.txt (own units from twai_trace_log.txt at the tick, unit keys
from the final twai_state.txt, enemies from twai_plans_log.txt plans 8 and 9 (ticks 807 and 815)). E1.7 (-104, 60) and
E1.9 (-128, 52) at t=878 are ASSUMED (no log has enemy positions between ticks 815 and 1055): on their way from the wall
to where E1.9 met A1.5 at t=903 (about (-70, 90), 68 m from A1.13 and within 25 m of A1.5).
Speeds from twai_units.json: militia pikes 2.5, citizens 4.0, Principes 2.8, Hastati and levies 3.2.
Start: python test_twai_nr1b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_exec as X
import twai_noretreat as NR
NR.NR_PHALANX_HOLD = False   # NR1d has its own checks (test_twai_nr1b.py D)
import twai_phalanx as PH
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.join(HERE, "testdata")
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
TEXT = {}
for k in (793, 878):
    with open(os.path.join(TD, "nr1b_state_t%d.txt" % k), "r", encoding="utf-8") as f:
        TEXT[k] = f.read()
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def scene(k):
    return X.parse_state(TEXT[k])


def put(st, uid, **kw):
    st["by_id"][uid].update(kw)


def tactician(logs):
    return T.Tactician(DB, log=logs.append)


def melee(t, st, uid):
    """Melee evidence for uid at st's tick: 5 men lost in the last 12 s."""
    u, now = st["by_id"][uid], st["tick"]
    t.hist[uid] = [(now - 12, u["men"] + 5), (now, u["men"])]


def two_ticks(t, st, orders, first=790):
    """Gate at `first` and at st's tick (the contact clock of the relievers runs 3 s)."""
    now = st["tick"]
    st["tick"] = first
    NR.gate(t, X.Executor(), st, orders)
    st["tick"] = now
    return NR.gate(t, X.Executor(), st, orders)


def walk(t, uid, a, b, now):
    """Position history of enemy uid: at a NR_CLOSING_S s ago, at b now."""
    t.poshist[uid] = [(now - NR.NR_CLOSING_S, a[0], a[1]), (now, b[0], b[1])]


BACK = ("move", -41.0, 78.0, "run", None, None)          # the fall back order (passage at (-41, 78), line 1)
STAY = ("attack", "E1.5", "melee")                       # A1.5's rearguard / directive order at t=793

# R: relief needs one reliever per enemy (t=793)
logs = []
t, st = tactician(logs), scene(793)
melee(t, st, "A1.3")
NR.NR_ONE_EACH = False
try:
    o = two_ticks(t, st, {"A1.3": BACK, "A1.5": STAY, "A1.9": BACK})
finally:
    NR.NR_ONE_EACH = True
check("R1 session replay (one reliever may cover all): A1.3 leaves with E1.5, E1.12, E1.13, relieved by A1.5",
      o["A1.3"] == BACK and "NR1: A1.3 leaves the melee with E1.5, E1.12, E1.13 (relieved by A1.5)" in logs, (o, logs))
logs = []
t, st = tactician(logs), scene(793)
melee(t, st, "A1.3")
o = two_ticks(t, st, {"A1.3": BACK, "A1.5": STAY, "A1.9": BACK})
check("R2 NR1b: A1.5 alone cannot take three enemies: A1.3 stays and attacks E1.13 (most men)",
      o["A1.3"] == ("attack", "E1.13", "melee") and not any("leaves" in l for l in logs)
      and "NR1: A1.3 stays in melee with E1.13 (no relief; 2.5 vs 3.2 m/s)" in logs, (o, logs))
logs = []
t, st = tactician(logs), scene(793)
put(st, "A1.6", x=-104.0, z=108.0, alt=2.3, routing=False)       # a third unit on E1.12 (82 men >= 50 % of 121)
melee(t, st, "A1.3")
o = two_ticks(t, st, {"A1.3": BACK, "A1.5": STAY, "A1.9": STAY, "A1.6": ("attack", "E1.12", "melee")})
check("R3 three distinct relievers (A1.5, A1.9, A1.6) for three enemies: the march goes",
      o["A1.3"] == BACK and any("relieved by A1.5, A1.6, A1.9" in l for l in logs), (o, logs))
t, st = tactician([]), scene(793)
put(st, "E1.12", routing=True)
put(st, "E1.13", routing=True)
for now in (790, 793):
    st["tick"] = now
    NR.track(NR._mem(t), [st["by_id"][u] for u in ("A1.3", "A1.5", "A1.9")], [st["by_id"]["E1.5"]], now)
rel = NR.relievers(NR._mem(t), [st["by_id"][u] for u in ("A1.3", "A1.5", "A1.9")], st["by_id"]["A1.3"],
                   [st["by_id"]["E1.5"]], 793, {}, [st["by_id"]["E1.5"]], set())
check("R4 one enemy, two candidates: both returned (H4 finds its reliever among them)", rel == ["A1.5", "A1.9"], rel)
logs = []
t, st = tactician(logs), scene(793)
put(st, "E1.13", routing=True)
put(st, "A1.9", x=-92.0, z=76.0)                          # only E1.5 in contact with A1.9 (E1.12 27 m away)
melee(t, st, "A1.9")
o = two_ticks(t, st, {"A1.9": BACK, "A1.5": STAY, "A1.3": BACK})
check("R5 one enemy (E1.5), one reliever (A1.5): unchanged, A1.9 may go",
      o["A1.9"] == BACK and "NR1: A1.9 leaves the melee with E1.5 (relieved by A1.5)" in logs, (o, logs))
logs = []
t, st = tactician(logs), scene(793)
melee(t, st, "A1.9")
o = two_ticks(t, st, {"A1.9": BACK, "A1.5": STAY, "A1.3": BACK})
check("R6 A1.9 with E1.5 and E1.13, only A1.5 relieves: A1.9 stays (attacks E1.13)",
      o["A1.9"] == ("attack", "E1.13", "melee"), (o, logs))

# C: chase guard (t=878): A1.5 out of melee, fall back march, E1.7 closing from the side / behind
CL = ((-110.0, 54.0), (-104.0, 60.0))                       # E1.7: 8 m nearer to A1.5 in the last 5 s


NR30 = NR.NR_CHASE_M
NR.NR_CHASE_M = 60.0                                        # C: NR1b geometry (E1.7 at 36 m); NR1c (30 m) in N


def chase(kw=None, order=BACK, unit="A1.5", hist=True, logs=None, t=None, st=None, ex=None):
    t = t or tactician(logs if logs is not None else [])
    st = st or scene(878)
    for uid, v in (kw or {}).items():
        put(st, uid, **v)
    if hist:
        e = st["by_id"]["E1.7"]
        walk(t, "E1.7", (CL[0][0] + e["x"] - CL[1][0], CL[0][1] + e["z"] - CL[1][1]), (e["x"], e["z"]), st["tick"])
    return NR.gate(t, ex or X.Executor(), st, {unit: order}), t, st


try:
    NR.NR_CHASE_M = 0.0
    o, _, _ = chase()
finally:
    NR.NR_CHASE_M = 60.0
check("C1 session replay (guard off): no enemy in contact, the fall back march passes NR1", o["A1.5"] == BACK, o)
logs = []
ex = X.Executor()
o, t, st = chase(logs=logs, ex=ex)
h = o["A1.5"]
check("C2 E1.7 closes in 36 m beside the march: A1.5 holds where it stands, facing E1.7 (bearing 203)",
      h[:3] == ("halt", -90.0, 93.0) and abs(h[3] - 203.0) < 1.0 and h[4] is None, h)
check("C3 log once, status and note set",
      logs == ["NR1c: A1.5 does not march away, E1.7 closes in 36 m beside it (faster): holds and faces it, no attack"]
      and ex.status.get("A1.5") == "faces E1.7 (NR1c)" and t.notes.get("A1.5", "").startswith("NR1c: faces E1.7"),
      (logs, ex.status, t.notes))
lines = ex.order_lines(st, o)
o2 = NR.gate(t, ex, st, {"A1.5": BACK})
check("C4 order line: march to the own spot with the facing; second tick: same hold, no new line, no new log",
      lines == ["o=A1.5,move,-90.0,93.0,walk,203"] and o2["A1.5"] == h and ex.order_lines(st, o2) == [] and len(logs) == 1,
      (lines, o2, logs))
o, _, _ = chase(hist=False)
check("C5 E1.7 standing (no closing reading): the march goes", o["A1.5"] == BACK, o)
logs = []
o, t, st = chase(logs=logs)
st["tick"] += 6
t.poshist["E1.7"] = [(st["tick"] - 5, -104.0, 60.0), (st["tick"], -104.0, 60.0)]   # E1.7 stops
held = NR.gate(t, X.Executor(), st, {"A1.5": BACK})["A1.5"][0]
st["tick"] += 5
t.poshist["E1.7"] = [(st["tick"] - 5, -104.0, 60.0), (st["tick"], -104.0, 60.0)]
free = NR.gate(t, X.Executor(), st, {"A1.5": BACK})["A1.5"]
check("C6 E1.7 stops: the hold lasts 10 s after the last closing reading, then the march goes",
      held == "halt" and free == BACK, (held, free))
o, _, _ = chase({"E1.7": {"x": -62.0, "z": 92.0}})
check("C7 enemy ahead of the march (passage side): the march faces it, it goes", o["A1.5"] == BACK, o)
o, _, _ = chase({"E1.7": {"x": -135.0, "z": 50.0}})
check("C8 enemy 62 m away: outside NR_CHASE_M, the march goes", o["A1.5"] == BACK, o)
o, _, _ = chase({"A1.9": {"x": -110.0, "z": 70.0, "routing": False, "men": 90, "alt": 2.3}})
check("C9 E1.7 pinned by another own unit (A1.9 within 25 m of it): the march goes", o["A1.5"] == BACK, o)
o, _, _ = chase({"E1.7": {"routing": True}})
check("C10 E1.7 routing: the march goes", o["A1.5"] == BACK, o)
o, _, _ = chase({"E1.7": {"type": "GAR_Gre_Local_Archers"}})
check("C11 enemy missile foot closing: not a chaser, the march goes", o["A1.5"] == BACK, o)
o, _, _ = chase({"A1.5": {"type": "GAR_Gre_Armed_Citizens"}})
o2, _, _ = chase({"A1.5": {"type": "GAR_Gre_Armed_Citizens"}, "E1.7": {"type": "Rom_Hastati"}})
check("C12 NR1c: citizens 4.0 vs Principes 2.8 / Hastati 3.2 (both slower): they march",
      o["A1.5"] == BACK and o2["A1.5"] == BACK, (o, o2))
o, _, _ = chase({"A1.17": {"x": -90.0, "z": 93.0}}, order=BACK, unit="A1.17")
o2, _, _ = chase({"A1.1": {"x": -90.0, "z": 93.0}}, order=BACK, unit="A1.1")
check("C13 missile foot and the mounted general: not held", o["A1.17"] == BACK and o2["A1.1"] == BACK, (o, o2))
o, _, _ = chase(order=("attack", "E1.9", "melee"))
o2, _, _ = chase(order=("move", -85.0, 89.0, "walk", None, None))
check("C14 attack order and a 6 m step: untouched", o["A1.5"][0] == "attack" and o2["A1.5"][0] == "move", (o, o2))
o, _, _ = chase({"E1.7": {"alt": 17.1}})
check("C15 enemy on another level (wall): the march goes", o["A1.5"] == BACK, o)
logs = []
t = tactician(logs)
st = scene(878)
put(st, "E1.7", x=-95.0, z=89.0)
walk(t, "E1.7", (-100.0, 85.0), (-95.0, 89.0), st["tick"])
melee(t, st, "A1.5")
o = NR.gate(t, X.Executor(), st, {"A1.5": BACK})
check("C16 E1.7 in melee with A1.5 (6 m, losses): the NR1 rule, attack E1.7 (no chase line)",
      o["A1.5"] == ("attack", "E1.7", "melee") and not any("NR1b" in l for l in logs), (o, logs))
t = tactician([])
t.withdrawn = {"A1.5"}
o, _, _ = chase(t=t)
check("C17 unit in tac.withdrawn: untouched", o["A1.5"] == BACK, o)
try:
    T.NORETREAT_ON = False
    o, _, _ = chase()
finally:
    T.NORETREAT_ON = True
check("C18 switch NORETREAT_ON off: unchanged", o["A1.5"] == BACK, o)
NR.NR_CHASE_M = NR30
# N: NR1c (30 m, faster enemy, steady closing, face only, phalanx on)
P, FAR, MID = (-99.8, 70.0), (-102.9, 62.6), (-99.4, 70.9)   # E1.7 25 m beside A1.5, 8 m nearer in 5 s
o, _, _ = chase()
check("N1 NR1c 30 m: E1.7 closing at 36 m: the march goes", o["A1.5"] == BACK, o)
logs = []
o, t, st = chase({"E1.7": {"x": P[0], "z": P[1]}}, logs=logs)
check("N2 faster E1.7 closing at 25 m: halt on the own spot facing it, no attack order",
      o["A1.5"][:3] == ("halt", -90.0, 93.0) and o["A1.5"][0] != "attack" and len(logs) == 1 and "no attack" in logs[0],
      (o, logs))
check("N3 PH1: the holding unit switches the phalanx on at once (held_by E1.7)",
      NR.held_by(t, "A1.5", st["tick"]) == "E1.7"
      and PH.want(t, st["by_id"]["A1.5"], {}, [], [], st) == ("on", "faces E1.7 (NR1c hold)"),
      PH.want(t, st["by_id"]["A1.5"], {}, [], [], st))
o, _, _ = chase({"E1.7": {"x": P[0], "z": P[1]}, "A1.5": {"type": "GAR_Gre_Armed_Citizens"}})
check("N4 slower enemy at 25 m (citizens 4.0 run faster): the march goes", o["A1.5"] == BACK, o)
t = tactician([])
st = scene(878)
put(st, "E1.7", x=P[0], z=P[1])
t.poshist["E1.7"] = [(st["tick"] - 5, FAR[0], FAR[1]), (st["tick"] - 2, MID[0], MID[1]), (st["tick"], P[0], P[1])]
o, _, _ = chase(hist=False, t=t, st=st)
check("N5 one jump, then it backs off (mid reading nearer than now): not clearly closing, the march goes",
      o["A1.5"] == BACK, o)
t = tactician([])
st = scene(878)
put(st, "E1.7", x=P[0], z=P[1])
t.poshist["E1.7"] = [(st["tick"] - 5, FAR[0], FAR[1]), (st["tick"] - 2, -101.0, 66.5), (st["tick"], P[0], P[1])]
o, _, _ = chase(hist=False, t=t, st=st)
check("N6 steady closing over three readings: hold", o["A1.5"][0] == "halt", o)
check("C19 module flags: NR_ONE_EACH on, chase range 30 m (NR1c), cone 60 deg, hold 10 s; module at most 400 lines",
      NR.NR_ONE_EACH is True and NR.NR_CHASE_M == 30.0 and NR.NR_CHASE_DEG == 60.0 and NR.NR_CHASE_HOLD_S == 10
      and sum(1 for _ in open(NR.__file__, encoding="utf-8")) <= 400)

# D: NR1d, a phalanx in melee is not moved (A1.3 hoplites with E1.5, E1.12, E1.13 at t=793)
NR.NR_PHALANX_HOLD = True


def ph_melee(orders, last=None, logs=None):
    t, st = tactician(logs if logs is not None else []), scene(793)
    melee(t, st, "A1.3")
    ex = X.Executor()
    if last:
        ex.last["A1.3"] = last
    return two_ticks(t, st, orders) if not last else NR.gate(t, ex, st, orders), t, st, ex


logs = []
o, t, st, ex = ph_melee({"A1.3": BACK, "A1.5": STAY, "A1.9": BACK}, logs=logs)
check("D1 phalanx A1.3 in melee, fall back order, nothing running: keep (no march, no new target)",
      NR.phalanx(t, st["by_id"]["A1.3"]) and o["A1.3"] == ("keep",) and ex.order_lines(st, {"A1.3": o["A1.3"]}) == []
      and any(l.startswith("NR1d: A1.3 phalanx in melee with E1.12, E1.13, E1.5: holds") for l in logs), (o, logs))
o, t, st, ex = ph_melee({"A1.3": ("attack", "E1.13", "melee")}, last=("attack", "E1.5", "melee"))
check("D2 winning fight with E1.5, a new target E1.13 in contact: keep (no turn)", o["A1.3"] == ("keep",), o)
o, t, st, ex = ph_melee({"A1.3": BACK}, last=BACK)
u = st["by_id"]["A1.3"]
fv = T.facing_vec(u.get("bearing"))
front = min(("E1.5", "E1.12", "E1.13"), key=lambda i: T.angle_between(fv, (st["by_id"][i]["x"] - u["x"],
                                                                         st["by_id"][i]["z"] - u["z"])))
check("D3 a sent march may still run: one attack on the enemy in front (%s), not the biggest" % front,
      o["A1.3"] == ("attack", front, "melee"), o)
o, _, _, _ = ph_melee({"A1.3": ("withdraw",)}, last=BACK)
check("D4 withdraw untouched", o["A1.3"] == ("withdraw",), o)
o, t, st, ex = ph_melee({"A1.3": BACK, "A1.5": STAY, "A1.9": BACK, "A1.6": STAY})
check("D5 relief and speed exceptions do not free a phalanx in melee", o["A1.3"] == ("keep",), o)
o, t, st, ex = ph_melee({"A1.3": BACK}, last=BACK)
t.hist["A1.3"] = []                                     # 20261116 triarii on the wall: winning, no men lost
st["tick"] += 5
o2 = NR.gate(t, ex, st, {"A1.3": BACK})
check("D7 winning phalanx (no losses), enemy still in contact: keep, no second attack (latch %d s)"
      % NR.NR_PH_LATCH_S, o2["A1.3"] == ("keep",), o2)
try:
    T.NORETREAT_ON = False
    o, _, _, _ = ph_melee({"A1.3": BACK})
finally:
    T.NORETREAT_ON = True
check("D6 NORETREAT_ON off: unchanged", o["A1.3"] == BACK, o)

print("%d checks, %d FAIL" % (N[0], len(fails)))
print("RESULT nr1b: " + ("OK (0 errors)" if not fails else "%d FAILED: %s" % (len(fails), ", ".join(fails))))
raise SystemExit(len(fails))
