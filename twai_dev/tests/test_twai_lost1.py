"""test_twai_lost1.py - LOST1 (twai_lostcheck.py): the battle is declared lost earlier, by signs, through the CMD5c hook
twai_cmdbig._lost. Battle state numbers from game test 20261124_155201 battle 1 ("Battle state" lines 16:14:38 to
16:17:13), synthetic units (line faces +z from (0, 0)). Start: python twai_dev/tests/test_twai_lost1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_giveup as _GU2_PIN   # noqa: E402  GU2 (13.12.2026) pinned off: this file checks the rules at the 09.12. values;
_GU2_PIN.GU2_CONTACT_ON = _GU2_PIN.GU2_LOSS_ON = False   # GU2 itself: test_twai_w1_1312.py
import os

import twai_cmdbig as CB
import twai_cmdhelp as H
import twai_command as CMD
import twai_lostcheck as LC
import twai_support as SU
import twai_tactics as T
import twai_giveup as _GU_PIN   # noqa: E402
# owner 08.12.: this test was written for the old field values (hold 20 s, field loss_min 30); pinned here, the new ones
# are tested in test_twai_lost1_fix.py
LC.LOST1_HOLD_S = 20
LC.LOST1_OWN_BAL = 100.0   # no own-balance gate and no general veto here
for _k in (("field", "attack"), ("field", "defend")):
    _GU_PIN.PROFILES[_k] = (_GU_PIN.PROFILES[_k][0], 30.0, _GU_PIN.PROFILES[_k][2])

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (H.CMD5A_ON, CB.CMD5C_ON, LC.LOST1_ON, T.H1_ON)
H.CMD5A_ON = CB.CMD5C_ON = LC.LOST1_ON = True
T.H1_ON = False
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


P, RC = "Rom_Principes_Early_Allied", "Gre_Royal_Cav"
TYPES = {"A1.1": "Rom_General", "A1.2": P, "A1.3": P, "A1.4": P, "A1.5": P,
         "E1.1": P, "E1.2": P, "E1.3": P, "E1.8": RC}
ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line2"}
BASE = {"A1.1": (0, -200), "A1.2": (-100, 0), "A1.3": (0, 0), "A1.4": (100, 0), "A1.5": (0, -50),
        "E1.1": (-100, 20), "E1.2": (0, 20), "E1.3": (100, 20), "E1.8": (110, 15)}   # E1.8 rider in melee with A1.4
GOAL = {"army": "attack", "main": "centre", "why": "x",
        "sectors": {"left": "hold", "centre": "pin", "right": "hold"},
        "formations": {"line2": "support", "cavalry": "wait", "reserve": "wait", "line1": "attack"}}
BROKEN = {"A1.2": {"routing": True}, "A1.3": {"routing": True}}   # line 1: two of three routing
FAR = {"E1.8": (400, 400)}                                          # the enemy rider free, out of contact


def unit(uid, x, z, **kw):
    typ = TYPES[uid]
    u = {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if typ in (RC, "Rom_General") else "inf",
         "x": float(x), "z": float(z), "bearing": 0.0 if uid[0] == "A" else 180.0, "men": 150, "routing": False,
         "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1", "width": None, "hidden": False,
         "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}
    u.update(kw)
    return u


def scene(tick, pos=None, kw=None):
    pos, kw = dict(BASE, **(pos or {})), kw or {}
    us = [unit(k, *v, **kw.get(k, {})) for k, v in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, battle=None, phase="engage"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, 0.0), (0.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": 1}
    t.roles = dict(ROLES)
    t.phase, t.phase_since, t.step_since = phase, 0, 0
    t.battle = battle or {"kind": "field", "ai": "attacker"}
    t.init_men = {k: 150 for k in TYPES}
    t.su1 = SU.Support()
    return t


def tick(t, st):
    t.tick = st["tick"]
    b = CMD.build(t, st)
    b["goal"] = dict(GOAL)
    b["msgs"] = {"requests": [], "offers": []}
    t.board = b
    H.update(t, st, b)
    CB.update(t, st, b)
    return b


def ind(bal, fight, rout, dead, free, ffight, frout, fdead, ffree, ro=0.0, rf=0.0):
    """Battle state numbers (percent of each side's starting power); power: balance = own / (own + his)."""
    return {"balance": bal, "rate_own": ro, "rate_foe": rf, "trend": 0.0,
            "own": {"fight": fight, "rout": rout, "dead": dead, "free": free, "power": bal, "general": True,
                    "general_had": True},
            "foe": {"fight": ffight, "rout": frout, "dead": fdead, "free": ffree, "power": 100.0 - bal,
                    "general": False, "general_had": True}}


def run(i, ticks, pos=None, kw=None, hist=None, battle=None, phase="engage", change=None):
    """Ticks 100 .. 100 + ticks - 1; returns (tactician, {tick: hopeless}, logs). change(k) -> new ind or None."""
    logs = []
    t = tactician(logs, battle, phase)
    t.verdict.ind, t.verdict.hist = dict(i), list(hist or [])
    tick(t, scene(99, pos))
    seen = {}
    for k in range(100, 100 + ticks):
        if change and change(k):
            t.verdict.ind = change(k)
        tick(t, scene(k, pos, kw))
        seen[k] = bool(getattr(t, "hopeless", False))
    return t, seen, logs


def first(seen):
    return min([k for k, v in seen.items() if v] or [None])


def lc(logs, pre="LOST1"):
    return [x for x in logs if x.startswith(pre)]


# ---- 1. game test 20261124_155201 battle 1 (the general stayed at 77 to 85 % losses, balance 38 to 49)
G1438 = ind(48, 25, 17, 58, 11, 33, 22, 44, 22, 11.9, 9.5)    # 16:14:38: losses 75 %
G1511 = ind(45, 20, 19, 61, 20, 30, 25, 45, 30, 6.1, 4.2)     # 16:15:11: losses 80 %
G1713 = ind(38, 15, 6, 79, 4, 30, 20, 50, 25, 8.5, 5.2)       # 16:17:13: losses 85 %
res = [run(g, 5, kw=BROKEN) for g in (G1438, G1511, G1713)]
check("1a 155201 battle 1 at 16:14:38, 16:15:11, 16:17:13 (balance 48 / 45 / 38, losses 75 / 80 / 85 %): lost at once",
      all(first(s) == 100 for _t, s, _l in res), [first(s) for _t, s, _l in res])
t, s, logs = res[1]
check("1b logged 'LOST1: lost (losses 80 % ...)', then the unchanged CMD5c lost line and ask",
      any(x.startswith("LOST1: lost (losses 80 %") for x in logs)
      and any(x.startswith("CMD5c: battle lost (losses 80 %") and "balance 45, losses 80 %" in x for x in logs)
      and any("Battle lost (CMD5c" in r for r in t.ask_reasons), lc(logs) + lc(logs, "CMD5c"))
# the same moment with losses below 75 %: which signs count
G68 = ind(45, 32, 13, 55, 20, 30, 25, 45, 30, 6.1, 4.2)
t, s, logs = run(G68, 25, kw=BROKEN)
lost = [x for x in logs if x.startswith("LOST1: lost (signs:")]
check("1c 16:15:11 at 68 % losses: 3 signs (line 1 broken, routing and gone 68 %, his free power): lost after 20 s",
      first(s) == 120 and len(lost) == 1 and "line 1 broken" in lost[0] and "routing and gone 68 %" in lost[0]
      and "his free power above all own fighting power" in lost[0] and lost[0].endswith("for 20 s"), (first(s), lc(logs)))

# ---- 2. the 75 % rule alone, 2 signs, 3 signs for 10 s and 20 s, the hold resets
STRONG75 = ind(60, 25, 30, 45, 15, 60, 10, 30, 0)
t, s, logs = run(STRONG75, 3)
check("2a own losses 75 % alone (balance 60, line 1 intact): lost at once", first(s) == 100, lc(logs))
t, s, logs = run(ind(60, 26, 29, 45, 15, 60, 10, 30, 0), 40)
check("2b own losses 74 %, one sign: not lost after 40 s", first(s) is None, lc(logs))
TWO = ind(45, 32, 13, 55, 20, 60, 10, 30, 5, 6.1, 4.2)     # his free power small: line 1 broken + losses 68 %
t, s, logs = run(TWO, 60, kw=BROKEN)
nl = [x for x in logs if x.startswith("LOST1: not lost (2 signs: ")]
check("2c two signs: not lost after 60 s; 'LOST1: not lost (2 signs: ...)' once per 30 s (2 lines)",
      first(s) is None and len(nl) == 2, lc(logs))
t, s, logs = run(G68, 11, kw=BROKEN)
check("2d three signs for 10 s: not lost", first(s) is None, lc(logs))
t, s, logs = run(G68, 21, kw=BROKEN)
check("2e three signs for 20 s: lost (not at 19 s)", first(s) == 120 and not s[119], first(s))
t, s, logs = run(G68, 40, kw=BROKEN, change=lambda k: TWO if k == 115 else (G68 if k == 116 else None))
check("2f three signs 15 s, two signs 1 s, three again: the 20 s start anew (lost at 136)", first(s) == 136, first(s))

# ---- 3. no lost without the need: strong army, the GU loss floor, the old gate with the switch off
t, s, logs = run(ind(65, 60, 10, 30, 20, 50, 15, 35, 5), 40, kw=BROKEN)
check("3a strong army with line 1 broken (balance 65, losses 40 %): not lost", first(s) is None, lc(logs))
LOW = ind(35, 80, 5, 15, 10, 60, 5, 35, 60, 8.0, 2.0)
t, s, logs = run(LOW, 40, pos=FAR, hist=[(0, 100.0, 100.0, 45.0)])
check("3b three signs but own losses 20 % below the GU field loss_min 30 %: not lost (GU1 rule A)",
      first(s) is None and any("LOST1: not lost (3 signs" in x and "losses 20 %" in x for x in logs), lc(logs))
LC.LOST1_ON = False
t, s, logs = run(G68, 40, kw=BROKEN)
OLD = ind(31, 62, 20, 18, 5, 60, 10, 30, 5)
t2, s2, logs2 = run(OLD, 40, kw=BROKEN)
LC.LOST1_ON = True
t3, s3, logs3 = run(OLD, 40, kw=BROKEN)
check("3c switch off: the old gate (balance 45 not lost, 'not lost: balance 45'), no LOST1 line",
      first(s) is None and any("not lost: balance 45" in x for x in logs) and not lc(logs + logs2), lc(logs, "CMD5c"))
check("3d switch off: balance 31, losses 38 %, line 1 broken: lost after 15 s as before (not at 14)",
      first(s2) == 115 and not s2[114], first(s2))
check("3e switch on, the same scene (one sign, losses 38 %): not lost", first(s3) is None, lc(logs3))

# ---- 4. the signs one by one (twai_lostcheck.signs)
logs = []
t = tactician(logs)
t.verdict.ind = ind(50, 60, 5, 35, 20, 60, 5, 35, 10)
tick(t, scene(100))
m = t._cmd5c


def sg(i, st=None, hist=None, now=100):
    t.verdict.ind, t.verdict.hist = i, list(hist or [])
    return LC.signs(t, st or scene(now), t.board, m, now, None)


base = ind(38, 60, 5, 35, 20, 60, 5, 35, 10)
check("4a sign 1: balance 38 falling (45 30 s ago); flat 38 or no history: no sign",
      "balance 38 falling" in sg(base, hist=[(60, 0, 0, 45.0)]) and not any("falling" in x for x in
      sg(base, hist=[(60, 0, 0, 38.0)]) + sg(base)), sg(base, hist=[(60, 0, 0, 45.0)]))
r1, r2 = sg(ind(50, 60, 5, 35, 20, 60, 5, 35, 10, 1.5, 0.0)), sg(ind(50, 60, 5, 35, 20, 60, 5, 35, 10, 6.0, 2.0))
check("4b sign 2: 1.5 % per minute against 0 is no sign (floor VD.RATE_MIN); 6.0 against 2.0 is 'losses 3.0x his'",
      not any("his" in x and "losses" in x for x in r1) and "losses 3.0x his" in r2, (r1, r2))
small = sg(ind(80, 20, 30, 50, 10, 30, 0, 70, 30))    # his 30 % free of a small army (power 20) vs own power 80
big = sg(ind(30, 50, 10, 40, 10, 30, 0, 70, 30))      # the same percents, his power 70 above own 30
check("4c sign 5 compares absolute power, not the percents of different armies",
      not any("free power" in x for x in small) and any("free power" in x for x in big), (small, big))


class FakeH1:
    def __init__(self, lv):
        self.lv = lv

    def level(self, uid):
        return self.lv.get(uid, 2)

    def score(self, uid):
        return 30


t.h1 = FakeH1({"A1.2": 4, "A1.3": 4, "A1.4": 5})
w = sg(base)
t.h1 = FakeH1({"A1.2": 4})
w2 = sg(base)
check("4d sign 6: 3 of 5 own units wavering or worse: sign; 1 of 5: none",
      "most units wavering (3 of 5)" in w and not any("wavering (" in x for x in w2), (w, w2))
t.h1 = None
g1 = sg(base, scene(100, kw={"A1.1": {"routing": True}}))
g2 = sg(base, scene(100, kw={"A1.1": {"men": 40}}))
g3 = sg(base)
check("4e sign 7: own general routing / below 30 % men: sign; a healthy general far behind: none",
      "own general routing" in g1 and "own general below 30 % men" in g2 and not any("general" in x for x in g3),
      (g1, g2, g3))
RT = {"A1.5": {"routing": True}}
f1, f2, f3 = sg(base, scene(100, FAR, RT)), sg(base, scene(100, None, RT)), sg(base, scene(100, FAR))
check("4f sign 8: an own unit routs and his rider is out of contact: sign; rider in melee or nobody routing: none",
      not any("riders" in x for x in f1 + f2 + f3), (f1, f2, f3))   # owner 08.12.: sign 8 no longer counts

# ---- 5. gates: kind (hold profile, siege), phase, level
t, s, logs = run(G1511, 30, kw=BROKEN, battle={"kind": "settlement", "battle_type": "settlement_unfortified",
                                                "ai": "defender"})
t2, s2, logs2 = run(G1511, 30, kw=BROKEN, battle={"kind": "siege", "ai": "defender"})
check("5a kind: village defence (GU hold profile) and siege at 80 % losses: never lost by LOST1, no LOST1 line",
      first(s) is None and first(s2) is None and not lc(logs + logs2), lc(logs + logs2))
t, s, logs = run(G1511, 10, kw=BROKEN, phase="deploy")
check("5b phase deploy: not lost", first(s) is None and not lc(logs), lc(logs))
t, s, logs = run(STRONG75, 3)
check("5c level: no level gate, the tactician decides alone (no commander, as at level easy); one lost line, sticky",
      first(s) == 100 and all(s.values()) and len([x for x in logs if x.startswith("LOST1: lost")]) == 1
      and getattr(t, "commander", None) is None, lc(logs))

# ---- 6. real scenes of session 20261109_222132 (from test_twai_h6.py) through Tactician.step, H1 on
TY = {"A1.1": ("Rom_General", "cav"), "A1.2": ("Rom_Pedites_Extraordinarii_Early_Allied", "inf"),
      "A1.3": ("Rom_Principes_Early_Allied", "inf"), "A1.4": ("Rom_Hastati_Early_Allied", "inf"),
      "A1.5": ("AOR_9_Campanian_Cav", "cav"), "E1.1": ("Gre_Royal_Cav", "cav"), "E1.2": ("Gre_Bronze_Shield_Pike", "inf"),
      "E1.3": ("AOR_10_Greek_Colonist_Levies", "inf"), "E1.4": ("AOR_10_Sicily_Lucanian_Light_Infantry", "inf")}
START = [("A1.1", 7, -260, 75), ("A1.2", -7, -195, 150), ("A1.3", 14, -218, 150), ("A1.4", 29, -197, 150),
         ("A1.5", -31, -196, 75), ("E1.1", 8, 244, 75), ("E1.2", 81, 229, 192), ("E1.3", 38, 244, 225), ("E1.4", 53, 275, 132)]
B1_277 = [("A1.1", 1, -4, 24, True), ("A1.2", 17, 61, 150), ("A1.3", 41, 56, 115), ("A1.4", 55, 50, 103), ("A1.5", 19, 16, 75),
          ("E1.1", 43, 16, 68), ("E1.2", 64, 56, 189), ("E1.3", 29, 69, 167), ("E1.4", 52, 73, 115)]
B3_275 = [("A1.1", 55, -9, 42), ("A1.2", 63, 40, 145), ("A1.3", 64, 2, 128), ("A1.4", 63, 41, 150), ("A1.5", -32, 45, 75),
          ("E1.1", 92, 93, 75), ("E1.2", 79, 44, 168), ("E1.3", 43, 75, 225), ("E1.4", 74, 67, 118)]
B3_401 = [("A1.1", 50, -75, 35), ("A1.2", 59, 42, 101, True), ("A1.3", 56, -7, 128), ("A1.4", 63, 37, 84, True),
          ("A1.5", 82, 32, 53), ("E1.1", 11, 55, 62), ("E1.2", 71, 38, 148), ("E1.3", 48, 4, 212), ("E1.4", 4, 177, 77, True)]


def rscene(tk, rows):
    us = []
    for r in rows:
        typ, kind = TY[r[0]]
        us.append({"id": r[0], "side": r[0][0], "type": typ, "kind": kind, "x": float(r[1]), "z": float(r[2]),
                   "bearing": 0.0 if r[0][0] == "A" else 180.0, "men": r[3], "routing": bool(r[4:] and r[4]),
                   "moving": False, "visible": True, "ammo": None, "general": r[0] == "A1.1", "width": 20.0,
                   "hidden": False, "under_fire": False, "range": 0, "idle": False, "ctl": True, "spear": False,
                   "alt": 2.0})
    return {"tick": tk, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "vehicles": {},
            "phase": "battle", "caps": {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}}


def replay(frames):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (40.0, -40.0), (40.0, 300.0)
    t.plan = {"intent": "x", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "hammer_left"}
    t.phase, t.phase_since = "engage", 0
    t.step(rscene(1, START), {})
    for tk, rows, n in frames:
        t.phase = "engage"
        for k in range(tk, tk + n):
            t.step(rscene(k, rows), {})
    return t, logs


T.H1_ON = True
t1, l1 = replay([(277, B1_277, 40)])
t3, l3 = replay([(275, B3_275, 20), (401, B3_401, 24)])
check("6a battle 1 at 22:29:47 (TWAI won it later; general routing, losses 33 %): 2 signs, not lost in 40 s",
      not getattr(t1, "hopeless", False) and not any(x.startswith("LOST1: lost") for x in l1), lc(l1))
check("6b battle 3 at 22:49:49: owner 08.12.: routing counts half (losses 45 %), sign 8 is no sign: 2 signs, not lost in 24 s",
      not getattr(t3, "hopeless", False) and any("LOST1: not lost (2 signs: line 1 broken" in x for x in l3), lc(l3))

H.CMD5A_ON, CB.CMD5C_ON, LC.LOST1_ON, T.H1_ON = SAVE
print("RESULT: %s (%d of %d checks)" % ("OK" if not fails else "FAILED (%d)" % len(fails), N[0] - len(fails), N[0]))
raise SystemExit(len(fails))
