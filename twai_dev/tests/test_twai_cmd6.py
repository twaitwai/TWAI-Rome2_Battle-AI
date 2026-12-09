"""test_twai_cmd6.py - CMD6a (twai_cmdline.py): line 1, line 2 and reserve leaders steer by the sector goal
(Plan_CMD6.md section 4). Hand-built CMD1 boards and a small fake tactician for the rules (positions in metres, line
faces +z from the anchor (0, 0), +x is the right), the real Tactician for the hooks (Free flank, RS1, BF1 pool) and a
20 tick Tactician.step run of a wide army (6 line 1 over three sectors, 2 line 2, 2 reserve, the left weak).
Start: python twai_dev\tests\test_twai_cmd6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_MODEL_ON = False   # STR1b pin 09.12.: red since the fitted model (70cb6b7): wide army GRP1 scene 22/23 measured on cost
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12.: the same scene on cost
import json
import os
import sys

import twai_bindfirst as BF
import twai_cmdgoal as CG
import twai_cmdlead as LD
import twai_cmdline as CL
import twai_command as CMD
import twai_flankrule as FL
import twai_reserve as RS
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
SAVE = (CL.CMD6A_ON, CMD.CMD1_ON, CG.CMD2_ON, CG.CMD2B_ON, T.H1_ON)
CL.CMD6A_ON = CMD.CMD1_ON = CG.CMD2_ON = CG.CMD2B_ON = True   # pinned on (the regression runs it off too), restored
T.H1_ON = False   # the stub below stands in for tac.h1
fails, N = [], [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- fake tactician and hand boards
class Tac:
    def __init__(self, roles=None, kind="field"):
        self.anchor, self.face, self.phase = (0.0, 0.0), (0.0, 300.0), "engage"
        self.battle, self.siege, self.roles = {"kind": kind}, False, dict(roles or {})
        self.plan, self.verdict, self.board, self.logs = {"intent": "x", "posture": "attack"}, None, None, []

    def log(self, s):
        self.logs.append(s)

    def posture(self):
        return "attack"

    @staticmethod
    def alive(u):
        return u["men"] > 0 and not u.get("routing")

    @staticmethod
    def eff_role(u):
        return u.get("role", "melee_inf")

    def siege_known_def(self):
        return self.siege

    siege_known_att = siege_def = siege_att = lambda self: False


XY = {"L1": (-150, 0), "L2": (-90, 0), "C1": (-30, 0), "C2": (30, 0), "R1": (90, 0), "R2": (150, 0),
      "M1": (-20, -45), "M2": (20, -45), "Q1": (0, -130), "EL": (-120, 18), "EC": (0, 18), "ER": (120, 60)}
L1S = {"L1": "left", "L2": "left", "C1": "centre", "C2": "centre", "R1": "right", "R2": "right"}


def st_at(tick, extra=None):
    us = [{"id": k, "side": "E" if k[0] == "E" else "A", "x": float(x), "z": float(z), "men": 100, "routing": False}
          for k, (x, z) in XY.items()]
    us += extra or []
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}}


def sec(own, enemy, cls, contact=0, ratio=1.0, lost=0):
    return {"own": list(own), "enemy": list(enemy), "routing": [], "hidden": [], "own_power": 1, "enemy_power": 1,
            "ratio": ratio, "cls": cls, "cls_stable": cls, "contact": contact, "free_riders": [], "lost": lost}


def form(units, held=()):
    return {"members": list(units), "units": {u: {"sector": s, "men": 100, "contact": False, "owner": None,
                                                  "target": None} for u, s in units.items()},
            "sectors": sorted(set(units.values())), "contact": 0, "power": 1, "held": [list(h) for h in held]}


def board(tick, left="weak", right="strong", l1=None, l2=None, lost=0, held=()):
    l1 = L1S if l1 is None else l1
    own = {s: [u for u, x in l1.items() if x == s] for s in CL.SECTORS}
    l2 = l2 or {"M1": "centre", "M2": "centre"}
    for u, s in list(l2.items()) + [("Q1", "centre")]:
        own[s].append(u)
    return {"tick": tick, "band": [-50, 50], "sectors": {
        "left": sec(own["left"], ["EL"], left, 2 if left != "empty" else 0, 0.4 if left == "weak" else 1.0, lost),
        "centre": sec(own["centre"], ["EC"], "even", 2, 1.0),
        "right": sec(own["right"], ["ER"] if right != "empty" else [], right, 0, 1.8 if right == "strong" else None)},
        "formations": {"line1": form(l1), "line2": form(l2, held), "reserve": form({"Q1": "centre"}),
                       "cavalry": form({}), "missiles": form({}), "general": form({})}}


def goal(b, tac, army=None, main="keep"):
    g = CG.compute(tac, None, b)
    if army:
        g["army"] = army
    if main != "keep":
        g["main"] = main
    b["goal"] = g
    return b


def settle(tac, make, t0, n):
    """update() on n ticks from t0 with the board make(tick); returns the last board."""
    for k in range(n):
        b = make(t0 + k)
        tac.board = b
        CL.update(tac, st_at(t0 + k), b)
    return b


def focus(b):
    return ((b.get("lines") or {}).get("focus") or {})


TA = Tac({u: "line1" for u in L1S} | {"M1": "line2", "M2": "line2", "Q1": "reserve"})
print("--- 1 to 7 focus, effective main, hysteresis")
b = settle(TA, lambda k: goal(board(k), TA), 100, 11)
check("1 left weak with contact and line 1, main right with line 1: line 2 to left, reserve to CMD2's commit left",
      b["goal"]["formations"]["reserve"] == "commit left" and b["goal"]["main"] == "right" and focus(b) == {
          "line2": "left", "reserve": "left"} and "CMD6: line2 to left (weak 0.40, contact 2), reserve to left "
      "(commit, weak 0.40, contact 2)" in TA.logs, (focus(b), b["goal"]["main"], TA.logs[-1:]))
t2 = Tac(TA.roles)
b = settle(t2, lambda k: goal(board(k, left="even"), t2), 100, 11)
check("2 without a weak sector the reserve goes to the effective main right (line 2 only with contact there)",
      focus(b) == {"line2": None, "reserve": "right"} and b["lines"]["main"] == "right", focus(b))
# 20261124_000650 00:17:48: "main right" from the hammer role while right held 0 own against 0 enemy
t3 = Tac(TA.roles | {"H1": "hammer_right"})


def b3(k, main="right"):
    b = board(k, left="even", right="empty", l1=dict(L1S, R1="centre", R2="centre"))
    b["sectors"]["centre"]["own"].append("H1")   # the hammer stands in the centre, nobody in the right
    return goal(b, t3, main=main)


b = settle(t3, b3, 100, 11)
c2 = (-20.0, -35.0)
st = st_at(111)
kept = settle(Tac(t3.roles), lambda k: b3(k, "keep"), 100, 11)["lines"]["main"]
check("3 20261124_000650: main right with right 0 against 0: effective main none, no shift, no bonus (CMD2b's own "
      "main %s has line 1 and stays)" % kept, b["lines"]["main"] is None and
      focus(b) == {"line2": None, "reserve": None}
      and CL.line2_point(t3, st, c2, (0, 1), (1, 0), [st["by_id"]["M1"]]) == c2 and
      CL.flank_bonus(t3, st, st["by_id"]["M1"], st["by_id"]["EC"], "line2") == 0.0 and kept == "centre", b["lines"])
# 20261123_200448 20:07:42: line 1 all in the centre, main right from the best ratio, line 2 A1.7 (here M2) right
t4 = Tac(TA.roles)
b = settle(t4, lambda k: goal(board(k, left="even", l1={u: "centre" for u in L1S}, l2={"M1": "centre", "M2": "right"}),
                              t4), 100, 11)
st = st_at(111)
check("4 20261123_200448: line 1 all centre, main right by ratio: no effective main, Line 2 slot unchanged",
      b["goal"]["main"] == "right" and b["lines"]["main"] is None and
      CL.line2_point(t4, st, c2, (0, 1), (1, 0), [st["by_id"]["M1"]]) == c2, (b["goal"]["main"], b["lines"]))


def flip(tac, seq, t0=200):
    """seq: list of (ticks, left class, right class); returns the line 2 focus per tick."""
    out, k = [], t0
    for n, lc, rc in seq:
        for _ in range(n):
            b = settle(tac, lambda kk: goal(board(kk, left=lc, right=rc), tac, main=None), k, 1)
            out.append(focus(b).get("line2"))
            k += 1
    return out


def weak_right(k):
    b = board(k, left="even", right="weak")
    b["sectors"]["right"]["contact"], b["sectors"]["right"]["enemy"] = 2, ["ER"]
    return goal(b, t5, main=None)


t5 = Tac(TA.roles)
f = flip(t5, [(10, "weak", "even")])
check("5 hysteresis: a new focus is used after 10 s (none at 9 s, left at 10 s)", f[8] is None and f[9] is None and
      settle(t5, lambda k: goal(board(k, right="even"), t5, main=None), 210, 1) and
      focus(t5.board)["line2"] == "left", f)
seq = []
for k in range(211, 216):   # a 5 s flip to a weak right, then the left again
    seq.append(focus(settle(t5, weak_right, k, 1))["line2"])
seq.append(focus(settle(t5, lambda kk: goal(board(kk, right="even"), t5, main=None), 216, 1))["line2"])
cand = t5._cmd6["cand"]["line2"]
for k in range(217, 231):   # the right weak from 217: candidate 10 s at 227, but the used left is kept until 230
    seq.append(focus(settle(t5, weak_right, k, 1))["line2"])
check("6 a 5 s flip is ignored, a used focus is kept 20 s before it changes (left until 229, right at 230)",
      seq[:-1] == ["left"] * 19 and seq[-1] == "right" and cand is None, seq)
b = settle(t5, lambda k: goal(board(k), t5, army="save the army"), 231, 1)
st = st_at(232)
check("7 goal 'save the army' ends the focus at once: no board lines, hooks return their input",
      "lines" not in b and t5._cmd6["used"]["line2"] == [None, None] and
      CL.line2_point(t5, st, c2, (0, 1), (1, 0), [st["by_id"]["M1"]]) == c2, b.get("lines"))

print("--- 8 to 17 hooks on the fake tactician")
b = settle(TA, lambda k: goal(board(k), TA), 111, 1)
st = st_at(113)
p = CL.line2_point(TA, st, c2, (0, 1), (1, 0), [st["by_id"]["M1"]])
check("8 line2_point: at most 60 m towards the left line 1 (mean -120), depth unchanged, inside the line 1 span",
      p == (-80.0, -35.0) and -150 <= p[0] <= 150, p)
cr = (60.0, -70.0)
pr = CL.reserve_point(TA, st, cr, (0, 1), (1, 0), [st["by_id"]["Q1"]])
TA._cmd5 = {"loans": {"Q1": {"src": "SU1"}}}
pl = CL.reserve_point(TA, st, cr, (0, 1), (1, 0), [st["by_id"]["Q1"]])
del TA._cmd5
check("9 reserve_point: at most 80 m (60 -> -20); a member on a CMD5 loan is not moved", pr == (-20.0, -70.0) and
      pl == cr, (pr, pl))
by = st["by_id"]
pool = [by["EL"], by["EC"], by["ER"]]
check("10 Free flank line 1 in the weak left keeps only left enemies; line 1 in the pin centre: pool unchanged",
      [e["id"] for e in CL.flank_pool(TA, st, by["L1"], pool, "line1")] == ["EL"] and
      CL.flank_pool(TA, st, by["C1"], pool, "line1") == pool and any("line1 L1 holds left" in x for x in TA.logs), pool)
mis = dict(by["M1"], role="missile_inf")
check("11 kinds hammer, missile, shooter and a missile unit as line 2: pool, bonus and idle time unchanged",
      all(CL.flank_pool(TA, st, by["L1"], pool, k) == pool and CL.flank_bonus(TA, st, by["M1"], by["ER"], k) == 0.0
          and CL.idle_s(TA, st, by["M1"], k, 8) == 8 for k in ("hammer", "missile", "shooter")) and
      CL.flank_bonus(TA, st, mis, by["ER"], "line2") == 0.0 and
      CL.flank_bonus(TA, st, by["M1"], by["ER"], "line2") == 12.0)
tw = Tac(TA.roles)
settle(tw, lambda k: goal(board(k, l2={"M1": "right", "M2": "right"}), tw), 100, 3)
sw = st_at(103)
te = Tac(TA.roles)
settle(te, lambda k: goal(board(k, right="even", l2={"M1": "right", "M2": "centre"}), te, main="right"), 100, 3)
tw._cmd5 = {"loans": {"M2": {}}}
check("12 idle: line 2 in the strong main right waits 12 s, in an even main 30 s, a lent unit 30 s",
      CL.idle_s(tw, sw, sw["by_id"]["M1"], "line2", 30) == 12 and
      CL.idle_s(te, sw, sw["by_id"]["M1"], "line2", 30) == 30
      and CL.idle_s(tw, sw, sw["by_id"]["M2"], "line2", 30) == 30, (tw.board.get("lines"), te.board.get("lines")))
fights = [(3.0, by["C1"], None), (2.5, by["L1"], None)]
fights2 = [(6.0, by["C1"], None), (2.5, by["L1"], None)]
for fl in (fights, fights2):
    fl.sort(key=lambda f: -(f[0] + CL.reserve_bonus(TA, st, f[1])))
check("13 RS order: need 3.0 centre against 2.5 in the reserve focus left: left first; 6.0 centre against 2.5: centre",
      fights[0][1]["id"] == "L1" and fights2[0][1]["id"] == "C1", [(f[0], f[1]["id"]) for f in fights + fights2])
lost = Tac(TA.roles)
n0 = []
for k in range(100, 141):
    settle(lost, lambda kk: goal(board(kk, lost=20), lost), k, 1)
    n0.append((k, len((lost.board.get("lines") or {}).get("asks") or []),
               sum(1 for x in lost.logs if "asks for help" in x)))
check("14 ask: weak left lost 20 men/30 s for 10 s: one ask from 110, one log line, no repeat within 30 s",
      n0[9][1] == 0 and n0[10][1] == 1 and n0[39][2] == 1 and n0[40][2] == 2 and
      "CMD6: left holds, asks for help (ratio 0.40, contact 2, lost 20 men/30 s)" in lost.logs, n0[8:12] + n0[38:])
st3 = st_at(114)
sg, sea = Tac(TA.roles), Tac(TA.roles, kind="naval")
for t in (sg, sea):
    settle(t, lambda k, t=t: goal(board(k), t), 100, 11)
sg.siege = True
pu = Tac(TA.roles)
settle(pu, lambda k: goal(board(k), pu, army="pursue"), 100, 11)
inp = [CL.line2_point(t, s, c2, (0, 1), (1, 0), [s["by_id"]["M1"]]) == c2 and CL.flank_pool(t, s, s["by_id"]["L1"],
       pool, "line1") == pool and CL.idle_s(t, s, s["by_id"]["M1"], "line2", 30) == 30 and
       CL.reserve_bonus(t, s, s["by_id"]["L1"]) == 0.0 and CL.bf1_line1_ok(t, s, s["by_id"]["L1"], None)
       for t, s in ((TA, st3), (sg, st_at(111)), (sea, st_at(111)), (pu, st_at(111)))]
check("15 stale board (3 ticks), siege, sea, goal pursue: every hook returns its input", all(inp), inp)
br = Tac(TA.roles)
br.board = {"tick": 100, "goal": {"army": "attack"}}
r1 = CL.update(br, st_at(100), br.board)
r2 = CL.update(br, st_at(101), {"tick": 101, "goal": {"army": "attack"}, "sectors": None})
br.board = {"tick": 101, "lines": "broken"}
ok = CL.line2_point(br, st_at(102), c2, (0, 1), (1, 0), []) == c2 and \
    CL.flank_pool(TA, {"by_id": {}}, by["L1"], pool, "line1") == pool and \
    CL.flank_bonus(TA, None, by["M1"], by["ER"], "line2") == 0.0
tf = Tac(TA.roles)
settle(tf, lambda k: goal(board(k), tf), 98, 11)   # last board tick 108
tf._spd1 = {"ticks": [100, 104, 108, 112], "same": 0}   # fast forward: 4 ticks per Python step
p4 = CL.line2_point(tf, st_at(112), c2, (0, 1), (1, 0), [by["M1"]])
del tf._spd1
p5 = CL.line2_point(tf, st_at(113), c2, (0, 1), (1, 0), [by["M1"]])
check("16 fast forward (SPD1, 4 ticks per step): a board one step (4 ticks) old still steers; at 1 tick per step 5 "
      "ticks is stale", p4 == (-80.0, -35.0) and p5 == c2, (p4, p5))
check("17 broken board: one 'CMD6 error' line, nothing raises, inputs returned", r1 is None and r2 is None and ok and
      sum(1 for x in br.logs + TA.logs if x.startswith("CMD6 error")) == 2 and
      sum(1 for x in br.logs if x.startswith("CMD6 error")) == 1, br.logs + [x for x in TA.logs if "error" in x])
TA.__dict__.pop("_cmd6err", None)

# ---------------------------------------------------------------- real tactician
TY = {"A1.1": "Rom_General", "A1.10": "Gal_Axewarriors", "A1.11": "Gal_Axewarriors", "E1.7": "Gal_Axewarriors"}
TY.update({"A1.%d" % i: "Rom_Principes_Early_Allied" for i in range(2, 10)})
TY.update({"E1.%d" % i: "Rom_Principes_Early_Allied" for i in range(1, 7)})
ROLES = {"A1.1": "general", "A1.8": "line2", "A1.9": "line2", "A1.10": "reserve", "A1.11": "reserve"}
ROLES.update({"A1.%d" % i: "line1" for i in range(2, 8)})
# line 1 x -150..150 (centre band -50..50); the left holds 2 against 4 (weak, contact), the centre 2 against 2, the
# right 2 against one weak unit 60 m off (strong: CMD2 main by ratio); line 2 and reserve far back (no PR2 side job)
POS = {"A1.1": (0, -90, 100), "A1.2": (-150, 0, 160), "A1.3": (-90, 0, 160), "A1.4": (-30, 0, 160),
       "A1.5": (30, 0, 160), "A1.6": (90, 0, 160), "A1.7": (150, 0, 160), "A1.8": (-20, -175, 160),
       "A1.9": (20, -175, 160), "A1.10": (-20, -250, 160), "A1.11": (20, -250, 160), "E1.1": (-160, 18, 160),
       "E1.2": (-140, 20, 160), "E1.3": (-100, 18, 160), "E1.4": (-80, 20, 160), "E1.5": (-30, 18, 160),
       "E1.6": (30, 18, 160), "E1.7": (120, 70, 80)}


def unit(uid, x, z, men, b=None):
    typ = TY.get(uid, "Rom_Principes_Early_Allied")
    role = DB.role_of({"type": typ})
    return {"id": uid, "side": "E" if uid[0] == "E" else "A", "type": typ,
            "kind": "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf",
            "x": float(x), "z": float(z), "bearing": (180.0 if uid[0] == "E" else 0.0) if b is None else b,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None, "general": uid == "A1.1",
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def scene(tick, pos=None, bear=None):
    us = [unit(k, *v, b=(bear or {}).get(k)) for k, v in (pos or POS).items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


class H1:
    def score(self, uid):
        return None

    def level(self, uid):
        return None

    def facts(self, uid):
        return {}

    def note(self, uid):
        return ""


def tactician(lg, roles=None, pos=None, min_res=2):
    t = T.Tactician(DB, log=lg.append)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.plan = {"intent": "x", "posture": "attack", "min_reserve": min_res}
    t.roles = dict(roles or ROLES)
    t.phase, t.phase_since = "engage", 0
    t.init_men = {k: v[2] for k, v in (pos or POS).items()}
    t.battle = {"kind": "field", "ai": "attacker"}
    t.gabil.avail, t.gabil.known = {}, True
    t.h1 = H1()
    return t


def snap(t, k, left="weak", right="strong", l1=None, l2=None, main="keep"):
    """A hand board of tick k-1 (CMD1 shape) and CMD6's decision on it, as the last tick's CMD1 extension does."""
    b = goal(board(k - 1, left=left, right=right, l1=l1, l2=l2), t, main=main)
    t.board = b
    for kk in range(k - 12, k):
        b["tick"] = kk
        CL.update(t, {"tick": kk}, b)
    return b


print("--- 18 to 21 hooks in the real tactician (Free flank, RS1, BF1 pool)")
FPOS = {"M": (0, -60, 160), "C": (-40, -10, 160), "R": (40, -10, 160), "L": (-120, -10, 160), "EB": (-40, 10, 160),
        "EM": (40, 10, 160), "EX": (-120, 10, 160)}


def flank(on, lose=False, msec="centre", idle=40):
    CL.CMD6A_ON = on
    pos = {k: v for k, v in FPOS.items() if lose or k not in ("L", "EX")}
    lg = []
    t = tactician(lg, {"M": "line2", "C": "line1", "R": "line1", "L": "line1"}, pos)
    st = scene(500, pos, {"EB": 0.0, "EM": 180.0, "EX": 180.0})
    b = board(499, l1={"C": "centre", "R": "right", "L": "left"}, l2={"M": msec})
    for s, e in (("left", "EX"), ("centre", "EB"), ("right", "EM")):
        b["sectors"][s]["enemy"] = [e]
    t.board = goal(b, t)
    for kk in range(488, 500):
        b["tick"] = kk
        CL.update(t, {"tick": kk}, b)
    if lose:
        t.hist["L"] = [(488, 160), (500, 100)]
    t.free_since["M"] = 500 - idle
    gs = t.free_flank_groups(st, [u for u in st["units"] if u["side"] == "E"], [st["by_id"]["M"]], set(), "line2")
    CL.CMD6A_ON = True
    return [g["target"] for g in gs], t


off1, on1, on2 = flank(False)[0], flank(True)[0], flank(True, lose=True)[0]
check("18 Free flank line 2: off the 'already beside' EB, on the main sector EM (+12); a losing mate's EX still wins",
      off1 == ["EB"] and on1 == ["EM"] and on2 == ["EX"], (off1, on1, on2))
i_on, i_off = flank(True, msec="right", idle=13)[0], flank(False, msec="right", idle=13)[0]
check("19 Free flank line 2 idle 13 s in the strong main right: flanks with CMD6a, waits without", bool(i_on) and
      not i_off, (i_on, i_off))


def reinforce(on):
    CL.CMD6A_ON = on
    pos = {"A1.4": (-30, 0, 160), "A1.2": (-150, 0, 160), "E1.5": (-30, 18, 160), "E1.1": (-150, 18, 160),
           "A1.10": (-90, -120, 160), "A1.11": (-80, -120, 160)}
    lg = []
    t = tactician(lg, pos=pos, min_res=1)
    t.init_men = {k: 400 for k in pos}   # both fighting units at 40 % of their men: need 2.5 each (RS_HALF)
    snap(t, 600, l1={"A1.4": "centre", "A1.2": "left"})
    t.board["sectors"]["left"]["own"], t.board["sectors"]["centre"]["own"] = ["A1.2"], ["A1.4"]
    CL.update(t, {"tick": 599}, t.board)
    st = scene(600, pos)
    res = [st["by_id"]["A1.10"], st["by_id"]["A1.11"]]
    gs = RS.reinforce(t, st, [u for u in st["units"] if u["side"] == "E"], res, set(), T.CONTACT)
    CL.CMD6A_ON = True
    return [g["target"] for g in gs]


r_off, r_on = reinforce(False), reinforce(True)
check("20 RS1 in the real reserve rule: two fights of need 2.5, the one free reserve unit goes to the focus left",
      r_off == ["E1.5"] and r_on == ["E1.1"], (r_off, r_on))


def bf1_pool(on, task):
    CL.CMD6A_ON = on
    pos = {"A1.2": (-60, 0, 160), "A1.6": (60, 0, 160), "A1.8": (0, -40, 160), "A1.4": (0, 30, 160),
           "E1.2": (0, 60, 160)}
    lg = []
    t = tactician(lg, pos=pos)
    snap(t, 700, l1={"A1.2": "left", "A1.6": "right", "A1.4": "centre"}, l2={"A1.8": "centre"})
    t.board["goal"]["sectors"]["left"] = task
    CL.update(t, {"tick": 699}, t.board)
    st = scene(700, pos)
    own = [u for u in st["units"] if u["side"] == "A"]
    ctx = {"T": T, "FL": FL, "own": own, "gof": {}, "skip": set(), "taken": set(), "foes": [st["by_id"]["E1.2"]]}
    out = BF._pool(t, st, st["by_id"]["E1.2"], st["by_id"]["A1.4"], ctx, [], 700)
    CL.CMD6A_ON = True
    return sorted(u["id"] for u in out), lg


p_hold, lg_hold = bf1_pool(True, "hold")
p_break, p_off = bf1_pool(True, "break")[0], bf1_pool(False, "hold")[0]
check("21 BF1 pool: line 1 A1.2 in a hold sector is no flanker, in a break sector it is; line 2 A1.8 always",
      "A1.2" not in p_hold and "A1.8" in p_hold and "A1.2" in p_break and p_off == p_break and
      any("line1 A1.2 keeps its place in left (hold)" in x for x in lg_hold), (p_hold, p_break, p_off))

print("--- 22 to 25 wide army: 20 ticks of Tactician.step, defaults")


def run(on, cmd1=True, ticks=20):
    keep, LD.CMD6B_ON = LD.CMD6B_ON, False   # CMD6b pinned off: this scene tests CMD6a alone (24.11.)
    CL.CMD6A_ON, CMD.CMD1_ON = on, cmd1
    lg = []
    t = tactician(lg)
    rows = []
    for k in range(ticks):
        t.step(scene(300 + k))
        rows.append(json.dumps(t.last_groups, sort_keys=True, default=str))
    CL.CMD6A_ON, CMD.CMD1_ON = True, True
    LD.CMD6B_ON = keep
    slots = {g["name"]: g["to"] for g in t.last_groups if g["name"] in ("Line 2", "Reserve")}
    return slots, rows, lg, t


s_off, rows_off, lg_off, _t = run(False)
s_on, rows_on, lg_on, t_on = run(True)
check("22 wide army: Line 2 slot 60 m to the weak left (front_ref -60 -> -120), depth unchanged, in the line 1 span",
      s_off.get("Line 2") == [-60.0, -35.0] and s_on.get("Line 2") == [-120.0, -35.0] and
      any(x.startswith("CMD6: line2 to left (weak") for x in lg_on), (s_off, s_on))
# GRP1/STR1b 07.12.: reserve to the commit sector left -> stays with the main right: GRP1 measures the commit (A1.10 +
# A1.11 against E1.4 and all who join over its 105 s walk: ratio 0.32), better than walking into a lost sector
check("23 wide army: GRP1 refuses the commit left (reserve wait, logged why), the reserve focus is the main right, "
      "the board shows the lines", s_off.get("Reserve") == [-60.0, -70.0] and s_on.get("Reserve") == [20.0, -70.0] and
      t_on.board["lines"]["focus"] == {"line2": "left", "reserve": "right"} and t_on.board["lines"]["weak"] == ["left"]
      and any(x.startswith("GRP1: reserve commit left -> wait:") for x in lg_on), (s_on, t_on.board.get("lines")))
s_nb, rows_nb, lg_nb, _t = run(True, cmd1=False)
check("24 switch off: groups identical to a run without CMD1 board (no CMD6a input), no CMD6 log line",
      rows_off == rows_nb and not any(x.startswith("CMD6") for x in lg_off + lg_nb) and rows_on != rows_off,
      [k for k in range(len(rows_off)) if rows_off[k] != rows_nb[k]])
check("25 defaults (plan): focus 10 s, keep 20 s, shifts 60 / 80 m, RS 1.5 / 1.0, bonus 12, wrap idle 12 s, ask 15 men "
      "10 s; twai_cmdline is the last CMD1 extension",
      (CL.CMD6_FOCUS_S, CL.CMD6_KEEP_S, CL.CMD6_L2_SHIFT_M, CL.CMD6_RES_SHIFT_M, CL.CMD6_RS_FOCUS, CL.CMD6_RS_MAIN,
       CL.CMD6_MAIN_BONUS, CL.CMD6_WRAP_IDLE_S, CL.CMD6_ASK_LOST, CL.CMD6_ASK_HOLD_S) ==
      (10, 20, 60.0, 80.0, 1.5, 1.0, 12.0, 12, 15, 10) and CMD.EXTENSIONS[-1] == "twai_cmdline" and
      any(x.split("#")[0].strip() == "CMD6A_ON = True" for x in open(CL.__file__, encoding="utf-8")))

CL.CMD6A_ON, CMD.CMD1_ON, CG.CMD2_ON, CG.CMD2B_ON, T.H1_ON = SAVE
print("%d checks, %d failed" % (N[0], len(fails)))
sys.exit(len(fails))
